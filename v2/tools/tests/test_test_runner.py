"""Pure fail-closed policy tests; none starts pytest, Tk, Qt, or a child process."""
from __future__ import annotations

import json
import importlib.util
from pathlib import Path

import pytest

from v2.tools import test_runner as runner


def test_unknown_scope_and_arbitrary_cli_arguments_are_rejected():
    with pytest.raises(runner.RunnerError, match="exactly"):
        runner.parse_cli(["run", "v2_full", "--maxfail=1"])
    catalog = {"scopes": {"efficiency_smoke": {"execution": "approved"}}}
    with pytest.raises(runner.RunnerError, match="unknown scope"):
        runner.select_scope(catalog, "unreviewed", "run")


def test_static_only_scope_cannot_be_run():
    catalog = {"scopes": {"v2_full": {"execution": "static_only"}}}
    with pytest.raises(runner.RunnerError, match="inventory-only"):
        runner.select_scope(catalog, "v2_full", "run")


def test_named_scope_allowlist_keeps_all_static_ranges_closed():
    """Keep the explicit approved scope set and all static ranges closed."""
    approved = frozenset({"efficiency_smoke", "skill_core01", "skill_core02", "skill_visible_fix01",
                          "gui_closure01", "gui_closure02", "gui_closure03", "gui_closure04",
                          "function_closure01", "function_closure02", "function_closure03",
                          "function_closure04", "function_closure05", "product_realuse01",
                          "product_realuse02", "product_realuse02_fix01", "product_realuse03",
                          "product_realuse04", "product_realuse05", "product_realuse06",
                          "product_realuse07", "product_realuse08", "product_realuse09",
                          "product_realuse10", "product_realuse11", "product_realuse12",
                          "product_realuse13", "product_realuse14"})
    assert runner.RUN_SCOPES == approved
    assert runner.SCOPE_IDS == approved | frozenset({"v2_full", "knowledge", "app_security", "v1_safe", "v09_safe"})
    for scope in approved:
        assert runner.select_scope({"scopes": {scope: {"execution": "approved"}}}, scope, "run")["execution"] == "approved"
    for static_scope in ("v2_full", "knowledge", "app_security", "v1_safe", "v09_safe"):
        with pytest.raises(runner.RunnerError, match="inventory-only"):
            runner.select_scope({"scopes": {static_scope: {"execution": "static_only"}}}, static_scope, "run")


def test_skill_core01_is_the_only_newly_authorized_named_scope():
    approved = frozenset({
        "efficiency_smoke", "skill_core01", "skill_core02", "skill_visible_fix01",
        "gui_closure01", "gui_closure02", "gui_closure03", "gui_closure04",
        "function_closure01", "function_closure02", "function_closure03",
        "function_closure04", "function_closure05", "product_realuse01",
        "product_realuse02", "product_realuse02_fix01", "product_realuse03",
        "product_realuse04", "product_realuse05", "product_realuse06",
        "product_realuse07", "product_realuse08", "product_realuse09",
        "product_realuse10", "product_realuse11", "product_realuse12",
        "product_realuse13", "product_realuse14", "final_batch01",
    })
    static_only = frozenset({"v2_full", "knowledge", "app_security", "v1_safe", "v09_safe"})
    assert "skill_core01" in approved
    assert runner.RUN_SCOPES == approved
    assert runner.SCOPE_IDS == approved | static_only
    assert len(approved) == 29
    assert len(static_only) == 5
    catalog, inventory = runner.load_manifests()
    scope = runner.select_scope(catalog, "skill_core01", "run")
    assert scope["execution"] == "approved"
    assert scope["expected_node_count"] == len(inventory["scopes"]["skill_core01"]) == 20
    assert (
        "v2/tools/tests/test_test_runner.py::test_skill_core01_is_the_only_newly_authorized_named_scope"
        in inventory["scopes"]["skill_core01"]
    )
    for scope in approved:
        assert runner.select_scope({"scopes": {scope: {"execution": "approved"}}}, scope, "run")["execution"] == "approved"
    for scope in static_only:
        with pytest.raises(runner.RunnerError, match="inventory-only"):
            runner.select_scope({"scopes": {scope: {"execution": "static_only"}}}, scope, "run")


def test_skill_core02_is_explicitly_approved_without_widening_other_scopes(monkeypatch):
    catalog, inventory = runner.load_manifests()
    scope = runner.select_scope(catalog, "skill_core02", "run")
    assert scope["execution"] == "approved"
    assert scope["expected_node_count"] == len(inventory["scopes"]["skill_core02"]) == 21
    assert (
        "v2/tools/tests/test_test_runner.py::test_skill_core02_is_explicitly_approved_without_widening_other_scopes"
        in inventory["scopes"]["skill_core02"]
    )
    assert catalog["scopes"]["skill_core01"]["execution"] == "approved"
    assert catalog["scopes"]["skill_core01"]["expected_node_count"] == 20
    assert {name for name, item in catalog["scopes"].items()
            if item["execution"] == "approved"} == runner.RUN_SCOPES
    assert len(catalog["scopes"]) == 37
    approved = [item for item in catalog["scopes"].values() if item["execution"] == "approved"]
    static_only = [item for item in catalog["scopes"].values() if item["execution"] == "static_only"]
    assert len(approved) == 32 and sum(item["expected_node_count"] for item in approved) == 479
    assert len(static_only) == 5 and sum(item["expected_node_count"] for item in static_only) == 1002
    assert not {"v2_full", "knowledge", "app_security", "v1_safe", "v09_safe"} & runner.RUN_SCOPES
    for scope_id in ("v2_full", "knowledge", "app_security", "v1_safe", "v09_safe"):
        with pytest.raises(runner.RunnerError, match="inventory-only"):
            runner.select_scope(
                {"scopes": {scope_id: {"execution": "static_only"}}}, scope_id, "run",
            )
    with pytest.raises(runner.RunnerError, match="unknown scope"):
        runner.select_scope(catalog, "unapproved_scope", "run")

    guard_path = runner.repo_file(runner.SAFETY_PLUGIN)
    spec = importlib.util.spec_from_file_location("tg01_guard_identity_probe", guard_path)
    assert spec is not None and spec.loader is not None
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)
    product_pins_path = runner.repo_file(runner.NATIVE_PRODUCT_IDENTITY_REL_PATH)
    product_pins = json.loads(product_pins_path.read_text(encoding="utf-8"))["product"]
    manifest_identity = {
        "HEAD": product_pins["commit"],
        "tree": product_pins["tree"],
        "parent": product_pins["parent"],
        "app_tree": product_pins["app_tree"],
    }
    assert manifest_identity == runner.FROZEN_BACKEND_IDENTITY == guard.TG01_FROZEN_PRODUCT_IDENTITY
    monkeypatch.setenv("ZD_TG01_NATIVE_SOURCE_ROOT", str(runner.ROOT.resolve(strict=True)))
    monkeypatch.setenv(
        "ZD_TG01_NATIVE_SOURCE_SHA256_JSON",
        json.dumps(guard.TG01_FORMAL_SOURCE_HASHES, sort_keys=True),
    )
    monkeypatch.setenv(
        "ZD_TG01_PRODUCT_IDENTITY_JSON",
        json.dumps(runner.FROZEN_BACKEND_IDENTITY, sort_keys=True),
    )
    assert guard._tg01_source_map_ok() is True
    wrong_identity = dict(runner.FROZEN_BACKEND_IDENTITY, tree="0" * 40)
    monkeypatch.setenv("ZD_TG01_PRODUCT_IDENTITY_JSON", json.dumps(wrong_identity, sort_keys=True))
    assert guard._tg01_source_map_ok() is False


def test_forbidden_tk_base_and_parameterized_nodes_are_rejected():
    parameterized = next(
        signature for signature in runner.FORBIDDEN_V1
        if "test_navigation_footer_and_scrollable_content_stay_inside_work_area" in signature
    )
    single_nodes = sorted(runner.FORBIDDEN_V1 - {parameterized})
    blocked_nodes = single_nodes + [parameterized + f"[parameter-{index}]" for index in range(4)]
    assert len(blocked_nodes) == 7
    for node in blocked_nodes:
        with pytest.raises(runner.RunnerError, match="prohibited Tk"):
            runner.validate_node_set([node], [node], [node.split("::", 1)[0]])


def test_unapproved_file_is_rejected_even_if_node_is_in_expected_list():
    node = "tests/test_unreviewed.py::test_example"
    with pytest.raises(runner.RunnerError, match="outside the approved scope"):
        runner.validate_node_set([node], [node], ["tests/test_approved.py"])


def test_parameterized_inventory_count_and_duplicates_are_checked():
    approved = "v2/app/tests/test_sample.py::test_param[one]"
    changed = "v2/app/tests/test_sample.py::test_param[two]"
    with pytest.raises(runner.RunnerError, match="differ"):
        runner.validate_node_set([approved], [changed], ["v2/app/tests/test_sample.py"])
    with pytest.raises(runner.RunnerError, match="duplicate"):
        runner.validate_node_set([approved, approved], [approved], ["v2/app/tests/test_sample.py"])


def test_missing_or_tampered_manifest_is_rejected_before_use(tmp_path: Path):
    with pytest.raises(runner.RunnerError, match="missing"):
        runner.read_json(tmp_path / "missing.json", "0" * 64, 4096)
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps({"schema_version": 1}), encoding="utf-8")
    with pytest.raises(runner.RunnerError, match="hash mismatch"):
        runner.read_json(path, "0" * 64, 4096)
    oversized = b"x" * 17
    path.write_bytes(oversized)
    with pytest.raises(runner.RunnerError, match="size limit"):
        runner.read_json(path, runner.digest_bytes(oversized), 16)


def test_runner_blocks_forbidden_collected_node_before_pytest(tmp_path: Path, monkeypatch):
    filename = "tests/test_sb005e_navigation.py"
    node = filename + "::test_real_tk_navigation_returns_to_source_and_escape_keeps_parent_alive"
    scope = {"execution": "approved", "files": [filename]}
    catalog = {"scopes": {"efficiency_smoke": scope}}
    inventory = {"scopes": {"efficiency_smoke": [node]}}
    calls = []
    monkeypatch.setattr(runner, "load_manifests", lambda: (catalog, inventory))
    monkeypatch.setattr(runner, "EVIDENCE", tmp_path)
    monkeypatch.setattr(runner.subprocess, "run", lambda *args, **kwargs: calls.append(args))
    code, summary = runner.run_action("run", "efficiency_smoke")
    assert code == 2
    assert summary["status"] == "BLOCKED"
    assert summary["execution_status"] == "NOT_RUN"
    assert calls == []


def test_safety_plugin_digest_mismatch_is_rejected_without_execution(tmp_path: Path, monkeypatch):
    scope = {"root_kind": "repo", "source_sha256": {}}
    catalog = {"safety_plugin": {"sha256": "0" * 64}}
    with pytest.raises(runner.RunnerError, match="safety plugin"):
        runner.verify_sources(catalog, scope)

    catalog, _inventory = runner.load_manifests()
    contract_scope = catalog["scopes"]["file_organization_contract01"]
    dependencies = {
        "src/super_brain/__init__.py",
        "src/super_brain/authorization_lock.py",
        "src/super_brain/file_operations.py",
        "src/super_brain/models.py",
        "src/super_brain/storage.py",
    }
    pins = contract_scope["source_sha256"]
    assert dependencies <= pins.keys()
    for dependency in dependencies:
        assert runner.digest_file(runner.repo_file(dependency)) == pins[dependency]
    runner.verify_sources(catalog, contract_scope)

    drifted = tmp_path / "file_operations.py"
    drifted.write_bytes(runner.repo_file("src/super_brain/file_operations.py").read_bytes() + b"\n# drift\n")
    original_repo_file = runner.repo_file
    monkeypatch.setattr(
        runner, "repo_file",
        lambda relative: drifted if relative == "src/super_brain/file_operations.py" else original_repo_file(relative),
    )
    with pytest.raises(runner.RunnerError, match="source hash changed"):
        runner.verify_sources(catalog, contract_scope)

    monkeypatch.setattr(runner, "repo_file", original_repo_file)
    identity = {
        "branch": runner.FILE_ORGANIZATION_BRANCH,
        "app_tree": contract_scope["target_app_tree"],
        "app_worktree_clean": True,
        "app_delta_paths": [],
        "src_delta_paths": [],
        "src_worktree_clean": True,
    }
    runner.validate_product_target(identity, contract_scope, catalog)
    identity["src_delta_paths"] = ["src/super_brain/file_operations.py"]
    with pytest.raises(runner.RunnerError, match="V1 source dependencies"):
        runner.validate_product_target(identity, contract_scope, catalog)


def test_trusted_v09_script_hash_mismatch_is_rejected():
    guard_text = (
        'V09_CRASH_WORKER_SHA256 = "' + "a" * 64 + '"\n'
        'V09_NTFS_PROBE_SHA256 = "' + "b" * 64 + '"\n'
    )
    with pytest.raises(runner.RunnerError, match="hashes differ"):
        runner.validate_v09_trust({"crash_worker": "0" * 64, "ntfs_probe": "b" * 64}, guard_text)


def test_child_environment_rejects_qt_pytest_and_import_path_injection(tmp_path: Path):
    temp = tmp_path.resolve()
    info = {"pyside_site": str(tmp_path / "pyside"), "pytest_site": str(tmp_path / "pytest")}
    env = {
        "SYSTEMROOT": str(tmp_path), "WINDIR": str(tmp_path),
        "PATH": str(Path(runner.sys.executable).resolve().parent) + runner.os.pathsep + str(tmp_path / "System32"),
        "TEMP": str(temp), "TMP": str(temp),
        "PYTHONPATH": runner.os.pathsep.join(
            runner.reviewed_pythonpath(info, "file_organization_contract01")
        ),
        "PYTHONUTF8": "0", "PYTHONIOENCODING": "utf-8",
        "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "PYTEST_ADDOPTS": "", "PYTEST_PLUGINS": "",
    }
    runner.validate_child_environment(env, info, temp)
    shared_site = dict(info, pytest_site=info["pyside_site"])
    shared_env = dict(env, PYTHONPATH=runner.os.pathsep.join(
        runner.reviewed_pythonpath(shared_site, "file_organization_contract01")
    ))
    runner.validate_child_environment(shared_env, shared_site, temp)
    assert str(runner.ROOT / "src") in runner.reviewed_pythonpath(
        info, "file_organization_contract01"
    )
    assert str(runner.ROOT / "src") not in runner.reviewed_pythonpath(info, "efficiency_smoke")
    for key, value, expected in (
        ("QT_QPA_PLATFORM", "windows", "offscreen"),
        ("PYTEST_ADDOPTS", "-k unsafe", "ambient pytest"),
        ("PYTHONPATH", env["PYTHONPATH"] + runner.os.pathsep + "attacker", "exact reviewed path list"),
    ):
        bad = dict(env)
        bad[key] = value
        with pytest.raises(runner.RunnerError, match=expected):
            runner.validate_child_environment(bad, info, temp)


def test_failure_skip_counts_and_exit_code_are_preserved():
    result = runner.parse_result(
        "1 failed, 1 passed, 1 skipped, 1 error\n"
        "FAILED tests/test_x.py::test_broken - AssertionError\n"
        "SKIPPED [1] tests/test_x.py:12: dependency unavailable\n",
        1, 4,
    )
    assert result["status"] == "FAIL"
    assert result["exit_code"] == 1
    assert result["counts"] == {
        "passed": 1, "failed": 1, "skipped": 1, "error": 1, "xfailed": 0, "xpassed": 0,
    }
    assert result["failed_nodes"] == ["tests/test_x.py::test_broken - AssertionError"]
    assert result["skip_reasons"] == ["SKIPPED [1] tests/test_x.py:12: dependency unavailable"]


def test_collection_or_missing_dependency_never_becomes_pass():
    assert runner.parse_result("", 2, 2)["status"] == "BLOCKED"
    assert runner.collection_status(2) == "BLOCKED"
    assert runner.collection_status(0) == "COLLECTED"
    assert runner.parse_result("2 passed, 1 skipped", 0, 3)["status"] == "PASS"
    assert runner.parse_result("2 passed", 0, 3)["status"] == "BLOCKED"


def test_missing_dependency_is_a_preflight_block(monkeypatch):
    def missing(name: str):
        if name == "pytest":
            raise runner.importlib.metadata.PackageNotFoundError(name)
        return "6.8.3"

    monkeypatch.setattr(runner.importlib.metadata, "version", missing)
    with pytest.raises(runner.RunnerError, match="lacks pytest") as error:
        runner.runtime_info()
    assert error.value.code == "dependency_missing"
