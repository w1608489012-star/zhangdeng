from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).resolve().parents[1] / "raw" / "pin_impact_readonly.json"
BASELINE = "1bab50fd90efa363e60cf8144b639e768f0d676d"
CHANGED = [
    "v2/app/domain/data_migration.py",
    "v2/app/domain/settings_preferences.py",
    "v2/app/device_history_bridge.py",
    "v2/app/shell_bridge.py",
    "v2/app/qml/pages/AllFeaturesPage.qml",
    "v2/app/qml/pages/WorkflowCenterPage.qml",
    "v2/app/qml/components/ZDDateTimeFilterField.qml",
    "v2/app/qml/pages/SettingsPage.qml",
]


def git_blob(commit: str, path: str) -> bytes | None:
    result = subprocess.run(["git", "show", f"{commit}:{path}"], cwd=ROOT,
                           capture_output=True, check=False)
    return result.stdout if result.returncode == 0 else None


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def main() -> None:
    manifest_path = ROOT / "v2" / "tools" / "test_scopes.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    scopes = manifest["scopes"]
    pre_hashes = {path: git_blob(BASELINE, path) for path in CHANGED}
    post_hashes = {path: (ROOT / path).read_bytes() for path in CHANGED}
    consumers = {path: [] for path in CHANGED}
    pre_existing_stale = []
    post_stale = []
    newly_stale = []
    changed_pins = []
    baseline_cache = {path: git_blob(BASELINE, path) for path in {
        file_path for scope in scopes.values() for file_path in scope.get("source_sha256", {})
    }}
    current_cache = {}
    for path in baseline_cache:
        file_path = ROOT / path
        current_cache[path] = file_path.read_bytes() if file_path.is_file() else None
    for scope_name, scope in scopes.items():
        execution = scope.get("execution", "unknown")
        node_count = int(scope.get("expected_node_count", 0))
        for path, expected in scope.get("source_sha256", {}).items():
            if path in consumers:
                consumers[path].append({"scope": scope_name, "execution": execution,
                                        "nodes": node_count, "expected_sha256": expected})
            baseline_blob = baseline_cache.get(path)
            current_blob = current_cache.get(path)
            baseline_hash = digest(baseline_blob) if baseline_blob is not None else None
            current_hash = digest(current_blob) if current_blob is not None else None
            if baseline_hash != expected:
                pre_existing_stale.append({"scope": scope_name, "path": path, "expected": expected,
                                           "baseline_actual": baseline_hash, "execution": execution,
                                           "nodes": node_count})
            if current_hash != expected:
                post_stale.append({"scope": scope_name, "path": path, "expected": expected,
                                   "current_actual": current_hash, "execution": execution,
                                   "nodes": node_count})
            if baseline_hash == expected and current_hash != expected:
                newly_stale.append({"scope": scope_name, "path": path, "expected": expected,
                                    "current_actual": current_hash, "execution": execution,
                                    "nodes": node_count})
            if path in CHANGED and baseline_hash != current_hash:
                changed_pins.append({"scope": scope_name, "path": path, "expected": expected,
                                     "baseline_actual": baseline_hash, "current_actual": current_hash,
                                     "was_already_stale": baseline_hash != expected,
                                     "is_stale_now": current_hash != expected})
    consumer_scopes = {}
    for path, rows in consumers.items():
        consumer_scopes[path] = rows
    affected_scopes = {}
    for rows in consumers.values():
        for row in rows:
            affected_scopes[row["scope"]] = row
    def summary(rows):
        unique_scope_rows = {row["scope"]: row for row in rows}
        return {
            "references": len(rows),
            "unique_files": len({row["path"] for row in rows}),
            "unique_scopes": len(unique_scope_rows),
            "unique_scope_nodes": sum(int(row.get("nodes", 0)) for row in unique_scope_rows.values()),
            "approved_references": sum(1 for row in rows if row.get("execution") == "approved"),
            "static_only_references": sum(1 for row in rows if row.get("execution") == "static_only"),
        }
    def by_execution(rows):
        return {kind: summary([row for row in rows if row.get("execution") == kind])
                for kind in ("approved", "static_only")}
    consumer_refs = [{"scope": row["scope"], "path": path, **{k: v for k, v in row.items() if k != "scope"}}
                     for path, rows in consumers.items() for row in rows]
    output = {
        "baseline_commit": BASELINE,
        "manifest_sha256": digest(manifest_path.read_bytes()),
        "manifest_runner_sha256_canonical": manifest.get("runner_sha256_canonical"),
        "approved_scope_count": sum(1 for s in scopes.values() if s.get("execution") == "approved"),
        "approved_node_count": sum(int(s.get("expected_node_count", 0)) for s in scopes.values()
                                    if s.get("execution") == "approved"),
        "static_only_scope_count": sum(1 for s in scopes.values() if s.get("execution") == "static_only"),
        "static_only_node_count": sum(int(s.get("expected_node_count", 0)) for s in scopes.values()
                                       if s.get("execution") == "static_only"),
        "direct_consumers_of_modified_files": summary(consumer_refs),
        "direct_consumers_by_file": consumer_scopes,
        "affected_scope_nodes_deduplicated": sum(row["nodes"] for row in affected_scopes.values()),
        "whole_manifest_stale_before": {"approved": summary([r for r in pre_existing_stale if r["execution"] == "approved"]),
                                         "static_only_locked": summary([r for r in pre_existing_stale if r["execution"] == "static_only"])},
        "whole_manifest_stale_after": {"approved": summary([r for r in post_stale if r["execution"] == "approved"]),
                                        "static_only_locked": summary([r for r in post_stale if r["execution"] == "static_only"])},
        "newly_stale_references_from_this_diff": {"approved": summary([r for r in newly_stale if r["execution"] == "approved"]),
                                                    "static_only_locked": summary([r for r in newly_stale if r["execution"] == "static_only"])},
        "modified_file_pin_diffs": changed_pins,
        "limits": ["Read-only manifest/source hash comparison; no Pin or manifest was modified.",
                   "No formal tests or EE01/static_only scopes were run."]
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(OUT),
                      "direct_consumers": output["direct_consumers_of_modified_files"],
                      "affected_scope_nodes_deduplicated": output["affected_scope_nodes_deduplicated"],
                      "whole_manifest_stale_before": output["whole_manifest_stale_before"],
                      "whole_manifest_stale_after": output["whole_manifest_stale_after"],
                      "newly_stale": output["newly_stale_references_from_this_diff"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
