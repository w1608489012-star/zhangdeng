# DEF-CENTRAL-FIX01 evidence index

This directory is the evidence set for the local candidate described in `v2/construction/FINAL_BATCH05_PHASE02_DEF_CENTRAL_FIX01_REPORT.md`.

## Contents

- `inputs/DEF_CENTRAL_REVIEW01/`: byte-for-byte copy of the 18 manifest-listed independent-review files plus the original SHA256SUMS file.
- `inputs/DEF14_SOURCE_CONTRACT.md`: source contract for FUNC-41 migration behavior.
- `probes/`: reproducible synthetic-only scripts used in this round. They do not modify formal tests or pins.
- `raw/migration_authorization_probe.json`: baseline RED, candidate GREEN, real V1 service denials, source/target facts and injected rollback result.
- `raw/service_status_probe.json`: actual Python service/domain status observations using a QtCore import shim; not Qt meta-object evidence.
- `raw/qml_function_probe_qt515.json` and `raw/qml_function_probe_qt515/isolated_case/`: final isolated Qt 5.15.2 test output and generated QML. Six behavior tests passed. This is not the product Qt 6.8.3 runtime or a visible application test.
- `raw/def09_ev01_comparison.json` and `.csv`: corrected single-variable comparison cases and linked historical hashes.
- `raw/source_contract_matrix.json`: baseline/candidate source-contract comparison.
- `raw/pin_impact_readonly.json`: read-only pin impact calculation.

Only final successful QML probe artifacts are retained here. Intermediate harness experiments were generated in this new evidence directory, were not product tests, and were not included as acceptance evidence.

## Boundaries

No formal pytest, EE01, or `static_only` scope was run. No real profile, personal data, clipboard, files, application launch, workflow run, approval, or task execution was used. Full Qt 6.8.3 service assembly and Windows visible-window verification remain pending.
