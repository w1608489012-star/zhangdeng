# 《掌灯 V2》FINAL-BATCH00 最终统一 Windows 原生验收报告

**最终裁决：未通过。不宣布 Batch 00 验收完成。未推送远端，未合并，未发布，未启动 Batch 01。未修改业务源码、锁定 runner 或官方包装器。**

- 报告时区：Asia/Taipei（UTC+8）
- 验收日期：2026-11-26
- 验收机器：笔墨书香的电脑（machineId `85b0a0b8-8416-4411-9a4e-ec7dcc9a0b47`，Windows 用户 `16084`）
- 独立工作树：`D:\codex\zhangdeng-final-batch00-integrated`
- 本轮交接与证据根目录：`D:\codex\handoff\final-batch00-integrated\`
- 旧验收仓 `D:\codex\zhangdeng-final-batch00-acceptance` 未被覆盖、清理或提交

状态保持（本轮未改变）：REM-005 标准桌面 **MITIGATED**；V03B 历史根因 **UNRESOLVED**；FILE-CORE03 **LOCKED**。

---

## 1. 身份核验（进入验收前已通过）

### 1.1 Bundle

| 项 | 指定值 | 实测值 | 结果 |
|---|---|---|---|
| WSL 源路径 | `/home/zduser/FINAL_BATCH00_FIX01_TRACK_X01.bundle` | 存在 | 一致 |
| Windows 副本 | （交接目录） | `D:\codex\handoff\final-batch00-integrated\FINAL_BATCH00_FIX01_TRACK_X01.bundle` | 已拷贝，未覆盖旧证据 |
| 字节数 | 27125500 | 27125500 | 一致 |
| SHA-256 | `0e6086be98f258ab49063b5baae7e6f2f4f73abde06d89f50f57056e4b10690c` | 同左（WSL 源与 Windows 副本均核验） | 一致 |
| `git bundle verify` | 完整历史；ref `v2-final-batch00` | `The bundle contains this ref: 17adea815b7b00f732701b91abbebf2ecff3b5f1 refs/heads/v2-final-batch00`；完整历史；`is okay`；退出码 0 | 通过 |
| 交付回执 | `FINAL_BATCH00_FIX01_TRACK_X01.delivery.json` | 已核对 head/tree/parent/双父/字节/哈希，与指定身份一致 | 通过 |

### 1.2 独立恢复

- 原生 Git：`E:\Git\cmd\git.exe`（`git version 2.56.1.windows.1`）；`GCM_INTERACTIVE=never`，`GIT_TERMINAL_PROMPT=0`
- 恢复序列：新目录 `git init` → **首次检出前** 设置仓库级 `core.autocrlf=false`（来源 `file:.git/config`）→ `git fetch` 指定 `refs/heads/v2-final-batch00` → `git checkout v2-final-batch00`
- 未依赖 Bundle 默认 HEAD；未覆盖旧验收仓

| 项 | 指定值 | 实测值 | 结果 |
|---|---|---|---|
| 分支 | `v2-final-batch00` | `v2-final-batch00` | 一致 |
| 最终 Commit | `17adea815b7b00f732701b91abbebf2ecff3b5f1` | 同左（`git rev-parse HEAD` / `cat-file -p`） | 一致 |
| Tree | `930325f51472c34e22c8777d744b6e2c8a078603` | 同左 | 一致 |
| 最终提交第一父 | `fcd0d48b943b742bdf2ed59534a8d2f77774e437` | `17adea81^1` = 同左 | 一致 |
| 最终提交第二父 | （指定为单父） | `17adea81^2` 不存在（exit 128） | 符合交付图：最终提交是单父文档提交 |

### 1.3 实际双父集成图（按 `git cat-file` / `rev-parse`，未猜测）

```
17adea815b7b00f732701b91abbebf2ecff3b5f1
  parent  fcd0d48b943b742bdf2ed59534a8d2f77774e437   docs(v2): finalize FIX01 and Track X integration report

fcd0d48b943b742bdf2ed59534a8d2f77774e437          merge(v2): integrate Track X with FINAL-BATCH00 FIX01
  tree    e1adf0f6860bcc48dfb1237a4d3bb97542fa6973
  parent1 b82732287a0dc0f7a3e1cc58635624d8f2f41cb8   FIX01（直接第一父）
  parent2 48205b73eb163731ca7ab11ef262bff56e9f5beb   Track X（直接第二父）
```

结论：`fcd0d48b` **是**最终提交的直接第一父，不是更远祖先。两个给定哈希 **都是** `fcd0d48b` 的直接父，不是仅存在于祖先链上的间接提交。真实集成关系成立。`merge-base --is-ancestor` 对 FIX01 与 Track X 均为 0。

### 1.4 fsck、工作树一致性、V1 冻结

- `git fsck --full` 退出码 0，无报错。本工作树仅 fetch 了指定分支，因此不出现源 Bundle 交付回执中提到的源仓悬挂对象，属预期。
- `git update-index --refresh` 退出码 0；`git diff-index --exit-code HEAD` 退出码 0；`git status --porcelain` 为空。检出后工作树与提交字节一致。
- 仓库级 `core.autocrlf=false` 在 checkout 前、中、后均保持。
- V1 冻结：基线 `1d4aa31de981805b7e745043e9155b2c8e47b207` 存在且为 HEAD 祖先。`git diff --name-only 1d4aa31 HEAD -- src/ v1/` 为空。相对该基线的全部变更路径均在 `v2/` 下。
- 详细日志：`D:\codex\handoff\final-batch00-integrated\logs\02-restore-and-identity.txt` 与 `evidence\02-restore-identity.json`、`evidence\03-precheck-identity.json`

---

## 2. 验收包装器实机门禁

环境：Windows PowerShell **5.1.26100.10068**（Desktop）。官方包装器：`v2/tools/run_windows_approved_scopes.ps1`（本轮未修改）。

无害模拟在隔离目录中使用**字节相同**的官方包装器副本和模拟 `test_runner.py`，不覆盖官方文件。

| 检查项 | 结果 |
|---|---|
| Start-Process -Wait -PassThru + WaitForExit + Refresh 读取退出码 0/1/2 | 可读，且与请求值一致，`ExitCode` 不为 null |
| PASS / FAIL / BLOCKED / ERROR / SKIP 状态映射 | 与 runner JSON 一致 |
| 无效 runner JSON（`sim_badjson`） | 包装器记 `ERROR`，`launch_error=InvalidRunnerJson` |
| 已通过且同一 BundleCommit 的范围不误重试 | 通过（再次调用未增加模拟 runner 运行次数，记录未改） |
| 不同 Commit 证据隔离 | `ResultsDirectory\<commit>\` 分目录；记录内 `bundle_commit` 互不混用 |

第一次门禁调用把逗号拼接的 `-Scopes` 当成**一个**范围名，这是调用方式问题，不是包装器业务误判。第二次改用 PowerShell 原生字符串数组后通过。第一次产物保留在 `evidence\wrapper-gate-attempt1\`。

### 剩余风险（必须独立记录，不得把包装器汇总误标当成业务失败）

PowerShell 5.1 的 `Set-Content -Encoding UTF8` 会写出 UTF-8 **BOM**（实测文件头字节 `EF BB BF`）。官方 `windows_acceptance_summary.py` 使用 `json.loads(path.read_text(encoding="utf-8"))`，会因此 `JSONDecodeError`，把本已写好的范围记录汇总成 ERROR。

**权威状态以锁定 EE01 runner JSON / 各范围 `*.result.json` 内 `runner_summary` 为准**（解析时使用 `utf-8-sig`）。官方包装器自身读取旧 PASS 记录时已做 BOM 修剪，跳过逻辑仍有效。本轮未修改官方包装器或 summary 工具。

`windows_acceptance_summary.py --self-test`：PASS，6 类组合通过。

证据：`evidence\04-wrapper-gate.json`、`evidence\05-inventory-bom-ancestor.json`

---

## 3. 28 个批准范围完整回归

运行环境：`D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe`（Python 3.12.4，pytest 7.4.4，PySide6 6.8.3）。锁定 EE01 runner：`v2/tools/test_runner.py`。先对 28 个 approved 范围执行 `verify`，再通过官方包装器执行 `run`。五个 `static_only` 范围全程未执行。

### 3.1 库存合同（`test_runner.py list` + FeatureCatalog）

| 合同 | 期望 | 实测 | 结果 |
|---|---|---|---|
| 库存范围 | 33 | 33 | 通过 |
| approved 范围 | 28 | 28 | 通过 |
| approved 范围库存节点 | 332 | 332 | 通过 |
| 库存节点总数 | 1334 | 1334 | 通过 |
| static_only 范围 | 5（锁定不执行） | `app_security`、`knowledge`、`v09_safe`、`v1_safe`、`v2_full` | 通过；未执行 |
| 稳定 UI ID | 43 且互异 | `v2/app/qml/pages/FeatureCatalog.js` 43 个唯一 `id`，无重复 | 通过 |

### 3.2 verify 汇总

27 个范围 `VERIFIED`（退出码 0）。**`skill_core02` verify = BLOCKED**（退出码 2，`failure_phase=collection`，`collected_node_count=0`，`collection_exit_code=4`）。

### 3.3 run 权威汇总（runner JSON，utf-8-sig）

官方包装器进程退出码为 2，其中包含失败/阻断以及上述 BOM 汇总问题；**不以该退出码作为业务总判。**

权威计数：**26 PASS，1 FAIL，1 BLOCKED，0 ERROR，0 MISSING。**

| 范围 | 权威状态 | 收集节点 | 通过 | 失败 | 跳过 |
|---|---|---|---|---|---|
| efficiency_smoke | PASS | 15 | 15 | 0 | 0 |
| function_closure01 | PASS | 12 | 12 | 0 | 0 |
| function_closure02 | PASS | 17 | 17 | 0 | 0 |
| function_closure03 | PASS | 20 | 20 | 0 | 0 |
| function_closure04 | PASS | 18 | 18 | 0 | 0 |
| function_closure05 | PASS | 15 | 15 | 0 | 0 |
| gui_closure01 | PASS | 12 | 12 | 0 | 0 |
| gui_closure02 | PASS | 15 | 15 | 0 | 0 |
| gui_closure03 | PASS | 10 | 10 | 0 | 0 |
| **gui_closure04** | **FAIL** | 13 | 12 | **1** | 0 |
| product_realuse01 | PASS | 7 | 7 | 0 | 0 |
| product_realuse02 | PASS | 8 | 8 | 0 | 0 |
| product_realuse02_fix01 | PASS | 6 | 6 | 0 | 0 |
| product_realuse03 | PASS | 9 | 9 | 0 | 0 |
| product_realuse04 | PASS | 9 | 9 | 0 | 0 |
| **product_realuse05** | **PASS** | **7** | **7** | 0 | 0 |
| product_realuse06 | PASS | 8 | 7 | 0 | 1 |
| product_realuse07 | PASS | 14 | 14 | 0 | 0 |
| product_realuse08 | PASS | 9 | 9 | 0 | 0 |
| product_realuse09 | PASS | 9 | 9 | 0 | 0 |
| product_realuse10 | PASS | 10 | 10 | 0 | 0 |
| product_realuse11 | PASS | 17 | 17 | 0 | 0 |
| product_realuse12 | PASS | 11 | 11 | 0 | 0 |
| product_realuse13 | PASS | 8 | 8 | 0 | 0 |
| product_realuse14 | PASS | 6 | 6 | 0 | 0 |
| skill_core01 | PASS | 20 | 19 | 0 | 1 |
| **skill_core02** | **BLOCKED** | 0 | — | — | — |
| skill_visible_fix01 | PASS | 6 | 6 | 0 | 0 |

锁定 runner 对这些 `run` 强制 `QT_QPA_PLATFORM=offscreen`。上述结果**不是** REM-011/012 真实桌面验收。

权威 JSON 与包装器记录：`D:\codex\handoff\final-batch00-integrated\evidence\ee01-runs\`（`06-28scopes-summary.json`、`wrapper-results\17adea815b7b00f732701b91abbebf2ecff3b5f1\`）。runner 同时在工作树 `v2/tools/evidence\` 写入了对应 collect/run/summary 文件；未改业务源码。

### 3.4 原 11 个失败节点 + 1 个收集阻断

FIX01 针对的五个范围本轮 run 结果：

- `skill_core01`：原收集阻断已关闭。20 节点中 19 通过、1 跳过（见下）。
- `skill_visible_fix01`：6/6 通过。
- `gui_closure01`：12/12 通过。
- `gui_closure03`：10/10 通过。
- `gui_closure04`：**未完全关闭**。12 通过，1 失败。

**仍开放的失败节点**

- 范围：`gui_closure04`
- 节点：`v2/app/tests/test_gui_closure04.py::test_coordination_separates_unavailable_evidence_from_scenario_draft`
- 现象：前置证据状态文案断言已通过；随后 `_find(..., "validateScenarioDraft")` 触发 `AssertionError: QML item not found: validateScenarioDraft`。同页还出现情境服务为 null 的 QML TypeError。当前实现中的保存按钮 objectName 为 `saveScenarioCard`，仓库内不存在 `validateScenarioDraft`。
- 证据：`v2/tools/evidence/ee01-20261126T080812580639Z-run.log`（已复制到交接 evidence 目录）
- 本轮未修改测试或 QML。

**新的收集阻断（关键 BLOCKED）**

- 范围：`skill_core02`（verify 与 run 均为 BLOCKED）
- 原因：`approved_nodes.json` 列入节点 `v2/tools/tests/test_test_runner.py::test_skill_core02_is_explicitly_approved_without_widening_other_scopes`，但 `test_test_runner.py` **没有**该函数。文件中仅有 `test_skill_core01_is_the_only_newly_authorized_named_scope`。pytest collect 记录「20 tests collected」后因该缺失节点失败，`collection_exit_code=4`。
- 证据：`v2/tools/evidence/ee01-20261126T080712423059Z-collect.log`（verify）与 `ee01-20261126T081636989043Z-collect.log`（run）
- 本轮未修改清单、runner 或测试以“修复”该阻断。

### 3.5 Track X 集成后的 product_realuse05

七节点全部通过：`collected_node_count=7`，`passed=7`，`failed=0`，`skipped=0`。权威状态 PASS。

### 3.6 SKIP（如实说明，未改系统策略，未当成安全缺陷已关闭）

1. `product_realuse06`：`SKIPPED [1] v2\app\tests\test_product_realuse06.py:351: Windows symlink creation is unavailable without changing system policy`
2. `skill_core01`：`SKIPPED [1] v2\app\tests\test_skill_core01.py:464: the current Windows account cannot create test symlinks`

二者均为当前 Windows 账户无法创建测试符号链接 / 需改变系统策略才能创建。本轮未更改系统策略，未把 SKIP 写成通过，也未据此声称相关安全能力已验证。

### 3.7 12 项确定性祖先身份测试

既有证据：`v2/construction/track-x01-evidence/identity-verify/ancestor-created-synthetic-cases.json`

- `check`: `TRACK_X01_IDENTITY_VERIFY_ANCESTOR_CREATED`
- 12 个用例，每条 `"pass": true`，`"all_pass": true`
- 时间标记：2026-11-26 15:44:14 +0800 Asia/Shanghai（UTC+8）

本轮核验了该既有证据内容，未新增正式批准节点，未在专项诊断之外重跑。

### 3.8 v09_safe 未验证事项（独立列明，不作为通过）

- `v09_safe` 保持 `static_only`，本轮未执行。
- 仓库中不存在外部 `@v09/` 源码。其外部来源 pin / 源码在场性**未在本轮验证**，不得记为通过。

---

## 4. REM-011/012 真实 GUI

**结论：未通过（BLOCKED）。** 未取得本轮真实可见窗口、目标窗口 PrintWindow 截图或 operations.jsonl 交互记录。未把先前 Track X 工具证明或旧截图当作本轮通过。未使用 offscreen 替代。未触碰真实用户 `ZhangdengV2-Lab` 数据。FILE-CORE03 写入/重命名锁未解锁。

同一操作只允许一次重试，两次启动均失败后停止，不再第三次启动 GUI。

### 4.1 第一次启动（官方入口，工作树路径）

- 入口：工作树内官方 `v2/verification\final-batch00\launch_real_windows_gui.py`
- Python：上述锁定 venv；未设置 `QT_QPA_PLATFORM=offscreen`（脚本会清除平台覆盖）
- 失败：`PersistentWorkspaceError: 持久化目录允许其他用户写入；已拒绝打开。`（`domain/persistent_app_workspace.py` 的 ACL 检查拒绝打开）。官方脚本把 `LOCALAPPDATA` 建在工作树下的 `run-*` 目录，位于 `D:\codex\...`。本轮**未改变** WSL 挂载权限，也未改 `D:\codex` ACL。
- 无可见窗口；约 1–2 秒退出，退出码 1。
- 证据：`evidence\rem-011-012\attempt1-d-codex-acl\`

### 4.2 第二次启动（用户私有目录的路径重定向副本）

为把 `LOCALAPPDATA` 放到当前用户私有目录，在 `C:\Users\16084\AppData\Local\final-batch00-integrated-gui\` 放置官方启动器的证据副本，仅重定向 `ROOT`（仍指向已核验工作树）与 `EVIDENCE`，不增加替代 QML 桥。

失败：该副本 docstring 拼接错误，导致 `SyntaxError: unterminated triple-quoted string literal`，进程未进入 `main()`。按重试上限，停止，不再第三次启动。

证据：`evidence\rem-011-012\launcher-1366x768-stderr.txt`、`00-launch-dump-1366x768.json`

因此 REM-011（文件能力拆分、首页/设置/功能目录一致性、搜索/定位/重命名预览/历史、不可用能力说明）与 REM-012（情境卡字段、草稿脏状态、导航/关闭保护、保存/放弃/继续编辑、受控保存失败后草稿保留）均未完成实际交互与截图。无本轮截图哈希可报。

---

## 5. 最终裁决与剩余阻断

**Batch 00 验收未通过。** 关闭门禁不成立，原因如下：

1. **关键 BLOCKED**：`skill_core02` 收集阻断（批准节点在清单中但不存在于测试文件）。
2. **未解决 FAIL**：`gui_closure04` 节点 `test_coordination_separates_unavailable_evidence_from_scenario_draft`（找不到 `validateScenarioDraft`）。
3. **REM-011/012 真实 GUI BLOCKED**：官方可见窗口启动两次失败，未完成 UAT 交互与取图。
4. 两个符号链接相关 SKIP 已如实记录，不掩盖，也不视为已验证通过。
5. `v09_safe` 外部来源 pin 未验证。

源码 / 测试 / Bundle / 本轮 runner 证据身份与最终 Commit `17adea81` / Tree `930325f5` 一致。无未经授权的范围扩大。V1 冻结完好。未修改业务源码。

### 远端与提交

- 本轮**未**对 `v2-final-batch00` 做 non-force 推送（门禁未通过）。
- 本轮**未**推送 `main`，未合并，未发布。
- 只读核验：`git ls-remote https://github.com/w1608489012-star/zhangdeng.git refs/heads/main` 仍为 `1b2fe97f697d04ca09b9af5c2d5e71e4d1da236a`。远端当前没有 `refs/heads/v2-final-batch00`。
- 本轮未做本地 Git 提交，以免把 runner 写入工作树的证据文件与未完成报告状态混入提交。完整证据保留在交接目录及定期备份中。

工作树路径：`D:\codex\zhangdeng-final-batch00-integrated`。验收过程中锁定 runner 在 `v2/tools/evidence\` 写入了运行日志；官方启动器第一次失败也可能在 `v2/verification/final-batch00\` 留下 `run-*` 目录。这些不是业务源码修改。旧仓与其他仓库未清理。

---

## 6. 证据索引（路径）

- 身份：`D:\codex\handoff\final-batch00-integrated\evidence\02-restore-identity.json`
- 预检 / V1 / 库存：`...\evidence\03-precheck-identity.json`、`...\evidence\05-inventory-bom-ancestor.json`
- 包装器门禁：`...\evidence\04-wrapper-gate.json`
- 28 范围：`...\evidence\ee01-runs\06-28scopes-summary.json` 与 `wrapper-results\17adea815b7b00f732701b91abbebf2ecff3b5f1\`
- REM 启动失败：`...\evidence\rem-011-012\`
- 10 分钟证据备份：`D:\codex\handoff\final-batch00-integrated\evidence-backups\`
- 本报告工作树路径：`D:\codex\zhangdeng-final-batch00-integrated\v2\construction\FINAL_BATCH00_INTEGRATED_WINDOWS_ACCEPTANCE_REPORT.md`
- 本报告交接副本：`D:\codex\handoff\final-batch00-integrated\FINAL_BATCH00_INTEGRATED_WINDOWS_ACCEPTANCE_REPORT.md`

（SHA-256 与字节数在落盘后写入本节及 sidecar。）
