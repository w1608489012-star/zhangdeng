# Zhangdeng-UAT｜Windows 11 安全重命名验证 SOP

目标：在 Windows 11 普通标准桌面会话，用产品源 SHA 642ce369793429629a29170f8dd5978396dc5760 对隔离合成文件运行安全重命名专项。不改安全策略、不提权、不碰正式文件、不绕开目录句柄锚定。

附件：[只读令牌检查](rename_uat_token_check.py)、[NTSTATUS 诊断](rename_ntstatus_diag.py)、[SHA-256 清单](SHA256SUMS.txt)。运行前先按清单核对两个 helper 哈希。令牌脚本只读当前进程令牌；诊断脚本只包裹当前 Python 进程的 NtSetInformationFile 并记录返回状态，不记录路径或句柄。

## 停止条件

账户不是标准用户；进程为 AppContainer/提升/管理员成员；Python 或 pytest 不存在；源码 SHA 不符或工作树有改动；临时目录非新建本地 NTFS 普通目录；依赖缺失；任何测试失败或结果含糊。遇到停止条件不提权、不改设置、不安装软件。

## 1. 账户和令牌

1. 登录 Windows 设置显示为“标准用户”的 Zhangdeng-UAT 账户，打开普通 PowerShell。
2. 运行 python .\rename_uat_token_check.py（按实际附件目录定位）。
3. 继续条件：is_app_container=false、is_elevated=false、is_administrator_member=false、eligible_process_token=true；还要独立确认 Windows 账户类型确为标准用户。
4. 记录 Windows 版本/build、Python 版本和位数、当前账户类型及本地 NTFS 卷。不要改账户组、UAC、执行策略或安全防护。

## 2. 固定源码与隔离目录

1. 使用 PR #35 产品源 SHA 642ce369793429629a29170f8dd5978396dc5760；不运行 EXE。进入已有代码检出根目录，检查 git rev-parse HEAD 精确匹配且 git status --short 为空。
2. 在用户 TEMP 下生成 GUID 唯一路径，创建前断言不存在。只在其下创建 Temp、LocalAppData、Logs 子目录。
3. 仅当前 PowerShell 进程设置 TEMP、TMP、LOCALAPPDATA 到以上子目录；先保存旧值，结束后恢复。正式用户数据库和资料不参与。
4. 不安装依赖。pytest 或导入依赖缺失即停止。

## 3. 运行原 7 项并记录 NTSTATUS

在源码根目录先执行 python -m pytest --collect-only -q tests/test_v03b.py，并记录精确完整测试 ID。设置环境变量 ZD_RENAME_DIAG_LOG 为本次唯一目录的 Logs\rename-ntstatus.jsonl。收集到的原 7 项函数名为：

1. test_rename_rules_preserve_extensions_and_preview_matches_result
2. test_duplicate_confirmed_request_is_rejected_and_written_once
3. test_concurrent_repeated_request_claims_only_once
4. test_partial_failure_records_each_item_and_stops_after_permission_revoke
5. test_recovery_requires_inspection_and_fresh_confirmation
6. test_permission_revoke_waits_until_current_file_operation_finishes
7. test_cross_service_revocation_timeout_does_not_claim_success

当前源的测试类名为 FileSkillsTests。确认 collect-only 输出一致后，在 PowerShell 创建 ID 数组并运行附带诊断脚本：
$ids = @('tests/test_v03b.py::FileSkillsTests::test_rename_rules_preserve_extensions_and_preview_matches_result','tests/test_v03b.py::FileSkillsTests::test_duplicate_confirmed_request_is_rejected_and_written_once','tests/test_v03b.py::FileSkillsTests::test_concurrent_repeated_request_claims_only_once','tests/test_v03b.py::FileSkillsTests::test_partial_failure_records_each_item_and_stops_after_permission_revoke','tests/test_v03b.py::FileSkillsTests::test_recovery_requires_inspection_and_fresh_confirmation','tests/test_v03b.py::FileSkillsTests::test_permission_revoke_waits_until_current_file_operation_finishes','tests/test_v03b.py::FileSkillsTests::test_cross_service_revocation_timeout_does_not_claim_success')
python '<附件目录>\rename_ntstatus_diag.py' @ids -q -ra
记录 $LASTEXITCODE、pytest 摘要与诊断 JSONL。若实际类名与示例不一致，仅按 collect-only 的真实 ID 修改数组，不改测试断言。

第八项 test_windows_short_path_alias_keeps_rename_authorized_and_identity_checked 是后续发现的额外用例，可单独追加并分开记录。原七项不得和第八项混为一项结果。

## 4. 清理与反馈

诊断文件记录 NtSetInformationFile 原始 NTSTATUS、IO_STATUS_BLOCK.Status/Information、信息类和转换的 Win32 错误。保留环境摘要和测试结果；向审核方仅提交用例 ID、错误码、NTSTATUS、SHA 和脱敏环境字段，不公开用户名/私人路径。

七项全部通过后，才将对应 Windows 11 标准账户范围记为 PASS。任一失败则标 FAIL/BLOCKED；不把失败当作授权成功，不用普通绝对路径重命名替代。

检查本次唯一目录位于 TEMP 内、不是重解析点且只包含本次文件。保存所需结果后，只删除这个精确目录，不清理 TEMP 父目录或其他路径。最后恢复进程级环境变量。禁止提权、改执行策略、关闭防护、安装依赖、运行候审 EXE 或触碰正式数据。