# 掌灯 V2｜V03B-DIAGNOSTIC01：Windows 重命名执行失败的单线归因

日期：2026-11-17
施工级别：**诊断/证据批次，非修复执行功能许可**。只针对 V1 现存八项重命名执行测试失败定位；V2 文件预览安全边界不变。

## 0. 精确基线与不可越界范围

- 仓库：`w1608489012-star/zhangdeng`。
- **唯一工作分支**：`v2-v03b-diagnostic01`，从 `v2-file-core02-rename-preview` 已验收 SHA `bcce4efd345c6da5f2679bf88eb43d7f9ee188bb` 创建。
- V1 `main` 冻结于 `1b2fe97f697d04ca09b9af5c2d5e71e4d1da236a`；**不得修改** V1 `src/`、`tests/test_v03b.py`、原 `docs/evidence/zd-final-uat-prep01/` 证据及任何已验收 V2 业务代码。不要合并、发布、做 V2 重命名执行、打开用户目录。
- 诊断仅使用由程序主动创建的独立 `TemporaryDirectory` 合成文件和临时 SQLite；允许原 V1 测试在该测试目录内触发其预设的合成文件重命名，但不得进行任何真实文件、普通个人路径或正式数据库操作。
- 不提权、不切换权限或安全策略、不修改 UAC、AppContainer、防病毒、执行策略，不安装系统工具；只执行已有环境可支持的检查。对于真实普通标准用户 Windows 桌面环境，**没有就标 NOT_RUN/BLOCKED，绝不假装已测**。
- 先验证远端提交 SHA、工作区是否干净，保留本地未提交文件，不 `reset --hard`/force push。不要在日志整理中覆盖源码；交付后从远端提交重新验证 Git blob/工作树状态。

## 1. 已核对的原始证据（不可直接推断根因）

- V03B 基线 `ec8718b48a37a5927a90ac9f1e8a77a0f8abf111` 与 FILE-CORE01-FIX01 `87b467708e1c9ee1d507fd1ad66fc0b68173258a` 同环境：均 38 项、8 FAIL、5 SKIP，**失败用例完全一致**；当前 FILE-CORE02-FIX01 也为 8 FAIL、5 SKIP。具体见 `v2/app/evidence/file_core01_fix01_v03b_comparison.txt` 和已脱敏日志。
- 八项：`test_concurrent_repeated_request_claims_only_once`、`test_cross_service_revocation_timeout_does_not_claim_success`、`test_duplicate_confirmed_request_is_rejected_and_written_once`、`test_partial_failure_records_each_item_and_stops_after_permission_revoke`、`test_permission_revoke_waits_until_current_file_operation_finishes`、`test_recovery_requires_inspection_and_fresh_confirmation`、`test_rename_rules_preserve_extensions_and_preview_matches_result`、`test_windows_short_path_alias_keeps_rename_authorized_and_identity_checked`。
- `src/super_brain/file_operations.py` 的 Windows 执行路径涉及 `rename_without_replacement` → `_windows_rename_by_handle`，以及 `_stat_for_windows_handle`、`CreateFileW`、`GetFileInformationByHandle`、`DuplicateHandle`、`msvcrt.open_osfhandle`、`os.fstat`、`NtSetInformationFile`。**WinError 6 出在哪一步尚未证实**，不得直接声称它发生在 NtSetInformationFile。
- 已有 `docs/evidence/zd-final-uat-prep01/windows11-rename-sop.md`，及 `rename_uat_token_check.py`、`rename_ntstatus_diag.py`、`SHA256SUMS.txt`。这些原 SOP **绑定旧 PR #35 SHA `642ce369793429629a29170f8dd5978396dc5760`，不能把旧 SOP 原样当当前 SHA 的验收结果**。本批在 V2 construction 新建当前 SHA 的适配/对照说明，原文件不要改。

## 2. 一批完成的诊断步骤

### A. 复现实验与失败类型分组
1. 在现有 Windows Python 3.12.4 环境、固定临时路径条件下重跑完整原 V03B 测试 38 项；按每项记录 PASS/FAIL/SKIP、首个出错阶段、断言、是否触达 Win32/NT API，保留退出码。前后 Git 源码/测试 blob 需一致；对照原八项，不许改断言或运行条件来删失败。
2. 最少选择一个简单同目录重命名失败与一个并发/撤权失败，缩小根因：V1 preview/authorization/claim/具体文件句柄打开/句柄身份验证/NT 调用/操作后核验/审计中的**第一个失败位置**。多项可能非同一根因，不能一概而论。
3. 在用户可见日志中仅记录阶段枚举、Win32 错误号、NTSTATUS 和必要的测试布尔值及短哈希；完整路径、真实用户名、任务/计划完整 ID、任何私有文件内容不得上传。原始诊断仅放在临时受控目录，随后按 SOP 安全清理。

### B. 原生句柄问题诊断，保持生产行为不变
4. 优先使用已有只读 `rename_uat_token_check.py` 识别 AppContainer、提升、管理员组成员及 token 状态；若无法读 token，标 UNKNOWN，不以环境自述替代检测。记录 NTFS 本地卷/Windows build，无法验证的单独 NOT_RUN。
5. 核验旧 `rename_ntstatus_diag.py` 的签名/目的/适用 SHA，不偷换旧 `SHA256SUMS.txt` 的含义。允许**新增**放在 `v2/construction/diagnostics/` 的只读观察封装/实验脚本（可调整适配当前入口），专门标明 `CreateFileW`、`GetFileInformationByHandle`、`DuplicateHandle`、`open_osfhandle`、`fstat`、`NtSetInformationFile` 等各阶段**实际是否到达、返回码、异常位置**。绝不篡改返回结果、成功路径或原生权限，绝不用不安全的替代重命名实现“求通过”。
6. 生成“失败阶段矩阵”：每个失败用例对应首次异常 API/调用前置条件，区分直接证据、代码假设、未知；诊断脚本不得改变 V1 真实执行行为。出现进程不稳定/句柄泄露/未知临界状态立刻停止并记录。
7. **条件分支**：如果已有合规非 AppContainer、非管理员、非提升的 Windows 标准用户会话且检查通过，可依据经过当前 SHA 适配的旧 SOP、仅在新独立 NTFS 合成目录内重复相同的原测试与 NTSTATUS 观察。**没有这种环境就标为 NOT_RUN，不要绕过限制**。当前 Codex AppContainer 的失败不能假设标准桌面也失败或自动通过。
8. 诊断结论严格分三类：`CONFIRMED_CODE_DEFECT`（有可重复且足以排除环境的证据）、`CONFIRMED_ENVIRONMENT_LIMIT`（需对照标准环境及精确 API 证据）、`UNRESOLVED`。若不同用例原因不同，逐项标记。若只确认 AppContainer 不能执行，而未跑标准用户环境，最多给“环境相关性强但仍需对照”，**不可写已证明全部是环境问题**。

### C. 保障已经验收的 V2
9. V2 FILE-CORE02-FIX01 在远端已有 178 项基线（177 PASS/1 SKIP），全部必须保留。只做诊断脚本和报告，不更改生产 V2；如新增自测需记录，不得删除旧测试。V1 快捷命令 19、V03C 32、V04C 31、V1 文件搜索定向 5 PASS/1 SKIP、V09 50 PASS/30 SKIP 如实复跑或明确说明由于工具/环境不能运行，不能引旧结果冒充新执行。
10. 诊断批不要求把 V03B 变成全绿；要求**已知失败不隐藏、原因有可追踪证据、风险等级和下一步可执行决策明确**。任何 V1 执行逻辑修复必须留给下一批单线任务、明确批准，不在此批直接改 `src/`。
11. 运行 `python -m compileall -q v2/app` 和 `git diff --check`；检查 `git diff --name-only <BASE> -- src tests v2/app/domain v2/app/qml` 应为空（本批不碰业务源码）。记录提交的每个新诊断脚本大小和 SHA-256，远端回读干净检出，确保不重复 FILE-CORE01 的丢失源码事故。

## 3. 交付文档与验收要求
- 在单一分支提交 `v2/construction/V03B_DIAGNOSTIC01_REPORT.md`：环境是否标准非 AppContainer、逐项矩阵、首个失败 API 及证据、基线对照、复现/诊断命令、直接证据 vs 推断、未跑/跳过、保密处理、可否进入 FILE-CORE03 的明确门槛。
- 如需当前 SHA 诊断脚本，仅新建在 `v2/construction/diagnostics/`，附脱敏日志至 `v2/app/evidence/`；不要重新提交含私人绝对路径或原始执行记录的旧日志。注意旧 Git 历史中的私人路径不能通过更新新文件抹除，报告不声称“历史已清除”。
- 允许有价值的**UNRESOLVED 诊断交付**：如果真实标准用户测试条件不可获得，给出精确阻断点与单次后续 UAT 步骤即可，不为了凑 PASS 虚报根因。
- 推送 `v2-v03b-diagnostic01` 并回读 GitHub 实际 commit SHA、源码 blob 和日志；**不要推进 FILE-CORE03、合并/发布**。项目下一步根据本批结果单线决定。
