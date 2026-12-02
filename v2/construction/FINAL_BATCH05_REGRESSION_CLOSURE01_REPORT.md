# FINAL-BATCH05-REGRESSION-CLOSURE01
## 定向回归缺陷定位与 L3 变更影响分析

日期：2026-12-02（Asia/Taipei）

## 裁决状态

**整体状态：NO-GO；29 范围全量回归 NOT_RUN。**

- 已复核原九个定向范围的全部 16 个 FAIL、2 个 ERROR 及相关清理警告，并建立逐项账本。
- DEF-REG-01 根因已确认。一个最小修复候选已在本地提交，但因该改动涉及共享数据库连接与事务安全，按 L3 管理；候选尚未获得独立安全审查及 EE01 精确源码 Pin 批准，未运行修改后测试，不能宣称修复通过。
- 本报告先交付变更影响分析和高风险方案评审材料。后续实现、Pin 同步和回归等待 Antigravity 与总控裁决。
- 其他 14 个 FAIL 涉及两类待施工责任、运行器/锁环境异常及一项测试装配缺陷；本轮未修改这些路径。

## 工程身份与变更

| 项目 | 身份 |
|---|---|
| 分支 | `v2-final-batch05` |
| 回归开工 HEAD | `4a1f2638a317c4b7f27cba24556b7bc8f6956508` |
| 回归开工 Tree | `2730fd6d79bb0818aacaf2f017fb8a8d5303c3ed` |
| DEF-REG-01 候选提交 | `d060eb26f3d7c76c8721fd7a6cb725ae705b2888` |
| 候选 Tree | `fa4f755a5ebba1ff066b1062c725646b5a7b5428` |
| 候选 Parent | `4a1f2638a317c4b7f27cba24556b7bc8f6956508` |
| 实际产品源码改动 | 仅 `v2/app/domain/workflow_center_lab.py` |
| 修改前 SHA-256 / EE01 Pin | `93a5ffdce5881e9c6d434188902e5d8306eb5b1c0d29d7d69c610746b62634f8` |
| 候选 SHA-256 | `9297d2dfbe5ac18b84e25fdbed9dde46325643da709e3bd5db981b5be68caf17` |
| `v2/app/main.py` SHA-256 | `7c6fc102660cf234be34432bd055e080b0975c0afd2c427026f498b7bea14289`（未变化） |
| 当前安全插件 SHA-256 | `433d47efef0cc615bd3883081acd063d6228f250e98859165ee5888684d6043d`（未改） |

候选代码已经提交，是便于审阅和回退的**未验收施工候选**，不是合格集成基线。此前 268 项未跟踪 EE01 及验收归档保持原样；本轮只新增本报告和 `v2/verification/FINAL_BATCH05_REGRESSION_CLOSURE01/` 下的差异、矩阵及身份材料。未改 V1、`main.py`、测试、`test_scopes.json`、`approved_nodes.json`、安全插件或 runner。

## L3 变更影响分析：DEF-REG-01

### 业务与安全合同

| 操作 | V1 `WorkflowService` 合同 | V2 旧会话保护合同 | 数据事实及潜在交互 |
|---|---|---|---|
| 创建 | 在 V1 事务内校验技能状态，写入版本 1、默认禁用定义和配置事件 | 只允许确认有效的一次性创建预览 | `workflows`、`workflow_versions`、`workflow_config_events` 应原子一致 |
| 修改 | `update_workflow()` 在 `BEGIN IMMEDIATE` 内按期望版本核验，并在同一事务内写新版本、清除启用/授权、使旧运行失效并记审计 | `prepare_save` 和 `confirm_intent` 均重读事实；旧编辑不得覆盖改版、启用或授权后的目标 | V1 的合法生命周期转换会更新 `version/name/description`，即使旧行仍为 enabled/authorized |
| 软删除 | `delete_workflow()` 在同一事务内按版本核验，撤销启用与授权、写删除时间、使相关运行失效、保留历史并记事件 | 旧删除预览不得覆盖已经变化或受保护的对象 | V1 合法删除会更新 `deleted_at_utc`，同一条 UPDATE 还会清除 enabled/authorized |
| 启停/授权 | `set_workflow_enabled()` 在 V1 事务里核验期望版本和显式确认；启用依赖技能状态，停用使相关运行失效 | V2 令牌绑定身份/版本/操作前事实；版本或授权变化须失效 | 更新 enabled/authorized，不应被配置编辑护栏误拦 |
| 手动运行与预览 | `start_run()` 在 V1 事务中复核技能、启用状态、`authorized_version` 和固定版本；运行预览变更时必须失效 | 授权不等于运行，运行需再次确认；旧预览不可复用 | `workflow_runs`、步骤及协调记录由 V1 实际服务维护；不允许模拟写入 |

### 连接使用方与影响面

正常装配中，`WorkspaceCoreBridge.tasks.store` 是共享 `LocalStore`。`WorkflowCenterLabAdapter` 将它作为 `self.store` 和 `self._service` 的存储；应用装配把同一 `workspace_core.tasks.store` 传给自动化规则/日程、文件及目录、应用、工作空间、历史和其他持久化适配器。`ScenarioInsightLabAdapter` 也以该 store 构造 `WorkflowService`。工作流 Bridge 直接读取工作流、运行、事件和审批事实。V1 `WorkflowService` 由配置管理、手动运行和自动化来源联动共用。

工作流写入还会触发 V1 的版本、配置事件、运行失效及协调队列数据库触发器。`WorkflowService.update_workflow()` 和 `delete_workflow()` 均使用 V1 `_immediate()`；该上下文通过同一连接执行 `BEGIN IMMEDIATE`、查询/校验、多个表写入，最后提交，异常时回滚。不能仅按 `workflows` 单表评估。

SQLite 官方合同说明：数据库连接间同一时刻只有一个写事务，`BEGIN IMMEDIATE` 在事务开始时取得写入权；不同连接事务相互隔离，但同一连接上的操作彼此不隔离，连接内查询能看到未提交修改。因而共享连接上的 TEMP trigger 与本地 Python 状态不仅影响触发器一条语句，还耦合该连接上的所有写入调用时序。隔离配置写连接可缩小影响面，但必须继续使用 V1 `WorkflowService` 事务和版本合同，并验证并发与生命周期。

### 已确认根因

原适配器在共享 `LocalStore.connection` 安装连接级 TEMP trigger。trigger 在 `OLD.enabled != 0` 或 `OLD.authorized_version IS NOT NULL` 时，拒绝更新 `name/description/version/deleted_at_utc`。V1 合法的 `update_workflow()` 会原子地改版并撤权；`delete_workflow()` 会原子地软删除并撤权。SQLite `BEFORE UPDATE` 看到的仍是旧行状态，所以两个合法 V1 操作均被 `v2_workflow_edit_protected` 拒绝。原始 `function_closure03` 日志在两个既有测试中分别显示 V1 `workflow.py:252` 与 `:323` 的 `sqlite3.IntegrityError`。这是确认的产品合同回归，与清单或测试断言无关。

### 当前本地候选与风险判断

`d060eb2` 保留同一 trigger，但通过连接级 UDF 及短生命周期的 `_v2_configuration_edit_scope()`，仅在 V2 调用 V1 `update_workflow/delete_workflow` 时激活保护，并在 `finally` 复位；异常仍由 V1 事务回滚。候选没有改 V1 代码，且作用域外的 V1 生命周期调用不再触发该保护。

此候选仅用于独立审阅，**不建议未经审查直接作为最终方案**：trigger/UDF 仍安装在共享连接；V2 调用窗口内，同连接重入或其他意外更新仍会受到该保护；同连接本来没有 SQLite 隔离保证。后续优先评估为 V2 配置写入建立专用连接/`LocalStore`，仅在该连接上安装受限 TEMP guard，并仍通过 V1 `WorkflowService.update_workflow()`/`delete_workflow()` 执行；其他 V1 服务继续使用原共享连接。验证重点是 V1 的技能状态读取、事务回滚、`notify_scenario_target_state_changed()`、所有相关数据库触发器、连接创建/关闭顺序以及 SQLite 跨连接写序列化。该方案为审查建议，尚未实施或获批。

### 双向合同与交易审查矩阵

| 合同场景 | 必须证明的数据库结果 | 当前候选状态 |
|---|---|---|
| V2 准备保存前发生启用/授权 | 拒绝；工作流版本、定义、事件及运行事实不变；草稿保留 | 待 EE01 批准后执行 |
| V2 保存预览签发后发生启用/授权 | 确认时拒绝；令牌不落地；草稿保留 | 待 EE01 批准后执行 |
| 版本不变但授权状态变化 | 拒绝；不能只比较版本 | 待 EE01 批准后执行 |
| V2 实际提交窗口发生状态竞争 | 事务内最新事实决定结果；不能由旧读快照授权 | 待 EE01 批准后执行；候选采用连接 guard，尚无 GREEN 证据 |
| V1 对已启用/已授权规则执行合法更新 | 版本递增；旧授权失效；配置、事件、运行失效事实一致 | 当前候选预期恢复；未运行 |
| V1 对已启用/已授权规则执行合法软删除 | 删除、撤权及运行失效原子一致；历史保留 | 当前候选预期恢复；未运行 |
| 写事务失败 | V1 `_immediate()` 回滚；无半条版本/事件/失效记录；草稿仍在 | 候选未运行故障注入 |
| 临时 guard 生命周期 | 结束、拒绝或异常后复位；后续合法操作不受遗留 guard 影响 | 代码有 `finally` 复位；未运行顺序反例 |
| 工作流改版后手动运行预览 | 运行请求被拒；不产生新 run | 原批准测试存在，当前候选未运行 |

### 影响级别和后续门禁

本改动触及 SQLite 写入保护、多个服务共享连接、权限状态与事务内事件，按总控补充规范定为 **L3**。对 `workflow_center_lab.py` 的候选哈希变更直接影响 EE01 中以下四个 approved 范围的 source pin：

| 范围 | 现有批准节点数 | 原精确 Pin | 候选精确 SHA-256 |
|---|---:|---|---|
| `function_closure02` | 17 | `93a5ffdce5881e9c6d434188902e5d8306eb5b1c0d29d7d69c610746b62634f8` | `9297d2dfbe5ac18b84e25fdbed9dde46325643da709e3bd5db981b5be68caf17` |
| `function_closure03` | 20 | 同上 | 同上 |
| `product_realuse12` | 11 | 同上 | 同上 |
| `product_realuse13` | 23 | 同上 | 同上 |

`gui_closure04` 是双向状态竞争的额外关联测试责任；后续九范围复验计划还包括其余已指定范围。不得自行改 `test_scopes.json`、`test_runner.py` 或源 Pin。先由独立安全审查批准最终源码，再按 EE01 合同精确同步 Pin，逐范围先 `verify` 后 `run`。仅当九个批准范围都满足合同，才可启动29范围全量回归。五个 `static_only` 一直锁定且不运行。

## 16 FAIL / 2 ERROR 逐项因果账本

详细节点、日志事件及原始证据 SHA 另见 `v2/verification/FINAL_BATCH05_REGRESSION_CLOSURE01/FAILURE_RESPONSIBILITY_MATRIX.csv` 与 `INPUT_EVIDENCE_SHA256.json`。原始日志位于 `v2/verification/FINAL_BATCH05_SECURITY_PIN_UPDATE01/`，本轮不复制、覆盖或清理。

| # | 范围 / 节点 | 证据所见与因果分组 | 裁定 |
|---:|---|---|---|
| 1 | FC03 `test_real_v1_runner_completes_approved_steps_and_independent_sqlite_readback` | runner 保持 queued；协调行 `latest_decision=lifecycle_sync`、无 `wait_reason`，预期 completed。该节点日志没有单独给出 lock traceback；与运行/锁异常簇相符但因果未证实 | 可能级联；待受控原样复验 |
| 2 | FC03 `test_run_preview_fails_closed_after_workflow_version_changes` | 测试调用 V1 `update_workflow()` 时抛 `v2_workflow_edit_protected`，trace 指向 `workflow.py:252` | DEF-REG-01，确认产品回归 |
| 3 | FC03 `test_disabling_or_deleting_workflow_after_preview_blocks_manual_run` | 测试停用后再次启用，再调用 V1 `delete_workflow()` 时抛 `v2_workflow_edit_protected`，trace 指向 `workflow.py:323` | DEF-REG-01，确认产品回归 |
| 4 | FC03 `test_unapproved_snapshot_step_is_cancelled_before_v1_dispatch` | run 保持 queued，未达到 expected `cancelled/failed`；该失败日志未直接记录本节点的 OS lock 异常 | 可能运行器/claim 级联；原因未最终证实 |
| 5 | FC03 `test_runner_detects_unapproved_step_inserted_between_steps` | run 仍 queued，步骤仍 pending，预期 runner 完成边界核验；无该节点专属 OS traceback | 可能运行器/claim 级联；原因未最终证实 |
| 6 | FC03 `test_live_worker_lock_identity_remains_active_and_is_never_reported_as_completed` | `WorkerFileLock.acquire()` 在 `worker_lock.py:91` 打开锁文件时得到 `FileNotFoundError`；日志路径已脱敏 | 环境/锁路径故障，直接证据；OS 根因未定 |
| 7 | FC03 `test_coordination_admission_wait_is_visible_and_does_not_finish_the_run` | 实际显示 waiting，期望 resource_blocked；队列事实仍为 lifecycle_sync 且无 wait reason。fixture teardown `prepare_close()` 返回 false | 主断言可能被前序 claim/执行未达准入级联；teardown ERROR 是该失败节点的清理后果 |
| 8 | FC03 `test_history_selection_is_read_only_and_returns_v1_step_event_facts` | V1 run 仍 queued，期望 completed；日志未给此节点独立 lock traceback | 可能运行器/claim 级联；原因未最终证实 |
| 9 | FC03 `test_qml_exposes_separate_authorize_run_and_read_only_history_actions` | 授权后运行确认弹窗仍不可见；适配器刷新时已清除启用/授权工作流选择，页面缺少 selected detail | 独立产品缺陷；本轮未授权修复 |
| 10 | FC03 `test_qml_run_confirmation_uses_one_v1_run_and_history_detail` | 授权后 `workflowExecutionConfirmation.visible` 为 false；与 #9 同一选中态/编辑锁定行为 | 同一产品缺陷级联；未授权修复 |
| 11 | FC03 `test_qml_cancel_button_is_available_while_v1_step_is_running` | 无法到达 held step；运行确认入口不可见，与 #9/#10 的选中态丢失路径一致 | 同一产品缺陷级联；未授权修复 |
| 12 | REALUSE12 `test_approved_workspace_flow_uses_v1_launcher_and_independent_sqlite_facts` | 授权后工作流确认弹窗不可见；与 FC03 授权后选中态丢失一致 | 同一产品缺陷级联；未授权修复 |
| 13 | REALUSE13 `test_automation_workspace_approval_rejection_cancels_only_its_preview` | 受控执行记录 `claim_next / FileNotFoundError / mkdir:1311 / queued`；关闭时仍有待准入手动运行 | 执行/锁临时路径异常直接可见；排队与关闭断言为级联 |
| 14 | REALUSE13 `test_automation_workspace_approval_expiry_cancels_unstarted_child_plan` | 同 #13，`claim_next` 的 `mkdir:1311` FileNotFoundError，run queued | 同一运行/锁故障簇；OS 原因未定 |
| 15 | REALUSE13 `test_automation_workspace_approval_workflow_version_change_invalidates_old_decision` | 同 #13，`claim_next` 的 `mkdir:1311` FileNotFoundError，run queued | 同一运行/锁故障簇；OS 原因未定 |
| 16 | REALUSE14 `test_scenario_editor_saves_multiple_fixed_conditions_and_restores_them` | 测试在复用同一 Bridge 前已调用 shutdown；`enabled` 变 false，QML 按合同禁用“添加条件”，测试仍断言 enabled | 测试 fixture/装配错误，不是已证实产品缺陷 |
| E-1 | FC03 teardown: `test_coordination_admission_wait_is_visible_and_does_not_finish_the_run` | 与 #7 是同一 pytest 节点；queued/未知运行导致 close precondition 不满足 | ERROR 与 FAIL 重叠，不另计独立节点 |
| E-2 | REALUSE12 teardown: `test_approved_workspace_workflow_completes_through_v1_and_reads_process_facts[smoke]` | 另一 parametrized 节点的清理阶段 `shutil.rmtree` 报 WinError 5 `PermissionError`；目标路径已脱敏，无法确认持有者/具体文件 | 独立清理 ERROR；根因未定位 |

计数核对：16 FAIL + 2 ERROR = 18 个失败/错误事件，涉及 **17 个唯一 pytest 节点**。FC03 的 1 个 teardown ERROR 与 FAIL 节点重叠；REALUSE12 的 teardown ERROR 来自不同 `[smoke]` 节点。FC03 另有一条临时文件 WinError 32 unraisable cleanup warning，不计入 FAIL/ERROR，仍记资源清理观察项。

运行汇总：九个已运行范围 135 个批准节点，119 PASS、16 FAIL、2 ERROR、0 SKIP。逐范围状态及旧日志见原 `EE01_RUN_LEDGER.json`；29 范围全量 verify/run 仍 NOT_RUN。所有结果均来自原始获准运行，未改断言。

## 非 DEF-REG-01 失败：范围外建议

1. **工作流授权后选中态消失（FC03 三项 + REALUSE12 一项）**：刷新逻辑把已启用/已授权对象作为不可编辑对象时，也清空了用于运行/停用操作的对象选择。建议保留稳定对象身份供只读详情、停用及受控运行预览使用，并单独关闭编辑入口；保持草稿与审批门禁。未修改源码，等待另行施工授权。
2. **WorkerFileLock/claim_next 异常簇（FC03 与 REALUSE13）**：直接锁测试可见 `FileNotFoundError`，REALUSE13 安全摘要可见 `mkdir:1311`；执行环境为 Python 3.12.4 / pytest 7.4.4 / PySide6 6.8.3、Qt offscreen。部分链路只记录类别和位置，原始绝对路径被脱敏；不得据此断言是产品锁逻辑或单一 OS 故障。建议获准后在相同环境作有限原样复验，并记录路径创建/开锁两个阶段及身份，不改变沙箱或系统权限。
3. **REALUSE14 情境编辑测试装配**：测试 shutdown 后复用同一 Bridge；建议测试 fixture 使用活跃的合成 Bridge 与服务，或把“关闭服务后拒绝编辑”作为独立状态测试。没有测试改动授权，故不修改。
4. **REALUSE12 `[smoke]` 清理**：WinError 5 的目标路径经过脱敏，无法确认残留进程/文件句柄。保留隔离目录与原证据，不重复删除、不强杀进程；需在可识别隔离目标的环境复验。

## 验证门禁与可复验计划

本轮仅做了 `git diff --check` 和 Python AST 语法解析；二者通过。没有在未获 Pin 批准的候选源码上运行 EE01 测试，没有做 29 范围回归。下一次测试必须由总控/独立审查先确认最终源码差异，再批准候选 source pin。当前候选新哈希 `9297…caf17` 与清单 Pin `93a5…634f8` 不同，EE01 `verify` 应先显示身份不符；不得先跑后补 Pin。

批准后按实际受影响合同执行：

1. `gui_closure04`：V2 准备前、确认前、提交竞争；enabled/auth/version 改变时拒绝，SQLite 原事实和草稿完整。
2. `function_closure02`：创建、更新、软删除及独立回读；V1 合法更新/删除。
3. `function_closure03`：版本变化后的运行预览失效；V1 禁用/删除后旧运行确认阻断；现有 12 项越权调用拒绝继续成立。
4. `product_realuse12`、`product_realuse13`：跨来源工作流版本/授权、审批和 UNKNOWN 合同不回归。
5. 原九范围计划中的 `final_batch01`、`product_realuse09`、`product_realuse10`、`product_realuse14`：依原批准门禁 verify/run，不省略，但无新增业务源码触及的范围按 EE01 原合同处理。
6. 每个 scope 先 verify 再 run。只有九范围完整通过（合法 SKIP 单独说明）后，方可申请29范围完整 verify/run；五个 `static_only` 不运行。

每轮重点核对 SQLite：`workflows`、`workflow_versions`、`workflow_config_events`、`workflow_runs`、`workflow_run_steps`、`workflow_events`、协调队列状态与运行授权。验证异常时明确回滚边界和草稿保留。

## 官方工程参考与本次应用

- Google Cloud 的 presubmit 说明将单变更的定向单测/集成测作为提交前检查；广泛影响的核心库变更应扩大到全局 presubmit，并要求人工审查。本次据此先建立依赖与风险矩阵，不把 119 个既有 PASS 当作整体放行。[Google Cloud: change process and presubmit](https://docs.cloud.google.com/docs/cloud-approach-to-change?hl=en)
- Microsoft SDL 将设计威胁分析、实现、验证与独立人工复核作为分阶段要求。本次把共享连接/权限边界列为 L3，并将候选交独立复核，而非以作者自测作为安全结论。[Microsoft SDL](https://learn.microsoft.com/en-us/compliance/assurance/assurance-microsoft-security-development-lifecycle)
- SQLite 官方文档说明 `BEGIN IMMEDIATE`、单一写事务、跨连接隔离，以及同一连接内没有操作隔离；本次据此把“V2旧会话拒绝”和“V1合法生命周期仍通过”作为同一事务影响面的双向验收条件。[SQLite transactions](https://www.sqlite.org/lang_transaction.html), [SQLite isolation](https://www.sqlite.org/isolation.html)

## 未关闭的原有责任

N-05 PARTIAL；D-UAT02-02 OPEN；FILE-CORE03 LOCKED；V03B UNRESOLVED；REM-005 MITIGATED；OBS-SEC1-01 与 DEF-SEC2-01 保持 P3；11 个 `@v09` 外部 Pin 来源未验证；五个 `static_only` 继续锁定；不启用 `workflow-manual-run`。FIX02、Batch04、Batch05 均未关闭。不推送、不合并、不发布、不启动 Batch06。

## 回退依据

若候选被否决，回退锚点为候选父提交 `4a1f2638a317c4b7f27cba24556b7bc8f6956508`。不使用 reset/clean 删除历史或既有未跟踪证据；保留 `d060eb2` 作为可审阅历史节点即可。当前候选没有迁移数据结构、修改 V1 或写入正式数据库。
