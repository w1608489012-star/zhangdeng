# FINAL-BATCH05-INTEGRATED-CLOSURE03 最终回归报告

## 裁决状态

**整体结果：FAIL / NOT QUALIFIED。** EE01 已核验全部 29 个批准范围，但最终回归为 375 PASS、3 FAIL、2 SKIP、0 ERROR。由于存在真实测试失败，不满足质量合格基线；停止后续晋级，不修改新出现的问题。

## 候选与测试身份

- 分支：`v2-final-batch05`
- 被测产品/测试修复候选：`595c1203593cb30b7ab98ff79afa7f998d0828db`
- 候选 Tree：`d283bd6388ed804eafe3d416afcd76f9cacbde00`
- Parent：`e68dba52a9d28cad1b66af0a4f20f9b9effadd28`
- 被测 App Tree：`9f7a23fef078d407dc482fdc03d780258928efc4`
- EE01 基线标识：`50e7e2c20c3f007ee7e25c2bc4f930eda3fcdfe4`
- 测试环境：Python 3.12.4、pytest 7.4.4、PySide6 6.8.3、Qt offscreen；隔离 TEMP/TMP 为 `D:\codex\ee01tmp-closure03`。
- 最终归档提交记录在本报告所在的本地 Git 提交中；该提交仅包含测试 Pin/目录锚点、验收证据及本报告，不改变被测 App Tree。

## TEST-FIX01 与 Pin 同步

Antigravity 对 `INTEGRATED-CLOSURE03-TEST-FIX01` 限定差异复核结论为 **PASS / PIN-SYNC-GO**。修复仅在 `test_function_closure02.py` 中为 `_confirm(adapter, name=...)` 提供与 `_begin(adapter, name=...)` 相符的可选名称转交；默认值及 dirty 草稿路径保持原行为。版本递增、旧预览失效、阻止覆盖新版本等断言均保留。修改文件 SHA-256：`94cbf834aa121d4463f2bc18df0bf37a4ae82e9205f6534a458e8a5df3fde4dd`。

获准精确同步已应用：`function_closure02` 范围仅将该测试文件 Pin 从 `805fc1ab7f09cd14de449d455d738440e308b1591b125d07a403643e7ab014a6` 更新为上述 SHA；`test_runner.py` 仅更新 `EXPECTED_CATALOG_SHA256`。当前 `test_scopes.json` SHA-256 为 `b745d3c4b29317726fc7863bb2db08c0e55bc8c1c4bf1429cb95b0670bcf54b8`。runner canonical SHA 保持 `17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534`；`approved_nodes.json` 保持 `3e306f1ee43da05e596c4662dd1fef5c0404dcfd3cabd34602a95072ea9f8268`。未修改产品业务代码、`main.py`、安全插件、V1、批准节点身份或任何执行权限。

## 三道 EE01 门禁

| 门禁 | 范围 / 节点 | 结果 | 说明 |
|---|---:|---|---|
| 第一关 | 6 / 101 | **PASS** | 101 PASS、0 FAIL、0 SKIP、0 ERROR；FC02 修复后完整 17 节点通过。 |
| 第二关 | 9 / 135 | **PASS** | 135 PASS、0 FAIL、0 SKIP、0 ERROR；其余有效证据按精确源码身份和测试合同复用。 |
| 第三关 | 29 / 380 | **FAIL** | 29/29 VERIFIED；375 PASS、3 FAIL、2 SKIP、0 ERROR。 |

逐范围的 verify/run ID、节点数、结果及证据来源见 `v2/verification/FINAL_BATCH05_INTEGRATED_CLOSURE03_FINAL/EE01_29_SCOPE_RESULTS.csv`。全部范围的聚合账本见同目录 `EE01_29_SCOPE_INDEX.json`。第三关复用 9 个具有相同身份的既有 PASS 运行，其余 20 个范围本次执行；所有复用证据均按当前源码映射、runner canonical、插件身份、基线和节点数核验。

## 第三关失败与跳过

### FAIL（3）

1. `gui_closure01`，运行 `20261202T080035695829Z`，2 FAIL / 10 PASS：
   - `test_home_quick_entry_copy_is_derived_from_session_capabilities`：测试断言要求 `HomePage.qml` 含 `workspaceCore.stale`，当前源码中未找到该文本。
   - `test_reviewed_qml_sources_match_the_tested_ui_blobs`：测试预期 `HomePage.qml` SHA-256 为 `9342d0d1bc4aa0e7c6e4f680d52f503851067bb0e0ff249b3e9de673cc1e897a`，实际为 `c3d6b5aea24087af5124f947c2af6b5ea71ec1cd079a645ea882d5281afa49ba`。
   - 仅记录断言与当前加载源码的差异；本轮未判定属于产品退化、过期断言或其他原因。
2. `skill_core01`，运行 `20261202T081010522373Z`，1 FAIL / 18 PASS / 1 SKIP：
   - `test_skill_route_is_registered_and_not_a_workflow_route`：测试期待 `App.qml` 存在特定 `personal-skills` 路由文本，当前源码不含该字符串。
   - 根因未判定；没有修改测试或产品源码。

### SKIP（2）

- `product_realuse06`：Windows 当前账户无法创建符号链接；按原测试合同跳过，不调整系统策略。
- `skill_core01`：同一符号链接创建限制，测试行 464；未调整权限。

第三关没有 ERROR。失败证据及原始采集/运行日志随官方 EE01 摘要一起保存在 `ee01_artifacts`。

## 原异常节点责任账本

既往 16 FAIL、2 ERROR 中，E01 与 F07 是同一 pytest 节点，故共有 17 个唯一异常测试节点。它们所属的 `function_closure03`、`product_realuse12`、`product_realuse13`、`product_realuse14` 当前候选均为 PASS，因此 17 个节点均有当前范围全通过证据。逐项映射及运行 ID 见 `ORIGINAL_EXCEPTION_NODE_FINAL_STATUS.csv`。历史观察 W01（WinError 32 清理警告）不是测试节点，仍标为观察事项，不据此宣称根因解决。

## 证据及数据保全

- 当前证据目录包含 29 范围的 verify/run 结果、官方 summary/log 与聚合索引；`ee01_artifacts` 中 189 个文件（102 JSON、87 LOG）。
- `product_realuse01` 经获准测试更新了 `real-launch-facts.json`：仅采集时间、测试进程 ID 和运行状态数组顺序变化；新版本随本轮证据提交，旧版本仍保留在 Git 历史中。
- SHA256SUMS 覆盖本报告及本轮最终证据目录中的文件；清单自身哈希在交付回执中单独给出。
- 未清理、覆盖或提交旧的未跟踪历史 EE01 文件；未执行五个 `static_only` 范围。

## 结论与停止点

第一、二关通过，第三关因上述 3 FAIL 未满足质量门禁。依据施工令，不推断根因、不擅自修复、不重跑、不晋级；将失败证据交总控裁决。V1/main 冻结，FILE-CORE03 继续 LOCKED，V03B 继续 UNRESOLVED，其他既有安全锁维持不变。本批不推送、不合并、不发布、不启动 Batch06。
