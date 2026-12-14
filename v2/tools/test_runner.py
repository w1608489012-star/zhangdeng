"""Fail-closed named-scope pytest runner for the V2 repository.

Commands from repository root:
  python v2/tools/test_runner.py list
  python v2/tools/test_runner.py verify <named-scope>
  python v2/tools/test_runner.py run efficiency_smoke
  python v2/tools/test_runner.py run skill_core01
  python v2/tools/test_runner.py run skill_core02
  python v2/tools/test_runner.py run skill_visible_fix01
  python v2/tools/test_runner.py run gui_closure01
  python v2/tools/test_runner.py run gui_closure02
  python v2/tools/test_runner.py run gui_closure03
  python v2/tools/test_runner.py run gui_closure04
  python v2/tools/test_runner.py run function_closure01
  python v2/tools/test_runner.py verify function_closure02
  python v2/tools/test_runner.py run function_closure02
  python v2/tools/test_runner.py verify function_closure03
  python v2/tools/test_runner.py run function_closure03
  python v2/tools/test_runner.py verify function_closure04
  python v2/tools/test_runner.py run function_closure04
  python v2/tools/test_runner.py verify product_realuse01
  python v2/tools/test_runner.py run product_realuse01
  python v2/tools/test_runner.py verify product_realuse02
  python v2/tools/test_runner.py run product_realuse02
  python v2/tools/test_runner.py verify product_realuse02_fix01
  python v2/tools/test_runner.py run product_realuse02_fix01
  python v2/tools/test_runner.py verify product_realuse03
  python v2/tools/test_runner.py run product_realuse03
  python v2/tools/test_runner.py verify product_realuse04
  python v2/tools/test_runner.py run product_realuse04
  python v2/tools/test_runner.py verify product_realuse05
  python v2/tools/test_runner.py run product_realuse05
  python v2/tools/test_runner.py verify product_realuse07
  python v2/tools/test_runner.py run product_realuse07
  python v2/tools/test_runner.py verify product_realuse08
  python v2/tools/test_runner.py run product_realuse08
  python v2/tools/test_runner.py verify product_realuse09
  python v2/tools/test_runner.py run product_realuse09
  python v2/tools/test_runner.py verify product_realuse10
  python v2/tools/test_runner.py run product_realuse10
  python v2/tools/test_runner.py verify product_realuse11
  python v2/tools/test_runner.py run product_realuse11
  python v2/tools/test_runner.py verify product_realuse12
  python v2/tools/test_runner.py run product_realuse12
  python v2/tools/test_runner.py verify product_realuse14
  python v2/tools/test_runner.py run product_realuse14
  python v2/tools/test_runner.py verify final_batch01
  python v2/tools/test_runner.py run final_batch01
  python v2/tools/test_runner.py verify product_realuse11
  python v2/tools/test_runner.py run product_realuse11
  python v2/tools/test_runner.py verify product_realuse12
  python v2/tools/test_runner.py run product_realuse12

Caller-supplied pytest options, paths and shell commands are never accepted.
"""
from __future__ import annotations

import ast
from collections import Counter
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile
import time
import uuid
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "v2" / "tools"
EVIDENCE = TOOLS / "evidence"
CATALOG_PATH = TOOLS / "test_scopes.json"
INVENTORY_PATH = TOOLS / "approved_nodes.json"
PYTEST_CONFIG = TOOLS / "pytest-locked.ini"
SAFETY_PLUGIN = "v2/app/evidence/knowledge_core02_test_safety.py"
EXPECTED_CATALOG_SHA256 = "c1f894ecbd82c6afdbd29db5b06debe207c165fb88c4245a5522f650d2134246"
BASELINE_SHA = "50e7e2c20c3f007ee7e25c2bc4f930eda3fcdfe4"
SCOPE_IDS = frozenset({"efficiency_smoke", "v2_full", "knowledge", "app_security", "v1_safe", "v09_safe", "skill_core01", "skill_core02", "skill_visible_fix01", "gui_closure01", "gui_closure02", "gui_closure03", "gui_closure04", "function_closure01", "function_closure02", "function_closure03", "function_closure04", "function_closure05", "product_realuse01", "product_realuse02", "product_realuse02_fix01", "product_realuse03", "product_realuse04", "product_realuse05", "product_realuse06", "product_realuse07", "product_realuse08", "product_realuse09", "product_realuse10", "product_realuse11", "product_realuse12", "product_realuse13", "product_realuse14", "final_batch01", "file_organization_contract01", "file_organization_native_windows01"})
RUN_SCOPES = frozenset({"efficiency_smoke", "skill_core01", "skill_core02", "skill_visible_fix01", "gui_closure01", "gui_closure02", "gui_closure03", "gui_closure04", "function_closure01", "function_closure02", "function_closure03", "function_closure04", "function_closure05", "product_realuse01", "product_realuse02", "product_realuse02_fix01", "product_realuse03", "product_realuse04", "product_realuse05", "product_realuse06", "product_realuse07", "product_realuse08", "product_realuse09", "product_realuse10", "product_realuse11", "product_realuse12", "product_realuse13", "product_realuse14", "final_batch01", "file_organization_contract01", "file_organization_native_windows01"})
FORBIDDEN_V1 = frozenset({
    "tests/test_sb005e_navigation.py::test_real_tk_navigation_returns_to_source_and_escape_keeps_parent_alive",
    "tests/test_sb005e_navigation.py::test_navigation_layout_adapts_and_keeps_full_selected_name_and_status",
    "tests/test_sb005e_navigation.py::test_navigation_footer_and_scrollable_content_stay_inside_work_area",
    "tests/test_sb005e_navigation.py::test_navigation_native_window_and_footer_fit_reported_work_area",
})


class RunnerError(RuntimeError):
    def __init__(self, code: str, message: str, phase: str = "preflight"):
        super().__init__(message)
        self.code = code
        self.phase = phase


def digest_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def digest_file(path: Path) -> str | None:
    try:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        return digest.hexdigest()
    except OSError:
        return None


def canonical_runner_hash(path: Path | None = None) -> str:
    try:
        text = (path or Path(__file__)).read_text(encoding="utf-8")
    except OSError:
        raise RunnerError("runner_missing", "runner source is unavailable") from None
    normalized, count = re.subn(
        r'(?m)^EXPECTED_CATALOG_SHA256 = "[0-9a-fA-F_]+"$',
        'EXPECTED_CATALOG_SHA256 = "__CATALOG_SHA256__"', text, count=1,
    )
    if count != 1:
        raise RunnerError("runner_anchor", "runner integrity anchor is missing")
    return digest_bytes(normalized.encode("utf-8"))


def read_json(path: Path, expected_hash: str, max_bytes: int) -> dict[str, Any]:
    try:
        if path.stat().st_size > max_bytes:
            raise RunnerError("manifest_size", f"manifest is outside its size limit: {path.name}")
        with path.open("rb") as stream:
            raw = stream.read(max_bytes + 1)
    except OSError:
        raise RunnerError("manifest_missing", f"required manifest is missing: {path.name}") from None
    if not raw or len(raw) > max_bytes:
        raise RunnerError("manifest_size", f"manifest is outside its size limit: {path.name}")
    if digest_bytes(raw) != expected_hash:
        raise RunnerError("manifest_hash", f"manifest hash mismatch: {path.name}")
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError):
        raise RunnerError("manifest_format", f"manifest is not valid UTF-8 JSON: {path.name}") from None
    if not isinstance(data, dict):
        raise RunnerError("manifest_format", f"manifest root is not an object: {path.name}")
    return data


def relative_py_path(value: object) -> str:
    if not isinstance(value, str) or not value or len(value) > 260:
        raise RunnerError("path_invalid", "manifest has an invalid path")
    value = value.replace("\\", "/")
    path = PurePosixPath(value)
    if path.is_absolute() or ":" in path.parts[0] or any(p in {"", ".", ".."} for p in path.parts):
        raise RunnerError("path_escape", "absolute and traversing paths are rejected")
    if not value.endswith(".py"):
        raise RunnerError("path_type", "only reviewed Python files are permitted")
    return value


def relative_source_path(value: object) -> str:
    """Validate a reviewed source asset without widening pytest node paths."""
    if not isinstance(value, str) or not value or len(value) > 260:
        raise RunnerError("path_invalid", "manifest has an invalid source path")
    prefix = "@v09/" if value.startswith("@v09/") else ""
    if prefix:
        value = value[len(prefix):]
    value = value.replace("\\", "/")
    path = PurePosixPath(value)
    if path.is_absolute() or ":" in path.parts[0] or any(p in {"", ".", ".."} for p in path.parts):
        raise RunnerError("path_escape", "absolute and traversing source paths are rejected")
    if path.suffix.lower() not in {".py", ".qml", ".js"}:
        raise RunnerError("path_type", "only reviewed Python or QML source files are permitted")
    return prefix + value


def node_file(node_id: str) -> str:
    if not isinstance(node_id, str) or len(node_id) > 700 or "\x00" in node_id:
        raise RunnerError("node_invalid", "collected node is malformed")
    if node_id.startswith("-") or "::" not in node_id:
        raise RunnerError("node_invalid", "only pytest node IDs are permitted")
    filename, selector = node_id.split("::", 1)
    filename = relative_py_path(filename)
    if not selector or selector.startswith("-") or any(c in selector for c in "\r\n"):
        raise RunnerError("node_invalid", "pytest node selector is malformed")
    return filename


def is_forbidden_v1_node(node_id: str) -> bool:
    return node_id.split("[", 1)[0] in FORBIDDEN_V1


def validate_node_set(actual: list[str], expected: list[str], files: list[str],
                      forbidden: frozenset[str] = frozenset()) -> None:
    if not isinstance(actual, list) or not isinstance(expected, list):
        raise RunnerError("node_type", "node inventory must be a list")
    if len(actual) != len(set(actual)) or len(expected) != len(set(expected)):
        raise RunnerError("node_duplicate", "duplicate node ID was found")
    approved = {relative_py_path(p) for p in files}
    for node in actual:
        path = node_file(node)
        if path not in approved:
            raise RunnerError("unapproved_file", "node came from a file outside the approved scope")
        if node.split("[", 1)[0] in forbidden or is_forbidden_v1_node(node):
            raise RunnerError("forbidden_node", "a prohibited Tk node was selected")
    if Counter(actual) != Counter(expected):
        raise RunnerError("node_mismatch", "collected nodes differ from the exact approved inventory")


def parse_cli(args: list[str]) -> tuple[str, str | None]:
    if args == ["list"]:
        return "list", None
    if len(args) == 2 and args[0] in {"verify", "run"}:
        return args[0], args[1]
    raise RunnerError("cli_rejected", "use exactly: list, verify <named-scope>, or run <named-scope>")


def select_scope(catalog: dict[str, Any], name: str, action: str) -> dict[str, Any]:
    scopes = catalog.get("scopes")
    if not isinstance(scopes, dict) or name not in scopes:
        raise RunnerError("scope_unknown", "unknown scope; no test command was started")
    scope = scopes[name]
    if action == "run" and (name not in RUN_SCOPES or scope.get("execution") != "approved"):
        raise RunnerError("scope_static_only", "this scope is inventory-only and cannot be executed")
    return scope


def validate_catalog(catalog: dict[str, Any], inventory: dict[str, Any]) -> None:
    if catalog.get("schema_version") != 1 or catalog.get("baseline_sha") != BASELINE_SHA:
        raise RunnerError("baseline_mismatch", "catalog does not match the reviewed baseline")
    scopes, inventories = catalog.get("scopes"), inventory.get("scopes")
    if not isinstance(scopes, dict) or set(scopes) != SCOPE_IDS:
        raise RunnerError("scope_catalog", "scope catalog has missing or unknown scopes")
    if not isinstance(inventories, dict) or set(inventories) != SCOPE_IDS:
        raise RunnerError("node_catalog", "node inventory has missing or unknown scopes")
    if catalog.get("forbidden_v1_node_count") != 7:
        raise RunnerError("tk_manifest", "the V1 Tk exclusion count changed")
    if set(catalog.get("forbidden_v1_signatures", [])) != FORBIDDEN_V1:
        raise RunnerError("tk_manifest", "the V1 Tk exclusion signatures changed")
    for name, scope in scopes.items():
        nodes = inventories[name]
        if not isinstance(scope, dict) or not isinstance(nodes, list) or not nodes:
            raise RunnerError("scope_format", f"invalid scope definition: {name}")
        if len(nodes) != len(set(nodes)) or scope.get("expected_node_count") != len(nodes):
            raise RunnerError("node_count", f"duplicate or incorrect node count: {name}")
        actual_files = sorted({node_file(node) for node in nodes})
        files = scope.get("files")
        if not isinstance(files, list) or len(files) != len(set(files)):
            raise RunnerError("file_list", f"approved files are malformed: {name}")
        if actual_files != sorted(relative_py_path(p) for p in files):
            raise RunnerError("file_list", f"approved node/file sets differ: {name}")
        if scope.get("execution") not in {"approved", "static_only"}:
            raise RunnerError("scope_mode", f"invalid scope mode: {name}")
        if (name in RUN_SCOPES) != (scope["execution"] == "approved"):
            raise RunnerError("scope_mode", f"unexpected execution permission: {name}")
        if name == "v1_safe" and any(is_forbidden_v1_node(n) for n in nodes):
            raise RunnerError("forbidden_node", "V1 approved inventory includes a Tk node")
        if scope.get("root_kind") != ("v09" if name == "v09_safe" else "repo"):
            raise RunnerError("scope_root", f"scope source root differs from policy: {name}")
        hashes = scope.get("source_sha256")
        if not isinstance(hashes, dict) or not hashes:
            raise RunnerError("source_list", f"reviewed source hash list is missing: {name}")
        if any(not isinstance(k, str) or not isinstance(v, str) or not re.fullmatch(r"[0-9a-f]{64}", v)
               for k, v in hashes.items()):
            raise RunnerError("source_list", f"source hash entry is malformed: {name}")
        for source_path in hashes:
            relative_source_path(source_path)


def repo_file(path_text: str) -> Path:
    rel = relative_source_path(path_text)
    root = ROOT.resolve(strict=True)
    path = (root / Path(*PurePosixPath(rel).parts)).resolve(strict=True)
    if not path.is_file() or not path.is_relative_to(root):
        raise RunnerError("source_path", f"reviewed source path escaped: {rel}")
    return path


def pinned_v09_root(guard_path: Path) -> Path:
    try:
        module = ast.parse(guard_path.read_text(encoding="utf-8"), filename=guard_path.name)
    except (OSError, SyntaxError, UnicodeError):
        raise RunnerError("v09_guard", "the existing safety guard cannot be parsed") from None
    for item in module.body:
        if isinstance(item, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "V09_ROOT" for t in item.targets):
            value = item.value
            if (isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == "Path"
                    and len(value.args) == 1 and isinstance(value.args[0], ast.Constant)
                    and isinstance(value.args[0].value, str)):
                path = Path(value.args[0].value)
                if path.is_absolute():
                    return path.resolve(strict=False)
    raise RunnerError("v09_guard", "historical V09 root is not a pinned absolute literal")


def extract_guard_hash(source: str, name: str) -> str:
    match = re.search(rf'(?m)^{re.escape(name)} = "([0-9a-f]{{64}})"$', source)
    if not match:
        raise RunnerError("v09_hash", f"trusted V09 hash is missing: {name}")
    return match.group(1)


def validate_v09_trust(expected: object, guard_text: str) -> None:
    """Require manifest trust pins to match the existing safety guard exactly."""
    crash_hash = extract_guard_hash(guard_text, "V09_CRASH_WORKER_SHA256")
    probe_hash = extract_guard_hash(guard_text, "V09_NTFS_PROBE_SHA256")
    if expected != {"crash_worker": crash_hash, "ntfs_probe": probe_hash}:
        raise RunnerError("v09_hash", "V09 script hashes differ from the pinned safety guard")


def verify_sources(catalog: dict[str, Any], scope: dict[str, Any]) -> dict[str, str]:
    guard = repo_file(SAFETY_PLUGIN)
    if digest_file(guard) != catalog.get("safety_plugin", {}).get("sha256"):
        raise RunnerError("safety_plugin_hash", "existing safety plugin is missing or changed")
    v09 = pinned_v09_root(guard) if scope["root_kind"] == "v09" else None
    if v09 is not None:
        try:
            guard_text = guard.read_text(encoding="utf-8")
        except OSError:
            raise RunnerError("v09_guard", "existing V09 guard cannot be read") from None
        validate_v09_trust(scope.get("trusted_script_sha256", {}), guard_text)
        probe_hash = scope["trusted_script_sha256"]["ntfs_probe"]
        try:
            probe = (v09 / "tools" / "windows_ntfs_probe_v05.py").resolve(strict=True)
        except OSError:
            raise RunnerError("v09_probe_missing", "pinned V09 NTFS probe is unavailable") from None
        if not probe.is_relative_to(v09) or digest_file(probe) != probe_hash:
            raise RunnerError("v09_probe_hash", "V09 NTFS probe path or hash changed")
    actual: dict[str, str] = {}
    for key, expected_hash in scope["source_sha256"].items():
        if key.startswith("@v09/"):
            if v09 is None:
                raise RunnerError("source_root", "external source appeared in a non-V09 scope")
            rel = relative_py_path(key[len("@v09/"):])
            path = (v09 / Path(*PurePosixPath(rel).parts)).resolve(strict=True)
            if not path.is_file() or not path.is_relative_to(v09):
                raise RunnerError("v09_path", "a V09 file escaped its pinned source root")
        else:
            if v09 is not None:
                raise RunnerError("source_root", "V09 scope contains repository-relative files")
            path = repo_file(key)
        # The runner is also referenced by approved scopes. Its per-scope
        # identity uses the canonical form that omits only the catalog hash
        # anchor; this avoids a circular hash while the independent exact
        # source check still runs before test collection.
        digest = canonical_runner_hash(path) if key == "v2/tools/test_runner.py" else digest_file(path)
        if digest != expected_hash:
            raise RunnerError("source_hash", f"reviewed source hash changed: {key}")
        actual[key] = digest
    return actual


def runtime_info() -> dict[str, str]:
    if not sys.version.split()[0].startswith("3.12."):
        raise RunnerError("python_version", "reviewed runner requires Python 3.12")
    try:
        pytest_version = importlib.metadata.version("pytest")
        pyside_version = importlib.metadata.version("PySide6")
    except importlib.metadata.PackageNotFoundError:
        raise RunnerError("dependency_missing", "existing environment lacks pytest or PySide6") from None
    if pytest_version != "7.4.4" or pyside_version != "6.8.3":
        raise RunnerError("dependency_version", "expected pytest 7.4.4 and PySide6 6.8.3")
    pytest_spec, pyside_spec = importlib.util.find_spec("pytest"), importlib.util.find_spec("PySide6")
    if not pytest_spec or not pytest_spec.origin or not pyside_spec or not pyside_spec.origin:
        raise RunnerError("dependency_path", "pytest or PySide6 import path is not verifiable")
    pytest_site = str(Path(pytest_spec.origin).resolve().parent.parent)
    pyside_site = str(Path(pyside_spec.origin).resolve().parent.parent)
    if not (Path(pyside_site) / "PySide6").is_dir():
        raise RunnerError("dependency_path", "PySide6 is not resolved from a site-packages directory")
    return {"python": sys.version.split()[0], "pytest": pytest_version, "pyside6": pyside_version,
            "pytest_site": pytest_site, "pyside_site": pyside_site}


FILE_ORGANIZATION_SCOPES = frozenset({
    "file_organization_contract01", "file_organization_native_windows01",
})


def reviewed_pythonpath(info: dict[str, str], scope_id: str) -> list[str]:
    pythonpath = []
    paths = [info["pyside_site"], info["pytest_site"], str(ROOT),
             str(ROOT / "v2" / "app" / "evidence"), str(TOOLS)]
    if scope_id in FILE_ORGANIZATION_SCOPES:
        paths.append(str(ROOT / "v2" / "app"))
    for item in paths:
        if os.path.normcase(os.path.abspath(item)) not in {os.path.normcase(os.path.abspath(x)) for x in pythonpath}:
            pythonpath.append(item)
    return pythonpath


def _assert_no_reparse_chain(path: Path) -> None:
    current = path.absolute()
    while True:
        try:
            info = current.lstat()
        except OSError:
            raise RunnerError("synthetic_root", "a synthetic test path component is unavailable") from None
        if current.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
            raise RunnerError("synthetic_root", "a synthetic test path contains a reparse point")
        if current.parent == current:
            return
        current = current.parent


def _file_organization_test_environment(run_id: str) -> dict[str, str]:
    base = ROOT.parent / ".tg01-file-organization-runs"
    repo = ROOT.resolve(strict=True)
    user_root = Path.home().resolve(strict=True)
    if base.resolve(strict=False).is_relative_to(repo) or base.resolve(strict=False).is_relative_to(user_root):
        raise RunnerError("synthetic_root", "synthetic test data would overlap the product repository or user profile")
    _assert_no_reparse_chain(ROOT.parent)
    try:
        base.mkdir(exist_ok=True)
    except OSError:
        raise RunnerError("synthetic_root", "cannot create the dedicated synthetic test root") from None
    _assert_no_reparse_chain(base)
    evidence_root = base / run_id
    root = evidence_root / "root"
    isolated_home = base / f"{run_id}-home"
    marker_value = uuid.uuid4().hex
    try:
        evidence_root.mkdir()
        root.mkdir()
        isolated_home.mkdir()
        (root / ".zd-tg01-owned").write_text(marker_value, encoding="ascii")
    except OSError:
        raise RunnerError("synthetic_root", "cannot initialize the unique synthetic test root") from None
    _assert_no_reparse_chain(evidence_root)
    _assert_no_reparse_chain(root)
    helper_root = ROOT / "v2" / "app" / "evidence" / "knowledge_core02_children"
    if not (helper_root / "file_org_latch_child.py").is_file():
        raise RunnerError("synthetic_helper", "the fixed latch helper is unavailable")
    return {
        "ZD_FO_TEST_ROOT": str(root),
        "ZD_FO_EVIDENCE_ROOT": str(evidence_root),
        "ZD_FO_TEST_MARKER": marker_value,
        "ZD_TG01_HELPER_ROOT": str(helper_root),
        "ZD_PRODUCT_REPO": str(repo),
        "USERPROFILE": str(isolated_home),
    }


def child_environment(info: dict[str, str], temp: Path, scope_id: str, action: str,
                      test_environment: dict[str, str] | None = None) -> dict[str, str]:
    system_root = os.environ.get("SYSTEMROOT") or os.environ.get("WINDIR")
    if not system_root:
        raise RunnerError("environment", "Windows runtime variables are unavailable")
    pythonpath = reviewed_pythonpath(info, scope_id)
    env = {
        "SYSTEMROOT": system_root, "WINDIR": os.environ.get("WINDIR", system_root),
        "PATH": os.pathsep.join([str(Path(sys.executable).resolve().parent), str(Path(system_root) / "System32")]),
        "TEMP": str(temp), "TMP": str(temp), "PYTHONPATH": os.pathsep.join(pythonpath),
        "PYTHONUTF8": "0", "PYTHONIOENCODING": "utf-8",
        "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "PYTEST_ADDOPTS": "", "PYTEST_PLUGINS": "",
    }
    if scope_id == "file_organization_contract01" and action == "run":
        if not test_environment:
            raise RunnerError("synthetic_root", "the portable file-organization scope requires a dedicated synthetic root")
        env.update(test_environment)
    elif test_environment:
        raise RunnerError("environment_scope", "synthetic file-organization variables are not allowed for this scope")
    return env


def validate_child_environment(env: dict[str, str], info: dict[str, str], temp: Path,
                               scope_id: str, action: str, test_environment: dict[str, str] | None = None,
                               run_id: str | None = None) -> None:
    """Reject ambient pytest/Qt configuration and any environment drift before collection."""
    required_keys = {
        "SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP", "PYTHONPATH",
        "PYTHONUTF8", "PYTHONIOENCODING", "QT_QPA_PLATFORM", "QT_QUICK_BACKEND",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD", "PYTEST_ADDOPTS", "PYTEST_PLUGINS",
    }
    extra_keys = ({"ZD_FO_TEST_ROOT", "ZD_FO_EVIDENCE_ROOT", "ZD_FO_TEST_MARKER",
                   "ZD_TG01_HELPER_ROOT", "ZD_PRODUCT_REPO", "USERPROFILE"}
                  if scope_id == "file_organization_contract01" and action == "run" else set())
    if set(env) != required_keys | extra_keys:
        raise RunnerError("environment_keys", "child environment is not the exact reviewed allowlist")
    if env["QT_QPA_PLATFORM"] != "offscreen" or env["QT_QUICK_BACKEND"] != "software":
        raise RunnerError("environment_qt", "only the reviewed offscreen test environment is permitted")
    if env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] != "1" or env["PYTEST_ADDOPTS"] or env["PYTEST_PLUGINS"]:
        raise RunnerError("environment_pytest", "ambient pytest plugins and options must be disabled")
    if env["PYTHONUTF8"] != "0" or env["PYTHONIOENCODING"] != "utf-8":
        raise RunnerError("environment_encoding", "child encoding differs from the reviewed environment")
    if Path(env["TEMP"]).resolve() != temp.resolve() or Path(env["TMP"]).resolve() != temp.resolve():
        raise RunnerError("environment_temp", "test temporary paths are not isolated")
    pythonpath = env["PYTHONPATH"].split(os.pathsep)
    expected_pythonpath = reviewed_pythonpath(info, scope_id)
    if len(pythonpath) != len(expected_pythonpath) or any(
            Path(actual).resolve() != Path(expected).resolve()
            for actual, expected in zip(pythonpath, expected_pythonpath)):
        raise RunnerError("environment_pythonpath", "child PYTHONPATH differs from the exact reviewed path list")
    expected_path = os.pathsep.join([
        str(Path(sys.executable).resolve().parent),
        str(Path(env["SYSTEMROOT"]) / "System32"),
    ])
    if os.path.normcase(env["PATH"]) != os.path.normcase(expected_path):
        raise RunnerError("environment_path", "child PATH differs from the reviewed minimal path")
    if scope_id == "file_organization_contract01" and action == "run":
        if not test_environment or any(env.get(key) != value for key, value in test_environment.items()):
            raise RunnerError("synthetic_root", "the portable file-organization environment differs from its reviewed values")
        if env["ZD_PRODUCT_REPO"] != str(ROOT.resolve(strict=True)):
            raise RunnerError("synthetic_root", "the candidate product repository identity differs")
        evidence_root = Path(env["ZD_FO_EVIDENCE_ROOT"]).resolve(strict=True)
        test_root = Path(env["ZD_FO_TEST_ROOT"]).resolve(strict=True)
        helper_root = Path(env["ZD_TG01_HELPER_ROOT"]).resolve(strict=True)
        isolated_home = evidence_root.parent / f"{run_id}-home"
        if (test_root.parent != evidence_root or evidence_root.name != run_id
                or evidence_root.parent != (ROOT.parent / ".tg01-file-organization-runs").resolve(strict=True)
                or Path(env["USERPROFILE"]).resolve(strict=True) != isolated_home.resolve(strict=True)
                or isolated_home.parent != evidence_root.parent
                or helper_root != (ROOT / "v2" / "app" / "evidence" / "knowledge_core02_children").resolve(strict=True)
                or not re.fullmatch(r"[0-9a-f]{32}", env["ZD_FO_TEST_MARKER"])):
            raise RunnerError("synthetic_root", "the portable file-organization root or helper escaped its fixed boundary")
        marker = test_root / ".zd-tg01-owned"
        if (not marker.is_file() or marker.is_symlink()
                or marker.read_text(encoding="ascii") != env["ZD_FO_TEST_MARKER"]):
            raise RunnerError("synthetic_root", "the portable synthetic root marker does not match")
        if evidence_root.is_relative_to(ROOT.resolve(strict=True)) or evidence_root.is_relative_to(Path.home().resolve(strict=True)):
            raise RunnerError("synthetic_root", "the portable synthetic root intersects protected data")
        _assert_no_reparse_chain(evidence_root)
        _assert_no_reparse_chain(test_root)


def pytest_command(nodes: list[str], collect: bool) -> list[str]:
    args = [str(Path(sys.executable).resolve()), "-m", "pytest",
            "-p", "knowledge_core02_test_safety", "-p", "no:cacheprovider",
            "-c", str(PYTEST_CONFIG), "--rootdir", str(ROOT)]
    args.extend(["--collect-only", "-q"] if collect else ["-q", "-ra"])
    args.extend(nodes)
    return args


def parse_nodes(output: str) -> list[str]:
    return [line.strip().replace("\\", "/") for line in output.splitlines()
            if "::" in line.strip() and not line.strip().startswith(("=", "<"))
            and " collected in " not in line]


def _count(output: str, label: str) -> int:
    suffix = "(?:s)?" if label in {"error", "skip", "xpass"} else ""
    match = re.search(rf"\b(\d+)\s+{re.escape(label)}{suffix}\b", output)
    return int(match.group(1)) if match else 0


def parse_result(output: str, exit_code: int, collected: int) -> dict[str, Any]:
    counts = {name: _count(output, name) for name in ("passed", "failed", "skipped", "error", "xfailed", "xpassed")}
    accounted = sum(counts.values())
    if exit_code == 0 and accounted == collected and counts["failed"] == counts["error"] == 0:
        status = "PASS"
    elif exit_code == 1 and (counts["failed"] or counts["error"]):
        status = "FAIL"
    else:
        status = "BLOCKED"
    return {
        "status": status, "counts": counts, "accounted": accounted,
        "failed_nodes": re.findall(r"(?m)^FAILED\s+([^\r\n]+)", output),
        "skip_reasons": re.findall(r"(?m)^SKIPPED\s+\[[^\r\n]+", output),
        "exit_code": exit_code,
    }


def collection_status(exit_code: int) -> str:
    return "COLLECTED" if exit_code == 0 else "BLOCKED"


def sanitize(text: str, extra: list[tuple[str, str]] | None = None) -> str:
    values = list(extra or [])
    values += [(str(ROOT), "<REPO_ROOT>"), (str(Path(sys.prefix)), "<PYTHON_ENV>")]
    for raw, replacement in sorted(values, key=lambda v: len(v[0]), reverse=True):
        if raw:
            text = text.replace(raw, replacement).replace(raw.replace("\\", "/"), replacement)
    return re.sub(r"(?i)\b[A-Z]:\\[^\r\n\t ]+", "<WINDOWS_PATH>", text)


def _relative(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return "<external>"


def _write_log(run_id: str, phase: str, data: str, extra=None) -> str:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    path = EVIDENCE / f"ee01-{run_id}-{phase}.log"
    safe = sanitize(data, extra)
    if len(safe.encode("utf-8")) > 2_000_000:
        safe = safe.encode("utf-8")[:2_000_000].decode("utf-8", errors="replace") + "\n<LOG_TRUNCATED>\n"
    path.write_text(safe, encoding="utf-8")
    return _relative(path)


def _write_summary(summary: dict[str, Any], run_id: str) -> str:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    path = EVIDENCE / f"ee01-{run_id}-summary.json"
    path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return _relative(path)


def load_manifests() -> tuple[dict[str, Any], dict[str, Any]]:
    catalog = read_json(CATALOG_PATH, EXPECTED_CATALOG_SHA256, 2_000_000)
    inventory_hash = catalog.get("approved_nodes_sha256")
    if not isinstance(inventory_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", inventory_hash):
        raise RunnerError("node_hash", "approved node inventory hash is missing")
    inventory = read_json(INVENTORY_PATH, inventory_hash, 3_000_000)
    validate_catalog(catalog, inventory)
    if canonical_runner_hash() != catalog.get("runner_sha256_canonical"):
        raise RunnerError("runner_hash", "runner source differs from reviewed source")
    if digest_file(PYTEST_CONFIG) != catalog.get("pytest_config_sha256"):
        raise RunnerError("pytest_config_hash", "locked pytest config is missing or changed")
    return catalog, inventory


def _command_record(nodes: list[str], collect: bool) -> list[str]:
    phase = ["--collect-only", "-q"] if collect else ["-q", "-ra"]
    return ["<ISOLATED_PYTHON>", "-m", "pytest", "-p", "knowledge_core02_test_safety",
            "-p", "no:cacheprovider", "-c", "v2/tools/pytest-locked.ini",
            "--rootdir", "."] + phase + nodes


def _source_record(scope: dict[str, Any], hashes: dict[str, str]) -> dict[str, Any]:
    guard = repo_file(SAFETY_PLUGIN)
    return {"scope_root": scope["root_kind"], "source_hashes": hashes,
            "safety_plugin_sha256": digest_file(guard), "runner_sha256_canonical": canonical_runner_hash()}


def run_action(action: str, scope_id: str) -> tuple[int, dict[str, Any]]:
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    summary: dict[str, Any] = {
        "schema_version": 1, "run_id_utc": run_id, "baseline_sha": BASELINE_SHA,
        "native_git_checkout": "BLOCKED: exported source directory has no .git metadata"
            if not (ROOT / ".git").exists() else "PRESENT_NOT_VERIFIED",
        "action": action, "scope": scope_id, "status": "BLOCKED",
        "execution_status": "NOT_RUN", "failure_phase": "preflight", "counts": {},
        "collected_node_count": 0, "durations_seconds": {}, "exit_code": 2,
        "skip_reasons": [], "failure_nodes": [], "command": {}, "source": {}, "evidence_files": {},
    }
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    try:
        catalog, inventory = load_manifests()
        scope = select_scope(catalog, scope_id, action)
        expected = inventory["scopes"][scope_id]
        validate_node_set(expected, expected, scope["files"], frozenset(scope.get("forbidden_signatures", [])))
        hashes = verify_sources(catalog, scope)
        summary["source"] = _source_record(scope, hashes)
        if action == "verify" and scope["execution"] == "static_only":
            summary.update({"status": "STATIC_VERIFIED", "failure_phase": None,
                            "expected_node_count": len(expected), "exit_code": 0})
            summary["evidence_files"]["summary"] = _write_summary(summary, run_id)
            return 0, summary
        runtime = runtime_info()
        summary["runtime"] = {"python": runtime["python"], "pytest": runtime["pytest"],
                              "pyside6": runtime["pyside6"], "qt": "offscreen",
                              "autoload_plugins": "disabled"}
        with tempfile.TemporaryDirectory(prefix="ee01-tests-") as temp_name:
            temp = Path(temp_name).resolve(strict=True)
            test_environment = (_file_organization_test_environment(run_id)
                                if action == "run" and scope_id == "file_organization_contract01" else None)
            env = child_environment(runtime, temp, scope_id, action, test_environment)
            validate_child_environment(env, runtime, temp, scope_id, action, test_environment, run_id)
            summary["command"]["collect"] = _command_record(expected, True)
            summary["failure_phase"] = "collection"
            start = time.monotonic()
            try:
                collected = subprocess.run(pytest_command(expected, True), cwd=str(ROOT), env=env,
                                           capture_output=True, text=True, encoding="utf-8",
                                           timeout=120, shell=False)
                collect_output = (collected.stdout or "") + (collected.stderr or "")
                collect_rc = int(collected.returncode)
            except subprocess.TimeoutExpired as exc:
                collect_output = (exc.stdout or "") + (exc.stderr or "") + "\ncollection timed out\n"
                if isinstance(collect_output, bytes):
                    collect_output = collect_output.decode("utf-8", errors="replace")
                collect_rc = 124
            collect_seconds = time.monotonic() - start
            summary["durations_seconds"]["collection"] = round(collect_seconds, 4)
            summary["collection_exit_code"] = collect_rc
            summary["evidence_files"]["collection_log"] = _write_log(
                run_id, "collect", collect_output, [(str(temp), "<TEST_TEMP>")])
            if collection_status(collect_rc) != "COLLECTED":
                summary["status"] = "BLOCKED"
                summary["evidence_files"]["summary"] = _write_summary(summary, run_id)
                return 2, summary
            actual = parse_nodes(collect_output)
            try:
                validate_node_set(actual, expected, scope["files"], frozenset(scope.get("forbidden_signatures", [])))
            except RunnerError as exc:
                raise RunnerError(exc.code, str(exc), "collection") from None
            summary["collected_node_count"] = len(actual)
            if verify_sources(catalog, scope) != hashes:
                raise RunnerError("source_changed_midrun", "reviewed source changed after collection", "collection")
            if action == "verify":
                summary.update({"status": "VERIFIED", "execution_status": "NOT_RUN",
                                "failure_phase": None, "exit_code": 0})
                summary["evidence_files"]["summary"] = _write_summary(summary, run_id)
                return 0, summary
            summary["command"]["run"] = _command_record(expected, False)
            summary["failure_phase"] = "execution"
            start = time.monotonic()
            try:
                result = subprocess.run(pytest_command(expected, False), cwd=str(ROOT), env=env,
                                        capture_output=True, text=True, encoding="utf-8",
                                        timeout=600, shell=False)
                output = (result.stdout or "") + (result.stderr or "")
                rc = int(result.returncode)
            except subprocess.TimeoutExpired as exc:
                output = (exc.stdout or "") + (exc.stderr or "") + "\ntest execution timed out\n"
                if isinstance(output, bytes):
                    output = output.decode("utf-8", errors="replace")
                rc = 124
            elapsed = time.monotonic() - start
            outcome = parse_result(output, rc, len(actual))
            summary.update({
                "status": outcome["status"], "execution_status": outcome["status"],
                "failure_phase": "execution" if outcome["status"] in {"FAIL", "BLOCKED"} else None,
                "counts": outcome["counts"], "collected_node_count": len(actual),
                "accounted_node_count": outcome["accounted"], "duration_seconds": round(elapsed, 4),
                "durations_seconds": {**summary["durations_seconds"], "execution": round(elapsed, 4)},
                "exit_code": rc, "skip_reasons": outcome["skip_reasons"],
                "failure_nodes": outcome["failed_nodes"],
            })
            summary["evidence_files"]["run_log"] = _write_log(run_id, "run", output, [(str(temp), "<TEST_TEMP>")])
            summary["evidence_files"]["summary"] = _write_summary(summary, run_id)
            return rc if outcome["status"] in {"PASS", "FAIL"} else 2, summary
    except RunnerError as exc:
        summary["status"] = "BLOCKED"
        summary["execution_status"] = "NOT_RUN"
        summary["failure_phase"] = exc.phase
        summary["failure_reason"] = {"code": exc.code, "message": str(exc)}
        summary["evidence_files"]["preflight_log"] = _write_log(run_id, "preflight", str(exc))
        summary["evidence_files"]["summary"] = _write_summary(summary, run_id)
        return 2, summary
    except Exception as exc:
        # Unexpected preflight/runner failures are evidence-bearing blocks, never PASS.
        summary["status"] = "BLOCKED"
        summary["execution_status"] = "NOT_RUN"
        summary["failure_phase"] = summary.get("failure_phase") or "preflight"
        summary["failure_reason"] = {
            "code": "runner_internal_error", "type": type(exc).__name__,
            "message": "an unexpected runner error prevented a trustworthy result",
        }
        summary["evidence_files"]["preflight_log"] = _write_log(
            run_id, "preflight", f"{type(exc).__name__}: {exc}")
        summary["evidence_files"]["summary"] = _write_summary(summary, run_id)
        return 2, summary


def main(argv: list[str] | None = None) -> int:
    try:
        action, scope = parse_cli(list(sys.argv[1:] if argv is None else argv))
        if action == "list":
            catalog, inventory = load_manifests()
            items = [{"scope": k, "mode": catalog["scopes"][k]["execution"],
                      "nodes": len(inventory["scopes"][k])} for k in sorted(catalog["scopes"])]
            print(json.dumps({"baseline_sha": BASELINE_SHA, "scopes": items}, ensure_ascii=False))
            return 0
        code, summary = run_action(action, str(scope))
        print(json.dumps(summary, ensure_ascii=False))
        return code
    except RunnerError as exc:
        print(json.dumps({"status": "BLOCKED", "phase": exc.phase, "code": exc.code,
                          "message": str(exc), "execution_status": "NOT_RUN"}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

