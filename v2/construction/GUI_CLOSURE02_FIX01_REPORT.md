# GUI-CLOSURE02-FIX01 修复报告

## 结论

已修复远端 `approved_nodes.json` 的不完整上传。修复后从 GitHub 重新读取了文件，并核验 Blob、字节数、UTF-8、JSON、节点集合及 SHA-256。六个获准 EE01 范围重新验证并执行通过；Core01 保留既有 1 项 Windows 符号链接 SKIP。

## 基线与修复身份

- 仓库：`w1608489012-star/zhangdeng`
- 分支：`v2-gui-closure02-fix01`
- 指定父 Commit / Tree：`4363e23bcc182742a7f1e8ee0ef2aadc9ee1db29` / `cbcde8ebf22a784875e85de0c194a445bac57619`
- 修复 Commit / Tree：`2b4e63239414d7fc4524f9546fff8734fdcb3039` / `7580994404efcbd98ca78f894449a59a09b47222`
- 修复 Blob：`v2/tools/approved_nodes.json` → `185f924ad8663e99a0d06895282cf5c625a29318`
- 最终报告与测试证据另有一个仅追加交付记录的提交；最终远端 HEAD/Tree 见交付记录及 GitHub 分支。

## 根因与证据

修复前 GitHub 父提交中的 `approved_nodes.json` Blob 为 `06f5c5cb9748acc90a1f84800c954f5f6e69504e`，Git 对象大小 90,058 字节；`github_fetch_file` 返回空正文，UTF-8 文件读取接口返回 HTTP 400。此前有效本地清单为 133,954 字节、SHA-256 `d10b5d6c6223ee79a65777589505a4943ae7c870f34068f2c056a0cbf3e57cc3`，无 BOM，UTF-8 解码和 JSON 解析通过。修复前后 Blob SHA、字节数不一致，确认远端存储的不是完整本地清单。

上传链路的本地 base64 读取受 30,000-token 命令输出上限约束；完整文件需要 178,608 个 base64 字符，而远端对象只有 90,058 字节。该长度差异与截断的传输路径相符，确认问题在上传内容捕获被截断，不是 JSON 本身或测试清单哈希配置错误。原始核对保存在 `v2/tools/evidence/gui-closure02-fix01-remote-before.json`。

恢复时将原始字节按 24,000 字节对齐分块编码后上传。GitHub 返回的 Blob SHA 与独立计算的本地 Git Blob SHA 完全一致，证明远端与本地字节一致；未改任何页面、测试执行逻辑或 V1 文件。

## 节点清单与权限边界

以 GitHub 可读的既有批准清单（Commit `824598c8486631755eca07e873ff4df50076631c`）为基线，逐项比较旧范围：1,076 个旧节点全部保留，缺失 0、意外新增 0；本地 GUI-02 范围保留原先批准的 15 个节点，总计 1,091 个。`test_scopes.json` 中 `approved_nodes_sha256` 已等于恢复后文件的 SHA-256，无需改动该文件或其他来源哈希。

五个 `static_only` 范围保持原状且未执行：`app_security`、`knowledge`、`v09_safe`、`v1_safe`、`v2_full`。

## 修复后远端读取验收

从修复 Commit `2b4e63239414d7fc4524f9546fff8734fdcb3039` 的 GitHub 远端读取 `approved_nodes.json`，结果：

- 正文非空，解码后 133,954 字节；GitHub Blob SHA 为 `185f924ad8663e99a0d06895282cf5c625a29318`。
- UTF-8 有效，JSON 解析通过。
- SHA-256 为 `d10b5d6c6223ee79a65777589505a4943ae7c870f34068f2c056a0cbf3e57cc3`，与同一 Commit 的 `test_scopes.json` 完全一致。
- 节点总数 1,091：既有 1,076 个、新增 GUI-02 15 个；五个静态范围仍为 `static_only`。

详细远端回读证据在 `v2/tools/evidence/gui-closure02-fix01-remote-after.json`。

## EE01 验证与执行

所有范围先通过 EE01 `verify`，再通过同一入口 `run`。环境为已核验隔离 Python 3.12.4、pytest 7.4.4、PySide6 6.8.3、Qt offscreen。GUI 检查均为程序性测试，不是 Windows 可见界面验收。

| 范围 | 精确节点数 | 结果 | 运行 ID |
|---|---:|---|---|
| `gui_closure01` | 12 | 12 PASS | `20261122T045422837866Z` |
| `gui_closure02` | 15 | 15 PASS | `20261122T045427349329Z` |
| `skill_core01` | 20 | 19 PASS / 1 SKIP | `20261122T045443885129Z` |
| `skill_core02` | 21 | 21 PASS | `20261122T045457299881Z` |
| `skill_visible_fix01` | 6 | 6 PASS | `20261122T045509223190Z` |
| `efficiency_smoke` | 15 | 15 PASS | `20261122T045516739237Z` |
| **合计** | **89** | **88 PASS / 1 SKIP / 0 FAIL / 0 ERROR** | — |

唯一 SKIP 是现有测试在当前 Windows 账号下不能创建符号链接；未删除节点或削弱断言。每项的完整 collect、run、JSON summary 日志均保存在 `v2/tools/evidence/ee01-20261122T<run-id>-{collect,run,summary}.*`。verify 节点清单和源码哈希摘要保存在同 ID 的 `*-summary.json`。

## 修改范围与保留事项

本 FIX01 只恢复 `approved_nodes.json`，并增加远端修复前后证据、EE01 日志和本报告；没有修改 GUI 页面、业务代码、测试源码、`test_runner.py`、`test_scopes.json` 或 V1。导出工作目录没有 `.git`，EE01 的原生 Git 工作树检查仍为 BLOCKED；该情况没有被其他验证冒充为原生 clone 通过。

真实可见窗口、桌面控制、DPI 和人工 GUI 验收均 NOT_RUN；V03B 仍为 `UNRESOLVED`，FILE-CORE03 仍为 `LOCKED`。不合并、不发布，不启动 GUI-03。

## 最终提交身份

修复源文件提交为 `2b4e63239414d7fc4524f9546fff8734fdcb3039`，Tree `7580994404efcbd98ca78f894449a59a09b47222`。包含本报告与全部回归证据的最终远端 Commit/Tree 由本报告交付消息及分支 HEAD 元数据给出；本报告不嵌入自己的 Commit SHA，以避免自引用哈希。
