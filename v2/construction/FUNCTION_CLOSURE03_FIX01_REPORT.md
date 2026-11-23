# FUNCTION-CLOSURE03-FIX01 报告

## 结论

**FC03-01：PASS（程序性隔离验证）**。当 V1 `WorkflowService.start_run()` 已提交运行记录、但调用方没有拿到返回的 `run_id` 时，V2 现在只通过独立只读 SQLite 事实找回唯一运行；不重新调用 `start_run()`，不自动启动运行器。存在多候选、读取失败或任一事实不一致时继续 UNKNOWN，并保持关闭保护。

- 仓库：`w1608489012-star/zhangdeng`
- 分支：`v2-function-closure03-fix01`
- 父 Commit：`3752355930ead9dcbf76810a2cc5105b8f4b28aa`
- 父 Tree：`d86c0c21a34fb75979ff8b92ccde59d34a454f77`
- 本次最终 Commit / Tree：以交付时远端分支 HEAD 及其 tree 为准，精确 SHA 见本次交付回执。
- 原生 Git 工作区：**BLOCKED**。交付目录没有 `.git` 元数据，未声称完成原生 Git 状态/差异检查；远端提交使用 GitHub 对象接口建立在指定父 Tree 之上。

## 缺陷与修复

故障链为：`start_run()` 在事务中创建运行及步骤、`run_created` 事件和 `run_authorization_boundary` 配置事件，事务提交后才返回 ID。若返回前异常，数据库已经改变，但 `_current_run_id` 仍为空；旧复核只能按已知 ID 读取，因而无法识别该运行。

修复位于 `v2/app/domain/workflow_center_lab.py`：

1. 确认预览保存目标工作流已有运行 ID 集合、计数、工作流版本/步骤定义和配置事件边界。
2. 丢失返回值后，在独立 `LocalStore` 只读事务快照中读取运行集合、V1 `WorkflowService` 运行与步骤、运行事件、配置事件及副作用计数。
3. 仅当新增运行唯一，且完整 ID、工作流 ID/版本/定义、`source_kind=manual`、`source_id`、步骤 ID/顺序/版本/类型/JSON、`run_created` 事件、配置事件中的 run ID 及数据库计数全部互相吻合时才恢复 ID。
4. 精确验证运行数 +1、步骤数按定义增加、运行事件 +1、配置事件 +1；工作空间运行、工作流活动、审批、自动化运行、任务、任务事件和权限审计计数不得变化。
5. 多候选、回读失败、事件或计数不符均保留 UNKNOWN。无新增事实且全套锚点不变时，只读复核可证明未提交，解除锁后要求重新预览。
6. 新一次运行调用前清空旧的当前运行 ID，避免旧 ID 冒充新操作回执。

找回后只展示数据库中的真实状态。测试中的 `queued` 运行只通过 V1 `cancel()` 取消；恢复流程本身不会运行步骤。

## RED → GREEN

新增唯一节点：

`v2/app/tests/test_function_closure03.py::test_committed_start_run_response_loss_is_recovered_readonly_without_retry`

- **RED**：EE01 run `20261123T014127033621Z`，19 PASS / 1 FAIL / 0 ERROR。新节点在 `review_execution_unresolved()` 处失败，复现已提交但没有返回 ID 的运行无法恢复。原始日志、收集清单和摘要均保留。
- **GREEN**：EE01 verify `20261123T015505385498Z` 收集 20 节点；run `20261123T015506752355Z` 为 20 PASS / 0 FAIL / 0 ERROR / 0 SKIP，退出码 0。
- RED 测试在修复后还检查：运行 ID 返回前适配器 ID 为空；SQLite 仅增加一条运行；重放调用被拒绝且 `start_run` 只调用一次；多候选和只读读取故障继续 UNKNOWN 并阻止关闭；恢复不改变计数、不重放步骤；V1 取消后资源可关闭。
- 既有“已获得 ID、后续回读失败”的 `test_post_start_readback_failure_is_unknown_until_manual_read_only_review` 仍在 FC03 20 节点内并通过。

早期一次未设置进程级隔离 `TEMP/TMP` 的试跑（run `20261123T014047002631Z`）为 11 PASS / 9 FAIL / 1 ERROR，日志显示协调资源/临时锁环境异常并有 WinError 32 清理警告。未将其隐藏或计作通过。之后为本进程将 `TEMP/TMP` 指向专用隔离目录，通过同一 EE01 入口重新执行；最终 FC01/02/03 无失败、错误、跳过或清理警告。该早期完整原始日志仍保留在本地工作证据目录，但自动审查确认其包含用户/环境路径，所以未上传；提交其 EE01 摘要、节点收集结果与本报告中的失败计数。其余 RED/GREEN 原始日志在脱敏检查后随分支提交。

## 回归结果

所有测试均经 EE01 `verify` 后使用其固定 `run` 命令执行，Python 3.12.4、pytest 7.4.4、PySide6 6.8.3，Qt offscreen；这不是 Windows 可见 GUI 验收。

| 范围 | 节点 | 结果 | verify / run |
|---|---:|---|---|
| FUNCTION-CLOSURE01 | 12 | 12 PASS，0 FAIL/ERROR/SKIP | `20261123T015451897217Z` / `20261123T015453118245Z` |
| FUNCTION-CLOSURE02 | 17 | 17 PASS，0 FAIL/ERROR/SKIP | `20261123T015457070195Z` / `20261123T015458484163Z` |
| FUNCTION-CLOSURE03 | 20 | 20 PASS，0 FAIL/ERROR/SKIP | `20261123T015505385498Z` / `20261123T015506752355Z` |

`compile()` 源码语法核验通过；改动文件尾随空格/制表符检查为 0。`git diff --check` 因无 `.git` 元数据为 BLOCKED。五个 `static_only` 范围（`v2_full`、`knowledge`、`app_security`、`v1_safe`、`v09_safe`）继续保持 static_only，本批未执行。

## EE01 清单完整性

父清单记录 1,162 个节点。本批只新增上述 1 个精确节点，当前合计 1,163；每个 scope 内没有重复节点，`function_closure03` 从 19 增至 20。原 FC03 19 节点与此前已保存的 19 节点收集日志逐项相等。

远端父 Commit `3752355930ead9dcbf76810a2cc5105b8f4b28aa` 中的 `v2/tools/approved_nodes.json` 由 GitHub 读取为 16,000 字符，UTF-8 可读但 JSON 在第 133 行第 101 列因未闭合字符串而解析失败；远端 blob SHA 为 `db1e27310811f11d2e7680884e6f9784cafdc270`。该错误使 EE01 预检在测试执行前阻断。为本分支恢复完整、有效的 1,163 节点文件。

完整节点比对方式：远端前序基线 `a123f4157b1c0b048fdac70c9607e9397494df6d` 中的15个 scope、1,143项节点数组与当前清单的历史数组逐项相同；FC03原有19项与先前保存的收集结果逐项相同；差集仅为本批新节点。五个 static_only 状态未变更。`test_scopes.json` 中只更新 FUNCTION-CLOSURE02/03 对已修改领域文件的 SHA-256、清单 SHA-256 与校验锚点，不增加执行范围。

本地恢复后 `approved_nodes.json` 为 143,940 字节、UTF-8/JSON 有效、SHA-256 `5544617da5bca96b891785d6ba89fda1f07994ff7d28e710b54f160953dc97ef`；最终远端 Blob SHA 将在提交后报告，并从远端再次读取核对。

## 文件与安全范围

- 修改：`v2/app/domain/workflow_center_lab.py`
- 修改：`v2/app/tests/test_function_closure03.py`
- 修改：`v2/tools/approved_nodes.json`（恢复完整清单并只增 1 节点）
- 修改：`v2/tools/test_scopes.json`
- 修改：`v2/tools/test_runner.py`（清单完整性锚点）
- 新增：本报告及对应 EE01 原始收集/运行日志与 JSON 摘要；未提交的那份早期完整日志按上文说明处理。
- 新增：`v2/tools/evidence/ee01-fc03-fix01-inventory-check.json`、`ee01-fc03-fix01-static-check.json`（分别记录批准节点继承核对与静态检查）。

未修改 V1 `src/`、未访问正式数据、未启动外部程序或真实应用。既有 FC03 合成隔离回归按已批准范围调用 V1 runner 验证本地步骤；本次回执丢失恢复本身不启动 runner。未改变运行器步骤白名单，不执行 GUI 或五个静态范围。V03B 保持 UNRESOLVED；FILE-CORE03 保持 LOCKED。

## 回退

回退锚点为父 Commit `3752355930ead9dcbf76810a2cc5105b8f4b28aa` 与父 Tree `d86c0c21a34fb75979ff8b92ccde59d34a454f77`。本分支独立提交，不合并、不发布。
