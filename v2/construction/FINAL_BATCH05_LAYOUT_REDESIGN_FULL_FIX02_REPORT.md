# FINAL-BATCH05 V0.16 全产品定向整改报告

## 结论

本地候选施工已完成，等待 Antigravity `FULL-REVIEW03` 独立复审。当前**不构成正式质量合格基线**：本轮未修改正式测试、Pin 或批准节点，也未运行 EE01；不宣称 29 范围回归通过。

本轮只修改四个获准 QML 页面，完成两项证据治理，并保留全部历史及中间诊断证据。

## Git 身份

| 项目 | 身份 |
|---|---|
| 分支 | `v2-final-batch05-layout-redesign-implement01` |
| 施工前产品源码基线 | `02f894a2f70d5b82c9feaf2fbc1e3d542f76786f` |
| 基线 Tree / App Tree | `7b66bd648b8b4a8108b26a0faa8ffbdb34d4d841` / `d4a19f0d5bf948abf107b480c19c4d9eb7a5ed97` |
| 施工前报告归档 HEAD | `1f0081155fddbc727b6e568ffc71e3f55233633b` |
| 产品整改提交 | `ac2d83931460026c0b73618b320e941d240363dd` |
| 产品 Tree / App Tree | `5cbfe5ac4a18b62c7820703893c6d32ea1af8446` / `db548148b6643f08a3291e8e72bc473cbb6277a8` |
| 产品提交 Parent | `1f0081155fddbc727b6e568ffc71e3f55233633b` |

产品基线 `02f894a` 是产品提交的历史祖先；其后报告归档提交 `1f008115` 位于同一施工分支。工作开始前已确认实际分支及未提交状态，未重置、清理或覆盖任何已有候选。

## 四项产品整改

| 责任 | 状态 | 施工及证据 |
|---|---|---|
| BLK-FR02 私人闪记高度与滚动 | FIXED（候选，待独立复审） | 私人闪记内容高度由视口下限与内容自然高度共同决定；双栏高度考虑两个面板的 `implicitHeight`，宽窄布局切换时归零滚动偏移。4 种主题/密度组合均测了 900×650、1366×768、顶部/底部及动态尺寸切换。每个场次的三个操作按钮均处于可见视口内，焦点策略可达；启用状态仍按真实业务状态计算。 |
| BLK-FR03 个人技能列表溢出 | FIXED（候选，待独立复审） | 移除堆叠列表固定 340 高度，列表和页面内容使用自然高度并保留滚动；断点切换时重置偏移，所选技能身份保持。合成卡数量 0、1、3、5，含长标题与 220 字描述；900 堆叠、1366 双栏及动态切换均取证。5 卡时列表内容高 384、视口高 170、可滚动至偏移 214；编辑/复制/启停入口可见。卡片默认停用且未授权，调用预览按钮按合同保持禁用；本轮未执行技能。 |
| NEW-FR11 深色确认正文可读性 | FIXED（候选，待独立复审） | 只在 `PersonalKnowledgePage.qml` 为只读确认正文绑定主题文字/选中颜色、字体、字号、内边距及表面背景；保留 `objectName`、`readOnly`、鼠标选择及滚动。使用设置页真实主题/密度按钮测试冷启动和动态切换，标准/紧凑均覆盖。长正文 2,335 字符；浅色对比度 13.34:1，星夜 13.14:1。真实打开预览、拖动可见滚动条到正文末尾，再通过取消按钮关闭；未确认写入。 |
| MIN-FR10 协调/自动化页签选中态 | FIXED（候选，待独立复审） | 仅在两个页面的七个与五个 checkable 页签增加 `highlighted: checked`，未改公共 `ZDButton`。四种主题/密度下核对选中、未选中、悬停、按下、禁用及焦点对象状态。非当前页签鼠标选择每次仅发出一次选择；禁用项不触发；截图及探针均只观察真实 `currentSection` 与实际勾选项。键盘焦点以活动焦点状态记录；本轮未以真实键盘遍历替代 Windows 原生验收。 |

### 运行观察摘要

- 私人闪记：合成数据库包含 3 条记录，其中一条长正文 1,111 字符。宽度在 900 与 1366 间来回切换时，滚动位置归零；自然内容高度由内容驱动，底部操作按钮不再被裁切。启用/禁用状态没有为了截图强行打开。
- 个人技能：0/1/3/5 卡的列表均不重叠；5 卡堆叠态滚动可达底部，切换到宽栏再返回时偏移归零且选中令牌保持。所有合成技能保持停用、未授权；没有调用、授权或启动目标。
- 长正文滚动：在确认预览中发送 20 个 Qt `QWheelEvent` 后实际仅从 0 到 72，未到最大 2,456；随后对可见滚动条拇指执行 Qt 鼠标按下/移动/释放，正文实际到达 2,456/2,456。故已证明长正文可通过滚动条到达末尾，但滚轮完整滚动行为仍未验证，不把滚轮探针标作通过。
- 页签：蓝天选中背景为页面主色（协调 `#076ba8`、自动化 `#0874b5`）；星夜分别为 `#83ccff`、`#97d4ff`。未选中、悬停、按下和禁用外观在四种组合下均有记录。探针观察到 `activeFocus`，但未量化焦点环对比度。

## 两项证据治理

### EVD-FR12：历史主题/密度证据校正

FULL-FIX01 原始索引保持原字节，SHA-256 为 `cf0f958fccfdef52cc0610065ba26e685165688260e778999396a7ee38783bda`，共 48 行，所引用的 48 张旧 PNG 均复算匹配原记录 SHA。FULL-REVIEW02 证明旧采集器仅直接调用偏好 setter、没有实例化承载运行时主题/密度连接的 `SettingsPage`，因此被标记为 dark 或 compact 的截图实际未切换对应 Palette/密度。

- 22 张（dark 或 compact 标签）仅对主题/密度主张标为失效：原图、索引行、SHA 均保留，不改写历史。
- 26 张实际属于 light/standard：24 条既有 PASS_EVIDENCE、2 条既有 RED，继续保留原分类，不升级结论。

`FINAL_BATCH05_FULL_FIX02_OLD_EVIDENCE_INVALIDATION.csv` 逐张列出原分类、原图路径、记录及复算 SHA、失效范围和原因。历史文件未被覆盖。

### HYG-FR13：诊断残留迁移

`v2/construction/full_fix01_evidence/knowledge-final2/probe-knowledge.json` 已完整迁移到仓库外：

`D:\codex\handoff\final-batch05-full-fix02-diagnostics\probe-knowledge.json`

原大小 17,291 bytes，SHA-256 `8f20dc284afbf6121a9465a478123149891fc2b332015bdea13f64406107911e`。本轮复核确认仓库原路径不存在、外部文件大小和 SHA 与已登记身份相同。文件保留其历史 `QQuickWindow already deleted` 诊断意义；未递归清理任何目录。

## 渲染与环境证据

最终有效截图 72 张，按原始采集目录及探针 JSON 保存。采集器 SHA-256：`f9944fd7c8213fde32b08b914933f67a53fcca43ccb06089801f97cbfa5bc68a`。每张截图均校验探针记录、真实 SettingsPage 切换状态、窗口颜色、对应像素亮度、密度控件高度、活动窗口、逻辑尺寸、中文字体以及 PNG 实际像素尺寸；源 QML SHA 与本提交相符。8 组最终探针均为 0 QML warning、0 error。

环境为 Windows 11 可见 Windows QPA `QQuickWindow` 隔离会话：Python 3.12.4、PySide6 6.8.3、Qt 6.8.3；230 个字体族，`Microsoft YaHei UI` / `Microsoft YaHei` / `SimSun` 可用；当前窗口 DPI 120（125%），桌面逻辑尺寸 1536×864，产品逻辑视口 900×650 与 1366×768。采集为隔离合成数据、可见 Qt 窗口的 `QQuickWindow.grabWindow` 与 QtTest 定向输入，不能等同于 Computer Use 人工验收或整机原生 GUI 验收。

本轮未验证：100%/150% DPI、1920×1080、真实用户资料、真实剪贴板、完整人工键鼠操作、正式生产库以及实际资料保存/删除。无任何真实资料写入/删除、剪贴板读取、设备修复或外部目标启动。

## 测试影响及冻结责任

依据 `test_scopes.json` 中 29 个 approved 范围逐项复算本地源码 Pin，跳过 `test_runner.py` 特殊 canonical 锚点，不将外部 `@v09` pin 当成本地文件计算：

- 批准范围仍为 29 范围、380 节点；8 个 Pin-clean 范围/105 节点。
- Pin 不匹配仍为 21 范围/275 节点，与 `02f894a` 基线一致；没有新增不匹配范围。
- 本轮四个 QML 文件被 9 个范围/142 节点直接引用；这些范围在施工前已属于不匹配集合。此为影响清单，不代表其可运行或已通过。
- 累计 9 项固定哈希迁移、5 项合法 V0.16 合同迁移、12 个缺 Pin 文件、11 个外部 `@v09` pin 来源未验证均继续登记。
- 五个 `static_only` 范围仍锁定；未运行任何批准范围、EE01 或 static_only。
- 正式测试、Pin、`approved_nodes.json`、runner、安全插件、`main.py`、V1 源码均未修改。

完整复算见 `FINAL_BATCH05_FULL_FIX02_TEST_IMPACT.json`。这不是 EE01 `verify/run`。

## 变更清单

产品源码仅限：

- `v2/app/qml/pages/PersonalKnowledgePage.qml`
- `v2/app/qml/pages/PersonalSkillsPage.qml`
- `v2/app/qml/pages/CoordinationPage.qml`
- `v2/app/qml/pages/AutomationPage.qml`

另含采集器、运行时证据、索引、差异及本报告。完整差异见 `FINAL_BATCH05_FULL_FIX02_SOURCE.diff`。`git diff --check` 通过；采集器通过 Python 语法编译检查。此检查不替代正式回归。

## 保留边界与停止点

继续保持 V1/main 冻结、FILE-CORE03 LOCKED、V03B UNRESOLVED、D-UAT02-02 OPEN、REM-005 MITIGATED、N-05 与其余原生未验证责任未关闭；五个 static_only 保持锁定。未更新测试 Pin，未执行 EE01，未推送、合并、发布，也未启动 Batch06。

当前候选停在 `FULL-REVIEW03` 独立复审门禁。此报告与 4 项源码差异不自行构成 Batch05 关闭或质量放行。
