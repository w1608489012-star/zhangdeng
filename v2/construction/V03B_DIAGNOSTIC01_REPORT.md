# 掌灯 V2｜V03B-DIAGNOSTIC01 根因诊断报告

日期：2026-11-17

仓库：`w1608489012-star/zhangdeng`

分支：`v2-v03b-diagnostic01`

## 结论

八项 V03B 失败都在 V1 Windows 原生重命名路径的首次 `NtSetInformationFile` 调用处收到 `NTSTATUS 0xC0000008`，随后 `RtlNtStatusToDosError` 映射为 WinError 6。此前文件和目录句柄打开、信息读取、复制、`open_osfhandle` 与 `fstat` 均成功；NT 调用失败后，对原文件与父目录句柄的只读复查也成功。

当前进程经只读令牌检查确认为 AppContainer、未提升。普通非 AppContainer 标准用户桌面没有可用会话，因此**八项实际失败的根因归类为 `UNRESOLVED`**：现有证据定位了首个失败 API，但不足以证明 AppContainer 是原因，或排除环境因素。

同时确认一项 V1 调用契约缺陷：当前代码执行同目录改名，却在 `FILE_RENAME_INFORMATION.RootDirectory` 中传入非空父目录句柄。Microsoft 文档规定文件未移动到另一目录时该字段为 NULL。该代码与文档契约不符，且不依赖 AppContainer；但本批没有将它单独验证为产生 `0xC0000008` 的唯一原因。它与八项失败的因果关系仍需符合条件的标准用户桌面复测确认。**本批没有修改 V1 业务源码或测试断言。**

## 精确基线与同步情况

- GitHub 读接口确认远端 `v2-v03b-diagnostic01` 初始 HEAD 为 `9a5d93d5510647484d4c3afc1742794027b28a95`，父提交为验收基线 `bcce4efd345c6da5f2679bf88eb43d7f9ee188bb`；两者差异只有本批任务书。
- 本地诊断检出树 SHA 为 `e49ac96163fb89d6f39fc08f59030a301ccce94f`。本地文件 blob 与远端基线读取一致：`src/super_brain/file_operations.py` 为 `ede31e80300b7c4e62bc92016a5c2e67aee431c0`，`tests/test_v03b.py` 为 `ad7904a349e5156cd197039a69c3c3195646dbe5`。本批完整 V03B 重跑前后这两个 blob 均未变化。
- Windows Git 的凭据助手在当前执行容器中无法启动，普通 `git fetch` 未完成。通过 GitHub 读接口核对了目标分支 HEAD、父提交、任务书及上述源文件 blob；没有把本地较旧的提交元数据冒称远端提交 SHA。
- 历史 SOP 绑定产品 SHA `642ce369793429629a29170f8dd5978396dc5760`，不可据此宣告当前 SHA 已验收。该历史提交中的 `file_operations.py` 和 `test_v03b.py` blob 与本次基线相同，但 `src/`、`tests/` 其余文件并非整树相同；历史结果仅作背景，不作为本次标准用户会话结论。

## V03B 复现与失败阶段

在 Python 3.12.4 x64、Windows build 26300、`PYTHONUTF8=0` 的现有会话中，以原始 unittest 命令运行完整 V03B：**38 项，25 通过、8 失败、5 跳过，退出码 1**。前后 V1 源文件与测试文件 blob 一致。完整脱敏输出见 [`v03b_diagnostic01_reproduction.log`](../app/evidence/v03b_diagnostic01_reproduction.log)。

| 失败用例 | 测试断言失败阶段 | 首个原生失败 | 本次归类 |
|---|---|---|---|
| `test_concurrent_repeated_request_claims_only_once` | 单次领取断言后，目标文件未出现 | `NtSetInformationFile`：`0xC0000008` / WinError 6 | `UNRESOLVED` |
| `test_cross_service_revocation_timeout_does_not_claim_success` | 执行结果的 `succeeded == 1` 断言 | 同上 | `UNRESOLVED` |
| `test_duplicate_confirmed_request_is_rejected_and_written_once` | 首次执行结果的成功数断言 | 同上 | `UNRESOLVED` |
| `test_partial_failure_records_each_item_and_stops_after_permission_revoke` | 首项成功数断言；未到达预期的第二项撤权验证 | 同上 | `UNRESOLVED` |
| `test_permission_revoke_waits_until_current_file_operation_finishes` | 当前文件操作的成功数断言 | 同上 | `UNRESOLVED` |
| `test_recovery_requires_inspection_and_fresh_confirmation` | 恢复后的成功数断言 | 同上 | `UNRESOLVED` |
| `test_rename_rules_preserve_extensions_and_preview_matches_result` | 目标文件存在性断言 | 同上 | `UNRESOLVED` |
| `test_windows_short_path_alias_keeps_rename_authorized_and_identity_checked` | 执行结果的成功数断言 | 同上 | `UNRESOLVED` |

完整 API 观察器对 38 项另运行一次，结果仍为 38 项、25 通过、8 失败、5 跳过。每一项失败均进入同一原生调用并得到相同状态。逐项信息见 [`v03b_diagnostic01_failure_stage_matrix.jsonl`](../app/evidence/v03b_diagnostic01_failure_stage_matrix.jsonl)，无路径、文件句柄或任务标识的逐调用记录见 [`v03b_diagnostic01_api_trace.jsonl`](../app/evidence/v03b_diagnostic01_api_trace.jsonl)。

### 直接观察到的调用顺序

1. `CreateFileW` 打开源文件和目标父目录：两次均成功。
2. `GetFileInformationByHandle` 对源文件和父目录取信息：两次均成功。
3. 两个句柄经 `DuplicateHandle`、`msvcrt.open_osfhandle` 和 `os.fstat` 校验：均成功。
4. `NtSetInformationFile` 使用 `FileRenameInformation`（信息类 10）及不覆盖标志；观察到传入的源句柄与已打开源句柄一致、`RootDirectory` 与已打开父目录句柄一致、文件名长度非零。该调用返回 `0xC0000008`。随后系统转换函数返回 Win32 错误 6。
5. 在失败后附加执行的只读句柄元数据查询中，源句柄和父目录句柄都仍可读取。`IO_STATUS_BLOCK.Status` 记录为零，但原生函数返回的非零 NTSTATUS 是失败结果；不会将该字段误报为成功。

上述结果排除了“最初 `CreateFileW` 未能打开句柄”和“`DuplicateHandle`/`open_osfhandle`/`fstat` 已先失败”这两种路径。它还没有判明 `NtSetInformationFile` 为何拒绝这组参数，也不能仅凭状态码区分代码参数契约与 AppContainer 对该调用的影响。

## 已确认的 API 契约不匹配

V1 在 [`file_operations.py`](../../src/super_brain/file_operations.py#L788) 限定源与目标必须同目录；随后在 [`file_operations.py`](../../src/super_brain/file_operations.py#L1003) 将该目录句柄写入 `RootDirectory`。Microsoft 的 [`FILE_RENAME_INFORMATION` 文档](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/ntifs/ns-ntifs-_file_rename_information)说明，同目录改名时 `RootDirectory` 应为空；相对文件名配目录句柄属于另一种形式。Microsoft 的 [`NtSetInformationFile` 文档](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/ntifs/nf-ntifs-ntsetinformationfile)说明信息类 10 用于文件改名，并要求源文件句柄具有 DELETE 权限；当前代码确实请求了该权限。

因此，“同目录改名把非空父目录句柄放进 `RootDirectory`”是已确认的 V1 API 契约缺陷。没有修改它，因为本批只允许诊断。这个缺陷很可能与共同失败路径有关，但没有在普通标准用户桌面重现/对照，报告不把相关性写成唯一已证实因果。

## 环境、旧 SOP 与诊断工具

- 当前只读令牌结果：`is_app_container=true`、`is_elevated=false`、`is_administrator_member=UNKNOWN`、`eligible_process_token=false`。AppContainer 中的管理员成员资格检查不会给出可靠布尔值；Windows 设置中的账户类型也未核实。
- Python 3.12.4 x64；Windows 版本号 `10.0.26300`。自动测试的 `TemporaryDirectory` 位于 NTFS 本地卷；诊断工作树也在 NTFS 卷。没有运行或模拟普通桌面账户。
- 旧 `SHA256SUMS.txt` 中的令牌脚本及 NTSTATUS 脚本 Git 内容 SHA-256 分别为 `c804da3b6b4ba9338162c0b3635d236deb504963f2b625719e67f2a361673cd3` 与 `e927a8845bcc069bfbf66772549efc4e27eb9a68006e193b47de22ea1264a2b6`，与旧清单相符。清单绑定的产品 SHA 仍是旧 `642ce…`，不是本批的远端分支 HEAD。
- 旧 `rename_ntstatus_diag.py` 的命令入口因当前环境缺少 `pytest` 未能运行；没有安装依赖。其可用逻辑只包裹 `NtSetInformationFile`，不足以追踪更前面的 API。本批新增 [`v03b_api_trace.py`](diagnostics/v03b_api_trace.py)：先校验当前 V1 源/测试 blob，再以 unittest 执行；包装器转发原始 API 参数与返回值，只记录阶段和数值状态，原始路径、句柄、文件身份均不记录。失败后的额外句柄查询只读取元数据。
- 新诊断脚本大小 **10,633 bytes**，SHA-256 `3b3e84993c4cd776be16a8aac1d1c6320b037f37f257bd4b4b83b95deb9dda8a`。
- 原[历史 UAT 结果](../../docs/evidence/zd-final-uat-prep01/test-results.txt)包含 AppContainer 条件下的相同失败；其标准账户结果仍为未测试。历史 Windows CI 对应的是不同产品 SHA，也不作为当前版本标准桌面 PASS。

## 回归与静态检查

| 测试范围 | 本批结果 |
|---|---|
| V2 FILE-CORE02-FIX01 全量 | 178 项：177 通过、1 跳过，退出码 0 |
| V1 快捷命令 | 19 项通过 |
| V1 V03C | 32 项通过 |
| V1 V04C | 31 项通过 |
| V1 文件搜索定向回归 | 6 项：5 通过、1 跳过（符号链接能力受限） |
| V09 回归 | 80 项：50 通过、30 平台跳过，退出码 0 |
| 完整 V03B 复现 | 38 项：25 通过、8 失败、5 平台跳过，退出码 1 |
| `python -m compileall -q v2/app` | 通过，退出码 0 |
| `git diff --check` | 通过，退出码 0 |

静态检查记录见 [`v03b_diagnostic01_static_checks.log`](../app/evidence/v03b_diagnostic01_static_checks.log)。本批仅增加诊断观察器、报告与证据。`src/`、`tests/`、`v2/app/domain/`、`v2/app/qml/` 无改动。八项失败及五项跳过均保留，没有改断言，也没有把失败记为通过。新提交的日志路径/UUID 脱敏扫描结果为 0。

## 风险与后续门槛

**根因状态：`UNRESOLVED`。** `CONFIRMED_ENVIRONMENT_LIMIT` 尚未成立；虽然 AppContainer 已确认，但还没有符合 SOP 的非 AppContainer、非管理员、非提升标准用户桌面对照。`CONFIRMED_CODE_DEFECT` 只用于上述同目录 `RootDirectory` 契约不匹配这一源代码事实，不把它冒充为八项运行失败的单一已证实原因。

最小后续验证：在现有普通 Windows 11 标准用户桌面会话运行只读令牌检查；只有 `is_app_container=false`、`is_elevated=false`、`is_administrator_member=false`、`eligible_process_token=true` 且账户类型经 Windows 设置确认后，才在新建 NTFS 合成临时目录运行 `test_rename_rules_preserve_extensions_and_preview_matches_result` 与一个并发/撤权失败用例，并用本批观察器记录首个 API。若两项在标准会话也于相同调用返回无效句柄，应按 V1 API 契约缺陷进入下一项独立修复任务；若只在 AppContainer 复现，才进一步评估环境限制。不得为验证改变安全策略或扩大权限。

在该对照完成、V1 后续修复（如需）经独立任务授权并验证之前，**不得把 V03B 标成通过，不得进入 FILE-CORE03 实际重命名/执行施工**。本报告不授权真实目录、用户数据、正式数据库或 V2 重命名执行。
