from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[4]
BASELINE = "6778dcd634cb0114dc94d28d0f7316cb44daa54f"
TRACKED_PATHS = [
    "v2/app/domain/workflow_center_lab.py",
    "v2/app/qml/components/qmldir",
    "v2/app/qml/pages/AutomationPage.qml",
    "v2/app/qml/pages/FilesPage.qml",
    "v2/app/qml/components/ZDDateTimeFilterField.qml",
    "v2/tools/migrate_profile_gui.py",
    "packaging/windows/v2/Install-V2.ps1",
    "packaging/windows/v2/README.md",
    "packaging/windows/v2/Uninstall-V2.ps1",
    "packaging/windows/v2/build_v2_package.ps1",
]


def sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def main() -> int:
    scopes_doc = json.loads((ROOT / "v2/tools/test_scopes.json").read_text(encoding="utf-8"))
    scope_map = scopes_doc["scopes"]
    rows: list[dict[str, object]] = []
    for source_path in TRACKED_PATHS:
        current_bytes = (ROOT / source_path).read_bytes()
        current_hash = sha256(current_bytes)
        for scope_id, scope in scope_map.items():
            pinned_hash = scope.get("source_sha256", {}).get(source_path)
            if not pinned_hash:
                continue
            baseline_bytes = subprocess.check_output(
                ["git", "show", f"{BASELINE}:{source_path}"], cwd=ROOT,
            )
            baseline_hash = sha256(baseline_bytes)
            rows.append({
                "source_path": source_path,
                "scope_id": scope_id,
                "expected_node_count": int(scope["expected_node_count"]),
                "pinned_sha256": pinned_hash,
                "baseline_sha256": baseline_hash,
                "candidate_sha256": current_hash,
                "stale_before_def14": pinned_hash != baseline_hash,
                "stale_after_candidate": pinned_hash != current_hash,
                "new_stale_reference": pinned_hash == baseline_hash and pinned_hash != current_hash,
            })

    path = ROOT / "v2/verification/def14/evidence/DEF14_PIN_IMPACT.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    columns = list(rows[0]) if rows else []
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)

    unique_scopes = {
        row["scope_id"]: int(row["expected_node_count"]) for row in rows
    }
    summary = {
        "baseline_commit": BASELINE,
        "candidate_product_commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True,
        ).strip(),
        "source_files_changed": len(TRACKED_PATHS),
        "unique_approved_scopes_directly_referencing_changed_files": len(unique_scopes),
        "unique_approved_nodes_in_those_scopes": sum(unique_scopes.values()),
        "direct_pin_references": len(rows),
        "preexisting_stale_references": sum(bool(row["stale_before_def14"]) for row in rows),
        "newly_stale_references_created_by_def14": sum(bool(row["new_stale_reference"]) for row in rows),
        "candidate_stale_references": sum(bool(row["stale_after_candidate"]) for row in rows),
        "scope_ids_and_nodes": unique_scopes,
        "changed_files_without_existing_scope_pin": [
            item for item in TRACKED_PATHS
            if not any(item in scope.get("source_sha256", {}) for scope in scope_map.values())
        ],
        "test_scopes_modified": False,
        "approved_nodes_modified": False,
        "formal_tests_run": False,
    }
    summary_path = ROOT / "v2/verification/def14/evidence/DEF14_PIN_IMPACT_SUMMARY.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
