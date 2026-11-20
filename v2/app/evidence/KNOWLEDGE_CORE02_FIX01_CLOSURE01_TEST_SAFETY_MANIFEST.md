# KNOWLEDGE-CORE02-FIX01-CLOSURE01 Test Safety Manifest

## Reviewed test paths and side effects

Before collection, reviewed the new test bodies and their called helpers in `test_personal_knowledge_lab.py`, `test_qml_smoke.py`, `PersonalKnowledgeLabAdapter`, `PersonalKnowledgeBridge`, `App.qml`, `PersonalKnowledgePage.qml`, V1 `PersonalKnowledgeService`, `TaskService`, and `LocalStore`.

- Domain tests use only `TemporaryDirectory`, the fixed `attach_fixed_index_lab()` synthetic sources, isolated SQLite, and real V1 `PersonalKnowledgeService` methods. The revocation/re-consent case invokes `disable_indexing` and `enable_indexing(user_confirmed=True)` only with the directory ID returned by that disposable fixture. No external directory, clipboard, real/private data, program launch, or user database path is supplied.
- QML cases reuse the reviewed QQuick smoke harness. `QT_QPA_PLATFORM=offscreen` and the existing guard plugin are required; the QML window is created only in Qt's offscreen platform and is never visible on the Windows desktop. The new interactions use the real `PersonalKnowledgeBridge`, real fixed synthetic adapter, and the same temporary SQLite fixture. They do not call Windows UI automation, Tk, shell, subprocess, sockets, or browser APIs. C01 seeds nested cache with a synchronous call to the real V1 build service, then uses captured QML dialogs for scope shrink, expansion, re-consent and duplicate registration; it does not exercise the unrelated background build UI in this QML test.
- The code paths under test are bounded: one synthetic root, the existing fixed fixture set, V1's existing index limits, a single worker, and explicit event polling. Direct V1 revocation/re-consent in C02 simulates the separate service operation after a completed search future and before the QML bridge publishes it.
- The test module has four existing manually filtered Tk-producing V1 functions excluded from all FIX01 whitelists. None of the seven closure node IDs imports or invokes those functions.

## Explicit closure node whitelist

Collection and execution are limited to these seven node IDs, with `-p knowledge_core02_test_safety` and `QT_QPA_PLATFORM=offscreen`:

1. `v2/app/tests/test_personal_knowledge_lab.py::test_red_closure01_first_layer_scope_changes_keep_v1_consent_in_known_state`
2. `v2/app/tests/test_personal_knowledge_lab.py::test_red_closure01_old_search_result_is_rejected_after_v1_consent_cycle`
3. `v2/app/tests/test_personal_knowledge_lab.py::test_red_closure01_reconsent_invalidates_confirmation_without_cache_difference`
4. `v2/app/tests/test_personal_knowledge_lab.py::test_red_closure01_stale_confirmation_and_cancel_do_not_clear_replacement`
5. `v2/app/tests/test_qml_smoke.py::QmlShellSmokeTests::test_closure01_qml_directory_scope_change_and_duplicate_are_verified`
6. `v2/app/tests/test_qml_smoke.py::QmlShellSmokeTests::test_closure01_qml_discards_results_after_worker_then_consent_cycle`
7. `v2/app/tests/test_qml_smoke.py::QmlShellSmokeTests::test_closure01_qml_stale_dialog_callbacks_leave_replacement_confirmation`

The first command is collection only. RED and GREEN each use the same seven explicit node IDs. The knowledge-domain RED/GREEN and QML RED/GREEN logs are separated. No root-wide test discovery and no unreviewed V1 suite are permitted.

The V2 virtual-environment interpreter is used with its own PySide6 directory before the existing pytest provider directory on `PYTHONPATH`; no package is installed. Child process creation remains governed by the existing exact command/script hash allowlist. QML interaction is programmatic/offscreen only and is not Windows visible-GUI acceptance.

## Closure outcomes to verify

- C01: real V1 directory registration preserves the consent row when its valid scope is narrowed; only out-of-scope cache rows are purged; recursive expansion requires fresh body consent; repeated equal authorization does not create an unknown operation.
- C02: a search future contains a real V1 hit, then V1 revokes consent and clears cache and re-consents without rebuilding. The old worker result must be rejected before Bridge/QML publication. An old pending confirmation must also be invalidated by the private-store authorization-cycle change, even when cache counts are equal.
- C03: a canceled confirmation A is replaced by B; delayed confirm and cancel callbacks for A must be side-effect free and must leave B consumable. QML's captured token must be the token used by its confirmation/cancel buttons.

## Execution notes

- The first GREEN collection command was run from the wrong directory and collected no tests; `KNOWLEDGE_CORE02_FIX01_CLOSURE01_GREEN_COLLECT_CWD_FAILURE.log` preserves the error. No test executed in that attempt.
- One QML C01 smoke attempt that also started the V1 bounded source-build worker stalled in the Windows `ctypes.WinDLL("kernel32")`/path identity helper. This was captured in `KNOWLEDGE_CORE02_FIX01_CLOSURE01_QML_C01_DIAGNOSTIC_FAIL2.log`; V1 was not changed. Because build-worker behavior is outside this closure scope, QML C01 now prepares its synthetic cache synchronously through the real V1 service and tests actual QML authorization callbacks. Domain tests still exercise the build adapter path.
- Final seven-node GREEN collection and execution are recorded in `KNOWLEDGE_CORE02_FIX01_CLOSURE01_GREEN_COLLECT.log` and `KNOWLEDGE_CORE02_FIX01_CLOSURE01_GREEN.log`.

