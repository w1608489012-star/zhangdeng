# V0.16 剩余页面迁移矩阵

基线产品：`b3caec430b66a5d17cab10cb7518521568bd2279`（Tree `816f2a6c4e351e6ffd3a234dd80e3e6a4b76246f`）；文档归档 HEAD：`d286c79e65f01046a66f062df4dc8136f212fdea`。

状态只描述 V0.16 布局迁移，不代表底层业务功能、权限或实机验收结论。迁移依据为正式页面源码、App 路由、冻结 V0.15 映射、V0.16 原型映射及中间门禁/NATIVE 证据。

## 26项页面责任

| # | 页面责任 | 正式表面 | 稳定 ID | V0.16 布局模式 | 基线状态 |
|---:|---|---|---|---|---|
| 1 | 本机工作台 | `HomePage.qml` | `home` | P1 总览型 | MIGRATED_AT_MIDGATE |
| 2 | 导航与功能目录 | `AllFeaturesPage.qml + Sidebar.qml` | `navigation` | P3 目录型 | MIGRATED_AT_MIDGATE |
| 3 | 全局命令面板 | `App.qml / commandPalette` | `quick-commands` | Overlay | MIGRATED_AT_MIDGATE |
| 4 | 快捷控制 | `QuickControlPage.qml` | `quick-control` | P4 轻量控制 | NOT_MIGRATED |
| 5 | 工作空间与关联对象 | `WorkspaceCorePage.qml` | `workspace-clipboard; workspace-launch-preview; running-windows-workspaces` | P2 主从型 | MIGRATED_AT_MIDGATE |
| 6 | 剪贴板文本 | `ClipboardPage.qml` | `workspace-clipboard-text` | P2 工具变体 | NOT_MIGRATED |
| 7 | 收藏与常用入口 | `FavoritesPage.qml + HomePage.qml` | `workspace-favorite-add; workspace-favorites` | P3 对象目录 | PARTIAL_HOME_SURFACE_ONLY |
| 8 | 文件工具与任务详情 | `FilesPage.qml` | `files; file-task-details; file-rename-preview` | P2 检索-结果变体 | NOT_MIGRATED |
| 9 | 设备档案与实时状态 | `DevicePage.qml + DeviceLivePanel.qml` | `device-profile` | P1 设备总览 | NOT_MIGRATED |
| 10 | 设备历史趋势 | `DeviceTrendsPanel.qml` | `device-trends` | P1 图表子域 | NOT_MIGRATED |
| 11 | 本地自检与报告 | `DeviceSelfCheckPanel.qml` | `diagnostics` | P2 检查-报告变体 | NOT_MIGRATED |
| 12 | 健康记录与问题确认 | `DeviceHealthPanel.qml` | `health-records; health-question-confirmation` | P2 主从型 | NOT_MIGRATED |
| 13 | 运行窗口管理 | `WindowSwitchPage.qml` | `running-windows` | P2 主从型 | NOT_MIGRATED |
| 14 | 应用登记与任务/权限记录 | `AppsPage.qml` | `skills-apps-tasks; skills-apps-tasks-apps; skills-apps-tasks-tasks` | P2 主从型 | NOT_MIGRATED |
| 15 | 通用技能目录 | `SkillsCatalogPage.qml` | `skills-apps-tasks-skills` | P3 目录型 | NOT_MIGRATED |
| 16 | 私人闪记 | `PersonalKnowledgePage.qml / notes` | `personal-knowledge` | P2 主从型 | NOT_MIGRATED |
| 17 | 本地文本索引 | `PersonalKnowledgePage.qml / index` | `personal-knowledge-index` | P2 授权目录变体 | NOT_MIGRATED |
| 18 | 个人技能卡、编辑与调用预览 | `PersonalSkillsPage.qml` | `personal-skills; personal-skill-editor; personal-skill-invocation-preview` | P2 主从型 | NOT_MIGRATED |
| 19 | 自动化规则/编辑/活动/运行/计划 | `AutomationPage.qml` | `automation-rules; automation-rule-editor; automation-rules-activity; automation-rules-runs; automation-workspace-plan` | P2 主从+列表 | NOT_MIGRATED |
| 20 | 工作流中心 | `WorkflowCenterPage.qml / list` | `workflow` | P2 主从型 | MIGRATED_AT_MIDGATE |
| 21 | 工作流编辑与审批预览 | `WorkflowCenterPage.qml / editor` | `workflow-editor; workflow-approval-preview` | P2 序列编排 | MIGRATED_AT_MIDGATE |
| 22 | 任务协调 | `CoordinationPage.qml / queue` | `coordination` | P3 收件箱变体 | NOT_MIGRATED |
| 23 | 只读洞察 | `CoordinationPage.qml / insights` | `insights` | P1 摘要子域 | NOT_MIGRATED |
| 24 | 主动协调 | `CoordinationPage.qml / proactive` | `proactive-coordination` | P4 订阅规则变体 | NOT_MIGRATED |
| 25 | 情境建议目录与规则编辑器 | `CoordinationPage.qml / scenarios + editor` | `scenarios; scenario-editor` | P2 主从型 | NOT_MIGRATED |
| 26 | 设置中心与应用内快捷键 | `SettingsPage.qml` | `settings; settings-shortcut-editor` | P4 设置型 | MIGRATED_AT_MIDGATE |

## 状态核对结果

- 中间门禁已迁移：7项页面责任、6个正式界面表面（首页、目录、Ctrl+K、工作空间、工作流中心/编辑器、设置）。工作流中心与编辑器是同一文件、两项责任。
- 部分迁移：1项（收藏）；首页已有常用入口片段，但独立收藏管理页仍是旧布局。
- 本阶段待完成：18项未迁移 + 1项部分迁移，共19项页面责任。这里的19来自逐行核对；没有用“26减6”推算。
- `WorkspacePage.qml` 是 App 在 `workspaceCoreState` 未连接时加载的兼容/实验表面；不作为额外正式责任计数。其保留状态与页面身份在施工中维持。
- `PlaceholderPage.qml` 是路由回退，不计作正式页面责任。

## 43项稳定入口

完整的逐ID冻结入口、正式表面、布局模式和基线状态见同目录 `V016_REMAINING_PAGE_MIGRATION_MATRIX.csv`。该表从 `V015_BUSINESS_ENTRY_MAP.md` 的43项映射逐项复算生成，保留原稳定 ID 和入口路线。

## 当前阶段优先依赖

| 波次 | 页面责任 | 关键公共组件依赖 | 重点安全边界 |
|---|---|---|---|
| 1 | 文件、剪贴板、收藏、快捷控制 | MasterDetailLayout、ListRow、ActionBar、ZDTextArea、ZDDialogFooter | 剪贴板仅显式读；收藏不授予权限；文件重命名实际执行仍锁定 |
| 2 | 设备四子面、运行窗口、应用中心 | SectionCard、ListRow、ZDTabBar（仅在兼容旧锚点时替换） | 不擅自采样；窗口身份核验；应用登记与启动许可分开 |
| 3 | 私人资料、技能目录与个人技能 | MasterDetailLayout、ListRow、ZDTabBar、ActionBar | 私人库隔离；原件身份复核；技能草稿不等于运行授权 |
| 4 | 自动化与协调/情境/洞察 | ZDTabBar、MasterDetailLayout、InlineBanner、StatusDot、ActionBar | UNKNOWN 只读；审批独立；无隐式执行；事件节流不扩张 |
