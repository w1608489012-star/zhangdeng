# 交付物 2：26 个正式页面、43 个稳定入口及外围体验覆盖矩阵

## 一、全局导航、主题与外围产品入口覆盖摘要

- **六大一级导航（实测 `Sidebar.qml`）**：`工作台`、`工作空间`、`文件`、`自动化`、`资料与技能`、`全部工具` + 独立 `设置` — **导航标签本身 100% 干净自然**。
- **顶栏与四次元口袋 / 快捷命令（`TopBar.qml` / `Ctrl+K`）**：顶栏标签（`搜索功能与已登记对象`、`本次会话范围`）干净；但 `Ctrl+K` 底层说明（`command_navigation.py`）残留 11 处`本批`/`V1`，且会话详情弹窗含技术路径前缀。
- **蓝天（`light`）与星夜（`dark`）双主题**：已在真实 Qt 6.8.3 正式装配中切换验证（`themes.light.activeTheme = "light"`、`themes.dark.activeTheme = "dark"`，切换零新增 QML 警告）；双主题共用同一套文案源，问题清单对两套主题完全等价适用。
- **独立数据迁移向导（`MigrationWizard.exe` / `v2/tools/migrate_profile_gui.py`）**：已通过真实 Qt 6.8.3 实例化并运行预览+确认全流程，检出 **`PLA-005` / `PLS-003`**（原始英文码 `migrated`、技术摘要及缺失授权重置/回滚备份隐私告知）。
- **Windows 安装 / 卸载 / 打包交付（`packaging/windows/v2/*`）**：已逐行审查，检出 **`PLA-006`**（全英文安装卸载提示与大小写敏感英文确认短语）与 **`PLA-003`**（随包 `README.md` 含 `DEF-14 候选`）。

---

## 二、26 个正式页面 / 视图与壳层覆盖矩阵

| # | 页面 / 视图 | 路由 / 子标识 | 核心 QML 文件 | 验证方式 | 工程语言实测结果 | 关联账本编号 |
|---|---|---|---|---|---|---|
| 1 | 工作台（一级导航 #1） | `home` | `HomePage.qml` | Qt6 实测 + 静态 | 2 处实时命中（`本机 V2 收藏文件`、`SQLite -> 临时数据库` 替换） | PLA-002, PLA-008, PLA-020 |
| 2 | 工作空间（一级导航 #2） | `workspace` | `WorkspaceCorePage.qml` | Qt6 实测 + 静态 | 4 处实时命中 + 5 个弹窗命中（`持久化实验模式`、`此隔离实验`、`临时隔离数据库`、`原子校验稳定 ID`） | PLA-001, PLA-008, PLA-020 |
| 3 | 演示工作空间（仅 `--demo-shell`） | `workspace (demo)` | `WorkspacePage.qml` | Qt6 demo 实测 + 静态 | 仅演示模式加载，需保留明确演示标识（`ENG-023`） | PLA-022（保护红线） |
| 4 | 常用入口 / 收藏 | `favorites` | `FavoritesPage.qml` | Qt6 实测 + 静态 | 2 处实时命中（`本机 V2 收藏文件`） | PLA-013, PLA-020 |
| 5 | 剪贴板文本 | `clipboard` | `ClipboardPage.qml` | Qt6 实测 + 静态 | 2 处实时命中（`请勿在验收时读取真实私人内容`、`1,000,000 字节`；`美化 JSON` 属专业功能名可保留） | PLA-004, PLA-018 |
| 6 | 文件工具（一级导航 #3） | `files` | `FilesPage.qml` | Qt6 实测 + 静态 | 1 处实时命中（`V2 本地数据区`）+ 静态命中 `V1 资源上限`；只读重命名预览正式分支文案已较好收口 | PLA-018, PLA-020 |
| 7 | 设备档案容器页 | `device` | `DevicePage.qml` | Qt6 实测 + 静态 | 承载下方 4 个设备子面板 | PLA-007 |
| 8 | 设备 · 实时监测面板 | `device/live` | `DeviceLivePanel.qml` | Qt6 实测 + 静态 | 实时命中：`V2 持久化隔离会话`、`SQLite`、`隔离设备实验`、`不写入 V1 配置` | PLA-007 |
| 9 | 设备 · 历史趋势面板 | `device/trends` | `DeviceTrendsPanel.qml + TrendLineChart.qml` | Qt6 实测 + 静态 | 3 处实时命中：`V1 趋势分析说明`、`当前隔离会话`、`时间轴 UTC` | PLA-007, PLA-019 |
| 10 | 设备 · 健康记录面板 | `device/health` | `DeviceHealthPanel.qml` | Qt6 实测 + 静态 | 2 处实时命中：`仅在设备隔离实验中记录`、`写入本次临时隔离数据库`、`UTC` | PLA-007, PLA-019 |
| 11 | 设备 · 本地自检与报告面板 | `device/self-check` | `DeviceSelfCheckPanel.qml` | 静态 + Bridge 实测 | `deviceCore04.status` 与面板文案命中：`仅在本次隔离设备实验中启用`、`隔离 SQLite`、`本机隔离历史` | PLA-007 |
| 12 | 应用与权限页 | `apps` | `AppsPage.qml` | Qt6 实测 + 静态 | 3 处实时命中 + 4 个弹窗命中：`V1 TaskService`、`V1 application.launch`、`消费一次性授权`、`固定测试替身` | PLA-009 |
| 13 | 运行窗口页 | `running-windows` | `WindowSwitchPage.qml` | Qt6 实测 + 静态 | 4 处实时命中：`合成窗口实例`、`QML 只接收临时选择句柄，不接收 HWND、PID`、`V1 隔离任务` | PLA-003, PLA-010 |
| 14 | 通用技能目录页 | `skills-catalog` | `SkillsCatalogPage.qml` | Qt6 实测 + 静态 | 4 处实时命中：`FILE-CORE03 仍锁定`、`V1 SkillRegistry`、`V1 审核内置技能注册表` | PLA-003, PLA-015 |
| 15 | 自动化规则中心（一级导航 #4） | `automation` | `AutomationPage.qml` | Qt6 实测 + 静态 | 3 处实时命中 + 弹窗命中：`本机定时隔离实验`、`隔离规则服务`、`隔离数据库回读`、`record_event`、`V1 运行链`、`unknown` | PLA-001, PLA-003, PLA-011, PLA-018 |
| 16 | 工作流中心 · 配置列表 | `workflow-center/workflows` | `WorkflowCenterPage.qml` | Qt6 实测 + 静态 | 4 处实时命中：`V1 隔离 SQLite`、`已读取 0 条隔离工作流配置`、`V1 自动化来源`、`not_started` | PLA-001, PLA-012, PLS-006 |
| 17 | 工作流中心 · 编辑器 | `workflow-center/editor` | `WorkflowCenterPage.qml` | Qt6 实测 + 静态 | 1 处实时命中（共享顶部隔离工作流状态条） | PLA-012 |
| 18 | 协调与洞察页（任务/洞察/主动/情境） | `coordination` | `CoordinationPage.qml` | Qt6 实测 + 静态 | 冷启动 0 命中；有数据时静态命中 `JSON.stringify`、`结果 JSON`、`UTC`、`V1 固定字段上限` | PLA-016 |
| 19 | 快捷控制页 | `quick-control` | `QuickControlPage.qml` | Qt6 实测 + 静态 | 0 命中（已干净！） | 无 |
| 20 | 私人资料库 · 闪记（一级导航 #5） | `personal-knowledge` | `PersonalKnowledgePage.qml` | Qt6 实测 + 静态 | 1 处实时命中（`掌灯 V2 独立本地私人资料库`）+ 静态命中 `64 KiB UTF-8`、`UTF-8 字节` | PLA-001, PLA-018, PLA-020 |
| 21 | 私人资料库 · 本地文本索引 | `personal-knowledge/index` | `PersonalKnowledgePage.qml` | 静态 + 域模块审计 | 存在 `V1/V2` 与技术化权限/范围错误提示 | PLA-018, PLA-020, PLA-021 |
| 22 | 个人技能卡页与编辑器 | `personal-skills` | `PersonalSkillsPage.qml` | Qt6 实测 + 静态 | 3 处实时命中 + 编辑器弹窗 5 处命中：`持久化实验数据库`、`本实验预置的 V1 权限`、`V1 白名单`、`本批只保存步骤定义` | PLA-003, PLA-014 |
| 23 | 全部工具目录页（一级导航 #6） | `all` | `AllFeaturesPage.qml + FeatureCatalog.js` | Qt6 实测 + 静态 | 3 处实时命中：`UNKNOWN`、`V1 支持的步骤定义`、`只读核验` + 过时 `显式计划实验`（43 项状态分类逻辑已于 DEF-09 闭环） | PLA-017 |
| 24 | 独立设置与状态页 | `settings` | `SettingsPage.qml` | Qt6 实测 + 静态 | 全分类 13 处实时命中：过时 `仅合成目录可生成预览`、密集 `V2 专属` / `不写入 V1 配置` | PLA-013, PLA-020, PLS-004 |
| 25 | 通用兜底占位页 | `placeholder` | `PlaceholderPage.qml` | 静态审查 | 2 处工程占位措辞 | PLA-022 |
| 26 | 应用主壳层（四次元口袋/侧边栏/顶栏/Ctrl+K/全局弹窗） | `App Shell` | `App.qml + Sidebar.qml + TopBar.qml + command_navigation.py` | Qt6 实测 + 静态 | 侧边栏 6 导航与顶栏本身干净；但 `App.qml` 关窗弹窗误报“清理本次隔离数据库”、`shell.status` 误报“仅合成数据”、Ctrl+K 密集出现“本批 / V1” | PLA-001, PLA-002, PLA-003, PLA-017, PLA-020 |

---

## 三、全部 43 个稳定功能入口覆盖矩阵（源自 `FeatureCatalog.js`）

| # | 稳定功能 ID | 显示名称 | 所属路由 | DEF-09 基线分类 | 工程语言核查结果 |
|---|---|---|---|---|---|
| 1 | `home` | 本机工作台 | `home` | `full` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 2 | `navigation` | 导航与功能目录 | `all` | `full` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 3 | `quick-commands` | 快捷命令 | `commands` | `full` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 4 | `quick-control` | 快捷控制 | `quick-control` | `conditional` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 5 | `workspace-clipboard` | 工作空间与剪贴板 | `workspace` | `conditional` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 6 | `workspace-clipboard-text` | 剪贴板文本 | `clipboard` | `full` | 下游剪贴板页残留 QA 验收词 (PLA-004) |
| 7 | `workspace-favorite-add` | 添加常用入口 | `favorites` | `full` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 8 | `workspace-favorites` | 常用入口 | `favorites` | `full` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 9 | `workspace-launch-preview` | 工作空间启动前计划 | `workspace` | `conditional` | 过时“仅实验”描述 (PLA-017/PLS-004) |
| 10 | `file-rename-preview` | 重命名预览 | `files` | `review_pending` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 11 | `file-task-details` | 文件任务详情 | `files` | `full` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 12 | `files` | 文件工具 | `files` | `authorization` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 13 | `device-profile` | 设备档案 | `device` | `conditional` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 14 | `device-trends` | 设备历史趋势 | `device` | `conditional` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 15 | `diagnostics` | 本地自检与报告 | `device` | `conditional` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 16 | `health-question-confirmation` | 健康问题确认 | `device` | `conditional` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 17 | `health-records` | 健康记录 | `device` | `full` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 18 | `running-windows` | 运行窗口 | `running-windows` | `unverified` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 19 | `running-windows-workspaces` | 工作空间运行视图 | `running-windows` | `unverified` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 20 | `skills-apps-tasks` | 技能、应用与任务中心 | `apps` | `conditional` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 21 | `skills-apps-tasks-apps` | 应用登记 | `apps` | `full` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 22 | `skills-apps-tasks-skills` | 通用技能目录 | `skills-catalog` | `conditional` | 下游技能目录页暴露 FILE-CORE03/SkillRegistry (PLA-003/015) |
| 23 | `skills-apps-tasks-tasks` | 任务与权限记录中心 | `coordination` | `full` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 24 | `personal-knowledge` | 私人闪记与资料库 | `personal-knowledge` | `full` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 25 | `personal-knowledge-index` | 本地文本索引 | `personal-knowledge` | `authorization` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 26 | `personal-skill-editor` | 个人技能卡编辑器 | `personal-skills` | `conditional` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 27 | `personal-skill-invocation-preview` | 个人技能调用预览 | `personal-skills` | `conditional` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 28 | `personal-skills` | 个人技能卡 | `personal-skills` | `conditional` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 29 | `automation-rule-editor` | 自动化规则编辑器 | `automation` | `conditional` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 30 | `automation-rules` | 自动化规则中心 | `automation` | `conditional` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 31 | `automation-rules-activity` | 自动化活动记录 | `automation` | `full` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 32 | `automation-rules-runs` | 自动化运行记录 | `automation` | `full` | 原始状态码 UNKNOWN (PLA-017) |
| 33 | `automation-workspace-plan` | 规则触发的工作空间计划 | `automation` | `conditional` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 34 | `workflow` | 工作流中心 | `workflow-center` | `conditional` | 工程操作词“只读核验”(PLA-020) |
| 35 | `workflow-approval-preview` | 工作流审批预览 | `workflow-center` | `conditional` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 36 | `workflow-editor` | 工作流编辑器 | `workflow-center` | `conditional` | 内部版本名 V1/V2 (PLA-017/020) |
| 37 | `coordination` | 任务协调 | `coordination` | `conditional` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 38 | `insights` | 只读洞察 | `coordination` | `conditional` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 39 | `proactive-coordination` | 主动协调 | `coordination` | `conditional` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 40 | `scenario-editor` | 情境规则编辑器 | `coordination` | `conditional` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 41 | `scenarios` | 情境建议目录 | `coordination` | `conditional` | 目录说明本身干净（下游页面关联见 26 页面表） |
| 42 | `settings` | 设置与状态 | `settings` | `full` | 内部版本名 V1/V2 (PLA-017/020) |
| 43 | `settings-shortcut-editor` | 快捷键编辑 | `settings` | `full` | 目录说明本身干净（下游页面关联见 26 页面表） |
