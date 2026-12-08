# 26 页面、43 稳定入口与 42 弹窗静态核查矩阵

判定口径：本轮未运行 Qt6/PySide6 界面。静态核对源文件差异、入口 ID、路由文字和对象身份；页面可见状态、鼠标键盘、主题、焦点及弹窗交互均为 `ENV-BLOCKED / NOT RUN`，不以旧截图作为本轮通过证据。

## 26 项页面责任

| # | 页面 / 视图 | 路由 | 核心文件 | 本轮静态核对 | Qt6 运行验收 | 责任 |
|---:|---|---|---|---|---|---|
| 1 | 工作台（一级导航 #1） | `home` | `HomePage.qml` | 源码文案与模式分支已纳入候选；入口身份未改 | ENV-BLOCKED / 未运行 | PLA-002, PLA-008, PLA-020 |
| 2 | 工作空间（一级导航 #2） | `workspace` | `WorkspaceCorePage.qml` | 源码文案与模式分支已纳入候选；入口身份未改 | ENV-BLOCKED / 未运行 | PLA-001, PLA-008, PLA-020 |
| 3 | 演示工作空间（仅 `--demo-shell`） | `workspace (demo)` | `WorkspacePage.qml` | 源码文案与模式分支已纳入候选；入口身份未改 | ENV-BLOCKED / 未运行 | PLA-022（保护红线） |
| 4 | 常用入口 / 收藏 | `favorites` | `FavoritesPage.qml` | 源码文案与模式分支已纳入候选；入口身份未改 | ENV-BLOCKED / 未运行 | PLA-013, PLA-020 |
| 5 | 剪贴板文本 | `clipboard` | `ClipboardPage.qml` | 源码文案与模式分支已纳入候选；入口身份未改 | ENV-BLOCKED / 未运行 | PLA-004, PLA-018 |
| 6 | 文件工具（一级导航 #3） | `files` | `FilesPage.qml` | 源码文案与模式分支已纳入候选；入口身份未改 | ENV-BLOCKED / 未运行 | PLA-018, PLA-020 |
| 7 | 设备档案容器页 | `device` | `DevicePage.qml` | 源码文案与模式分支已纳入候选；入口身份未改 | ENV-BLOCKED / 未运行 | PLA-007 |
| 8 | 设备 · 实时监测面板 | `device/live` | `DeviceLivePanel.qml` | 源码文案与模式分支已纳入候选；入口身份未改 | ENV-BLOCKED / 未运行 | PLA-007 |
| 9 | 设备 · 历史趋势面板 | `device/trends` | `DeviceTrendsPanel.qml + TrendLineChart.qml` | 源码文案与模式分支已纳入候选；入口身份未改 | ENV-BLOCKED / 未运行 | PLA-007, PLA-019 |
| 10 | 设备 · 健康记录面板 | `device/health` | `DeviceHealthPanel.qml` | 源码文案与模式分支已纳入候选；入口身份未改 | ENV-BLOCKED / 未运行 | PLA-007, PLA-019 |
| 11 | 设备 · 本地自检与报告面板 | `device/self-check` | `DeviceSelfCheckPanel.qml` | 源码文案与模式分支已纳入候选；入口身份未改 | ENV-BLOCKED / 未运行 | PLA-007 |
| 12 | 应用与权限页 | `apps` | `AppsPage.qml` | 源码文案与模式分支已纳入候选；入口身份未改 | ENV-BLOCKED / 未运行 | PLA-009 |
| 13 | 运行窗口页 | `running-windows` | `WindowSwitchPage.qml` | 源码文案与模式分支已纳入候选；入口身份未改 | ENV-BLOCKED / 未运行 | PLA-003, PLA-010 |
| 14 | 通用技能目录页 | `skills-catalog` | `SkillsCatalogPage.qml` | 源码文案与模式分支已纳入候选；入口身份未改 | ENV-BLOCKED / 未运行 | PLA-003, PLA-015 |
| 15 | 自动化规则中心（一级导航 #4） | `automation` | `AutomationPage.qml` | 源码文案与模式分支已纳入候选；入口身份未改 | ENV-BLOCKED / 未运行 | PLA-001, PLA-003, PLA-011, PLA-018 |
| 16 | 工作流中心 · 配置列表 | `workflow-center/workflows` | `WorkflowCenterPage.qml` | 源码文案与模式分支已纳入候选；入口身份未改 | ENV-BLOCKED / 未运行 | PLA-001, PLA-012, PLS-006 |
| 17 | 工作流中心 · 编辑器 | `workflow-center/editor` | `WorkflowCenterPage.qml` | 源码文案与模式分支已纳入候选；入口身份未改 | ENV-BLOCKED / 未运行 | PLA-012 |
| 18 | 协调与洞察页（任务/洞察/主动/情境） | `coordination` | `CoordinationPage.qml` | 源码文案与模式分支已纳入候选；入口身份未改 | ENV-BLOCKED / 未运行 | PLA-016 |
| 19 | 快捷控制页 | `quick-control` | `QuickControlPage.qml` | 源码文案与模式分支已纳入候选；入口身份未改 | ENV-BLOCKED / 未运行 | 无 |
| 20 | 私人资料库 · 闪记（一级导航 #5） | `personal-knowledge` | `PersonalKnowledgePage.qml` | 源码文案与模式分支已纳入候选；入口身份未改 | ENV-BLOCKED / 未运行 | PLA-001, PLA-018, PLA-020 |
| 21 | 私人资料库 · 本地文本索引 | `personal-knowledge/index` | `PersonalKnowledgePage.qml` | 源码文案与模式分支已纳入候选；入口身份未改 | ENV-BLOCKED / 未运行 | PLA-018, PLA-020, PLA-021 |
| 22 | 个人技能卡页与编辑器 | `personal-skills` | `PersonalSkillsPage.qml` | 源码文案与模式分支已纳入候选；入口身份未改 | ENV-BLOCKED / 未运行 | PLA-003, PLA-014 |
| 23 | 全部工具目录页（一级导航 #6） | `all` | `AllFeaturesPage.qml + FeatureCatalog.js` | 源码文案与模式分支已纳入候选；入口身份未改 | ENV-BLOCKED / 未运行 | PLA-017 |
| 24 | 独立设置与状态页 | `settings` | `SettingsPage.qml` | 源码文案与模式分支已纳入候选；入口身份未改 | ENV-BLOCKED / 未运行 | PLA-013, PLA-020, PLS-004 |
| 25 | 通用兜底占位页 | `placeholder` | `PlaceholderPage.qml` | 源码文案与模式分支已纳入候选；入口身份未改 | ENV-BLOCKED / 未运行 | PLA-022 |
| 26 | 应用主壳层（四次元口袋/侧边栏/顶栏/Ctrl+K/全局弹窗） | `App Shell` | `App.qml + Sidebar.qml + TopBar.qml + command_navigation.py` | 源码文案与模式分支已纳入候选；入口身份未改 | ENV-BLOCKED / 未运行 | PLA-001, PLA-002, PLA-003, PLA-017, PLA-020 |

## 43 项稳定入口

| # | 稳定 ID | 名称 | 路由 | 本轮核验 | 运行验收 |
|---:|---|---|---|---|---|
| 1 | `home` | 本机工作台 | `home` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 2 | `navigation` | 导航与功能目录 | `all` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 3 | `quick-commands` | 快捷命令 | `commands` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 4 | `quick-control` | 快捷控制 | `quick-control` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 5 | `workspace-clipboard` | 工作空间与剪贴板 | `workspace` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 6 | `workspace-clipboard-text` | 剪贴板文本 | `clipboard` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 7 | `workspace-favorite-add` | 添加常用入口 | `favorites` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 8 | `workspace-favorites` | 常用入口 | `favorites` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 9 | `workspace-launch-preview` | 工作空间启动前计划 | `workspace` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 10 | `file-rename-preview` | 重命名预览 | `files` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 11 | `file-task-details` | 文件任务详情 | `files` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 12 | `files` | 文件工具 | `files` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 13 | `device-profile` | 设备档案 | `device` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 14 | `device-trends` | 设备历史趋势 | `device` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 15 | `diagnostics` | 本地自检与报告 | `device` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 16 | `health-question-confirmation` | 健康问题确认 | `device` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 17 | `health-records` | 健康记录 | `device` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 18 | `running-windows` | 运行窗口 | `running-windows` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 19 | `running-windows-workspaces` | 工作空间运行视图 | `running-windows` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 20 | `skills-apps-tasks` | 技能、应用与任务中心 | `apps` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 21 | `skills-apps-tasks-apps` | 应用登记 | `apps` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 22 | `skills-apps-tasks-skills` | 通用技能目录 | `skills-catalog` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 23 | `skills-apps-tasks-tasks` | 任务与权限记录中心 | `coordination` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 24 | `personal-knowledge` | 私人闪记与资料库 | `personal-knowledge` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 25 | `personal-knowledge-index` | 本地文本索引 | `personal-knowledge` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 26 | `personal-skill-editor` | 个人技能卡编辑器 | `personal-skills` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 27 | `personal-skill-invocation-preview` | 个人技能调用预览 | `personal-skills` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 28 | `personal-skills` | 个人技能卡 | `personal-skills` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 29 | `automation-rule-editor` | 自动化规则编辑器 | `automation` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 30 | `automation-rules` | 自动化规则中心 | `automation` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 31 | `automation-rules-activity` | 自动化活动记录 | `automation` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 32 | `automation-rules-runs` | 自动化运行记录 | `automation` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 33 | `automation-workspace-plan` | 规则触发的工作空间计划 | `automation` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 34 | `workflow` | 工作流中心 | `workflow-center` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 35 | `workflow-approval-preview` | 工作流审批预览 | `workflow-center` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 36 | `workflow-editor` | 工作流编辑器 | `workflow-center` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 37 | `coordination` | 任务协调 | `coordination` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 38 | `insights` | 只读洞察 | `coordination` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 39 | `proactive-coordination` | 主动协调 | `coordination` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 40 | `scenario-editor` | 情境规则编辑器 | `coordination` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 41 | `scenarios` | 情境建议目录 | `coordination` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 42 | `settings` | 设置与状态 | `settings` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |
| 43 | `settings-shortcut-editor` | 快捷键编辑 | `settings` | 与基线 FeatureCatalog ID 顺序及值一致；静态核对 | ENV-BLOCKED / 未运行 |

## 42 个历史登记弹窗对象

下列名称源自审计归档的 `dialogs_scanned` 原始探针。当前候选没有运行 Qt6，故这些条目只证明可追溯身份，不构成本轮弹窗显示或操作通过。

| # | 探针登记对象 | 原审计命中数 | 本轮结论 |
|---:|---|---:|---|
| 1 | `automationManualRunConfirmDialog` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 2 | `QQuickPopupItem` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 3 | `automationRuleConfirmDialog` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 4 | `QQuickPopupItem` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 5 | `personalSkillEditorDialog` | 5 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 6 | `QQuickPopupItem` | 5 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 7 | `restoreSettingsDialog` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 8 | `QQuickPopupItem` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 9 | `directApplicationLaunchConfirmation` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 10 | `QQuickPopupItem` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 11 | `standaloneApplicationPermissionConfirmation` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 12 | `QQuickPopupItem` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 13 | `appExecutionConfirmationDialog` | 4 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 14 | `QQuickPopupItem` | 4 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 15 | `appActionConfirmation` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 16 | `QQuickPopupItem` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 17 | `confirmWorkspaceExecutionDialog` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 18 | `QQuickPopupItem` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 19 | `cancelWorkspaceExecutionRemainingDialog` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 20 | `QQuickPopupItem` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 21 | `authorizeUserApplicationDialog` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 22 | `QQuickPopupItem` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 23 | `registerUserApplicationDialog` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 24 | `QQuickPopupItem` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 25 | `deleteWorkspaceDialog` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 26 | `QQuickPopupItem` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 27 | `sessionDetailsDialog` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 28 | `QQuickPopupItem` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 29 | `automationDisableCloseConfirm` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 30 | `QQuickPopupItem` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 31 | `automationRunCloseDialog` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 32 | `QQuickPopupItem` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 33 | `automationPendingCloseDialog` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 34 | `QQuickPopupItem` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 35 | `automationNavigationGuardDialog` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 36 | `QQuickPopupItem` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 37 | `unresolvedLabCloseDialog` | 2 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 38 | `QQuickPopupItem` | 2 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 39 | `workflowUnknownNavigationDialog` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 40 | `QQuickPopupItem` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 41 | `workspaceExecutionCloseDialog` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
| 42 | `QQuickPopupItem` | 1 | 未运行；本轮 Qt6 原生展示/可达性交互 ENV-BLOCKED |
