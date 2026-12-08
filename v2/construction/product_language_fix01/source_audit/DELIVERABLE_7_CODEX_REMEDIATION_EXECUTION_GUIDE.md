# 交付物 7：可供 Codex 集中施工的整改建议与执行方案

本方案仅供总控审定批准后作为 Codex 施工输入。本轮排查未修改任何代码，以下仅提供最小风险、高可验收的分波次施工路线图。

---

## 一、施工铁律与绝对红线

1. **严禁破坏实验/演示模式显式标识（原 `ENG-023`）**：所有文案收口必须按 `sessionMode === "product"`（或显式 `persistentMode`）与 `--demo-shell` / `--dev-*` 分流，确保演示与临时实验模式继续明确告知非正式边界。
2. **严禁删减安全边界或粉饰未开放能力**：`FILE-CORE03` 必须继续保持锁定并明确说明“暂未开放、不修改文件”；`UNKNOWN` 必须译为“结果待核对”且保留“不自动重试”；取消不得暗示回滚。
3. **严禁碰触脆弱正则陷阱**：修改 `workflow_center_lab.py` 的“已读取 N 条隔离工作流配置”前，**必须同步解除 `WorkflowCenterPage.qml:152` 的正则解析耦合**（改为直接读结构化 `workflowBridge.listReadCount`），否则会导致工作流空态误判为 `unverified` / `mismatch`！
4. **尊重冻结 V1 与 Pin 治理边界**：`PLA-021` 优先在 V2 适配层（`v2/app/`）做底层异常友好翻译，除非总控明确授权，否则不改动冻结的 `src/super_brain/`；任何施工仍须同步输出只读 Pin 影响清单，禁止擅自改正式测试或同步 Pin。

---

## 二、建议分 3 个波次集中施工（由高危到中低危）

### 波次 1（P1 安全语义与高危暴露清零 — 建议最高优先级）
- **目标编号**：`PLA-001`～`PLA-006` + `PLS-001`～`PLS-003`
- **核心改动文件**：
  1. `v2/app/shell_bridge.py`（按 `session_mode` 初始化状态，解决 `PLA-002` / `PLS-001`）
  2. `v2/app/qml/App.qml`（区分持久化与临时实验关窗弹窗，解决 `PLA-001` / `PLS-002`，同时格式化 `unknown` / `not_started`）
  3. `v2/app/skill_catalog_bridge.py`、`v2/app/domain/automation_persistent_lab.py`、`v2/app/domain/window_switch_lab.py`、`v2/app/domain/command_navigation.py`（清除 `FILE-CORE03`、`REALUSE04`、`本批`、`SkillRegistry`）
  4. `v2/app/qml/pages/ClipboardPage.qml`（移除“请勿在验收时读取真实私人内容”与 `1,000,000 字节`）
  5. `v2/tools/migrate_profile_gui.py`（补全授权重置与备份含私人资料隐私告知、中文状态映射、友好容量与关闭提示，解决 `PLA-005` / `PLS-003`）
  6. `packaging/windows/v2/Install-V2.ps1`、`Uninstall-V2.ps1`、`README.md`（中文化安装/卸载提示并移除 `DEF-14 候选`，解决 `PLA-003` / `PLA-006`）

### 波次 2（P1 核心业务页“隔离实验 / 临时库”清零 + 结构化展示映射）
- **目标编号**：`PLA-007`～`PLA-013` + `PLS-004`、`PLS-005`、`PLS-006`
- **核心改动文件**：
  1. **设备 4 面板及桥接**：`DeviceLivePanel.qml`、`DeviceTrendsPanel.qml`、`DeviceHealthPanel.qml`、`DeviceSelfCheckPanel.qml`、`device_monitor_bridge.py`、`device_core04_bridge.py`、`device_history_bridge.py`、`domain/device_core04.py`、`domain/device_monitor.py`
  2. **工作空间与首页**：`HomePage.qml`（修复第 134 行 `SQLite -> 本地数据`）、`WorkspaceCorePage.qml`、`domain/persistent_app_workspace.py`、`workspace_core_bridge.py`、`workspace_execution_bridge.py`、`domain/workspace_core.py`
  3. **应用与窗口**：`AppsPage.qml`、`WindowSwitchPage.qml`、`domain/application_direct_launch.py`、`domain/window_switch_lab.py`
  4. **自动化与工作流**：`AutomationPage.qml`（格式化 `record_event`）、`WorkflowCenterPage.qml`（解除第 152 行正则耦合 + 修复 5 行 `Boolean(...)` 警告）、`domain/automation_rule_lab.py`、`domain/workflow_center_lab.py`
  5. **设置页**：`SettingsPage.qml`（更新过时重命名预览描述、统一收敛 `V1`/`V2 专属`）

### 波次 3（P2/P3 统一术语、原始 JSON/单位/UTC 与后端异常翻译收口）
- **目标编号**：`PLA-014`～`PLA-022`
- **核心改动文件**：
  1. `PersonalSkillsPage.qml`、`domain/personal_skill_lab.py`、`SkillsCatalogPage.qml`
  2. `CoordinationPage.qml`（替换 `JSON.stringify` 为中文条件标签、本地化时间与去除 `结果 JSON`/`V1`）
  3. `FeatureCatalog.js`、`AllFeaturesPage.qml`（更新 4 处描述文本，不动 43 项 ID 与状态逻辑）
  4. `PersonalKnowledgePage.qml`、`FilesPage.qml`、`TrendLineChart.qml`（容量单位 KB/MB 化、本机时区格式化）
  5. `FavoritesPage.qml`、`domain/favorites.py`、`PlaceholderPage.qml`、V2 异常友好包装映射层（`PLA-020`/`PLA-021`/`PLA-022`）

---

## 三、施工后独立复审验收标准（建议纳入后续施工令）

1. **真实 Qt 6.8.3 正式装配零回归扫描**：遍历 17 路由 + 子面板 + 全部弹窗 + `MigrationDialog`，正式模式零出现 `FILE-CORE03`、`REALUSE04`、`DEF-14`、`本批`、`验收时`、`隔离实验`、`临时隔离数据库`、`合成窗口`、`SQLite`、`QML`、`TaskService`、`SkillRegistry`、`HWND`、`PID`、`UNKNOWN`、`record_event`、`not_started`、`migrated`、`KiB`、`JSON.stringify` 原始对象。
2. **安全守卫与模式边界双验证**：`--demo-shell` 与 `--dev-*` 仍保留明确演示/实验标识；`UNKNOWN` 关窗拦截与 `FILE-CORE03 LOCKED` 100% 保持有效；`WorkflowCenterPage` 空列表一致性检测零回归。
3. **测试合同冲突登记**：提前识别旧测试中直接断言中文状态文案的用例（如 `test_gui_closure01.py` 等），按既有只读 Pin 治理纪律统一登记，不私改正式测试或 Pin。
