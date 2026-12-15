# 阶段 D：页面模板收口与集中交付

## 结论

阶段 D 已完成限定范围的页面模板适配、真实 Qt 6 产品运行矩阵、键盘焦点探针和源码自检。它是四阶段集中施工中的最后一阶段；候选仍等待总控验收及视觉最终冻结。本报告不代表发布、业务门禁或文件整理执行能力获准。

## Git 身份与来源

- 分支：`v2-final-batch05-layout-redesign-implement01`
- D 阶段父提交（阶段 C）：`712ffe5f470708b73ce63a25a73b375795a04056`
- 父 Tree：`14046804100ce2e68c6581cc30ce266f4eb06232`
- 父 App Tree：`3c45f2ee8c53d1cb72df80959da38a15a715353b`
- 父提交关系：阶段 C 的 Parent 为 `6e1baa16e2f7b3cf8571799885b77c8cff4409b4`
- 设计权威：ZD Design System V1.0 方案书 SHA-256 `01a8affaaefa105ea771e4d9b1229e103187851ec3e919721a567bee585d38cc`
- 独立 HTML 原型 SHA-256 `410ee1c2c9f15a8437931c237e00410c4aa3cd8368e536155604d8af99d3dc60`
- D 阶段 App Tree（源码差异已暂存且独立复算）：`c2eac5a2f34f90fe0246dd14e7487aa036b319b2`。
- 最终 D 提交身份与 Product Tree 记录在提交后生成的外置交付回执中，以避免提交自引用。

A、B、C 阶段已分别提交、自检并留存报告：

| 阶段 | Commit | Tree | Parent | App Tree |
|---|---|---|---|---|
| A：共享设计底座 | `0d006d9f245f80a62e51a71718e589487d3307d8` | `a0f22a903c660161fb97025a1f2ed57ea63a4ae1` | `0550b7038e84127b16cc5dd8273f338301dc1353` | `0151642163ade9a9a4b8fe14c37ec485349684f5` |
| B：全局框架 | `6e1baa16e2f7b3cf8571799885b77c8cff4409b4` | `35a02657fb199b84b651cf6dd2c953b4ca214faa` | `0d006d9f245f80a62e51a71718e589487d3307d8` | `04655779b416c5ad8649a3b4da96f984ac75237e` |
| C：四次元工作台 | `712ffe5f470708b73ce63a25a73b375795a04056` | `14046804100ce2e68c6581cc30ce266f4eb06232` | `6e1baa16e2f7b3cf8571799885b77c8cff4409b4` | `3c45f2ee8c53d1cb72df80959da38a15a715353b` |

## D 阶段施工范围

仅修改 QML 展示、页边距及空态呈现；未修改 Python、服务、授权、安全合同、数据库、稳定路由定义、正式测试、Pin、Runner、安全插件或 approved nodes。

| 文件/页面 | D 阶段调整 | 保持项 |
|---|---|---|
| `components/FavoriteEmptyWell.qml`（新增）、`components/qmldir` | 将工作台及常用入口共用的虚线空态槽抽为组件 | 原空态文字、位置语义及 `homeFavoritesEmpty` / `favoritesEmptyState` 子项 objectName 保留；工作台口袋插画不动 |
| `pages/HomePage.qml` | 使用共用空态组件 | 四次元口袋、原插画、红金灯火、金色星形及四向入口保持 |
| `pages/FavoritesPage.qml`、`QuickControlPage.qml`、`CoordinationPage.qml` | 去除与全局顶栏重复的页内标题，保留页面操作行；接入响应式 `Metrics.pageInset()` | 返回/刷新按钮、提示、业务内容及路由保持 |
| `pages/AutomationPage.qml`、`ClipboardPage.qml`、`SkillsCatalogPage.qml`、`WorkflowCenterPage.qml`、`WorkspaceCorePage.qml`、`SettingsPage.qml` | 页边距改用现有响应式 Metric，减少窄窗固定边距挤压 | 控件、状态、业务调用和安全提示保持 |
| `pages/DevicePage.qml` | 提升四个页签的字号、选中/悬停/键盘焦点辨识度 | 当前页身份、切换、监测生命周期合同保持 |
| `pages/AllFeaturesPage.qml` | 状态列单行省略，增加完整状态的 tooltip 与 Accessible.name | 状态原文及业务状态来源保持，不删除状态文字 |
| `pages/FilesPage.qml` | 在可选筛选字段前增加轻量分隔层级 | 文件搜索字段、授权及底部操作合同保持 |

D 阶段涉及 13 个既有页面文件、一个新复用组件及 `qmldir` 注册，共 15 个应用源码文件。没有改动 `ZDButton`、`SectionCard`、`ZDIcon`、全局主题或导航框架。

## 26 项页面责任运行矩阵

下列是本轮渲染矩阵中的 26 个页面/子视图责任（部分责任共享同一正式页面）；每项均在蓝天/星夜 × 标准/紧凑四种真实设置组合下捕获，分别覆盖 1366×768 和 900×650。

| ID | 责任视图 | ID | 责任视图 |
|---|---|---|---|
| home | 工作台 | workspace | 工作空间 |
| clipboard | 剪贴板文本 | files | 文件 |
| apps | 应用 | personal-notes | 私人闪记 |
| local-index | 本地资料索引 | personal-skills | 个人技能 |
| favorites | 常用入口 | all-features | 全部工具 |
| command-palette | Ctrl+K 定位面板 | quick-control | 快捷控制 |
| running-windows | 运行窗口 | skills-catalog | 通用技能目录 |
| automation | 自动化中心 | workflow-list | 工作流列表 |
| workflow-editor | 工作流编辑 | coordination | 协调与洞察 |
| read-only-insights | 只读洞察 | proactive-coordination | 主动协调 |
| scenario-rules | 情境规则 | device-profile | 设备实时监测档案 |
| device-trends | 设备历史趋势 | device-health | 故障与健康记录 |
| device-self-check | 本地自检与报告 | settings | 设置 |

## 定向 Qt 6 验证

使用准确解释器 `D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe`，Python 3.12.4、PySide6 6.8.3、Qt 6.8.3。通过正式 `v2/app/main.py` 产品组合启动全新隔离用户档案；每个场次读取实际 `sessionMode=product`、窗口逻辑尺寸、字体清单、主题/密度 Preferences 与 SettingsPage Token。主题及密度仅通过设置页可见控件的 QtTest 鼠标事件更改，不直接写 Preference 值。

| 场次 | 责任视图数 | 主题/密度组合 | 窗口 | QML 运行警告 | 字体族/中文字体 |
|---|---:|---|---:|---:|---|
| Before | 26×4=104 | 蓝天/星夜 × 标准/紧凑 | 1366×768 | 0 | 230；8 个已识别中文字体族 |
| Before | 26×4=104 | 蓝天/星夜 × 标准/紧凑 | 900×650 | 0 | 230；同上 |
| After | 26×4=104 | 蓝天/星夜 × 标准/紧凑 | 1366×768 | 0 | 230；同上 |
| After | 26×4=104 | 蓝天/星夜 × 标准/紧凑 | 900×650 | 0 | 230；同上 |
| Focus | 4×4=16 | 蓝天/星夜 × 标准/紧凑 | 1366×768 | 0 | 230；同上 |
| Focus | 4×4=16 | 蓝天/星夜 × 标准/紧凑 | 900×650 | 0 | 230；同上 |

四个前后矩阵共 416 个有效页面场景；两个焦点矩阵另有 32 个有效场景。截图总捕获 448 张，其中 SHA-256 去重后为 392 个不同图像内容。相同哈希不重复计作独立视觉结果。有效场次逻辑尺寸均与请求相符；实际截图缩放约 1.25 倍。所有有效场次正常关闭；脚本只清理由自身创建、路径及命名已核验的临时隔离档案。

焦点探针通过真实 QtTest Tab 按键事件读取 `activeFocusItem`。32/32 场景均观察到控件 `visible=true`、`enabled=true`、`activeFocus=true`。焦点目标实际分布：`nav_home` 16 次、`nav_workspace` 8 次、`deviceHealthTab` 8 次。焦点截图随原始记录存档。此项证明 Qt 事件和焦点状态可见，不替代实体键盘、UIA 或辅助技术验收。

Ctrl+K 场景使用 QtTest Ctrl+K 按键事件，只打开导航定位面板；未触发命令或业务执行。页签场景使用实际 Qt 鼠标事件。场景路由覆盖通过产品 Shell 既有 `navigate()` 入口执行。测试未发起保存、授权、任务、工作流、文件操作、剪贴板读取或设备采样。

主要运行记录：

- `qt6_matrix_before_1366x768_886b8583590e4ce78ef2d516d895c1a3.json`
- `qt6_matrix_before_900x650_d97cd868bca44df4871e2c7dd9a7e4d5.json`
- `qt6_matrix_after_1366x768_21045fd455ba4b26a0d52465f7e4eeef.json`
- `qt6_matrix_after_900x650_5973b9fda84e4a3485895d6302dfc141.json`
- `qt6_matrix_focus_1366x768_3e08b8e6c5374882b66e4e0cb001a8eb.json`
- `qt6_matrix_focus_900x650_ccdf024df02e40ceac2c5c8d080f4db9.json`

各 JSON 内含每个场景的主题、密度、逻辑/像素尺寸、窗口色、截图路径、SHA-256、交互记录及字体信息。`screenshots/before/`、`after/` 和 `focus/` 存放原图。

## 探针失败记录与处置

以下未通过场次保留在本目录，不计入有效矩阵，不回写旧记录：

- 早期图像探针试图对 QML QObject wrapper 调用 `isVisible()`，该 wrapper 未暴露该 Python 方法；修改探针读取 QML `visible` 属性。初次不完整采集的 11 张图保存在 `screenshots/failed_attempts/`。
- 设置页查找、工作流溢出页签对象发现、运行窗口页 objectName 及命令面板可见性检查曾采用错误查找假设；后续按实际对象树及实际 Ctrl+K 行为修正。失败 JSON 保留原始 traceback/警告。
- 一次实际产品加载发现 D 阶段 `DevicePage.qml` 的重复 font 属性赋值，QML 报告 “Property has already been assigned a value”；已改为逐项赋值并重新完成全部 After 矩阵，最终运行警告为 0。
- 后续一次复用组件未登记 `qmldir` 导致的加载失败已通过登记修复，并由全部 After 场次重新覆盖。

`failed_probe_attempts.json` 与所有未通过矩阵 JSON 保留原样；`probe_attempt_disposition.md` 逐条列出其证据位置和处置。失败探针反映的探针缺陷或当时的实现错误没有计作 PASS。

## 品牌、业务及测试合同保护

- 工作台原有口袋插画、红金灯火、金色星形、四向入口以及 A—C 已完成的四次元星盘保留；可在 After 原图核对。
- D 阶段未修改 43 个稳定入口定义或导航路由。旧 objectName `homeFavoritesEmpty` 与 `favoritesEmptyState` 仍可通过新组件子标签定位。
- 仅改动 QML 视觉代码；无 Python、服务权限、业务状态机、数据库、正式测试、Pin、Runner 或安全插件改动。
- 继承阶段 C 报告登记的历史测试合同冲突：`v2/app/tests/test_gui_closure04.py` 对 `homePocketTools → all` 的断言与现有产品入口 `device` 不一致。本阶段未修改或运行正式测试，保留现有产品路由并继续等待治理。
- 未运行正式 pytest、EE01、static_only、历史批准范围或安全测试。

## Pin 与 App Tree

只读检查发现唯一 `product_source_pins.json` 为 `v2/app/evidence/knowledge_core02_children/product_source_pins.json`，其中六个源文件 Pin 全部指向文件整理后台模块；本轮 15 个 QML/组件文件均不在这些源 Pin 中，Pin 文件保持未改。D 阶段会改变 App Tree；三个文件整理正式范围 85 节点的目标 App Tree 迁移继续挂账，不在本轮同步 Pin 或运行身份。

## 尚未验证 / 保留责任

- 实体 Windows 鼠标、键盘、UI Automation、中文 IME、100%/150% DPI、1920×1080 人工原生验收未执行。
- QtTest UI 事件和软件渲染不等同于人工可用性或无障碍认证；未作全产品 WCAG 认证。
- 未对所有内容滚动及每个业务操作逐一执行；本轮是全 26 责任视图的视觉/加载矩阵与限定焦点探针。
- 最终 Git Product Tree、Commit、App Tree、Bundle、ZIP 及哈希以外置交付回执为准。
- 总体状态仍是 `INTEGRATION BLOCK / NOT RELEASE READY`，`FUNC-15 PARTIAL`；不开放 `file.organize`，不解锁 `FILE-CORE03`。
