from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[4]
BASELINE = "6778dcd634cb0114dc94d28d0f7316cb44daa54f"
CANDIDATE = "6cffd037a26361293babe69db6530e4969c3015f"


def sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def main() -> int:
    scopes = json.loads((ROOT / "v2/tools/test_scopes.json").read_text(encoding="utf-8"))["scopes"]
    approved = json.loads((ROOT / "v2/tools/approved_nodes.json").read_text(encoding="utf-8"))["scopes"]
    selected = {key: value for key, value in scopes.items() if value.get("execution") == "approved"}
    rows: list[dict[str, object]] = []

    for scope_id, scope in selected.items():
        for path, pinned in scope.get("source_sha256", {}).items():
            full_path = ROOT / path
            candidate_hash = sha256(full_path.read_bytes()) if full_path.is_file() else None
            try:
                baseline_bytes = subprocess.check_output(
                    ["git", "show", f"{BASELINE}:{path}"], cwd=ROOT, stderr=subprocess.DEVNULL
                )
            except subprocess.CalledProcessError:
                baseline_bytes = None
            baseline_hash = sha256(baseline_bytes) if baseline_bytes is not None else None
            rows.append({
                "scope_id": scope_id,
                "approved_node_count": len(approved.get(scope_id, [])),
                "source_path": path,
                "pinned_sha256": pinned,
                "baseline_sha256": baseline_hash or "",
                "candidate_sha256": candidate_hash or "",
                "stale_at_baseline": baseline_hash != pinned,
                "stale_at_candidate": candidate_hash != pinned,
                "new_stale_reference": baseline_hash == pinned and candidate_hash != pinned,
                "missing_at_candidate": candidate_hash is None,
                "baseline_blob_missing": baseline_hash is None,
            })

    evidence = ROOT / "v2/verification/def14/evidence"
    with (evidence / "DEF14_CUMULATIVE_PIN_LEDGER.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    def stats(flag: str) -> dict[str, object]:
        matches = [row for row in rows if row[flag]]
        scope_ids = {str(row["scope_id"]) for row in matches}
        files = {str(row["source_path"]) for row in matches}
        node_ids = {node for scope_id in scope_ids for node in approved.get(scope_id, [])}
        return {
            "stale_reference_count": len(matches),
            "stale_scope_count": len(scope_ids),
            "nodes_in_stale_scopes_sum": sum(len(approved.get(scope_id, [])) for scope_id in scope_ids),
            "unique_node_signatures_in_stale_scopes": len(node_ids),
            "unique_source_files": len(files),
            "scope_ids": sorted(scope_ids),
            "unique_files": sorted(files),
        }

    static_only = [scope for scope in scopes.values() if scope.get("execution") == "static_only"]
    summary = {
        "baseline_commit": BASELINE,
        "candidate_product_commit": CANDIDATE,
        "approved_scope_count": len(selected),
        "approved_node_count_sum": sum(len(approved.get(scope_id, [])) for scope_id in selected),
        "approved_node_signatures_unique": len({node for scope_id in selected for node in approved.get(scope_id, [])}),
        "approved_source_pin_reference_count": len(rows),
        "baseline": stats("stale_at_baseline"),
        "candidate": stats("stale_at_candidate"),
        "new_stale_reference_count": sum(bool(row["new_stale_reference"]) for row in rows),
        "source_pin_refs_fixed": sum(bool(row["stale_at_baseline"]) and not bool(row["stale_at_candidate"]) for row in rows),
        "missing_candidate_files": sum(bool(row["missing_at_candidate"]) for row in rows),
        "static_only_scopes_excluded": len(static_only),
        "static_only_nodes_excluded": sum(int(scope["expected_node_count"]) for scope in static_only),
        "formal_tests_run": False,
        "pin_synced": False,
        "interpretation": "Read-only hash comparison of approved source pins against the initial DEF14 baseline and final product candidate; it does not execute tests or imply those scopes passed.",
    }
    (evidence / "DEF14_CUMULATIVE_PIN_SUMMARY.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
