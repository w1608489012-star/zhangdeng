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


def _platform_notes(test_id: str, detail: str) -> tuple[str, ...]:
    lowered_id = test_id.casefold()
    lowered_detail = detail.casefold()
    notes: list[str] = []
    if "test_actual_linux_preflight" in lowered_id:
        notes.append("not applicable on Windows: Linux-only preflight")
    if "cannot find context for 'fork'" in lowered_detail:
        notes.append("not applicable on Windows: fork start method is unavailable")
    if ("winerror 32" in lowered_detail or "being used by another process" in lowered_detail) and ".sqlite" in lowered_detail:
        notes.append("Windows SQLite file-handle contention")
    if "runner~1" in lowered_detail and "runneradmin" in lowered_detail:
        notes.append("Windows runner path alias: short path differs from long path")
    return tuple(notes)


def _md(value: str, limit: int = 260) -> str:
    value = " ".join(value.split()).replace("|", "\\|")
    if len(value) > limit:
        value = value[: limit - 1] + "…"
    return value


def _status_counts(cases: dict[str, dict[str, str]]) -> Counter[str]:
    return Counter(case["status"] for case in cases.values())



def validate_pytest_junit_gate(path: Path, *, role: str, exit_code: int) -> dict[str, int]:
    """Require completed, parseable pytest evidence before interpreting baseline failures."""
    if role not in {"baseline", "candidate"}:
        raise ValueError("role must be baseline or candidate")
    root = ET.parse(path).getroot()
    if root.tag not in {"testsuite", "testsuites"}:
        raise ValueError("JUnit root must be testsuite or testsuites")
    testcases = list(root.iter("testcase"))
    if not testcases:
        raise ValueError("JUnit report contains no testcase records")

    for node in root.iter():
        if node.tag == "error":
            raise ValueError("JUnit contains a test or collection error")
        error_count = node.attrib.get("errors")
        if error_count is not None:
            try:
                parsed_error_count = int(error_count)
            except ValueError as exc:
                raise ValueError("JUnit has an invalid errors count") from exc
            if parsed_error_count != 0:
                raise ValueError("JUnit reports test or collection errors")

    failures = sum(case.find("failure") is not None for case in testcases)
    skipped = sum(case.find("skipped") is not None for case in testcases)
    if role == "baseline":
        if exit_code not in {0, 1}:
            raise ValueError("baseline pytest did not complete normally")
        if exit_code == 0 and failures:
            raise ValueError("baseline exit code contradicts JUnit failures")
        if exit_code == 1 and failures == 0:
            raise ValueError("baseline exit code 1 has no recorded assertion failures")
    else:
        if exit_code != 0:
            raise ValueError("candidate pytest must exit successfully")
        if failures:
            raise ValueError("candidate JUnit contains failed testcases")

    return {"cases": len(testcases), "failures": failures, "skipped": skipped}


def main() -> int:
    if len(sys.argv) not in (6, 8, 10):
        raise SystemExit(
            "usage: compare_noai_baseline.py BASE_JUNIT CANDIDATE_JUNIT BASE_SHA "
            "CANDIDATE_SHA SUMMARY_FILE [BASE_LABEL CANDIDATE_LABEL [BASE_EXIT CANDIDATE_EXIT]]"
        )
    base_path, candidate_path = Path(sys.argv[1]), Path(sys.argv[2])
    base_sha, candidate_sha = sys.argv[3], sys.argv[4]
    summary_path = Path(sys.argv[5])
    base_label = sys.argv[6] if len(sys.argv) in (8, 10) else "Baseline"
    candidate_label = sys.argv[7] if len(sys.argv) in (8, 10) else "Candidate"
    baseline_gate = candidate_gate = None
    if len(sys.argv) == 10:
        try:
            baseline_exit = int(sys.argv[8])
            candidate_exit = int(sys.argv[9])
            baseline_gate = validate_pytest_junit_gate(
                base_path, role="baseline", exit_code=baseline_exit,
            )
            candidate_gate = validate_pytest_junit_gate(
                candidate_path, role="candidate", exit_code=candidate_exit,
            )
        except (OSError, ET.ParseError, ValueError) as exc:
            summary_path.parent.mkdir(parents=True, exist_ok=True)
            with summary_path.open("a", encoding="utf-8") as stream:
                stream.write(
                    "# JUnit evidence gate rejected\n\n"
                    "The baseline or candidate pytest run did not provide acceptable completed evidence.\n"
                )
            print(f"JUnit evidence gate rejected ({type(exc).__name__}).", file=sys.stderr)
            return 2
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
        platform_notes = _platform_notes(case_id, base_detail + " " + candidate_detail)
        platform_note = "; ".join(platform_notes)

        if candidate_status == "failed" and base_status != "failed":
            # Platform notes explain failures; they never erase a raw status delta.
            introduced += 1
        if base_status == "failed" and candidate_status != "failed":
            resolved += 1
        if platform_notes and (base_status == "failed" or candidate_status == "failed"):
            platform_failures += 1
            if any(note.startswith("not applicable on Windows:") for note in platform_notes):
                platform_inapplicable_failures += 1
                if any("Linux-only preflight" in note for note in platform_notes):
                    linux_only_failures += 1
                if any("fork start method" in note for note in platform_notes):
                    fork_unavailable_failures += 1
            if any(note.startswith("Windows runner path alias:") for note in platform_notes):
                runner_path_alias_failures += 1
            if any(note.startswith("Windows SQLite file-handle contention") for note in platform_notes):
                sqlite_lock_failures += 1

        if base_status == "failed" or candidate_status == "failed" or base_status != candidate_status:
            if candidate_status == "failed" and base_status != "failed":
                classification = (
                    f"new candidate failure (raw status delta); {platform_note}"
                    if platform_note else "new candidate failure (raw status delta)"
                )
            elif base_status == "failed" and candidate_status != "failed":
                classification = f"baseline-only failure; {platform_note}" if platform_note else "baseline-only failure"
            elif base_status == "failed" and candidate_status == "failed":
                classification = f"failure in both runs; {platform_note}" if platform_note else "failure in both runs; inspect both reasons"
            else:
                classification = "status changed"
            rows.append(
                f"| {_md(case_id, 180)} | {base_status} | {candidate_status} | "
                f"{_md(classification)} | {_md(base_detail)} | {_md(candidate_detail)} |"
            )

    candidate_only_failures = sum(candidate[item]["status"] == "failed" for item in candidate_only)
    for case_id in candidate_only:
        case = candidate[case_id]
        platform_notes = _platform_notes(case_id, case["detail"])
        if case["status"] == "failed" and platform_notes:
            platform_failures += 1
            if any(note.startswith("not applicable on Windows:") for note in platform_notes):
                platform_inapplicable_failures += 1
                if any("Linux-only preflight" in note for note in platform_notes):
                    linux_only_failures += 1
                if any("fork start method" in note for note in platform_notes):
                    fork_unavailable_failures += 1
            if any(note.startswith("Windows runner path alias:") for note in platform_notes):
                runner_path_alias_failures += 1
            if any(note.startswith("Windows SQLite file-handle contention") for note in platform_notes):
                sqlite_lock_failures += 1
    introduced_total = introduced + candidate_only_failures
    ai_excluded_common = sum(
        case_id in baseline and case_id in candidate and _is_ai_engine_test(case_id)
        for case_id in baseline.keys() & candidate.keys()
    )
    lines = [
        f"# Windows {base_label} vs {candidate_label} regression comparison",
        "",
        f"- {base_label} source: {base_sha}",
        f"- {candidate_label} source: {candidate_sha}",
        "- Both suites ran sequentially on the same Windows 2022 job, Python environment, and installed test dependencies.",
        "- Test data and local app-data directories were isolated per checkout. Full pytest output remains in this Actions run log.",
        "",
        "| Suite | JUnit records | Passed | Failed | Errors | Skipped |",
        "|---|---:|---:|---:|---:|---:|",
        f"| {base_label} | {sum(base_counts.values())} | {base_counts['passed']} | {base_counts['failed']} | {base_counts['error']} | {base_counts['skipped']} |",
        f"| {candidate_label} | {sum(candidate_counts.values())} | {candidate_counts['passed']} | {candidate_counts['failed']} | {candidate_counts['error']} | {candidate_counts['skipped']} |",
        "",
        "## Shared non-AI test IDs",
        "",
        f"- Compared: {len(shared)}",
        f"- Shared failures: {base_label} {shared_base_failures}, {candidate_label} {shared_candidate_failures}",
        f"- New failing shared IDs: {introduced}",
        f"- New failing candidate-only IDs: {candidate_only_failures}",
        f"- Total new failing IDs: {introduced_total}",
        f"- Baseline failures that pass in PR: {resolved}",
        f"- Platform-specific failing IDs requiring separate interpretation: {platform_failures}",
        f"- Platform-inapplicable failing IDs: {platform_inapplicable_failures} (Linux-only: {linux_only_failures}; fork unavailable: {fork_unavailable_failures})",
        f"- Windows runner short/long path alias failing IDs: {runner_path_alias_failures}",
        f"- Windows SQLite file-handle failing IDs: {sqlite_lock_failures}",
        f"- Common AI-engine test IDs excluded: {ai_excluded_common}",
        f"- Baseline-only AI-retired IDs: {len(base_only_ai)} ({sum(baseline[item]['status'] == 'failed' for item in base_only_ai)} failed)",
        f"- Baseline-only non-AI IDs: {len(base_only_non_ai)}",
        f"- Candidate-only IDs: {len(candidate_only)} ({candidate_only_failures} failed)",
        "",
        "## Failed or changed shared cases",
        "",
        f"| Test ID | {base_label} | {candidate_label} | Classification | {base_label} failure detail | {candidate_label} failure detail |",
        "|---|---|---|---|---|---|",
    ]
    lines.extend(rows or ["| None | — | — | — | — | — |"])
    if candidate_only:
        lines.extend(["", "## Candidate-only cases", ""])
        for case_id in candidate_only:
            case = candidate[case_id]
            notes = "; ".join(_platform_notes(case_id, case["detail"]))
            detail = f"; {notes}" if notes else ""
            if case["status"] == "failed" and case["detail"]:
                detail += f"; {_md(case['detail'], 180)}"
            lines.append(f"- {case['status']}: {_md(case_id, 220)}{detail}")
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
        "Platform notes are descriptive only; every candidate failed status whose baseline status was not failed is counted as a new failure. Baseline-only failures are not product acceptance.",
        "",
    ])
    if baseline_gate is not None and candidate_gate is not None:
        lines.extend([
            "",
            "## Pytest completion and evidence gate",
            "",
            f"- {base_label} pytest exit: {baseline_exit}; recorded cases: {baseline_gate['cases']}; "
            f"assertion failures: {baseline_gate['failures']}; skipped: {baseline_gate['skipped']}.",
            f"- {candidate_label} pytest exit: {candidate_exit}; recorded cases: {candidate_gate['cases']}; "
            f"failures: {candidate_gate['failures']}; skipped: {candidate_gate['skipped']}.",
            "- Baseline exit 1 is accepted only when its JUnit is complete, parseable, and records assertion failures without errors.",
            "- Candidate failures, incomplete runs, missing or invalid JUnit evidence, and comparison deltas remain blocking.",
        ])
    report = "\n".join(lines)
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    with summary_path.open("a", encoding="utf-8") as stream:
        stream.write(report)
    safe_console_report = report.encode("ascii", "backslashreplace").decode("ascii")
    print(safe_console_report)
    return 1 if introduced_total else 0


if __name__ == "__main__":
    raise SystemExit(main())
