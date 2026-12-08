# FINAL-BATCH05-PRODUCT-LANGUAGE-FIX02

## 交付状态

**施工候选已完成，等待总控初审及 Google PRODUCT-LANGUAGE-REVIEW02 窄范围复核。** 本报告不宣布 PLA、PLS 或 DEF-09 责任关闭，也不代表 Batch 05 质量基线通过。

## Git 身份

- Branch：`v2-final-batch05-layout-redesign-implement01`
- 产品 Commit：`a1e73ba1510680027ec3ce405a72f8b10fd9513f`
- Product Tree：`ec6d09b93be6873a39e8ee894176931c389d5690`
- Parent：`848417f351ac2ee99bbec265cfe04ffbf01b60fb`
- Product App Tree：`281c92c5dd5da1aa6ef1ae7b7c2760a20b781d2b`
- 批准产品基线：`0a07a182fc42307aaef5266ac7e0058317af8c9c`
- 基线 Product App Tree：`5ccf6a3b6c501932fb635fcf978a814a3816d4ad`
- Parent App Tree 与批准基线 App Tree 相同；产品提交只改动下列 13 个批准文件。

精确文件 SHA-256 见 [`candidate_identity.json`](evidence/candidate_identity.json) 和 [`source_change_list.csv`](evidence/source_change_list.csv)。完整源码补丁见 [`product_source_diff.patch`](evidence/product_source_diff.patch)。

## 施工摘要

1. `Install-V2.ps1`、`Uninstall-V2.ps1` 增加 UTF-8 BOM，以兼容 Windows PowerShell 5.1 对中文脚本的解析；没有修改安装或删除逻辑。
2. `FilesPage.qml` 将空值、未设置及空白输入保留为“不限”，保留用户明确输入的 `0`，并按真实隔离搜索结果验证。
3. `WorkflowCenterPage.qml` 将安全说明原文与状态枚举分开显示；警示级别改由 `currentRunState`、未决状态、冲突和列表读取事实决定。术语调整仅映射确切已知服务消息；未知消息、名称、路径、版本差异及预览内容原样保留。
4. `LocalTime.js` 拒绝空、空白、null、非法日历值、非法时区偏移及缺失时区；通用格式器保留数值 Unix epoch `0` 的合法含义。
5. 正式产品模式中的自动化、窗口和设备说明改为反映真实服务/会话状态的用户文案；空的自动化手动状态条不再显示。默认工作空间说明及默认规则说明只改生成默认值，不改写已有用户自定义数据。
6. 协调页两处情境卡版本标签由“版本 v”改为中文“第 N 版”。

没有修改 Python 后端安全、权限、审批、执行或持久化状态机；没有修改 V1、数据库 schema、安全插件、正式测试、Pin、runner 或批准节点。

## RED/GREEN 与定向验证

### 安装/卸载脚本（PLA-006）

从批准基线 `0a07a182` 提取的历史脚本只交给 Windows PowerShell 5.1 解析，未执行：安装脚本 4 个解析错误、卸载脚本 3 个解析错误，两个文件都没有 UTF-8 BOM。当前脚本在 Windows PowerShell `5.1.26100.10068` 下各为 0 个解析错误；卸载确认短语可正确读取。

隔离假安装目录验证错误确认保留程序文件、用户资料及快捷方式；正确中文确认只移除合成程序文件与产品快捷方式，保留用户资料及无关文件。打包副本往返后两脚本 SHA-256 与源文件一致且 BOM 保留。未在真实用户安装目录运行卸载，也未执行完整安装/升级流程。证据：`ps51_baseline_red_probe.json`、`ps51_encoding_uninstall_probe.json`。

### 文件大小筛选（PLA-018）

基线 QML 对空输入返回 `0`；两个空边界传入隔离搜索后仅返回 0 字节文件。当前 QML 对空/空白、undefined、null 返回未设置；明确 `0` 仍传为零字节边界。Qt 6.8.3 QJSEngine 与真实隔离目录搜索验证默认不限、最小值、最大值、双边界、明确零、非法输入拒绝及清除。合成目录包括 0、800、1500、2800 字节文件，搜索前后大小与修改时间一致；没有使用用户目录、数据库或任务服务。证据：`qt6_logic_probe.json` 中 `file_size_filter`。

### 工作流安全说明与警示逻辑（PLA-012、PLS-005）

基线 `runStateLabel()` 会把实际保存安全说明压成“结果待核对”；基线警示正则也会因显示文案从中性文字变为带“失败”的文字而改变严重级别。当前 Qt 6.8.3 QJSEngine 验证完整安全说明原文保留，授权与审批边界未丢失；状态文案变化不改变警示级别，失败、未知、权限拒绝、未来未知状态及未核验列表均保持警示。用户自定义名称/路径与预览版本差异未被全局替换。未打开需保存或运行的真实业务预览，也未确认、授权或执行工作流。证据：`qt6_logic_probe.json` 的 `workflow_approved_base_red`、`workflow_structured_warning`、`workflow_display`。

### 时间显示（PLA-019）

基线将空字符串、null 与合法数值 `0` 都格式化为 1970 年起点。当前 helper 对空值、null、空白、非法数值、缺时区、非法日期及偏移返回“时间待核对”，同时保留数值 `0` 为合法 Unix epoch。UTC 与 `+08:00` 同一时刻结果一致。独立 JavaScript 时区探针在 `America/New_York` 模拟 2026 年春季夏令时跳变前后 `01:30`/`03:30`；这是隔离 JS 环境探针，不是 Windows 主机时区切换验收。证据：`qt6_logic_probe.json`、`local_time_dst_probe.json`。

### Qt 6.8.3 正式模式可见场景

使用官方解释器 `D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe`（Python 3.12.4、PySide6 6.8.3、Qt 6.8.3），Windows Qt 平台插件和正式产品装配路径，独立临时用户配置，不访问既有用户档案。实际逻辑视口为 1366×768，系统截图为 1708×960（约 125%），检测到 230 个字体族及中文字体。经设置页面真实控件切换蓝天/星夜与标准/紧凑密度，生成 32 张场景截图：文件、工作流、自动化、窗口、工作空间、设备历史、自检、协调情境卡编辑器各主题/密度覆盖。

自动化正式组合观察到总开关关闭、规则停用、服务状态有明确文字，空手动状态框隐藏；没有启用规则、点击运行预览或执行任务。窗口服务事实为已连接且 live mode；页面正确显示“先点击刷新”及逐次确认/身份核对说明，本轮没有刷新、选择或切换窗口。协调页用合成显示属性显示“编辑已保存情境卡 · 第 3 版”，明确未调用服务写入。正常窗口关闭路径后窗口隐藏、进程退出码为 0。页面中没有触发设备自检、文件操作、工作流或剪贴板读取。

实际 QML 编译验证 9 个组件全部 `Ready` 且错误为空：FilesPage、WorkflowCenterPage、CoordinationPage、AutomationPage、WindowSwitchPage、DeviceTrendsPanel、DeviceSelfCheckPanel、WorkspaceCorePage、App。可见截图索引及每张图哈希见 `official_qt6_product_scenes.json`；PNG 原件位于 `official-qt6-scenes/`。Qt 控制台未发现 Warning/QML Error 行。该场景由 QtTest 程序化操作设置控件，不替代人工 Windows 键鼠、IME 或原生 UAT。

### 前后对照图

从 Google REVIEW01 的 8 张原始相关截图复制到 `review01-before/`，并逐张核验副本 SHA-256 与原文件相同，索引在 `review01_before_screenshots.json`。这组原图属于历史候选，不被当成当前产品通过证据。其中工作流“浅色/深色”两张原始图的 SHA-256 相同，因此旧深色图不能视为独立主题证据；当前候选的浅/深主题分别有新的实际场景图。

## PLA、PLS 与 DEF-09 责任状态

- PLA 原始 22 项基线：PASS 10、PARTIAL 7、FAIL 5、UNVERIFIED 0。当前处置矩阵有 7 项 `DIRECT_FIX_VERIFIED_REVIEW_PENDING`，4 项仍 `PARTIAL_REMAINS`，1 项 `CARRIED_FORWARD_PARTIAL`，10 项仅继承 REVIEW01 PASS、未重测。`PLA-007`（动态设备状态及实际自检）、`PLA-016`（罕见动态事件）、`PLA-019`（非 UTC Windows 原生时区）、`PLA-020`（罕见动态消息/弹窗）和 `PLA-021`（44 个 V2 后端全面盘点）继续保留部分责任。
- PLS 原始 6 项基线：PASS 5、FAIL 1。`PLS-005` 本轮为直接修复、等待独审；PLS-001/002 继承原关闭守卫证据并窄复核正常关闭；PLS-003/004 继承通过证据，本轮不重复；PLS-006 只补了 Qt 6.8.3 组件编译核验。
- 原 DEF-09 75 文件逐项矩阵见 `DEF09_75_FILES_FIX02_STATUS.csv`：10 项直接修改、1 项直接复核、19 项继承 REVIEW01 PASS 未重测、2 项继续 PARTIAL、43 项继续 UNVERIFIED。
- 原始资料存在计数不一致：执行摘要写 21/10/3/41；逐行清点交付物 7 的 75 条记录为 20/8/4/43。本轮保留两种来源及差异说明，不反推或改写历史评级。

三个最新 CSV 和状态统计为施工处置账本，不替代 Google 独审结论。

## Pin 与安全治理

只读复算结果仍为 29 approved scopes / 380 nodes；25 个范围 / 328 节点有既有 Pin 失配；59 个唯一源码文件、222 条失配引用。5 个 `static_only` 范围和 1,002 个节点继续锁定。`runner_sha256_canonical` 与清单一致；`approved_nodes.json`、`test_scopes.json` 和安全插件身份未变化。11 个 `@v09` 外部 Pin 未核验。该数量是全局累计现状，不是本轮新增责任；没有修改或同步 Pin。

本轮没有运行正式 pytest、EE01 或 static_only，也没有运行批准节点。仅执行本令允许的独立隔离探针、QML 编译和可见 Qt 产品场景。

## 未验证与后续责任

1. Google REVIEW02 窄范围复核尚未进行。
2. Windows PowerShell 5.1 安装脚本真实安装、升级及真实卸载未执行；完整安装包未重建。
3. 900×650、真实人工鼠标/键盘/IME、其他 DPI 和无障碍读屏未在本轮重测；本轮实际 Qt 窗口仅 1366×768、主机约 125%。
4. 时间格式器未在真实 Windows 非 UTC+8/DST 主机切换；Node 的 `America/New_York` 探针不能替代该验收。
5. 工作流保存/执行预览弹窗未打开，自动化规则未启用或执行，窗口列表未刷新或切换，设备自检未启动。
6. `PLA-007/016/019/020/021` 的残余、DEF-09 全仓语言清零责任及其他历史锁定责任保持原级别。

## 交付清单

- `PLA_001_022_FIX02_STATUS.csv`
- `PLS_001_006_FIX02_STATUS.csv`
- `DEF09_75_FILES_FIX02_STATUS.csv`
- `residual_status_counts.json`
- `pin_impact_readonly.json`
- Qt 逻辑探针及 32 张 PNG 场景与原始 JSON
- Windows PowerShell 5.1 RED/GREEN 探针与合成包往返结果
- 相关 REVIEW01 前置截图及哈希索引
- 产品身份回执、文件 SHA、源码补丁、Git Bundle、ZIP 和 `SHA256SUMS.txt`
