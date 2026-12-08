from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[4]
BASELINE = "07e9a3c1a7242b524f3456ef1440547df6f031bb"
CHANGED = ("v2/app/domain/data_migration.py",)
MANIFEST = ROOT / "v2/tools/test_scopes.json"
OUTPUT = Path(__file__).resolve().parents[1] / "raw/pin_impact_readonly.json"


def sha256(data: bytes | None) -> str | None:
    return hashlib.sha256(data).hexdigest() if data is not None else None


def baseline_bytes(path: str) -> bytes | None:
    result = subprocess.run(["git", "show", f"{BASELINE}:{path}"], cwd=ROOT,
                            capture_output=True, check=False)
    return result.stdout if result.returncode == 0 else None


def counts(rows: list[dict[str, object]]) -> dict[str, int]:
    unique_scopes = {str(row["scope"]): int(row["nodes"]) for row in rows}
    return {
        "references": len(rows),
        "unique_files": len({str(row["path"]) for row in rows}),
        "unique_scopes": len(unique_scopes),
        "unique_scope_nodes": sum(unique_scopes.values()),
    }


def main() -> None:
    manifest_bytes = MANIFEST.read_bytes()
    manifest = json.loads(manifest_bytes.decode("utf-8"))
    scopes = manifest["scopes"]
    source_by_path: dict[str, tuple[bytes | None, bytes | None]] = {}
    for scope in scopes.values():
        for path in scope.get("source_sha256", {}):
            if path not in source_by_path:
                baseline = baseline_bytes(path)
                current_path = ROOT / path
                current = current_path.read_bytes() if current_path.is_file() else None
                source_by_path[path] = (baseline, current)

    before: list[dict[str, object]] = []
    after: list[dict[str, object]] = []
    newly_stale: list[dict[str, object]] = []
    direct_file_refs: list[dict[str, object]] = []
    for scope_name, scope in scopes.items():
        execution = str(scope.get("execution", "unknown"))
        nodes = int(scope.get("expected_node_count", 0))
        for path, expected in scope.get("source_sha256", {}).items():
            baseline, current = source_by_path[path]
            old_hash, new_hash = sha256(baseline), sha256(current)
            row = {"scope": scope_name, "path": path, "nodes": nodes,
                   "execution": execution, "expected_sha256": expected,
                   "baseline_sha256": old_hash, "candidate_sha256": new_hash}
            if old_hash != expected:
                before.append(row)
            if new_hash != expected:
                after.append(row)
            if old_hash == expected and new_hash != expected:
                newly_stale.append(row)
            if path in CHANGED:
                direct_file_refs.append(row)

    def group(rows: list[dict[str, object]], execution: str) -> dict[str, int]:
        return counts([row for row in rows if row["execution"] == execution])

    output = {
        "comparison_baseline_commit": BASELINE,
        "candidate_worktree_head_before_product_commit": subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
            check=True, text=True,
        ).stdout.strip(),
        "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
        "manifest_runner_sha256_canonical": manifest.get("runner_sha256_canonical"),
        "approved_scope_count": sum(1 for scope in scopes.values() if scope.get("execution") == "approved"),
        "approved_node_count": sum(int(scope.get("expected_node_count", 0)) for scope in scopes.values()
                                    if scope.get("execution") == "approved"),
        "static_only_scope_count": sum(1 for scope in scopes.values() if scope.get("execution") == "static_only"),
        "static_only_node_count": sum(int(scope.get("expected_node_count", 0)) for scope in scopes.values()
                                       if scope.get("execution") == "static_only"),
        "stale_before": {kind: group(before, kind) for kind in ("approved", "static_only")},
        "stale_candidate": {kind: group(after, kind) for kind in ("approved", "static_only")},
        "newly_stale_from_this_round": {kind: group(newly_stale, kind) for kind in ("approved", "static_only")},
        "direct_modified_file_references": direct_file_refs,
        "limits": ["Read-only hash comparison only; no manifest, Pin, runner, or test was changed.",
                   "Formal pytest, EE01, and all static_only scopes were not run."],
    }
    OUTPUT.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(OUTPUT), "stale_before": output["stale_before"],
                      "stale_candidate": output["stale_candidate"],
                      "newly_stale": output["newly_stale_from_this_round"],
                      "direct_refs": len(direct_file_refs)}, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
