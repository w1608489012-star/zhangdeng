# Product Assembly Read-only Preparation — MICROFIX01

## Scope and evidence identity

This is a read-only preparation note. No product file was changed. The product checkout was verified at branch `v2-final-batch05-layout-redesign-implement01`, commit `bd95b204bd07f3ff225e1f6ab881805b7fc9f3f8`, tree `25fa3bf5b5d0da25950f49086d28e1ea5d0e76ea`, parent `cc6a42ac2105b95cbec4724f590dc262d2968141`, App Tree `eb2eeafba489b27647fdec42fa2ce5938899efdd`; it remained clean. `FeatureCatalog.js` SHA-256 is `2e280ac67481ec36667ec9d848e14d37f1d63a04dc549d7471419f6e91cbf1ef`; its 43 stable IDs are unique. The `file-rename-preview` entry remains `review_pending`.

Sources: `final-batch05-file-organization-execution-central-audit01/DELIVERABLE_06_MINIMAL_PRODUCT_ASSEMBLY_CHECKLIST.md`; `final-batch05-file-organization-execution-central-review01/DELIVERABLE_09_14_SECURITY_CONTRACTS_AND_CALIBRATION.md`; `DELIVERABLE_10_TESTING_ASSEMBLY_AND_GATING_ADVICE.md`; `DELIVERABLE_03_REVIEW_A_RECOVERY_AND_PROFILE_GATE.md`; `DELIVERABLE_04_REVIEW_BC_PROCESS_LATCH_AND_SOURCE_ROOT.md`.

## Minimal next-stage assembly map

| Area | Prepared scope and gate |
|---|---|
| `main.py` service assembly | In persistent `product` and separately approved isolated profiles only, assemble store, permissions, Windows filesystem, planner, executor, and bridge. Wire revocation notifications to active executors, add the bridge to close coordination, and close/checkpoint the store safely. Demo and unrelated lab sessions must create no organizer store. No V1 store or permission service involvement. |
| `FileOrganizationBridge` | Expose read-only authorization/recovery facts and only the already-designed confirmed review actions. Preserve distinct source/destination grants and skill enablement. Keep execution disabled by default. Do not introduce path-based write methods. |
| `FilesPage.qml` | Extend the existing Files page with the organizer planning/execution surfaces from the approved checklist: separate source and destination roles/scopes, first review, final confirmation and cross-volume “copy and keep source” warning, item outcomes, cancel semantics, UNKNOWN and read-only recovery review. Maintain existing stable IDs; do not add a 44th entry. Keep rename preview read-only and `FILE-CORE03` locked. |
| Permissions and double confirmation | Search authorization does not imply organizer permission. Source grant, destination grant, and `file.organize` enablement remain separately visible and explicitly confirmed. Final confirmation is distinct from review; cancellation is not rollback. Re-check authorization, grant revisions, identities, TTL and plan digest before any separately authorized execution. |
| Recovery state UI | Show actual observations, evidence time, stale/changed/denied/ambiguous outcomes and process lock state. Human review must be explicit and audited. No automatic retry, resume, cleanup, compensation, or inferred success. Keep the profile blocked when evidence is incomplete or access was revoked. |
| Default-closed gate | `execution_enabled=False` remains the default in every assembly path. Registering the service or showing a planning card must not enable execution. Product capability text must not be raised merely because a bridge is present. A separate written opening order is required before any enablement. |
| Catalog and 43 stable entries | Current catalog has 43/43 unique IDs. Preserve IDs, routes and the existing `files` entry. `file-rename-preview` stays `review_pending`; do not add/remove entries or change availability before a separate capability-opening decision. |

## OBS-CR01-01 through OBS-CR01-04 carry-forward

| Observation | Inherited fact | Assembly guard / disposition |
|---|---|---|
| OBS-CR01-01 | Repeated `maintain_block` review can append another audit for the same evidence digest; observation is re-run but no single-use review token or TTL is checked. | Do not present a repeated block audit as new evidence or as resolution. Keep explicit review context visible; token/TTL behavior remains a separate non-blocking backend observation, not changed here. |
| OBS-CR01-02 | A previously `planned` plan may be moved to `reviewed` while another plan leaves the profile UNKNOWN; ticket preparation and execution remain blocked. | Distinguish “reviewed” from “ready/approved”. Continue displaying profile recovery block and deny preparation/execution. No backend change in this round. |
| OBS-CR01-03 | `temp_cleanup_confirmed` is conservatively observed as ambiguous; after revoke and re-grant at a higher revision, the old plan remains access-denied and cannot be confirmed. | Show the orphan/unobservable state and retained block; require an explicit future policy decision. Never treat new consent as retroactive authorization or clear the profile automatically. |
| OBS-CR01-04 | One planning path opens an existing category directory by absolute path, while preflight and execution use relative opening. The existing path API still validates components and full identity; review found no identity bypass. | Keep as a non-blocking consistency item. No rewrite or broader filesystem work is authorized by this preparation note. |

## Stop boundary

The map inherits backend review `14/14` for the controlled security contracts but does not assert formal test admission, product UI assembly, native UI acceptance, or release readiness. It does not authorize product edits, execute-mode enablement, schema changes, Pin changes, official plugin edits, or changes to the 44-item business maturity ledger. The four observations and all existing locks remain open at their recorded status.
