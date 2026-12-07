"""Reconcile DEF-12 source SHA impacts without changing any test pins."""

from __future__ import annotations

import csv
import hashlib
import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[4]
BASELINE = "ff1a08c13ad13d33563a3ec2c11375074c077a72"
SOURCE_FILES = (
    "v2/app/domain/workflow_center_lab.py",
    "v2/app/domain/workspace_associations.py",
    "v2/app/main.py",
    "v2/app/qml/pages/CoordinationPage.qml",
    "v2/app/scenario_insight_bridge.py",
)
UNCHANGED_GOVERNANCE_FILES = (
    "v2/tools/test_scopes.json",
    "v2/tools/approved_nodes.json",
    "v2/tools/test_runner.py",
)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    catalog_path = ROOT / "v2" / "tools" / "test_scopes.json"
    catalog_bytes = catalog_path.read_bytes()
    catalog = json.loads(catalog_bytes.decode("utf-8"))
    scopes = catalog["scopes"]
    rows = []
    affected = {}

    for source in SOURCE_FILES:
        baseline_bytes = subprocess.check_output(
            ["git", "show", f"{BASELINE}:{source}"], cwd=ROOT,
        )
        candidate_bytes = (ROOT / source).read_bytes()
        baseline_hash = sha256(baseline_bytes)
        candidate_hash = sha256(candidate_bytes)
        for scope_name, scope in scopes.items():
            expected = scope.get("source_sha256", {}).get(source)
            if expected is None:
                continue
            affected[scope_name] = int(scope["expected_node_count"])
            rows.append({
                "source_file": source,
                "baseline_commit": BASELINE,
                "baseline_sha256": baseline_hash,
                "candidate_sha256": candidate_hash,
                "catalog_pin_sha256": expected,
                "baseline_already_mismatched": str(expected != baseline_hash).lower(),
                "candidate_mismatched": str(expected != candidate_hash).lower(),
                "scope": scope_name,
                "execution": scope["execution"],
                "expected_node_count": scope["expected_node_count"],
            })

    out = ROOT / "v2" / "verification" / "def12" / "evidence" / "DEF12_PIN_IMPACT.csv"
    with out.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    lines = [
        f"direct_pin_edges={len(rows)}",
        f"distinct_scopes={len(affected)}",
        f"distinct_expected_nodes={sum(affected.values())}",
        "distinct_scopes_list=" + ",".join(sorted(affected)),
        "pin_sync=NOT_AUTHORIZED_AND_NOT_PERFORMED",
    ]
    for path in UNCHANGED_GOVERNANCE_FILES:
        baseline_bytes = subprocess.check_output(
            ["git", "show", f"{BASELINE}:{path}"], cwd=ROOT,
        )
        current_bytes = (ROOT / path).read_bytes()
        lines.append(
            f"governance_file_unchanged::{path}="
            f"{sha256(baseline_bytes) == sha256(current_bytes)};sha256={sha256(current_bytes)}"
        )
    for name in ("product_realuse03", "product_realuse10"):
        scope = scopes[name]
        baseline_main = sha256(subprocess.check_output(
            ["git", "show", f"{BASELINE}:v2/app/main.py"], cwd=ROOT,
        ))
        expected_main = scope["source_sha256"]["v2/app/main.py"]
        lines.append(
            f"preexisting_scope_mismatch::{name}::main.py="
            f"{expected_main != baseline_main};expected={expected_main};baseline={baseline_main}"
        )
    (out.parent / "DEF12_PIN_IMPACT_SUMMARY.txt").write_text(
        "\n".join(lines) + "\n", encoding="utf-8",
    )
    print("\n".join(lines))


if __name__ == "__main__":
    main()
