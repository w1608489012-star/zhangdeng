# DEF-09 原 75 文件语言责任处置矩阵

此表保留 Google 原始 24 个 QML/JS + 51 个 Python 文件责任。`FIXED_CANDIDATE` 仅表示本轮存在直接显示层/适配层源码变更；不等于 Qt6 原生验收或总控关闭。未变更文件明示为未验证，不推断已清理。

| # | 原责任文件 | 原审计净命中 | 原审计判定 | 责任迁移/备注 | 本轮变更 | 本轮处置 |
|---:|---|---:|---|---|---|---|
| 1 | `v2/app/qml/pages/WorkspaceCorePage.qml` | 45 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022 | 是 | FIXED_CANDIDATE；待 Qt6 可见运行与原生验收 |
| 2 | `v2/app/qml/pages/SettingsPage.qml` | 28 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022 | 是 | FIXED_CANDIDATE；待 Qt6 可见运行与原生验收 |
| 3 | `v2/app/qml/pages/AppsPage.qml` | 28 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022 | 是 | FIXED_CANDIDATE；待 Qt6 可见运行与原生验收 |
| 4 | `v2/app/qml/pages/CoordinationPage.qml` | 10 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022 | 是 | FIXED_CANDIDATE；待 Qt6 可见运行与原生验收 |
| 5 | `v2/app/qml/pages/WorkflowCenterPage.qml` | 17 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022 | 是 | FIXED_CANDIDATE；待 Qt6 可见运行与原生验收 |
| 6 | `v2/app/qml/pages/AutomationPage.qml` | 16 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022 | 是 | FIXED_CANDIDATE；待 Qt6 可见运行与原生验收 |
| 7 | `v2/app/qml/pages/HomePage.qml` | 4 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022 | 是 | FIXED_CANDIDATE；待 Qt6 可见运行与原生验收 |
| 8 | `v2/app/qml/pages/FilesPage.qml` | 11 | 部分整改（正式只读预览分支已收口，仍有残留） | 归入 `PLA-018` / `PLA-020 | 是 | FIXED_CANDIDATE；待 Qt6 可见运行与原生验收 |
| 9 | `v2/app/qml/pages/DeviceHealthPanel.qml` | 5 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022 | 是 | FIXED_CANDIDATE；待 Qt6 可见运行与原生验收 |
| 10 | `v2/app/qml/pages/PersonalKnowledgePage.qml` | 12 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022 | 是 | FIXED_CANDIDATE；待 Qt6 可见运行与原生验收 |
| 11 | `v2/app/qml/pages/PersonalSkillsPage.qml` | 10 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022 | 是 | FIXED_CANDIDATE；待 Qt6 可见运行与原生验收 |
| 12 | `v2/app/qml/App.qml` | 10 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022 | 是 | FIXED_CANDIDATE；待 Qt6 可见运行与原生验收 |
| 13 | `v2/app/qml/pages/WindowSwitchPage.qml` | 8 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022 | 是 | FIXED_CANDIDATE；待 Qt6 可见运行与原生验收 |
| 14 | `v2/app/qml/pages/DeviceTrendsPanel.qml` | 7 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022 | 是 | FIXED_CANDIDATE；待 Qt6 可见运行与原生验收 |
| 15 | `v2/app/qml/pages/FeatureCatalog.js` | 7 | 状态逻辑已整改；描述文案仍有残留 | DEF-09 + CENTRAL-FIX01 已闭环 43 项状态分类；残余文案归入 `PLA-017 | 是 | FIXED_CANDIDATE；待 Qt6 可见运行与原生验收 |
| 16 | `v2/app/qml/pages/WorkspacePage.qml` | 2 | 仅演示模式加载（保留 `ENG-023` 红线） | 保持演示标识，不混入正式模式（`PLA-022`） | 否 | VERIFIED_STATIC；仅演示路由及明确模式标识须保留；本轮未运行 |
| 17 | `v2/app/qml/components/TrendLineChart.qml` | 2 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022 | 是 | FIXED_CANDIDATE；待 Qt6 可见运行与原生验收 |
| 18 | `v2/app/qml/pages/AllFeaturesPage.qml` | 8 | 状态逻辑已整改；描述文案仍有残留 | DEF-09 + CENTRAL-FIX01 已闭环 43 项状态分类；残余文案归入 `PLA-017 | 是 | FIXED_CANDIDATE；待 Qt6 可见运行与原生验收 |
| 19 | `v2/app/qml/pages/DeviceSelfCheckPanel.qml` | 1 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022 | 是 | FIXED_CANDIDATE；待 Qt6 可见运行与原生验收 |
| 20 | `v2/app/qml/pages/PlaceholderPage.qml` | 2 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022 | 是 | FIXED_CANDIDATE；待 Qt6 可见运行与原生验收 |
| 21 | `v2/app/qml/pages/SkillsCatalogPage.qml` | 2 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022 | 是 | FIXED_CANDIDATE；待 Qt6 可见运行与原生验收 |
| 22 | `v2/app/qml/pages/ClipboardPage.qml` | 2 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022 | 是 | FIXED_CANDIDATE；待 Qt6 可见运行与原生验收 |
| 23 | `v2/app/qml/pages/DeviceLivePanel.qml` | 1 | 仍有用户可见残留（待集中整改） | 已全量纳入 `PLA-001`～`PLA-022 | 是 | FIXED_CANDIDATE；待 Qt6 可见运行与原生验收 |
| 24 | `v2/app/qml/pages/QuickControlPage.qml` | 0 | 已清理（0 残留） | 当前扫描 0 命中 | 否 | VERIFIED_STATIC；承接原审计零命中结论；本轮未重新运行 |
| 1 | `v2/app/domain/workflow_center_lab.py` | 88 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 2 | `v2/app/domain/automation_rule_lab.py` | 78 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 是 | FIXED_CANDIDATE；待 Qt6 可见运行与原生验收 |
| 3 | `v2/app/domain/window_switch_lab.py` | 81 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 4 | `v2/app/domain/workspace_history.py` | 15 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 5 | `v2/app/domain/personal_skill_lab.py` | 54 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 6 | `v2/app/domain/personal_knowledge_lab.py` | 53 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 7 | `v2/app/domain/application_catalog.py` | 51 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 8 | `v2/app/domain/application_execution_lab.py` | 47 | 混合：含实验分支合法标识 + 正式共享残留 | 保留 `--dev-*` 标识，正式路径文案归入 `PLA-008`/`PLA-009 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 9 | `v2/app/domain/automation_persistent_lab.py` | 46 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 10 | `v2/app/domain/workspace_execution_lab.py` | 42 | 混合：含实验分支合法标识 + 正式共享残留 | 保留 `--dev-*` 标识，正式路径文案归入 `PLA-008`/`PLA-009 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 11 | `v2/app/domain/file_search.py` | 39 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 是 | FIXED_CANDIDATE；待 Qt6 可见运行与原生验收 |
| 12 | `v2/app/domain/user_application_workspace_lab.py` | 37 | 混合：含实验分支合法标识 + 正式共享残留 | 保留 `--dev-*` 标识，正式路径文案归入 `PLA-008`/`PLA-009 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 13 | `v2/app/shell_bridge.py` | 39 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 是 | FIXED_CANDIDATE；待 Qt6 可见运行与原生验收 |
| 14 | `v2/app/domain/plan_preview.py` | 30 | 混合：含实验分支合法标识 + 正式共享残留 | 保留 `--dev-*` 标识，正式路径文案归入 `PLA-008`/`PLA-009 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 15 | `v2/app/domain/application_direct_launch.py` | 29 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 16 | `v2/app/domain/automation_once_schedule_lab.py` | 29 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 17 | `v2/app/domain/data_migration.py` | 28 | 授权安全逻辑已于 REVIEW03 闭环；提示词仍有工程化表述 | 异常/提示工程词归入 `PLA-005` / `PLA-021 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 18 | `v2/app/domain/application_launch_preview.py` | 23 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 19 | `v2/app/workspace_core_bridge.py` | 24 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 20 | `v2/app/device_core04_bridge.py` | 14 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 21 | `v2/app/domain/scenario_insight_lab.py` | 16 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 22 | `v2/app/domain/application_task_facts.py` | 20 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 23 | `v2/app/domain/workspace_core.py` | 19 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 24 | `v2/app/domain/favorites.py` | 13 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 是 | FIXED_CANDIDATE；待 Qt6 可见运行与原生验收 |
| 25 | `v2/app/domain/file_rename_preview.py` | 14 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 26 | `v2/app/scenario_insight_bridge.py` | 14 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 27 | `v2/app/domain/command_navigation.py` | 13 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 是 | FIXED_CANDIDATE；待 Qt6 可见运行与原生验收 |
| 28 | `v2/app/device_monitor_bridge.py` | 12 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 29 | `v2/app/domain/file_task_history.py` | 9 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 30 | `v2/app/skill_catalog_bridge.py` | 10 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 是 | FIXED_CANDIDATE；待 Qt6 可见运行与原生验收 |
| 31 | `v2/app/workspace_execution_bridge.py` | 8 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 32 | `v2/app/domain/settings_preferences.py` | 6 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 是 | FIXED_CANDIDATE；待 Qt6 可见运行与原生验收 |
| 33 | `v2/app/domain/device_history_cleanup.py` | 7 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 34 | `v2/app/main.py` | 13 | 主要为 CLI/内部启动与停机信息 | 区分 CLI 帮助与正式用户可见弹窗；纯内部日志保留 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 35 | `v2/app/device_history_bridge.py` | 6 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 36 | `v2/app/domain/automation_once_schedule.py` | 6 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 37 | `v2/app/domain/registered_application_windows.py` | 5 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 38 | `v2/app/clipboard_read_bridge.py` | 6 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 39 | `v2/app/domain/device_core04.py` | 5 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 40 | `v2/app/domain/device_monitor.py` | 3 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 41 | `v2/app/deferred_device_shutdown.py` | 2 | 主要为 CLI/内部启动与停机信息 | 区分 CLI 帮助与正式用户可见弹窗；纯内部日志保留 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 42 | `v2/app/domain/automation_persistent_schedule.py` | 4 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 43 | `v2/app/domain/persistent_app_workspace.py` | 8 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 44 | `v2/app/domain/workflow_manual_run.py` | 2 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 45 | `v2/app/domain/workspace_state.py` | 4 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 46 | `v2/app/application_catalog_bridge.py` | 0 | 已清理（0 残留） | 当前 AST 扫描 0 命中 | 否 | VERIFIED_STATIC；承接原审计零命中结论；本轮未重新运行 |
| 47 | `v2/app/application_execution_lab_bridge.py` | 1 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 48 | `v2/app/file_search_bridge.py` | 1 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 49 | `v2/app/plan_preview_bridge.py` | 1 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 50 | `v2/app/workflow_center_bridge.py` | 3 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |
| 51 | `v2/app/workspace_history_bridge.py` | 1 | 仍有状态/提示文案残留（待集中整改） | 已纳入对应 `PLA-*` 责任项 | 否 | UNVERIFIED；文件未变更，本轮无 Qt6 运行证据 |

原表行数：75。本轮候选文件：36；本表中的75项逐项保留。
