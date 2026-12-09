"""Controlled Windows NTFS synthetic probe; never targets user profile data."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import traceback
from types import SimpleNamespace
import uuid

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from v2.app.domain.file_organization_executor import FileOrganizationExecutor
from v2.app.domain.file_organization_permissions import FileOrganizationPermissions
from v2.app.domain.file_organization_plan import FileOrganizationPlanner, FileOrganizationPlanError
from v2.app.domain.file_organization_store import FileOrganizationStore
from v2.app.domain.file_organization_windows import WindowsFileSystem


BASE_D = Path(r"D:\codex\handoff\file-organize-execution01-isolation\volume-d")
BASE_E = Path(r"E:\codex\handoff\file-organize-execution01-isolation\volume-e")
PROFILE_BASE = Path(r"D:\codex\handoff\file-organize-execution01-isolation\profile")
LIMIT_BYTES = 512 * 1024 * 1024


class AcceptedSearchFixture:
    """Synthetic adapter implementing the read-only accepted-search contract."""

    def __init__(self, root: Path, file_path: Path) -> None:
        root_stat = os.stat(root, follow_symlinks=False)
        file_stat = os.stat(file_path, follow_symlinks=False)
        self._generation = 1
        self._organization_plan_expires_at = time.monotonic() + 300
        self._organization_plan_future = None
        self.organization_plan_state = "ready"
        item_id = "synthetic-search-item-1"
        self._organization_plan_context = {
            "generation": self._generation,
            "root": str(root),
            "root_identity": SimpleNamespace(device=int(root_stat.st_dev), inode=int(root_stat.st_ino)),
            "items": ({
                "item_id": item_id,
                "source_parts": (file_path.name,),
                "expected_file": SimpleNamespace(
                    device=int(file_stat.st_dev), inode=int(file_stat.st_ino),
                    size=int(file_stat.st_size), modified_ns=int(file_stat.st_mtime_ns),
                ),
                "expected_parent": SimpleNamespace(device=int(root_stat.st_dev), inode=int(root_stat.st_ino)),
            },),
        }
        self.organization_plan = ({"item_id": item_id, "included": True, "state": "ready",
                                   "message": "隔离合成搜索结果"},)

    def _organization_plan_authorization_is_current(self, context: dict[str, object]) -> bool:
        return context is self._organization_plan_context and int(context.get("generation", -1)) == self._generation


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _run_case(run_id: str, label: str, source_base: Path, destination_base: Path,
              *, content: bytes) -> dict[str, object]:
    source_root = source_base / run_id / (label + "-source")
    destination_root = destination_base / run_id / (label + "-destination")
    profile_root = PROFILE_BASE / run_id / label
    for root in (source_root, destination_root, profile_root):
        if root.exists():
            raise RuntimeError("isolated fixture path already exists; refusing reuse")
        root.mkdir(parents=True, exist_ok=False)
    source = source_root / "Alpha Beta.txt"
    source.write_bytes(content)
    before_hash = _sha256(source)
    profile_id = "synthetic:file-organize-execution01:" + run_id + ":" + label
    store = FileOrganizationStore(profile_root / FileOrganizationStore.DATABASE_NAME, profile_id)
    fs = WindowsFileSystem()
    permissions = FileOrganizationPermissions(store)
    permissions.set_skill_enabled(True, user_confirmed=True)
    source_verified = fs.verify_directory(str(source_root))
    destination_verified = fs.verify_directory(str(destination_root))
    source_grant = permissions.grant_directory(
        source_verified, permissions.SOURCE, recursive_scope=True, user_confirmed=True,
    )
    destination_grant = permissions.grant_directory(
        destination_verified, permissions.DESTINATION, recursive_scope=True, user_confirmed=True,
    )
    planner = FileOrganizationPlanner(store, permissions, fs)
    search = AcceptedSearchFixture(source_root, source)
    original_read = fs._read
    reads_during_planning = {"count": 0}

    def block_read(*_args: object, **_kwargs: object) -> bytes:
        reads_during_planning["count"] += 1
        raise AssertionError("planning must not read file contents")

    fs._read = block_read  # type: ignore[method-assign]
    prepared = planner.prepare_from_search(search, source_grant.grant_id, destination_grant.grant_id)
    preflight = planner.preflight_plan(prepared.plan_id)
    planner.review_plan(prepared.plan_id, user_confirmed=True)
    ticket = planner.prepare_final_ticket(prepared.plan_id, user_confirmed=True)
    fs._read = original_read  # type: ignore[method-assign]

    disabled_executor = FileOrganizationExecutor(planner, fs, store)
    if disabled_executor.enabled:
        raise AssertionError("the default execution gate must remain closed")
    executor = FileOrganizationExecutor(
        planner, fs, store, execution_enabled=True, controlled_validation=True,
        isolated_profile_id=profile_id, allowed_roots=(str(source_root), str(destination_root)),
    )
    operation_errors: list[dict[str, object]] = []
    original_run_item = executor._run_item

    def capture_operation_error(*args: object, **kwargs: object) -> None:
        try:
            original_run_item(*args, **kwargs)
        except BaseException as exc:
            operation_errors.append({"exception_type": type(exc).__name__, "message": str(exc),
                                     "ntstatus": getattr(exc, "ntstatus", None),
                                     "winerror": getattr(exc, "winerror", None),
                                     "handle_diagnostics": getattr(exc, "handle_diagnostics", None),
                                     "traceback": traceback.format_exc()})
            raise

    executor._run_item = capture_operation_error  # type: ignore[method-assign]
    execution_reads = {"calls": 0, "bytes": 0, "by_handle_label": {}}

    def count_execution_read(handle: object, size: int) -> bytes:
        block = original_read(handle, size)
        execution_reads["calls"] += 1
        execution_reads["bytes"] += len(block)
        labels = execution_reads["by_handle_label"]
        label_name = str(getattr(handle, "label", "unknown"))
        labels[label_name] = int(labels.get(label_name, 0)) + len(block)
        return block

    fs._read = count_execution_read  # type: ignore[method-assign]
    receipt = executor.execute(prepared.plan_id, ticket, user_confirmed=True)
    fs._read = original_read  # type: ignore[method-assign]
    target = destination_root / "txt" / source.name
    source_exists_after = source.exists()
    target_exists_after = target.exists()
    target_hash = _sha256(target) if target_exists_after else None
    source_hash_after = _sha256(source) if source_exists_after else None
    item_rows = store.query(
        "SELECT state,phase,side_effect_code,bytes_copied,source_sha256,destination_sha256 "
        "FROM organize_plan_items WHERE plan_id=?", (prepared.plan_id,),
    )
    plan_rows = store.query("SELECT state,claimed_at_utc FROM organize_plans WHERE plan_id=?",
                            (prepared.plan_id,))
    audit_rows = store.query("SELECT action,decision FROM organize_audit WHERE plan_id=? ORDER BY audit_id",
                             (prepared.plan_id,))
    replay_rejected = False
    try:
        executor.execute(prepared.plan_id, ticket, user_confirmed=True)
    except Exception:
        replay_rejected = True
    db_counts = {
        "tables": len(store.query("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")),
        "indexes": len(store.query("SELECT name FROM sqlite_master WHERE type='index' AND name NOT LIKE 'sqlite_%'")),
        "triggers": len(store.query("SELECT name FROM sqlite_master WHERE type='trigger'")),
        "foreign_key_violations": len(store.query("PRAGMA foreign_key_check")),
        "integrity": [str(row[0]) for row in store.query("PRAGMA integrity_check")],
    }
    result = {
        "case": label, "profile_id": profile_id, "source_root": str(source_root),
        "destination_root": str(destination_root), "sidecar": str(store.path),
        "operation_mode": "same_volume_move" if source_root.drive.casefold() == destination_root.drive.casefold()
                         else "cross_volume_copy_keep_source",
        "planned_read_file_body_calls": reads_during_planning["count"],
        "preflight": preflight,
        "receipt": receipt.__dict__, "plan_row": dict(plan_rows[0]),
        "item_row": dict(item_rows[0]),
        "source_before_sha256": before_hash, "source_exists_after": source_exists_after,
        "source_sha256_after": source_hash_after, "target_exists_after": target_exists_after,
        "target_sha256_after": target_hash,
        "cross_volume_source_retained": (source_exists_after if source_root.drive.casefold()
                                          != destination_root.drive.casefold() else None),
        "audit_actions": [dict(row) for row in audit_rows], "database": db_counts,
        "default_execution_gate_closed": not disabled_executor.enabled,
        "execution_read_calls": execution_reads,
        "one_time_ticket_replay_rejected": replay_rejected,
        "operation_errors": operation_errors,
    }
    # Planning is asserted data-only; operation mode is separately evidenced.
    if reads_during_planning["count"] != 0:
        raise AssertionError("planner read content")
    failures = []
    if receipt.state != "succeeded": failures.append("receipt_state_not_succeeded")
    if not target_exists_after or target_hash != before_hash: failures.append("published_target_content_mismatch")
    if not replay_rejected: failures.append("one_time_ticket_replay_accepted")
    if source_root.drive.casefold() == destination_root.drive.casefold():
        if execution_reads["calls"] != 0: failures.append("same_volume_move_read_file_body")
        if source_exists_after: failures.append("same_volume_source_name_remains")
    else:
        if execution_reads["calls"] < 3 or execution_reads["bytes"] < len(content) * 2:
            failures.append("cross_volume_copy_hash_readback_not_observed")
        if not source_exists_after or source_hash_after != before_hash:
            failures.append("cross_volume_source_not_retained_unchanged")
    if db_counts["tables"] != 7 or db_counts["indexes"] != 2 or db_counts["triggers"] != 4:
        raise AssertionError("V2.1 sidecar object count mismatch")
    if db_counts["foreign_key_violations"] or db_counts["integrity"] != ["ok"]:
        raise AssertionError("sidecar integrity check failed")
    result["assertion_failures"] = failures
    store.checkpoint_and_close()
    return result


def _prepare_single_item(run_id: str, label: str) -> tuple[
    Path, Path, FileOrganizationStore, WindowsFileSystem, FileOrganizationPermissions,
    FileOrganizationPlanner, AcceptedSearchFixture, object, object,
]:
    source_root = BASE_D / run_id / (label + "-source")
    destination_root = BASE_D / run_id / (label + "-destination")
    profile_root = PROFILE_BASE / run_id / label
    for root in (source_root, destination_root, profile_root):
        if root.exists():
            raise RuntimeError("isolated fixture path already exists; refusing reuse")
        root.mkdir(parents=True, exist_ok=False)
    source = source_root / "Alpha Beta.txt"
    source.write_bytes(b"synthetic conflict/race case\n")
    profile_id = "synthetic:file-organize-execution01:" + run_id + ":" + label
    store = FileOrganizationStore(profile_root / FileOrganizationStore.DATABASE_NAME, profile_id)
    fs = WindowsFileSystem()
    permissions = FileOrganizationPermissions(store)
    permissions.set_skill_enabled(True, user_confirmed=True)
    source_grant = permissions.grant_directory(
        fs.verify_directory(str(source_root)), permissions.SOURCE,
        recursive_scope=True, user_confirmed=True,
    )
    destination_grant = permissions.grant_directory(
        fs.verify_directory(str(destination_root)), permissions.DESTINATION,
        recursive_scope=True, user_confirmed=True,
    )
    planner = FileOrganizationPlanner(store, permissions, fs)
    search = AcceptedSearchFixture(source_root, source)
    return (source_root, destination_root, store, fs, permissions, planner, search,
            source_grant, destination_grant)


def _run_conflict_after_confirmation(run_id: str) -> dict[str, object]:
    source_root, destination_root, store, fs, _permissions, planner, search, source_grant, destination_grant = (
        _prepare_single_item(run_id, "late-conflict")
    )
    source = source_root / "Alpha Beta.txt"
    source_hash = _sha256(source)
    prepared = planner.prepare_from_search(search, source_grant.grant_id, destination_grant.grant_id)
    planner.preflight_plan(prepared.plan_id)
    planner.review_plan(prepared.plan_id, user_confirmed=True)
    ticket = planner.prepare_final_ticket(prepared.plan_id, user_confirmed=True)
    # A new target appears after final confirmation. Execution must not replace it.
    category = destination_root / "txt"
    category.mkdir()
    target = category / source.name
    target.write_bytes(b"existing target must remain untouched\n")
    target_hash = _sha256(target)
    profile_id = store.profile_id
    executor = FileOrganizationExecutor(
        planner, fs, store, execution_enabled=True, controlled_validation=True,
        isolated_profile_id=profile_id, allowed_roots=(str(source_root), str(destination_root)),
    )
    receipt_state = ""
    rejection: dict[str, str] | None = None
    try:
        receipt = executor.execute(prepared.plan_id, ticket, user_confirmed=True)
        receipt_state = receipt.state
    except FileOrganizationPlanError as exc:
        # The changed destination is rejected by the executor's fresh preflight
        # before any item is claimed or native file operation begins.
        receipt_state = "rejected_preflight"
        rejection = {"exception_type": type(exc).__name__, "message": str(exc)}
    result = {
        "case": "destination_changed_after_confirmation", "receipt_state": receipt_state,
        "rejection": rejection,
        "source_exists": source.exists(), "source_sha256_before": source_hash,
        "source_sha256_after": _sha256(source), "existing_target_sha256_before": target_hash,
        "existing_target_sha256_after": _sha256(target),
        "item": dict(store.query("SELECT state,side_effect_code FROM organize_plan_items WHERE plan_id=?",
                                  (prepared.plan_id,))[0]),
        "plan_state": str(store.query("SELECT state FROM organize_plans WHERE plan_id=?",
                                       (prepared.plan_id,))[0]["state"]),
    }
    if receipt_state not in {"failed", "rejected_preflight"}:
        raise AssertionError("changed destination was not safely rejected")
    if not source.exists() or _sha256(source) != source_hash:
        raise AssertionError("changed destination rejection altered the source")
    if _sha256(target) != target_hash:
        raise AssertionError("late conflict overwrote the existing target")
    store.checkpoint_and_close()
    return result


def _run_revoked_grant(run_id: str) -> dict[str, object]:
    source_root, _destination_root, store, fs, permissions, planner, search, source_grant, destination_grant = (
        _prepare_single_item(run_id, "revoked-before-final-confirm")
    )
    source = source_root / "Alpha Beta.txt"
    source_hash = _sha256(source)
    prepared = planner.prepare_from_search(search, source_grant.grant_id, destination_grant.grant_id)
    planner.review_plan(prepared.plan_id, user_confirmed=True)
    permissions.revoke_grant(source_grant.grant_id, user_confirmed=True)
    rejected = False
    try:
        planner.prepare_final_ticket(prepared.plan_id, user_confirmed=True)
    except Exception:
        rejected = True
    row = store.query("SELECT state,ticket_hash_sha256 FROM organize_plans WHERE plan_id=?",
                      (prepared.plan_id,))[0]
    result = {"case": "source_grant_revoked_before_final_confirmation", "rejected": rejected,
              "plan_state": str(row["state"]), "ticket_not_issued": row["ticket_hash_sha256"] is None,
              "source_exists": source.exists(), "source_sha256_before": source_hash,
              "source_sha256_after": _sha256(source)}
    if (not rejected or str(row["state"]) != "invalidated" or row["ticket_hash_sha256"] is not None
            or not source.exists() or _sha256(source) != source_hash):
        raise AssertionError("revoked permission was not rejected before ticket issuance")
    store.checkpoint_and_close()
    return result


def main() -> None:
    if os.name != "nt":
        raise RuntimeError("requires Windows NTFS native handles")
    for path in (BASE_D, BASE_E, PROFILE_BASE):
        if not path.is_dir():
            raise RuntimeError("authorized isolation root is missing: " + str(path))
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    if "--safety-only" in sys.argv[1:]:
        conflict = _run_conflict_after_confirmation(run_id)
        revoked = _run_revoked_grant(run_id)
        output = {"run_id": run_id,
                  "result": "PASS",
                  "environment": {"python": __import__("sys").version.split()[0],
                                  "pyside6": __import__("PySide6").__version__,
                                  "qt": __import__("PySide6.QtCore", fromlist=["qVersion"]).qVersion(),
                                  "os": os.name},
                  "cases": [conflict, revoked]}
        evidence_root = Path(__file__).resolve().parent / "evidence"
        evidence_root.mkdir(exist_ok=True)
        evidence_path = evidence_root / f"controlled-execution-safety-only-{run_id}.json"
        evidence_path.write_text(json.dumps(output, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
                                 encoding="utf-8", newline="\n")
        print(json.dumps({"run_id": run_id, "result": output["result"],
                          "evidence": str(evidence_path), "cases": output["cases"]},
                         ensure_ascii=False, sort_keys=True, indent=2))
        return
    if "--cross-only" in sys.argv[1:]:
        cross = _run_case(run_id, "cross-volume", BASE_D, BASE_E,
                          content=b"synthetic cross-volume data\n" * 100000)
        output = {"run_id": run_id,
                  "result": "PASS" if not cross["assertion_failures"] else "FAIL",
                  "environment": {"python": __import__("sys").version.split()[0],
                                  "pyside6": __import__("PySide6").__version__,
                                  "qt": __import__("PySide6.QtCore", fromlist=["qVersion"]).qVersion(),
                                  "os": os.name},
                  "cases": [cross]}
        evidence_root = Path(__file__).resolve().parent / "evidence"
        evidence_root.mkdir(exist_ok=True)
        evidence_path = evidence_root / f"controlled-execution-cross-only-{run_id}.json"
        evidence_path.write_text(json.dumps(output, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
                                 encoding="utf-8", newline="\n")
        print(json.dumps({"run_id": run_id, "result": output["result"],
                          "evidence": str(evidence_path), "case": cross},
                         ensure_ascii=False, sort_keys=True, indent=2))
        if output["result"] != "PASS":
            raise SystemExit(1)
        return
    same = _run_case(run_id, "same-volume", BASE_D, BASE_D,
                     content=b"synthetic same-volume data\n" * 256)
    if same["assertion_failures"]:
        output = {"run_id": run_id, "result": "FAIL", "cases": [same]}
        evidence_root = Path(__file__).resolve().parent / "evidence"
        evidence_root.mkdir(exist_ok=True)
        evidence_path = evidence_root / f"controlled-execution-{run_id}.json"
        evidence_path.write_text(json.dumps(output, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
                                 encoding="utf-8", newline="\n")
        print(json.dumps({"result": "FAIL", "evidence": str(evidence_path), "case": same},
                         ensure_ascii=False, sort_keys=True, indent=2))
        raise SystemExit(1)
    cross = _run_case(run_id, "cross-volume", BASE_D, BASE_E,
                      content=b"synthetic cross-volume data\n" * 4096)
    if cross["assertion_failures"]:
        output = {"run_id": run_id, "result": "FAIL", "cases": [same, cross]}
        evidence_root = Path(__file__).resolve().parent / "evidence"
        evidence_root.mkdir(exist_ok=True)
        evidence_path = evidence_root / f"controlled-execution-{run_id}.json"
        evidence_path.write_text(json.dumps(output, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
                                 encoding="utf-8", newline="\n")
        print(json.dumps({"result": "FAIL", "evidence": str(evidence_path), "case": cross},
                         ensure_ascii=False, sort_keys=True, indent=2))
        raise SystemExit(1)
    conflict = _run_conflict_after_confirmation(run_id)
    revoked = _run_revoked_grant(run_id)
    output = {"run_id": run_id, "result": "PASS",
              "environment": {"python": __import__("sys").version.split()[0],
                              "pyside6": __import__("PySide6").__version__,
                              "qt": __import__("PySide6.QtCore", fromlist=["qVersion"]).qVersion(),
                              "os": os.name},
              "cases": [same, cross, conflict, revoked]}
    evidence_root = Path(__file__).resolve().parent / "evidence"
    evidence_root.mkdir(exist_ok=True)
    evidence_path = evidence_root / f"controlled-execution-{run_id}.json"
    evidence_path.write_text(json.dumps(output, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
                             encoding="utf-8", newline="\n")
    print(json.dumps({"run_id": run_id, "result": "PASS", "evidence": str(evidence_path),
                      "cases": [same, cross]}, ensure_ascii=False, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
