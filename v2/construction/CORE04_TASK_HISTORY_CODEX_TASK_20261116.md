# 掌灯 V2｜CORE04：工作空间任务记录与可信结果查看
2026-11-16｜**Codex 隔离施工授权**，不等于正式发布、正式 V1 数据接入、技术选型冻结。

## 0. 执行与分支
用户要求继续施工，完整人工 GUI 验收后置。直接实现源码、测试、日志和报告，不重复写研究报告，不让用户反复操作截图。
- 私有仓库：`w1608489012-star/zhangdeng`
- **唯一开发分支**：`v2-core04-task-history`，已从 CORE03 `b37292e078c00be296c034ba7b0bac38c7a8b252` 创建，继承 CORE02-FIX01。
- V2 目录：`v2/app/`；本批报告 `v2/construction/CORE04_TASK_HISTORY_REPORT.md`。
- 先检查远端、工作区未提交修改；禁止 `reset --hard`、force push、合并或修改 V1 `main`、V1 `src/`、PR #35、真实用户文件/数据库。
- CORE03 实验开关 `--dev-isolated-db --dev-plan-lab` 继续限定所有真实记录读取/创建；默认合成模式不载入任何 V1 服务与 SQLite。复用 CORE03 单一 `LocalStore` 和工作空间 `TaskService`、`WorkspaceService`；绝不新增真实启动/授权/文件修改能力。

## 1. 已核对 V1 API（施工前还要看原码，不凭文字推测）
- `LocalStore.workspace_runs(workspace_id=None, limit=50)`：按时间列出工作空间 run；`workspace_run(run_id)`、`workspace_run_items(run_id)`、`workspace_run_by_task(task_id)`：读具体运行与逐项结果。
- `LocalStore.get_task(task_id)`、`task_events(task_id)`：读取任务与事件。
- `LocalStore.permission_audit(limit=100)`：**全局按时间倒序限数，不是按 task 过滤**。不能用「最近 100 条没有匹配」推断某旧任务从未留下审计。V1 SQLite `permission_audit` 仅有时间索引，没有 `task_id` 专属索引。本批禁止全表加载 100000 行来判断一条任务是否有审计。
- V1 `workspace_runs` state 有 `awaiting_authorization`、`pending`、`running`、`completed`、`partial_failure`、`failed`、`cancelled`，逐项 state 包括 `ready`、`blocked`、`not_attempted`、`unknown` 等。任务 `status` 是另一个维度；**必须分别显示事实，不能凭一个维度机械推断“已成功/已执行”。**
- CORE03 `PlanPreviewAdapter.generate()` 真实调用 `WorkspaceService.prepare_launch()`，在临时库创建 task/run/item/audit；`cancel()` 调用 V1 `cancel(run_id)` 并核对双侧和审计。当前 CORE03 为部分副作用排查扫描大范围 task/run/audit，是隔离实验技术债；CORE04 不应扩大它，不要冒称已解决生产级伸缩性。

## 2. 唯一产品目标
围绕既有工作空间完成闭环：
**Ctrl+K 选工作空间 → 查看配置 → 显式生成计划 → 取消/状态未知 → 从“任务记录”找到同一条运行 → 查看逐项与安全审计结论 → 返回配置与原搜索上下文。**
这是一条真实记录的只读查看链，而不是新添“全部任务”第五页或重写工作流执行器。

### 2.1 只读历史适配层
新建 `WorkspaceHistoryAdapter`（名称可调整），和现有 CORE03 桥、CORE01/02 编辑器共享一个 `LocalStore`。可取最近 20 条 `workspace_runs(selected_workspace_id,limit=20)`，选择时按完整稳定 `run_id` 在 Python 内部定位（不要用短码当真实标识）；显示短码、版本、创建时间、run 状态、对应 task 状态与一致性提示。选中详情再读取 `workspace_run_items(run_id)`、`get_task(task_id)`、`task_events(task_id)`。不要跨工作空间展示；孤儿 run/task、版本不一致或数据异常应为「记录不一致/需核查」，绝不虚报正常终态。
- 路径、`target_path`、`target_id`、`result_detail`、`failure_reason`、`result_json`、`details_json`、原始审计 `reason`，以及授权 token、完整 task/run ID **都不得出现在 QML DTO 或普通日志**。应提供白名单视图：短 ID、编号、合规时间、版本、目标类型、安全名称、允许的状态码与安全中文解释。注意中文名称可能含路径，需脱敏并限制长度。
- **记录语义是历史事实**：awaiting_authorization = 等待确认（未获授权）；cancelled + verified = 已取消/没有执行；blocked = 预检受限，不能写成“启动失败”；not_attempted = 未尝试，不能写成“执行失败”；unknown/缺记录 = 需核查；完成态不得被渲染成“本批实际执行过”。CORE03 本批只产生预览/取消，不能伪造执行成功。
- **跨页与草稿**：工作空间切换依旧经 CORE01 稳定 ID 与 dirty 守卫；历史详情和刷新不能丢草稿、重新生成计划、重新授权或修改查询。切页保留 CORE02 来源上下文。选中历史运行时需确认所属工作空间 ID，与当前选择不符拒绝展示。
- **只读性**：读取历史不能调用 `prepare_launch`、`cancel`、`approve_launch`、`execute_launch_request`，不能修改任务/审计/权限表；可以使用 `connection.total_changes` 和第二连接快照证明零写入。

### 2.2 审计关联——不要夸大
- 为选中 run 提供精准 task 关联的审计摘要；由于公开 V1 `permission_audit(limit=...)` 不按 task 过滤，优先在 V2 适配层使用**显式、固定列、参数化且只读**的 SQL（仅 SELECT；例如针对 `permission_audit.task_id = ?` 限制最多 20 条、按主键/时间稳定排序），仅供本次隔离报告使用；必须标明这是狭窄只读查询而非复制/修改 V1 权限判定。不要更改 V1 schema、索引或业务服务，也不要扫描所有行后 Python 过滤。若因性能/版本限制不能查全，UI 只能显示“审计证据暂不可充分核实”，不可宣称无审计或安全取消已经被证实。
- 预览应能显示 `workspace_preview/awaiting_user_confirmation` 的存在；取消应能显示 `workspace_cancel/denied`，且与 task/run、逐项一致才宣称“已核验取消”。不能把 `denied` 误译成用户操作失败：它在这里是明确拒绝授权。
- 只读视图若缺 task/run 或发现相互冲突，显示 UNKNOWN/需核查；不自动修复或补审计。

### 2.3 UI
- 在现有 `WorkspaceCorePage.qml` 加一个紧凑「最近任务记录」区或现有计划区可展开的历史面板，不加第五个占位页面。明确筛选“当前工作空间”。列表与详情分层呈现：概要（发生何事、状态、时间）优先，内部 task/run/permission 审计用用户可理解的安全结论；不要把施工术语、内审记录号直接涂在正常产品页面。
- 默认模式或缺实验开关时显示真实“未接入/隔离实验说明”，不伪造历史。刷新应纯读且不生成新任务；历史中可以读过去的取消结果，不得重用旧 run ID 执行/授权。
- 处理空历史、只预览未取消、取消已验证、取消未知、缺审计、重复刷新、其他空间的运行记录等情况。

## 3. 自动化与失败注入
至少覆盖以下边界，按照先失败复现再修复的原则：
1. 无历史、当前空间筛选、两个不同工作空间同名但 ID 不同；
2. 显式预览后记录出现，且未授权；取消后从 V1 Store **重新读取**为 cancelled、任务+run一致、ready 项 not_attempted、blocked 项仍 blocked、审计有 `workspace_preview` + `workspace_cancel`，并明确没有启动；
3. 历史查看与反复刷新不增加 `SQLite total_changes`，不调用 V1 的 prepare/cancel/approve/execute；
4. 单边缺 task 或 run、缺少审计、运行状态与 task 状态冲突、陌生状态、错误时间/记录 → UNKNOWN/证据不足，不要输出无法证明的成功；
5. 历史选择另一工作空间运行 ID 拒绝；当前 workspace 切换、草稿保护、Ctrl+K 来源查询保持；
6. DTO/日志严格无绝对路径、完整 task/run id、内部 JSON；
7. Qt offscreen 真 QQuickWindow：历史列表/状态/选择/刷新、允许窗口 900×650 滚动可达，不能把离屏当人工可见验收；
8. 预览异常有部分写入且无法确认取消的情形，如果有真实 V1 记录可查，保留 UNKNOWN，不推定“从未执行/已成功”。
- 保留 CORE03 基线 V2 81 测、V1 快捷命令 19、V1 `test_v03c.py` 32、V09 80 (Windows 30 SKIP) 的原回归；记录任何失效和 skip。常规回归必须使用 Windows 虚拟环境，明确编码命令、Python/Qt/SQLite 版本与实际退出码；人工 GUI 验收继续 **NOT_RUN**。
- 如果预览已经取消，适配层和历史 UI 均只能读取记录，不能再次调用 V1 取消或申请新授权。
- 不需要在本批模拟真实执行结果；测试也不允许调用真正的应用启动器或文件操作。必须明确“对未来真实执行记录兼容性尚未验证”。

## 4. 交付
1. Python 历史只读适配器、最窄 Qt bridge、QML 增量、自动测试与日志在 `v2/app/` 下；不得复制 V1 TaskService/WorkspaceService。
2. `v2/construction/CORE04_TASK_HISTORY_REPORT.md`：列举 V1 实际接口/SQL 只读边界、真实 task/run/item/audit 证据、映射规则、性能局限、全部回归命令/结果与未完成项；失败日志保留。
3. `git diff --check`、Python 编译、Qt 离屏、Windows 回归，所有源码/证据/报告 commit+push 到 `v2-core04-task-history`，远端回读并报告实际 SHA。
4. 关闭/清理资源不能影响 CORE03 已存在的待取消计划；如预览仍待授权，沿用 CORE03 退出取消路径。不得通过“查看历史”触发额外写操作。
5. 如果发现 V1 读接口、索引或数据一致性限制阻碍安全实现，先交付**只读部分成果并禁用不可靠的“已核验”状态**，如实标注风险，不得擅自放宽要求。
