# 掌灯 V2｜FILE-HISTORY01：隔离文件任务历史与审计核验（只读）

日期：2026-11-17
状态：**单线完整施工任务**，不是 V03B 修复、不是 FILE-CORE03 执行许可，不接入真实文件。
仓库：`w1608489012-star/zhangdeng`
分支：`v2-file-history01-readonly-audit`
唯一源基线：`v2-v03b-diagnostic01` @ `e896493811ad116d59d0fa4d2e10839444d1aa35`；该基线已经承接 FILE-CORE02-FIX01 的已修复状态，V2 178 项（177 PASS、1 SKIP）。
施工批次目标：在现有 FILE-LAB `FilesPage.qml` 中增添**当前隔离会话的文件搜索、重命名预览、取消历史**，看得到真实临时 SQLite 的事件证据，却绝无新的任务执行/审批能力。完成适配层、Qt bridge、页面、测试、证据、提交与远端干净检出核验；不要再拆纯研究任务。

## 0. 安全与工程边界
1. 不改 V1 `main` 或 `src/`、不动 `tests/`、不合并、不发布、不使用真实用户数据库/目录/文件。新功能只在**显式** `--dev-isolated-db --dev-file-lab` 生效，读取该模式已有**同一个** `LocalStore`/TempDirectory，复用既有 FILE-CORE01、FILE-CORE02 实验对象；默认 / isolated workspace / planlab 不导入真实文件历史实现，不产生文件扫描/任务。
2. 本批**严格只读**：浏览、刷新、选中历史、打开详情等操作不得新建 task/plan、不得写 audit、不得触发搜索、预览、取消、重新授权，也不得打开/改名/执行文件。不复用含隐式操作的 `prepare_*` 或 `cancel_*` 方法做读取。不添加 `approve_file_rename`、`execute_file_rename_request`、`claim_file_rename`、`os.rename`、`Path.rename`、文件打开或 Shell 执行接口。
3. V03B 既有八项 Windows native rename 执行测试仍为根因 `UNRESOLVED`，`NtSetInformationFile` 报 `0xC0000008`；`FILE_RENAME_INFORMATION.RootDirectory` 契约失配已被诊断，但没有正式授权修复。**不启动 FILE-CORE03**，不修改 V1 原生代码、不重新给那八项“PASS”。本批可引用 `V03B_DIAGNOSTIC01_REPORT.md` 及对照证据；除非新变更实际影响 V1 执行路径，不重复无意义的 AppContainer 全量失败诊断，更不能把没跑的写成跑过。
4. 维护之前的源码交付完整性防护：每次大规模文件/行尾操作后检查长度和 blob；**最终从远端 HEAD 干净检出**做 import、功能初始化和回归，不能依赖施工工作树中没提交的文件。所有开发和自动化仅在本批测试/隔离目录。

## 1. 已核实 V1 读取接口与事实边界
- `LocalStore.list_tasks(limit=50)` 返回所有任务（不只文件任务）；`get_task(task_id)`、`task_events(task_id)`、`permission_audit(limit=100)`、`list_file_operation_plans(limit=100)`、`file_operation_plan(task_id)`、`file_operation_items(task_id)`、`get_file_directory(id)` 均已存在。
- `tasks` 含 `task_id`、`skill_id`、`status`、`target_path`、created/started/ended、result_json 等；`task_events` 有 event_name/status/time/details_json；`permission_audit` 有 task_id/skill_id/permission/action/decision/reason/details_json；`file_operation_plans` 包含 plan_id/task_id/directory_id/plan_version/state/summary_json；items 包含 item_index/source_path/destination_path/identity JSON/preflight_state/state/result_json。**绝对路径、异常 reason、JSON 都可能包含私人或设备数据，禁止原样暴露。**
- 允许在 V2 适配器中做**参数化、只读、有界的 SELECT**（例如 `skill_id IN ('file.search','file.rename')` 且 `ORDER BY created_at_utc DESC, task_id DESC LIMIT 20`），以免 `list_tasks(50)` 被其他任务淹没；务必核实真实表名/字段，禁止更新 schema、直接写表。
- 搜索会创建临时任务/审计；预览会创建 `awaiting_authorization` 计划/任务；取消已核验会产生 `cancelled` 任务、计划、全部 `not_attempted`、`file_plan_cancelled_before_execution` 事件及 `user_cancel` 审计；反之仅点击“关闭”或旧 UI 状态不足以证明已取消。
- 只读取**该临时根目录下**的归属：搜索从 `tasks.target_path`/授权目录证明范围，rename 从 plan.directory_id + task.target_path 及文件路径安全检查归属。完整 ID 仅 Python 内部比较；QML 用独立生成/本次列表代次绑定的安全展示键，短 ID 如果显示只供识别、绝不能用于对账/索引。
- 保持“历史快照/过去的事实”与“当前有效权限”相区分：历史撤权后仍可描述原来发生的操作，但不可称当前授权仍有效。只读历史没有执行许可。

## 2. 一批完成的最小真实业务功能
- 新建 `v2/app/domain/file_task_history.py`（或清楚一致的命名）和窄 Qt bridge，**只提供** `refresh`、`selectEntry`、`clearSelection` 及 allowlisted getter，绝不包含提交新任务或删除历史的 Slot。复用 FILE-LAB 临时资源引用；必须能在资源销毁前停止 UI 监听，不因 Qt 属性刷新写库。
- 现有 `FilesPage.qml` 内新增“本次隔离会话的文件历史”区，不另造产品路由。列表可显示类型（文件搜索／重命名预览）、发生时间、V1 task 状态、可核实的一句话结果；详情显示属于**哪个合成目录**（安全标签而非绝对路径）、任务/计划状态、结果项数量、事件/授权审计条数、是否一致、是否待核查。按每次 20 项有界刷新，必要时分页但不能无界载入。
- 分离任务的**事实状态**（pending, awaiting_authorization, running, completed, cancelled, failed）与**核验结论**（verified, inconsistent, insufficient, unknown）；切勿仅根据 UI 曾经点击过“取消”判断。搜索历史没有 plan 很正常，不能因缺 plan 一律判异常；rename 有 plan，必须交叉核对完整 task/plan ID、状态、event、items 和审计。对尚未完成/取消失败/缺事件/授权变化/部分记录等情况准确标注 UNKNOWN 或“不足以核验”，不要伪造 `completed`。
- 原始搜索结果 `result_json` 里可能包含绝对路径；只解析**明确白名单标量**：matches/scanned/skipped/error_count/cancelled/truncated/page 等，如与当前 task 不匹配则显示受限或 UNKNOWN；不要把 JSON、error、source/destination、目录完整路径、task ID、计划 ID、异常 message 给 QML。
- 对于 rename 历史，文件名展示只能从**已验证属于合成授权根**的 source/destination 中提取安全文件名，默认可以只显示条目数量/状态，避免路径与身份泄漏。实际执行结果历史一律不当成 V2 本批执行许可；即使 V1 表存在 `completed`，无本批执行证据也不写“V2 已重命名”。
- 刷新、选择、改变搜索条件、切目录、页面导航时，历史选中项须有明确定义；禁止旧详情与新列表不同任务同短码拼错。页内视图不应自动取消现有预览，**只有既有操作需要离页时才交由 FILE-CORE02 既有导航 guard**；“查看历史”在同页不应触发 guard 或任何取消。任何历史数据更新应重新读取并核验完整 ID。
- UI 尊重 Qt 900×650 与 1366×768 滚动；尽量保持轻量、中文可读、区分“临时会话记录，正常退出后删除”，不要将工程代号/审计字段直接暴露给普通用户。不要改坏 FILE-CORE02-FIX01 的取消后历史区隔逻辑。
- 真实演示流程：搜索合成文件 → 生成改名预览 → 取消核验 → 刷新历史 → 分别选择搜索任务和已取消预览任务 → 看得到经数据库核验的状态、计数、时间；**全程目标文件内容/文件名/mtime 不变**。所有历史浏览对 SQLite `total_changes` 无变化。

## 3. RED→GREEN 与回归
先在未施工基线添加**新合同测试**记录实际 RED（例如该页面/桥没有文件历史入口）；保留失败日志及命令，不改原测试伪造 RED。
新增至少覆盖：
1. 搜索完成、预览 awaiting_authorization、取消后 cancelled 的 V1 真实 task/event/audit/plan/items 关联和安全展示；不同任务同前缀 ID 不串证。
2. 只有 file.search/file.rename，其他 workspace/launch 任务不混入；多任务有界截断/翻页无重放/无写库；空历史清晰。
3. 详情重查后如果 plan/event/audit 缺失、task 变更、item 计数与状态不一致、计划不属于合成根、结果 JSON 含路径和恶意错误文字，必须 UNKNOWN 或脱敏，不显示旧详情。
4. 授权撤销后历史过去事实仍可核查，但界面不宣称现在可执行；跨目录/变更目录归属拒绝。
5. 刷新/查看历史时 `store.connection.total_changes` 不增加，不创建任务，不调用 V1 `prepare_file_search` / `prepare_file_rename` / `cancel_file_plan` /执行接口；旧预览卡不受影响，未核验状态不能因刷新历史被消除。
6. Qt 900×650/1366×768 offscreen 鼠标与键盘可达，已有搜索/选择/预览/取消/工作空间历史与 Ctrl+K 不回退；默认、workspace、planlab 不导入文件历史适配层。
7. V2 基线完整 178 项（177 PASS、1 SKIP）必须保留；新增后全量回归，V1 快捷命令19、V03C32、V04C31、文件搜索定向5 PASS/1 SKIP、V09 50 PASS/30 SKIP 按原命令记录。V03B 的八项已知失败诚实标为 `KNOWN_UNRESOLVED`，不算通过，不因没跑而写运行通过。
8. `python -m compileall -q v2/app`、`git diff --check`、`git status --porcelain`、V1 `src/`/tests 未变；提交推送后从**远端干净检出**导入新 adapter、初始化 file lab，回读 blob/SHA，复跑关键测试。

## 4. 交付
- 代码、测试、RED/GREEN/全量和独立远端检出日志、`v2/construction/FILE_HISTORY01_REPORT.md`，全部提交到 `v2-file-history01-readonly-audit`，远端读回 HEAD。
- 报告不虚报：列明只读查询与原有搜索/预览/取消写库的区别、历史一致性边界、测试 skipped 与 V03B 既有失败、可见 Win11 GUI/DPI `NOT_RUN`、正常退出销毁临时数据。
- 本批不执行 FILE-CORE03、不碰真实文件、不启动另一条并行 V1 故障修复。阶段验收结束再决定下一单线任务。
