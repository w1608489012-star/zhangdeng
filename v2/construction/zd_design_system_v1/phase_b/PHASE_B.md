# 阶段 B：全局框架

## 基线与范围

- 产品分支：`v2-final-batch05-layout-redesign-implement01`
- 施工基线 Commit：`0d006d9f245f80a62e51a71718e589487d3307d8`
- 基线 Product Tree：`a0f22a903c660161fb97025a1f2ed57ea63a4ae1`
- 基线 App Tree：`0151642163ade9a9a4b8fe14c37ec485349684f5`
- 本阶段只调整 `App.qml`、`Sidebar.qml`、`TopBar.qml` 和 `Metrics.qml` 的全局框架表现。
- 未修改 Python、权限、安全机制、数据库、业务状态、功能路由、正式测试、Pin、Runner 或安全插件。

## 实施内容

- 侧栏按批准名称分为“常用工作”和“效率与工具”；六个主入口及独立设置入口的路由与 `nav_*` objectName 保持原样。
- 全宽侧栏以 216 px（标准）和 204 px（紧凑）呈现；900 px 窄窗统一采用 64 px 图标栏。分组标题在宽栏可见，窄栏用分隔线表达分组。
- 窄栏图标保留原 `Accessible.name`、启用状态与焦点框，并增加悬停/键盘焦点名称提示。
- 保留掌灯灯标，侧栏副标改为“四次元 · 本机工作台”。首页原四次元口袋、红金灯火、金色星形与四向入口未修改。
- 顶栏边距改用 `Metrics.pageInset()`；页面标题、搜索定位、Ctrl+K 提示、会话范围与原导航信号保持原有对象身份和行为。
- 会话胶囊宽度按文字、状态点、下拉图标和内边距合计计算。状态点保持中性，不根据会话文案推断风险或可用能力。

## 整改前后记录

第一轮产品截图发现会话文字被状态点和下拉图标挤成省略号。整改前截图为：

- `screenshots/files-light-standard-1366x768.png`
- SHA-256：`0CF51912CEB66FE252C758C7959BB39868A3E9325520389E57960BB6EED9311B`

调整宽度预算后，同条件正式产品场景的会话文字完整，Qt `Text.truncated` 实测为 `false`：

- `final_1366/screenshots/files-light-standard-1366x768.png`
- SHA-256：`8D0FC750833C60325984D95DE3AE72804D96666100BD37E412D9C8C6B7AC7E2D`

## Qt 6 验证

环境使用 `D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe`：Python 3.12.4、PySide6 6.8.3、Qt 6.8.3。使用正式 product 装配路径及每次新建的临时隔离档案；主题和密度均通过 SettingsPage 控件切换并从实际设置值读回。

| 逻辑视口 | 场景数 | 字体族 | QML 运行警告 | 侧栏与顶栏结果 |
|---|---:|---:|---:|---|
| 1366×768 | 32 | 230 | 0 | 标准 216 px、紧凑 204 px；两个分组标题与全部7个入口可见、启用、无障碍名称正确 |
| 900×650 | 32 | 230 | 0 | 两主题、双密度均为64 px侧栏；7个入口可见、启用、无障碍名称正确；分组标题收起并保留分隔线 |

两组截图均来自实际 Qt 6 product 组合，各覆盖蓝天/星夜、标准/紧凑及8个代表路由。`final_900/screenshots_900/` 另含两个独立交互截图：

- 悬停：真实 Qt 鼠标移动到 `nav_files` 后，按钮实际 `hovered=true`，显示“文件”工具提示；页面仍为 `home`。截图 SHA-256：`5881D9E4152347C7065A6285D83B826FCD84D61CA7B7C4DBE7AE9F0A6B7E6C3B`。
- 焦点：Tab 从 `nav_home` 移动到 `nav_workspace`；实测 `activeFocus=true`、`visualFocus=true`，焦点框清楚可见，路由仍为 `home`。截图 SHA-256：`62A384AA471AA680A67742B618EC34C98F1B5C2B77748C07063A5485B285DB82`。
- 搜索定位：对 `topSearchButton` 执行真实 Qt 鼠标事件后，`commandPalette.visible=true`，页面未切换；Esc 后面板关闭。
- 会话详情：点击 `sessionStatusChip` 打开原详情对话框，点击 `closeSessionDetails` 后关闭；页面路由保持不变。
- `sessionStatusLabel` 在两个逻辑视口的4组主题/密度设置中均 `truncated=false`。

`qml_compile_all.json` 记录全量56个 QML 组件均为 Ready。对 `Sidebar.qml`、`TopBar.qml`、`Metrics.qml` 运行 Qt 6 `pyside6-qmllint`，最终退出码为0且无诊断。开发过程中出现的3条早期静态提示保存在 `qmllint_initial_warnings.txt`，其引用已随样式调整消除。最终产品运行日志为0条 Qt/QML warning。

## 保护项与边界

- `nav_home`、`nav_workspace`、`nav_files`、`nav_automation`、`nav_personal-skills`、`nav_all`、`nav_settings`、`topSearchButton`、`sessionStatusChip`、`sessionDetailsDialog` 和 `closeSessionDetails` 均保持。
- 搜索按钮继续调用原 `openSearch()`，只打开定位面板；没有改变 Ctrl+K 仅定位、不执行的合同。
- 会话状态保持文字原样展示，并使用中性点；没有修改底层状态或能力。
- 48个原有未跟踪 `ee01-*-summary.json` 文件均未修改、删除或纳入提交。
- 正式主题、正式资料及业务数据未触碰；本阶段不执行真实任务、工作流或文件操作。

## 未覆盖事项

本阶段没有执行 Windows 原生物理键盘/鼠标、UI Automation、中文 IME、100%/150% DPI 的最终验收；这些仍属后续原生验收责任。阶段 C、D 的页面施工及全26页视觉验收尚未开始。
