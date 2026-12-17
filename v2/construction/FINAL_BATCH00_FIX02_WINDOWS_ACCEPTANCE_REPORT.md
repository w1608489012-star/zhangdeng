# FINAL-BATCH00-FIX02 Windows 原生验收报告

- 授权：t975u / pt975u
- 时间范围：2026-11-26 16:51:32–16:54:37 Asia/Taipei（UTC+8）
- 机器：85b0a0b8-8416-4411-9a4e-ec7dcc9a0b47（Windows 用户 16084，WSL zduser）
- 原生 Git：E:\Git\cmd\git.exe 2.56.1.windows.1
- Python：D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe（3.12.4，pytest 7.4.4，PySide6 6.8.3）
- 工作树：D:\codex\zhangdeng-final-batch00-fix02
- 交接目录：D:\codex\handoff\final-batch00-fix02\（WSL：/mnt/d/codex/handoff/final-batch00-fix02/）

## 最终裁决

**未通过。** 四项优先整改门禁未全部关闭。本报告不宣布 Batch 00 验收通过。

因第二项门禁 `gui_closure04` 运行失败，按令停止：未自行开始完整 28 个 approved 范围回归，未执行 REM-011/012 真实 GUI 交互与截图，未修改业务源码、官方启动器、锁定 runner 或 V1/main，**未推送远端**，未合并，未发布，未开展 Batch 01。

历史状态保持不变：REM-005 = MITIGATED；V03B 历史根因 = UNRESOLVED；FILE-CORE03 = LOCKED。

## 一、身份核验

**通过。** 按已验证交接方式，用 WSL `cp -a` 将 Bundle 与 delivery.json 复制到新目录，未覆盖旧验收仓或历史交接目录。独立工作树按「git init → 首次检出前仓库级 core.autocrlf=false → fetch 指定分支 → checkout v2-final-batch00」恢复。

| 项 | 期望 | 实测 |
| --- | --- | --- |
| Bundle（WSL 源） | /home/zduser/FINAL_BATCH00_FIX02.bundle | 同路径存在并复制 |
| Bundle（Windows） | D:\codex\handoff\final-batch00-fix02\FINAL_BATCH00_FIX02.bundle | 已复制，字节一致 |
| 大小 | delivery.json 记录 27135248 字节 | 27135248 字节 |
| SHA-256 | 2b3730f9a8c214a3f032fb758d03ea3404e083a742887bef64e9630687ee34ca | 两侧均为该值 |
| git bundle verify | 通过 | EXIT 0；ref = df7f3c73900d78ca354f4a47b3720de4c9d11bae refs/heads/v2-final-batch00；complete history |
| 分支 | v2-final-batch00 | HEAD 指向 v2-final-batch00 |
| Commit | df7f3c73900d78ca354f4a47b3720de4c9d11bae | 一致 |
| Tree | 64b80ccee7615f5cec26efc449e6cae8ee250383 | 一致 |
| Parent | 17adea815b7b00f732701b91abbebf2ecff3b5f1 | 单父，rev-parse HEAD^1 一致；HEAD^2 不存在（exit 128） |
| 提交说明 | — | `fix(v2): close remaining batch00 blockers` |
| core.autocrlf | 首次检出前 false，来源 file:.git/config | 检出前、fetch 后、检出后均为 `file:.git/config	false` |
| git fsck --full | 通过 | EXIT 0 |
| 工作树与提交字节一致 | 干净 | update-index --refresh 0；diff-index --exit-code HEAD 0；status --porcelain 空 |

身份核验 JSON：`D:\codex\handoff\final-batch00-fix02\evidence\02-restore-identity.json`（969 字节，SHA-256 `ccfca71a73d73b8c24ef5f6819e525b97db8922263273e4e56ee653a38d9baf9`）。delivery.json 852 字节，SHA-256 `189eb4da195055299213470383329b2173e2e7d23ec04824b263aa91bfd795fe`。

未覆盖：`D:\codex\zhangdeng-final-batch00-acceptance`、`D:\codex\zhangdeng-final-batch00-integrated`、`D:\codex\handoff\final-batch00-integrated\`、`D:\codex\handoff\final-batch00-fix02-prep\`、`/home/zduser/FINAL_BATCH00_FIX02_HANDOFF/`。未改挂载权限，未改 D:\codex ACL。

## 二、四项优先整改

总表见 `D:\codex\handoff\final-batch00-fix02\evidence\four-gates\00-four-gates-summary.json`（510 字节，SHA-256 `f306fbe7d5c3e7cc83a3bc8b6beedf74e8e0097c4f62f94f47a2bc29fb622a11`），完成于 2026-11-26 16:54:37 Asia/Taipei（UTC+8）。

### 1. skill_core01 与 skill_core02 收集核验 — 通过

两个批准测试函数均有效存在于 `v2/tools/tests/test_test_runner.py`：

- `test_skill_core01_is_the_only_newly_authorized_named_scope`
- `test_skill_core02_is_explicitly_approved_without_widening_other_scopes`

使用锁定 EE01 runner 在本轮 Commit `df7f3c73` 上执行 `verify`（非旧提交结果）：

| 范围 | 退出码 | 权威状态 | 收集节点数 |
| --- | ---: | --- | ---: |
| skill_core01 | 0 | VERIFIED | 20 |
| skill_core02 | 0 | VERIFIED | 21 |

证据：`D:\codex\handoff\final-batch00-fix02\evidence\four-gates\01-skill-collect.json`（13230 字节，SHA-256 `f224fd56fe5616d1488b6a12d927db6f51deaaef956311904aae883bf753b985`）。

本项仅为收集核验通过，不把收集通过记为 28 范围完整运行通过。因第二项失败，未继续对这两个范围执行完整 run，也未开始其余 approved 范围。

### 2. gui_closure04 完整通过 — 失败（剩余阻断）

收集核验通过：`verify` 退出码 0，状态 VERIFIED。

随后使用官方包装器 `v2/tools/run_windows_approved_scopes.ps1` 对本轮 Commit 执行 `run`。权威状态以 runner JSON / `*.result.json`（utf-8-sig）为准：

- 范围状态：**FAIL**
- 计数：passed=12，failed=1，skipped=0，error=0
- collected_node_count=13
- process / runner exit_code=1
- failure_phase=execution
- 失败节点：`v2/app/tests/test_gui_closure04.py::test_coordination_separates_unavailable_evidence_from_scenario_draft`
- 运行时：python 3.12.4，pytest 7.4.4，PySide6 6.8.3，**qt=offscreen**（此为 EE01 锁定 runner 强制平台，不得当作 REM 真实 GUI）

精确断言失败（官方 run log，时间 2026-11-26 16:54:32 起，对应 run_id_utc `20261126T085432780042Z`）：

```
assert "尚未保存" in str(_find(window, "scenarioDraftStatus").property("text"))
E  assert '尚未保存' in '情境服务未接入；页面草稿不会保存到本地服务。'
```

失败位置：`v2/app/tests/test_gui_closure04.py:242`。测试在写入合成情境名称与描述后，期望 `scenarioDraftStatus` 文本包含「尚未保存」，实际文本为「情境服务未接入；页面草稿不会保存到本地服务。」

同一失败节点的 captured stderr 中存在未解决的 QML TypeError，来自 `v2/app/qml/pages/CoordinationPage.qml`，包括 `Cannot read property 'enabled'/'targets'/'cards'/'snapshot'/'history'/'candidates'/'insights'/'lastError'/'status' of null`，以及 `Cannot call method 'setDraftDirty' of null`（第 77 行）。门禁要求「确认情境服务装配及草稿职责隔离，不存在未解决的相关 QML TypeError」，因此该项不能记为通过。

官方包装器重定向的 `gui_closure04.stderr.log` 为空（0 字节）；失败正文在 runner 证据 run log 中，不以空的包装器 stderr 否定 TypeError。

精确证据路径与 SHA-256：

| 文件 | 字节 | SHA-256 |
| --- | ---: | --- |
| D:\codex\zhangdeng-final-batch00-fix02\v2\tools\evidence\ee01-20261126T085432780042Z-run.log | 7043 | 3a6204fd1df4d75c435575efe29e7068d3fcfec9bda25cf84c84e8d5b1d91c3c |
| D:\codex\zhangdeng-final-batch00-fix02\v2\tools\evidence\ee01-20261126T085432780042Z-summary.json | 5677 | e7f997844c699e84548be1a56ce123ef0e06b9cc094e257f930f6e5b147206b0 |
| D:\codex\zhangdeng-final-batch00-fix02\v2\tools\evidence\ee01-20261126T085432780042Z-collect.log | 1461 | 0ff327f125d321d844512ddda32241de5dcc8bdbef263d4022c9a6376b55aab9 |
| D:\codex\handoff\final-batch00-fix02\evidence\wrapper-results\df7f3c73900d78ca354f4a47b3720de4c9d11bae\gui_closure04.result.json | 11195 | f7c06337b2004e532f4c288bf8f71f6aaee34a5d604a4d9c1be2037dfb84f8ac |
| D:\codex\handoff\final-batch00-fix02\evidence\wrapper-results\df7f3c73900d78ca354f4a47b3720de4c9d11bae\gui_closure04.stdout.json | 5116 | cb1f788851f30345e663c51f36ee3652db41b30894287babad33c4cfa464fa6e |
| D:\codex\handoff\final-batch00-fix02\evidence\wrapper-results\df7f3c73900d78ca354f4a47b3720de4c9d11bae\gui_closure04.stderr.log | 0 | e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 |
| D:\codex\handoff\final-batch00-fix02\evidence\four-gates\02-gui-closure04.json | 14418 | 7bbbc9c3643a91733bdf4b42008852bee8e0b28e0848246fc4d7a0fcc7ed7565 |

按令：记录精确证据后不扩大排障，不修改测试或业务源码，不开始完整 28 范围 / 完整 REM UAT。

### 3. PowerShell 5.1 BOM / 无 BOM / 非法 JSON 官方汇总 — 通过

未修改官方包装器或汇总器。使用本仓官方 `v2/tools/windows_acceptance_summary.py` 实测：

- `--self-test` 退出码 0，输出 `{"status":"PASS","cases":9,"exit_logic":"verified","utf8_bom":"accepted","invalid_json":"ERROR"}`
- PowerShell 5.1 `Set-Content -Encoding UTF8` 写出的 JSON 文件头部为 `EF BB BF`（hex 头 `efbbbf7b2273636f7065223a2273796e`），官方汇总状态 PASS、退出码 0
- 无 BOM UTF-8 JSON 同样 PASS、退出码 0
- 非法 JSON（`{"status":`，含 BOM）官方汇总状态 **ERROR**、退出码 2，error=`JSONDecodeError`。此 ERROR 为汇总器对非法 JSON 的正确判定，**不得当作业务失败**
- 混合输入（BOM PASS + 无 BOM PASS + 非法 JSON）总体 ERROR、退出码 2，计数 PASS=2、ERROR=1

证据：`D:\codex\handoff\final-batch00-fix02\evidence\four-gates\03-summary-bom.json`（4327 字节，SHA-256 `f5815cddf939a60032939e038eee535aed36739727eee6d1cd8c9fb4f4d3fa5f`）。原始文件：

| 文件 | 字节 | SHA-256 |
| --- | ---: | --- |
| ...\summary-bom\ps51-utf8-bom.json | 104 | 18b22bc59c2e290736b7aeb3c8dbde446bb449d004c61f34e8e5eff2f604ac24 |
| ...\summary-bom\no-bom.json | 101 | 6b1a7d477e495cea6a0185d90c872a744c739c353aa13da0082de2bc8231c266 |
| ...\summary-bom\illegal.json | 13 | 06cdcab83774c53cc7237048532b5d6292a594fe77fc1179bab7279bb66cdba7 |

### 4. 官方 GUI 启动器语法、参数与路径检查 — 通过（仅预检，未做真实 GUI UAT）

先阅读本仓官方启动器 `v2/verification/final-batch00/launch_real_windows_gui.py` 与 UAT `v2/verification/final-batch00/REM-011-012-WINDOWS-UAT.md`。只用已有正式参数，未手工拼接或修改启动器源码，未修改系统 ACL / D:\codex ACL，未用 offscreen 冒充真实 GUI。

正式参数：`--evidence-dir`（必填）、`--isolated-local-app-data`（必填）、`--window-size {1366x768,900x650}`。

- `py_compile` 退出码 0
- `--help` 退出码 0，列出上述正式参数
- 调用官方 `preflight()`（导入官方模块，不改源码）：
  - 通过：证据目录 `C:\Users\16084\Documents\FINAL-BATCH00-FIX02-evidence`，隔离目录 `C:\Users\16084\FINAL-BATCH00-FIX02-isolated`（预先创建、为空、位于用户私有空间，且在源树与证据目录之外）
  - 拒绝：`C:\Users\16084\AppData\Local\FINAL-BATCH00-FIX02-isolated-should-reject`，原因 `isolated LocalAppData must be separate from the user's real LocalAppData`。实测 `LOCALAPPDATA=C:\Users\16084\AppData\Local`，因此位于真实 LocalAppData 之下的目录会被官方预检拒绝，不能作为隔离数据目录
  - 拒绝：证据目录放在源树 `v2\construction` 内，原因 `evidence directory must be separate from the source tree`
- 预检后隔离目录仍为空，未创建运行证据，未启动 Qt

证据：`D:\codex\handoff\final-batch00-fix02\evidence\four-gates\04-launcher-preflight.json`（3366 字节，SHA-256 `436e3483441563a055dfd50bb165343025a27ed0cfe6dc5cf8375211569c4468`）。

本项只证明语法、参数合同与路径预检通过。因第二项失败，**未使用正式参数实际启动可见 Windows 窗口，未进行 REM-011/012 交互或截图**。

## 三、完整 28 范围与 REM-011/012

未执行。不得以旧提交 `17adea815b7b00f732701b91abbebf2ecff3b5f1` 的 PASS 替代本轮 Commit `df7f3c73900d78ca354f4a47b3720de4c9d11bae`。本轮在新 Commit 上实际执行的范围仅限门禁所需：`skill_core01`/`skill_core02` 的 verify，以及 `gui_closure04` 的 verify+run。

因此：28 范围权威计数不适用（未完成）；`product_realuse05` 7/7、43 个稳定 UI ID、1334/332 库存、五个 static_only、`v09_safe` 外部 pin、符号链接 SKIP 等完整回归项均未在本轮重新核验，不记为通过。

REM-011/012：**未通过，亦未开展**。无本轮真实 GUI 截图。EE01 的 offscreen 运行不能作为 REM 真实 GUI 证据。

## 四、远端与归档

- Git 提交：未做本地证据提交（可选，不强制）
- 非强制推送 `v2-final-batch00`：**未推送**
- origin/main：本轮未触碰

报告与关键证据同时归档至：

- 工作树：`D:\codex\zhangdeng-final-batch00-fix02\v2\construction\FINAL_BATCH00_FIX02_WINDOWS_ACCEPTANCE_REPORT.md`
- 交接：`D:\codex\handoff\final-batch00-fix02\`
- 盒子：`/workspace/final-batch00-fix02/`

报告本体的字节数与完整 SHA-256 见同目录 `.sha256` sidecar（写入后另行核验并填入 sidecar）。

## 五、剩余阻断清单

1. **gui_closure04 运行失败（关键门禁未关闭）**
   - 权威状态 FAIL，12 通过 / 1 失败
   - 失败节点：`test_coordination_separates_unavailable_evidence_from_scenario_draft`
   - 断言：期望 `scenarioDraftStatus` 含「尚未保存」，实际为「情境服务未接入；页面草稿不会保存到本地服务。」
   - 同节点 captured stderr 含 CoordinationPage.qml 多处 TypeError（对 null 读取属性，以及 `setDraftDirty` 为 null）
   - 主证据：`v2/tools/evidence/ee01-20261126T085432780042Z-run.log`（SHA-256 `3a6204fd1df4d75c435575efe29e7068d3fcfec9bda25cf84c84e8d5b1d91c3c`）

等待总控最终裁决。本轮验收到此停止。
