# FINAL-BATCH05-LAYOUT-REDESIGN-MIDGATE-FIX02

## 中间门禁整改报告

状态：**MIDGATE / NOT ACCEPTED**。本报告记录限定程序化渲染与隔离键盘探针，不代表 Windows 原生人工交互验收，也不代表整批 GUI 或质量基线通过。

## 1. 工程身份与范围

- 分支：`v2-final-batch05-layout-redesign-implement01`
- FIX01 继承提交：`0bbdc2985482f008dbcea28c42731e69fd0b54fd`
- FIX01 Tree：`f6e48940733560d9d9aff018d98344e3c31c7532`
- FIX01 Parent：`ea0182bcd0bd03d0e4441a86c507399cdb503b7c`
- FIX01 App Tree：`965d67e68781e65a91189f6102c23a800ea102c6`
- FIX02 产品提交：`3ed91f7553af85eae7dd5dda0e17bae5ed56e0ac`
- 产品 Tree：`a62ecc584f9065b2ab290f7ec530ea1188cfa59c`
- 产品 Parent：`0bbdc2985482f008dbcea28c42731e69fd0b54fd`
- 产品 App Tree：`03e6848f4e7a0e68e2bd15fcb8aa6c3474d37721`
- 产品差异：8 个 QML 文件；无 Python、Bridge、服务、数据库、测试、Pin、安全插件或 V1 变更。
- `git diff --check`：通过；提交后工作树干净。

## 2. M-1 工作流编辑布局

状态：**程序化布局验证完成；原生交互待验收**。

- 编辑区断点为 700 逻辑像素；900×650 下步骤序列与属性编辑区并列，1366×768 下继续并列。
- 900×650 标准合成场景下 ScrollView 内容高 663、视口高 538，比例 1.23；紧凑模式内容高 613、视口高 538，比例 1.14。字段和长内容未通过裁切或隐藏缩短。
- 1366×768 内容高 663、视口高 656，步骤序列在首屏可见。
- 900×650 标准窗口滚动时底部操作栏 y=594 保持不变；当前滚动最大值 125。该证据通过程序化 contentY 探针取得，不是鼠标滚轮实机证据。
- “全部工具”入口移入页签操作行，`workflowBackToFeatures` 名称及导航信号保留。
- 上移、下移、移除控件缩为 30×30，仍保留提示、可访问名称、首尾禁用规则及已有事件连接。
- 外层卡片及重复标题/说明减轻；离线示例与工作空间步骤配置移入属性侧，编辑字段仍存在。
- 对照稿与实现图见 `comparisons/workflow-design-vs-implementation-*.png`；实现截图为 1.25 DPR 程序化 QML 渲染。

## 3. M-2 公共键盘行为

状态：**程序化探针部分通过；真实 Windows 键鼠待 Grok Bot 验收**。

- 控件探针环境有效：裸 Qt Button 的 Space 对照动作次数 +1；已实现键盘处理的 ZDNavItem Return 对照动作次数 +1。窗口活动状态、焦点对象、事件接收者和动作次数均记录在 `keyboard_probe_raw.json`。
- `ZDButton`、`ListRow` 的 Return、Enter、Space 单次动作探针通过；禁用控件未触发；文本输入控件仍收到普通字符输入。
- `ZDTabBar` 的 Return、Enter、Space 各触发一次选择；七页签文字度量总宽 699、容器宽 260，溢出入口显示。压力截图为 `keyboard-tab-overflow.png`。
- 原始记录保留了第一次按 objectName 搜索探针项得到的 2 条 `NOT_FOUND`；随后通过 QQuick 可视子项树找到同一探针目标，Return/Enter/Space 最终各通过一次。对照控件有效，因此 NOT_FOUND 归为首次查找方法差异，不计作目标控件失败；完整原始记录未改写。
- Ctrl+K 由 QtTest 程序化按键触发：无显式候选选择时 Enter 不导航；显式选择后 Enter 仅导航到工作空间，没有执行服务调用。此证据不替代真实键盘验收。

## 4. M-3 工作流状态表达

状态：**隔离合成状态矩阵 8/8 符合预期**。

`workflowStatusIsWarning()` 只决定颜色等级；`workflowCenterStatus` 或编辑态 `workflowDraftStatus` 显示完整原始 `bridge.status`。列表和编辑区按上下文只呈现一个状态副本，并保留两项稳定 objectName。

| 合成状态 | 原文可见 | 警告样式 | 空结果提示 |
|---|---:|---:|---:|
| 成功读取且确认 0 条 | 是 | 否 | 是 |
| 失败 | 是 | 是 | 否 |
| UNKNOWN | 是 | 是 | 否 |
| unresolved | 是 | 是 | 否 |
| 撤权 | 是 | 是 | 否 |
| 取消 | 是 | 是 | 否 |
| 阻断 | 是 | 是 | 否 |
| 未连接 | 是 | 是 | 否 |

只有桥接层状态准确匹配成功读取数量且配置集合为空时才展示空列表；失败、未知及未连接不会伪装成空结果。合成状态为 presentation-only，未改变状态机或写入业务数据库。

**自动化合同影响：**`test_gui_closure04.py` 既有断言仍预期未连接时 `workflowCenterStatus.visible == false`（约第508行），并在已连接空列表时要求 `workflowListUnavailable` 隐藏且与顶层状态文字相同（约第534–539行）。这与本令要求的状态原文直接可见、仅在确认空结果时显示空态不兼容。本轮按令未改测试、Pin、批准节点，也未执行 EE01；这些历史断言需由有权方后续评估，不得将本轮描述为正式回归通过。

## 5. M-4 六项视觉收口

| 项目 | 状态 | 结果 |
|---|---|---|
| 1. 状态芯片完整显示 | FIXED（程序化截图） | 顶栏使用文字度量分配宽度，不再依赖固定宽度造成“演示数据…”省略；证据见 `M4-topbar-session-chip-before-after.png`。 |
| 2. 首页状态栏、主体及继续条间距 | VERIFIED（继承） | 本轮未改 `HomePage.qml`；同尺寸前后截图用于确认 FIX01 构图保持，未声称本轮新增视觉变化。 |
| 3. 全部工具分类名及描述 | FIXED（程序化截图） | 分类标题使用完整名称及数量；描述全文可经 tooltip/Accessible.name 获取，关键状态不做省略；见对应对照图。 |
| 4. 工作空间选中行与详情页签 | FIXED（程序化截图） | 当前行有明显选中边框/底色，详情与页签左边界对齐；见对应对照图。 |
| 5. 设置说明和按钮 | FIXED（程序化截图） | 说明字号改用语义次级字号，行高留有空间；相关按钮继续使用统一组件。窄窗视口外内容依正常滚动继续可达。 |
| 6. 900 宽侧栏设置齿轮 | FIXED（程序化截图） | 紧凑侧栏齿轮放在固定居中单元格内；见 900×650 紧凑模式对照图。 |

另外核对保存按钮禁用态及七页签溢出：工作空间禁用态通过实际截图观察；七页签实际文字度量为 699/260 且溢出入口可见。均为程序化渲染/探针，不是实机鼠标验收。

`M4-*` 六项前后比较板使用同一 FIX01 基线、同路线、同窗口逻辑尺寸、主题及密度。首页主内容在本轮无源码变化，比较板明确用于保持状态核对。原始截图未被重采样覆盖。

## 6. 源码及自动化锚点影响

修改文件：

- `v2/app/qml/components/ListRow.qml`
- `v2/app/qml/components/Sidebar.qml`
- `v2/app/qml/components/TopBar.qml`
- `v2/app/qml/components/ZDTabBar.qml`
- `v2/app/qml/pages/AllFeaturesPage.qml`
- `v2/app/qml/pages/SettingsPage.qml`
- `v2/app/qml/pages/WorkflowCenterPage.qml`
- `v2/app/qml/pages/WorkspaceCorePage.qml`

稳定标识 `workflowCenterStatus`、`workflowDraftStatus`、`workflowListUnavailable`、`workflowBackToFeatures`、`workflowSectionTabs`、`workflowStepSequence`、`workflowStepPropertyEditor` 等均保留。相关历史可见性证据和 UIA 标识收录在包内 `anchor-impact.md`。未连接状态现在按要求直接可见，相关正式测试旧断言冲突见上节。自动化/测试 Pin 未同步。

## 7. 执行记录与限制

- 使用既有 Python 3.12.4 / PySide6 6.8.3 环境和独立隔离桥接；不接正式数据库，不启动外部应用，不保存真实用户数据，不确认/运行工作流。
- 正式 QML 程序化渲染退出码 0；本次 `render_states.json` 有 54 条记录，其中 52 条为 PNG 截图、2 条为不含截图的操作栏滚动探针；QML 警告 0。另有 1 张较早生成的 Ctrl+K 未选中态图仅作为补充保留，未计入本次截图或矩阵。
- 工作流状态矩阵 8 行；Ctrl+K 五态和键盘动作记录可读。
- 程序化 QtTest 按键不是用户物理键击，不等同 Windows UIA、原生可见人工验收。
- 本轮没有运行 pytest、EE01 或正式批准测试；没有同步源码 Pin。
- 只在当前环境 DPR 1.25 下输出 900×650 与 1366×768 逻辑窗口截图。100%/150% DPI、真实鼠标滚轮、中文输入法人工验收及 1920×1080 原生验收均 NOT_RUN / UNVERIFIED。
- 没有修改正式业务服务、Bridge、权限、安全机制、V1、冻结配置或自动化测试。

## 8. 交付内容

交付压缩包包括本报告、52 张本次候选 PNG、1 张单独标记的早期 Ctrl+K 未选中态补充图、FIX01 对照用原图、两张 V0.16 工作流设计参考、8 张对照板、渲染几何与状态 JSON、键盘探针原始 JSON/源码、QML 源码差异补丁、文件清单和 SHA256SUMS。运行日志中由 PowerShell 输出层造成的乱码未作为业务事实依据；结构化 JSON 与 PNG 为证据来源。

本候选停在 **MIDGATE / NOT ACCEPTED**，等待总控核验及 Grok Bot 集中原生交互验收。
