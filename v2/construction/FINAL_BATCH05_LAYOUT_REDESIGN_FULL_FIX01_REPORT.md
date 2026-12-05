# FINAL-BATCH05｜V0.16 全产品累计复审专项整改报告

日期：2026-12-05
状态：**本地施工候选，等待 Antigravity FULL-REVIEW02；未获质量放行**

## 1. 候选身份与施工边界

| 身份 | 值 |
|---|---|
| 分支 | `v2-final-batch05-layout-redesign-implement01` |
| 产品候选 Commit | `02f894a2f70d5b82c9feaf2fbc1e3d542f76786f` |
| Product Tree | `7b66bd648b8b4a8108b26a0faa8ffbdb34d4d841` |
| Parent | `d209f042cf39841207a7df66f5f2f360b5e6f1af` |
| App Tree | `d4a19f0d5bf948abf107b480c19c4d9eb7a5ed97` |
| 累计差异基线 | `d209f042cf39841207a7df66f5f2f360b5e6f1af` |

候选相对基线改动 12 个 QML 文件（511 行增加、406 行删除）。`git diff --check` 通过。没有修改 Python 后端、SQL、V1、`main.py`、正式测试、Pin、批准节点、runner 或安全插件。`test_gui_closure03.py:197-206` 和 `test_skill_visible_fix01.py:306-310` 保持原样。五个 `static_only` 范围仍锁定。

本候选仅处理 FINAL-BATCH05-LAYOUT-REDESIGN-FULL-FIX01 授权的页面与公共卡片布局缺陷，不迁移其他页面、不改业务状态机或授权机制。正式回归、EE01、100%/150% DPI、真实物理键鼠验收均未在本交付中宣称通过。

## 2. 四阶段施工记录

### Model

以 IMPLEMENT02 的 26 项页面责任、43 个稳定 UI ID 矩阵为底稿生成影响视图；原记录的布局状态、正式页面表面及 ID 原样保留。新增列只记录本轮直接页面源码或共享 `SectionCard` 调用影响，并明确标为“未声称重新验收”。12 个修改文件中没有删除任何静态字面 `objectName`；新增 5 个滚动/填充对象名，详见 `FINAL_BATCH05_FULL_FIX01_SOURCE_AND_TEST_IMPACT.json`。

`SectionCard.qml` 是唯一共享组件改动：空标题现在不渲染标题标签。当前静态调用点分布于 21 个 QML 页面文件，清单见 `FINAL_BATCH05_FULL_FIX01_SECTIONCARD_CALLERS.json`。该调用面作为独立复审重点；本批没有声称对所有 26 页完成了重新验收。

### Material

沿用 V0.16/V0.15 既有组件与主题。13 个可编辑原生 `TextArea` 已改用 `ZDTextArea`；私人闪记“预览保存确认”中的只读内容预览仍保留原生 `TextArea`，因为它不是编辑字段。没有重做组件库或主题。

### Lighting

修复响应式网格跨列、主从栏分配、窄屏内容可滚动性、卡片边界及列表宽度等实际布局问题。保留风险、权限、审批、取消、UNKNOWN、草稿保护及真实禁用状态文案。

### Rendering

保存了可见 Windows QPA 的正式 QML 窗口截图和几何探针。证据通过 `QQuickWindow.grabWindow` 获取，窗口为活动可见窗口、数据库和资料路径为隔离合成环境。它们是原生 Qt 界面渲染与程序化交互辅助证据，不等价于 Computer Use 的完整人工鼠标键盘验收。

## 3. FR01—FR10 缺陷责任账本

| 责任 | 等级 | 根因与候选处理 | 结果与证据边界 |
|---|---|---|---|
| BLK-FR01 情境编辑器窄屏网格 | P0 | 900 宽度只有一列，11 个子项仍固定 `columnSpan: 2`。改为引用 `scenarioEditorGrid.columns` 的有效跨列数；描述控件采用统一多行输入组件。 | **FIXED（候选）**。900×650 实测单列；名称/描述宽 788，双条件输入列约 409/277；滚动到底部可见保存/取消区。1366×768 亦有记录。无正式批准测试运行。 |
| BLK-FR02 私人闪记主从布局 | P0 | 原 `MasterDetailLayout` 在宽屏将右栏压至 2px，窄屏又在无滚动容器的列中堆叠，导致操作区不可达。页面内改用带滚动的主从布局并设置明确列宽约束。 | **FIXED（候选）**。900×650 内容高度 899、视口 322、最大滚动 577；操作区滚至底部后位于窗口内。1366×768 有独立窄边距、深色紧凑数据截图；不同主题/密度的图不可当作同条件对照。 |
| BLK-FR03 个人技能主从布局 | P0 | 与 FR02 同类的零隐式宽度及窄屏无滚动问题，详情、下拉项和调用预览按钮被挤出/裁切。页面内加入滚动和主从宽度约束，保留模板默认停用/未授权。 | **FIXED（候选）**。900×650 长标题/说明编辑、滚动到底部及按钮操作已由隔离合成对象验证；内容高度 912、视口 440、最大滚动 472。1366×768 深色紧凑布局有实测。合成技能禁用，未调用或启用。 |
| MAJ-FR04 私人资料索引非 lab 空白 | P1 | 非 lab 页签缺少填充项，且 `Flow` 中残留 `Layout.fillWidth` 子项。加入正确的空态空间填充并移除无效子项。 | **FIXED（候选）**。900×650 非 lab 与隔离索引模式均有窗口证据；没有访问真实私人文件。 |
| MAJ-FR05 收藏页留白与副标题 | P1 | 卡片移除页边距；无 Bridge 或空 availability 时直接拼接数据，可能显示 `undefined` 或尾随分隔符。恢复边距并按真实字段生成副标题回退。 | **FIXED（候选）**。900×650 合成收藏及无服务状态有截图；未打开或执行收藏对象。 |
| MAJ-FR06 设备健康记录列表宽度 | P1 | 详情关闭时列表仍留在双列网格的一半。关闭详情时让列表跨越可用列，开启时维持列表/详情并列。 | **FIXED（候选）**。1366×768 关闭时列表宽 1098；打开时列表 542、详情 540；900×650 使用单列宽 788。SQLite 只有隔离合成行；`sampler_started=false`。 |
| MAJ-FR07 应用管理断点与卡片塌缩 | P1 | 1160 的断点与实际内容可用宽度不匹配。采用页面局部 1040 内容断点；发现跨入双列时卡片会塌为 2px 后，为候选/启动预览卡在双列时设置 320px 局部最小宽度。 | **FIXED（候选）**。真实内容宽 1039 时单列、1040 时双列；900 单列；1366 双列候选/详情/预览宽约 656/430/656。`apps/` 下保留 2px 的修复前 RED 探针，`apps-final2/` 为整改后测量。 |
| MIN-FR08 编辑输入组件一致性 | P2 | 13 个编辑字段使用无统一外观的原生 `TextArea`。改用 `ZDTextArea`，保留只读确认预览原生控件。 | **FIXED（候选）**。覆盖闪记、个人技能、自动化及剪贴板等可编辑字段；相关页面截图/探针已归档。 |
| MIN-FR09 对齐及无效布局声明 | P2 | 不等高卡片居中、宽度有半像素、`Flow` 残留布局项、空标题仍占位。对受影响局部改为顶对齐、取整、去掉无效项，并令空标题不生成标题行。 | **FIXED（候选）**。FR09 页面集合有可见 QPA 截图；共享 `SectionCard` 的全部 21 个静态调用页面进入复审影响清单。 |
| MIN-FR10 选中页签对比偏弱 | P2 | 原报告记录为 Automation/Coordination 扁平页签的视觉对比偏弱。此轮未取得客观可读性或交互失败证据，且不属于 P0/P1。 | **DEFERRED**。不以偏好调整主题；留待最终产品体验裁决。 |

## 4. Windows 可见 Qt 环境与证据

可见 QPA 探针记录的环境为：Windows 11 `10.0.26300-SP0`、Python 3.12.4、PySide6 6.8.3、Qt 6.8.3、Windows QPA、Quick software backend。字体族数 230，Microsoft YaHei UI、Microsoft YaHei、SimSun 均被 Qt 检测到。窗口 DPI API 记录为 120（125%）。Qt 报告的屏幕几何记录为 1536×864；此字段不作为物理分辨率证明。

本轮实际窗口包括 900×650、1366×768；AppsPage 断点由 1259×768 与 1260×768 外窗对照得出 1039/1040 的页面内容宽度边界。**没有**取得真实 100%/150% DPI、1920×1080 物理显示或完整原生鼠标/键盘验收证据。程序化窗口截图不能替代这些项目。

已索引 48 张本轮相关图：43 张整改后证据、5 张 AppsPage 断点/修复前 RED 证据。原始目录还保留探索过程和不完整复跑；它们没有伪装为最终证据。根目录 `baseline_full_review01/` 是复制的原独审归档，原始 32 项 SHA256SUMS 均复核匹配。

所有已选最终探针均记录 0 QML warning、0 error；此计数描述探针执行日志，不是正式测试通过。技能和设备数据均为合成隔离对象，设备采样器未启动。没有读取真实系统剪贴板、正式数据库、私人资料或真实用户目录。

证据索引：`FINAL_BATCH05_FULL_FIX01_CAPTURE_INDEX.csv`。截图及原始 JSON、脚本、修复前后探针和原归档均在 `full_fix01_evidence/`。修复前旧字体截图属于原受审提交 `dfed42f3f42eb75754978be73cc0e8e61e3b88bd`；本轮整改后截图对应产品候选 `02f894a2f70d5b82c9feaf2fbc1e3d542f76786f`。

## 5. 26 页与 43 稳定入口影响范围

`FINAL_BATCH05_FULL_FIX01_26_PAGE_IMPACT.csv` 从现有 IMPLEMENT02 26 页迁移矩阵生成；`FINAL_BATCH05_FULL_FIX01_43_ENTRY_IMPACT.csv` 从现有 43 项稳定 ID 矩阵生成。两份文件保留原页面/入口身份、布局归属和继承状态，新增本轮直接文件或共享 `SectionCard` 调用信息，以及 `NOT_CLAIMED` 标记。

这两份表是**变更影响账本**，不是把 26 页、43 入口重新验收成 PASS。继承门禁项仍标“继承”；本轮未直接修改的页面/入口未重新运行完整场景。已修改文件无删除静态 `objectName`；这一事实也不代替所有动态对象名、AutomationId、无障碍或人工操作的完整复核。

## 6. 测试、Pin 与安全影响

本轮没有运行正式测试、EE01、static_only 或完整批准回归；未更新任何 Pin，也没有更改批准节点。程序化可见 Qt 运行仅作本缺陷的渲染、焦点、布局、隔离合成数据与特定操作证据。

由当前 `test_scopes.json` 精确交叉统计：29 个批准范围、380 节点；5 个 `static_only` 范围保持锁定。12 个修改 QML 文件被 14 个批准范围引用（总计 191 个节点）；这些范围本轮均未正式运行。当前清单仍有 21 个范围/275 节点存在本地源码 Pin 身份漂移（计算时排除 runner canonical 条目与外部 `@v09` 来源），为继承的治理责任，不在本轮同步。11 个 `@v09` 外部源码 Pin 来源仍未验证。

没有变化的安全锚点包括 `main.py`、安全插件、`approved_nodes.json`、runner canonical 身份、V1 `src/`、权限/事务/调度/审批/执行授权及锁定状态；精确文件 SHA 与 Pin 消费映射见 `FINAL_BATCH05_FULL_FIX01_SOURCE_AND_TEST_IMPACT.json`。没有执行真实目标程序、真实文件整理/重命名、设备修复、剪贴板动作或技能调用。

## 7. 性能、剩余风险及复审请求

未进行长期运行、压力、内存趋势或完整业务性能测试。页面滚动和布局几何在隔离会话中观察，不能据此代表长期资源表现。

交给 Antigravity FULL-REVIEW02 的重点：三项主从页面在更多数据/文字下的边界；`SectionCard` 21 个调用文件的空标题变化；FR07 1040 内容宽度边界；13 个 `ZDTextArea` 迁移的组件合同；FR10 保留项。正式批准范围、Windows 人工鼠标键盘、DPI 100%/150%、真实 1920×1080、完整性能与 Batch 05 最终关闭仍未完成。

**裁决状态：候选待独立复审。** 本报告不宣布完整回归合格、Batch 04/05 关闭或设计冻结。

## 8. 交付文件

- `FINAL_BATCH05_LAYOUT_REDESIGN_FULL_FIX01_REPORT.md`
- `FINAL_BATCH05_FULL_FIX01_26_PAGE_IMPACT.csv`
- `FINAL_BATCH05_FULL_FIX01_43_ENTRY_IMPACT.csv`
- `FINAL_BATCH05_FULL_FIX01_CAPTURE_INDEX.csv`
- `FINAL_BATCH05_FULL_FIX01_SOURCE_AND_TEST_IMPACT.json`
- `FINAL_BATCH05_FULL_FIX01_SECTIONCARD_CALLERS.json`
- `FINAL_BATCH05_FULL_FIX01_SOURCE.diff`
- `tools/capture_full_fix01_windows.py` 与数据整理脚本
- 完整 `full_fix01_evidence/` 原始及归档证据
- `FINAL_BATCH05_FULL_FIX01_SHA256SUMS.txt`
