# FINAL-BATCH05-LAYOUT-REDESIGN-MIDGATE-FIX04 报告

日期：2026-12-04
分支：v2-final-batch05-layout-redesign-implement01
整改状态：完成本轮限定施工；等待 Antigravity 定向增量复核。MIDGATE 仍为 BLOCK / NOT ACCEPTED。

## 1. Git 身份与范围

施工前核验基线产品提交 e87b357d62f3e7203a1c211db48fc69d28b0d5e7，App Tree 65fbb816834afb4d2d1ec85565f51bf17eed9856；工作树干净。产品改动提交为 36401a9fbaf61684b34fc20287bc4a975ba3b66b，Tree c1fce7eb768e6818cc8b122d3e4c4c6c95ba3474，Parent 84bc4af8741694d51692baf6f4d54e6f4f67e0f8，App Tree 742bb8ce20024336ea2985912178b52bb493b928。

产品提交只修改九个获准文件：InlineBanner.qml、WorkflowCenterPage.qml、workflow_center_lab.py、workflow_center_bridge.py、HomePage.qml、ZDButton.qml、Sidebar.qml、ZDTabBar.qml、AllFeaturesPage.qml。V1、main.py、安全插件、正式测试、Pin、批准节点及权限锁均未修改。

## 2. 九项整改账本

| 项目 | 结果 | 实际变化与证据 |
|---|---|---|
| BLK-C01 InlineBanner 展开高度 | FIXED / 定向探针 PASS | 紧凑横幅收起时维持 36 px；展开后高度按内容计算。本轮可见窗口中使用 396 字合成长说明，实测展开 158 px、正文未溢出、下方页签不重叠；再次收起恢复 36 px。 |
| BLK-C02 UNKNOWN 警示遮挡 | FIXED / 定向探针 PASS | 警示正文与“只读复核”按钮改为 RowLayout 同级项目，原 objectName 与复核入口保留。900×650、1366×768 均核对同级关系、正文可见、按钮不遮挡且无矩形重叠。没有点击复核，不产生授权或业务动作。 |
| BLK-C03 搜索/分类影子状态与读取一致性 | FIXED / 定向探针 PASS | Bridge 属性成为 QML 唯一筛选事实来源；直接调用真实 Bridge setter 后，搜索命中、无匹配、分类命中与无匹配均同步显示。非法类别、超长及含 NUL 查询被拒绝；断连时控件禁用并显示不可用。隔离 SQLite 读取异常及 count/list 数量不一致均闭锁为 unverified，明确不能当作空列表。任务数与运行数保持 0。 |
| POL-01 首页近期任务卡对齐 | FIXED / 定向探针 PASS | 900×650 与 1366×768、蓝天及星夜样本中，近期任务卡右边缘均与状态栏对齐。 |
| POL-02 按钮文字完整性 | FIXED / 定向探针 PASS | “管理常用入口”在蓝天/星夜、标准/紧凑及两种窗口样本中完整显示；文本绘制宽度 84 px，控件文本区域 89 px。 |
| POL-03 窄栏设置图标居中 | FIXED / 定向探针 PASS | 900×650 紧凑侧栏中图标与按钮中心差 0.5 px。 |
| POL-04 溢出菜单勾选态 | FIXED / 定向探针 PASS | 七项菜单全部真实可见、可勾选，只有当前 tab3 显示选中态；没有修改页签导航合同。 |
| POL-05 重复 objectName | FIXED / 定向探针 PASS | AllFeatures 页面中三个关键对象名各出现一次，保留 personal-skill-editor 实际动作对象及页面入口。 |
| POL-06 无障碍、警告色与取消守卫 | FIXED / 定向探针 PASS | 工作流编辑器 UNKNOWN 状态显示警告色；未解决时取消按钮禁用，状态恢复后重新启用。步骤操作的 Accessible Label 可读，Tooltip 绑定已核对。任务数为 0。 |

## 3. 验证方法与结果

在 Python 3.12.4、PySide6 6.8.3 环境运行 fix04_targeted_probe.py。测试窗口为可见 Qt Quick 窗口，使用软件渲染及 QtTest 合成输入；所有工作流均为隔离 SQLite 中的无害合成记录。探针最终记录为 PASS，warnings 为空；13 个顶层检查组及其子检查全部 PASS。最终原始运行记录为 run-06.log，结构化结果为 fix04-targeted-probe.json。

关键行为观察：
- Ctrl+K 未选中候选时，Enter 和 Return 均不改变路由、不触发导航事件，面板保持打开。
- 明确用 Down 选择候选后，Return 产生一次页面变化，由 home 定位到 workspace；任务数前后为 0。
- 搜索、分类、空结果、读取失败及数据数量不一致由真实 Bridge setter/隔离适配器观察，不靠手动同步 QML 影子数据。
- 七页签菜单通过生产 ZDTabBar 组件打开并读取菜单项的实际 checkable/checked 状态。
- ZDButton 在正式 QML 中有 395 处声明、分布于 26 个文件。本轮检查共享宽度调整的调用影响，并在真实首页按钮及授权/工作流相关控件上核验文字与状态；这不代表 395 个调用点逐一进行了渲染验收。
- 截图逻辑窗口尺寸由 QWindow.resize 设置。截图栅格为约 1.25 倍逻辑尺寸；本次没有单独验证系统 DPI 设置，不能据此声称 100%/125%/150% DPI 验收通过。
- 本轮不是物理鼠标/键盘或 UIA/Narrator 验收，也不是 EE01 正式测试。未执行审批、工作流运行、应用启动、剪贴板操作或任何外部副作用。

## 4. 截图与对照

本报告所附 ZIP 包含 18 张 FIX04 可见窗口截图及对应索引，并从 FIX03 归档复制了相关基线截图用于对照。旧截图均保留其来源与名称，标记为“FIX04 前的 FIX03 归档画面”，不称为本轮即时复现。InlineBanner 的原始展开缺陷没有同条件基线截图；对此以 Closure01 根因记录及原始源码差异说明，不伪造基线截图。

不同截图条件、图像像素尺寸、主题、密度、来源提交及 SHA-256 见 screenshot-index.csv。FIX04 窗口截图均来自当前候选；它们是可见 Qt 软件渲染/程序化探针证据。

## 5. 安全、测试合同与历史材料

Python 变更限于用户追认的工作流配置只读状态与筛选属性、读取数量一致性闭锁；没有修改 SQL 结构、写入逻辑、权限、事务、UNKNOWN 恢复、审批、调度或运行机制。

正式测试、Pin、EE01、批准节点、main.py、安全插件、V1 及 static_only 状态均未变更。Closure01 报告所列 7 项固定哈希、5 项断言迁移及 12 个缺少 Pin 覆盖文件仍留在测试合同账本中，本轮未同步或改写。

对本机 Closure01 归档重新核对时，报告与筛选清单文件哈希匹配；C_TEST_CONTRACT_AND_SCOPE_IMPACT_MANIFEST.json 匹配。A_NINE_ITEMS_REVERIFICATION_MATRIX.csv 的 SHA256SUMS.txt 记录值为 d6eac7d73e5ed880a2b15200960514cf8f83ba48f3006abdd2266cdfffd5d076，本机文件实测为 262c3ee280e40b3443c2bad7c37b736e31fc4e55e07168b47ff67454ae6d0334。原始文件和原清单均未改写；该历史归档差异随包附注，未影响 FIX04 产品验证结论。

## 6. 保留事项与停止点

仍待 Antigravity 对 FIX04 增量独立复核。物理 Windows 键鼠/UIA、真实系统 DPI 矩阵、1920×1080 原生逻辑窗口、用户数据及长期稳定性未验证。不得将这些截图或探针视为原生交互验收。正式测试及 Pin 治理留待后续授权。

本报告不宣布 MIDGATE 通过、不宣布 NATIVE READY。完成本轮限定整改后停在中间门禁，等待 Antigravity 定向复核及总控裁决。
