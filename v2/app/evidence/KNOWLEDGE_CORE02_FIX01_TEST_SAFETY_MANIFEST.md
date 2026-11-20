# KNOWLEDGE-CORE02-FIX01 Test Safety Manifest

Date: 2026-11-20. Reviewed source snapshot: taskbook parent `e651cb50732f6d5853460d2c317e93c81cadd17b`; branch taskbook `7f58a3003c5bddb1d17203fa2530feed83cb8a87`. No pytest collection or execution has occurred before this manifest.

## Source and call-chain review

- Reviewed the full FIX01 taskbook and the V2 personal-knowledge adapter, Bridge, QML routes, isolated `WorkspaceCore`/service construction, V1 `PersonalKnowledgeService`, `TaskService`, `PermissionService`, and `LocalStore` storage/permission APIs.
- Reviewed every subprocess call in the selected V2 and V09 test files. Replaced dynamic V2 `python -c` startup programs with three checked-in, bounded helpers. Two inline programs remain: a fixed V2 import-boundary assertion and a fixed V09 crash-recovery worker. No V1 test in the selected set launches a subprocess.
- The selected V2 knowledge tests use `TemporaryDirectory`, the fixed V2 synthetic roots, and disposable SQLite files. They do not read external documents, clipboard data, real personal directories, network resources, or the user's database. QML `.show()` calls are offscreen programmatic checks and are not GUI acceptance.
- The V1 regression set is inherited from the preceding reviewed safety manifest. The `test_sb005e_navigation.py` invocation uses explicit node IDs only. Four Tk-creating functions and all seven parameterized instances are explicitly excluded.
- V09 is restricted to the eleven listed Python test modules. Its crash child receives only its test-owned temporary root, 48-character marker, plan ID and one of three fixed crash points. Its NTFS probe accepts no path arguments and only creates a random `TemporaryDirectory`; the Windows test is explicitly skipped on Windows. No V09 GUI scripts are included.

## Fail-closed process policy

The plugin `knowledge_core02_test_safety.py` rejects all children except the exact forms below. It checks the absolute current `sys.executable`, complete argv shape, trusted working directory, timeout, text capture, `shell=False` or omitted default, inherited environment delta, and the SHA-256 of inline code or trusted script bytes. It has no code-length rule. A hash mismatch, unknown argument, path, flag, environment change or process option blocks before process creation.

| Purpose | Exact executable/arguments | Trusted cwd | Code/script SHA-256 | Environment |
|---|---|---|---|---|
| V2 default startup import boundary | `sys.executable -c <fixed source>`; exactly 3 argv items | `v2/app` | `6a5a2b528467659b77d0432f168bccee130e790ec6b13d5bc323adb92785d044` | parent env with `PYTHONUTF8` removed, `PYTHONPATH=<v2/app>`; inherited Qt must be offscreen |
| V09 abrupt-journal recovery | `sys.executable -c <fixed worker> <random root> <marker> <plan id> <scenario>`; exactly 7 argv items | Historical V09 project root | `a6e33d2a0f170f9b1fb3f34f2c6b3ff091e4837d8bab563f9b33d1b19c22bf96` | inherited test env; offscreen required; root must be an immediate child of system temp with V09 marker and prefix |
| V09 Windows probe | `sys.executable <absolute tools/windows_ntfs_probe_v05.py>`; no extra args | inherited cwd | `d114dc7efdc8d629917e4a4b2d799ba978d83f94a1ab8ddaa4d7262ffdc417d2` | inherited test env; offscreen required; script has no path CLI and owns a fresh randomized temp directory |
| V2 non-file-mode import helper | `sys.executable <trusted helper> [one of three fixed demo/plan flags]` | repository root | `3e2f9076133e1525f6a01b4299c3e46537cf8ab441370caed326c59f3202ce60` | only reviewed Qt-offscreen/software and UTF-8 overrides |
| V2 FILE-LAB bridge helper | `sys.executable <trusted helper>`; no extra args | repository root | `bf748561ea528de12745ac3514d0b8d105685274324edaeaeb2f88b26e23a650` | only reviewed Qt-offscreen/software and UTF-8 overrides |
| V2 FILE-LAB adapter helper | `sys.executable <trusted helper>`; no extra args | repository root | `7fb9413f95d1b34f607aed4272345cbfee91df266b49d39194a4d1a697978f0f` | only reviewed Qt-offscreen/software and UTF-8 overrides |

`QT_QPA_PLATFORM=offscreen` is a guard condition only; it is not treated as proof against Tk, shell, network or file effects. The plugin independently blocks Tk/Toplevel creation, web/file launching, OS shell calls and socket connection attempts. Anything not in the table is denied.

## Explicit test scopes

1. V2 application full suite: all `v2/app/tests/test_*.py` modules listed in the prior manifest plus `test_knowledge_core02_safety.py`; no root-level `tests/` discovery.
2. Knowledge full suite: the single reviewed `v2/app/tests/test_personal_knowledge_lab.py` module, including the new FIX01 RED cases.
3. Application security regression: `test_app_core01.py`, `test_app_core02.py`, `test_app_core03.py`, `test_app_core04.py`, and `test_app_core_closure01.py`.
4. V1 regression whitelist: `test_g6b_win01_fix02_monitor_poll.py`, `test_sb005b_quick_commands.py`, `test_sb005c_fix01.py`, `test_sb005c_text.py`, `test_sb005d_diagnostics.py`, `test_v02.py`, `test_v03a.py`, `test_v03c.py`, `test_v04a.py`, `test_v04c.py`, `test_v05a.py`, `test_v05a_fix01_win32_abi.py`, and `test_sb007b_g3_personal_knowledge.py`, plus the 18 explicit non-Tk node IDs from `test_sb005e_navigation.py` recorded in the prior manifest.
5. V09 regression: only the 11 modules recorded in `KNOWLEDGE_CORE02_TEST_SAFETY_MANIFEST.md` from the historical V09 project. No other root tests, broad discovery, GUI test, native rename execution, or external-path test is permitted.

The exact pytest collection and test commands will be recorded before their execution. The four Tk test functions remain excluded regardless of environment mode.

## FIX01 RED case list

The first targeted execution is limited to these new cases in the isolated SQLite knowledge module; safety-guard unit cases are run separately and launch no children:

- `test_red_pk02_01_index_first_then_flash_uses_one_verified_private_database`
- `test_pk02_01_flash_first_and_repeated_alternation_keeps_shared_db_identity`
- `test_red_pk02_01_directory_guard_rejects_preexisting_heterogeneous_rows`
- `test_red_pk02_01_directory_guard_rejects_spoofed_existing_trigger_definition`
- `test_red_pk02_01_directory_guard_blocks_cross_connection_identity_id`
- `test_red_pk02_01_directory_guard_blocks_cross_connection_replace`
- `test_red_pk02_01_directory_guard_blocks_cross_connection_wrong_identity_insert`
- `test_red_pk02_01_directory_authorization_rejects_stored_root_identity_mismatch`
- `test_red_pk02_02_permission_revocation_after_worker_result_blocks_publication`
- `test_red_pk02_02_body_consent_revocation_after_result_blocks_publication`
- `test_red_pk02_03_build_and_revoke_cannot_bypass_confirmation_tokens`
- `test_red_pk02_03_authorization_intent_expires_and_permission_change_invalidates_it`
- `test_red_pk02_04_unknown_index_operation_cannot_switch_target_or_be_cleared_by_other_target`
- `test_red_pk02_04_completed_but_unverified_worker_blocks_close_and_temp_cleanup`
- `test_red_pk02_04_isolated_resource_owner_preserves_database_when_closer_refuses`
- `test_red_pk02_04_deferred_shutdown_rejects_false_resource_close_in_both_paths`
- `test_red_pk01_delete_noop_does_not_hide_same_summary_body_change`
- `test_unknown_python_c_and_shell_child_are_denied_without_execution`
- `test_trusted_helper_requires_exact_path_hash_cwd_and_environment`

The targeted collection record is `KNOWLEDGE_CORE02_FIX01_RED_COLLECT_RETRY.log` (48 cases collected, no case executed). The preceding interpreter discovery attempt failed before collection because the selected virtual environment has no pytest module; no test code was run in that attempt.

## FIX01 whitelist reconciliation and subprocess-run guard

Before the final run, the V2 whitelist was reconciled against the actual test directory. The previous manifest heading said 33 modules, but its enumerated V2 list contains 34 filenames. The current FIX01 suite adds `test_knowledge_core02_qml_contract.py` and `test_knowledge_core02_safety.py`; both were read before the final run. The QML-contract module imports only `pathlib`, reads one checked-in QML source as UTF-8, and performs string assertions. The safety module tests the child-process guard; its negative child cases are blocked by the guard before process creation. Neither module opens a window, accesses external documents, connects to the network, or writes user data.

Final V2 whitelist: all 34 filenames enumerated in `KNOWLEDGE_CORE02_TEST_SAFETY_MANIFEST.md`, plus the two FIX01 modules above (36 explicit file paths total). The final command and result are recorded in `KNOWLEDGE_CORE02_FIX01_V2_FULL_COLLECT_FINAL.log` and `KNOWLEDGE_CORE02_FIX01_V2_FULL.log`; 472 tests were collected, 465 passed and 7 skipped. An earlier wildcard run completed before this reconciliation; it included those same two reviewed-on-inspection modules. Its exact result is retained, and the final verification was rerun only after reviewing the additions and naming the whitelist explicitly.

The V2 full run uses explicit paths, `-p knowledge_core02_test_safety`, the reviewed Python 3.12 virtual environment, and an offscreen Qt environment. This is a test harness setting only, not GUI acceptance or an independent security guarantee.

The child guard does not authorize subprocesses by source length or offscreen mode. `subprocess.run` receives a temporary, thread-local, one-use ticket only after the original invocation matches the exact reviewed executable, argv/code-or-script hash, cwd, timeout, environment, capture settings and `shell=False` policy. The `Popen` layer then accepts only the corresponding normalized argument form and consumes that ticket once. Direct `Popen`, altered run parameters, unknown code, paths, flags, environment deltas, nested calls and shell execution remain denied. Unit and approved-caller results are in `KNOWLEDGE_CORE02_FIX01_CHILD_GUARD_GREEN.log`, `KNOWLEDGE_CORE02_FIX01_CHILD_GUARD_GREEN_CALLERS.log`, and `KNOWLEDGE_CORE02_FIX01_SAFETY_TESTS.log`.

## FIX01 final run record

| Scope | Exact evidence | Result |
|---|---|---|
| Knowledge domain | `KNOWLEDGE_CORE02_FIX01_KNOWLEDGE_FULL.log` | 57 passed, 1 skipped; skipped case is a synthetic hard-link fixture denied by Windows policy |
| V2 full | `KNOWLEDGE_CORE02_FIX01_V2_FULL.log` and final collect log | 472 collected; 465 passed, 7 skipped |
| Application security | `KNOWLEDGE_CORE02_FIX01_APP_SECURITY.log` | 102 passed, 2 skipped |
| V1 safe whitelist | `KNOWLEDGE_CORE02_FIX01_V1_SAFE.log` | 272 passed, 5 skipped; seven Tk parameter instances excluded by explicit node-ID filtering |
| V09 safe whitelist | `KNOWLEDGE_CORE02_FIX01_V09_SAFE.log` | 50 passed, 30 skipped; Windows-only native probe remains skipped by its existing contract |
| Compile | `KNOWLEDGE_CORE02_FIX01_COMPILEALL.log` | Python 3.12 `compileall` passed |
| Native Git whitespace/status | `KNOWLEDGE_CORE02_FIX01_GIT_DIFF_CHECK.log` | blocked: this exported workspace has no `.git` directory; no API-based substitute is claimed |

True visible GUI, desktop control, screenshots, DPI and manual QML interaction remain `NOT_RUN`.
