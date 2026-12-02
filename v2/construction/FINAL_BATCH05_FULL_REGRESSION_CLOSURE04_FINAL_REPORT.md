# FINAL-BATCH05-FULL-REGRESSION-CLOSURE04｜最终回归收口

## 结论

**QUALIFIED（按本令定义的证据复用方式）**：29个批准范围、380个节点，**378 PASS、2个既有合法 SKIP、0 FAIL、0 ERROR**。本次对唯一失败范围 `gui_closure01` 完成新一轮 EE01 `verify` + `run`；其余28个范围没有机械重跑，而是复核并复用同一源码身份和测试合同下的有效证据。

## 候选与 Pin 身份

- 分支：`v2-final-batch05`
- 经限定复核的测试差异：`6a49009b017d62efb7248e15189e69d3328d0848`（Tree `7f0f870bbfffc0991ca87828f6d03ab65899ef77`）
- Pin 同步提交：`b46c5d96083740ae3de563dc7eac742a92842e42`（Tree `136ac96819923edb954cd50eeddad565991e26da`，Parent `6a49009b017d62efb7248e15189e69d3328d0848`）
- 测试文件 `v2/app/tests/test_gui_closure01.py` SHA-256：`901bbb4c8c0ea9d0dbb9616b4991d4001ff9b0e18de78158559d8691ca8857de`
- `test_scopes.json` SHA-256：`fb5a49b909c8ac23bf196bde632c493f133283cd0c03f108f320149923500073`
- Runner canonical SHA-256：`17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534`（不变）
- `approved_nodes.json` SHA-256：`3e306f1ee43da05e596c4662dd1fef5c0404dcfd3cabd34602a95072ea9f8268`（不变）
- `gui_closure01` 是 `test_gui_closure01.py` 唯一 Pin 消费范围；其他28个范围不消费此文件。

Pin 同步只更新 `gui_closure01` 中该测试文件的 SHA-256 及 `test_runner.py` 唯一 `EXPECTED_CATALOG_SHA256` 常量。未修改产品源码、`main.py`、安全插件、批准节点、执行许可或 static-only 锁。

## 本轮新运行

环境：Python 3.12.4、pytest 7.4.4、PySide6 6.8.3、Qt offscreen；TEMP/TMP 为已批准的 `D:\codex\ee01tmp-closure03`。

| 范围 | 节点 | verify | run | 结果 |
|---|---:|---|---|---|
| `gui_closure01` | 12 | `20261202T093210225760Z` VERIFIED | `20261202T093218629740Z` PASS | 12 PASS、0 SKIP、0 FAIL、0 ERROR |

新增实时 QML 断言验证计划状态进入 UNKNOWN 时显示待核查信息，并在状态恢复后回到历史记录的真实 UNKNOWN 提示。两处代理名称断言与当前 HomePage.qml 一致。

## 29范围账本

- 本次新运行：`gui_closure01` 12/12 PASS。
- 复用：其余28范围，366 PASS、2 SKIP、0 FAIL、0 ERROR。每个范围均核对了 verify/run 摘要身份、范围名、节点数及状态，并将摘要中的源码哈希与当前工作树逐项比较；运行器使用 canonical SHA 比较。检查结果：28/28 可复用，0 缺失、0 源码身份差异、0 记录不匹配。
- 合计：29范围、380节点，**378 PASS、2 SKIP、0 FAIL、0 ERROR**。

两个 SKIP 仍为既有符号链接限制：`skill_core01` 当前 Windows 帐户无法创建测试链接；`product_realuse06` 在不改变系统策略时无法创建 Windows 符号链接。没有修改系统策略、解除执行锁或新增跳过。

逐范围记录、verify/run 摘要、原始收集/运行日志及 SHA-256 清单见 [`FINAL_BATCH05_FULL_REGRESSION_CLOSURE04_FINAL`](../verification/FINAL_BATCH05_FULL_REGRESSION_CLOSURE04_FINAL/)。其29行账本明确标记新运行与28项证据复用。

## 保留边界

五个 `static_only` 范围未运行。FILE-CORE03 仍 LOCKED，V03B 仍 UNRESOLVED，REM-005 仍 MITIGATED，N-05 仍 PARTIAL，D-UAT02-02 仍 OPEN；11个 `@v09` 外部 Pin 的来源仍未验证。V1/main 未修改，未启用 `workflow-manual-run`。本批未推送、合并、发布或启动 Batch06。

以上为定向回归及经源码身份核验的证据汇总，不等同于本次重新运行全部380节点。最终本地提交回执由报告归档提交及 Git 元数据提供。
