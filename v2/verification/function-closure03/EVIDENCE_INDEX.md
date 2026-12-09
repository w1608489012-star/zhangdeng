# FUNCTION-CLOSURE03 evidence index

| File | Purpose |
|---|---|
| `FC03_IMPLEMENTATION_REPORT.md` | Responsibility status, candidate identity, verification and limitations |
| `PIN_IMPACT.md` | Read-only exact Pin consumer and stale-reference impact |
| `FILE_ORGANIZATION_EXECUTION_DESIGN_V2.md` | Future execution-layer design; not implemented or authorized for execution |
| `probes/fc03_scope_and_diagnostic_probe.py` | Reproducible synthetic scope and application-path probe |
| `fc03_scope_and_diagnostic_probe.json` | Raw result from the candidate probe |
| `evidence/REVIEW02_HISTORICAL_RED_nonrecursive_plan.json` | Byte-identical preserved RED evidence from independent review02 |
| `SOURCE_DIFF.patch` | Exact product diff from the starting evidence parent to the product commit |
| `SHA256SUMS.txt` | SHA-256 values for the evidence files (the manifest does not hash itself) |

The package deliberately distinguishes historical RED evidence, current synthetic candidate evidence, static validation, and not-run/native-only checks. It does not claim Windows GUI acceptance or formal suite qualification.
