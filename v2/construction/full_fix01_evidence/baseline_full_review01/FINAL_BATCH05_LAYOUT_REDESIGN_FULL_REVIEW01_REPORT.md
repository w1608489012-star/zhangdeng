# FINAL-BATCH05-LAYOUT-REDESIGN-FULL-REVIEW01｜V0.16 全产品累计独立复审总报告

> **最终复审裁决建议**：**`BLOCK`（不批准进入全量原生验收，须先完成最小定向整改后再行复核）**  
> **复审立场**：全程独立只读审查；未修改正式产品源码、正式测试、Pin、批准节点、安全插件或 `test_runner.py`；未运行 EE01 或任何 `static_only` 冻结测试；未推送/合并/发布；未启动 Batch 06。

- 复审日期：2026-12-04（Asia/Shanghai, UTC+8）
- 承接上游：DESIGN01（含交付物 E）、Claude 历次设计审查、IMPLEMENT01 / FIX01–FIX05、CLOSURE01–03、NATIVE02–04、NATIVE-FIX01 / NATIVE-CLOSURE01、中间门禁正式裁决、IMPLEMENT02 全部施工证据
- 外部归档目录：`D:\codex\handoff\final-batch05-layout-redesign-full-review01\`

---

## 裁决摘要：为何裁定 `BLOCK`

在**真实 Windows 字体数据库可见 Qt 隔离环境**（`QT_QPA_PLATFORM=windows`，实测系统字体族 **`230`** 个，含 `Microsoft YaHei UI`，彻底排除 IMPLEMENT02 离屏 `0` 字体族方框盲区）下开展全页面渲染、几何实测与源码合同复审后，发现 **3 项 P0 级阻断性真实产品布局回归** 与 **4 项 P1 级客观界面缺陷**，其中 2 项 P0 回归已直接破坏既有 `PIN_CLEAN` 正式测试断言（`test_gui_closure03.py:197-206` 与 `test_skill_visible_fix01.py:306-310`）：

1. **`BLK-FR01`（P0，`CoordinationPage.qml:1089-1202`）**：情境规则编辑器在 `900×650` 窄屏（`columns: 1`）因 11 处硬编码 `Layout.columnSpan: 2` 导致布局彻底塌缩并产生 **19 处（星夜紧凑 18 处）真实控件/文字重叠**，表单完全不可操作。
2. **`BLK-FR02`（P0，`PersonalKnowledgePage.qml:153-372`）**：私人闪记 `MasterDetailLayout` 在主标准桌面视口 **`1366×768`** 下将右侧 `knowledgeEditorPanel` 压缩至 **`2.0px`**，导致“编辑与保存”面板及 `previewSaveKnowledge` / `deleteKnowledgeNote` / `verifyKnowledgeResult` 全部飞出窗口右边界（`x = 1362..2580`）；在 **`900×650`** 下无外层 `ScrollView` 强行上下堆叠，压碎列表并将正文与保存按钮裁切于 `y = 767..984` 永久不可达。
3. **`BLK-FR03`（P0，`PersonalSkillsPage.qml:288-482`）**：个人技能卡 `MasterDetailLayout` 发生相同根因故障——在 **`1366×768`** 下右侧 `skillCardDetailsPanel` 缩至 **`2.0px`**，全部详情及“查看调用预览”按钮飞出右边界（`x = 1366..1486`）；在 **`900×650`** 下列表塌缩、两个下拉框溢出并与详情卡发生 **4 处重叠**、底部调用/删除按钮裁切于 `y = 668..708`。
4. **`MAJ-FR04`–`MAJ-FR07`（4 项 P1 重要缺陷）**：非 lab 态“本地资料索引” `TabBar` 悬浮画面正中（上下各 >200px 空白）且 `Flow` L487 残留无效 `Item`；`FavoritesPage` 删去左右 `pageMargin` 贴边错位且卡片副标题在非 bridge 态拼接 `undefined · undefined`（bridge 空可用态拖尾 `· `）；`DeviceHealthPanel` 1366 未展开详情时列表半宽滞留留白 550px；`AppsPage` 双列断点 `1160px` 超出 `1366×768` 可用宽 `1146px`（差 14px）致标准窗永远退回单列。

与此同时，本轮也实证确认了多项合格成果：
- **安全与权限业务合同（`c4ec436d..dfed42f3`）**：**0 弱化、0 删除、0 越权开放**；所有确认弹窗、双层授权、撤权清缓存、`FILE-CORE03` 锁定、Ctrl+K 仅定位不执行、隔离边界均完整保留。
- **`D-NATIVE02-02`（`FilesPage.qml` 吸底 `ActionBar`）**：**专项复验 PASS**（900/1366 × 浅深 × 标准紧凑零重叠、四按钮全部在视口内可达可聚焦、`FileSearch` 绑定与 `FILE-CORE03` 锁定不变）。
- **43 项稳定入口存在性与路由**：43/43 路由与 `objectName` 全部保留且零重复（但其中受 P0 布局阻断的入口当前不可正常操作，须修完 P0 后方视为可用）。

---

## 交付物 H：Git 身份、累计差异与受保护锚点独立核验

全部 Git 对象、提交链、保护锚点及交付 ZIP 均已独立复算：

| 核验项 | 期望值 | 独立实测值 | 判定 |
|---|---|---|---|
| Branch | `v2-final-batch05-layout-redesign-implement01` | 同左（`git status --short` 洁净） | **PASS** |
| 原合格功能基线 | `c4ec436de67a4ff0b40eb5628b5c6078f8fa311f` | 祖先链一致 | **PASS** |
| 中间门禁合格产品基线 | `b3caec430b66a5d17cab10cb7518521568bd2279` | 祖先链一致 | **PASS** |
| IMPLEMENT02 Product Commit | `dfed42f3f42eb75754978be73cc0e8e61e3b88bd` | 精确匹配 | **PASS** |
| Product Tree | `f2bdc79d1524b5522eb80d21b8f4e21b2a3c12d8` | `git rev-parse dfed42f3^{tree}` 一致 | **PASS** |
| Product Parent | `d86e83963b22df3b3aca829ee3d45a0c883c56ae` | `git rev-parse dfed42f3^` 一致 | **PASS** |
| App Tree (`v2/app`) | `1cf2bdfea35ecef1ee8436779ea9958cc654c7f4` | `dfed42f3:v2/app` 与 `d209f042:v2/app` 一致 | **PASS** |
| Final Report HEAD / Tree | `d209f042cf39841207a7df66f5f2f360b5e6f1af` / `2d26a6eb7a482c1f1d03f1a9585ff100bc86604e` | 精确匹配（提交链：`b3caec43 → d286c79 → d86e839 → dfed42f → c15f7b2 → d209f04`） | **PASS** |
| IMPLEMENT02 ZIP | `D:\codex\handoff\FINAL_BATCH05_LAYOUT_REDESIGN_IMPLEMENT02.zip` | SHA-256 `f0d607ce11e9a150a50981e9df724c28019a506f46f60cec3ef6e1a08791a102` 一致；内部 `SHA256SUMS.txt` **138/138 全部匹配** | **PASS** |
| 增量产品差异 (`b3caec43..dfed42f3`) | 15 个 QML 页面/子面板 | 精确 15 个 `v2/app/qml/pages/*.qml` | **PASS** |
| 累计产品差异 (`c4ec436d..dfed42f3`) | `v2/app/` 45 文件 | 45 文件（中间门禁 30 + 本阶段 15）；`src/`、`v2/tools/`、`v2/app/tests/`、`v2/app/main.py`、`knowledge_core02_test_safety.py` 均为 **0 改动** | **PASS** |
| `test_runner.py` 规范哈希 | `17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534` | 与 `test_scopes.json` 完全一致 | **PASS** |

本包完整校验文件见同目录 `SHA256SUMS.txt`（纯 UTF-8 LF 无 BOM）。

---

## 交付物 A：26 项页面责任独立复审矩阵

完整逐项机读矩阵已归档于 **`DELIVERABLE_A_26_PAGES_REVIEW_MATRIX.csv`**（26 行，纯 UTF-8 LF 无 BOM）。汇总如下：

- **7 项中间门禁继承责任**（`#1 本机工作台`、`#2 导航与功能目录`、`#3 全局命令面板`、`#5 工作空间与关联对象`、`#20 工作流中心`、`#21 工作流编辑与审批预览`、`#26 设置中心与应用内快捷键`）：`b3caec43..dfed42f3` 零字节变动，**`PASS_INHERITED`**。
- **19 项 IMPLEMENT02 迁移责任独立裁定**：
  - **`PASS`（5 项）**：`#4 快捷控制`、`#8 文件工具与任务详情（D-NATIVE02-02）`、`#9 设备档案与实时状态`、`#11 本地自检与报告`、`#15 通用技能目录`。
  - **`PASS_WITH_MINOR`（7 项）**：`#6 剪贴板文本`、`#10 设备历史趋势`、`#13 运行窗口管理`、`#19 自动化规则中心`、`#22 任务协调`、`#23 只读洞察`、`#24 主动协调`（均无阻断重叠/裁切，仅含 `MIN-FR08/09/10` 次要视觉项）。
  - **`FAIL_MAJOR`（4 项 P1）**：`#7 收藏与常用入口`（`MAJ-FR05`）、`#12 健康记录与问题确认`（`MAJ-FR06`）、`#14 应用登记与任务/权限记录`（`MAJ-FR07`）、`#17 本地文本索引`（`MAJ-FR04`）。
  - **`BLOCK_P0`（3 项 P0）**：`#16 私人闪记`（`BLK-FR02`）、`#18 个人技能卡、编辑与调用预览`（`BLK-FR03`）、`#25 情境建议目录与规则编辑器`（`BLK-FR01`）。

---

## 交付物 B：43 个稳定入口及真实行为验证账本

完整逐项机读账本已归档于 **`DELIVERABLE_B_43_ENTRIES_BEHAVIOR_LEDGER.csv`**（43 行，纯 UTF-8 LF 无 BOM）。

- **静态与动态 `objectName` 核验**：15 个修改文件静态 `objectName` 移除 **0** 个、新增 **5** 个（`favoritesActionStatus`、`favoritesEntriesFlow`、`fileSearchActionBar`、`knowledgeIndexAuthorizationActions`、`skillsCatalogCardFlow`）、文件内重复 **0** 个；动态 delegate 名称（`favoriteRow_`/`openFavorite_`/`genericSkill_`/`toggleSkill_`/`openSkillRoute_`/`deviceHealthCase_`/`deviceHealthConfirmQuestionButton_`/`runtimeWorkspace_`/`syntheticWindow_`/`knowledgeNote_`/`skillCardDelegate`/`scenarioConditionRow_` 等）全部完整保留。
- **实测路由与对象命中**：在真实可见 Windows Qt 隔离会话中逐一触发 43 项 `FeatureCatalog.js` 入口，**43/43 路由与目标控件存在性命中（`obj_found = 43/43`）**。
- **严格区分“存在”与“可正常操作”**：
  - `OPERABLE_MIDGATE_INHERITED`：**11 项**（全部继承中间门禁与 NATIVE02–04）。
  - `OPERABLE_VERIFIED_QT`：**19 项**（本阶段路由、分区、控件、弹窗与安全合同验证正常，待整改后进入原生 UAT）。
  - `DEGRADED_BY_P1_LAYOUT` / `OPERABLE_WITH_PARENT_P1`：**8 项**（`personal-knowledge-index`、`workspace-favorites`、`workspace-favorite-add`、`health-records`、`health-question-confirmation`、`skills-apps-tasks`、`skills-apps-tasks-apps`、`skills-apps-tasks-tasks`）。
  - `BLOCKED_BY_P0_LAYOUT` / `PASS_DIALOG_SURFACE_ONLY`：**5 项**（`personal-knowledge`、`personal-skills`、`personal-skill-invocation-preview`、`scenario-editor` 4 项被 P0 阻断无法正常操作；`personal-skill-editor` 弹窗本身可开但受父页 `BLK-FR03` 详情栏入口挤出屏幕影响）。

---

## 交付物 C：真实字体环境视觉复审证据（替代离屏 0 字体族方框截图）

- **真实字体环境实证**：使用官方 venv 运行可见 Windows Qt（`QT_QPA_PLATFORM=windows`, `QT_QUICK_BACKEND=software`），实测 **`font_family_count = 230`**、`has_microsoft_yahei_ui = true`（彻底替代 IMPLEMENT02 离屏 `font_family_count = 0` 方框图）。
- **风险导向覆盖矩阵**：在 17 组隔离批次（default、`--dev-file-lab`、`--dev-knowledge-lab`、`--dev-skill-lab`、`--dev-automation-lab`、`--dev-device-lab`、`--dev-app-lab`）中采集 58 张真实中文字体 PNG，精选 **25 张核心实证截图** 归档至 **`evidence-real-font-windows/`** 及 **`REAL_FONT_VISUAL_INDEX.json`**，覆盖 `900×650`、`1366×768`、`1920×1055`（1920×1080 物理屏窗口边框夹紧实测）、蓝天/星夜、标准/紧凑及弹窗表面。
- **第 五 节 8 大重点核验区结论**：
  1. **本地文本索引窄屏大面积空白**：**已定位根因（`MAJ-FR04`）**——非 lab 态缺失底部 `Layout.fillHeight: true` 占位，致 `TabBar` 悬浮于 `y≈260` 画面正中；lab 态正常但 `Flow` L487 残留无效 `Item`。
  2. **情境规则编辑器窄屏疑似文字与控件重叠**：**已证实为 P0 阻断（`BLK-FR01`）**——`900×650` 实测 **19 处重叠**（深色紧凑 18 处），11 处硬编码 `Layout.columnSpan: 2` 彻底破坏 1 列 `GridLayout`。
  3. **私人闪记及个人技能 `MasterDetailLayout` 窄屏行为**：**已证实为双 P0 阻断（`BLK-FR02`、`BLK-FR03`）**——不仅窄屏压碎列表/裁切按钮/下拉框 4 处重叠，**主标准视口 `1366×768` 右侧面板更是塌缩至 `2.0px` 整栏飞出屏幕右边界**！
  4. **自动化编辑器及审批确认操作区**：**无重叠，可滚动可达**（`automationLabEditor` 正确使用了 `Layout.columnSpan: automationLabEditor.columns`）；次要观察原生 `TextArea` 无边框（`MIN-FR08`）及 `flat` 卡片顶部空标题留白（`MIN-FR09`）。
  5. **设备趋势及健康记录可读性**：`DeviceLivePanel`、`DeviceTrendsPanel`、`DeviceSelfCheckPanel` 浅深主题字体与图表边界均清晰可读；`DeviceHealthPanel` 存在 1366 无详情半宽滞留（`MAJ-FR06`）与无边框 `TextArea`（`MIN-FR08`）。
  6. **长文本、按钮、滚动区、底部操作栏**：`FilesPage` 吸底 `ActionBar`（`D-NATIVE02-02`）实证通过；`PersonalKnowledgePage` 与 `PersonalSkillsPage` 缺少外层滚动导致窄屏底部操作按钮永久不可达。
  7. **对话框内容及风险说明**：实测开启 `addFavoriteDialog`、`personalSkillEditorDialog`，内容换行、权限风险说明与操作按钮均清晰可读，零弱化。
  8. **收藏、通用技能响应式 `Flow` 布局**：`SkillsCatalogPage` 在 900（单列）、1366（双列深色紧凑）、1920（双列浅色标准）均表现极佳；`FavoritesPage` 存在左贴边错位与副标题 `undefined · undefined` / 拖尾 middot 缺陷（`MAJ-FR05`）。

---

## 交付物 D：累计安全业务合同、`D-NATIVE02-02` 专项复验与 793 条 `qmllint` 基线对照

### D.1 累计安全及功能合同审查（`c4ec436d..dfed42f3`）

逐项核对第 六 节全部 10 项核心安全与功能合同，**安全边界与授权机制零退化**：
- **文件只读搜索、取消、分页及重命名预览**：`fileSearch.search()/cancel()/previousPage()/nextPage()`、`fileRenamePreview.generatePreview()/cancelPreview()` 原样保留；`FILE-CORE03` 持续 `LOCKED`（实测 `SkillsCatalogPage` 显示 `FILE-CORE03 仍锁定；真实重命名不可用`），未开放任何真实文件重命名。
- **剪贴板读取、快照、复制和清空确认**：`ClipboardPage.qml` 仅调整外层 `GridLayout` 双列/单列，显式单次读取、快照过期核验、二次清空确认弹窗（`clearClipboardDialog`）与转换预览/写回确认完整未动。
- **私人资料读取、索引授权及撤权**：`PersonalKnowledgePage.qml` 双层授权（目录搜索 + 单独正文同意）、撤权清缓存、`openIndexedSourcePreview` 原件核验弹窗完整未动（仅布局受 `BLK-FR02`/`MAJ-FR04` 阻塞）。
- **技能调用预览、审批及默认停用状态**：`PersonalSkillsPage.qml` 与 `SkillsCatalogPage.qml` 模板默认停用/未授权、逐次调用预览弹窗（`skillInvocationConfirmation`）及启停确认弹窗（`skillStateConfirmation`）完整未动（仅详情面板布局受 `BLK-FR03` 阻塞）。
- **应用登记及执行确认 / 窗口身份核验及切换授权**：`AppsPage.qml`、`WindowSwitchPage.qml` 登记/授权/启动/执行分离，不向 QML 暴露 HWND/PID/路径，逐次预览确认完整未动。
- **自动化与工作流审批、禁用、UNKNOWN 状态 / 草稿保护与页面导航 / Ctrl+K 仅定位不执行 / 真实服务状态提示**：`AutomationPage.qml`、`WorkflowCenterPage.qml`、`CoordinationPage.qml`、`App.qml` 全部默认禁用、总开关门禁、`UNKNOWN` 只读复核、离页/关窗草稿守卫与 Ctrl+K 合同完整未动。

### D.2 `D-NATIVE02-02`（`FilesPage` 固定 `ActionBar`）专项复验：**PASS**

在真实可见 Windows Qt `--dev-file-lab` 隔离会话实测全部 4 组组合（`900×650`/`1366×768` × `浅色标准`/`深色紧凑` + `浅色紧凑`/`深色标准`）：

| 窗口逻辑尺寸 | `fileSearchScrollView` 矩形 | `fileSearchActionBar` 矩形 | 滚动区与底栏零重叠 | 滚动实测 (`contentY`) | 4 按钮状态与可达性 | 键盘焦点 |
|---|---|---|---|---|---|---|
| **`900×650`** | `x=64..900, y=56..548` (`h=492`) | `x=64..900, y=548..650` (`h=102`, 2 列) | **`wb=548 <= wy=548` (TRUE)** | `0 → 676.0` (`ch=1168`)，滚至底不遮挡 | 4 按钮全部位于 `[84..880, 556..642]` 视口内；`canSearch=true`，取消/上下页空闲正确禁用 | 4 按钮 `activeFocusOnTab=true`，搜索按钮实测 `activeFocus=true` |
| **`1366×768`** | `x=220..1366, y=56..712` (`h=656`) | `x=220..1366, y=712..768` (`h=56`, 4 列) | **`wb=712 <= wy=712` (TRUE)** | `0 → 496.0` (`ch=1152`)，滚至底不遮挡 | 4 按钮单行位于 `[240..1346, 720..760]` 视口内；状态同上 | 4 按钮 `activeFocusOnTab=true`，搜索按钮实测 `activeFocus=true` |

- `FileSearch` 原有服务调用保持不变，`FILE-CORE03` 保持 `LOCKED`，未执行真实文件重命名。

### D.3 793 条 `qmllint` 警告基线对照与分类

在 `b3caec43`（中间门禁基线）与 `dfed42f3`（IMPLEMENT02）上对 15 个修改文件独立运行 `pyside6-qmllint` 并逐条做多重集差分：

- **精确计数溯源**：真实 `Warning:` 诊断条数为 **785（基线）→ 784（候选），净变化 `-1`**（`+1` 新增于 `SkillsCatalogPage.qml:11 [unqualified]`，`-2` 移除于 `FavoritesPage.qml:12,189 [unqualified]`）；Codex 报告的 `793` 系将 `qmllint` 源码回显中含 `warning:` 属性名的 9 行源码一并计入（`784 + 9 = 793`）。
- **分类结果**：
  - `unqualified`（**778 条**，777 既有 + 1 位移新增）：PySide6 上下文属性/委托 `modelData` 风格的既有静态提示，工具噪音，非运行时风险。
  - `missing-property`（**6 条**，全部 6 条为基线既有，0 新增）：`CoordinationPage.qml:96`、`DeviceSelfCheckPanel.qml:42,56`、`PersonalKnowledgePage.qml:269,270`、`PersonalSkillsPage.qml:363`，系静态基类 `QQuickItem`/`QUrl` 窄化导致的工具误报。
- **关键审计结论**：`qmllint` 退出码 `0` 且净增 `-1` **完全未能捕获**本阶段引入的 3 项 P0 布局灾难（`BLK-FR01`、`BLK-FR02`、`BLK-FR03`）与 4 项 P1 布局缺陷，实证印证了“绝不能将 `qmllint` 零 error-like 视为运行质量通过”的治理原则。

---

## 交付物 E：缺陷账本及精确修复建议

完整机读账本已归档于 **`DELIVERABLE_E_DEFECT_LEDGER.json`**，总计 **3 项 P0 阻断 + 4 项 P1 重要 + 3 项 P2 次要 + 3 项非产品环境/夹具边界**：

| ID | 级别 | 位置 | 缺陷概要 | 最小整改方案 |
|---|---|---|---|---|
| **`BLK-FR01`** | **P0 阻断** | `CoordinationPage.qml:1089-1202` | 900 窄屏 1 列 `GridLayout` 内 11 处硬编码 `Layout.columnSpan: 2` 致 19 处重叠塌缩 | 给 `GridLayout` 设 `id: scenarioEditorGrid`，11 处 `Layout.columnSpan` 全部改为 `scenarioEditorGrid.columns` |
| **`BLK-FR02`** | **P0 阻断** | `PersonalKnowledgePage.qml:153-372` | 1366 右编辑栏塌缩至 `2px` 飞出屏外（`x=1362..2580`）；900 压碎并裁切保存按钮（破坏 `test_gui_closure03`） | 给 `MasterDetailLayout` 设 `id: knowledgeSplit; breakpoint: 720`；左栏 `Layout.fillWidth: !knowledgeSplit.sideBySide` + `Layout.minimumWidth/maximumWidth` 锁定列宽；右栏设 `Layout.fillWidth: true; Layout.minimumWidth: 0; Layout.preferredWidth: 420` |
| **`BLK-FR03`** | **P0 阻断** | `PersonalSkillsPage.qml:288-482` | 1366 右详情栏塌缩至 `2px` 飞出屏外（`x=1366..1486`）；900 下拉框 4 处重叠、列表塌缩、按钮裁切（破坏 `test_skill_visible_fix01`） | 与 `BLK-FR02` 相同模式：`id: skillsSplit; breakpoint: 720` + 左栏 `sideBySide` `maximumWidth` + 右栏 `preferredWidth: 420; minimumWidth: 0` |
| **`MAJ-FR04`** | **P1 重要** | `PersonalKnowledgePage.qml:93-609` | 非 lab 态索引页 `TabBar` 悬浮于 `y≈260` 上下大面积空白；L487 `Flow` 残留 `Item{Layout.fillWidth:true}` | 在 `knowledgeIndexUnavailable` 后补 `Item { Layout.fillHeight: true; visible: knowledgeTabs.currentIndex === 1 && !personalKnowledge.indexEnabled }`；删除 L487 无效 `Item` |
| **`MAJ-FR05`** | **P1 重要** | `FavoritesPage.qml:164-200` | `flat:true` 删去左右 `pageMargin` 贴边错位；非 bridge 态副标题拼出 `undefined · undefined` / 空可用态拖尾 `· ` | 恢复 `Layout.leftMargin/rightMargin: Theme.Palette.pageMargin`；副标题按 `Boolean(root.favoritesBridge)` 与 `filter(Boolean).join(" · ")` 安全拼接；宽计算加 `Math.floor` |
| **`MAJ-FR06`** | **P1 重要** | `DeviceHealthPanel.qml:159-231` | 1366 未选详情时记录列表半宽滞留右侧留白 550px | 给 `deviceHealthDetailCard` 加 `id`，`deviceHealthListCard` 设 `Layout.columnSpan: (healthScroll.availableWidth >= 1040 && !deviceHealthDetailCard.visible) ? 2 : 1` |
| **`MAJ-FR07`** | **P1 重要** | `AppsPage.qml:55` 等 | 双列断点 `1160px > 1146px`（1366 实测可用宽），标准桌面窗永远单列 | 将断点 `1160` 统一改为 `1040` 并为卡片补 `Layout.alignment: Qt.AlignTop` |
| `MIN-FR08` | P2 次要 | 6 个页面共 13 处 | 仍使用原生无边框 `TextArea` 而非 `ZDTextArea` | 建议整改时按合同替换为 `ZDTextArea`（保持 `objectName` 与高度不变） |
| `MIN-FR09` | P2 次要 | `DeviceTrendsPanel`/`ClipboardPage`/`WindowSwitchPage`/`SkillsCatalogPage`/`SectionCard` | 双列不等高卡垂直居中、`/2` 未取整、`Flow` 残留 `Layout.fillWidth`、`flat` 空标题占 30px | 补 `AlignTop`、`Math.floor`、删无效 `Layout.fillWidth`，视需要控制空标题 `visible` |
| `MIN-FR10` | P2 次要 | `AutomationPage`/`CoordinationPage` | 平铺 `ZDButton` 页签选中态对比偏弱（既有形态） | 非阻塞项，可选后续优化 |

---

## 交付物 F：29 范围 380 节点与 5 个 `static_only` 累计测试影响清单

完整机读账本已归档于 **`DELIVERABLE_F_29_SCOPES_380_NODES_TEST_IMPACT_MANIFEST.json`**（基于 `c4ec436d..dfed42f3` 实算）。

### F.1 纠正 IMPLEMENT02 分类偏差

IMPLEMENT02 报告将 `22` 个测试范围统称为“已批准测试范围”，**错误混入了 3 个仍被冻结的 `static_only` 范围**：`app_security`、`knowledge`、`v2_full`（全部 5 个 `static_only` 冻结范围为 `app_security`、`knowledge`、`v09_safe`、`v1_safe`、`v2_full`，严禁运行）。剔除后，IMPLEMENT02 引用检索实际命中 **19 个已批准范围**，其中 **15 个已批准范围** 产生新增 `source_sha256` Pin 失配。

### F.2 严格六维分类总表（`c4ec436d..dfed42f3` 累计）

| 治理维度 | 中间门禁基线 (`b3caec43`) | 本轮累计实测 (`dfed42f3`) | 精确说明 |
|---|---:|---:|---|
| 1. 已批准运行范围 / 节点 | 29 范围 / 380 节点 | **29 范围 / 380 节点** | 范围与节点契约零修改 |
| 2. 仍被冻结的 `static_only` 范围 | 5 范围 | **5 范围** | `app_security`, `knowledge`, `v09_safe`, `v1_safe`, `v2_full`（严禁执行） |
| 3. 已批准范围 Pin 失配 (`PIN_MISMATCH`) | 15 范围 / 200 节点 | **21 范围 / 275 节点** | 新增 6 个 Pin 失配范围：`function_closure01`, `product_realuse06`, `product_realuse07`, `product_realuse08`, `product_realuse09`, `product_realuse11`；另 9 个既有失配范围叠加新失配 |
| 3b. 已批准范围 Pin 未失配 (`PIN_CLEAN`) | 14 范围 / 180 节点 | **8 范围 / 105 节点** | `efficiency_smoke`, `gui_closure01`, `gui_closure02`, `gui_closure03`, `product_realuse02_fix01`, `skill_core01`, `skill_core02`, `skill_visible_fix01`（**严正重申：`PIN_CLEAN ≠ TEST_PASSED`**） |
| 4. 缺乏 Pin 覆盖的产品改动/新增文件 | 12 文件 | **12 文件** | 全部为中间门禁新增/改动组件与主题文件；本阶段 15 个页面文件均已被 Pin 覆盖（新增缺口 = 0） |
| 4b. 正式测试内硬编码过期 SHA-256 | 7 处 | **9 处（新增 2 处）** | 原 7 处（`test_gui_closure01.py` 4 + `test_skill_visible_fix01.py` 3）+ **新增 2 处 `PersonalSkillsPage.qml` 过期哈希**：`test_skill_core02.py:22`、`test_skill_visible_fix01.py:35`（均落于 `PIN_CLEAN` 范围！） |
| 5. 合法 V0.16 设计合同迁移 | 5 处 | **5 处** | 沿用中间门禁 5 处合法设计变更断言（`test_gui_closure01.py:415`、`test_workspace_core_qml.py:160-164`、`test_gui_closure04.py:1701-1704,1913-1914,1998-2002`） |
| 6. **真实产品回归（禁止改测试迁就）** | **0 处** | **2 处（新增）** | `test_gui_closure03.py:197-206`（命中 `BLK-FR02`）、`test_skill_visible_fix01.py:306-310`（命中 `BLK-FR03`）；二者均位于 `PIN_CLEAN` 范围，**必须修复产品源码而非修改测试** |

---

## 交付物 G：NATIVE04 未关闭责任继承与后续原生验收及测试合同治理计划

完整 51 项继承账本已归档于 **`DELIVERABLE_G_NATIVE04_51_ITEM_INHERITANCE_LEDGER.csv`**（纯 UTF-8 LF 无 BOM）。

### G.1 NATIVE04 最终 51 项原生账本保留与适用性重核

完整保留 NATIVE04 最终状态：**`40 PASS`、`1 PARTIAL`（`LAT-02`）、`0 FAIL`、`1 BLOCKED`（`A11Y-02`）、`6 UNVERIFIED`（`ST-03, ST-04, VIS-03, VIS-04, VIS-06, OV-01`）、`3 NOT_RUN`（`DR-04, A11Y-03, REG-01`）**，严禁自动转 PASS。保留全部既有冻结与未决项：**`D-UAT02-02` OPEN、`N-05` 未完整通过、`FILE-CORE03` LOCKED、`V03B` UNRESOLVED**。

相对当前累计候选 `dfed42f3`，NATIVE04 40 项 `PASS` 拆分为：
- **32 项直接可继承**（首批 6 代表页与全局壳层，`b3caec43..dfed42f3` 零字节变动，不替代新增 15 页验收）；
- **4 项仅首批 6 页可继承**（`VIS-07..10` 主题密度，新增 15 页尚未做原生 Windows 主题/密度验收）；
- **2 项因 IMPLEMENT02 迁移而失效须重验**（`P-07` 与 `KB-04`：`FilesPage.qml` 改用吸底 `ActionBar` 后须原生复验）；
- **2 项每轮必重验**（`ID-01` 新 Git 身份、`SAFE-01` 退出码/隔离边界）。

### G.2 建议的最小闭环推进路径（三步走）

1. **第一步（Codex 定向整改 `IMPLEMENT02-FIX01`）**：严格按交付物 E 修复 **3 项 P0（`BLK-FR01`–`BLK-FR03`）+ 4 项 P1（`MAJ-FR04`–`MAJ-FR07`）**（可选一并清理 `MIN-FR08`/`MIN-FR09`），**不得改动正式测试/Pin/安全插件**，并在真实可见 Windows Qt（`font_family_count > 0`）下补采整改前后对比图与几何数据。
2. **第二步（Antigravity 增量复核 → 签发全产品 `NATIVE READY` → Grok Bot 增量原生验收）**：复核上述 7 项 P0/P1 全部闭合且零新回归后，对新增 15 页（重点：`FilesPage` `D-NATIVE02-02`、`PersonalKnowledgePage` 闪记+索引、`PersonalSkillsPage`、`CoordinationPage` 情境编辑器、`FavoritesPage`、`DeviceHealthPanel`、`AppsPage`、`AutomationPage`、`SkillsCatalogPage`、`ClipboardPage`、`QuickControlPage`、`WindowSwitchPage`）开展增量原生 Windows 验收（合理继承 NATIVE04 首批 6 页 32 项 PASS，不重复做已验工作流 IME/设置页全套）。
3. **第三步（产品源码冻结 → 授权测试合同同步 → 全量 29 范围 380 节点 EE01 回归）**：待全产品原生验收通过并正式冻结后，经总控专项授权，统一同步 **21 个范围的 Pin 哈希**、更新 **9 处硬编码 SHA-256** 与 **5 处合法 V0.16 合同断言**（同时为 12 个缺 Pin 覆盖组件补入治理追踪），最后执行官方 `test_runner.py` 全量 29 范围 380 节点回归（5 个 `static_only` 继续保持冻结不运行）。

---

**本报告正式提交总控裁决：`BLOCK`（存在 3 项客观 P0 阻断性布局回归与 4 项 P1 缺陷，待完成定向整改并经复核闭合后方可放行原生验收）。**
