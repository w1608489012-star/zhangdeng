from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
import subprocess


REPO = Path(__file__).resolve().parents[4]
PRODUCT_BASE = "0a07a182fc42307aaef5266ac7e0058317af8c9c"
EVIDENCE_BASE = "848417f351ac2ee99bbec265cfe04ffbf01b60fb"
ALLOWED = {
    "packaging/windows/v2/Install-V2.ps1",
    "packaging/windows/v2/Uninstall-V2.ps1",
    "v2/app/domain/automation_rule_lab.py",
    "v2/app/domain/persistent_app_workspace.py",
    "v2/app/qml/App.qml",
    "v2/app/qml/components/LocalTime.js",
    "v2/app/qml/pages/AutomationPage.qml",
    "v2/app/qml/pages/CoordinationPage.qml",
    "v2/app/qml/pages/DeviceSelfCheckPanel.qml",
    "v2/app/qml/pages/DeviceTrendsPanel.qml",
    "v2/app/qml/pages/FilesPage.qml",
    "v2/app/qml/pages/WindowSwitchPage.qml",
    "v2/app/qml/pages/WorkflowCenterPage.qml",
}
OUT = REPO / "v2" / "construction" / "product_language_fix02" / "evidence"


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=REPO).decode("utf-8").strip()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    head = git("rev-parse", "HEAD")
    parent = git("rev-parse", "HEAD^")
    tree = git("rev-parse", "HEAD^{tree}")
    app_tree = git("rev-parse", "HEAD:v2/app")
    branch = git("branch", "--show-current")
    changed = set(git("diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD").splitlines())
    if parent != EVIDENCE_BASE:
        raise AssertionError({"expected_parent": EVIDENCE_BASE, "actual_parent": parent})
    if git("rev-parse", f"{PRODUCT_BASE}:v2/app") != git("rev-parse", f"{parent}:v2/app"):
        raise AssertionError("The evidence-only parent changed the approved product App Tree.")
    if changed != ALLOWED:
        raise AssertionError({"allowed": sorted(ALLOWED), "actual": sorted(changed)})
    if git("merge-base", "--is-ancestor", PRODUCT_BASE, "HEAD") is None:
        raise AssertionError("Approved product baseline is not an ancestor.")
    records = []
    for relative in sorted(changed):
        path = REPO / Path(relative)
        records.append({"path": relative, "sha256": sha256(path), "bytes": path.stat().st_size})
    result = {
        "branch": branch,
        "product_commit": head,
        "tree": tree,
        "parent": parent,
        "approved_product_baseline": PRODUCT_BASE,
        "approved_product_baseline_app_tree": git("rev-parse", f"{PRODUCT_BASE}:v2/app"),
        "parent_app_tree": git("rev-parse", f"{parent}:v2/app"),
        "app_tree": app_tree,
        "changed_files": records,
        "changed_file_count": len(records),
        "formal_tests_pins_runner_safety_plugin_v1_schema_changed": False,
    }
    (OUT / "candidate_identity.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with (OUT / "source_change_list.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["path", "sha256", "bytes"])
        writer.writeheader()
        writer.writerows(records)
    patch = subprocess.check_output(["git", "show", "--format=fuller", "--binary", "HEAD"], cwd=REPO)
    (OUT / "product_source_diff.patch").write_bytes(patch)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
