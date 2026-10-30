from __future__ import annotations

import sys
from pathlib import Path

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
