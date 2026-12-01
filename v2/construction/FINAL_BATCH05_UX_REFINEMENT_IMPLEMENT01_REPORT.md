# FINAL-BATCH05-UX-REFINEMENT-IMPLEMENT01 整改报告

## 结论

已按批准方案完成 H-01、H-02、H-03、W-01、W-02、W-03、A-01、F-01、F-02 的正式 QML 局部整改。未重做主题、导航、功能结构或公共组件。程序性验证通过；真实 Windows 产品截图对照和原生复验仍待 Grok Bot 完成，因此本报告不代表 Batch 04/05 最终关闭，也不代表用户已作最终体验裁决。

## 基线与范围

- 分支：`v2-final-batch05`
- 施工父 Commit：`2069ab2e95db47e6fa903af1bac0855d92de4619`
- 父 Tree：`66a4525609da0764dbba94c6c92e2dd4fe71fcec`
- 父的 Parent：`2a8c2dcf01c2e732119009ade125e3115bbe2a96`
- 已知产品源码锚点：`89f7ab4bd10a17157bb8c6d763dfe83121967b17`；开工时 `v2/app` 与该锚点一致。
- 本轮仅改动 `HomePage.qml`、`WorkspaceCorePage.qml`、`AutomationPage.qml`、`WorkflowCenterPage.qml` 及其既有精确测试、对应 EE01 源码 Pin。
- 未修改 V1、公共组件、视觉 Token、43 个稳定 ID、26 项页面责任或业务服务。

## MMLR 与九项责任

| 责任 | 实际处理 | 程序性结果 |
|---|---|---|
| H-01 | 移除首页正文重复的“本机工作台”大标题，保留辅助技术名称 `Accessible.name`、正文说明、顶栏和侧栏品牌区及其副标题。 | GUI-04 断言正文无重复可见标题且保留无障碍名称。 |
| H-02 | 原十字四向入口保留；以满宽容器承载固定尺寸网格并将其水平居中，未改变入口、路由、按钮尺寸或导航语义。 | 900、1366 逻辑宽度下四个入口等大、十字轴线对齐、网格居中；点击只导航一次且不写业务数据。 |
| H-03 | 首页纵向与卡片网格间距改用既有布局 Token；“继续工作”摘要与入口同排，改善卡片内空间利用，没有设置页面最大宽度。 | 900、1366 offscreen 布局检查摘要与按钮不重叠。 |
| W-01 | 工作空间标题区、卡片间距及页面边距使用既有 `pageMargin` / `contentSpacing`，保留标题、对象选择及编辑结构。 | 相关 QML 页面和既有合同测试通过。 |
| W-02 | 保留外层卡片和列表结构；单个对象行改为透明未选态、轻量选中背景，明确悬停、按下、禁用及焦点边框状态；保留名称、版本、启停状态、稳定编号并补充可访问名称。 | 选中行/未选中行实际背景、选中无障碍名称及列表版本状态断言通过。 |
| W-03 | 保留原 980 逻辑像素响应断点；双栏改为 36% 列表、64% 编辑区，单栏仍等宽铺满；不新增空白最大宽度。 | QQuickWindow 在 900×650 单栏及 1366×768 双栏测得列比例符合合同。 |
| A-01 | 删除“自动化规则列表尚未连接”重复标题，保留清晰说明“没有读取规则服务，不能推断为空”等真实状态。 | 自动化服务不可用时仍显示具体状态说明，测试通过。 |
| F-01 | 工作流未连接且非 UNKNOWN 时隐藏与服务状态重复的一般提示；具体未接入说明仍显示。连接或 UNKNOWN 时一般状态提示可见。 | 未连接和连接两种状态可见性断言通过。 |
| F-02 | 保留工作流配置/版本层级、服务提示、UNKNOWN 锁定、审批和执行能力边界说明；无功能入口或权限变化。 | 既有草稿、取消、安全提示和页面回归通过。 |

### Model

保留六大导航、页面身份和所有对象入口；没有功能重组，也没有改动返回路由或安全守卫。

### Material

没有新建主题或修改公共组件。布局继续读取现有 Token。N-06 核对中，按钮、输入框、下拉框的标准/紧凑高度都直接绑定 `Palette.controlHeight`；现有测试现已在蓝天/星夜、标准/紧凑四种组合下测量四类控件的 `implicitHeight` 与实际 `height`，分别为 40/32 逻辑像素。未发现需要修改公共控件尺寸合同的缺陷。

### Lighting

减少重复标题和工作流/自动化的冗余状态层；工作空间行保留选中背景、身份信息及状态可读性。未改色彩、卡片表面、圆角或品牌资产。

### Rendering

完成 Qt offscreen 的 900×650、1366×768 程序布局检查和四种主题/密度的实际 QML 控件颜色与尺寸检查。该结果不是可见 Windows 窗口、DPI 或鼠标实机验收。

## N-05 / N-06 状态

- **N-05：程序性证据完成，Windows 原生复验待办。** 四向按钮在两个程序尺寸中等大，中心图形、水平/垂直轴线和网格居中；工作空间 1366×768 双栏实际宽度比例通过。Grok Bot 仍需以正式窗口截图核验视觉对齐、留白及宽屏效果，不能因 offscreen 通过将 N-05 标记为 PASS。
- **N-06：源码与程序性尺寸核对完成，Windows 原生复验待办。** 未发现 Token 漂移，因此未修改公共控件。四种主题/密度下按钮、输入框、下拉框实测高度为标准 40、紧凑 32；真实 Windows DPI 和原生测量仍待补证。

## 定向回归

运行环境：既有 Python 3.12.4、pytest 7.4.4、PySide6 6.8.3；EE01 安全入口；Qt offscreen。

| 范围 | verify | 最终执行 | 节点数 | 结果 |
|---|---|---|---:|---|
| `gui_closure04` | VERIFIED | PASS | 21 | 21 PASS，0 FAIL/ERROR/SKIP |
| `gui_closure02` | VERIFIED | PASS | 15 | 15 PASS，0 FAIL/ERROR/SKIP |
| `product_realuse10` | VERIFIED | PASS | 13 | 13 PASS，0 FAIL/ERROR/SKIP |

合计 49 PASS、0 FAIL、0 ERROR、0 SKIP。未运行完整 29 范围回归。

首轮 GUI-04 有明确 RED：19 PASS、2 FAIL。新增的居中反例测得网格相对卡片偏移 80 px（900 宽）和 296 px（1366 宽）；外观根因是布局项的 `AlignHCenter` 没有使网格在卡片内容区域居中。通过显式满宽容器居中原网格修复，最终 GUI-04 两个尺寸反例均通过。RED 与最终 GREEN 的原始日志及摘要已归档。

主题状态测试同时覆盖按钮文字对比、正常/悬停/按下/焦点/禁用渲染以及 Enter、Space 和 Tab。新增输入框、下拉框尺寸检查时，测试先暴露旧测试夹具只含按钮的 Tab 顺序假设；已将断言扩展为按钮→输入框→下拉框→按钮的实际焦点路径，未更改产品键盘合同。

## EE01 与证据

- 批准清单文件逐字节未变，SHA-256：`3e306f1ee43da05e596c4662dd1fef5c0404dcfd3cabd34602a95072ea9f8268`。
- 施工前基线清单和施工后清单中的范围名称、文件、节点数、批准/静态状态均相同；本轮没有增加、删除或改写任何批准节点。当前清单实测为 34 范围、1382 节点、29 个 approved 范围、380 个 approved 节点；该计数与冻结父提交的清单一致。
- 五个 `static_only`（`v2_full`、`knowledge`、`app_security`、`v1_safe`、`v09_safe`）均未运行或解锁。
- 仅更新四个实际修改 QML 文件和两份实际修改测试文件的 Pin，共 23 个既有 Pin 实例；`runner_sha256_canonical` 保持 `17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534`，只同步 `EXPECTED_CATALOG_SHA256`。
- RED：`ee01-20261201T000627729383Z`；最终 GREEN：GUI-04 `ee01-20261201T001721739247Z`、GUI-02 `ee01-20261201T002149417053Z`、效率工具 `ee01-20261201T002252225213Z`。
- 12 个原始采集日志、运行日志和摘要，以及对应 `SHA256SUMS.txt`，位于 [定向证据目录](final-batch05-ux-refinement-implement01-evidence/)。日志已核对未包含本机用户目录或绝对工作路径。

## 文件差异

- 正式页面：`HomePage.qml`、`WorkspaceCorePage.qml`、`AutomationPage.qml`、`WorkflowCenterPage.qml`。
- 既有测试：`test_gui_closure04.py`、`test_workspace_core_qml.py`（仅强化已有节点，无节点扩增）。
- EE01 源码身份：`v2/tools/test_scopes.json`、`v2/tools/test_runner.py`。
- 报告及定向原始证据目录。

未修改 `v2/app/qml/components/`、`Palette.qml`、V1 源码及产品服务。

## 待办与边界

- Grok Bot 需完成正式产品修改前后截图对照、真实 Windows 原生交互复验及 N-05/N-06 补证。
- 不调用 Computer Use；不声明可见 GUI 或 DPI 验收通过。
- FIX01、FIX02 既有合同保留；`D-UAT02-02` 继续 OPEN，`final_batch01` 插件问题继续 BLOCKED。
- V1/main 冻结；FILE-CORE03 仍 LOCKED；V03B 仍 UNRESOLVED；REM-005 仍 MITIGATED。
- 不推送、不合并、不发布、不启动 Batch06。最终体验裁决仍由总控和产品负责人作出。

## 回退

本提交直接以 `2069ab2e95db47e6fa903af1bac0855d92de4619` 为父；回退时可使用该提交恢复本轮文件内容。清单中的原批准节点未变。
