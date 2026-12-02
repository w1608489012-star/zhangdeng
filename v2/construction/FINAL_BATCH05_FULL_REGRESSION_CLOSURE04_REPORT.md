# FINAL-BATCH05-FULL-REGRESSION-CLOSURE04｜Pin 同步与回归结果

## 结论

**NOT QUALIFIED。** 四个受 Pin 影响的范围已按 EE01 入口完成 `verify` 后 `run`。其余 25 个范围复用上一份全量回归中同一源码/测试合同的有效证据，并逐项复核范围、运行身份、节点数、证据状态及当前源码哈希。最终 29 范围、380 节点账本为 **377 PASS、1 FAIL、2 SKIP、0 ERROR**。唯一失败仍是 `gui_closure01` 中一条过期的源码字面断言；因此没有启动完整 29 范围重跑，也没有作出质量放行结论。

## 身份与变更范围

- 分支：`v2-final-batch05`
- 测试修订候选：Commit `20b87715f606eff0ff73a0a77291d2169e3dbeaf`，Tree `a96633108a5c63703f914049e4e6ed4ca9ab7b14`，Parent `a752213195330320ed6ce4359f25ef08f5ebf18b`
- Pin 同步提交：Commit `44794fad40b4f2287624306c091ce3c7ca561d24`，Tree `553472e2bddcbe3b5f98e6dfcaaa3d7a473d1892`，Parent `20b87715f606eff0ff73a0a77291d2169e3dbeaf`
- 测试时 App Tree：`72b7320443dfd868b9c07f4373eb1998c808aefb`
- 报告及证据归档为后续本地提交；未推送。

Pin 同步只改动 `v2/tools/test_scopes.json` 中一条 `gui_closure01` Pin 与三条 `skill_core01`、`skill_core02`、`product_realuse08` Pin，以及 `v2/tools/test_runner.py` 中唯一的 `EXPECTED_CATALOG_SHA256` 常量。没有修改产品源码、`approved_nodes.json`、安全插件、安全判断、节点身份或权限。核验值：

- `test_gui_closure01.py`：`4a595221e6e1b4284d7280dd85df580b6538806156efd1b99e069d4d34ccea4a`
- `test_skill_core01.py`：`b255147604d65c142844e249c823e8d1e1d7c56c97f6760b195e77f3cd72efe3`
- `test_scopes.json`：`0b7119170f01a8bd3bd5718171f97af56966b84362d29f2fe33cf72cf177cf74`
- runner canonical SHA-256：`17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534`（保持不变）
- `approved_nodes.json`：`3e306f1ee43da05e596c4662dd1fef5c0404dcfd3cabd34602a95072ea9f8268`（保持不变）

## 四个受影响范围实测

环境为 Python 3.12.4、pytest 7.4.4、PySide6 6.8.3、Qt offscreen，临时目录使用已批准的 `D:\codex\ee01tmp-closure03`。每个范围均先 `verify`，再 `run`。

| 范围 | 节点 | verify | run | 证据 ID |
|---|---:|---|---|---|
| `gui_closure01` | 12 | VERIFIED | **FAIL：11 PASS、1 FAIL** | verify `20261202T085722179786Z`；run `20261202T085728778419Z` |
| `skill_core01` | 20 | VERIFIED | PASS：19 PASS、1既有 SKIP | verify `20261202T085823229821Z`；run `20261202T085830865530Z` |
| `skill_core02` | 21 | VERIFIED | PASS：21 PASS | verify `20261202T085851199241Z`；run `20261202T085857528895Z` |
| `product_realuse08` | 10 | VERIFIED | PASS：10 PASS | verify `20261202T085918740446Z`；run `20261202T085925924578Z` |

`skill_core01` 的 SKIP 原因是当前 Windows 帐户无法创建测试符号链接。第二个汇总 SKIP 来自复用的 `product_realuse06`，原因是系统策略下无法创建符号链接。两者均保留原限制，没有解除锁定或改变系统策略。

## 唯一剩余 FAIL 的根因

失败节点为 `TestGuiClosure01.test_home_quick_entry_copy_is_derived_from_session_capabilities`，测试文件第 412 行断言源码必须含有 `workspaceHistory.enabled`。当前正式 [`HomePage.qml`](../app/qml/pages/HomePage.qml) 在已接受的 `30a02ef` 中引入 `workspaceHistoryState` 空安全代理：无 Bridge 时提供明确的禁用状态，正常摘要也读取 `workspaceHistoryState.enabled`。旧字面断言来自 `f21a0a6`，因此与已接受的产品源码调整不一致。运行日志只显示该字符串断言失败；其余 11 节点通过，当前没有证据表明这里存在运行期产品故障。

本轮没有再改测试或产品源码。下一步需对这一处测试合同的最小修正取得限定复核；合理的修正应验证当前安全代理及其未连接状态合同，而不能仅删除断言。复核与 Pin 授权完成后，重新运行 `gui_closure01`，再依据结果决定是否可以复用其余 28 个范围的有效证据或启动全量回归。

## 29 范围账本与归档

- 25 个未受影响范围：均复核历史 `verify` / `run` 记录、scope、节点数、PASS 状态及逐项源码身份；runner 按 canonical SHA 比较。检查结果为 25/25 可复用、0 缺失、0 身份差异。
- 4 个受影响范围：使用本轮新 verify/run 证据替换旧结果。
- 全部 29 范围节点合计 380；本次累计 **377 PASS、1 FAIL、2 SKIP、0 ERROR**，整体 **NOT QUALIFIED**。
- 原历史账本保存在 `v2/verification/FINAL_BATCH05_INTEGRATED_CLOSURE03_FINAL/`，本轮独立副本及逐节点范围 CSV、当前原始日志、运行摘要和 SHA-256 清单保存在 [`FINAL_BATCH05_FULL_REGRESSION_CLOSURE04_RESULT`](../verification/FINAL_BATCH05_FULL_REGRESSION_CLOSURE04_RESULT/)。
- 五个 `static_only` 范围未运行；FILE-CORE03、V03B、N-05、D-UAT02-02、REM-005 及 11 个 `@v09` 外部来源 Pin 未验证等既有责任均保持原状态。

没有推送、合并、发布、修改 V1/main 或启动 Batch06。质量基线仍未达标，等待对上述单一失败的限定处置裁决。
