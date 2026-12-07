from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[4]
BASELINE = "3513ca33d6d90553ab151317a101dbf4a56f1697"
TARGETS = (
    "v2/app/qml/pages/HomePage.qml",
    "v2/app/qml/pages/SettingsPage.qml",
    "v2/app/qml/pages/AllFeaturesPage.qml",
)
OUT = Path(__file__).resolve().parents[1] / "evidence" / "DEF13_PIN_IMPACT.json"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    scopes = json.loads((ROOT / "v2/tools/test_scopes.json").read_text(encoding="utf-8"))
    paths = {}
    for path in TARGETS:
        old = subprocess.run(
            ["git", "show", f"{BASELINE}:{path}"], cwd=ROOT, check=True,
            capture_output=True,
        ).stdout
        new = (ROOT / path).read_bytes()
        paths[path] = {"baseline_sha256": sha(old), "candidate_sha256": sha(new)}
    references = []
    approved_scopes = {}
    for scope_name, scope in scopes["scopes"].items():
        if scope.get("execution") != "approved":
            continue
        mapped = scope.get("source_sha256", {})
        hits = []
        for path in TARGETS:
            if path in mapped:
                hits.append({
                    "path": path,
                    "pinned_sha256": mapped[path],
                    "candidate_sha256": paths[path]["candidate_sha256"],
                    "matches_baseline": mapped[path] == paths[path]["baseline_sha256"],
                    "matches_candidate": mapped[path] == paths[path]["candidate_sha256"],
                })
        if hits:
            approved_scopes[scope_name] = {
                "expected_node_count": scope.get("expected_node_count"),
                "references": hits,
            }
            references.extend({"scope": scope_name, **hit} for hit in hits)

    test_contracts = {}
    for rel in ("v2/app/tests/test_gui_closure01.py", "v2/app/tests/test_gui_closure04.py"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        hits = []
        if rel.endswith("test_gui_closure01.py"):
            import re
            for matched_path, digest in re.findall(r'"pages/([^\"]+\.qml)"\s*:\s*"([0-9a-f]{64})"', text):
                full_path = f"v2/app/qml/pages/{matched_path}"
                if full_path in paths:
                    hits.append({
                        "path": full_path,
                        "kind": "test_reviewed_qml_sources_match_the_tested_ui_blobs expected hash",
                        "expected_sha256": digest,
                        "matches_baseline": digest == paths[full_path]["baseline_sha256"],
                        "matches_candidate": digest == paths[full_path]["candidate_sha256"],
                    })
        if rel.endswith("test_gui_closure04.py"):
            hits.extend({"path": "HomePage.qml", "kind": "old pocket route assertion", "value": "all",
                         "line": line + 1}
                        for line, value in enumerate(text.splitlines())
                        if '"homePocketTools", "all"' in value)
        test_contracts[rel] = hits

    unique_scope_count = len(approved_scopes)
    node_count = sum(int(row.get("expected_node_count") or 0)
                     for row in approved_scopes.values())
    payload = {
        "baseline_commit": BASELINE,
        "candidate_commit_at_probe": subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True,
            capture_output=True, text=True, encoding="utf-8",
        ).stdout.strip(),
        "targets": paths,
        "approved_scope_count": unique_scope_count,
        "approved_node_sum_for_affected_scopes": node_count,
        "unique_changed_source_file_count": len(TARGETS),
        "pin_reference_count": len(references),
        "pin_references_stale_at_baseline": sum(1 for row in references if not row["matches_baseline"]),
        "newly_stale_pin_references": sum(1 for row in references
                                           if row["matches_baseline"] and not row["matches_candidate"]),
        "pin_references_matching_candidate": sum(1 for row in references if row["matches_candidate"]),
        "pin_references_stale": sum(1 for row in references if not row["matches_candidate"]),
        "affected_scopes": approved_scopes,
        "formal_test_contract_anchors": test_contracts,
        "governance": {
            "formal_tests_run": False,
            "test_scopes_modified": False,
            "pins_synchronized": False,
            "approved_nodes_modified": False,
            "static_only_run": False,
        },
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
