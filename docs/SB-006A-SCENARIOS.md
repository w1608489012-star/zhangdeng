# SB-006A 场景卡与本地情境建议

## 设计边界

`ScenarioService` 是现有 SQLite 状态与 `DiagnosticsService` 上的有界只读视图。它不采集硬件、不调度任务、不执行技能、不启动应用、不批准工作流、不读取文件，也不保存建议正文。SB-006A 的场景卡和只读复核机制由 SB-006B 扩展为有限事件触发；触发白名单及持久化提示状态见 [`SB-006B-ADVICE.md`](SB-006B-ADVICE.md)。

每张卡包含稳定的 32 字符 ID、名称（1–48 字）、说明（0–240 字）、固定字段条件对象、1–8 个有序引用及版本号。最多保留 12 张卡。引用限定为：

| 类型 | 保存的引用 | 打开行为 |
| --- | --- | --- |
| `feature` | 编译进程序的 `NAVIGATION_FEATURES` 白名单 ID | 打开对应现有功能入口 |
| `workspace` | 已存在的工作空间 ID | 打开工作空间页并选中配置，不预览或启动 |
| `workflow` | 已存在的工作流 ID | 打开工作流页并选中定义，不创建运行 |

用户输入不会变成代码或路径。系统没有表达式语言、插件发现、Shell 路由或动态导入用户内容。

## Condition format

条件使用紧凑 JSON，最多包含四个白名单字段。全部条件匹配才显示 `recommended`；不匹配显示 `not_matched`，证据缺失或过期显示 `unknown`，引用无效显示 `unavailable`，停用卡片显示 `disabled`。

```json
{
  "device_state": "normal",
  "power_state": "plugged_in",
  "queue_congested": false,
  "targets_configured": true
}
```

| Field | Allowed value | Evidence and interpretation |
| --- | --- | --- |
| `power_state` | `plugged_in`, `unplugged` | Latest existing sample; fresh for at most three configured sample intervals and never less than 15 seconds. `unknown` never matches. |
| `device_state` | `normal`, `severe` | Existing `DeviceStatusProvider` rule and fresh sample. A single low frequency does not create a severe state. |
| `queue_congested` | JSON boolean | Existing coordination settings and a bounded count of up to 1000 waiting jobs. Threshold is `max(4, ceil(queue_capacity × 0.75))`. Missing queue data is unknown. |
| `targets_configured` | JSON boolean | Whether current card references and their needed targets/grants are available. Unknown target metadata remains unknown. |

界面显示检查时间、样本时间和年龄、电源、设备状态、队列状态、各入口的可用性及权限说明。设备有有效证据确认严重异常时，指向工作空间或工作流的匹配卡改为 `caution`，并说明入口只导航、建议先诊断或稍后检查。未知会明确显示为未知，不写成正常。

## Route revalidation

选中入口后，在后台通过新的只读 SQLite 连接重新评估。复核卡片是否存在、启用状态和版本是否未变，证据状态是否变化，以及功能、工作空间、工作流、技能、授权和工作流版本是否仍有效。目标变化或未知时停止导航并要求刷新。通过后只打开原有查看界面；原模块继续执行自己的审批和权限检查。

复核结果不是授权令牌，不会消费已有工作流审批，也不能用来直接调用执行方法。Python 模块在同一进程中运行，不构成操作系统安全沙箱。

## SQLite schema v11

事务式 v10→v11 迁移新增：

- `scenario_cards`: current card configuration and optimistic version.
- `scenario_card_items`: ordered, allowlisted reference records; deleting a card removes its item rows.
- `scenario_card_audit`: create/edit/enable/disable/delete events. This table has no card foreign key so the audit remains after deleting a card.

创建、编辑、启用、停用和删除采用 `BEGIN IMMEDIATE`。编辑和状态变更必须匹配预期版本。审计详情只保存入口数量和条件数量，不保存卡片名称、说明、条件值、目标标签或路径。删除需要 UI 确认，并保留删除审计。迁移不会改写旧采样、健康记录、任务、工作流审批、收藏或权限。

发现不完整的场景 schema 时，迁移会停止并回滚。如果测试库降低版本标记后仍保留三张场景表，迁移会检查必要字段并复用现有结构，不重建数据。

`tests/fixtures/sb005e-schema-v10.sqlite3` 由 SB-005E 基线源码在 schema v10 下创建并写入样本数据。测试覆盖成功迁移和重新打开，也覆盖 v11 创建期间注入异常后的回滚；会检查采样、健康案例/记录、工作空间、收藏、`user_version` 和 `PRAGMA foreign_key_check`。

## Privacy and lifecycle

场景表保存用户填写的卡片名称、说明及引用入口稳定 ID；审计不会重复存这些内容。建议正文仅在当前窗口内存展示；SB-006B 的 schema v12 只持久化逐卡开关、全局提示设置、状态枚举、有限 TTL、时间和不含私人文本的状态摘要，不保存建议正文或普通日志。界面可以显示已登记的工作空间/工作流名称，但不会读取路径或文件正文。

刷新和入口复核使用应用的跟踪执行器，并通过 Tk `after` 轮询 Future；界面不会等待运行中的 Future。关闭面板会发出取消信号、尝试取消排队中的 Future、取消轮询、清空内存建议并释放应用持有的窗口/服务引用。运行中的只读查询可能会在既有跟踪执行器关闭数据库前完成。

## Known limits

- 建议是确定性条件判断，不是机器学习或预测。
- 目标平台为 Windows 11，但本轮开发环境是 Linux；没有运行 Win32 采集和目标设备 GUI。
- 场景卡只是快捷索引，不能保证离开建议窗口后目标仍有效；原模块必须在实际使用时再次检查。
- 卡片最多 12 张，每类动态目标最多显示 512 项；超出时编辑界面会明确提示，原有工作空间/工作流管理器仍是目标数据的权威入口。
- 本轮不包含 Windows 安装包或用户实机测试。
