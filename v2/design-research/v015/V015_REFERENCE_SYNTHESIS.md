# V0.15 设计研究｜参考原则与原创转译

本批设计从掌灯已批准的“四次元·蓝天与星夜”视觉方向出发。下面的资料用于指导结构、状态和原生组件技术，不复制商标、图标、插画、专有组件或产品界面。

| 来源 | 可参考原则 | 对掌灯的转译 | 不照搬的部分 |
|---|---|---|---|
| [Microsoft Fluent 2](https://fluent2.microsoft.design/) 与 [Design Tokens](https://fluent2.microsoft.design/design-tokens) | 语义 token、跨主题一致性、组件系统 | raw token 与语义 token 分层；双主题共享组件行为 | 不复制 Fluent 的色板、图标、圆角比例或品牌语言 |
| [Windows app design](https://learn.microsoft.com/en-us/windows/apps/design/) | 清楚、可访问、响应式、符合桌面操作 | 900/1366/1920 布局、鼠标键盘并重、保留 Windows 字体和窗口习惯 | 不把产品做成默认 WinUI 控件样板 |
| [Apple HIG: Design principles](https://developer.apple.com/design/human-interface-guidelines/design-principles/) 与 [Layout](https://developer.apple.com/design/human-interface-guidelines/layout) | 内容排序、信息层级、简单但不空洞、跨输入方式的一致上下文 | 先突出继续工作和对象详情；导航控件位置稳定；状态反馈与操作风险匹配 | 不移植 macOS 菜单栏、交通灯按钮、字体或窗口装饰 |
| [Linear 视觉刷新说明](https://linear.app/now/behind-the-latest-design-refresh) | 高密度内容保持清晰；弱化抢占注意力的导航；削减累积性复杂度 | 主内容优先、导航安静、统一动作位置；控制卡片数量 | 不照搬 Linear 的深色产品画面、图标、页面层级或品牌 |
| [Raycast 搜索栏](https://manual.raycast.com/search-bar) | 单一搜索入口、键盘优先、收藏/动作可发现 | Ctrl+K 搜索页面与对象，结果预览身份并定位；常用入口可收藏 | 不开放任意动作、扩展商店、启动命令或复制其键盘图形语言 |
| [Qt 6.8 自定义 Controls](https://doc.qt.io/qt-6.8/qtquickcontrols-customize.html) | 可替换控件 QML 外观、复用原模板语义 | 公共 QML 控件继续继承 Qt Controls，集中实现 background/content/indicator/popup | 不用 Basic 默认皮肤直接交付，也不从零重造键盘语义 |
| [WCAG 2.2](https://www.w3.org/TR/WCAG22/) | 普通文字对比、可见焦点、状态不只靠颜色、快捷键可控 | 颜色计算与焦点状态纳入样板脚本；红/黄状态同时带标签；减少动画偏好 | WCAG 是网页内容标准，本批借用其检验指标，不宣称掌灯 QML 产品已符合 WCAG |

## 原创资产声明

- 灯火标志和四向“口袋”几何图形由本项目 QML/HTML 原生矢量几何绘制，不使用外部图像或字体图标。
- QML 字体优先使用系统已有 Microsoft YaHei UI/Segoe UI；不把系统字体文件打进包。
- 没有引入第三方图标包、图库或需要再分发许可的资产。

## 经典设计资料与引用边界

Batch 04 执行合同及原则转译见 [V015_CLASSICAL_DESIGN_SUPPLEMENT.md](V015_CLASSICAL_DESIGN_SUPPLEMENT.md)。该补充只引用公开书目页和规范页，不转录原著，不虚构章节或页码；60–30–10 被明确作为项目内部配色启发式，不归因于作者。

补充核对的书目入口：

- 梁景红，《写给大家看的色彩书：设计配色基础（第 2 版）》：[台湾高等教育出版社](https://abooks.com.tw/book_introduction/1640089.html)。
- Josef Albers, *Interaction of Color*：[Yale University Press](https://yalebooks.yale.edu/book/9780300179354/interaction-of-color/)。
- Robin Williams, *The Non-Designer’s Design Book*：[Peachpit](https://www.peachpit.com/store/non-designers-design-book-4th-edition-9780133966152)。
- Adam Wathan 与 Steve Schoger, *Refactoring UI*：[作者项目页](https://www.refactoringui.com/)。
- Jenifer Tidwell、Charles Brewer、Aynne Valencia, *Designing Interfaces*, 3rd ed.：[O’Reilly](https://www.oreilly.com/library/view/designing-interfaces-3rd/9781492051954/)。
- Alan Cooper、Robert Reimann、David Cronin、Christopher Noessel, *About Face: The Essentials of Interaction Design*, 4th ed.：[Wiley](https://www.wiley.com/en-us/about-face-the-essentials-of-interaction-design-4th-edition-p-9781118766576)。

## 研究边界

页面资料在本轮施工日期读取。Apple HIG 提供了 Markdown 版本用于机器可读；Windows 与 Qt 页面按官方当前/6.8 文档阅读。Raycast 是 macOS 产品，其搜索栏与键盘优先原则仅作为模式参考。所有产品判断需再经总控和用户视觉裁决。
