from __future__ import annotations

import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path


AI_ENGINE_MARKERS = (
    "local_ai",
    "ai_core",
    "aic01",
    "aic02",
    "aic04",
    "g5",
    "home_draft",
    "settings_catalog_has_nine_planned_categories",
    "ai_status_distinguishes_open_manual_panel",
)


def _case_id(case: ET.Element) -> str:
    return f"{case.attrib.get('classname', '')}::{case.attrib.get('name', '')}"


def _failure_detail(case: ET.Element) -> str:
    parts: list[str] = []
    for tag in ("failure", "error"):
        for node in case.findall(tag):
            message = node.attrib.get("message", "")
            if message:
                parts.append(message)
            if node.text:
                parts.append(node.text)
    return " ".join(" ".join(parts).split())


def _read_cases(path: Path) -> tuple[dict[str, dict[str, str]], Counter[str]]:
    root = ET.parse(path).getroot()
    cases: dict[str, dict[str, str]] = {}
    record_counts: Counter[str] = Counter()
    priority = {"skipped": 1, "passed": 2, "failed": 3}
    for case in root.iter("testcase"):
        test_id = _case_id(case)
        if case.find("failure") is not None:
            status = "failed"
            record_status = "failed"
        elif case.find("error") is not None:
            status = "failed"
            record_status = "error"
        elif case.find("skipped") is not None:
            status = "skipped"
            record_status = "skipped"
        else:
            status = "passed"
            record_status = "passed"
        record_counts[record_status] += 1
        detail = _failure_detail(case)
        if test_id in cases:
            existing = cases[test_id]
            if priority[status] > priority[existing["status"]]:
                existing["status"] = status
            if detail and detail not in existing["detail"]:
                existing["detail"] = " ".join(part for part in (existing["detail"], detail) if part)
        else:
            cases[test_id] = {"status": status, "detail": detail}
    return cases, record_counts


def _is_ai_engine_test(test_id: str) -> bool:
    lowered = test_id.casefold()
    return any(marker in lowered for marker in AI_ENGINE_MARKERS)


def _platform_note(test_id: str, detail: str) -> str:
    lowered_id = test_id.casefold()
    lowered_detail = detail.casefold()
    if "test_actual_linux_preflight" in lowered_id:
        return "not applicable on Windows: Linux-only preflight"
    if "cannot find context for 'fork'" in lowered_detail:
        return "not applicable on Windows: fork start method is unavailable"
    if "runner~1" in lowered_detail and "runneradmin" in lowered_detail:
        return "Windows runner path alias: short path differs from long path"
    if ("winerror 32" in lowered_detail or "being used by another process" in lowered_detail) and ".sqlite" in lowered_detail:
        return "Windows SQLite file-handle contention"
    return ""


def _md(value: str, limit: int = 260) -> str:
    value = " ".join(value.split()).replace("|", "\\|")
    if len(value) > limit:
        value = value[: limit - 1] + "…"
    return value


def _status_counts(cases: dict[str, dict[str, str]]) -> Counter[str]:
    return Counter(case["status"] for case in cases.values())


def main() -> int:
    if len(sys.argv) != 6:
        raise SystemExit(
            "usage: compare_noai_baseline.py BASE_JUNIT CANDIDATE_JUNIT BASE_SHA CANDIDATE_SHA SUMMARY_FILE"
        )
    base_path, candidate_path = Path(sys.argv[1]), Path(sys.argv[2])
    base_sha, candidate_sha = sys.argv[3], sys.argv[4]
    summary_path = Path(sys.argv[5])

    baseline, base_counts = _read_cases(base_path)
    candidate, candidate_counts = _read_cases(candidate_path)
    shared = sorted(
        case_id
        for case_id in baseline.keys() & candidate.keys()
        if not _is_ai_engine_test(case_id)
    )
    baseline_only = baseline.keys() - candidate.keys()
    base_only_ai = sorted(case_id for case_id in baseline_only if _is_ai_engine_test(case_id))
    base_only_non_ai = sorted(case_id for case_id in baseline_only if not _is_ai_engine_test(case_id))
    candidate_only = sorted(candidate.keys() - baseline.keys())
    shared_base_failures = sum(baseline[item]["status"] == "failed" for item in shared)
    shared_candidate_failures = sum(candidate[item]["status"] == "failed" for item in shared)
    introduced = 0
    resolved = 0
    platform_failures = 0
    platform_inapplicable_failures = 0
    linux_only_failures = 0
    fork_unavailable_failures = 0
    runner_path_alias_failures = 0
    sqlite_lock_failures = 0
    rows: list[str] = []

    for case_id in shared:
        base_status = baseline[case_id]["status"]
        candidate_status = candidate[case_id]["status"]
        base_detail = baseline[case_id]["detail"]
        candidate_detail = candidate[case_id]["detail"]
        platform_note = _platform_note(case_id, base_detail + " " + candidate_detail)

        if candidate_status == "failed" and base_status != "failed":
            if not platform_note.startswith("not applicable on Windows:"):
                introduced += 1
        if base_status == "failed" and candidate_status != "failed":
            resolved += 1
        if platform_note and (base_status == "failed" or candidate_status == "failed"):
            platform_failures += 1
            if platform_note.startswith("not applicable on Windows:"):
                platform_inapplicable_failures += 1
                if "Linux-only preflight" in platform_note:
                    linux_only_failures += 1
                if "fork start method" in platform_note:
                    fork_unavailable_failures += 1
            elif platform_note.startswith("Windows runner path alias:"):
                runner_path_alias_failures += 1
            elif platform_note.startswith("Windows SQLite file-handle contention"):
                sqlite_lock_failures += 1

        if base_status == "failed" or candidate_status == "failed" or base_status != candidate_status:
            if platform_note.startswith("not applicable on Windows:"):
                classification = f"platform not applicable: {platform_note}"
            elif base_status == "failed" and candidate_status == "failed":
                classification = f"failure in both runs; {platform_note}" if platform_note else "failure in both runs; inspect both reasons"
            elif base_status == "failed":
                classification = f"baseline-only failure; {platform_note}" if platform_note else "baseline-only failure"
            elif candidate_status == "failed":
                classification = f"new candidate failure; {platform_note}" if platform_note else "new candidate failure"
            else:
                classification = "status changed"
            rows.append(
                f"| {_md(case_id, 180)} | {base_status} | {candidate_status} | "
                f"{_md(classification)} | {_md(base_detail)} | {_md(candidate_detail)} |"
            )

    candidate_only_failures = sum(candidate[item]["status"] == "failed" for item in candidate_only)
    introduced_total = introduced + candidate_only_failures
    ai_excluded_common = sum(
        case_id in baseline and case_id in candidate and _is_ai_engine_test(case_id)
        for case_id in baseline.keys() & candidate.keys()
    )
    lines = [
        "# Windows main vs PR #13 regression comparison",
        "",
        f"- Main source: {base_sha}",
        f"- PR source: {candidate_sha}",
        "- Both suites ran sequentially on the same Windows 2022 job, Python environment, and installed test dependencies.",
        "- Test data and local app-data directories were isolated per checkout. Full pytest output remains in this Actions run log.",
        "",
        "| Suite | JUnit records | Passed | Failed | Errors | Skipped |",
        "|---|---:|---:|---:|---:|---:|",
        f"| Main | {sum(base_counts.values())} | {base_counts['passed']} | {base_counts['failed']} | {base_counts['error']} | {base_counts['skipped']} |",
        f"| PR #13 | {sum(candidate_counts.values())} | {candidate_counts['passed']} | {candidate_counts['failed']} | {candidate_counts['error']} | {candidate_counts['skipped']} |",
        "",
        "## Shared non-AI test IDs",
        "",
        f"- Compared: {len(shared)}",
        f"- Shared failures: main {shared_base_failures}, PR {shared_candidate_failures}",
        f"- New failing shared IDs: {introduced}",
        f"- New failing candidate-only IDs: {candidate_only_failures}",
        f"- Total new failing IDs: {introduced_total}",
        f"- Baseline failures that pass in PR: {resolved}",
        f"- Platform-specific failing IDs requiring separate interpretation: {platform_failures}",
        f"- Platform-inapplicable failing IDs: {platform_inapplicable_failures} (Linux-only: {linux_only_failures}; fork unavailable: {fork_unavailable_failures})",
        f"- Windows runner short/long path alias failures: {runner_path_alias_failures}",
        f"- Windows SQLite file-handle failures: {sqlite_lock_failures}",
        f"- Common AI-engine test IDs excluded: {ai_excluded_common}",
        f"- Baseline-only AI-retired IDs: {len(base_only_ai)} ({sum(baseline[item]['status'] == 'failed' for item in base_only_ai)} failed)",
        f"- Baseline-only non-AI IDs: {len(base_only_non_ai)}",
        f"- Candidate-only IDs: {len(candidate_only)} ({candidate_only_failures} failed)",
        "",
        "## Failed or changed shared cases",
        "",
        "| Test ID | Main | PR #13 | Classification | Main failure detail | PR failure detail |",
        "|---|---|---|---|---|---|",
    ]
    lines.extend(rows or ["| None | — | — | — | — | — |"])
    if candidate_only:
        lines.extend(["", "## Candidate-only cases", ""])
        for case_id in candidate_only:
            case = candidate[case_id]
            lines.append(f"- {case['status']}: {_md(case_id, 220)}")
    if base_only_ai:
        lines.extend(["", "## AI-specific baseline-only cases removed with the AI entry points", ""])
        for case_id in base_only_ai:
            case = baseline[case_id]
            lines.append(f"- {case['status']}: {_md(case_id, 220)}")
    if base_only_non_ai:
        lines.extend(["", "## Baseline-only non-AI cases", ""])
        for case_id in base_only_non_ai:
            lines.append(f"- {_md(case_id, 220)}")
    lines.extend([
        "",
        "A baseline failure remains a Windows regression failure unless its case is explicitly identified as platform-specific. Baseline-only failures are not reported as product acceptance.",
        "",
    ])
    report = "\n".join(lines)
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    with summary_path.open("a", encoding="utf-8") as stream:
        stream.write(report)
    safe_console_report = report.encode("ascii", "backslashreplace").decode("ascii")
    print(safe_console_report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
