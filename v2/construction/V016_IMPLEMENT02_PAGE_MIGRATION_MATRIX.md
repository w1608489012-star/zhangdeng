# V0.16 IMPLEMENT02 页面迁移矩阵

基线：产品 `b3caec430b66a5d17cab10cb7518521568bd2279`；门禁报告 HEAD `d286c79e65f01046a66f062df4dc8136f212fdea`。施工分支 `v2-final-batch05-layout-redesign-implement01`。

此矩阵裁定 GUI 布局迁移与页面装配，不代表底层业务功能、权限、安全、原生鼠标键盘、字体或 DPI 验收。原始基线矩阵另行保留。

原型依据为用户交付包内 `FINAL_BATCH05_LAYOUT_REDESIGN_DESIGN01.zip` 的 `E_26_PAGES_AND_43_ENTRIES_PROTOTYPE_MAPPING.md`：P1 总览、P2 主从编辑、P3 目录检索、P4 设置型及 Overlay。首批高保真样板覆盖工作台、全部工具、Ctrl+K、工作空间、工作流及设置；其余页面按交付物 E 中逐项映射的原型及合法变体施工，没有虚构每页独立高保真稿。43 个稳定入口的对应原型逐项记录在稳定 ID 矩阵。

## 26 项页面责任

| # | 页面责任 | 正式表面 | 稳定 ID | 对应设计原型（DESIGN01 交付物 E） | 当前布局状态 | 本阶段核对/实现 |
|---:|---|---|---|---|---|---|
| 1 | 本机工作台 | `HomePage.qml` | `home` | P1 总览型 | MIDGATE_INHERITED | V0.15 首页与四次元口袋；继承中间门禁。 |
| 2 | 导航与功能目录 | `AllFeaturesPage.qml + Sidebar.qml` | `navigation` | P3 目录型 | MIDGATE_INHERITED | 导航目录；继承中间门禁。 |
| 3 | 全局命令面板 | `App.qml / commandPalette` | `quick-commands` | Overlay | MIDGATE_INHERITED | Ctrl+K 面板；继承中间门禁。 |
| 4 | 快捷控制 | `QuickControlPage.qml` | `quick-control` | P4 轻量控制 | IMPLEMENT02_SOURCE_MIGRATED | 快捷控制区改用按可用宽度切换的自适应网格；原导航和控制行为保留。 |
| 5 | 工作空间与关联对象 | `WorkspaceCorePage.qml` | `workspace-clipboard; workspace-launch-preview; running-windows-workspaces` | P2 主从型 | MIDGATE_INHERITED | 工作空间与关联对象；继承中间门禁。 |
| 6 | 剪贴板文本 | `ClipboardPage.qml` | `workspace-clipboard-text` | P2 工具变体 | IMPLEMENT02_SOURCE_MIGRATED | 读取、预览、转换与操作区按宽度并排；显式读取、快照核验、复制和二次确认清空合同不变。 |
| 7 | 收藏与常用入口 | `FavoritesPage.qml + HomePage.qml` | `workspace-favorite-add; workspace-favorites` | P3 对象目录 | IMPLEMENT02_SOURCE_MIGRATED | 收藏管理区改为有界响应式卡片流；收藏名称、来源、可用状态及原操作入口保留。 |
| 8 | 文件工具与任务详情 | `FilesPage.qml` | `files; file-task-details; file-rename-preview` | P2 检索-结果变体 | IMPLEMENT02_SOURCE_MIGRATED | 搜索、筛选及结果区按宽度组织；搜索/取消/分页操作移入吸底 ActionBar。900×650 实测 ActionBar 位于 y=548..650，四个按钮完整位于 y=556..642；1366×768 位于 y=712..768，按钮位于 y=720..760。两种窗口下滚动区均在 ActionBar 上沿结束；仅为隔离 offscreen 几何证据，未做原生鼠标操作。重命名仍只提供预览。 |
| 9 | 设备档案与实时状态 | `DevicePage.qml + DeviceLivePanel.qml` | `device-profile` | P1 设备总览 | IMPLEMENT02_SOURCE_MIGRATED | 实时设备指标与状态摘要改为响应式网格；窄窗口退回单列。 |
| 10 | 设备历史趋势 | `DeviceTrendsPanel.qml` | `device-trends` | P1 图表子域 | IMPLEMENT02_SOURCE_MIGRATED | 趋势图与趋势摘要依据可用宽度并列或单列；图表数据服务和查询合同不变。 |
| 11 | 本地自检与报告 | `DeviceSelfCheckPanel.qml` | `diagnostics` | P2 检查-报告变体 | IMPLEMENT02_SOURCE_MIGRATED | 本地自检表单、结果与报告区按宽度改为响应式网格；不执行真实诊断目标。 |
| 12 | 健康记录与问题确认 | `DeviceHealthPanel.qml` | `health-records; health-question-confirmation` | P2 主从型 | IMPLEMENT02_SOURCE_MIGRATED | 健康记录编辑与记录列表按可用宽度组织为响应式网格；授权和确认流程不变。 |
| 13 | 运行窗口管理 | `WindowSwitchPage.qml` | `running-windows` | P2 主从型 | IMPLEMENT02_SOURCE_MIGRATED | 窗口列表、目标详情与历史区按宽度采用响应式网格；窗口身份核验与切换授权不变。 |
| 14 | 应用登记与任务/权限记录 | `AppsPage.qml` | `skills-apps-tasks; skills-apps-tasks-apps; skills-apps-tasks-tasks` | P2 主从型 | IMPLEMENT02_SOURCE_MIGRATED | 应用登记、目标详情、预览/历史等卡片按内容宽度采用双列或单列；授权及逐次确认仍由原服务控制。 |
| 15 | 通用技能目录 | `SkillsCatalogPage.qml` | `skills-apps-tasks-skills` | P3 目录型 | IMPLEMENT02_SOURCE_MIGRATED | 通用技能卡改用响应式卡片流；启停登记和统一调用入口保持原有权限合同。 |
| 16 | 私人闪记 | `PersonalKnowledgePage.qml / notes` | `personal-knowledge` | P2 主从型 | IMPLEMENT02_SOURCE_MIGRATED | 闪记列表与详情使用既有 MasterDetailLayout；选择后读取正文及草稿保存流程不变。 |
| 17 | 本地文本索引 | `PersonalKnowledgePage.qml / index` | `personal-knowledge-index` | P2 授权目录变体 | IMPLEMENT02_SOURCE_MIGRATED | 索引来源授权操作使用可换行 Flow；双层授权、撤权和原件身份核验不变。 |
| 18 | 个人技能卡、编辑与调用预览 | `PersonalSkillsPage.qml` | `personal-skills; personal-skill-editor; personal-skill-invocation-preview` | P2 主从型 | IMPLEMENT02_SOURCE_MIGRATED | 个人技能列表与详情使用既有 MasterDetailLayout；模板默认停用/未授权及调用确认不变。 |
| 19 | 自动化规则/编辑/活动/运行/计划 | `AutomationPage.qml` | `automation-rules; automation-rule-editor; automation-rules-activity; automation-rules-runs; automation-workspace-plan` | P2 主从+列表 | IMPLEMENT02_SOURCE_MIGRATED | 移除规则/记录区域重复的外层标题容器；规则编辑器在宽屏双列，风险说明和提交动作跨列，授权/审批不变。 |
| 20 | 工作流中心 | `WorkflowCenterPage.qml / list` | `workflow` | P2 主从型 | MIDGATE_INHERITED | 工作流列表布局继承已通过的中间门禁；本阶段未改变工作流服务或状态合同。 |
| 21 | 工作流编辑与审批预览 | `WorkflowCenterPage.qml / editor` | `workflow-editor; workflow-approval-preview` | P2 序列编排 | MIDGATE_INHERITED | 步骤序列/属性编辑与审批预览布局继承已通过的中间门禁；本阶段未改变编辑及执行权限合同。 |
| 22 | 任务协调 | `CoordinationPage.qml / queue` | `coordination` | P3 收件箱变体 | IMPLEMENT02_SOURCE_MIGRATED | 任务协调复用页面的扁平外层分区；队列、历史及操作入口仍显示真实来源状态。 |
| 23 | 只读洞察 | `CoordinationPage.qml / insights` | `insights` | P1 摘要子域 | IMPLEMENT02_SOURCE_MIGRATED | 只读洞察复用页面分区整理；事实和建议仍由原本地洞察服务提供。 |
| 24 | 主动协调 | `CoordinationPage.qml / proactive` | `proactive-coordination` | P4 订阅规则变体 | IMPLEMENT02_SOURCE_MIGRATED | 主动协调复用页面分区整理；事项来源、状态和处理入口不变。 |
| 25 | 情境建议目录与规则编辑器 | `CoordinationPage.qml / scenarios + editor` | `scenarios; scenario-editor` | P2 主从型 | IMPLEMENT02_SOURCE_MIGRATED | 情境编辑器宽屏双列、窄屏单列；说明和入口目标跨列，既有条件配置与脏草稿保护不变。 |
| 26 | 设置中心与应用内快捷键 | `SettingsPage.qml` | `settings; settings-shortcut-editor` | P4 设置型 | MIDGATE_INHERITED | 设置中心与应用内快捷键；继承中间门禁。 |

## 43 项稳定入口

逐项结果见 `V016_IMPLEMENT02_STABLE_ID_MATRIX.csv`。原始 ID、中文名称、路由契约、页面表面和布局模式从冻结基线继承；当前状态和证据索引为本阶段追加。

统计：26/26 页面责任均有明确 V0.16 布局归属；7 项继承中间门禁，19 项由 IMPLEMENT02 迁移。43/43 稳定 ID 均保留；11 项继承中间门禁布局，32 项完成本阶段页面迁移。以上只描述 UI 布局迁移。

## 验收范围与限制

- 96 张隔离合成会话 Qt Quick offscreen/software PNG，覆盖正式页面/分区、1366×768、900×650、1920×1080 逻辑尺寸、蓝天/星夜主题及标准/紧凑密度；逐张索引见 `implement02-evidence/V016_IMPLEMENT02_CAPTURE_INDEX.json`。新增文件页 900×650 与 1366×768 ActionBar/滚动区/按钮几何探针。
- 正式 QML 树在隔离会话加载；路由与所选页面分区均从运行中的 Shell/QML 对象读回。渲染器未点击业务操作控件。隔离实验使用临时 SQLite/Profile；未读取真实剪贴板、私人资料、正式数据库或真实用户目录。
- Qt offscreen 字体数据库返回 0 个字体族，PNG 中文字形呈方框。图像可用于几何/路由/布局装配检查，不作中文可读性、实际字体、对比度或视觉冻结证据。
- 1920×1080 为程序化逻辑窗口，不是原生 Windows 分辨率或 DPI 验收。
- 未运行 EE01 或正式批准测试；未更新 Pin、批准节点或安全插件。影响范围见 `V016_IMPLEMENT02_TEST_IMPACT.md`。
