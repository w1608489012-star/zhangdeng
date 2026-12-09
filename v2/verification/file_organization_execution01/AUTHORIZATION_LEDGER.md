# File Organization EXECUTION01 Authorization Ledger

Status: controlled implementation candidate; no formal product execution capability is open.

## Nine authorization items mapped to this order

| Item | Order scope | Implementation boundary | Gate / status |
|---|---|---|---|
| 1. File whitelist | Six new V2 domain modules and `v2/app/qml/pages/FilesPage.qml` | New modules: `file_organization_permissions.py`, `file_organization_store.py`, `file_organization_windows.py`, `file_organization_plan.py`, `file_organization_executor.py`, `file_organization_bridge.py`. No V1, main.py, tests, runner, pins, security plugin, approved nodes, or schema outside the sidecar. | Existing service/context-property registration path is not named by the order. `main.py` currently owns registration and is excluded by V2.1. Do not edit or expose the bridge until exact assembly file(s) are authorized. |
| 2. Permission vocabulary | Independent `file.organize`, source and destination grants | Store only in V2 sidecar. Never infer write rights from `filesystem.search`; source/destination remain separate even for one physical directory. | Authorized for controlled implementation; default disabled. |
| 3. Sidecar schema | `file_organize_v1.sqlite3`, V2.1 schema v1 | Exactly seven tables, two indexes, four triggers. WAL/FULL/FK/busy-timeout contract. No V1 schema changes. | Authorized for synthetic profiles only; no real profile access. |
| 4. Synthetic write scope | Real operations on isolated synthetic files | Proposed roots: `D:\\codex\\handoff\\file-organize-execution01-isolation\\volume-d` and `E:\\codex\\handoff\\file-organize-execution01-isolation\\volume-e`; neither has been created. Each root must be confirmed empty, local NTFS, and outside the repo/profile before use. | D path is within current writable root. E path requires filesystem permission. No file writes until the path grant and pre-write identity check are complete. |
| 5. Prohibited operations | No path write fallback, overwrite, automatic rename, cross-volume source deletion, standalone delete, UNKNOWN retry/rollback/cleanup, or clearing CloseHandle latch | Enforced in the executor API and fail-closed native layer. | Continuous static checks and fault probes. |
| 6. Fourteen contracts | Full positive and negative matrix from V2.1 | Use custom isolated probes, not formal approved tests. True NTFS/Junction calls must be labeled by environment and actual observed API result. | Synthetic probes do not replace Google review or Grok native UAT. |
| 7. Google independent review | Source/security/fault/Pin review | Review after candidate is complete. | Required; not yet performed. |
| 8. Grok Windows native UAT | Standard non-admin Windows 11, isolated profile, local NTFS operations and human interaction | No elevation, ACL changes, or symlink privilege changes. | Required after Google PASS; not yet performed. |
| 9. Formal product opening | Separate total-control order after Google, Grok, product-owner semantic approval, and separate switch review | No ordinary product mode execution, no UI capability enablement, no `FILE-CORE03` change. | Not authorized by EXECUTION01. |

## File-level whitelist

Product files allowed by the current order:

1. The six new V2 modules listed in item 1.
2. `v2/app/qml/pages/FilesPage.qml` for minimum presentation/confirmation integration only.

The order does not explicitly name the existing file(s) required to construct the bridge and register its QML context property. Repository inspection shows `v2/app/main.py` creates the services and calls `QQmlContext.setContextProperty`; V2.1 §8 says not to modify `main.py`, and the Google file checklist requires service/feature-status files to be named by the construction order. Therefore this candidate must not modify `main.py`, `shell_bridge.py`, `file_search_bridge.py`, `App.qml`, or any other existing assembly/status file without a subsequent exact-scope order. If the six modules cannot be reached from QML without such a file, record the integration as blocked pending exact authorization; do not use a hidden or dynamic import path.

Formal tests, Pins, runner, security plugin, approved nodes, V1 `src/`, and V1 schema are outside the whitelist.
