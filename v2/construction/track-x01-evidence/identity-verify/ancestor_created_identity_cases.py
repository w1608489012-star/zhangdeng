"""Deterministic synthetic identity cases for ancestor creation-time checks.

Does not wait for real OS PID reuse and does not launch user applications.
Overrides process snapshot/identity APIs with injected tables.
"""
from __future__ import annotations

import json
import sys
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from pathlib import Path

SW = timezone(timedelta(hours=8))
REPO = Path(__file__).resolve().parents[4]
LAUNCHER = r"C:\synthetic\trackx01-identity\Scripts\python.exe"
CHILD = r"C:\synthetic\trackx01-identity\base\python.exe"


def now() -> str:
    return datetime.now(SW).strftime("%Y-%m-%d %H:%M:%S %z") + " Asia/Shanghai (UTC+8)"


class Adapter:
    def validate_file_fingerprint(self, target_id: int) -> bool:
        return True

    def pin_file_for_launch(self, target_id: int):
        return nullcontext()


def target_row() -> dict:
    return {
        "available": True,
        "path": LAUNCHER,
        "canonical_path": LAUNCHER,
        "target_id": 101,
        "display_name": "TrackX01 合成登记应用",
        "file_identity": {"dev": 1, "ino": 1, "size": 1, "mtime_ns": 1},
    }


def bind_target(value):
    if value is None:
        return None
    return {"target_id": int(value["target_id"]), "path": value.get("path")}


def main() -> int:
    sys.path.insert(0, str(REPO / "src"))
    sys.path.insert(0, str(REPO / "v2" / "app"))
    from domain.registered_application_windows import RegisteredApplicationWindowBackend

    class InjectedBackend(RegisteredApplicationWindowBackend):
        def __init__(self, adapter, parents, identities):
            super().__init__(adapter)
            self._injected_parents = dict(parents)
            self._injected_identities = dict(identities)
            self._available = True

        def _process_parent_map(self):
            return dict(self._injected_parents)

        def _process_identity(self, process_id: int):
            row = self._injected_identities.get(int(process_id))
            if row is None:
                return None
            path, created = row
            if path is None or created is None:
                return None
            return path, created

    cases = []

    def run_case(name, parents, identities, child_pid, child_path, child_created, expect_bind, expect_reason_contains=None, record_first=None):
        backend = InjectedBackend(Adapter(), parents, identities)
        backend.set_targets([target_row()])
        if record_first:
            pid, created, path, target_id = record_first
            backend._process_identities[int(pid)] = (int(created), path, int(target_id))
        bound = backend._target_for_process(child_pid, child_path, child_created)
        refusal = backend._bind_refusal
        ok = (bound is not None) if expect_bind else (bound is None)
        if expect_reason_contains and expect_reason_contains not in (refusal or ""):
            ok = False
        cases.append({
            "name": name,
            "expected_bind": expect_bind,
            "bound": bind_target(bound),
            "refusal": refusal,
            "pass": ok,
        })
        return ok

    def run_snapshot_case(name, parents, identities, child_pid, child_created, expect_bind,
                          expect_reason_contains=None):
        backend = InjectedBackend(Adapter(), parents, identities)
        registered = target_row()
        backend.set_targets([registered])
        candidates = {100: (LAUNCHER, identities[100][1], registered)}
        bound = backend._registered_ancestor_target(
            child_pid, parents, candidates, child_created=child_created,
        )
        refusal = backend._bind_refusal
        ok = (bound is not None) if expect_bind else (bound is None)
        if expect_reason_contains and expect_reason_contains not in (refusal or ""):
            ok = False
        cases.append({
            "name": name, "expected_bind": expect_bind,
            "bound": bind_target(bound), "refusal": refusal, "pass": ok,
        })
        return ok

    # Live tree: ancestor 100 created=1000, child 200 created=2000
    parents_ok = {200: 100, 100: 1, 1: 0}
    ident_ok = {
        100: (LAUNCHER, 1000),
        200: (CHILD, 2000),
        1: (r"C:\Windows\System32\smss.exe", 10),
    }
    all_ok = True
    all_ok &= run_case(
        "legitimate_descendant_child_created_after_ancestor",
        parents_ok, ident_ok, 200, CHILD, 2000, True,
    )
    all_ok &= run_case(
        "legitimate_descendant_equal_created_tick",
        parents_ok, {100: (LAUNCHER, 1000), 200: (CHILD, 1000)}, 200, CHILD, 1000, True,
    )
    all_ok &= run_case(
        "time_inverted_child_created_before_ancestor",
        parents_ok, {100: (LAUNCHER, 5000), 200: (CHILD, 2000)}, 200, CHILD, 2000, False,
        expect_reason_contains="时间关系异常",
    )
    all_ok &= run_case(
        "ancestor_pid_reused_recorded_created_differs",
        parents_ok, ident_ok, 200, CHILD, 2000, False,
        expect_reason_contains="PID 复用",
        record_first=(100, 111, LAUNCHER, 101),  # recorded ancestor created 111, live is 1000
    )
    # The leaf is newer than both ancestors, so comparing only leaf->every
    # ancestor would pass. The middle process predates its current parent PID,
    # which proves that this parent edge was broken by PID reuse.
    all_ok &= run_case(
        "intermediate_parent_pid_reused_breaks_process_tree",
        {300: 200, 200: 100, 100: 1, 1: 0},
        {
            100: (LAUNCHER, 4000), 200: (CHILD, 3000),
            300: (CHILD, 5000), 1: (r"C:\Windows\System32\smss.exe", 10),
        },
        300, CHILD, 5000, False,
        expect_reason_contains="时间关系异常",
    )
    all_ok &= run_case(
        "intermediate_identity_missing_breaks_process_tree",
        {300: 200, 200: 100, 100: 1, 1: 0},
        {
            100: (LAUNCHER, 1000), 300: (CHILD, 5000),
            1: (r"C:\Windows\System32\smss.exe", 10),
        },
        300, CHILD, 5000, False,
        expect_reason_contains="祖先身份不可确认",
    )
    all_ok &= run_snapshot_case(
        "snapshot_chain_validates_each_parent_creation_time",
        {300: 200, 200: 100, 100: 1, 1: 0},
        {
            100: (LAUNCHER, 1000), 200: (CHILD, 2000),
            300: (CHILD, 3000), 1: (r"C:\Windows\System32\smss.exe", 10),
        },
        300, 3000, True,
    )
    all_ok &= run_snapshot_case(
        "snapshot_chain_rejects_reused_intermediate_parent_pid",
        {300: 200, 200: 100, 100: 1, 1: 0},
        {
            100: (LAUNCHER, 4000), 200: (CHILD, 3000),
            300: (CHILD, 5000), 1: (r"C:\Windows\System32\smss.exe", 10),
        },
        300, 5000, False,
        expect_reason_contains="时间关系异常",
    )
    all_ok &= run_case(
        "ancestor_exited_or_unconfirmable",
        parents_ok, {200: (CHILD, 2000)}, 200, CHILD, 2000, False,
        expect_reason_contains="祖先身份不可确认",
    )
    all_ok &= run_case(
        "process_tree_broken_child_missing",
        {100: 1}, ident_ok, 200, CHILD, 2000, False,
        expect_reason_contains="进程树断裂",
    )
    all_ok &= run_case(
        "creation_time_uncomparable_zero",
        parents_ok, {100: (LAUNCHER, 0), 200: (CHILD, 2000)}, 200, CHILD, 2000, False,
        expect_reason_contains="不可确认",
    )
    # Direct registered launcher still binds (not a descendant walk)
    all_ok &= run_case(
        "registered_launcher_itself_still_binds",
        parents_ok, ident_ok, 100, LAUNCHER, 1000, True,
    )

    report = {
        "check": "TRACK_X01_IDENTITY_VERIFY_ANCESTOR_CREATED",
        "started_at": now(),
        "cases": cases,
        "all_pass": all_ok and all(c["pass"] for c in cases),
        "finished_at": now(),
    }
    out_dir = REPO / "v2" / "construction" / "track-x01-evidence" / "identity-verify"
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / "ancestor-created-synthetic-cases.json"
    dest.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"wrote": str(dest), "all_pass": report["all_pass"], "cases": cases}, ensure_ascii=False, indent=2))
    return 0 if report["all_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
