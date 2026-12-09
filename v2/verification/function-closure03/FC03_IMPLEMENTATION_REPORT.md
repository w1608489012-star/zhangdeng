# FUNCTION-CLOSURE03 implementation report

Date: 2026-12-09  
Branch: `v2-final-batch05-layout-redesign-implement01`  
Status: **implemented candidate; awaiting Total Control review**

## 1. Candidate identity

| Item | Identity |
|---|---|
| Product commit | `bb1b65d4a54fd4b1d5f1c31a613b4ac9867506b4` |
| Product tree | `d9ae7f78a45ab499541955b7f92f778c987d9a4c` |
| Parent | `c573179aff5186d4f590c60277c33f531ac3415a` |
| App Tree | `c9e72d5d9e57c9a68769cfd06e118c369eb56afc` |
| Starting product baseline | `8d3789d0faab5e734ea731b46889c37ef12c0be9` |
| Evidence parent at start | `c573179aff5186d4f590c60277c33f531ac3415a` |

The product change is one local commit, separate from the evidence commit. The source change is limited to `v2/app/domain/file_search.py` and `v2/app/domain/user_application_workspace_lab.py`.

## 2. Responsibility results

| Responsibility | Result | Evidence / boundary |
|---|---|---|
| FC03-A: recursive authorization leak in read-only organization planning | Fixed in candidate; synthetic runtime probe passed | The plan now binds to the search grant's recursive bit, verifies it against the V1 directory grant, rejects mismatched or stale scope, and uses depth 0 for non-recursive grants. It does not enumerate child directories or claim nested target conflicts without authorization. Recursive grants retain their existing bounded scan behavior. |
| FC03-B: missing `.exe` reported as a reparse point | Fixed in candidate; synthetic diagnostics passed | Missing path, insufficient access, confirmed reparse component, identity/path uncertainty, and other I/O failure have distinct rejection messages. All cases reject registration; no launch grant is created. |
| FC03-C: planner naming observation | Fixed in candidate | The P3 basis text now states the proposed extension folder, e.g. `.pdf` → `pdf/`, instead of describing an extension-only classification as a complete placement plan. |
| File organization execution-layer design | Delivered as design only | `FILE_ORGANIZATION_EXECUTION_DESIGN_V2.md` is implementation-grade proposal material. No executor, write permission, schema change, file mutation, or execution entry point was implemented. |

## 3. Scope and security behavior

The read-only planner still produces only an in-memory preview. The probe observed zero database changes to `total_changes`, tasks, permission audit, `file_operation_plans`, and `file_operation_items` in the tested planning cases. No file was moved, copied, renamed, created, or deleted. No file content was read. No application was started.

For a non-recursive grant, the plan's result does not reveal whether a matching target exists only inside an unauthorized child directory: both the present and absent synthetic cases returned the same `unknown` state and same message. The observed snapshot depth was `0`, only root entries were returned, and no child-directory open occurred. A recursive grant continued to find nested entries within the existing depth cap and distinguished a real conflict from an absent target.

Scope narrowing invalidated a visible plan and prevented an old recursive search result from starting a new plan. The mismatch was rejected before snapshotting. Revoking search authorization cleared the visible plan and prevented a new plan. These checks preserve the existing permission and execution boundary; they do not add execution capability.

Application path diagnostics now distinguish a missing synthetic executable from a reparse rejection. Injected access-denied, identity-uncertain, and general I/O failure cases were rejected with separate user-visible explanations. A benign synthetic MZ file was accepted only for review/registration-target validation; `application_targets` remained unchanged and no executable was launched.

## 4. Verification evidence

### Candidate GREEN

`fc03_scope_and_diagnostic_probe.py` ran with the approved project interpreter:

`D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe`

Observed environment: Python 3.12.4, PySide6 6.8.3, Qt 6.8.3, Windows (`os=nt`). The raw probe result is `PASS`. It records actual snapshot depth, relative entries, child-directory opens, plan outcomes, scope rejection, revocation, database deltas, path diagnostic outcomes, and source identity.

The probe is synthetic and isolated. It is a programmatic Qt Core/domain probe, not a Windows native GUI acceptance run.

### RED provenance

The independent FUNCTION-CLOSURE02 review's original RED file is preserved byte-for-byte at `evidence/REVIEW02_HISTORICAL_RED_nonrecursive_plan.json`. Its SHA-256 matches the archived source: `5a96ab88bbcf34b4e8311890b66f8c87ef43d3856a4c5234effb7d9b06bdbd4c`. This is historical independent RED evidence from the prior candidate, not a newly rerun RED against the starting commit.

The prior review reproduced the original defect: the planner ignored the selected recursive scope, scanned to depth 32, and could report a nested target conflict without recursive authorization. The new probe establishes the fixed-candidate behavior described above.

### Static validation

- `py_compile` of both modified Python modules with the approved Python 3.12.4 interpreter: PASS.
- `git diff --check` across the product commit: PASS.
- Formal pytest, EE01, and `static_only`: **not run**, as required.

## 5. Evidence limitations and pending checks

- This round did not recreate a real NTFS Junction. Historical junction results remain historical evidence only.
- Injected permission denial and identity uncertainty validate diagnostic mapping, not an ACL-based Windows denial or an independently manipulated file identity.
- No formal test suite or EE01 node was run; no Pin or catalog was synchronized.
- No native Windows GUI/manual interaction was performed. Grok Bot's later Windows verification remains pending.
- No real user file, database, private data, or application was accessed.
- No write/organize operation was implemented or executed.

Accordingly this report does **not** close FUNC-15, DEF-08, FILE-CORE03, or any broader integration responsibility. Product and safety acceptance remain with Total Control and independent review.

## 6. Change and governance boundary

Product commit changes exactly two V2 domain files. Frozen V1, formal tests, Pin catalog, approved-node list, runner, safety plugin, database schema, and execution permissions were not changed. The exact current Pin references and pre-existing mismatch analysis are in `PIN_IMPACT.md`.

The planning stage remains read-only. The execution-layer document is proposed design only and requires the separately mandated security review and written authorization before implementation.

## 7. Local recovery

The product change is committed locally as the product commit above. The evidence commit and Git bundle are supplied in the accompanying delivery archive. Nothing was pushed, merged, published, or used to start Batch 06.
