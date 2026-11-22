# GUI-CLOSURE02 施工报告

## 交付身份与范围

- 仓库：`w1608489012-star/zhangdeng`
- 分支：`v2-gui-closure02`
- 指定基线 Commit：`824598c8486631755eca07e873ff4df50076631c`
- 指定基线 Tree：`1106b811ee94832e686310d45af8ddab2cdcacbe`
- 本报告范围：工作空间、文件、设备、应用与窗口四组既有 GUI 收口；没有扩展领域服务或真实执行能力。
- 基线核验：施工前通过 GitHub 核对远端 Commit、Tree、父提交及页面/测试文件身份；新分支从指定 Commit 创建。导出的本地源码目录不含 `.git`，因此没有原生 Git 工作树，不能声称在原生 clone 中完成 `git diff --check` 或干净工作树核验。

## 已完成的界面收口

### 工作空间

- 编辑/保存/重新读取及启动前计划操作区改为可换行布局，窄窗口不再要求按钮横向挤在一行。
- 增加工作空间历史详情的“收起详情”入口，调用既有只读历史选择清理方法。
- 保持已保存版本、草稿、计划、取消核验和未知状态由现有业务对象提供；未更改保存、计划、权限或离页保护逻辑。

### 文件工具

- 搜索、取消与分页操作改用响应式网格：逻辑内容宽度达到 900 时四列，窄于此宽度时两列；分页状态单独呈现。
- 重命名规则编辑器改为响应式两列/单列布局；生成预览与取消使用可换行操作区。
- 保留只读搜索、临时预览和取消语义；没有确认或执行重命名的入口。
- 原有历史详情、任务事实、未知状态及“收起详情”行为保留。

### 设备

- 四个既有标签保持原标识和页面路由，等分标签宽度并允许两行标题。
- `DeviceLivePanel.qml` 与 `DeviceHealthPanel.qml` 的部分辅助文字从 9 调整到 10 个逻辑像素；趋势与自检面板和基线一致，本批未改。没有制造采样、健康结论或自检成功结果。

### 应用与窗口

- 合成应用登记、预览和恢复操作使用可换行操作区；模拟情境选择器宽度受页面宽度约束，状态说明单独换行。
- 固定窗口替身列表继续按不透明选择令牌识别当前对象；工作空间视图显示选中态，长窗口名、状态和摘要可换行。
- 不增加真实桌面枚举、窗口激活、程序启动、工作流执行或任务权限中心。

## 43 项稳定 UI 责任中的本批 15 项映射

| 稳定 ID | 责任与类型 | 当前页面/控件归属 | 本批状态与证据边界 |
|---:|---|---|---|
| #39 | 工作空间与剪贴板（页面/中心） | `WorkspaceCorePage.qml`；剪贴板子功能没有 V2 接入 | 工作空间编辑/保存操作区响应式收口；剪贴板仍未实现。工作空间程序回归通过；真实窗口未验。整体仍为部分实现。 |
| #43 | 工作空间启动预览（对话框/预览） | `WorkspaceCorePage.qml` 计划预览与历史详情 | 计划按钮可换行，历史详情可收起；计划仍只是隔离预览，不会启动。程序回归通过；可见验收未运行。 |
| #10 | 文件重命名预览（对话框/预览） | `FilesPage.qml` 规则编辑、预览和取消 | 规则与操作区响应式布局；仅允许既有临时预览/取消，不开放重命名。程序测试通过；真实窗口未验。 |
| #11 | 文件任务详情（对话框/详情） | `FilesPage.qml` 任务历史列表与详情 | 保留既有只读详情、计数、核验状态及收起入口；本批未改变核验状态机。详情跨条件/切页的真实窗口检查未运行。 |
| #12 | 文件工具（页面） | `FilesPage.qml` 授权范围、条件、结果和分页 | 搜索操作改为响应式网格，授权范围及模式说明保留；隔离 QML 搜索和程序尺寸用例通过。真实目录不可用且未接入。 |
| #7 | 设备档案中心（页面） | `DevicePage.qml` / `DeviceLivePanel.qml` | 四标签统一标题布局、辅助文字可读性提高；档案事实和新鲜度服务未修改。真实设备页未验。 |
| #8 | 历史趋势分析（页面） | `DevicePage.qml` / `DeviceTrendsPanel.qml` | 标签标题换行；趋势面板代码与基线一致，未改时间轴或缺测逻辑。既有 offscreen 回归不构成窗口验收；真实窗口未验。 |
| #9 | 本地诊断（页面） | `DevicePage.qml` / `DeviceSelfCheckPanel.qml` | 标签标题换行；自检面板代码与基线一致，本批未运行真实诊断或导出。真实窗口未验。 |
| #13 | 健康问题确认（对话框） | `DeviceHealthPanel.qml` | 保留确认与取消原路径，辅助说明可读性提高；没有把确认说成故障修复。对话框本批未做真实窗口操作。 |
| #14 | 故障与健康记录（页面） | `DeviceHealthPanel.qml` | 记录/问题状态与现有来源反馈保持；只调整辅助字号，没有改变记录业务。真实页面和焦点顺序未验。 |
| #26 | 运行窗口与快速切换（页面） | `WindowSwitchPage.qml` 合成窗口列表 | 固定替身长标题/状态换行、操作区可换行；offscreen 点击与布局程序用例通过。真实 Windows 窗口切换未执行。 |
| #27 | 运行窗口/工作空间标签（标签） | `WindowSwitchPage.qml` 工作空间视图 | 当前选择按完整替身令牌高亮，摘要换行；不代表实际窗口状态。真实 GUI 未验。 |
| #32 | 技能、应用与任务（页面/中心） | `AppsPage.qml` 和 `WindowSwitchPage.qml` 的现有受限模块 | 本批仅收口已有应用与窗口实验入口，不构成通用技能/应用/任务中心；该责任仍部分实现。 |
| #33 | 应用登记标签（标签） | `AppsPage.qml` 应用登记/预览区 | 操作区与选中候选状态更清晰；登记、授权、执行资格仍由现有隔离状态分别表达。没有真实应用启动。 |
| #35 | 任务与权限记录标签（标签） | 各模块现有局部状态和历史；无统一中心 | 本批不增加统一任务/权限历史；应用及窗口仍是受限隔离实验。整体责任仍部分实现。 |

**覆盖结论：** 15 个责任均已逐项映射到既有页面或明确记录为未实现子域；功能入口和视觉状态不等同于完整业务能力。其他 28 个稳定 UI ID 未由本批改动或重新验收。

## RED→GREEN 与回归

### 新范围初始 RED

新 `gui_closure02` 范围先运行 7 项定向合同检查，初始结果为 3 PASS / 4 FAIL。原始日志：

- `v2/tools/evidence/ee01-20261122T031809805530Z-run.log`
- `v2/tools/evidence/ee01-20261122T031809805530Z-summary.json`

其中三个失败对应实际 UI 缺口：设备标签未换行、应用操作区未使用已审查的响应式结构、运行工作空间行未绑定选中态/长内容布局。工作空间失败是新测试对现有已保存版本文案作了错误的逐字预期；已修正测试合同，不计作产品缺陷。该 RED 日志原样保留。

证据边界：工作空间与文件操作区的初始布局编辑先于对应静态合同检查成形，因此本批没有它们“修复前”的 RED 运行证据；后续程序回归验证其最终布局。仅设备、应用和运行窗口三项具备上述真实缺口的 RED→GREEN 证据，不将其他模块补写成 RED。

新增范围时，EE01 的范围回归用例发现其固定审批状态集合尚未包含新授权范围（`gui_closure02`），出现 skill_core01 18 PASS/1 FAIL/1 SKIP、skill_core02 20 PASS/1 FAIL。修正仅将新范围加入批准范围的状态断言；原有五个 `static_only` 范围仍拒绝执行，旧节点白名单和断言均保留。相应失败日志与本轮 GREEN 日志一并保存。

该范围清单回归的原始失败运行 ID 为 `20261122T032326938331Z`（Core01）和 `20261122T032326957673Z`（Core02）；修复后对应全量范围均重新核验并通过。

### 最终批准范围结果

均通过 `v2/tools/test_runner.py verify <scope>` 核验后，再由同一 EE01 入口运行。运行环境：隔离 Python 3.12.4、pytest 7.4.4、PySide6 6.8.3，Qt offscreen；所有运行均非真实可见窗口。

| 范围 | 节点 | 结果 | 运行 ID |
|---|---:|---|---|
| `gui_closure02` | 15 | 15 PASS | `20261122T033020819030Z` |
| `gui_closure01` | 12 | 12 PASS | `20261122T033108966191Z` |
| `skill_core01` | 20 | 19 PASS / 1 SKIP | `20261122T033113474560Z` |
| `skill_core02` | 21 | 21 PASS | `20261122T033126799899Z` |
| `skill_visible_fix01` | 6 | 6 PASS | `20261122T033138355554Z` |
| `efficiency_smoke` | 15 | 15 PASS | `20261122T033145986073Z` |
| **合计** | **89** | **88 PASS / 1 SKIP / 0 FAIL / 0 ERROR** | — |

唯一 SKIP 是既有 Windows 账号无法创建测试符号链接；该节点未改写、未移除。五个 `static_only` 范围（`app_security`、`knowledge`、`v09_safe`、`v1_safe`、`v2_full`）只保留静态状态，没有执行。

`gui_closure02` 的 15 项包括 7 个本批界面合同测试、工作空间隔离保存回归、文件搜索/预览取消回归、设备趋势路由回归、应用离页保护回归、窗口替身选择与两个尺寸程序性几何用例。文件操作夹具为合成 FILE-LAB 数据；预览测试只预览并取消，没有执行重命名。窗口尺寸用例只设置 Qt 逻辑尺寸，不代表实际 Windows 屏幕渲染、DPI 或真实按键测试。

清单保护核对：与父 Commit 对照，原 `approved_nodes.json` 中 10 个既有范围共 1,076 个节点全部逐项保留；新增 `gui_closure02` 的 15 个节点。五个 `static_only` 范围的节点数及集合未变化。GitHub compare 显示总计 38 个实际变更路径；JSON 文本行格式差异没有删除旧批准节点。

最终原始运行日志及摘要分别保存在同 run ID 的 `v2/tools/evidence/ee01-<run-id>-run.log` 与 `...-summary.json`。`verify` 的节点清单、源码哈希及安全插件哈希记录在 `ee01-<verify-run-id>-summary.json`。`gui_closure02` 最终 verify/run ID 分别为 `20261122T033014673775Z` 和 `20261122T033020819030Z`。本报告引用的回归日志和摘要与提交源码相同。

编译与静态检查：

- `compileall`：对新增/修改的 Python 工具和测试模块执行，退出码 0。
- 本地空白检查：对本批修改路径扫描行尾空格、Tab 与 NUL，PASS。
- 原生 `git diff --check` 与 Git 工作树状态：BLOCKED；导出工作目录没有 `.git`。本地等效空白扫描不是原生命令的替代声明。
- EE01 原生 Git 检出身份状态：BLOCKED；其 JSON 摘要准确记为源码导出目录无 `.git` 元数据。

## 本批变更路径与 SHA-256

以下 SHA-256 是交付前实际工作文件的内容摘要，不是 Git blob SHA：

| 路径 | SHA-256 |
|---|---|
| `v2/app/qml/pages/WorkspaceCorePage.qml` | `1e9bad9ba7b6cf8dbdb983a0bf5f2343065dac88ded3d0857cb9efef94fadede` |
| `v2/app/qml/pages/FilesPage.qml` | `eb1d4d720404a9370b03cca9790b6f806951b91b93f660e2113a497a1e6ccc8a` |
| `v2/app/qml/pages/DevicePage.qml` | `6a1c2c70d7a7d59defcef6108ee6c9409be0c9ec1601738cb8ebf530003447aa` |
| `v2/app/qml/pages/DeviceLivePanel.qml` | `fc94073196a39db335c6b0df407ac8cec4542c698e6d19ab7a9e477e3723c620` |
| `v2/app/qml/pages/DeviceHealthPanel.qml` | `eda69d7166d50b25293ad09d47eb3f9837da54e3365737d2bd8b8f2f88d4adcd` |
| `v2/app/qml/pages/AppsPage.qml` | `db1895cdb505948615888b0a3adf9d434cf0b491840ac8d6f485421c7cc97779` |
| `v2/app/qml/pages/WindowSwitchPage.qml` | `795ddb7df661c21a86f6a6ca829885b21835f36c9eb329f302469a75501ee517` |
| `v2/app/tests/test_gui_closure02.py` | `7c807772dd62e1cea5f387be7861aef08bf028d261b3957566eb9b12010ead35` |
| `v2/app/tests/test_file_search_qml.py` | `88ab04890acb9c49ee1025c8b47f8121d37f511b9dd94decf9ba3ea49faed9ee` |
| `v2/tools/test_runner.py` | `5adb5bf3e61637c820a74a4003e673953e842a1a367df6c96222e928ca434f05` |
| `v2/tools/tests/test_test_runner.py` | `c1639f495b0ebe458433ac207d110693aa3000192b15f03f4db8f50357e39978` |
| `v2/tools/test_scopes.json` | `ed983c351f1e65ca0f8a5fa7bd661b81e1b2bc12dbb541fca7f4b26987546922` |
| `v2/tools/approved_nodes.json` | `d10b5d6c6223ee79a65777589505a4943ae7c870f34068f2c056a0cbf3e57cc3` |
| `v2/construction/GUI_CLOSURE02_REPORT.md` | 由最终提交中的文件 blob 确认 |
| `v2/tools/evidence/` | 仅提交本报告引用的 RED、临时范围回归失败及最终 verify/run 原始证据；不包含未审查的任意本机文件 |

## MMLR 与验收状态

- **Model — PARTIAL/PASS（本批 GUI 范围）：** 保持现有领域对象、身份令牌、隔离 SQLite、权限与 UNKNOWN 守卫；没有更改服务合同。底层功能缺口仍按 43 项台账存在。
- **Material — PARTIAL：** 复用微光主题和既有组件，改善操作分组、换行、字号及长文本。缺少真实 Windows 截图，视觉一致性尚未完成目视验收。
- **Lighting — PARTIAL：** 保留草稿/已保存、预览/启动、授权/执行、未知/失败等既有区别，调整状态文字的排布与可达性；真实窗口的视觉主次与对比度本轮未验。
- **Rendering — NOT_RUN/BLOCKED：** 本批获准范围禁止再次调用桌面控制。程序性 offscreen 用例通过不等同于 Windows 可见窗口验收。

真实窗口与交互：

- Windows 900×650：NOT_RUN。
- Windows 1366×768：NOT_RUN。
- 实际显示器工作区、DPI、鼠标、Tab/Shift+Tab、Enter/Space/Esc：NOT_RUN。
- 实际弹窗定位、裁切、键盘焦点与屏幕阅读：NOT_RUN。
- 截图：本批没有真实窗口截图；没有用 offscreen 图像替代。

不属于本批或仍未闭合的底层责任：剪贴板工具、文件真实重命名、设备真实运行窗口验收、真实 Windows 窗口扫描/激活、通用任务与权限中心、应用真实启动及工作流执行。V03B 仍为 `UNRESOLVED`，FILE-CORE03 仍为 `LOCKED`，V1 保持未改。

## 回退与最终提交身份

所有代码变更限定在本报告列出的 V2 QML、测试、安全测试清单及本报告/证据文件中。回退依据为指定父 Commit `824598c8486631755eca07e873ff4df50076631c`；在 GUI-02 分支撤销本批提交即可回到该基线，不应改写或强推其他分支。

首个代码与证据提交：`a2cca3c887646c38bcc336a5c687f7809239c5f9`（Tree `bfecbc2368abff861a6e22fe36cc079101d87b0f`）。最终报告修订提交的 Commit/Tree 以远端分支 HEAD 元数据为准；报告本身不内嵌其所在 Commit/Tree SHA，避免自引用哈希。本轮交付消息同时报告核验后的最终完整 SHA。
