# 公共组件减法规范｜UX-REFINEMENT-DESIGN01

## 目标

让页面更平、更舒展、更容易扫读，同时保留 V0.15 主题、六大导航、控件语义、状态可读性和安全边界。此文是待审批设计规范，不改正式 QML、不新增组件库。

## 1. 信息层级

### 页面标题
- 外壳顶部负责当前导航目的地；页面内容只保留一个明确的主标题。
- 外壳短标题和页面任务名只有在含义不同且能帮助定位时才同时出现；不得用“工作台 / 本机工作台”一类同义词重复占位。
- 对象详情使用对象名和版本作为次级标题，不再重复页面名。
- 顶栏、侧栏、页面和状态条不要重复输出同一会话模式。模式身份保留一个始终可见的短标记；具体数据范围/授权说明放入紧邻的详情说明，但不能隐藏安全限制。

### 说明文案
- 标题说明写“此处做什么”；权限提示写“现状/范围/风险”；状态反馈写“发生了什么/下一步”。三种文案各自承担不同信息，避免在三处重复同一段话。
- 说明可精简，不可删除权限、风险、审批、隔离、错误、失败、未知、取消和部分完成信息。
- 空结果、读取失败、服务未接入、权限拒绝必须有不同词义和下一步。

## 2. 卡片、边框与背景

- 仅在内容具有独立工作域、需要独立操作或明显视觉边界时使用 ZDCard/SectionCard。
- 页面主工作面默认一层表面；内部普通分区优先使用标题、留白、细分隔线或列表分组。
- 避免“页面卡 → 卡片卡 → 内容卡”的连续包裹。若内层内容属于外层同一个对象，不再加内层背景、边框和阴影。
- danger、UNKNOWN、审批等安全状态使用语义组件/状态条；不能为了压平而转成无提示的小字。
- 主按钮、次按钮、文本按钮、危险按钮继续使用现有变体，不通过额外卡片强调。

## 3. 工具条与操作

- 每个工作面最多一条主工具条：对象动作放右侧，筛选与搜索放同一阅读线。
- 保存、预览、执行、取消按真实阶段相邻分组；破坏性操作单独放置并保持危险语义，不能与主按钮并排贴近到误触。
- 行内动作使用一致图标、热区和可访问名称；更多菜单不隐藏关键权限或结果状态。
- 列表内的操作仅作用于明确选中的行；危险动作仍使用既有确认和身份核验。
- 禁用态应保留原因说明；不要为了简洁移除用户理解阻断原因所需的信息。

## 4. 主从与列表

- 工作空间、技能、规则、工作流和情境采用主从关系：列表负责快速选择；详情负责完整说明和操作。
- 大列表沿用虚拟化/有界查询；表格列对齐，状态用文本加图形，不仅靠颜色。
- 行级状态和操作邻近目标身份；删除、停用、取消等危险动作不得变成没有上下文的全局按钮。
- 普通/紧凑密度只调整容器间距、控件高度和行密度，保留正文 15px 左右的可读字号和清晰行距。

## 5. 宽度与自适应布局

这是设计断点候选，不代表 Windows DPI 验收：

| 逻辑视口候选 | 内容策略 |
|---:|---|
| 900×650 | 保留左侧六大导航和设置；工作空间列表/详情纵向堆叠，目标身份与名称可同行或换行；主要动作仍在可见滚动流内；不依赖横向滚动。 |
| 1366×768 | 工作空间约 30/70 主从布局；页面正文两列只用于相互关联字段；主内容最大宽度约 1280–1440，不让表单无限拉长。 |
| 1920×1080 | 内容居中并设最大宽度约 1440–1520；额外空间分给详情、证据和辅助列，不按比例放大按钮/文字；避免大块无内容空白。 |

实际数值须在用户批准后，以真实 Qt 布局和视口渲染再校核。若主窗口可视工作区或缩放不可用，记为 BLOCKED/NOT_RUN，不调整 Windows 显示设置。

## 6. 双主题、密度及状态

- 蓝天/星夜继续使用 Palette 单一语义 Token；不建立页面自己的近似色板。
- 软背景、卡片表面和品牌色延续冻结体系；星夜保留层次，不机械提亮。
- 标准/紧凑仅通过既有密度 Token 生效；不按页面硬编码另一套高度/字号。
- 正常、悬停、选中、按下、禁用、焦点、错误、警告、部分完成和 UNKNOWN 都需可区分；每个状态至少有文字和图形/布局提示。
- 文字目标遵循 V0.15：普通文本至少 4.5:1，正文以 7:1 为优化目标；以实际渲染组合为准。

## 7. N-05：工作空间目标列布局收口提案

当前候选结构已按顺序、名称、身份、状态和操作分列；待补宽屏实机视觉证明。建议将目标列合同集中为：

| 列 | 标准视口建议 | 规则 |
|---|---:|---|
| 顺序 | 44–52 px | 序号/拖序或上下移操作有明确焦点；不随宽屏拉伸。 |
| 名称/类型 | 240–320 px | 对象名优先；类型作为次级行，不重复目标 ID。 |
| 身份/版本 | 220–300 px | 显示稳定登记身份与必要版本摘要；长路径可换行/截断并可查看完整值，不让列无限撑宽。 |
| 状态 | 90–110 px | 文本 + 图标；“可用/待确认/失效/未知”不只靠颜色。 |
| 行级操作 | 96–120 px | 同一位置容纳调整、移除等现有动作；移除与启动分离。 |

- 900 应用逻辑视口时，工作空间选择列表横向成为短选择行，详情全宽展开；目标名称和身份分两行，状态/操作保留短列，不出现单字竖排或横向滚动依赖。
- 1366 时显示完整列标题和对齐值。
- 1920 时列宽设上限，详情区居中，不向整屏无限展开。
- 每行名称、身份、状态与序号基线对齐；说明长文本由第二行/详情显示，不挤压操作列。
- 行为、对象身份核验和权限合同不变。该布局仍是设计提案，未改变 N-05 PARTIAL 状态。

## 8. N-06：逻辑像素与物理像素的测量口径

把控件 Token 明确作为 Qt Quick 逻辑像素（DIP）值。UIA/Win32 的窗口矩形通常以设备物理像素读取。对同一个控件必须分别记录：

1. QML 逻辑尺寸（implicitHeight、width、height）。
2. QScreen devicePixelRatio / Windows 当前缩放读取证据。
3. 原生窗口物理像素边界及 UIA BoundingRectangle。
4. 换算值：physical ÷ devicePixelRatio ≈ logical（允许 1px 舍入误差）。

参考换算（待实机核验）：

| DPI 缩放 | 紧凑控件 32 DIP | 紧凑导航 34 DIP | 标准控件 40 DIP |
|---:|---:|---:|---:|
| 100% | 32 px | 34 px | 40 px |
| 125% | 40 px | 42–43 px | 50 px |
| 150% | 48 px | 51 px | 60 px |

验收步骤：同一窗口、同一控件、双密度下同时记录 DIP 与 UIA 物理边界；先换算再比较 Token。禁止直接用 40 个 UIA 物理像素对比 32 DIP 后判定 Token 错误，也不得用 Qt scale-factor 模拟替代真实 Windows DPI。N-06 仍 PARTIAL，直至具备真实 DPI 来源、测量表和原生截图。

## 9. 本轮提案的预计影响与验证范围（若获批实施）

### 可能受影响的正式文件
- 外壳/通用：App.qml、TopBar.qml、Sidebar.qml、Palette.qml。
- 共用表面与状态：SectionCard.qml、ZDCard.qml、ZDButton.qml、ZDDialog.qml、StatusNotice.qml、ZDStatusBanner.qml、ZDPermissionCard.qml、ZDTextField.qml、ZDComboBox.qml、ZDNavItem.qml、ZDScrollBar.qml。
- 四个样板页面：HomePage.qml、WorkspaceCorePage.qml、AutomationPage.qml、WorkflowCenterPage.qml。
- 其余责任视实现触及：AllFeaturesPage.qml、QuickControlPage.qml、ClipboardPage.qml、FavoritesPage.qml、FilesPage.qml、DevicePage.qml、DeviceLivePanel.qml、DeviceTrendsPanel.qml、DeviceSelfCheckPanel.qml、DeviceHealthPanel.qml、AppsPage.qml、WindowSwitchPage.qml、SkillsCatalogPage.qml、PersonalKnowledgePage.qml、PersonalSkillsPage.qml、CoordinationPage.qml、SettingsPage.qml。
- 测试映射：只对实际被修改源码更新原有精确 source pin；不得增删节点或改变执行许可。

### 预计定向回归（未执行）
- 导航/公共组件：gui_closure01、gui_closure04，以及影响 App.qml/公共组件的既有 approved 页面加载与主题状态节点。
- 四个样板页面：gui_closure04、final_batch01；并按实际 QML 依赖加 workspace/automation/workflow/coordination 对应 approved 范围。
- N-05：包含 workspace 布局合同、900/1366 页面节点。
- N-06：包含双主题/双密度控件状态和高 DPI 原生测量（实机阶段单独核验）。
- 完成改动后，从当前 EE01 清单重新解析受影响范围；这里仅是候选矩阵，不授权扩大测试范围或运行 static_only。

本规范没有新建任何正式组件或产品功能。实施、哈希同步、测试范围必须等待设计批准后的统一施工令。

### 当前 EE01 来源映射交叉核对（只读计划）

按当前 test_scopes.json 中实际 source_sha256 引用集合解析，若未来实施对应源码差异，候选受影响的 approved 范围如下；这些是范围映射，不是本次执行授权：

- 外壳与公共组件文件（App.qml、Palette.qml、components/*.qml）：9 个：gui_closure04、function_closure02、function_closure03、function_closure04、function_closure05、product_realuse01、product_realuse10、product_realuse14、final_batch01。
- 四个代表页（HomePage、WorkspaceCorePage、AutomationPage、WorkflowCenterPage）：16 个：gui_closure04、function_closure01、function_closure02、function_closure03、function_closure04、function_closure05、product_realuse01、product_realuse02、product_realuse03、product_realuse04、product_realuse05、product_realuse10、product_realuse11、product_realuse12、product_realuse13、product_realuse14。
- 全部页面 QML：21 个：gui_closure04、function_closure01、function_closure02、function_closure03、function_closure04、function_closure05、product_realuse01、product_realuse02、product_realuse03、product_realuse04、product_realuse05、product_realuse06、product_realuse07、product_realuse08、product_realuse09、product_realuse10、product_realuse11、product_realuse12、product_realuse13、product_realuse14、final_batch01。

实现令下达后，应按实际修改文件重新解析、只更新受影响 source pin，并由 EE01 既有入口决定可执行范围；本设计评审不更改目录、不运行测试。

## 10. UX-REFINEMENT-DESIGN01-REVISION：独立视口与预览合同

### 独立完整应用逻辑视口

- 完整样板以四份独立 HTML 入口提供：`full-window/home.html`、`workspace.html`、`automation.html`、`workflow.html`。
- 应用容器本身设为 900×650、1366×768 或 1920×1080 CSS px；预览器工具栏明确在应用容器之外。该尺寸是设计逻辑视口，不是原生 Windows 窗口或 DPI 事实。
- 每个入口均可独立设置蓝天/星夜、标准/紧凑，并携带设置切换其他页面。
- 未来 Qt 实施的标准/紧凑只使用一组 DIP token：标准控件 40 DIP、紧凑 32 DIP；导航 40/34 DIP；行高 48/40 DIP；表面内边距 18/14 DIP；页面横向内边距 28/24 DIP；表格单元格纵向内边距 10/7 DIP。独立 HTML 仅以相同数值作为 CSS px 视觉样板，不是 DPI 验收。正文维持 15px 左右，不能因紧凑密度缩字。

### 自适应断点、宽度和换行

- 断点作用于应用容器宽度，而非整张前后对照网页：≤1100 CSS px 时，工作台主区纵向排列，工作空间列表变为可横向选择的短行、详情全宽；工作空间目标身份放在名称下方。
- 工作空间详情列采用 `minmax(0, …)`，顺序/状态/操作保留短列最小宽度；名称与身份不参与无限撑宽。名称短语正常换行，稳定 ID/路径允许任意长串断行。
- ≥1600 CSS px 时，内容宽度设最大值并居中；增加宽度分配给详情，不放大字体或控件，不把主列表拉成大空列。
- 表格与长字段必须可达；若某视口确需横向滚动，必须由实际设计说明，不能把裁切或操作溢出当作自适应。
- 600px 等更窄应用尺寸不属于本轮指定视口；浏览器若窄于所选逻辑视口，使用页面滚动查看完整样板，不改变应用逻辑宽高。

### 品牌与四次元结构

- 继续沿用冻结 V0.15 原有双层火焰 Logo SVG 和六大导航线性 SVG；样板临时字形、emoji 或占位符不构成正式品牌/图标变更依据。
- 四次元口袋暂保留上下左右十字形入口与中心火焰标识。十字整体居中，连接线穿过中心轴；四向节点在可用空间内等距分配并保持最小内容宽度。四宫格没有获批冻结。

### 比较证据合同

- 比较应尽可能同一逻辑窗口尺寸、同一主题/密度和同一业务事实。对照来源不匹配时必须标注差异；不得拿“有记录”对“无连接”证明布局效率。
- 本轮归档的四张旧截图文件为 1143×860 图片像素。该像素尺寸不等于窗口逻辑尺寸，也不足以证明截图对应同一业务事实。
- 只有独立 HTML 结构预览，未进行真实应用/同态截图；不得冒充 QML、Windows DPI、键鼠或业务验收。

### 可达性要求

- 所有预览按钮、页面跳转、视口选择具有可读标签与键盘焦点；图标仅作辅助，功能入口必须有文字。
- 可见焦点轮廓不可被密度、主题或滚动裁切；宽屏/窄屏重排后 Tab 顺序仍按页面阅读顺序。
- 内容与状态不单靠颜色表达；控件使用可读文本并满足既有 V0.15 对比度目标。当前 HTML 为待审提案，未做实际像素/浏览器渲染对比度验收。
