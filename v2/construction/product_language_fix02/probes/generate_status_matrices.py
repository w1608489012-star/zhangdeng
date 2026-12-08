from __future__ import annotations

import csv
import json
from pathlib import Path
import re
import subprocess


REPO = Path(__file__).resolve().parents[4]
SOURCE = Path(r"D:\codex\handoff\final-batch05-product-language-review01")
OUT = REPO / "v2" / "construction" / "product_language_fix02" / "evidence"

PLA_UPDATES = {
    "PLA-003": ("DIRECT_FIX_VERIFIED_REVIEW_PENDING", "The AutomationPage sample action copy is now user-facing and was rechecked in the official Qt 6.8.3 product composition; unrelated FILE-CORE03 and DEF-14 locks remain in force."),
    "PLA-006": ("DIRECT_FIX_VERIFIED_REVIEW_PENDING", "Windows PowerShell 5.1 parser and synthetic uninstall/packaging probes pass; real install/upgrade not run."),
    "PLA-007": ("PARTIAL_REMAINS", "Product wording for device trends and self-check is verified in Qt 6.8.3 scenes; dynamic backend states and actual self-check remain untested."),
    "PLA-008": ("DIRECT_FIX_VERIFIED_REVIEW_PENDING", "The generated default workspace description is corrected at its source and the product workspace page was rendered; historical user-authored descriptions were not rewritten."),
    "PLA-010": ("DIRECT_FIX_VERIFIED_REVIEW_PENDING", "Window page rendered in product mode with Chinese safety copy; no actual window-switch action was invoked."),
    "PLA-011": ("DIRECT_FIX_VERIFIED_REVIEW_PENDING", "Automation product/lab copy and warning visibility were checked in the Qt 6.8.3 product scenes; no rule was enabled or executed."),
    "PLA-012": ("DIRECT_FIX_VERIFIED_REVIEW_PENDING", "Safety prose preserved and warning classification driven by structured run state/list facts in the Qt 6.8.3 logic probe."),
    "PLA-016": ("PARTIAL_REMAINS", "Both saved-scenario version labels now use natural Chinese; the official Qt 6.8.3 scene checked the saved-card label in a synthetic display-only state. Rare dynamic events and evidence-source combinations remain unexhausted."),
    "PLA-018": ("DIRECT_FIX_VERIFIED_REVIEW_PENDING", "Actual isolated directory searches cover empty/unbounded, 0, positive bounds, invalid input, and clearing."),
    "PLA-019": ("PARTIAL_REMAINS", "Blank, null, invalid, and missing-zone timestamps now render as time needing review; numeric epoch zero remains valid. An isolated DST transition probe passed, while non-UTC Windows host acceptance remains pending."),
    "PLA-020": ("PARTIAL_REMAINS", "Known workflow status copy is mapped by exact matches, arbitrary names, paths, and preview values remain unchanged, and the obsolete soft-removal/read-only-review phrasing is corrected. Rare dynamic messages and all editor/modal states remain unexhausted."),
    "PLA-021": ("CARRIED_FORWARD_PARTIAL", "Frozen V1 and 44 backend files were not changed or exhaustively re-audited; V2 display-boundary work only."),
}

PLS_UPDATES = {
    "PLS-001": ("INHERITED_PASS; NARROW_RECHECK", "Official Qt 6.8.3 product session and normal close path observed; full prior A/B close-guard evidence inherited."),
    "PLS-002": ("INHERITED_PASS; NARROW_RECHECK", "App wording change compiled and normal product close path exited cleanly; prior guarded-close evidence inherited."),
    "PLS-003": ("INHERITED_PASS; NOT REPEATED", "Migration security logic was not changed; prior REVIEW01 evidence retained."),
    "PLS-004": ("INHERITED_PASS; NOT REPEATED", "File rename capability status logic was not changed; prior REVIEW01 evidence retained."),
    "PLS-005": ("DIRECT_FIX_VERIFIED_REVIEW_PENDING", "Original prose-loss and regex-coupling defects corrected; structured state cases and prose invariance passed. Actual authorization/execution was not invoked."),
    "PLS-006": ("INHERITED_PASS; QT6 COMPILE RECHECK", "Affected QML components compile under official Qt 6.8.3; prior 26-route zero-warning result inherited."),
}

EVIDENCE_BY_FILE = {
    "v2/app/qml/App.qml": "Qt 6.8.3 official product composition; normal close path; source diff; prior close guard evidence inherited.",
    "v2/app/domain/automation_rule_lab.py": "Generated sample text source inspection; automation product-mode scenes; no rule enabled or run.",
    "v2/app/domain/persistent_app_workspace.py": "Generated default description source inspection; workspace product-mode scenes; historical user text untouched.",
    "v2/app/qml/components/LocalTime.js": "Qt QJSEngine date/epoch checks and isolated America/New_York DST transition probe.",
    "v2/app/qml/pages/AutomationPage.qml": "Official product Qt 6.8.3 blue/dark × standard/compact scene renders; no rule executed.",
    "v2/app/qml/pages/CoordinationPage.qml": "Official product Qt 6.8.3 blue/dark × standard/compact saved-card editor scene with synthetic display-only version; no service write invoked.",
    "v2/app/qml/pages/DeviceSelfCheckPanel.qml": "Official product Qt 6.8.3 scenes and source-to-rendered state assertions; self-check button not activated.",
    "v2/app/qml/pages/DeviceTrendsPanel.qml": "Official product Qt 6.8.3 scenes and source-to-rendered status assertions; historical data not fabricated.",
    "v2/app/qml/pages/FilesPage.qml": "Qt 6.8.3 QJSEngine helper cases plus actual isolated synthetic directory search result matrix.",
    "v2/app/qml/pages/WindowSwitchPage.qml": "Official product Qt 6.8.3 scene; no real window switching or target interaction.",
    "v2/app/qml/pages/WorkflowCenterPage.qml": "Qt 6.8.3 QJSEngine structured warning/prose tests and product page renders; no workflow execution.",
    "v2/app/qml/pages/WorkspaceCorePage.qml": "Official product workspace page scene; default-generated text verified; no historical custom text rewritten.",
}


def main() -> int:
    current_paths = set(subprocess.check_output(["git", "diff", "--name-only"], cwd=REPO, text=True).splitlines())
    original_csv = SOURCE / "DELIVERABLE_02_PLA_001_TO_022_RECHECK_MATRIX.csv"
    with original_csv.open(encoding="utf-8-sig", newline="") as stream:
        original_pla = list(csv.DictReader(stream))
    with (OUT / "PLA_001_022_FIX02_STATUS.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        fields = ["id", "severity", "review01_verdict", "fix02_disposition", "fix02_evidence", "review01_finding"]
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in original_pla:
            disposition, evidence = PLA_UPDATES.get(
                row["id"], ("INHERITED_FROM_REVIEW01_NOT_RETESTED", "No directly related source behavior changed in this FIX02 batch."))
            writer.writerow({
                "id": row["id"], "severity": row["severity"], "review01_verdict": row["review_verdict"],
                "fix02_disposition": disposition, "fix02_evidence": evidence,
                "review01_finding": row["evidence_and_findings"],
            })

    with (OUT / "PLS_001_006_FIX02_STATUS.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        fields = ["id", "review01_verdict", "fix02_disposition", "fix02_evidence"]
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in PLS_UPDATES.items():
            key, (disposition, evidence) = row
            # PLS-005 was the only REVIEW01 failure; the other five were PASS.
            writer.writerow({"id": key, "review01_verdict": "FAIL" if key == "PLS-005" else "PASS",
                             "fix02_disposition": disposition, "fix02_evidence": evidence})

    def09_path = SOURCE / "DELIVERABLE_07_DEF09_75FILES_FINAL_DISPOSITION.md"
    def09_rows = []
    for line in def09_path.read_text(encoding="utf-8-sig").splitlines():
        match = re.match(r"^\|\s*(\d+)\s*\|\s*`([^`]+)`\s*\|\s*(是|否)\s*\|\s*\*\*(.*?)\*\*\s*\|\s*(.*?)\s*\|$", line)
        if not match:
            continue
        number, path, change_flag, original_status, disposition = match.groups()
        original_status = original_status.strip()
        direct_evidence = EVIDENCE_BY_FILE.get(path, "")
        touched = path in current_paths
        if touched and direct_evidence:
            current = "DIRECTLY_TOUCHED_REVIEW_PENDING"
        elif direct_evidence:
            current = "DIRECTLY_RECHECKED_REVIEW_PENDING"
        elif original_status.startswith("PASS"):
            current = "INHERITED_REVIEW01_PASS_NOT_RETESTED"
        elif original_status == "UNVERIFIED" or original_status.startswith("UNVERIFIED"):
            current = "CARRIED_FORWARD_UNVERIFIED"
        else:
            current = "CARRIED_FORWARD_" + original_status.replace(" ", "_").upper()
        def09_rows.append({
            "row": number, "path": path, "changed_in_review01": change_flag,
            "review01_status": original_status, "changed_in_fix02": "YES" if touched else "NO",
            "fix02_status": current,
            "fix02_evidence_or_disposition": direct_evidence or disposition.strip(),
        })
    if len(def09_rows) != 75:
        raise RuntimeError(f"Expected 75 DEF-09 rows, parsed {len(def09_rows)}")
    with (OUT / "DEF09_75_FILES_FIX02_STATUS.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(def09_rows[0]))
        writer.writeheader()
        writer.writerows(def09_rows)

    summary = {
        "PLA_rows": len(original_pla),
        "PLA_original_verdict_counts": {verdict: sum(row["review_verdict"] == verdict for row in original_pla)
                                         for verdict in ("PASS", "PARTIAL", "FAIL", "UNVERIFIED")},
        "PLS_rows": len(PLS_UPDATES),
        "PLS_original_verdict_counts": {"PASS": 5, "PARTIAL": 0, "FAIL": 1, "UNVERIFIED": 0},
        "DEF09_rows": len(def09_rows),
        "DEF09_review01_counts": {status: sum(row["review01_status"].startswith(status) for row in def09_rows)
                                   for status in ("PASS", "PARTIAL", "FAIL", "UNVERIFIED")},
        "DEF09_executive_summary_counts": {"PASS": 21, "PARTIAL": 10, "FAIL": 3, "UNVERIFIED": 41},
        "DEF09_count_discrepancy": {
            "source": "REVIEW01 executive summary reports 21/10/3/41; counting the 75 row-level records in DELIVERABLE_07 yields 20/8/4/43.",
            "disposition": "Preserved both source values; did not infer or rewrite historical verdicts.",
        },
        "DEF09_fix02_directly_related_rows": [row["path"] for row in def09_rows if row["fix02_status"].startswith("DIRECTLY_")],
        "scope_note": "Dispositions are implementation and scoped evidence states only; no audit-wide closure or independent review is claimed.",
    }
    (OUT / "residual_status_counts.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
