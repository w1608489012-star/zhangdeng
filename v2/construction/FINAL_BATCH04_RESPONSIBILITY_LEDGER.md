# FINAL-BATCH04 责任账本｜N-01 至 N-07

本账本记录 V0.15 独审遗留项在正式应用中的处理。历史独立样板结论保留在各自证据中；下表反映当前正式候选实现。真实可见 Windows / DPI 验收未执行，不以 offscreen 证据销账实机责任。

| 编号 | 正式候选处理 | 状态 | 当前证据与边界 |
|---|---|---|---|
| N-01 | 正式状态条和权限提示使用 ZDIcon 原创矢量勾号/状态图形，替代 Unicode 符号依赖。 | FIXED（程序渲染） | GUI-04 双主题、双密度组件状态测试；系统字体及真实显示器验收留 Batch 05。 |
| N-02 | ZDTextField 使用 Theme.Palette 的语义占位文字 Token，主题切换沿单一 Theme.Palette 生效。 | FIXED（程序渲染） | Theme.Palette 与组件源码；GUI-04 双主题状态测试。真实实机观感留 Batch 05。 |
| N-03 | 正式 App.qml 的 Ctrl+K 候选点击走既有身份核验与导航路由，只导航一次，不执行目标业务。 | FIXED（正式路径） | gui_closure04::test_formal_ctrl_k_mouse_candidate_navigates_once_without_execution_writes；独立 V0.15 样板修复 RED/GREEN 仍保留在历史证据。 |
| N-04 | 所有应用内确认弹窗使用 ZDDialog 自定义主题 Header；原生系统 FileDialog / FolderDialog 保留平台外观。 | FIXED（应用弹窗） | QML 装载及双主题页面测试。系统文件选择器不属于应用自绘弹窗。 |
| N-05 | 四次元口袋四向入口等宽等高、居中布置；共享卡片及按钮采用一致内边距/文字对齐；工作空间目标行分为序号、名称/身份、状态及操作列。 | FIXED（结构与程序装载） | gui_closure04 对口袋几何、900/1366 页面加载及目标列结构的测试。目标行真实窗口视觉位置未验收，留 Batch 05。 |
| N-06 | 正式主题 Token 单一来源统一标准/紧凑尺寸；紧凑主控件 32 px、导航项 34 px；V0.15 独立样板 Tokens.qml 的紧凑值对齐。 | FIXED（源码合同） | GUI-04 页面/控件测试及 Token 文件。真实 DPI 100/125/150 留 Batch 05。 |
| N-07 | 六大导航、设置独立入口、正式中文路由标签接入正式 App.qml；43 个稳定 ID 保留在功能目录与入口映射。未知路由回落到目录，不显示泛化英文页面。 | FIXED（路由接入） | gui_closure04 路由、目录、导航守卫测试；43 ID 与页面表面映射见 FINAL_BATCH04_REPORT.md。 |

## 历史样板 N-03 证据

V0.15 独立原生样板的 Ctrl+K Repeater 曾因 delegate 未声明 required index 导致鼠标点击报 ReferenceError。历史 RED/GREEN 仍由原始 evidence 文件保留。该修复仅说明独立样板的历史问题；正式应用路径以 Batch 04 的正式 Ctrl+K 测试单独核验，不能将两者混为同一证据。

## 证据边界

- GUI-04 通过 EE01 命名入口运行，使用 Qt/PySide6 offscreen；不等于真实 Windows 可见窗口验收。
- 900×650 与 1366×768 有页面装载及既有程序布局合同；本文不声称真实显示器截图、DPI、中文输入法或整机生命周期通过。
- N-05 目标列新增项是 QML 结构断言；未取得实机像素级对齐证据。
- Batch 05 继续负责真实 Windows DPI、可见窗口和全页面体验矩阵。
