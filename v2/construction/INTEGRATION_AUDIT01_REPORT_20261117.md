# 掌灯 V2｜第一轮阶段集成审查（INTEGRATION-AUDIT01）

日期：2026-11-17  
审查性质：**GitHub 源码静态集成审查**。不是 Windows 真机复现、Qt 可见 GUI 验收或生产数据审计。  
审查基线：`v2-core04-task-history` @ `ff3c02aaa9d2bcbd4e6f6e42f0d0d398e5d60ec8`。  
V1 `main` 基线：`1b2fe97f697d04ca09b9af5c2d5e71e4d1da236a`。  

## 一、范围与阶段结论

本次对照 `v2/app/main.py`、`shell_bridge.py`、`workspace_core_bridge.py`、`command_nav_bridge.py`、`plan_preview_bridge.py`、`workspace_history_bridge.py`、`qml/App.qml`、`qml/pages/WorkspaceCorePage.qml`，以及 `domain/workspace_core.py`、`domain/command_navigation.py`、`domain/plan_preview.py`、`domain/workspace_history.py` 和相关离屏测试。

- 已阶段验收的 CORE01 配置安全写入、CORE02 稳定 ID 搜索、CORE03 隔离预览与取消、CORE04 只读历史和 FIX01 权限审计检查继续保留。
- 最新已提交 Windows 测试日志报告 V2 **100/100 PASS**；这是**提交者运行记录**，不是本次审查重新执行测试。人工 GUI 验收仍为 `NOT_RUN`。
- 审查发现**模块之间的状态协调缺口**，它们没有被各模块独立回归充分覆盖。本次没有修改应用代码；下述场景须由 Codex 先编写实际复现测试，不能把静态风险直接表述为已在 Windows 复现的失败。

## 二、发现

### IA-01｜P1｜工作空间切换与未解决计划未联动

**源码证据**
1. `WorkspaceCorePage.qml` 的工作空间行 `onClicked: workspaceCore.selectWorkspace(modelData.workspace_id)`。
2. `WorkspaceCoreBridge.selectWorkspace` 直接调用 `WorkspaceEditor.select_workspace`，未查询 CORE03 计划状态。
3. CORE02 `CommandNavigation.confirm_selection()` 也直接调用 `self.editor.select_workspace(workspace_id)`，构成另一条独立入口。
4. `PlanPreviewAdapter` 持有全局当前 `_preview`，在 `awaiting_authorization` 阶段阻止重复生成，但切换工作空间时不自动清除/结清旧空间的计划；QML 的计划区直接绑定 `planPreview.view`，不按 `workspaceCore.selectedId` 限定。
5. `WorkspaceCorePage.qml` 仅在 `Component.onDestruction` 调用 `planPreview.leavePage()`。**同页 A→B 切换不会触发组件销毁。**

**静态推导的待复现场景**：A 已生成待授权预览，无脏草稿时直接点击 B 或从 Ctrl+K 进入 B，编辑器可能已经选中 B，但计划区仍显示 A 的待授权计划，B 的生成按钮因 A 未结清而不可用。这不表示已经执行，但会造成归属混淆与操作受阻。

**建议产品语义**：未结清的 A 计划须有明确归属、用户可理解的提示。**默认阻止切换到 B，要求用户显式取消/核查 A**，不得暗中为切换调用 `prepare_launch`、批准或执行。取消核验成功后允许切换；切换后旧 A 的历史记录仍留在数据库，但不能继续以“当前 B 的预览”呈现。若取消状态 `UNKNOWN`，不得清空风险并宣称安全。

### IA-02｜P1｜计划变动后历史未自动刷新

**源码证据**
1. `PlanPreviewBridge.generate/cancelPlan/recheck` 仅 `self.changed.emit()`，不通知 `WorkspaceHistoryBridge`。
2. `WorkspaceCorePage.qml` 历史联动仅在 `Component.onCompleted` 和 `Connections{target:workspaceCore;onChanged}` 调用 `workspaceHistory.setWorkspaceId(workspaceCore.selectedId)`。
3. `WorkspaceHistoryAdapter.set_workspace_id()` 在 ID 与当前值相同时直接返回 `False`，**不读取新历史**。
4. 历史区独立存在 `刷新历史` 按钮。

**静态推导的待复现场景**：当前 A 的历史初始为空，在同一页面点击“生成计划”后，V1 task/run 已写入 SQLite，但历史列表仍为空；取消计划后亦不能自动展示新的 cancelled 状态，除非手动刷新或重建该页。不会伪造数据，但违背“可信反馈、任务接续”的 V2 目标。

**建议**：显式生成/取消/只读核查后，依据**本次动作是否影响历史记录**触发一次有界、只读、按当前工作空间 ID 的历史刷新。不在键入搜索、切页动画、重复 Qt changed 信号中多次查询；不引入新的 SQLite 写操作。

### IA-03｜P2｜交互状态多源，需统一窄协调边界

现有 ShellBridge、WorkspaceEditor、CommandNavigation、PlanPreviewAdapter、WorkspaceHistoryAdapter 分别有状态。暂不能认定整体设计错误，但跨模型流程由 QML 单点钩子加直接 Python 调用拼装，极易遗漏互斥、取消、历史反馈。应增加最小的“工作空间切换与计划生命周期”应用层协调入口或等价设计，**让侧栏列表选择与 Ctrl+K 选择遵守同一守卫**；不要重写 V1 TaskService/WorkspaceService、权限模型或存储事务。

### IA-04｜P2｜首页合成状态与真实实验状态分离

`ShellBridge` 始终加载合成 fixture，`HomePage.qml` 显示 fixture 的设备/运行概要（页面明确标注未接入）。在未来的产品整合过程中需替换为真实、有出处的状态读取；此项在本轮**不需要伪造接入**，继续标记未接入，不作为 FIX01 的功能扩张。

## 三、安全原则

- CORE03 的 `prepare_launch` 写 task/run/item/audit，不是只读查询；联动不得在搜索、选择或刷新时暗中创建计划。
- 预览取消必须通过 V1 `cancel`（或既有安全路径）核对 task/run/审计；未知情况不能冒充已取消。
- 保留 CORE04 只读历史边界与 `permission == workspace.launch` 检查，不重新扫描全表、也不优化前先改 V1。
- 任何测试仅用 `--dev-isolated-db --dev-plan-lab` 的临时 SQLite/非可运行合成目标；不得接触用户文件、真实数据库、真实 launcher、系统授权。
- V1 `main`、`src/` 不改；V2 UI 技术栈继续候选，禁止发布与自动合并。

## 四、下一步

在 `v2-integration-fix01` 隔离分支执行 `INTEGRATION_FIX01_CODEX_TASK_20261117.md`，优先用联合状态测试证实/反驳 IA-01、IA-02，再做最小修复。不得把本份静态审查当作已经完成修复的交付。保留 V2 100 项基线与 V1 对应回归，人工 GUI `NOT_RUN`。
