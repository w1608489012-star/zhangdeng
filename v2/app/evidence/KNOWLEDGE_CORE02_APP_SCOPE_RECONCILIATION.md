# APP 回归 102 / 107 项范围核对

日期：2026-11-20。用途：核对 KNOWLEDGE-CORE02 任务书要求保留的应用回归计数差异；不重新运行或覆盖历史结果。

## 已保存证据

- 102 项结果：`v2/app/evidence/KNOWLEDGE_CORE01_APP_REGRESSION.log`，末尾为 `102 passed, 2 skipped in 52.92s`；两项 skip 是 Windows 限制下的合成 hard-link / symlink 夹具。
- 107 项结果：`v2/verification/evidence/APP_CORE_CLOSURE01_APP01_04_SANITIZED.log`，汇总为 `107 passed, 2 skipped in 59.71s`。
- 107 项日志中新增、且 102 项日志中没有的五个节点均来自 `v2/app/tests/test_window_switch_qml.py`：

  1. `test_click_path_refreshes_fixed_window_rows_and_read_only_workspace_view`
  2. `test_confirm_button_runs_only_fixed_substitute_then_audited_history`
  3. `test_confirmation_dialog_requires_explicit_click_and_cancel_is_memory_only`
  4. `test_escape_dismisses_confirmation_without_creating_database_facts`
  5. `test_window_lab_geometry_at_two_logic_sizes_is_programmatic_only`

## 结论

差值恰为五项，均为 APP-CORE04 窗口切换页面的 QML 程序性测试；两次结果各有相同的两项 Windows 文件链接夹具 skip。此项解释的是测试范围差异，不将五项补记为真实窗口/桌面验收。KNOWLEDGE-CORE02 当前白名单 V2 全量包含窗口切换测试，实际结果见 `KNOWLEDGE_CORE02_V2_FULL.log`。
