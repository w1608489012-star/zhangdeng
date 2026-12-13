"""Generate a review-only additive diff against the unchanged official plugin."""
from __future__ import annotations

import difflib
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PRODUCT = Path(r"D:\codex\zhangdeng-final-batch05-layout-redesign-implement01")
OFFICIAL = PRODUCT / "v2/app/evidence/knowledge_core02_test_safety.py"
POLICY = ROOT / "candidate/support/tg01_plugin_policy.py"
OUT_DIR = ROOT / "candidate/proposals"
OUT_PLUGIN = OUT_DIR / "knowledge_core02_test_safety_tg01_proposal.py"
OUT_DIFF = OUT_DIR / "knowledge_core02_test_safety_tg01.patch"

HELPERS = {
    "file_org_latch_child.py": ROOT / "candidate/helpers/file_org_latch_child.py",
    "file_org_sidecar_crash_child.py": ROOT / "candidate/helpers/file_org_sidecar_crash_child.py",
    "file_org_native_crash_child.py": ROOT / "candidate/helpers/file_org_native_crash_child.py",
    "file_org_junction_child.py": ROOT / "candidate/helpers/file_org_junction_child.py",
}
CANDIDATE_MAP = {
    "candidate/native_tests/test_file_organization_native_windows_candidate.py": ROOT / "candidate/native_tests/test_file_organization_native_windows_candidate.py",
    "candidate/native_tests/native_support.py": ROOT / "candidate/native_tests/native_support.py",
    "candidate/helpers/file_org_native_crash_child.py": HELPERS["file_org_native_crash_child.py"],
    "candidate/helpers/file_org_junction_child.py": HELPERS["file_org_junction_child.py"],
    "candidate/contracts/product_source_pins.json": ROOT / "candidate/contracts/product_source_pins.json",
}
FORMAL_MAP = {
    "v2/app/tests/file_organization_native/test_file_organization_native_windows_candidate.py": CANDIDATE_MAP["candidate/native_tests/test_file_organization_native_windows_candidate.py"],
    "v2/app/tests/file_organization_native/native_support.py": CANDIDATE_MAP["candidate/native_tests/native_support.py"],
    "v2/app/evidence/knowledge_core02_children/file_org_native_crash_child.py": HELPERS["file_org_native_crash_child.py"],
    "v2/app/evidence/knowledge_core02_children/file_org_junction_child.py": HELPERS["file_org_junction_child.py"],
    "v2/app/evidence/knowledge_core02_children/product_source_pins.json": CANDIDATE_MAP["candidate/contracts/product_source_pins.json"],
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> dict[str, object]:
    if not OFFICIAL.is_file() or not POLICY.is_file():
        raise RuntimeError("official plugin or candidate policy source is missing")
    for path in [*HELPERS.values(), *CANDIDATE_MAP.values()]:
        if not path.is_file() or path.is_symlink():
            raise RuntimeError(f"plugin proposal dependency is missing or redirected: {path}")
    official = OFFICIAL.read_text(encoding="utf-8")
    candidate_map = {rel: sha(path) for rel, path in CANDIDATE_MAP.items()}
    formal_map = {rel: sha(path) for rel, path in FORMAL_MAP.items()}
    helper_hashes = {name: sha(path) for name, path in HELPERS.items()}
    policy = POLICY.read_text(encoding="utf-8")
    policy = policy.replace("__TG01_HELPER_HASHES__", repr(helper_hashes))
    policy = policy.replace("__TG01_CANDIDATE_HASHES__", repr(candidate_map))
    policy = policy.replace("__TG01_FORMAL_HASHES__", repr(formal_map))
    if "__TG01_" in policy:
        raise RuntimeError("unexpanded TG01 plugin policy placeholder")
    anchor = "def _safe_child(command, kwargs) -> bool:\n"
    if official.count(anchor) != 1:
        raise RuntimeError("official plugin safe-child anchor is not unique")
    proposal = official.replace(anchor, policy + "\n\n" + anchor, 1)
    initial = (
        "def _safe_child(command, kwargs) -> bool:\n"
        "    \"\"\"Match a small command allowlist by executable, path/hash, args, cwd and env.\"\"\"\n"
        "    if not isinstance(command, (list, tuple)) or not command:\n"
        "        return False\n"
    )
    replacement = (
        "def _safe_child(command, kwargs) -> bool:\n"
        "    \"\"\"Match a small command allowlist by executable, path/hash, args, cwd and env.\"\"\"\n"
        "    if not isinstance(command, (list, tuple)) or not command:\n"
        "        return False\n"
        "    if len(command) >= 2 and Path(str(command[1])).name in TG01_HELPER_HASHES:\n"
        "        return _tg01_child_allowed(command, kwargs)\n"
    )
    if proposal.count(initial) != 1:
        raise RuntimeError("official plugin command gate anchor is not unique")
    proposal = proposal.replace(initial, replacement, 1)
    trusted_old = (
        "trusted_helpers = {\n"
        "                _normalized(CHILD_ROOT / name) for name in HELPER_HASHES\n"
        "            }"
    )
    trusted_new = (
        "trusted_helpers = ({_normalized(CHILD_ROOT / name) for name in HELPER_HASHES}\n"
        "                               | {_normalized(CHILD_ROOT / name) for name in TG01_HELPER_HASHES})"
    )
    if proposal.count(trusted_old) != 1:
        raise RuntimeError("official plugin trusted-helper anchor is not unique")
    proposal = proposal.replace(trusted_old, trusted_new, 1)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_PLUGIN.write_text(proposal, encoding="utf-8", newline="\n")
    diff = "".join(difflib.unified_diff(
        official.splitlines(keepends=True), proposal.splitlines(keepends=True),
        fromfile="a/v2/app/evidence/knowledge_core02_test_safety.py",
        tofile="b/v2/app/evidence/knowledge_core02_test_safety.py (TG01 proposal only)",
    ))
    OUT_DIFF.write_text(diff, encoding="utf-8", newline="\n")
    return {
        "status": "PROPOSAL_ONLY_NOT_APPROVED",
        "product_plugin_sha256": sha(OFFICIAL),
        "proposal_plugin_sha256": sha(OUT_PLUGIN),
        "proposal_diff_sha256": sha(OUT_DIFF),
        "helper_sha256": helper_hashes,
        "candidate_native_source_sha256": candidate_map,
        "formal_native_source_sha256": formal_map,
        "product_repository_modified": False,
    }


if __name__ == "__main__":
    print(json.dumps(main(), ensure_ascii=False, indent=2))
