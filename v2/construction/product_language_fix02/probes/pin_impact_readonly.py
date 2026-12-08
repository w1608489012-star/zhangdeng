from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re


REPO = Path(__file__).resolve().parents[4]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_runner_hash(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    normalized, count = re.subn(
        r'(?m)^EXPECTED_CATALOG_SHA256 = "[0-9a-fA-F_]+"$',
        'EXPECTED_CATALOG_SHA256 = "__CATALOG_SHA256__"',
        text,
        count=1,
    )
    if count != 1:
        raise RuntimeError("canonical runner anchor was not uniquely found")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def main() -> int:
    tools = REPO / "v2" / "tools"
    catalog_path = tools / "test_scopes.json"
    runner_path = tools / "test_runner.py"
    nodes_path = tools / "approved_nodes.json"
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    nodes = json.loads(nodes_path.read_text(encoding="utf-8"))
    approved = {
        name: value for name, value in catalog["scopes"].items()
        if value.get("execution") == "approved"
    }
    static_only = {
        name: value for name, value in catalog["scopes"].items()
        if value.get("execution") == "static_only"
    }
    mismatch_scopes: dict[str, dict[str, str]] = {}
    mismatch_refs: list[dict[str, str]] = []
    external_refs: list[dict[str, str]] = []
    missing_refs: list[dict[str, str]] = []
    for scope_name, scope in catalog["scopes"].items():
        for source, expected in scope.get("source_sha256", {}).items():
            if source.startswith("@v09/"):
                external_refs.append({"scope": scope_name, "source": source, "expected": expected})
    for scope_name, scope in approved.items():
        for source, expected in scope.get("source_sha256", {}).items():
            if source.startswith("@v09/"):
                continue
            path = REPO / Path(source)
            if not path.is_file():
                missing_refs.append({"scope": scope_name, "source": source, "expected": expected})
                actual = "MISSING"
            elif source == "v2/tools/test_runner.py":
                actual = canonical_runner_hash(path)
            else:
                actual = sha256(path)
            if actual != expected:
                mismatch_scopes.setdefault(scope_name, {})[source] = expected
                mismatch_refs.append({"scope": scope_name, "source": source, "expected": expected, "actual": actual})

    scope_node_counts = {}
    node_scopes = nodes.get("scopes", {}) if isinstance(nodes, dict) else {}
    for name, scope in approved.items():
        listed = node_scopes.get(name, [])
        scope_node_counts[name] = len(listed) if isinstance(listed, list) else int(scope.get("expected_node_count", 0))
    mismatch_nodes = sum(scope_node_counts.get(name, 0) for name in mismatch_scopes)
    canonical_actual = canonical_runner_hash(runner_path)
    result = {
        "method": "read-only manifest reconciliation; no test runner verify/run and no tests executed",
        "approved_scope_count": len(approved),
        "approved_node_count": sum(scope_node_counts.values()),
        "approved_node_counts_by_scope": scope_node_counts,
        "mismatched_scope_count": len(mismatch_scopes),
        "mismatched_node_count": mismatch_nodes,
        "unique_mismatched_file_count": len({item["source"] for item in mismatch_refs}),
        "mismatched_reference_count": len(mismatch_refs),
        "mismatched_scopes": {key: sorted(value) for key, value in mismatch_scopes.items()},
        "mismatched_references": mismatch_refs,
        "external_v09_reference_count_not_checked": len(external_refs),
        "external_v09_references_not_checked": external_refs,
        "missing_source_reference_count": len(missing_refs),
        "missing_source_references": missing_refs,
        "static_only_scope_count_locked": len(static_only),
        "static_only_node_count_locked": sum(int(value.get("expected_node_count", 0)) for value in static_only.values()),
        "runner_sha256_canonical_manifest": catalog.get("runner_sha256_canonical"),
        "runner_sha256_canonical_actual": canonical_actual,
        "runner_canonical_matches_manifest": canonical_actual == catalog.get("runner_sha256_canonical"),
        "runner_raw_sha256": sha256(runner_path),
        "test_scopes_sha256": sha256(catalog_path),
        "approved_nodes_sha256": sha256(nodes_path),
        "safety_plugin_sha256": sha256(REPO / catalog["safety_plugin"]["path"]),
    }
    output = REPO / "v2" / "construction" / "product_language_fix02" / "evidence" / "pin_impact_readonly.json"
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in result.items() if key not in {"approved_node_counts_by_scope", "mismatched_references", "external_v09_references_not_checked"}}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
