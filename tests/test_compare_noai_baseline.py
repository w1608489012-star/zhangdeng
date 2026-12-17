from __future__ import annotations

import sys
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from tools import compare_noai_baseline


def _junit(cases: str) -> str:
    return f'<?xml version="1.0"?><testsuites><testsuite>{cases}</testsuite></testsuites>'


def test_sqlite_contention_and_path_alias_are_both_classified_and_raw_deltas_counted(
    tmp_path: Path, monkeypatch, capsys,
):
    base = tmp_path / "base.xml"
    candidate = tmp_path / "candidate.xml"
    summary = tmp_path / "summary.md"
    sqlite_detail = (
        "PermissionError [WinError 32] file is used by another process: "
        r"C:\Users\runneradmin\AppData\Local\Temp\RUNNER~1\migration.sqlite3"
    )
    base.write_text(_junit(
        '<testcase classname="db.test" name="test_sqlite_contention">'
        f'<failure message="{sqlite_detail}" />'
        "</testcase>"
        '<testcase classname="process.test" name="test_fork">'
        '<skipped message="not available in baseline" /></testcase>'
    ), encoding="utf-8")
    candidate.write_text(_junit(
        '<testcase classname="db.test" name="test_sqlite_contention">'
        f'<failure message="{sqlite_detail}" />'
        "</testcase>"
        '<testcase classname="process.test" name="test_fork">'
        '<failure message="cannot find context for \'fork\'" /></testcase>'
        '<testcase classname="new.test" name="test_candidate_only">'
        '<failure message="new failure" /></testcase>'
    ), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", [
        "compare_noai_baseline.py", str(base), str(candidate),
        "base-sha", "candidate-sha", str(summary), "PR #14 original", "WINSAFE candidate",
    ])

    result = compare_noai_baseline.main()
    report = summary.read_text(encoding="utf-8")
    assert result == 1
    assert "- New failing shared IDs: 1" in report
    assert "- New failing candidate-only IDs: 1" in report
    assert "- Total new failing IDs: 2" in report
    assert "- Windows runner short/long path alias failing IDs: 1" in report
    assert "- Windows SQLite file-handle failing IDs: 1" in report
    assert "Windows SQLite file-handle contention" in report
    assert "Windows runner path alias" in report
    assert "PR #14 original" in report and "WINSAFE candidate" in report
    assert "new candidate failure (raw status delta)" in report
    assert "candidate-only" in capsys.readouterr().out


def test_winerror32_sqlite_note_precedes_path_alias_note():
    notes = compare_noai_baseline._platform_notes(
        "db.test::test_migration",
        r"WinError 32 RUNNER~1 runneradmin data.sqlite",
    )
    assert notes == (
        "Windows SQLite file-handle contention",
        "Windows runner path alias: short path differs from long path",
    )

def test_baseline_gate_accepts_only_completed_junit_assertion_failures(tmp_path: Path):
    failed = tmp_path / "baseline-failed.xml"
    failed.write_text(_junit(
        '<testcase classname="baseline.test" name="assertion"><failure message="old assertion" /></testcase>'
        '<testcase classname="baseline.test" name="pass" />'
    ), encoding="utf-8")

    result = compare_noai_baseline.validate_pytest_junit_gate(
        failed, role="baseline", exit_code=1,
    )
    assert result == {"cases": 2, "failures": 1, "skipped": 0}
    with pytest.raises(ValueError, match="did not complete normally"):
        compare_noai_baseline.validate_pytest_junit_gate(failed, role="baseline", exit_code=2)
    with pytest.raises(ValueError, match="contradicts"):
        compare_noai_baseline.validate_pytest_junit_gate(failed, role="baseline", exit_code=0)

    passed = tmp_path / "baseline-passed.xml"
    passed.write_text(_junit('<testcase classname="baseline.test" name="pass" />'), encoding="utf-8")
    with pytest.raises(ValueError, match="no recorded assertion failures"):
        compare_noai_baseline.validate_pytest_junit_gate(passed, role="baseline", exit_code=1)


def test_junit_gate_blocks_missing_unparseable_empty_and_error_reports(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        compare_noai_baseline.validate_pytest_junit_gate(
            tmp_path / "missing.xml", role="baseline", exit_code=1,
        )
    invalid = tmp_path / "invalid.xml"
    invalid.write_text("<testsuites><broken>", encoding="utf-8")
    with pytest.raises(ET.ParseError):
        compare_noai_baseline.validate_pytest_junit_gate(invalid, role="baseline", exit_code=1)
    empty = tmp_path / "empty.xml"
    empty.write_text("<testsuites />", encoding="utf-8")
    with pytest.raises(ValueError, match="no testcase"):
        compare_noai_baseline.validate_pytest_junit_gate(empty, role="baseline", exit_code=1)
    error_report = tmp_path / "error.xml"
    error_report.write_text(_junit(
        '<testcase classname="baseline.test" name="collection"><error message="collection error" /></testcase>'
    ), encoding="utf-8")
    with pytest.raises(ValueError, match="error"):
        compare_noai_baseline.validate_pytest_junit_gate(error_report, role="baseline", exit_code=1)


def test_candidate_gate_requires_zero_exit_and_zero_failures(tmp_path: Path):
    passing = tmp_path / "candidate-pass.xml"
    passing.write_text(_junit('<testcase classname="candidate.test" name="pass" />'), encoding="utf-8")
    assert compare_noai_baseline.validate_pytest_junit_gate(
        passing, role="candidate", exit_code=0,
    ) == {"cases": 1, "failures": 0, "skipped": 0}
    with pytest.raises(ValueError, match="must exit successfully"):
        compare_noai_baseline.validate_pytest_junit_gate(passing, role="candidate", exit_code=1)
    failing = tmp_path / "candidate-fail.xml"
    failing.write_text(_junit(
        '<testcase classname="candidate.test" name="failure"><failure message="new failure" /></testcase>'
    ), encoding="utf-8")
    with pytest.raises(ValueError, match="failed testcases"):
        compare_noai_baseline.validate_pytest_junit_gate(failing, role="candidate", exit_code=0)


def test_main_allows_historical_baseline_assertions_when_candidate_is_clean(tmp_path: Path, monkeypatch):
    baseline = tmp_path / "baseline.xml"
    candidate = tmp_path / "candidate.xml"
    summary = tmp_path / "summary.md"
    baseline.write_text(_junit(
        '<testcase classname="shared.test" name="legacy_failure"><failure message="old assertion" /></testcase>'
    ), encoding="utf-8")
    candidate.write_text(_junit(
        '<testcase classname="shared.test" name="legacy_failure" />'
    ), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", [
        "compare_noai_baseline.py", str(baseline), str(candidate),
        "main-sha", "candidate-sha", str(summary), "main", "candidate", "1", "0",
    ])

    assert compare_noai_baseline.main() == 0
    report = summary.read_text(encoding="utf-8")
    assert "| main | 1 | 0 | 1 | 0 | 0 |" in report
    assert "| candidate | 1 | 1 | 0 | 0 | 0 |" in report
    assert "- Total new failing IDs: 0" in report
    assert "Baseline exit 1 is accepted only" in report


def test_windows_workflow_passes_pytest_exit_codes_to_the_evidence_gate():
    workflow = (Path(__file__).parents[1] / ".github" / "workflows" / "windows-noai-clean01.yml").read_text(
        encoding="utf-8",
    )
    assert "$summaryPath 'main' 'PR candidate' $baselineTestExit $candidateTestExit" in workflow
    final_gate = (
        "if ($baselineCompileExit -ne 0 -or $candidateCompileExit -ne 0 "
        "-or $candidateTestExit -ne 0 -or $comparisonExit -ne 0)"
    )
    assert final_gate in workflow
