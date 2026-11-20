# KNOWLEDGE-CORE02 test safety manifest

Date: 2026-11-20. Scope: the isolated `v2-knowledge-core02` source snapshot only.

## Execution gate

No pytest collection or execution is permitted without this manifest and the
fail-fast plugin `knowledge_core02_test_safety.py`. Run with
`QT_QPA_PLATFORM=offscreen` set before Python starts, and load the plugin with
`-p knowledge_core02_test_safety`. The plugin rejects visible Tk windows,
browser/program launches, shell commands, network connections and unreviewed
child processes. V2 Qt tests may call `show()` only while Qt is explicitly
offscreen; this is programmatic QML verification, not visible GUI acceptance.
No screenshots, DPI changes or desktop control are in scope.

The only child-process forms permitted by the guard are the statically reviewed
Python `-c` checks used by selected V2/V09 tests (with offscreen Qt inherited or
explicitly supplied), and the pathless V09 `windows_ntfs_probe_v05.py` which
creates files only below its own fresh randomized temporary directory. `shell`
execution and all other child processes fail immediately. Native file identity
checks in V1 tests are limited by the reviewed fixtures/services to their
temporary synthetic roots; no actual user files are test inputs.

## V2 module whitelist

Only these 33 modules under `v2/app/tests` are permitted for the full V2 run:

`test_app_core_closure01.py`, `test_app_core01.py`, `test_app_core02.py`,
`test_app_core03.py`, `test_app_core04.py`, `test_command_navigation_qml.py`,
`test_command_navigation.py`, `test_device_core_closure01.py`,
`test_device_core01_mode.py`, `test_device_core01_qml.py`,
`test_device_core01.py`, `test_device_core02_qml.py`, `test_device_core02.py`,
`test_device_core03.py`, `test_device_core04.py`,
`test_file_rename_preview.py`, `test_file_search_qml.py`,
`test_file_search.py`, `test_file_task_history_qml.py`,
`test_file_task_history.py`, `test_personal_knowledge_lab.py`,
`test_plan_preview_qml.py`, `test_plan_preview.py`,
`test_product_integration_qml.py`, `test_product_integration.py`,
`test_qml_smoke.py`, `test_window_switch_qml.py`,
`test_workspace_core_qml.py`, `test_workspace_core.py`,
`test_workspace_history_qml.py`, `test_workspace_history.py`,
`test_workspace_integration_qml.py`, `test_workspace_integration.py`, and
`test_workspace_state.py`.

No root-wide `tests/` collection is allowed.

## V1 regression whitelist and explicit exclusion

The V1 regression set is limited to these reviewed modules:

`tests/test_g6b_win01_fix02_monitor_poll.py`,
`tests/test_sb005b_quick_commands.py`, `tests/test_sb005c_fix01.py`,
`tests/test_sb005c_text.py`, `tests/test_sb005d_diagnostics.py`,
`tests/test_sb005e_navigation.py`, `tests/test_v02.py`, `tests/test_v03a.py`,
`tests/test_v03c.py`, `tests/test_v04a.py`, `tests/test_v04c.py`,
`tests/test_v05a.py`, `tests/test_v05a_fix01_win32_abi.py`, and
`tests/test_sb007b_g3_personal_knowledge.py`.

From `test_sb005e_navigation.py`, do **not** run these four Tk-creating test
functions (seven parameterized cases in prior collection):

- `test_real_tk_navigation_returns_to_source_and_escape_keeps_parent_alive`
- `test_navigation_layout_adapts_and_keeps_full_selected_name_and_status`
- `test_navigation_footer_and_scrollable_content_stay_inside_work_area`
- `test_navigation_native_window_and_footer_fit_reported_work_area`

The whole module is not eligible for a broad invocation: only explicitly named
remaining node IDs may run. The fail-fast Tk patch is a second safety barrier,
not a substitute for node-ID exclusion. `test_sb007b_g3_personal_knowledge.py`
uses a native read-only file identity API for generated temporary fixtures and
the V1 service's bounded synthetic-file read path; it is included because this
batch changes that V1 API adapter boundary. No clipboard API is accessed; the
clipboard regression uses a fake object.

## V09 whitelist

Only the eleven Python test modules in the exact historical project
`D:\codex\zhangdeng-v2-workspace-core01\v2\experiments\V09\zhangdeng_v2_archlab\tests`
are eligible: `test_contracts.py`, `test_durable_journal_spike.py`,
`test_golden_contracts.py`, `test_preview_freshness_v07.py`,
`test_preview_guard_v06.py`, `test_sandbox_file_spike.py`,
`test_source_structure.py`, `test_v08_sqlite_handle_cleanup.py`,
`test_v09_qml_smoke_static.py`, `test_windows_ntfs_v08_gate.py`, and
`test_windows_v05_static.py`. The NTFS probe test runs only its platform
classification and static contract; the test itself skips actual probing on
Windows and reports `NOT_RUN` elsewhere. No standalone GUI scripts are allowed.

## Exclusions and reporting

Excluded: all root test modules outside the named V1 whitelist; the four Tk
functions above; any actual visible Qt/Tk window; all desktop automation,
screenshots and DPI measurements; Windows native rename execution; browsing,
real application launch, real clipboard access, networking, external paths,
formal databases, and real personal records. V03B remains `UNRESOLVED`,
FILE-CORE03 remains `LOCKED`. All test commands must name explicit files or
node IDs from the whitelist and include the guard plugin. Reports must keep
programmatic offscreen checks separate from visible GUI status.
