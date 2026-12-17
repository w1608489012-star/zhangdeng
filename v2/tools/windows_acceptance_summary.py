"""Aggregate locked EE01 runner JSON summaries without rerunning test scopes."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

STATUSES = {"PASS", "FAIL", "BLOCKED", "ERROR", "SKIP"}


def aggregate(results: list[dict[str, Any]]) -> dict[str, Any]:
    counts = {status: 0 for status in sorted(STATUSES)}
    normalized = []
    for item in results:
        status = str(item.get("status", "ERROR")).upper()
        if status not in STATUSES:
            status = "ERROR"
        counts[status] += 1
        normalized.append({**item, "status": status})
    if counts["ERROR"]:
        overall, exit_code = "ERROR", 2
    elif counts["BLOCKED"]:
        overall, exit_code = "BLOCKED", 2
    elif counts["FAIL"]:
        overall, exit_code = "FAIL", 1
    else:
        overall, exit_code = "PASS", 0
    return {"status": overall, "exit_code": exit_code, "counts": counts, "results": normalized}


def self_test() -> None:
    cases = [
        ([{"status": "PASS"}], "PASS", 0),
        ([{"status": "FAIL"}], "FAIL", 1),
        ([{"status": "BLOCKED"}], "BLOCKED", 2),
        ([{"status": "ERROR"}], "ERROR", 2),
        ([{"status": "SKIP"}], "PASS", 0),
        ([{"status": s} for s in ("PASS", "FAIL", "BLOCKED", "ERROR", "SKIP")], "ERROR", 2),
    ]
    for rows, expected_status, expected_exit in cases:
        actual = aggregate(rows)
        assert (actual["status"], actual["exit_code"]) == (expected_status, expected_exit), actual
        for status in STATUSES:
            assert actual["counts"][status] == sum(
                1 for row in rows if str(row.get("status", "ERROR")).upper() == status
            ), actual
    mixed_statuses = aggregate([{"status": s} for s in ("PASS", "FAIL", "BLOCKED", "ERROR", "SKIP")])
    assert mixed_statuses["counts"] == {s: 1 for s in sorted(STATUSES)}
    # A pass stays counted once; the aggregator never schedules or retries work.
    mixed = aggregate([{"scope": "already-passed", "status": "PASS"}])
    assert mixed["counts"]["PASS"] == 1 and len(mixed["results"]) == 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("results", nargs="*", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        print(json.dumps({"status": "PASS", "cases": 6, "exit_logic": "verified"}))
        return 0
    rows = []
    for path in args.results:
        try:
            rows.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError) as exc:
            rows.append({"scope": path.stem, "status": "ERROR", "error": type(exc).__name__})
    result = aggregate(rows)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return result["exit_code"]


if __name__ == "__main__":
    raise SystemExit(main())
