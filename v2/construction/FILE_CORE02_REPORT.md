# 掌灯 V2｜FILE-CORE02 施工与验收报告

日期：2026-11-17
分支：`v2-file-core02-rename-preview`
基线：`v2-file-core01-readonly-search` @ `b64d2d18c02a56e92a2454fc60a959880f6ea67c`
范围：Windows 11、Python 3.12.4、PySide6 6.8.3；仅隔离 SQLite 与自动创建的合成目录。

## 已完成

- 新增 `FileRenamePreviewAdapter`，与 FILE-CORE01 搜索共用同一个 V1 `TaskService`、`LocalStore`、隔离数据库和临时根目录。适配器通过 V1 `prepare_file_rename(directory_id, source_paths, RenameRule)` 生成真实预览，并通过 V1 `cancel_file_plan(task_id)` 取消；V2 没有自建权限判定来替代 V1 授权。
- 在 FILE-LAB 中添加独立合成重命名目录及文件，预置已有目标名和一个非递归子目录。原四个搜索目录仍不可用于重命名；只有新合成目录具有 V1 重命名预览授权。支持经过校验的 prefix、suffix、replace 三种规则，最多选择 20 项。
- FILE-CORE01 的搜索结果由 Python 保留完整目录 ID、路径、文件身份和搜索代次。QML 只收到当次结果的短期不透明选择键、文件名和根内相对路径；任务 ID、目录 ID、文件身份及绝对路径不进入 QML。过时代次、重复项、已改变文件、越权目录和无效规则均拒绝生成。
- `FilesPage.qml` 增加规则、勾选、预览和取消界面。搜索授权与重命名预览授权分别呈现；预览列出临时计划版本、源文件名、拟改名、逐项预检、冲突及未纳入数量。界面不提供批准或执行入口，也不显示“已重命名”。
- 显式预览及取消会在专属临时 SQLite 中形成 V1 任务、计划、项目状态、事件和审计记录。适配器会复读并核对完整 task/plan/item/event 关联；取消还要求 task 与 plan 均为 cancelled、项目均为 not_attempted，并匹配 `file.rename`、`filesystem.rename`、`user_cancel` 审计事实。任一部分不一致时标记未知并阻止新计划或切换，不自动重试。
- 冲突项不作为可预览条目显示，且有排除计数。若全部条目均被拒绝，V1 会在创建 task/plan 前拒绝请求；V2 明确报告未生成计划，不伪造 SQLite 记录。部分有效时只核验 V1 实际保存的项目。
- 页面离开、选择变化、搜索条件变化、刷新与导航都先走未解决计划的取消核验。取消不能验证时保留 UNKNOWN 并阻断可能丢失上下文的操作。

## RED / GREEN 与测试结果

| 检查 | 结果 | 证据 |
|---|---|---|
| 原分支文件页功能合同 RED | 从基线提交读取旧 `FilesPage.qml`，预期重命名预览控件不存在，测试失败 | `v2/app/evidence/file_core02_ui_contract_red.log` |
| 适配器 RED | 实现前测试导入 `domain.file_rename_preview` 失败，模块不存在 | `v2/app/evidence/file_core02_red.log` |
| FILE-CORE02 首轮 V2 全量 GREEN | 173 项，172 通过、1 跳过，退出码 0 | `v2/app/evidence/file_core02_v2_all_final.log` |
| 重命名适配器定向 GREEN | 18 项通过，包含预置冲突目标与非递归子目录检查 | `v2/app/evidence/file_core02_rename_adapter_green.log` |
| 文件预览与取消自动化 | 已包含在 V2 全量；覆盖三种规则、冲突、授权撤销、文件身份变化、代次失效、取消审计错配、未知态阻断及源文件元数据不变 | `v2/app/tests/test_file_rename_preview.py` |
| Qt 程序性鼠标验收 | offscreen 900×650；搜索并选择项目，显示计划版本、部分冲突与未纳入项，生成并取消核验计划通过；定向 1 项通过 | `v2/app/evidence/file_core02_qml_conflict_green.log` |
| 实验模式初始化 | 在独立子进程以隔离数据库和 `--dev-file-lab` 初始化应用；确认搜索与重命名适配器均创建 | `v2/app/evidence/file_core02_filelab_init_final.log` |
| V1 快捷命令 | 19 项通过 | `v2/app/evidence/file_core02_v1_quick_commands_final.log` |
| V1 V03C | 32 项通过 | `v2/app/evidence/file_core02_v1_v03c_final.log` |
| V1 V04C | 31 项通过 | `v2/app/evidence/file_core02_v1_v04c_final.log` |
| V1 文件搜索定向回归 | 6 项中 5 通过、1 跳过（当前 Windows 策略不能创建测试符号链接） | `v2/app/evidence/file_core02_v1_file_search_focused_final.log` |
| V1 V03B 已知失败 | 38 项中 8 失败、5 跳过；失败名称与 FILE-CORE01-FIX01 同环境基线对照相同 | `v2/app/evidence/file_core02_v1_v03b_known_failures_final.log`、`v2/app/evidence/file_core01_fix01_v03b_comparison.txt` |
| V09 回归 | 80 项，50 通过、30 平台跳过，退出码 0 | `v2/app/evidence/file_core02_v09_regression_final.log` |
| 静态检查 | `compileall` 与 `git diff --check` 均通过；未改动 `src/` | `v2/app/evidence/file_core02_static_checks_final.log` |

V03B 的 8 项失败仍保留为既有风险，具体为：

1. `test_concurrent_repeated_request_claims_only_once`
2. `test_cross_service_revocation_timeout_does_not_claim_success`
3. `test_duplicate_confirmed_request_is_rejected_and_written_once`
4. `test_partial_failure_records_each_item_and_stops_after_permission_revoke`
5. `test_permission_revoke_waits_until_current_file_operation_finishes`
6. `test_recovery_requires_inspection_and_fresh_confirmation`
7. `test_rename_rules_preserve_extensions_and_preview_matches_result`
8. `test_windows_short_path_alias_keeps_rename_authorized_and_identity_checked`

这 8 项在 FILE-CORE01-FIX01 的施工前后同环境对照中完全一致，当前仍为 8 FAIL / 5 SKIP；其中一项含 WinError 6。共同原因未确认，不能据此判断是环境限制还是既有 V1 缺陷。本批没有修改 V1 源码，也没有把这些测试算作通过。跳过项包括大小写敏感目录、UNC/重解析点、硬链接或符号链接能力受限的用例。

首轮全量测试发现初始化测试在同进程创建 Qt 应用时会与其它 QML 测试争用 Qt 单例；随后把初始化验证改为新进程，并在最终全量中重跑通过。首次单独 V1 回归调用的工作目录及 `PYTHONPATH` 不匹配，相关失败日志保留在 `*_harness_failed.log`；从 `tests/` 目录并加入仓库 `src/` 后的最终日志如上。以上均为测试启动方式问题，不计入产品测试通过数。

## FILE-CORE02-FIX01 状态交接修复

- V1 取消结果完整核验后，把刚取消的计划摘要移入独立历史状态，并清空当前预览条目、当前计划版本及当前冲突/未纳入计数。V1 的任务、计划、逐项、事件和审计记录保留在隔离 SQLite 中，不删除或改写数据库事实。
- 当前计划版本只在存在待核验计划时显示。最近已取消计划单独显示为历史摘要；规则修改、重新选择文件和下一次生成失败都不会把历史条目冒充为当前待确认内容。
- 如果新尝试未得到 V1 逐项冲突记录，当前摘要显示“冲突数量未核验”，不显示无证据支持的“冲突 0 项”。历史计划若曾由 V1 预览对象核验出 0 项冲突，历史栏可保留该已知数字。
- 取消异常或状态不一致时保留当前计划条目和取消前数据库证据，界面标记 UNKNOWN，继续阻止改规则、改选择或新建预览。
- RED 在旧实现下复现取消后旧条目仍显示、计划版本仍作为当前版本、以及失败新预览与旧计划混显；RED 日志：`v2/app/evidence/file_core02_fix01_red.log`。定向 GREEN 10 项（适配器 6、Qt 页面 4）：`v2/app/evidence/file_core02_fix01_target_green.log`。
- FIX01 V2 全量：178 项，177 通过、1 跳过，退出码 0；保留原 173 项，并新增 5 项状态交接与 QML 回归：`v2/app/evidence/file_core02_fix01_v2_all_final.log`。
- FIX01 V1 回归：快捷命令 19、V03C 32、V04C 31 均通过；文件搜索 5 通过、1 跳过；V09 50 通过、30 跳过。日志分别为 `file_core02_fix01_v1_quick_commands.log`、`file_core02_fix01_v1_v03c.log`、`file_core02_fix01_v1_v04c.log`、`file_core02_fix01_v1_file_search.log`、`file_core02_fix01_v09.log`。
- V03B 仍为 38 项中 8 失败、5 跳过，失败用例与既有同环境基线一致。本批新增/更新的测试日志将绝对 Windows 路径替换为 `<ABSOLUTE_PATH>`；V03B 用例名、断言、跳过原因和 WinError 6 保留于 `file_core02_v1_v03b_known_failures_final.log`。路径扫描确认当前日志无残余绝对路径。
- 此次只提交了已脱敏的当前日志，没有重写历史；先前远端提交中的旧 V03B 日志版本仍可从 Git 历史查看。
- FIX01 静态检查日志：`v2/app/evidence/file_core02_fix01_static_checks_final.log`。可见窗口及人工 GUI 验收仍为 **NOT_RUN**。

## 数据与安全边界

- 本批 V2 预览仅面对应用自动创建的合成临时目录；读取 V1 预检结果，不修改文件名、内容或时间戳。取消同样写入临时 SQLite 的 task/plan 状态、逐项状态、事件及审计。
- 自动化测试用临时 SQLite/合成夹具；没有连接正式数据库、扫描真实目录或接入用户文件。
- 没有调用 V1 的 `approve_file_rename`、`issue_file_rename`、`claim_file_rename`、`execute_file_rename_request`、`FileOperationService.execute_rename`，也没有对 V2 暴露批准或执行 slot。
- 未进行真实文件重命名、真实执行或用户授权；没有修改 V1 `main` 或 `src/`。

## 验收限制与遗留风险

- 可见窗口及人工 GUI 验收：**NOT_RUN**。900×650 检查是在 Qt offscreen 测试引擎中的程序性鼠标交互，不代表真实桌面窗口或人工验收。
- V03B 上述 8 项 V1 改名执行回归仍失败；本轮范围只有真实预览与取消，未开启并行修复，也不构成改名执行安全证据。
- 临时 SQLite 会在正常退出时由实验夹具清理；进程崩溃时不承诺自动清理。预览与取消写库这一副作用在模式说明中明确呈现。
- 此交付不实现 FILE-CORE03，不接正式目录、不开放任意路径、不发布，也不冻结 V2 架构。
