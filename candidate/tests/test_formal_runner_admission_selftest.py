"""Candidate-only strict runner admission selftests; not product EE01 nodes."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

PRODUCT_ROOT = Path(r"D:\codex\zhangdeng-final-batch05-layout-redesign-implement01")
RUNNER_PATH = PRODUCT_ROOT / "v2" / "tools" / "test_runner.py"
if not RUNNER_PATH.is_file():
    raise RuntimeError("the exact reviewed product runner is unavailable")
spec = importlib.util.spec_from_file_location("reviewed_formal_test_runner", RUNNER_PATH)
if spec is None or spec.loader is None:
    raise RuntimeError("the reviewed product runner cannot be imported")
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


@pytest.mark.parametrize("count", [1, 16, 55])
def test_strict_scope_accepts_only_complete_all_pass_summary(count: int):
    result = runner.parse_result(f"{count} passed in 1.23s", 0, count, strict_complete=True)
    assert result["status"] == "PASS"
    assert result["exit_code"] == 0
    assert result["counts"]["passed"] == count
    assert result["accounted"] == count


def test_strict_scope_records_warnings_without_counting_them_as_nodes():
    result = runner.parse_result("55 passed, 2 warnings in 1.23s", 0, 55, strict_complete=True)
    assert result["status"] == "PASS"
    assert result["counts"]["warnings"] == 2
    assert result["accounted"] == 55


@pytest.mark.parametrize("line", [
    "55 skipped in 0.30s",
    "54 passed, 1 skipped in 0.30s",
    "54 passed in 0.30s",
    "no tests ran in 0.00s",
    "55 passed in 0.30s\ncollection summary unavailable",
    "55 passed, 0 skipped in 0.30s",
    "1 xfailed, 54 passed in 0.30s",
    "1 xpassed, 54 passed in 0.30s",
])
def test_strict_scope_blocks_incomplete_or_malformed_evidence(line: str):
    result = runner.parse_result(line, 0, 55, strict_complete=True)
    assert result["status"] == "BLOCKED"
    assert result["exit_code"] == 2


def test_strict_scope_reports_real_failure_as_nonzero_fail():
    result = runner.parse_result("1 failed, 54 passed in 0.30s", 1, 55, strict_complete=True)
    assert result["status"] == "FAIL"
    assert result["exit_code"] == 1


def test_legacy_scope_retains_historical_skip_semantics():
    result = runner.parse_result("2 passed, 1 skipped", 0, 3)
    assert result["status"] == "PASS"
    assert result["exit_code"] == 0


def test_app_tree_target_is_fixed_and_not_derived_from_observed_head():
    identity = {
        "branch": runner.FILE_ORGANIZATION_BRANCH,
        "HEAD": "a" * 40,
        "tree": "b" * 40,
        "parent": "c" * 40,
        "app_tree": runner.FILE_ORGANIZATION_TARGET_APP_TREE,
        "app_worktree_clean": True,
    }
    runner.validate_product_target(identity, {"target_app_tree": runner.FILE_ORGANIZATION_TARGET_APP_TREE})
    bad = dict(identity, app_tree="d" * 40)
    with pytest.raises(runner.RunnerError, match="application tree"):
        runner.validate_product_target(bad, {"target_app_tree": runner.FILE_ORGANIZATION_TARGET_APP_TREE})


def test_native_appcontainer_gate_precedes_cross_volume_lookup_and_fixture_creation(tmp_path, monkeypatch):
    cross_parent = tmp_path / "must-not-be-inspected"
    monkeypatch.setenv("ZD_TG01_NATIVE_CROSS_ROOT_PARENT", str(cross_parent))
    monkeypatch.setattr(runner, "_windows_token_state", lambda: {"elevation": 0, "is_appcontainer": 1})
    monkeypatch.setattr(runner, "_guard_assignment", lambda _name: pytest.fail("later preflight was reached"))
    identity = {
        "branch": runner.FILE_ORGANIZATION_BRANCH,
        "HEAD": "a" * 40,
        "tree": "b" * 40,
        "parent": "c" * 40,
        "app_tree": runner.FILE_ORGANIZATION_TARGET_APP_TREE,
        "app_worktree_clean": True,
    }
    with pytest.raises(runner.RunnerError) as error:
        runner._native_preflight(identity, {"target_app_tree": runner.FILE_ORGANIZATION_TARGET_APP_TREE})
    assert error.value.code == "native_appcontainer"
    assert not cross_parent.exists()
