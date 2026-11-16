# 掌灯 V2｜CORE03：工作空间启动前计划预览与可信状态（Codex 施工任务）
日期：2026-11-16
**状态：隔离开发任务，非正式用户数据接入、非执行授权、非技术架构冻结。**

## 0. 立即施工，不要重复研究或要求逐页人工验收
用户确认开发优先、完整 Windows GUI 人工验收留在后期。本批应真实实现源码、自动化与证据，在 Windows 桌面 Codex 开发并推送 GitHub，而不是只交规划文字。

- 仓库：`w1608489012-star/zhangdeng`
- **唯一施工分支**：`v2-core03-plan-preview`，已从 `v2-core02-command-nav` 提交 `6407e735b6af2d943ab98747d90084349a29046d` 创建，包含 CORE02-FIX01。
- V2 主工程：`v2/app/`；继承 SHELL01、CORE01、CORE02 及五项 FIX01 回归。
- 本批重点：“Ctrl+K 找到工作空间 → 进入已保存配置 → 用户显式生成启动前计划 → 看到逐项可执行/受限原因 → 取消计划 → 核查记录与返回来源”。
- 本批可引用原第14轮设计原稿 `v2/design/round14/`，但不增加第五个占位页面、不堆饰品控件。
- 开工前核验 `git status`、远端分支和 SHA；有未提交文件先保护，禁用 `reset --hard`/force push。

## 1. 必须理解的 V1 源码事实
在 `main` 对应的 V1 源码（本 V2 施工树下的 `src/super_brain/`，保持只读）：
- `automation.py: WorkspaceService.prepare_launch(workspace_id, expected_version=None)` 不是纯查询。先核对当前配置版本、启用与非空目标，再按 V1 权限检测逐项生成 `WorkspacePlanItem`，并**向 SQLite 写入任务、状态 `awaiting_authorization`、workspace_run/计划项和 permission audit**。它返回 `WorkspaceLaunchPreview`（含原始 `target_path`、可能含路径的错误说明），**这些原始字段不能直接交给 QML、报告或日志**。
- `WorkspaceService.approve_launch(preview, user_confirmed=False)` 走 V1 的拒绝/取消路径，目标是留下 `cancelled` 的 task 和 run；**绝不可调用 `user_confirmed=True`**。即使取消路径返回了，也要读取任务和 run 状态确认两边最终为 `cancelled`，否则报告未知，禁止虚称取消成功。
- `WorkspaceService.cancel(run_id)` 在 `awaiting_authorization`／`pending` 时也可能走取消路径；先阅读源代码后统一选定本批单一取消接口，不自行复制 SQL 修改任务状态。
- `approve_launch(..., user_confirmed=True)` 会申请执行授权；`execute_launch_request(...)` 会进入真实执行。**本批生产代码和测试都不能调用这两个入口的执行分支，也不允许构造真正的执行请求。**
- `WorkspaceRepository`、`WorkspaceEditor`、`QuickCommandService` 与桥接层的现有身份/版本、脏草稿、线程边界和来源返回已由 CORE01/02 实现；复用同一 `TaskService`、`LocalStore` 和 `WorkspaceService`，避免产生第二套权限/存储权威。
- V1 已有 `tests/test_v03c.py` 的工作空间预览/执行边界测试及 `automation_gui.py` 的取消核查行为可借鉴；不要照搬 Tk GUI 或原始路径输出。

## 2. 绝对安全边界
1. **只允许**显式开发模式 `--dev-isolated-db` 下，使用 Python `TemporaryDirectory` 中新创建的 SQLite 和合成目标。默认 SHELL01 模式不得加载 V1 服务、真实用户库或路径；Ctrl+K 可解释未接入。
2. **绝不**操作真实应用、目录、用户文件、剪贴板、窗口、系统权限、生产数据库、V1 main/PR #35。禁止真实进程启动、文件打开、重命名、桌面自动化、系统安装、提权和正式发布。
3. 为预览创建**非空合成目标工作空间**：目标记录/测试占位 `.exe`（若采用应用类型）仅位于临时目录且不是可运行真实程序；如要模拟已登记目录，必须在专属临时目录下创建并明确仅用于测试。注册/授权仅写本轮隔离 SQLite，不允许用电脑上的浏览器、编辑器等现成可执行程序来测试。不能为使测试好看而伪造 V1 `ready`/ `blocked` 判断。
4. 避免改变 CORE01 现有“两个空目标合成工作空间”的测试契约；可增加**明确启用的合成计划夹具选项**，或单独的 `--dev-plan-lab`（必须依赖 `--dev-isolated-db`）来创建非空目标，不能暗改既有默认数量与模式。
5. 屏幕数据使用**白名单 DTO**：仅显示稳定工作空间 ID 短码、已保存版本、目标类型与顺序、安全显示名称、V1 预检状态类别（ready/blocked/unknown 以实际结果为准）、本批“不会执行/等待用户审查”说明。不得传出原始 `target_path`、设备/错误文本中的用户路径、内部 authorization 对象、完整计划原始 repr。审计仍由 V1 服务写入**隔离库**；日志脱敏。
6. 预览是有数据库副作用的**有状态操作**，不是键入搜索时、进入页面时或页面刷新时自动触发的只读刷新。

## 3. 本批要完成的具体任务
A. 新建单独 `PlanPreviewAdapter`（名称可调整）和最窄 Qt bridge，集中持有一个当前 `WorkspaceLaunchPreview`，调用 V1 服务，不复制业务授权/SQL。确保本批不产生任何可执行 request 对象。严格校验工作空间稳定 ID、CORE01 已保存快照版本和当前版本一致，启用且至少一个目标。脏草稿可以预览**已保存版本**，但 UI 必须醒目显示“未保存草稿不在计划中”，不得自动保存或把草稿混入 V1 计划。

B. 仅在用户显式点击“生成启动前计划”时调用 `prepare_launch(..., expected_version=editor.version)`。版本过期/删除/禁用/空目标时清楚说明拒绝原因，不得在无计划时显示“正在授权/成功”。显示计划项前后顺序和真实的 V1 预检分类。若预检失败生成 blocked 项，不得说它已获授权。

C. **生命周期**：同一计划未解决时重复点击按钮不得重复生成多个 run/task；关闭预览、返回来源、用户明确取消或退出页面时调用 V1 的安全拒绝/取消机制，并核验 task 与 run 状态、逐项状态及审计。预览取消 ≠ 已执行操作的撤销。若取消结果无法核实，保留 `UNKNOWN / 需核查` 标识，不能清成“已取消”或静默重试。用户退出进程时应尽力收尾未处理的预览、保留状态说明；因临时库删除无法提供崩溃后的持续审计，须在报告明确这一实验限制。

D. 计划被取消或处理完毕后，不能重用旧 `run_id`/task_id 进行授权或执行。预览后配置版本变化、目标被停用/权限撤销时，提示当前计划可能过期并要求重新检查；**不得试图为真实执行建立授权桥接**。切页/搜索返回要保留 CORE02 的来源、查询与已保存草稿。

E. 失败处理：`prepare_launch` 在创建部分任务后报错时，仔细检查 task/run 及审计残留，不声称“完全无副作用”；对于不可恢复/状态未知情况显式封锁继续操作，仅保留可核查摘要。不能擅自复制 V1 SQL 或生成假的 `permission_audit`。

F. 界面：在现有工作空间页按第14轮“准备→预览→反馈”结构增加独立计划区和明确取消/核查反馈；**不得提供“确认执行”“启动”可用按钮**。如果显示禁用执行入口，应标注“CORE03 不接入执行”。不要新开第五张占位页。

## 4. 自动测试要求：以证据为准
- 标准执行：本机 Windows 普通用户，现有 Python 3.12/PySide6 6.8.3 虚拟环境。所有路径在 `TemporaryDirectory`；仅读合成夹具。
- 最少测试：空目标拒绝且不产生任务；已停用/已删除/版本冲突拒绝；脏草稿预览保存版；有且仅有一次显式预览生成 task/run/审计并处于 awaiting_authorization；逐项 ready/blocked 真实映射与路径不泄露；二次点击幂等；取消后 task/run 双侧 cancelled，且不可再次取消为“成功”伪造；用户关闭/切页处理；取消异常/提交不确定时显示 UNKNOWN；不生成有效授权令牌且没有任何启动/文件副作用；复用 CORE01/02 稳定 ID/焦点/查询；默认启动不初始化 V1。
- 测试可对 V1 `approve_launch` 的 `user_confirmed=True`、`execute_launch_request`、应用 launcher、`os.startfile` 等执行入口设置失败断言，证明无真实执行调用；若测试需要安全拒绝路径，只能 `user_confirmed=False`。
- Qt 程序性检查可使用 `QT_QPA_PLATFORM=offscreen` 并验证真实 `QQuickWindow`、状态绑定、UI 按钮禁用；**不可将其写成可见 Windows 真机人工验收**。本轮人工 GUI 仍为 NOT_RUN。
- 保留 CORE02-FIX01 后 V2 **60 项**测试、V1 快捷命令 **19 项**、V09 **80 项（30 个平台 skip）**的基线；补跑 V1 `tests/test_v03c.py` 相关回归（若环境不能运行，准确记录原因，不能宣称通过）。
- 保存失败复现、成功日志、跳过原因与完整命令，明确区分预览副作用、预览取消、真正启动（禁止）、崩溃后的清理局限。

## 5. 交付到 GitHub
- 新 Python 适配层、桥接、QML、自动测试、合成夹具及脱敏证据均提交至 `v2-core03-plan-preview`。
- 报告：`v2/construction/CORE03_PLAN_PREVIEW_REPORT.md`，应写明：真实调用哪些 V1 接口；临时 SQLite 产生哪些 task/run/audit；是否保持用户草稿/原搜索上下文；预览取消结果如何验证；本批未实现的执行、安全和发布功能。
- 以 `git diff --check`、Python 编译/单测、GitHub 远端回读 SHA 为基本交付标准。**不得合并 main、不得发布、不得替用户决定启用执行。**
- 最终回复用户必须区分：完成、测试通过、尚未测试、被安全限制的功能。不得把有预览副作用的步骤描述为“完全只读”。
