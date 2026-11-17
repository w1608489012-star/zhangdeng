# FILE-CORE01-FIX01 交付完整性与 V03B 回归归因

日期：2026-11-17
分支：`v2-file-core01-readonly-search`
源码修复提交：`87b467708e1c9ee1d507fd1ad66fc0b68173258a`

## 交付缺陷与修复

审查确认，修复前分支提交 `3b0e4af9bd098439855712d2c7aeac7d281ef60f` 中的 `v2/app/domain/file_search.py` 只有一个 LF 字节，Git blob 为 `8b137891791fe96927ad78e64b0aad7bded08bdc`。因此远端没有 `FileSearchAdapter`，之前在临时工作树里运行的测试不能证明已提交源码完整。

根因是测试完成后的文本整理命令把 `newline` 参数误传成两个字符“反斜线加 n”（Python 表示为 `r"\n"`）。Python 3.12 的 `Path.write_text()` 在报 `ValueError: illegal newline value` 前已经以写入模式打开目标文件并将其截断；随后的整理步骤从空文件写回单个换行符。使用相同 Python 解释器在专属 `TemporaryDirectory` 内复现了“43 字节 → 无效写入后 0 字节 → 整理器写回 1 个换行符”，证据见 `file_core01_fix01_truncation_repro.log`。

从本地 Git 对象恢复原有适配器实现，去掉多余末尾空行后单独提交修复。当前源码 blob 为 `c52f4799a737298bb61540e5fe80838334efcb89`（32,677 字节），`FileSearchAdapter` 位于第 61 行。恢复提交只改动 V2 适配器文件；`src/`、V1 测试和 V1 `main` 均未修改。完整对象和提交核对见 `file_core01_fix01_source_integrity.log`。

上一份 [`FILE_CORE01_REPORT.md`](FILE_CORE01_REPORT.md) 已增加交付完整性更正：其中先前记录的测试结果是在源码被最后整理命令破坏前产生，不能单独作为远端已提交适配器完整的证据。以下结果全部来自修复提交的干净检出。

## 干净检出验证

没有依赖原施工工作区中的未提交源码。分别从远端修复提交 `87b467708e1c9ee1d507fd1ad66fc0b68173258a` 和基线 `ec8718b48a37a5927a90ac9f1e8a77a0f8abf111` 建立了两个 detached Git worktree：

- 当前修复检出：`D:\codex\zhangdeng-v2-file-core01-clean-verify-87b4677`
- V03B 前置基线：`D:\codex\zhangdeng-v2-file-core01-v03b-baseline-ec8718b`

当前检出的 Git 索引 blob 与工作区文件 hash 均为 `c52f4799a737298bb61540e5fe80838334efcb89`。在该干净检出中，独立导入 `domain.file_search.FileSearchAdapter` 通过；第一次导入探针漏加了 V1 `src` 搜索路径，得到 `ModuleNotFoundError`，补齐 `PYTHONPATH=src;v2/app` 后导入通过。应用以 `--dev-isolated-db --dev-file-lab` 初始化隔离 `LocalStore`、合成授权目录、搜索适配器并加载 QML 后返回 0。自动化启动探针将 `QGuiApplication.exec()` 替换为立即返回，以便验证真实初始化与清理，不启动可见交互窗口。

| 验证 | 结果 | 证据 |
|---|---|---|
| 干净检出导入 `FileSearchAdapter` | PASS，来自 `v2/app/domain/file_search.py` | `file_core01_fix01_remote_import_green.log` |
| `--dev-isolated-db --dev-file-lab` 初始化 | PASS，退出码 0；临时数据库、合成目录、适配器与 QML 均初始化后清理 | `file_core01_fix01_filelab_startup.log` |
| V2 全量 | 152 项，151 通过、1 跳过，退出码 0 | `file_core01_fix01_v2_all_clean_worktree.log` |
| V1 快捷命令 | 19 通过，退出码 0 | `file_core01_fix01_v1_quick_clean.log` |
| V1 V03C | 32 通过，退出码 0 | `file_core01_fix01_v1_v03c_clean.log` |
| V1 V04C | 31 通过，退出码 0 | `file_core01_fix01_v1_v04c_clean.log` |
| V1 文件搜索定向测试 | 6 项；5 通过、1 因隔离策略不能创建符号链接而跳过，退出码 0 | `file_core01_fix01_v1_file_search_clean.log` |
| V09 回归 | 80 项；50 通过、30 平台跳过，退出码 0 | `file_core01_fix01_v09_clean.log` |
| `compileall`、`git diff --check`、检出状态 | 均退出码 0；当前与基线检出测试后 `git status --porcelain` 均为空 | `file_core01_fix01_clean_checks.log` |

测试运行使用 Python 3.12.4、PySide6/Qt 6.8.3、SQLite 3.45.3，`PYTHONUTF8=0`、`PYTHONIOENCODING=utf-8`。Qt 测试与启动探针使用 offscreen/software backend；本批未进行可见窗口人工验收。完整命令见 `file_core01_fix01_test_commands.txt`。

## V03B 同环境基线对照

基线 `ec8718b48a37a5927a90ac9f1e8a77a0f8abf111` 与当前源码修复提交 `87b467708e1c9ee1d507fd1ad66fc0b68173258a` 使用同一个 Python 3.12.4、同样环境变量、同一条命令：`python -m unittest discover -s tests -p test_v03b.py -v`。两个检出都通过 `tempfile.TemporaryDirectory()` 创建测试文件和 SQLite。

两边均为 38 项、8 失败、5 跳过、退出码 1；失败用例名和跳过用例名完全一致。失败的 8 项全是 V1 重命名相关用例：

1. `test_concurrent_repeated_request_claims_only_once`
2. `test_cross_service_revocation_timeout_does_not_claim_success`
3. `test_duplicate_confirmed_request_is_rejected_and_written_once`
4. `test_partial_failure_records_each_item_and_stops_after_permission_revoke`
5. `test_permission_revoke_waits_until_current_file_operation_finishes`
6. `test_recovery_requires_inspection_and_fresh_confirmation`
7. `test_rename_rules_preserve_extensions_and_preview_matches_result`
8. `test_windows_short_path_alias_keeps_rename_authorized_and_identity_checked`

两边各有 5 项因隔离卷能力跳过；包含大小写敏感目录、符号链接和硬链接相关用例。搜索本身的 V1 用例通过，符号链接搜索用例因策略跳过。两提交间 `src/super_brain/file_operations.py` blob 相同，`tests/test_v03b.py` blob 也相同；差异只在 V2 文件。因此这 8 项**不是 FILE-CORE01 变更引起**，属于基线已存在的 V1/环境侧失败。日志中两边各有一项记录 `WinError 6`（无效句柄），而测试目录位于 Windows AppContainer 临时环境。现有证据不能严格区分 AppContainer 对 V1 句柄重命名路径的限制与既有 V1 缺陷；共同根因保持未定，没有修改 V1 代码来掩盖失败。

原始基线和当前失败日志仍保存在本地验收工作区的 `*_raw.log` 文件中；提交到 GitHub 的对应日志保留完整失败用例、断言和退出码，仅将 AppContainer 临时绝对路径及其记录载荷替换为说明性占位文本。对照摘要见 `file_core01_fix01_v03b_comparison.txt`。

## 后续边界

推送报告与读回日志提交 `7a77b5e9f0d1c5fd252f1783333ca7c3b93105fc` 后，已再次从 GitHub 回读：分支 SHA 为 `7a77b5e9f0d1c5fd252f1783333ca7c3b93105fc`；`file_search.py` blob 为 `c52f4799a737298bb61540e5fe80838334efcb89`、32,677 字节，包含 `class FileSearchAdapter`，远端 `main.py` 仍导入该类。对应记录为 `file_core01_fix01_remote_readback_7a.log`；前一轮在 `04cc7fc4495d96672edf81280e5e62de4864cca7` 的回读也保留在 `file_core01_fix01_remote_readback_04cc.log`。本次证据整理只改日志名称和报告，不改变源码 blob；最终推送后会再次确认当前分支 SHA 和源码 blob。

未修改 V1 `main`、正式数据库或用户文件；未安装系统工具、未执行真实任务。没有启动 FILE-CORE02，也没有进行可见 GUI 验收。
