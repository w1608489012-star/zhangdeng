# 掌灯 V2｜CORE02：Ctrl+K 本地统一入口与工作空间任务接续
日期：2026-11-16 · 施工状态：**隔离开发候选**，不代表 V2 技术栈冻结或真实用户数据接入。

## 执行指令
用户已明确“继续”，由 Windows 桌面 Codex **直接编写实现代码、自动化测试并推送 GitHub**；不要只写方案，也不要要求用户逐步截图人工验收。唯有系统级安装、管理员权限、访问真实个人数据、改变 V1 或架构冻结等越界事项需要停下征求授权。

- 仓库：`w1608489012-star/zhangdeng`
- **唯一施工分支**：`v2-core02-command-nav`，从 `v2-workspace-core01` 的 `f5816ecf6b2529367888de64b94e49672754e3c8` 建立
- V2 源码：`v2/app/`（WORKSPACE-CORE01 已引入隔离 SQLite + `WorkspaceRepository`/`WorkspaceEditor`/`WorkspaceCoreBridge`）。
- V1 正式模块（只读复用）：`src/super_brain/quick_commands.py`（`QuickCommandService`、`QuickCommand`）；`quick_commands_gui.py` 仅作交互语义参照；`automation.py`、`tasking.py`、`storage.py`。
- 原始产品依据：`v2/design/round14/` + 第12/13/15轮研究；核心是 U01 找得直接、U02 状态可信、U05 任务接续，不是增加一张漂亮搜索页。

## 代码事实与最重要的坑
1. `QuickCommandService(tasks).search(query)` 使用**本地已审核目录**，至多返回 30 条，含中文别名、收藏优先排序、搜索意图；`refresh()` 重建有界快照，`get(command_id,refresh=True)` 可复核命令版本。
2. `QuickCommand` 字段有 `command_id,name,purpose,module,action,target_type,target_id,enabled,unavailable_reason,target_version,route_intent,pinned` 等；**不要用名称做身份**。
3. **关键风险：V1 对工作空间的 `enabled=False` 可以仅表示“没有可执行目标或未满足启动授权”，不是“不准在 V2 查看配置”。CORE01 的两条隔离工作空间都是空目标，因而搜索结果可能显示启动不可用；V2 应保留“查看/编辑配置”这一不执行的导航能力，并分别显示“不能启动”原因，不能让结果消失，也不能错误地显示“可执行”。停用或已删除的工作空间须依据当前 WorkspaceRepository 结果安全处理，编辑权限须继续服从 CORE01 规则。
4. V1 的 `prepare_workspace` 搜索意图可生成“准备”类路由命令，**但 CORE02 只能将其作为查询/定位意图，不能调用 `prepare_launch`、`approve_launch`、`execute_launch_request`；更不能调用 V1 GUI 的真实激活动作。**
5. 跨页定位必须使用真实 `workspace_id`，新页面保存前按 CORE01 的版本防护；搜索时拿到的 `target_version` 不可冒充已经持久锁定的版本。

## 本批精确定义
实现 **Ctrl+K → 搜索命令/工作空间 → 显式选择同名目标 → 进入已登记工作空间配置 → 返回并保留原搜索上下文**，作为 V1 搜索服务与 CORE01 适配层的第一条纵向任务链。

### 搜索侧
- 增加独立 V2 适配层（例如 `v2/app/domain/command_navigation.py`），只调用已有 `QuickCommandService` 的查询/刷新和必要的只读复核；不得复制整套排序、中文分词/别名及目录上限代码。
- 在 CORE01 的 `--dev-isolated-db` 模式**复用同一个** `LocalStore` 与 `TaskService` 实例构造服务；不得另启一套与当前工作空间列表不一致的测试库。默认 SHELL01 纯合成模式不能暗自访问真实 V1 DB；可明确禁用 Ctrl+K 真实目录并提示需要隔离模式。
- `Ctrl+K` 键盘唤起真正 QML 控件；明确输入框、结果列表、数量/截断提示、空查询、无结果、受限和目标失效状态。Esc 关闭搜索并恢复来源页/焦点（可验证范围内）；上下方向键选择；Enter 只确认选择，不执行命令。鼠标也可选择同一条目。
- 首轮允许显示所有 V1 审核命令，但**除已复核的工作空间“查看配置”以外，其他功能只显示模块/用途/状态并标「本批未接入」**，不能将其误路由为执行。也可以只筛工作空间并保留“全部功能搜索后续接入”说明，但搜索实际结果必须来自 V1 目录，不能写死为夹具数组。
- 搜索结果展示可见名称、模块、当前可用/受限信息；同名工作空间至少展示稳定 ID 的安全缩写或其他不泄露路径的区分，和版本号；不自动选择第一条有副作用的候选。
- 搜索输入只查内存目录，不扫描文件/窗口、访问剪贴板或运行 OS 操作。不得把输入查询作为日志持久保存。

### 工作空间接续
- 点击工作空间结果时，在导航前通过 V1 最新目录及 `WorkspaceRepository.get_workspace(id)` **重新核实目标仍存在**；如果版本已变，应重新读配置并提示“版本已更新”或拒绝旧选择，不能覆盖较新版本。
- **不要用 `QuickCommand.enabled` 简单决定能否“查看配置”**：例如没有可执行项目的空工作空间也应能进入配置，但绝不能启动。对于真正停用/已删，遵循 CORE01 只读/保存边界与明确状态提示。
- 从命令面板进入工作空间时，CORE01 的 UI 必须选中准确 ID，而不是总回到默认第一条；如果已有未保存草稿且导航将覆盖它，拒绝切换、保留草稿并解释原因，不自动丢弃。
- 返回上一页或重新唤起 Ctrl+K 时保留**本次会话内**的查询文字、选中 ID 和合理的来源上下文；关闭应用后是否保存这一状态 **本批不做**。
- 任何「准备工作空间」意图只可解释为“定位到此配置并显示不能自动执行”，禁止将保存配置、预览或搜索当成授权。

## 安全边界
- 不修改 V1 `main`、PR #35、生产数据库/安装目录/真实用户文件；不运行任何目标程序、文件操作、设备探测或用户数据迁移；不安装系统级工具。已有 WORKSPACE-CORE01 隔离 `TemporaryDirectory` 机制不变。
- 不调用 V1 `prepare_launch` / `approve_launch` / `execute_launch_request`、文件读写入口或 QuickCommand GUI 激活执行方法；任何更改只限 `v2/app` 与本轮报告/测试。
- 严禁为了让“搜索结果可用”而更改 V1 `QuickCommand.enabled`、绕过权限层或伪造可执行状态。查看配置与执行许可是两个不同概念。
- 不在日志、QML DTO、截图中暴露原始可执行路径、个人目录或密钥。

## 验证和交付
新增自动测试至少覆盖：
(1) Ctrl+K 唤起与 Esc 关闭；
(2) 空查询/空结果/中文别名及 30 项上限；
(3) 同名不同 ID 不混淆；
(4) 无可执行项的工作空间仍能只读导航，但明确不可启动；
(5) 目标删除/停用/版本变动后的复核；
(6) 原搜索页面与查询、选中 ID 的返回接续；
(7) 已有 dirty 草稿时不静默覆盖；
(8) 其他非工作空间命令不能执行；
(9) 查询不触发真实目录扫描/启动/SQLite 任意写；
(10) 跨线程访问不绕过 CORE01 服务约束。

在 Windows 普通权限和隔离 SQLite 下运行 V2 新增测试以及 SHELL01、WORKSPACE-CORE01 回归、V1 `test_sb005b_quick_commands.py` 与 V09 回归。**实际运行命令、PASS/FAIL/SKIP、版本和错误日志如实归档**。可使用离屏 QML 自动检查，但人工 GUI 验收仍为 NOT_RUN；如无真实键盘事件测试，不能声称 Ctrl+K 键盘验证通过。

新增 `v2/construction/CORE02_COMMAND_NAV_REPORT.md`，明确复用和未实现范围、已知问题与残留风险。源码、测试、报告 **commit + push 到 `v2-core02-command-nav`**，然后从远端核对提交 SHA 和关键文件；不合并 `main`，不宣布正式 V2 完成。未解决安全问题优先保留禁用状态，不擅自扩权。
