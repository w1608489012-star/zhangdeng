# FUNCTION-CLOSURE03 工作流受控手动执行闭环报告

日期：2026-11-23（Asia/Taipei）  
仓库：`w1608489012-star/zhangdeng`  
目标分支：`v2-function-closure03`  
施工父 Commit：`a123f4157b1c0b048fdac70c9607e9397494df6d`  
施工父 Tree：`d2a2f1b69670bc71d2852d3e9889a520bde1774e`

## 结论

**程序功能验收：PASS（仅限隔离手动运行链和本批批准步骤）。** 真实 V1 工作流服务在临时隔离 SQLite 中执行了 2—8 步白名单内的本地工作流；三步运行完成后，由独立 `LocalStore` / `WorkflowService` 实例回读了运行、步骤、事件与摘要记录。运行历史和页面交互通过 EE01 的 offscreen 程序测试验证。

**Windows 可见 GUI：NOT_RUN。** 本批未获得启动可见窗口的授权。offscreen QML 结果仅是程序交互证据，不代表真实 Windows 窗口验收。

**原生 Git 检出/工作树核验：BLOCKED。** 当前来源目录没有 `.git` 元数据，不能执行原生 fetch、clone、`git status` 或 `git diff --check`，也不将 GitHub API 对象操作描述为原生 Git push。父提交与 Tree 及远端文件通过 GitHub API 核对；最终分支对象由 GitHub API 创建并回读。

## 功能实现

- 新增 `v2/app/domain/workflow_manual_run.py`：受限执行器继承 V1 `WorkflowRunner`，仅接受 `device_status`、`diagnostic_summary`、`execution_summary`，并通过拒绝所有外部操作的启动器硬阻断外部目标。运行快照及每个步骤派发前都会复核规范定义、工作流身份、授权版本和步骤身份；未批准步骤在派发前被取消或失败，不会被解释为完成。
- 扩展 `v2/app/domain/workflow_center_lab.py`：普通配置模式默认没有授权/运行入口；隔离手动运行需单独启用。授权、停用和运行预览均绑定工作流完整身份、版本、操作、时效和一次性令牌。运行需要第二次明确确认。重复/旧令牌、版本变化、停用或删除均被拒绝。写入后独立回读不确定时进入 UNKNOWN，阻止重试和关闭，直到只读复核。
- 新增 `v2/app/workflow_center_bridge.py`：异步调用受限 V1 运行器，向界面回报真实 SQLite 状态、取消结果和执行历史。
- `v2/app/main.py` 仅在 `--dev-isolated-db --dev-workflow-lab --dev-workflow-manual-run` 同时提供时开启手动许可；单独运行参数无效，且与其他独立实验模式互斥。`--dev-workflow-lab` 原有配置管理行为保持无手动许可。
- `v2/app/qml/pages/WorkflowCenterPage.qml` 区分配置保存、授权启用、运行预览/确认、运行状态、取消及只读历史。测试揭示运行中取消控件此前不可用；本批修复为仍可提交 V1 取消请求，并以新增精确回归测试锁定。
- `v2/app/qml/App.qml` 在活动或 UNKNOWN 状态拒绝关闭；可取消的运行须先通过 V1 取消和状态回读。

## 真实隔离 SQLite 事实

最终通过的 `test_real_v1_runner_completes_approved_steps_and_independent_sqlite_readback` 使用 V1 `WorkflowService.start_run()` / `run()` / `run_steps()` / `events()` 等真实服务接口和临时数据库。运行记录的 `source_kind=manual`、版本为 1、最终状态为 `completed`。独立数据库连接读回 3 条步骤记录：`device_status`、`diagnostic_summary`、`execution_summary`；每条状态均为 `completed`、核验状态为 `confirmed`，且结果非空。V1 事件包含 `run_created`、`run_claimed`、`run_completed`，至少两条 `step_completed`，以及一条 `local_activity_saved`；对应本地摘要活动恰为一条。该运行没有对应 `workspace_runs`，非工作流任务计数未变化。

另有两步白名单工作流通过运行/历史测试。预览与取消测试在操作前后比较数据库计数，确认不创建运行；重复令牌只创建一条运行。资源队列测试通过 V1 协调准入得到 `wait_priority`，显示为 `resource_blocked`，没有将排队说成完成，并用 V1 取消接口终止。持有中的 V1 文件锁仍被报告为活动，不被误判为完成；锁释放后 V1 恢复及取消路径按事实核验。

这些事实只代表受控隔离数据库中的三种步骤，不代表采集真实硬件、真实诊断、运行用户工作流或外部系统执行成功。

## RED → GREEN

| 证据 | 结果 | 说明 |
|---|---|---|
| `ee01-20261122T235801213056Z-run.log` 与摘要 | RED，18 failed，退出码 1 | 初始专项在功能补齐前暴露缺口；原始失败保留。 |
| `ee01-20261123T004635379752Z-run.log` 与摘要 | RED，18 passed / 1 failed，退出码 1 | 真实 V1 步骤运行期间，QML 取消按钮虽显示但被禁用；复现准确指向取消入口条件。 |
| `ee01-20261123T004731134559Z-run.log` 与摘要 | GREEN，19 passed，0 failed/error/skip，退出码 0 | 修复运行中取消入口，并新增测试；最终 `function_closure03` 通过。 |

全部中间失败和阻断日志仍保留在 `v2/tools/evidence/`；没有删除失败节点或弱化断言。早期一次 Core01 preflight 因源码 pin 过期而 BLOCKED，随后只更新受影响的 V2 源码哈希并重新验证，Core01/Core02 最终均通过。

## 测试与门禁

执行均通过 `v2/tools/test_runner.py` 的 EE01 命名入口，包含精确 `verify` 与 `run`。隔离运行环境记录为 Python 3.12.4、pytest 7.4.4、PySide6 6.8.3、Qt offscreen。

| 命名范围 | 节点 | 最终结果 | 运行耗时 |
|---|---:|---|---:|
| `function_closure03` | 19 | 19 PASS / 0 FAIL / 0 ERROR / 0 SKIP | 8.297 s |
| `function_closure01` | 12 | 12 PASS / 0 FAIL / 0 ERROR / 0 SKIP | 2.719 s |
| `function_closure02` | 17 | 17 PASS / 0 FAIL / 0 ERROR / 0 SKIP | 5.859 s |
| `efficiency_smoke` | 15 | 15 PASS / 0 FAIL / 0 ERROR / 0 SKIP | 0.922 s |
| **合计** | **63** | **63 PASS / 0 FAIL / 0 ERROR / 0 SKIP** | 各范围合计 17.797 s |

`function_closure03` 最终核验 ID 为 `20261123T004729652625Z`，运行 ID 为 `20261123T004731134559Z`。回归范围核验/运行 ID：Core01 `20261123T004757969420Z` / `20261123T004759641102Z`；Core02 `20261123T004803724378Z` / `20261123T004805267204Z`；效率烟测 `20261123T004812648535Z` / `20261123T004813990634Z`。完整 collection、run、summary 原始文件随提交保存。

未运行 `v2_full`、`knowledge`、`app_security`、`v1_safe`、`v09_safe` 五个 `static_only` 范围。也未运行工作流以外的全量测试集合。

`compileall`：7 个 Python 文件 PASS。变更源/配置文件 UTF-8、JSON 和行尾空白检查 PASS（12 个文件）；因没有 Git 元数据，原生 `git diff --check` 为 BLOCKED。审查期间 V1 `src/` 与原有测试未修改；EE01 的 1,143 个父节点数组与指定父提交远端清单逐项相同。本批只增加 `function_closure03` 19 个精确节点，总数 1,162；五个静态范围执行策略不变。最终清单 SHA-256：`b169634a4e3246a017aa970b4029f1cc2694daa119e2f8fa55bb66dfcefba201`；EE01 runner canonical SHA-256：`5631bb08cf88413e0abc2cc7a09b8642d28e5ece8fc96f2c347aaa238b7293bd`。

静态检查记录：`v2/tools/evidence/function-closure03-static-checks.log`。EE01 来源摘要和原始日志路径位于 `v2/tools/evidence/ee01-<run-id>-{collect,run,summary}.log/json`。日志扫描未发现提交的 `C:\Users\...` 或 `D:\codex\...` 绝对路径。

## MMLR 与状态

- **Model：PASS（程序性隔离范围）**——V1 工作流、任务、协调和 SQLite 事实作为业务来源；没有第二套运行引擎。外部启动器拒绝所有外部操作，白名单限定三种本地步骤。
- **Material：PARTIAL**——现有微光工作流页增加必要的授权、手动运行、取消、历史和状态反馈；未做整体视觉重设计。
- **Lighting：PASS（程序性状态合同）**——已区分已保存、已授权、排队/运行、完成、失败、取消、UNKNOWN 和资源阻断；不把未知或等待称为成功。
- **Rendering：NOT_RUN**——Windows 可见窗口、DPI、真实鼠标键盘及屏幕截图均未执行。offscreen 测试不能替代。

仍未开放自动调度、后台消费者、审批执行、文件操作、应用启动、工作空间启动或工作流其他步骤。V03B 仍为 `UNRESOLVED`；FILE-CORE03 仍为 `LOCKED`。

## 来源、修改范围与回退

精确父 Commit/Tree 已通过 GitHub API 核对。来源导出目录没有 `.git`；因此没有本地原生分支状态或原生 `git diff` 证据。V2 文件提交通过 GitHub API 基于父 Tree 创建，并在提交后核对 branch ref、commit、tree 和关键 blob。不得将其描述为原生 Git fetch/clone。

本批改动路径：

- `v2/app/domain/workflow_manual_run.py`（新增）
- `v2/app/domain/workflow_center_lab.py`
- `v2/app/workflow_center_bridge.py`
- `v2/app/main.py`
- `v2/app/shell_bridge.py`
- `v2/app/qml/pages/WorkflowCenterPage.qml`
- `v2/app/qml/App.qml`
- `v2/app/tests/test_function_closure03.py`（新增）
- `v2/tools/test_runner.py`
- `v2/tools/test_scopes.json`
- `v2/tools/approved_nodes.json`
- `v2/tools/evidence/`：本批原始 RED/GREEN、核验及静态检查证据
- `v2/construction/FUNCTION_CLOSURE03_REPORT.md`

回退锚点为父 Commit `a123f4157b1c0b048fdac70c9607e9397494df6d` / Tree `d2a2f1b69670bc71d2852d3e9889a520bde1774e`。若后续需要撤回，应通过新提交恢复该父树内容，不重写或强推分支历史。

最终远端 Commit 和 Tree 以分支 `v2-function-closure03` 提交后由 GitHub 回读的完整 SHA 为准，并在交付消息中给出。
