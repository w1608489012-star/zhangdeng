# FUNCTION-CLOSURE02 施工报告

## 施工身份与边界

- 仓库：`w1608489012-star/zhangdeng`
- 分支：`v2-function-closure02`
- 指定父 Commit：`87758d8281f12c0adeb1e5b838d515bf505c4009`
- 指定父 Tree：`f7b6ab38c7374141e52d63c732fab51d0310f693`
- 开工复核：GitHub 分支在复核时仍指向指定父 Commit；该 Commit 的 Tree 与指定值一致。
- 本批只做隔离工作流配置管理，不开放工作流执行、审批、调度、程序启动或文件操作；V1 未修改。
- 工作目录是无 `.git` 元数据的 GitHub 源码导出。Git 原生检出、`git status` 与 `git diff --check` 均为 **BLOCKED**；EE01 摘要如实记录该状态。代码将通过 GitHub Git Data API 写入指定独立分支，不将 API 交付冒称原生 Git 检出。

## 功能实现

新增显式互斥模式 `--dev-isolated-db --dev-workflow-lab`，通过现有隔离数据库资源所有者建立 `WorkflowCenterLabAdapter` 和窄 Bridge。普通模式不创建工作流服务，也不读取正式工作流配置。

适配器复用 V1 `WorkflowService` 的 `list_workflows()`、`get_workflow()`、`create_workflow()`、`update_workflow()`、`definition_versions()` 与 `delete_workflow()`，并沿用 V1 `validate_definition()`。只允许 `device_status`、`diagnostic_summary`、`execution_summary` 三种步骤；V1 对步骤结构、2–8 步、唯一稳定步骤 ID 与失败停止策略的校验仍是最终依据。只在全新隔离 SQLite 中登记并启用配置写入所需的 V1 `workflow.engine` 技能声明。

现有工作流中心页面现接入隔离列表、详情、编辑、步骤增删排序、预览、版本差异、明确确认及软删除确认。页面清楚标示审批、调度和运行未开放。保存预览和取消不写业务数据；令牌为短期、一次性且绑定对象及版本。保存后使用独立 `LocalStore` 与 `WorkflowService` 实例回读配置、版本、步骤、配置事件及运行计数。确认前读失败可以只读证明数据库事实未变后恢复；写入后结果不明时保持 UNKNOWN，禁止重放，只有独立只读事实确认后才能解除。

所有创建与更新结果须保持 `enabled=False`、`authorized_version=NULL`。测试回读 `workflow_runs` 与 `workspace_runs` 未增长，且无审批、任务执行或外部执行入口。

## RED → GREEN 证据

| 阶段 | 证据 | 实际结果 |
|---|---|---|
| RED | `ee01-20261122T115410864105Z-run.log` | 新增的12节点范围中6项失败，暴露草稿初始化、V1 校验反馈、确认前读失败恢复等实现缺口；原始失败已保留。 |
| 中间 RED | `ee01-20261122T115510943864Z-run.log`、`ee01-20261122T115652511697Z-run.log` | 继续发现读前失败恢复判定及资源关闭夹具问题；最后一轮仍有1项失败和1项 teardown error，未将其记作通过。 |
| GREEN 核验 | `ee01-20261122T120341921309Z-summary.json` | EE01 `verify function_closure02`：12节点 VERIFIED，退出码0，执行状态 NOT_RUN。 |
| GREEN | `ee01-20261122T120347590451Z-run.log`、`ee01-20261122T120347590451Z-summary.json` | EE01 `run function_closure02`：12 PASS、0 FAIL、0 ERROR、0 SKIP，退出码0。覆盖真实 V1 SQLite 创建、编辑版本冲突、软删除、回读、令牌取消/过期/重放、非法步骤拒绝、读写故障恢复及 offscreen QML 交互。 |

GREEN 前保留并修复失败根因，没有删除失败节点或减弱断言。工作流未知状态测试验证不会重复提交；独立回读前持续阻止新写入。QML 程序交互验证取消无配置写入，确认仅创建一次隔离配置，未触发任何运行记录。

## 回归与清单

运行环境为既有隔离 Python 3.12.4、pytest 7.4.4、PySide6 6.8.3；Qt 使用 offscreen，仅作为程序交互证据，不代表真实 Windows GUI 验收。

| EE01 范围 | 验证结果 | 执行证据 |
|---|---|---|
| `function_closure02` | 12/12 PASS | `ee01-20261122T120341921309Z-summary.json`、`ee01-20261122T120347590451Z-run.log` |
| `function_closure01` | 12/12 PASS | `ee01-20261122T120356531733Z-run.log`、对应 summary |
| `gui_closure04` | 13/13 PASS | `ee01-20261122T120208747291Z-summary.json`、`ee01-20261122T120214767518Z-run.log`；只调整既有测试的导入顺序和 Bridge 生命周期引用，保留原节点身份 |
| `efficiency_smoke` | 15/15 PASS | `ee01-20261122T120224761896Z-run.log`、对应 summary |
| `compileall` | PASS | 对本批 Python 适配器、Bridge、启动接线与专项测试执行 |
| UTF-8/尾随空白静态检查 | PASS | 对本批 Python、QML、测试及 EE01 清单逐文件检查 |

上述回归合计52个获准执行节点，均通过，未跳过。GUI-04 恢复期间的收集阻断和一次断言失败也保留在 `v2/tools/evidence/`（`115826267258Z`、`120059662099Z`）；随后通过原命名入口复验。

父清单含14个既有范围、共1,126个节点。本批仅增加12个精确 `function_closure02` 节点，当前共1,138个。对比父提交的远端清单与当前清单，既有14个范围逐项数量及节点序列指纹一致。五个 `static_only` 范围 `v2_full`、`knowledge`、`app_security`、`v1_safe`、`v09_safe` 仍为只读静态检查，未执行、未放宽。

## MMLR 与未完成项

- **Model — PASS（隔离程序验证）**：V1 服务是配置与版本事实来源；隔离数据库独立回读通过。运行状态保持未执行。
- **Material — PARTIAL**：沿用既有微光页面与组件，只接业务状态和确认，不进行视觉重设计；真实 Windows 外观未验。
- **Lighting — PASS（程序状态合同）**：明确区分草稿、禁用配置、版本冲突、失败、UNKNOWN、取消及未开放执行；没有将配置保存说成运行成功。
- **Rendering — NOT_RUN**：真实可见窗口、DPI、鼠标键盘及窗口尺寸未验；offscreen 结果不抵扣 GUI 验收。
- 原生 Git clone/fetch、工作树状态和原生 `git diff --check`：**BLOCKED**，因为源码导出目录不含 `.git`。最终源码完整性将通过远端 Commit/Tree 与 Blob 回读核验。
- 审批、调度、运行、外部程序、系统操作及真实用户数据仍未接入；无相应执行资格。

## 主要变更路径

- `v2/app/domain/workflow_center_lab.py`
- `v2/app/workflow_center_bridge.py`
- `v2/app/main.py`
- `v2/app/shell_bridge.py`
- `v2/app/qml/App.qml`
- `v2/app/qml/pages/WorkflowCenterPage.qml`
- `v2/app/tests/test_function_closure02.py`
- `v2/app/tests/test_gui_closure04.py`
- `v2/tools/test_runner.py`
- `v2/tools/tests/test_test_runner.py`
- `v2/tools/approved_nodes.json`
- `v2/tools/test_scopes.json`
- `v2/tools/evidence/` 中本报告列明的原始日志和摘要
- `v2/construction/FUNCTION_CLOSURE02_REPORT.md`

未修改 `src/`、V1 原有测试、正式数据库、真实文件或其他施工分支。

## 回退锚点与提交身份

回退锚点为指定父 Commit `87758d8281f12c0adeb1e5b838d515bf505c4009` / Tree `f7b6ab38c7374141e52d63c732fab51d0310f693`。本报告随本批代码和测试提交至 `v2-function-closure02`。最终 Commit 与 Tree 由 GitHub 远端提交对象核验，并在交付结果中报告；本地没有原生 Git 元数据，故不提供虚假的本地 HEAD 或工作树状态。

完成本批后停止；不启动 FUNCTION-CLOSURE03，不合并、不发布。
