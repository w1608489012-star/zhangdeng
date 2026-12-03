# FINAL-BATCH05-LAYOUT-REDESIGN-MIDGATE-FIX03 报告

状态：**MIDGATE / NOT ACCEPTED**。本报告记录 FIX03 候选和程序化隔离证据，供 Claude 独立复验及总控裁决；不表示中间门禁通过。

## 1. 身份与施工边界

- 分支：`v2-final-batch05-layout-redesign-implement01`
- FIX03 产品源码提交：`e87b357d62f3e7203a1c211db48fc69d28b0d5e7`
- Tree：`37ed7727cb136442f4b91e56f497a530f5fbeb84`
- Parent：`47e7c3fb1ce18f3afc8f6401359676b633960593`
- App Tree：`65fbb816834afb4d2d1ec85565f51bf17eed9856`
- 产品源码差异：6 个文件，143 insertions / 29 deletions。未修改正式测试、Pins、批准节点、EE01 runner、权限插件、后端核心服务或 V1。
- FIX02 候选与历史证据保留；本报告不覆盖历史记录。

## 2. 九项责任状态

| 项目 | 处置 | 当前证据与结论 |
|---|---|---|
| 01 页签宽度计算 | FIXED（程序化可见窗口） | 三页签总测量宽度 319 逻辑像素，标准容器宽 340：1366 标准、900 标准、900 紧凑均不显示溢出按钮。七页签 686/260 的压力场景显示溢出；七项文字完整、可见、启用，当前勾选准确。键盘选择 `activity` 与鼠标选择 `event-log` 各触发一次选择，内容标识同步变化。 |
| 02 工作流状态表达 | FIXED（合成状态） | `workflowDraftStatus` 保留 Bridge 原始状态；warning 只控制提示等级，不过滤事实文本。失败、UNKNOWN、撤销、取消、阻断、未连接不会与“配置可保存”肯定描述并列。已连接状态的横幅描述核验范围/安全边界，不推断授权或保存许可。 |
| 03 确认空结果判定 | FIXED（合成状态） | 只有读取成功、计数为 0、可见列表为空、无选中对象且无 unresolved/警告时显示确认空结果。覆盖 N>0 搜索无匹配、分类无匹配、N>0 但未筛选列表为空、unresolved 且计数 0、Bridge disabled、状态/计数/列表不一致。列表页和编辑页各一份，共 12 个情形、24 张截图；异常状态显式警告，不显示成确认空结果。 |
| 04 首页几何 | FIXED（同条件截图及实测几何） | 1366 下继续条与右侧状态栏右边缘差由 12px 收敛为 0；顶栏后间距由 0 增至 12px。900 下状态栏与继续条左右边缘差由 -16/+16px 收敛至 0/0；顶栏后间距同为 12px。内容边界来自实际布局容器，不以固定屏幕坐标适配。蓝天/星夜、四次元口袋及品牌保持。 |
| 05 工作流步骤名称与操作区 | FIXED（有限程序化可达性） | 步骤标签改为自然换行，QML 提供完整 Accessible.name/ToolTip；上移、下移、移除保留稳定 objectName、Accessible.name 和提示。900×650 四步合成编辑器实际滚到底部后，末步完整处于可视区；内容高 663、视口高 538，滚动距离 125；上移和移除可见且启用，末步下移可见但按边界规则禁用。探针读取不到 Qt 附加的 Accessible.name/ToolTip 属性值，因此读屏器呈现仍未验证。 |
| 06 设置说明间距 | FIXED（截图核查） | 设置页说明增加 Token 化上间距并与内容列对齐；提供 900/1366、蓝天/星夜候选截图。未改变设置行为。 |
| 07 生产页签键盘与溢出菜单 | FIXED（QtTest，可见隔离 QML） | 在正式 WorkspaceCorePage ZDTabBar 委托项上，对非当前页分别发送 Return、Enter、Space。每次控件均可见、启用且实际获得焦点；按键前后 currentId 和内容页变化，选中信号各一次。七项溢出菜单真实打开；键盘与鼠标分别选中非当前项，动作次数均为一次。此为 QtTest 事件，不是物理键盘/鼠标验收。 |
| 08 Ctrl+K 选择合同与测试锚点 | FIXED（程序化观察）；测试合同未改 | Ctrl+K 打开后读取查询结果数、selectedIndex、selectedCommandId、路由和任务数。4 个候选未选择时 index=-1、ID 为空、路由仍为 home、任务数 0；Down 后真实观测到索引 0 与 `skill.workspace.launch`，仍未导航且任务数 0。未发送 Enter，因此本轮不将 Enter 键分支单独标作实机通过。当前候选截图已归档。 |
| 09 公共调用、状态兼容及防回归边界 | VERIFIED（静态映射 + 候选渲染），正式回归 NOT RUN | 扫描全部 29 个 approved 范围、380 节点：无直接字面引用 `workflowTab_*`、`workspaceDetailTab_*`、`workflowSectionTabs`、`workspaceDetailTabs`、`ZDTabBar`、`PageTab` 或 `MenuItem`；23 个范围存在通用对象发现/控件查询，须由独立复验检查其对象身份兼容性。正式应用仍保留两个 ZDTabBar 使用点及原稳定 objectName。`test_gui_closure04.py` 的断言原文及相关数据准备已收入包内；测试未改、未运行。本轮候选有 42 张程序化可见窗口截图（15 张页面/模式、24 张状态矩阵、3 张键盘切换结果），且 QML warning 列表为空，但不替代 EE01 或全范围回归。 |

## 3. 页面状态矩阵

`workflow-state-matrix.json` 记录 12 种合成状态在 `workflows` 与 `editor` 两个页面区段的实际读取状态、Bridge enabled、原始状态文本、展示分类、draft 状态可见性/警告样式、空态/完整性提示、横幅和元素几何。最终 24 项均保留原始状态文本。

已确认空结果使用一条成功读取、零条记录且列表为空的隔离数据。N>0 无匹配归类为筛选无匹配；未筛选却列表为空或“计数/列表”不一致显示完整性警告；读取失败、关闭的 Bridge 或 unresolved 不显示为空。矩阵覆盖 failure/unknown/unresolved/revoked/cancelled/blocked/unavailable 与空/不一致情形。没有改变底层状态机、权限、保存或执行合同。

## 4. 同条件视觉证据

基线图来自 FIX02 交付的同尺寸候选截图，修复图来自 FIX03 当前产品源码。成对图和几何 JSON 位于包内 `screenshots/comparison/`、`evidence/final-evidence-summary.json`。

| 页面 | 逻辑窗口 / 主题 / 密度 | 基线与当前可比性 |
|---|---|---|
| 首页 | 1366×768，蓝天，标准 | PNG 1708×960，DPR 报告值 1.25；两边一致 |
| 首页 | 900×650，蓝天，标准 | PNG 1125×813，DPR 报告值 1.25；两边一致 |
| 工作流编辑器 | 900×650，蓝天，标准 | PNG 1125×813，DPR 1.25；同一四步隔离工作流和末步通知内容 |
| 设置页 | 900×650，蓝天，标准 | PNG 1125×813，DPR 1.25；候选基线/当前截图成对 |

其他双主题/双密度截图包括首页 1366 与 900、设置页 900/1366、工作流中心及编辑器、工作空间三页签，以及 24 张状态矩阵。渲染为 Windows Qt platform 插件上的可见 QML 窗口抓取，使用软件渲染及程序化控件事件；DPR 1.25 是当前进程报告值，不等于已完成系统 DPI 验收。

## 5. 键盘/菜单及 Ctrl+K 原始观察

- 工作空间页签证据：`workspace-tab-keyboard.json`；三种输入前后控件焦点、事件 press/release、currentId、页面 ID、内容可见性及信号计数均记录。
- 七页签：`seven-tab-menu-probe.json` 及两张菜单截图；七个完整菜单标签和 checked 状态均记录。探针辅助代码通过普通 QObject property 读取 Qt Attached `Accessible.name` 时返回空字符串；因此包内同时保留 QML 源码中 Accessible.name 声明，但不声称已验证 Windows UIA/屏幕阅读器 API。
- Ctrl+K：`ctrlk-observation.json`、未选中/显式选择两张截图。查询从隔离内存命令目录取得，不读取真实业务数据；明确没有发送 Enter 或触发命令。
- 之前的 NOT_FOUND 原始探针和脚本从 FIX02 归档原样复制到 `evidence/historical-not-found/`，并附原始 SHA；未重建或覆盖历史证据。

## 6. 测试合同和影响清单

未修改正式测试或自动化工具。对 29 个批准范围的测试源码做只读锚点扫描；`approved-scope-anchor-scan-summary.json` 明确结果和范围计数。

保留的 `test_gui_closure04.py` 原断言片段（包内 `evidence/test-contract-excerpt.txt`）涉及：未连接时 `workflowServiceNotice` 可见且明确不会读取正式数据；`workflowCenterStatus` 隐藏但 text 保留“未接入隔离工作流配置”；已连接空记录时状态可见；空列表 notice 隐藏且文本与中心状态一致。FIX03 的未连接横幅、原始状态保留和已连接确认空结果实现与这些合同一致。正式断言没有重新运行。

共享 ZDTabBar 两个生产调用位置：`WorkflowCenterPage.qml` 的 `workflowSectionTabs`/`workflowTab_*`，`WorkspaceCorePage.qml` 的 `workspaceDetailTabs`/`workspaceDetailTab_*`。既有稳定身份保留；溢出菜单项使用独立 `*_overflow_<id>` objectName。自动化中的通用 `findChild`/动态控件查找共 23 个范围，需要独立复验确认具体查找对象不会因正常布局切换而改变意外。

## 7. 代码差异及校验

六个产品源码文件及其逐文件 SHA-256 在包内 `source/changed-file-shas.json`。完整差异保存为 `source/product.diff`。报告提交为独立文档提交；包内 `PACKAGE-MANIFEST.json` 记录产品提交与报告归档提交的 Git 身份，避免把文档提交误称为产品源码候选。

本轮未执行正式测试、EE01 verify/run 或 29 范围回归；仅执行隔离的 QML 渲染/探针、静态锚点扫描、Python AST 解析及 `git diff --check`。最后一次产品源码检查通过；隔离渲染记录 39 张截图、0 QML warnings。无正式 Windows 物理鼠标/键盘输入、OS 读屏器、系统 DPI 100/125/150%、1920×1080 原生窗口或 EE01 运行证据。

## 8. 独立复验前必须保留的限制

- 保持 `MIDGATE / NOT ACCEPTED`，等待 Claude 独立复验。
- 不能将可见 QML 程序化抓图、QtTest 输入或软件渲染称为 Windows 原生人工验收。
- 无屏幕阅读器/UIA 证据；程序探针未能读取 Qt Attached `Accessible.name` 的运行值。
- Ctrl+K 未选择时未发送 Enter，本轮只依据真实读取到的 selected index/ID、route 和 task count 证明未隐式定位/执行。
- 不运行 EE01，不修改正式测试、Pin、批准节点或安全插件；不推送、不合并、不发布，不迁移其余页面。

\n