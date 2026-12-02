# FINAL-BATCH05-INTEGRATED-CLOSURE03 回归执行报告

日期：2026-12-02
状态：**GATE 1 FAIL；按授权停止晋级。**

## 执行身份与授权

- 分支：`v2-final-batch05`
- 本轮执行前候选：`0a468b1de27a94cf52ec0b7413fddb7fe288b9cf`
- 执行前 Tree：`4c8e49e5ee504467b1ce0f9910c607beba4041cb`
- Parent：`a9b297148c98b73354136bf316067f0e336fb659`
- App Tree：`9b5d03066bb784f1db6d6a7b7f82b416fab13e30`
- Pin 授权依据：`EXACT_PIN_ADMISSION_MANIFEST_GO.json`，审查裁决 PASS / PIN-SYNC-GO。
- 运行环境：Python 3.12.4、pytest 7.4.4、PySide6 6.8.3、Qt 6.8.3；EE01 使用 offscreen 子进程环境。

候选身份与授权清单完全吻合。7 个源码文件的实际 SHA-256 均与清单批准值一致。仅同步 `v2/tools/test_scopes.json` 中六个获准范围内的 Pin，并将 `v2/tools/test_runner.py` 的 `EXPECTED_CATALOG_SHA256` 更新为新清单哈希。Runner canonical SHA 保持不变。

| 文件 | 批准 SHA-256 |
|---|---|
| `v2/app/domain/workflow_center_lab.py` | `4e085bd8e8eddc8fb6cf8514b7e76442d07dd5af6413a2270d9d873794d7e227` |
| `v2/app/workflow_center_bridge.py` | `c0b38ebf0694f2493e253c01ae303ad6d5c5940eafca66dbd952063df34de4d5` |
| `v2/app/qml/pages/WorkflowCenterPage.qml` | `8e9107c518cde5746d1c0d81de54e687357e9345bfe11db289aef0362edbb12c` |
| `v2/app/tests/test_function_closure02.py` | `805fc1ab7f09cd14de449d455d738440e308b1591b125d07a403643e7ab014a6` |
| `v2/app/tests/test_function_closure03.py` | `48d614bb11a0ddb6eaa59d0aa65847c9a03dd408236bad3639cce7bc5327016d` |
| `v2/app/tests/test_gui_closure04.py` | `ea27b0f0df419c5bebc6f799180694da59b282b6fae829862f302a608232ff2d` |
| `v2/app/tests/test_product_realuse14.py` | `454619a9ed06318a89276a3042bb97d78fd9268627fd96ffb6bbbf8d909b0593` |

## Pin 与安全边界核验

- `test_scopes.json`：`4a7fa128…e5c8c85b` → `9892b82c…3e91b4a`。
- `test_runner.py` 文件 SHA：`f73cfce6…95c8a08` → `d531a58e…7af43c0`；差异仅为获准的目录哈希常量。
- Runner canonical SHA：前后均为 `17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534`。
- `approved_nodes.json` 保持 `3e306f1e…9f8268`，逐字节未改。
- `main.py`、安全插件、V1 源码及五个 `static_only` 范围未改；五个范围均未执行。
- 正式源码无本轮改动；本次已跟踪差异仅有上述两个 EE01 元数据文件。

## 第一关：6 个范围、101 个批准节点

六个范围全部 `verify = VERIFIED`，共核验 101 节点。随后六个范围均已完成 `run`，合计 **100 PASS、1 FAIL、0 ERROR、0 SKIP**。

| 范围 | 节点 | Verify | Run | 结果 |
|---|---:|---|---|---:|
| `gui_closure04` | 21 | VERIFIED | PASS | 21 PASS |
| `function_closure02` | 17 | VERIFIED | FAIL | 16 PASS、1 FAIL |
| `function_closure03` | 20 | VERIFIED | PASS | 20 PASS |
| `product_realuse12` | 11 | VERIFIED | PASS | 11 PASS |
| `product_realuse13` | 23 | VERIFIED | PASS | 23 PASS |
| `product_realuse14` | 9 | VERIFIED | PASS | 9 PASS |

### 唯一失败及停止决定

失败节点：`test_function_closure02.py::test_edit_increments_version_and_stale_preview_cannot_overwrite_newer_version`。

原始 traceback 显示测试在 `test_function_closure02.py:461` 调用 `_confirm(adapter, "…")`，而 `_confirm()` 当前定义只接受一个位置参数，抛出 `TypeError: _confirm() takes 1 positional argument but 2 were given`。失败发生在该节点的业务断言之前。本报告记录实际现象，不据此判定产品根因，也未修改测试、产品源码或断言。

按总控门禁，第二关 9 范围 / 135 节点与第三关 29 范围 / 380 节点均为 **NOT_RUN**。未重试失败节点，未实施修补。

## 原异常节点责任账本

原账本保留在 `FINAL_BATCH05_INTEGRATED_REGRESSION_CLOSURE02/FAILURE_DISPOSITION.csv`。本轮逐项对照第一关的真实收集及运行结果，更新副本见 `v2/verification/FINAL_BATCH05_INTEGRATED_CLOSURE03_RUN/gate1/PREVIOUS_EXCEPTION_LEDGER_UPDATE.csv`。

- 原 16 项 FAIL：对应测试节点在本轮当前候选的 `function_closure03`、`product_realuse12`、`product_realuse13`、`product_realuse14` 中全部 PASS。
- 原 E01：与 F07 为同一 pytest 节点；本轮该节点 PASS，仍按重叠项记录，不重复计数。
- 原 E02：`product_realuse12` 的 smoke 参数化节点本轮 PASS。
- 原 W01：`function_closure03` 的当前运行日志未观察到 WinError 32 / unraisable 警告；只记为本轮未复现，保留观察责任，不宣称缺陷已永久解决。
- 上述旧 FAIL/ERROR 共涉及 17 个唯一测试节点；这不覆盖本轮新增的 `function_closure02` 失败。

## 原始证据与后续状态

本关专属证据位于 `v2/verification/FINAL_BATCH05_INTEGRATED_CLOSURE03_RUN/gate1/`，包含逐范围 Runner 原始输出、摘要、收集日志、运行日志、结果索引、旧异常账本更新及 SHA-256 清单。Runner 原始证据仍保留在 `v2/tools/evidence/`，未覆盖或清理既有文件。

只完成第一关并发现一项 FAIL；没有进入下一关，没有进行 29 范围全量回归。FIX02、Batch04、Batch05 的关闭状态不变；其余安全锁与冻结责任继续有效。
