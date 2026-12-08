# 交付物 4：原 DEF-09 语言责任迁移与覆盖矩阵（24 QML/JS + 51 Python = 75 文件全量追溯）

说明：基线源自 `FINAL-BATCH05-FULL-PRODUCT-INTEGRATION-AUDIT01`（`DELIVERABLE_H` 与 `evidence/engineering_language_raw_scan.json`）。需要说明的是：原 AUDIT01 统计口径为多类别叠加计数，本轮 AST/字面量口径自动排除了 docstring、SQL 与纯内部调试日志，因此两列计数体现的是“基线档案分布 vs 当前用户可见净残留”。

## 一、总体追溯摘要

- **原 DEF-09 24 个 QML/JS 文件**：100% 全部存在并复查；其中 **1** 个已归零（`QuickControlPage.qml`）、**1** 个属纯演示页保留红线（`WorkspacePage.qml`）、**2** 个已完成状态逻辑整改但仍有残余文案（`AllFeaturesPage.qml`、`FeatureCatalog.js`）、其余 **20** 个正式页面/组件仍有待集中清理的用户可见工程语言。
- **原 DEF-09 51 个 Python 模块**：100% 全部存在并复查；其中 **1** 个已归零（`application_catalog_bridge.py`）、**50** 个仍有待分流或收口的状态/异常文案（含少数纯 CLI/内部停机日志项已明确区分）。
- **超越 75 文件上限的新增覆盖**：
  - 额外扫描 **33** 个 QML/JS 组件文件（全部确认无新增工程语言暴露，合计覆盖全部 **57** 个 QML/JS 文件）；
  - 额外扫描 **20** 个 V2 Python 产品模块（合计 **71** 个，其中 `2` 个模块存在新增命中，如 `v2/app/domain/workspace_associations.py, v2/app/session_lifecycle.py`）；
  - 额外全量扫描 **63** 个 V1 后端模块（`src/super_brain/`，命中 **30** 个模块 `114` 处，归入 `PLA-003`/`PLA-018`/`PLA-021`）；
  - 额外审查 **5** 个交付与迁移文件（`v2/tools/migrate_profile_gui.py`、`packaging/windows/v2/Install-V2.ps1`、`Uninstall-V2.ps1`、`build_v2_package.ps1`、`README.md`，检出高危 `PLA-003`、`PLA-005`、`PLA-006`）。

---

## 二、原 DEF-09 24 个 QML/JS 文件逐项追溯表

| # | 文件路径 | AUDIT01 基线计数 | 当前净命中 | 现状判定 | 迁移归属与备注 |
|---|---|---:|---:|---|---|
| 1 | `v2/app/qml/pages/WorkspaceCorePage.qml` | 86 | 45 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022` |
| 2 | `v2/app/qml/pages/SettingsPage.qml` | 66 | 28 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022` |
| 3 | `v2/app/qml/pages/AppsPage.qml` | 60 | 28 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022` |
| 4 | `v2/app/qml/pages/CoordinationPage.qml` | 44 | 10 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022` |
| 5 | `v2/app/qml/pages/WorkflowCenterPage.qml` | 38 | 17 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022` |
| 6 | `v2/app/qml/pages/AutomationPage.qml` | 36 | 16 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022` |
| 7 | `v2/app/qml/pages/HomePage.qml` | 28 | 4 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022` |
| 8 | `v2/app/qml/pages/FilesPage.qml` | 24 | 11 | 部分整改（正式只读预览分支已收口，仍有残留） | 归入 `PLA-018` / `PLA-020` |
| 9 | `v2/app/qml/pages/DeviceHealthPanel.qml` | 20 | 5 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022` |
| 10 | `v2/app/qml/pages/PersonalKnowledgePage.qml` | 20 | 12 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022` |
| 11 | `v2/app/qml/pages/PersonalSkillsPage.qml` | 20 | 10 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022` |
| 12 | `v2/app/qml/App.qml` | 18 | 10 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022` |
| 13 | `v2/app/qml/pages/WindowSwitchPage.qml` | 16 | 8 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022` |
| 14 | `v2/app/qml/pages/DeviceTrendsPanel.qml` | 14 | 7 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022` |
| 15 | `v2/app/qml/pages/FeatureCatalog.js` | 10 | 7 | 状态逻辑已整改；描述文案仍有残留 | DEF-09 + CENTRAL-FIX01 已闭环 43 项状态分类；残余文案归入 `PLA-017` |
| 16 | `v2/app/qml/pages/WorkspacePage.qml` | 10 | 2 | 仅演示模式加载（保留 `ENG-023` 红线） | 保持演示标识，不混入正式模式（`PLA-022`） |
| 17 | `v2/app/qml/components/TrendLineChart.qml` | 6 | 2 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022` |
| 18 | `v2/app/qml/pages/AllFeaturesPage.qml` | 6 | 8 | 状态逻辑已整改；描述文案仍有残留 | DEF-09 + CENTRAL-FIX01 已闭环 43 项状态分类；残余文案归入 `PLA-017` |
| 19 | `v2/app/qml/pages/DeviceSelfCheckPanel.qml` | 6 | 1 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022` |
| 20 | `v2/app/qml/pages/PlaceholderPage.qml` | 4 | 2 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022` |
| 21 | `v2/app/qml/pages/SkillsCatalogPage.qml` | 4 | 2 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022` |
| 22 | `v2/app/qml/pages/ClipboardPage.qml` | 2 | 2 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022` |
| 23 | `v2/app/qml/pages/DeviceLivePanel.qml` | 2 | 1 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022` |
| 24 | `v2/app/qml/pages/QuickControlPage.qml` | 2 | 0 | 已清理（0 残留） | 当前扫描 0 命中 |

---

## 三、原 DEF-09 51 个 Python 模块逐项追溯表

| # | 文件路径 | AUDIT01 基线计数 | 当前 AST 净命中 | 现状判定 | 迁移归属与备注 |
|---|---|---:|---:|---|---|
| 1 | `v2/app/domain/workflow_center_lab.py` | 172 | 88 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 2 | `v2/app/domain/automation_rule_lab.py` | 154 | 78 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 3 | `v2/app/domain/window_switch_lab.py` | 146 | 81 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 4 | `v2/app/domain/workspace_history.py` | 144 | 15 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 5 | `v2/app/domain/personal_skill_lab.py` | 108 | 54 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 6 | `v2/app/domain/personal_knowledge_lab.py` | 98 | 53 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 7 | `v2/app/domain/application_catalog.py` | 88 | 51 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 8 | `v2/app/domain/application_execution_lab.py` | 84 | 47 | 混合：含实验分支合法标识 + 正式共享残留 | 保留 `--dev-*` 标识，正式路径文案归入 `PLA-008`/`PLA-009` |
| 9 | `v2/app/domain/automation_persistent_lab.py` | 80 | 46 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 10 | `v2/app/domain/workspace_execution_lab.py` | 80 | 42 | 混合：含实验分支合法标识 + 正式共享残留 | 保留 `--dev-*` 标识，正式路径文案归入 `PLA-008`/`PLA-009` |
| 11 | `v2/app/domain/file_search.py` | 78 | 39 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 12 | `v2/app/domain/user_application_workspace_lab.py` | 74 | 37 | 混合：含实验分支合法标识 + 正式共享残留 | 保留 `--dev-*` 标识，正式路径文案归入 `PLA-008`/`PLA-009` |
| 13 | `v2/app/shell_bridge.py` | 68 | 39 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 14 | `v2/app/domain/plan_preview.py` | 60 | 30 | 混合：含实验分支合法标识 + 正式共享残留 | 保留 `--dev-*` 标识，正式路径文案归入 `PLA-008`/`PLA-009` |
| 15 | `v2/app/domain/application_direct_launch.py` | 58 | 29 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 16 | `v2/app/domain/automation_once_schedule_lab.py` | 52 | 29 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 17 | `v2/app/domain/data_migration.py` | 50 | 28 | 授权安全逻辑已于 REVIEW03 闭环；提示词仍有工程化表述 | 异常/提示工程词归入 `PLA-005` / `PLA-021` |
| 18 | `v2/app/domain/application_launch_preview.py` | 48 | 23 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 19 | `v2/app/workspace_core_bridge.py` | 48 | 24 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 20 | `v2/app/device_core04_bridge.py` | 42 | 14 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 21 | `v2/app/domain/scenario_insight_lab.py` | 40 | 16 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 22 | `v2/app/domain/application_task_facts.py` | 38 | 20 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 23 | `v2/app/domain/workspace_core.py` | 38 | 19 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 24 | `v2/app/domain/favorites.py` | 36 | 13 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 25 | `v2/app/domain/file_rename_preview.py` | 28 | 14 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 26 | `v2/app/scenario_insight_bridge.py` | 28 | 14 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 27 | `v2/app/domain/command_navigation.py` | 26 | 13 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 28 | `v2/app/device_monitor_bridge.py` | 24 | 12 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 29 | `v2/app/domain/file_task_history.py` | 22 | 9 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 30 | `v2/app/skill_catalog_bridge.py` | 20 | 10 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 31 | `v2/app/workspace_execution_bridge.py` | 18 | 8 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 32 | `v2/app/domain/settings_preferences.py` | 16 | 6 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 33 | `v2/app/domain/device_history_cleanup.py` | 14 | 7 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 34 | `v2/app/main.py` | 14 | 13 | 主要为 CLI/内部启动与停机信息 | 区分 CLI 帮助与正式用户可见弹窗；纯内部日志保留 |
| 35 | `v2/app/device_history_bridge.py` | 12 | 6 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 36 | `v2/app/domain/automation_once_schedule.py` | 12 | 6 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 37 | `v2/app/domain/registered_application_windows.py` | 10 | 5 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 38 | `v2/app/clipboard_read_bridge.py` | 8 | 6 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 39 | `v2/app/domain/device_core04.py` | 6 | 5 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 40 | `v2/app/domain/device_monitor.py` | 6 | 3 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 41 | `v2/app/deferred_device_shutdown.py` | 4 | 2 | 主要为 CLI/内部启动与停机信息 | 区分 CLI 帮助与正式用户可见弹窗；纯内部日志保留 |
| 42 | `v2/app/domain/automation_persistent_schedule.py` | 4 | 4 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 43 | `v2/app/domain/persistent_app_workspace.py` | 4 | 8 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 44 | `v2/app/domain/workflow_manual_run.py` | 4 | 2 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 45 | `v2/app/domain/workspace_state.py` | 4 | 4 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 46 | `v2/app/application_catalog_bridge.py` | 2 | 0 | 已清理（0 残留） | 当前 AST 扫描 0 命中 |
| 47 | `v2/app/application_execution_lab_bridge.py` | 2 | 1 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 48 | `v2/app/file_search_bridge.py` | 2 | 1 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 49 | `v2/app/plan_preview_bridge.py` | 2 | 1 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 50 | `v2/app/workflow_center_bridge.py` | 2 | 3 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
| 51 | `v2/app/workspace_history_bridge.py` | 2 | 1 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 |
