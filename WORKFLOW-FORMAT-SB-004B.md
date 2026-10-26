# SB-004B 工作流定义格式

工作流定义是经过白名单校验的 JSON 对象。每条定义固定采用 `on_failure: "stop"`，并包含 2 至 8 个按数组顺序执行的步骤。不接受循环、嵌套工作流、任意表达式、Python、Shell 或外部插件代码。

## 外层格式

```json
{
  "on_failure": "stop",
  "steps": [
    {"id": "device", "type": "device_status"},
    {"id": "diagnostics", "type": "diagnostic_summary"},
    {"id": "summary", "type": "execution_summary"}
  ]
}
```

步骤标识只接受英文字母、数字、下划线和短横线，最多 40 个字符，且在同一工作流内唯一。步骤对象必须严格匹配下表字段，不接受额外字段。

## 已审核步骤类型

| 类型 | 必需字段 | 行为 |
| --- | --- | --- |
| `device_status` | `id`, `type` | 读取现有设备采样缓存和严重状态判定；记录时间、有效性及未知原因。 |
| `diagnostic_summary` | `id`, `type` | 从本地历史生成有限长度的规则诊断摘要，不声称是预测。 |
| `workspace_check` | `id`, `type`, `workspace_id` | 读取已保存工作空间是否存在、启用及项目数。 |
| `authorized_targets_check` | `id`, `type`, `workspace_id` | 逐项检查已登记应用和目录的当前可用授权，不启动目标。 |
| `notification` | `id`, `type`, `title`, `message` | 保存本地提醒，并在工作流运行详情中显示。 |
| `record_event` | `id`, `type`, `title`, `note` | 保存本地事件，供运行详情查看。 |
| `execution_summary` | `id`, `type` | 汇总当前运行步骤状态并保存本地摘要。 |
| `approval` | `id`, `type`, `workspace_id`, `prompt` | 生成完整工作空间启动计划并暂停运行，等待用户批准、拒绝或取消。 |
| `workspace_launch` | `id`, `type`, `workspace_id` | 调用现有 `WorkspaceService`；必须紧邻前置的同一 `workspace_id` 审批步骤。 |

标题最多 100 个字符；`message` / `note` 最多 1,000 个字符；`prompt` 最多 300 个字符；工作空间 ID 最多 80 个字符。提醒和事件正文来自用户定义，保存于本机工作流定义和活动表。应用不会读取密码、令牌、剪贴板或无关文件正文；请勿将机密内容写入提醒文本。

工作空间启动审批只能批准其紧邻的工作空间启动步骤。验证器拒绝无前置审批、不同工作空间 ID、审批步骤没有紧邻启动步骤、重复步骤 ID、未知步骤类型及额外字段。

## 运行与版本

- 工作流定义编辑会从版本 `N` 创建 `N+1` 并使当前启用授权失效；用户需重新启用并确认新版本。
- 手动运行界面先展示完整有序定义。用户确认时，服务再核对所显示的版本、授权版本和技能状态；如期间改版，旧预览不能启动新定义。
- 每次运行创建唯一 `run_id`，保存工作流 ID、名称、定义版本和不可变 JSON 快照。每个步骤记录相同的 `workflow_version`、`run_id`、步骤 ID / 顺序、owner generation、执行者、状态、时间、尝试次数、结果和验证状态。
- 不可变快照用于审计与恢复，不延长运行授权。停用会停止排队和等待审批的运行；改版会使旧版本审批失效。运行中的当前步骤可以安全收尾，步骤领取关口会阻止其继续运行后续步骤。授权边界和配置变更按 SQLite 事务提交顺序判定，即使先停用后重新启用，旧运行也不会恢复。
- 工作空间启动的审批消费在与执行者所有权和当前工作流授权相同的 `BEGIN IMMEDIATE` 事务中提交。成功提交前发生的停用 / 改版会阻止启动；提交后视为当前单项已进入不可中断执行区间，允许该项记录真实结果，但后续步骤仍须重新检查授权。
- 自动化规则动作绑定工作流 ID 和精确版本。运行实例通过原规则执行关口创建，并以 `source_rule_run_id` 去重；规则停用、改版或撤权会阻止相关尚未开始的步骤。
- 工作流引擎技能 `workflow.engine` 必须启用；工作流定义本身也需经单独启用确认。下层技能及应用 / 目录授权仍有独立检查。

## 状态

运行状态：`queued`（待领取）、`running`（运行中）、`awaiting_approval`（等待审批）、`completed`（已完成）、`failed`（失败）、`cancelled`（已取消）、`skipped`（已跳过）、`unknown`（结果未知）、`needs_review`（需要人工核实）。

步骤状态：`pending`（待执行）、`claimed`（已领取）、`running`（运行中）、`awaiting_approval`、`completed`、`failed`、`cancelled`、`skipped`、`unknown`、`needs_review`。

步骤失败后标记其后的未执行步骤为跳过。取消会阻止后续尚未执行的步骤；已进入外部操作执行区间的单项可能先完成，界面不会把取消请求冒充为即时中止。

## 示例

### 本地设备健康巡查

```json
{
  "on_failure": "stop",
  "steps": [
    {"id": "device", "type": "device_status"},
    {"id": "diagnostics", "type": "diagnostic_summary"},
    {"id": "summary", "type": "execution_summary"}
  ]
}
```

### 巡查并写入本地跟进记录

```json
{
  "on_failure": "stop",
  "steps": [
    {"id": "device", "type": "device_status"},
    {"id": "diagnostics", "type": "diagnostic_summary"},
    {
      "id": "followup",
      "type": "record_event",
      "title": "健康巡查已执行",
      "note": "请结合本地诊断摘要检查数据来源和缺失情况。"
    },
    {"id": "summary", "type": "execution_summary"}
  ]
}
```

工作空间审批和启动只对用户已经创建、启用且单独授权的工作空间可用。该步骤不会授予任何新的应用或目录权限。
