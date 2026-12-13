# FINAL-BATCH05 File Organization Test Governance MICROFIX01

Date: 2026-12-13 (Asia/Taipei)

## 1. Result and scope

The three approved items were implemented in the independent TG01 test-candidate repository. This is a test-candidate and governance change, not a product release or product-source change. The product repository, official security plugin, approved scopes, Pins, runner, database schema, and historical UNKNOWN site were not modified.

| Item | Disposition | Evidence boundary |
|---|---|---|
| TGR03-JCT-01 | Structural/ABI candidate checks PASS; real Junction creation and four product rejection nodes ENV-BLOCKED | AppContainer preflight; no Junction operation was attempted |
| TGR03-PLG-01 | Candidate policy self-test PASS (6 positive, 17 negative); WP-02 GuardedPopen FR-01 path PASS (1 node) | Isolated staging and marked synthetic sidecar; official plugin unchanged |
| TGR03-OBS-01 | Import-smoke argument contract PASS; five extra-argument cases rejected; filesystem calls 0 | Candidate helper self-test and harmless import subprocess |

No test-candidate result is represented as an approved formal test node. Product file-organization execution remains closed by default and FUNC-15 remains PARTIAL.

## 2. Git identities

### Product repository (read-only verified)

- Branch: `v2-final-batch05-layout-redesign-implement01`
- Commit: `bd95b204bd07f3ff225e1f6ab881805b7fc9f3f8`
- Tree: `25fa3bf5b5d0da25950f49086d28e1ea5d0e76ea`
- Parent: `cc6a42ac2105b95cbec4724f590dc262d2968141`
- App Tree: `eb2eeafba489b27647fdec42fa2ce5938899efdd`
- Worktree: clean at preflight and after candidate checks.
- Official security-plugin SHA-256: `433d47efef0cc615bd3883081acd063d6228f250e98859165ee5888684d6043d`.

### Independent candidate repository

- Branch: `tg01-test-candidate-fix02`
- Starting candidate commit: `82369b4857f85671512bc00d5b7c26ae7430c160`
- Starting tree: `503766d007a073c040a6929f5f1c8a9cb87daf71`
- Starting parent: `cde40c71d38f16c3cddd6eacb68062deb349f6c0`
- Microfix implementation commit: `ea0dcc4764639fda8694537c9d8e1517dc9f558d`
- Implementation tree: `8a7738e7dbf2083bd02d40af5ae5f83691135849`
- Implementation parent: `82369b4857f85671512bc00d5b7c26ae7430c160`
- The final report/evidence commit and final candidate HEAD are recorded in `DELIVERY_RECEIPT.md`.

The Review03 archive was independently checked before work: all 16 manifest entries matched; the manifest SHA-256 was `468cfc3ef9cc3ba675d54391012b7df154c02c51e6b5778665087cc8c2d87aa5`. Three historical raw evidence files were copied byte-identically into `evidence/historical_review03/`; their original hashes are retained in the evidence index below. The source archive was not altered.

## 3. TGR03-JCT-01: Junction helper correction

`candidate/helpers/file_org_junction_child.py` now encodes the MountPointReparseBuffer PrintName terminator (`00 00`) and includes those two bytes in `ReparseDataLength`. The helper passes a `DWORD*` as `lpBytesReturned` to its synchronous eight-argument `DeviceIoControl` call.

Structural self-test observed the mount-point sample as data length 116, total buffer length 124, substitute offset 0/length 56, print offset 58/length 48, and both UTF-16 NUL terminators. A fake Win32 call verified all eight ABI arguments and that the returned-byte pointer was supplied and writable. This checks buffer layout and call shape; it does not prove that Windows accepted a real Junction.

The four existing Junction product-rejection nodes and the old WinError 4392 results remain preserved. A read-only preflight found Windows 11 build 10.0.26300, non-elevated token, `is_app_container=true`, and local NTFS on D:. Since this process cannot establish the approved native boundary, no Junction creation was attempted. The four nodes remain ENV-BLOCKED pending the authorized standard, non-AppContainer Windows rerun. The helper still limits placement to its fixed four cases and retains marker ownership, full ancestry/containment checks, and actual tag/object-identity verification.

## 4. TGR03-PLG-01: Profile and Plan ID contracts

The Profile ID rule remains exactly `^tg01-[0-9a-f]{32}$`. Plan ID is checked separately against the product's two observed forms: the TG01 synthetic form and canonical lowercase UUID form. Sidecar path ownership, marker, profile-plan association, source/helper hashes, scenario and ticket rules remain enforced.

The proposal-only self-test completed with 6 positive and 17 negative cases passing. It covers a valid product UUID plan, invalid UUID, UUID in the profile position, swapped argument positions, and a sidecar outside the owned synthetic root, alongside the existing shell, cwd, interpreter, marker, scenario, helper-hash, and reparse fail-closed cases. No child process or file-operation helper was launched by this policy self-test.

WP-02 was verified through the actual `GuardedPopen` path in an isolated staged copy. The real FR-01 candidate node `test_fr01_real_executor_claim_interrupted_before_commit` passed (1 passed); `shell=False`, exact interpreter and cwd were recorded. Only the staged plugin copy received path bindings; the candidate proposal and official product plugin were unchanged. The final staged plugin copy SHA-256 is `1ba5b0635460fb002a8d820bafc7886fc43eefe6f265bc23dccb8cac5fc9a220`.

## 5. TGR03-OBS-01: import-smoke argument restriction

`--import-smoke` is now accepted only as the sole argument. The check runs immediately after argument parsing and before source identity probing. Five negative probes (`--scenario`, `--root`, `--case-name`, `--cross-root`, `--cross-marker`) returned argparse exit code 2 before identity probing. The helper self-test recorded `filesystem_calls=0` and no native API call. The permitted import-only subprocess also passed with `filesystem_calls=0`; it received no root, plan, scenario, or file-operation arguments.

## 6. Targeted run record and preserved interim results

Environment: `D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe`, Python 3.12.4 on Windows 11 build 10.0.26300; primary D: volume is NTFS. The token is non-elevated and AppContainer. Tests used synthetic marked roots and isolated candidate/staging copies.

| Run | Result | Meaning |
|---|---|---|
| Helper structure/ABI and import-smoke negative self-test | PASS, 3 checks; five prohibited argument forms rejected | Does not call native Junction API |
| Whitelist proposal self-test | PASS, 6 positive / 17 negative | Proposal-only; no subprocess/helper execution |
| FR-01 through staged `GuardedPopen` | PASS, 1 passed | Actual candidate/product contract path against a marked synthetic sidecar |
| Candidate `--import-smoke` subprocess | PASS, exit 0, filesystem calls 0 | Harmless import contract only |
| Portable 55-node formal path | COLLECTED_NOT_RUN, 55 unique IDs | Collect-only; no test body ran |
| Native 16-node formal path | COLLECTED_NOT_RUN, 16 unique IDs | Collect-only; no test body ran; Junction nodes not run |
| 21-node harness scope | Existing independent PASS inherited | Not rerun as this microfix did not alter its test bodies |

The following interim harness failures are retained and not overwritten:

- The first FR-01 attempt failed when SQLite could not create the DB/WAL under a synthetic evidence path at the Windows legacy path-length boundary. It was a harness-path setup failure, not a product assertion result. The runner was corrected to use a short dedicated evidence root; the subsequent actual GuardedPopen run passed.
- An intermediate proposal self-test had six valid cases rejected because a prior runner modified its staged plugin in place. The runner was changed to patch and execute an isolated stage-bound copy, leaving the canonical stage untouched. A fresh stage then passed all 23 policy cases. The intermediate failure remains in its original run directory.
- An initial command targeted a nonexistent `candidate/support/run_native_candidate.py`; no test ran. The corrected invocation of the repository-root `run_native_candidate.py --child-import-smoke` passed. No source or data was changed by the incorrect invocation.

Historical Review03 evidence remains byte-preserved under `evidence/historical_review03/`:

- `EVIDENCE_01_NATIVE_16_FIX02_RUN.json`: `132368c1847931e6b614ab9361b1bb413f60c046f70fe6bcb898305a24e403a6` (12 prior native PASS, four Junction failures including WinError 4392).
- `EVIDENCE_02_PORTABLE_76_AND_JUNCTION_DIAG.json`: `0cb7b2e6dab0a116a66a2a38bb9c46477bed178456f7173a348143e51e2f624d`.
- `EVIDENCE_03_STAGING_LIVE_PLUGIN_VERIFICATION.json`: `2881f2b09ca094459590f9d43f0f646f06dcf2f687a90d57d824e0b5c98cbeef`.

The 12 previous native PASS, six crash scenario PASS, 55 portable PASS and 21 harness PASS are inherited evidence, not rerun or upgraded by this microfix. The four Junction cases remain unverified here.

## 7. Candidate refresh and test admission proposal

The candidate whitelist, formal dependency map, and `proposed_formal_scopes.json` were refreshed without touching the real product repository. The scope proposal still contains exactly 55 portable, 16 native, and 21 harness candidate nodes; its 34 listed candidate-source SHA-256 values were recalculated and all 34 match their current files. A fresh collect-only stage for the product's fixed identity collected 55 portable IDs and 16 native IDs, each unique; no test bodies ran, no formal approved nodes were created, and no official catalog or Pins were changed. The 21 harness nodes remain candidate-only and outside EE01.

The security-plugin helper whitelist remains `PROPOSAL_ONLY_NOT_APPROVED`. The official plugin hash remains `433d47efef0cc615bd3883081acd063d6228f250e98859165ee5888684d6043d`. Exact updated helper hashes and target mappings are in `candidate/contracts/security_plugin_helper_whitelist_proposal.json` and `candidate/contracts/formal_path_dependencies.json`.

Read-only canonical Pin recalculation confirms 29 approved scopes / 380 nodes; 25 mismatch scopes / 328 affected nodes; 61 unique mismatch files / 231 mismatch references; five `static_only` scopes / 1,002 nodes; and 11 external `@v09` Pins unverified. Canonical runner SHA remains `17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534`. No Pin was synchronized.

## 8. Product assembly preparation (read-only)

`PRODUCT_ASSEMBLY_READONLY_PREP_MICROFIX01.md` records the approved minimal next-stage scope. The product catalog still has 43 unique stable IDs; `file-rename-preview` remains `review_pending`. `FilesPage.qml` contains read-only planning but no execution bridge; `main.py` does not register `FileOrganizationBridge`. A future separately authorized assembly must preserve default-disabled execution, independent source/destination grants, double confirmation, read-only recovery review, and no automatic retry/resume/cleanup/compensation. OBS-CR01-01 through OBS-CR01-04 are carried forward without product changes. This note does not authorize assembly or execution enablement.

## 9. Evidence paths

- Structural/ABI/import argument self-test: `evidence/microfix01_selftests/20261213T124104Z-3bc08b3f/`.
- Proposal policy self-test: `evidence/plugin_policy_selftests/20261213T124100Z-81e416ac/`.
- Staged FR-01 GuardedPopen run: `evidence/microfix01_fr01_guardedpopen/20261213T124136Z-d442410b/` and exact plugin copy `evidence/microfix01_guardedpopen_plugins/20261213T124136Z-d442410b/`.
- Harmless import smoke: `evidence/native_child_import_smoke/20261213T124126Z-84ff454b/`.
- Junction environment preflight: `evidence/microfix01_native_junction_preflight.json` and `evidence/native_preflight/20261213T123131Z-eadd28b9.json`.
- Fresh post-implementation-commit formal collection: `candidate/contracts/formal_staging_collection.json` and raw collect-only logs in `evidence/formal_admission/20261213T124050Z-5454b7e5/`.
- Pin recalc: `evidence/microfix01_pin_recalc.json`.
- Original Review03 records and interim failures remain in their distinct evidence directories; none was overwritten.

Files named `*_final.txt` in the evidence root are retained convenience snapshots from earlier successful runs, not replacements for the later authoritative raw run directories listed above. The latest official records are the JSON/log files under the timestamped directories.

Disposable staged source copies beneath the four `evidence/formal_admission/<run>/stage/` paths remain present locally and are excluded from Git/package tracking as derived full product-source archives. Their collect-only manifests and stdout/stderr logs are retained; no stage directory was deleted.

## 10. Stop state

Microfix scope is ready for Google’s narrow review. Junction native creation and four rejection tests require a legal standard non-AppContainer Windows run. No product assembly, formal EE01, approved test range, `static_only`, official plugin change, Pin sync, permission expansion, or execution enablement occurred. Overall status remains `INTEGRATION BLOCK / NOT RELEASE READY`; FUNC-15 remains PARTIAL.
