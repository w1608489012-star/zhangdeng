"""Candidate-only strict runner admission selftests; not product EE01 nodes."""
from __future__ import annotations

import importlib.util
import json
import uuid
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


def _native_scope():
    catalog_path = PRODUCT_ROOT / "v2" / "tools" / "test_scopes.json"
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    return catalog["scopes"]["file_organization_native_windows01"]


def test_native_backend_manifest_maps_six_product_fields_to_four_runtime_identity_fields():
    manifest_path = (PRODUCT_ROOT / "v2" / "app" / "evidence" / "knowledge_core02_children"
                     / "product_source_pins.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    runner._validate_frozen_backend_manifest(manifest, _native_scope())
    product = manifest["product"]
    assert set(product) == {"branch", "commit", "tree", "parent", "app_tree", "repository"}
    assert {
        "HEAD": product["commit"], "tree": product["tree"],
        "parent": product["parent"], "app_tree": product["app_tree"],
    } == runner.FROZEN_BACKEND_IDENTITY


@pytest.mark.parametrize("field", ["branch", "commit", "tree", "parent", "app_tree", "repository"])
def test_native_backend_manifest_rejects_each_identity_field_drift(field: str):
    manifest_path = (PRODUCT_ROOT / "v2" / "app" / "evidence" / "knowledge_core02_children"
                     / "product_source_pins.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["product"][field] = str(PRODUCT_ROOT.parent) if field == "repository" else "0" * 40
    with pytest.raises(runner.RunnerError):
        runner._validate_frozen_backend_manifest(manifest, _native_scope())


def test_native_source_map_requires_all_five_guarded_dependencies():
    scope = _native_scope()
    source_map = runner._native_source_map(scope)
    assert len(source_map) == 5
    assert "v2/app/evidence/knowledge_core02_children/product_source_pins.json" in source_map
    incomplete = dict(scope)
    incomplete["source_sha256"] = dict(scope["source_sha256"])
    incomplete["source_sha256"].pop("v2/app/evidence/knowledge_core02_children/product_source_pins.json")
    with pytest.raises(runner.RunnerError) as error:
        runner._native_source_map(incomplete)
    assert error.value.code == "native_source_map"


def test_fixed_native_product_identity_manifest_is_the_only_json_source_exception():
    identity_path = "v2/app/evidence/knowledge_core02_children/product_source_pins.json"
    assert runner.relative_source_path(identity_path) == identity_path
    with pytest.raises(runner.RunnerError) as error:
        runner.relative_source_path("v2/app/evidence/knowledge_core02_children/other.json")
    assert error.value.code == "path_type"
    with pytest.raises(runner.RunnerError) as external_error:
        runner.relative_source_path("@v09/" + identity_path)
    assert external_error.value.code == "path_type"


def test_native_environment_uses_exact_owned_test_root_and_official_identity_key(tmp_path):
    run_id = "runner-selftest-" + "a" * 32
    evidence_root = tmp_path / run_id
    evidence_root.mkdir()
    test_root = evidence_root / "root"
    test_root.mkdir()
    test_marker = "b" * 32
    (test_root / ".zd-tg01-owned").write_text(test_marker, encoding="ascii")
    isolated_home = tmp_path / (run_id + "-home")
    isolated_home.mkdir()
    cross_parent = tmp_path / "cross-volume-parent"
    cross_parent.mkdir()
    (cross_parent / runner.NATIVE_PARENT_MARKER).write_text("c" * 32, encoding="ascii")
    base = {
        "ZD_FO_TEST_ROOT": str(test_root),
        "ZD_FO_EVIDENCE_ROOT": str(evidence_root),
        "ZD_FO_TEST_MARKER": test_marker,
        "ZD_TG01_HELPER_ROOT": str(PRODUCT_ROOT / "v2" / "app" / "evidence" / "knowledge_core02_children"),
        "ZD_PRODUCT_REPO": str(PRODUCT_ROOT),
        "USERPROFILE": str(isolated_home),
    }
    environment = runner._native_file_organization_environment(
        run_id, base, {"cross_parent": str(cross_parent)}, _native_scope(),
    )
    assert Path(environment["ZD_FO_NATIVE_ROOT"]).resolve() == test_root.resolve()
    assert (test_root / ".zd-tg01-owned").read_text(encoding="ascii") == test_marker
    assert (test_root / runner.NATIVE_ROOT_MARKER).read_text(encoding="ascii") == environment["ZD_FO_NATIVE_MARKER"]
    assert environment["ZD_TG01_PRODUCT_IDENTITY_JSON"] == json.dumps(
        runner.FROZEN_BACKEND_IDENTITY, sort_keys=True, separators=(",", ":")
    )
    assert "ZD_PRODUCT_IDENTITY_JSON" not in environment
    assert set(json.loads(environment["ZD_TG01_NATIVE_SOURCE_SHA256_JSON"])) == set(
        runner._native_source_map(_native_scope())
    )


def test_run_action_passes_approved_scope_to_real_child_environment_validation(
        tmp_path, monkeypatch):
    """Exercise run_action through the real validator, stopping before pytest launch."""
    import subprocess as subprocess_module
    from pathlib import Path

    catalog, _inventory = runner.load_manifests()
    scope_id = "file_organization_native_windows01"
    approved_scope = runner.select_scope(catalog, scope_id, "run")
    run_parent = runner.ROOT.parent / ".tg01-file-organization-runs"
    run_parent.mkdir(exist_ok=True)
    cross_parent = run_parent / ("runner-scope-selftest-" + uuid.uuid4().hex) / ".tg01-native-cross-volume-root"
    cross_parent.mkdir(parents=True)
    marker = uuid.uuid4().hex
    (cross_parent / runner.NATIVE_PARENT_MARKER).write_text(marker, encoding="ascii")

    preflight_scopes = []
    validated_scopes = []
    volume_queries = []
    def controlled_preflight(_identity, selected_scope):
        preflight_scopes.append(selected_scope)
        assert selected_scope == approved_scope
        return {"cross_parent": str(cross_parent), "selftest_environment_only": True}

    original_volume_info = runner._windows_volume_info
    def controlled_volume_info(path):
        resolved = Path(path).resolve()
        volume_queries.append(resolved)
        if resolved == cross_parent.resolve():
            return {"volume_root": "C:\\", "serial": "selftest-cross", "filesystem": "NTFS"}
        actual = original_volume_info(path)
        return {"volume_root": actual["volume_root"], "serial": actual["serial"],
                "filesystem": actual.get("filesystem", "NTFS")}

    original_validator = runner.validate_child_environment
    def observe_validator(env, info, temp, sid, action, test_environment=None, run_id=None, *, scope):
        validated_scopes.append(scope)
        assert scope == approved_scope
        return original_validator(env, info, temp, sid, action, test_environment, run_id, scope=scope)

    child_attempts = []
    original_run = subprocess_module.run
    class StopBeforePytestLaunch(RuntimeError):
        pass

    def stop_before_pytest(*args, **kwargs):
        command = args[0] if args else kwargs.get("args")
        if isinstance(command, (list, tuple)) and len(command) >= 3 and command[1:3] == ["-m", "pytest"]:
            child_attempts.append(command)
            raise StopBeforePytestLaunch("selftest stopped at the child-process boundary")
        return original_run(*args, **kwargs)

    monkeypatch.setattr(runner, "_native_preflight", controlled_preflight)
    monkeypatch.setattr(runner, "_windows_volume_info", controlled_volume_info)
    monkeypatch.setattr(runner, "validate_child_environment", observe_validator)
    monkeypatch.setattr(runner, "EVIDENCE", tmp_path / "runner-evidence")
    monkeypatch.setattr(subprocess_module, "run", stop_before_pytest)

    exit_code, summary = runner.run_action("run", scope_id)

    assert preflight_scopes == [approved_scope]
    assert validated_scopes == [approved_scope]
    assert len(volume_queries) == 2
    assert len(child_attempts) == 1
    assert exit_code == 2
    assert summary["status"] == "BLOCKED"
    assert summary["execution_status"] == "NOT_RUN"
    assert summary["failure_phase"] == "collection"
    assert summary["failure_reason"]["type"] == "StopBeforePytestLaunch"
    assert summary["command"].get("collect")
    assert "run" not in summary["command"]
    assert summary["collected_node_count"] == 0
