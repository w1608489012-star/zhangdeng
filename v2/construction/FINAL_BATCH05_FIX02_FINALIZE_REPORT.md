# FINAL-BATCH05-FIX02-FINALIZE 报告

## 结论

本轮按限定令完成三处 QML 缺陷修复、GUI-04 既有范围的精确测试补强与 EE01 哈希同步。定向执行最终为 **21/21 PASS**；同一范围复核为 **21 节点 VERIFIED**。本报告不关闭 FIX02：累计 GUI 矩阵仍为 **73/76**，N-01、N-05、N-06 的原生可见证据待 Bot 针对性复验。D-UAT02-02 仍 OPEN。

## 基线与范围

- 分支：v2-final-batch05
- 开工 HEAD：82c8d8ef5f968842b401110cb316c5815d1c0482
- 开工 Tree：715f8bebed418e3cfa6950fd3798884e7a655403
- 开工 Parent：e2d50fcb971e0f14d2b05148843f991ec1f8357c
- 开工产品源码锚点：30a02ef25e614ea59a9baff8540b88e9ddf94064
- EE01 环境：Python 3.12.4、pytest 7.4.4、PySide6 6.8.3；Qt offscreen。
- 执行范围：仅 gui_closure04 的既有21个节点。未运行其它范围、29范围完整回归或 static_only。
- 未调用 Computer Use，未启动正式产品窗口，未接触正式数据库或个人资料。

## 缺陷处理

### A. App 关闭期 shell 空引用 — 已修复

在 [App.qml](../app/qml/App.qml) 增加对 shell 可用状态的统一读取入口。关闭阶段侧栏、顶栏和页面加载器使用安全状态；关闭清理开始后不再读取被拆除的页面对象。shell 在关闭授权前不可读时，关闭会被暂缓并显示保守提示，避免绕过未决操作保护。获准关闭时页面加载器停止装载页面。

同一既有正式外壳测试覆盖 900 与 1366 两种逻辑宽度：shell 暂时为 null 时无 TypeError，关闭被拒绝并保留窗口；恢复 shell 后关闭守卫正常完成、页面卸载且无关闭期属性错误。关闭及导航守卫没有被移除或弱化。

### B. AutomationPage undefined-to-bool — 已修复

[AutomationPage.qml](../app/qml/pages/AutomationPage.qml) 将待确认计划拒绝按钮和运行活动详情标签的 visible 绑定转换为显式 Boolean。已连接隔离 V1 配置服务但尚无所选运行记录时，两控件保持隐藏；未构造虚假详情或成功状态。没有业务写入或实际规则执行。

### C. WorkflowCenterPage undefined-to-bool — 已修复

[WorkflowCenterPage.qml](../app/qml/pages/WorkflowCenterPage.qml) 将版本差异区域中的三个 visible 条件转换为显式 Boolean。覆盖无预览对象和已连接隔离服务的空预览状态。

### D. WorkflowCenterPage 布局与 anchors — 已修复

确认工作空间步骤编辑器中的 ColumnLayout 是由父布局管理的子项；原先在该项上同时使用左右 anchors 与 Layout 管理属性不符合 Qt Quick Layout 合同。移除这两个 anchors，改用 Layout.fillWidth: true，并提供稳定的 objectName。最终定向测试在 900×650 页面上确认编辑区及选择控件可见、宽度大于零且控件位于布局宽度内，同时没有该布局冲突警告。没有改动其内部需要定位的独立子控件。

## RED → GREEN 证据

所有执行都经 EE01 命名入口，仅运行 gui_closure04。

| 阶段 | Run ID | 结果 | 说明 |
|---|---|---|---|
| RED | 20261130T090851859565Z | 17 PASS / 4 FAIL / 0 ERROR | 两个尺寸的外壳测试复现关闭期 shell 空引用；Automation、Workflow 测试复现空值绑定/布局合同缺陷。 |
| 中间复测 | 20261130T091113373111Z | 20 PASS / 1 FAIL / 0 ERROR | 仅新增布局源码断言的取段范围误包含相邻 StatusNotice 的独立 anchors，产生测试定位误报；没有因此删掉产品行为断言。随后将静态检查限定到目标 ColumnLayout，继续检查其 Layout 管理和宽度合同。 |
| GREEN | 20261130T091258268081Z | **21 PASS / 0 FAIL / 0 ERROR** | 全部21个既有批准节点通过。 |
| 最终 Verify | 20261130T091755301616Z | **VERIFIED，21节点** | 只验证收集与来源身份，execution_status=NOT_RUN；不是额外一次测试执行。 |

原始 RED、中间复测、GREEN 以及 Verify 的 summary、收集日志和运行日志（仅执行项具有 run log）保存在 [定向证据目录](../verification/FINAL_BATCH05_FIX02_FINALIZE/)。SHA256SUMS.txt 对归档的原始文件逐项校验。测试运行时的短暂隔离目录准备拒绝属于测试夹具设置错误，调整为既有隔离数据库工厂后才执行 RED；它不是产品缺陷，也没有改动安全合同。

## EE01 与许可边界

- approved_nodes.json 未修改，文件 SHA-256 仍为 3e306f1ee43da05e596c4662dd1fef5c0404dcfd3cabd34602a95072ea9f8268。
- test_scopes.json 仅同步引用本轮变更源码的既有 source_sha256；没有增删测试节点、改写节点身份、改变范围执行状态或增加范围。
- test_runner.py 仅同步 EXPECTED_CATALOG_SHA256。安全插件命令、参数、路径、环境、超时及授权逻辑未变；canonical runner hash 保持不变。
- 复核目录仍为34个范围，其中29个 approved、5个 static_only；本轮仅执行其中 GUI-04 的21节点范围。
- final_batch01 安全插件 BLOCKED 仍是发布门禁责任，本轮未绕过或重跑该范围。

## 视觉责任状态

| 责任 | 本轮核验 | 状态 |
|---|---|---|
| N-01 | 正式复选框使用 ZDCheckBox.qml 的共享 ZDIcon.qml check Canvas 矢量路径；复验定位：ZDCheckBox.qml → ZDIcon.qml。未取得本轮新的原生勾号截图。 | 源码实现已核实；原生可见证据待 Bot，整体项未销账。 |
| N-05 | WorkspaceCorePage.qml 有目标顺序、名称、身份与状态的稳定对象标识及列宽；既有21节点中包含源码列合同检查。当前原生证据没有宽屏目标列截图。 | 结构合同已核实；宽屏实际显示待 Bot，整体项未销账。 |
| N-06 | 主题 Token：紧凑控件32、标准控件40，导航34/40；按钮、文本框、下拉框、导航项引用对应 Token。既有四组合渲染测试通过并核验按钮实际 implicitHeight。125% DPI 的 UI Automation 读数与逻辑/物理像素口径仍待原生复验。 | Token/Offscreen 合同已核实；高 DPI 原生测量待 Bot，整体项未销账。 |

承接总控裁决：N-02、N-03、N-04、N-07 PASS；其中 N-04 为正式 PASS。N-01、N-05、N-06 尚未形成所要求的完整实机证据，故累计矩阵保持73/76。

## 保留责任与 MMLR

- D-UAT02-02 偶发 0xC0000005 本轮未作根因修复，继续 OPEN。
- D-UAT02-03 鼠标及禁用控件证据、D-UAT02-12 切换预览证据由 Bot 针对性补验。
- final_batch01 安全插件范围仍 BLOCKED；不绕过插件。
- FILE-CORE03 继续 LOCKED；V03B 继续 UNRESOLVED。
- 不施工快捷键管理中心，不修改 V1，不推送、合并、发布或启动 Batch06。

MMLR 本轮状态：Model 完成关闭期对象拆除与空服务状态核对；Material 只修复控件绑定及布局合同，没有改变冻结视觉方向；Lighting 保持现有文字、状态和安全提示语义；Rendering 完成 Qt offscreen 定向渲染与交互程序检查。真实 Windows 可见复验不属于本轮已完成证据。

## 修改文件

1. v2/app/qml/App.qml
2. v2/app/qml/pages/AutomationPage.qml
3. v2/app/qml/pages/WorkflowCenterPage.qml
4. v2/app/tests/test_gui_closure04.py
5. v2/tools/test_scopes.json（仅已有来源哈希）
6. v2/tools/test_runner.py（仅目录哈希常量）
7. v2/verification/FINAL_BATCH05_FIX02_FINALIZE/（原始定向证据与哈希清单）
8. 本报告

提交前 git diff --check 通过。提交身份及最终 Git 对象由本地 Git 记录，未推送远端。

校验说明：归档的 pytest 原始日志按原始字节保留，其中捕获的空白行含尾随空格。提交前 whitespace 检查针对源码、清单、报告及 JSON 元数据执行；不改写原始日志以迁就格式检查。
