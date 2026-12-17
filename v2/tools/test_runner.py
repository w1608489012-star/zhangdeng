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
import ctypes
from ctypes import wintypes
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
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
EXPECTED_CATALOG_SHA256 = "083a79dadcbcad1c1c5568d79241b367130b89a59eb6d4be2248873c96a80b17"
BASELINE_SHA = "50e7e2c20c3f007ee7e25c2bc4f930eda3fcdfe4"
SCOPE_IDS = frozenset({"efficiency_smoke", "v2_full", "knowledge", "app_security", "v1_safe", "v09_safe", "skill_core01", "skill_core02", "skill_visible_fix01", "gui_closure01", "gui_closure02", "gui_closure03", "gui_closure04", "function_closure01", "function_closure02", "function_closure03", "function_closure04", "function_closure05", "product_realuse01", "product_realuse02", "product_realuse02_fix01", "product_realuse03", "product_realuse04", "product_realuse05", "product_realuse06", "product_realuse07", "product_realuse08", "product_realuse09", "product_realuse10", "product_realuse11", "product_realuse12", "product_realuse13", "product_realuse14", "final_batch01", "file_organization_contract01", "file_organization_assembly01", "file_organization_native_windows01"})
RUN_SCOPES = frozenset({"efficiency_smoke", "skill_core01", "skill_core02", "skill_visible_fix01", "gui_closure01", "gui_closure02", "gui_closure03", "gui_closure04", "function_closure01", "function_closure02", "function_closure03", "function_closure04", "function_closure05", "product_realuse01", "product_realuse02", "product_realuse02_fix01", "product_realuse03", "product_realuse04", "product_realuse05", "product_realuse06", "product_realuse07", "product_realuse08", "product_realuse09", "product_realuse10", "product_realuse11", "product_realuse12", "product_realuse13", "product_realuse14", "final_batch01", "file_organization_contract01", "file_organization_assembly01", "file_organization_native_windows01"})
FORBIDDEN_V1 = frozenset({
    "tests/test_sb005e_navigation.py::test_real_tk_navigation_returns_to_source_and_escape_keeps_parent_alive",
    "tests/test_sb005e_navigation.py::test_navigation_layout_adapts_and_keeps_full_selected_name_and_status",
    "tests/test_sb005e_navigation.py::test_navigation_footer_and_scrollable_content_stay_inside_work_area",
    "tests/test_sb005e_navigation.py::test_navigation_native_window_and_footer_fit_reported_work_area",
})


class RunnerError(RuntimeError):
    def __init__(self, code: str, message: str, phase: str = "preflight",
                 details: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = code
        self.phase = phase
        self.details = details or {}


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
    if (path.suffix.lower() not in {".py", ".qml", ".js"}
            and (prefix or value != NATIVE_PRODUCT_IDENTITY_REL_PATH)):
        raise RunnerError("path_type", "only reviewed source files and the fixed native identity manifest are permitted")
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
        if name in FILE_ORGANIZATION_SCOPES:
            if scope.get("target_app_tree") != FILE_ORGANIZATION_TARGET_APP_TREE:
                raise RunnerError("target_app_tree", "file-organization scope is not bound to the reviewed product assembly tree")
        elif "target_app_tree" in scope:
            raise RunnerError("target_app_tree", f"unexpected product assembly pin: {name}")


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


def _git_capture(*args: str) -> str:
    """Read fixed Git identity fields without accepting caller-supplied Git options."""
    raw = shutil.which("git")
    if not raw:
        raise RunnerError("git_identity", "the reviewed Git executable is unavailable")
    executable = Path(raw).resolve(strict=True)
    if executable.name.casefold() != "git.exe":
        raise RunnerError("git_identity", "the resolved Git executable is not git.exe")
    system_root = os.environ.get("SYSTEMROOT") or os.environ.get("WINDIR")
    if not system_root:
        raise RunnerError("git_identity", "Windows system runtime information is unavailable")
    install_root = executable.parent.parent
    env = {
        "SYSTEMROOT": system_root,
        "WINDIR": os.environ.get("WINDIR", system_root),
        "PATH": os.pathsep.join([
            str(executable.parent), str(install_root / "mingw64" / "bin"),
            str(install_root / "usr" / "bin"), str(Path(system_root) / "System32"),
        ]),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": "NUL",
        "GIT_OPTIONAL_LOCKS": "0",
    }
    try:
        result = subprocess.run(
            [str(executable), "-C", str(ROOT), *args], cwd=str(ROOT), env=env,
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=15, shell=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise RunnerError("git_identity", "the fixed read-only Git identity query failed") from None
    if result.returncode != 0:
        raise RunnerError("git_identity", "the repository did not provide the requested Git identity")
    return result.stdout.strip()


def observe_product_git_identity() -> dict[str, Any]:
    """Separate the frozen product baseline from the governed test candidate."""
    if not (ROOT / ".git").exists():
        raise RunnerError("git_identity", "file-organization admission requires the original Git checkout")
    head = _git_capture("rev-parse", "--verify", "HEAD")
    tree = _git_capture("rev-parse", "--verify", "HEAD^{tree}")
    parent = _git_capture("rev-parse", "--verify", "HEAD^")
    branch = _git_capture("symbolic-ref", "--quiet", "--short", "HEAD")
    baseline = FROZEN_BACKEND_IDENTITY["HEAD"]
    app_tree = _git_capture("rev-parse", "--verify", f"{baseline}:v2/app")
    candidate_app_tree = _git_capture("rev-parse", "--verify", "HEAD:v2/app")
    _git_capture("merge-base", "--is-ancestor", baseline, "HEAD")
    app_delta_text = _git_capture("diff", "--name-only", f"{baseline}..HEAD", "--", "v2/app")
    app_delta_paths = [line.strip().replace("\\", "/") for line in app_delta_text.splitlines() if line.strip()]
    app_status = _git_capture("status", "--porcelain=v1", "--untracked-files=all", "--", "v2/app")
    src_delta_text = _git_capture("diff", "--name-only", f"{baseline}..HEAD", "--", "src")
    src_delta_paths = [line.strip().replace("\\", "/") for line in src_delta_text.splitlines() if line.strip()]
    src_status = _git_capture("status", "--porcelain=v1", "--untracked-files=all", "--", "src")
    identity = {"branch": branch, "HEAD": head, "tree": tree, "parent": parent,
                "app_tree": app_tree, "candidate_app_tree": candidate_app_tree,
                "frozen_product_commit": baseline, "app_delta_paths": app_delta_paths,
                "app_worktree_clean": not bool(app_status), "src_delta_paths": src_delta_paths,
                "src_worktree_clean": not bool(src_status)}
    if any(not re.fullmatch(r"[0-9a-f]{40}", identity[key])
           for key in ("HEAD", "tree", "parent", "app_tree", "candidate_app_tree", "frozen_product_commit")):
        raise RunnerError("git_identity", "the repository returned a malformed Git object identity")
    return identity


def validate_product_target(identity: dict[str, Any], scope: dict[str, Any],
                            catalog: dict[str, Any]) -> None:
    if identity.get("branch") != FILE_ORGANIZATION_BRANCH:
        raise RunnerError("git_branch", "file-organization tests require the reviewed product branch")
    if identity.get("app_tree") != scope.get("target_app_tree"):
        raise RunnerError("target_app_tree", "the frozen product application tree differs from the reviewed assembly target")
    if not identity.get("app_worktree_clean"):
        raise RunnerError("app_worktree_dirty", "the governed application test overlay is not committed and clean")
    if identity.get("src_delta_paths") or not identity.get("src_worktree_clean"):
        raise RunnerError("source_dependency_drift", "the frozen V1 source dependencies changed in the governed overlay")
    approved_pins: dict[str, set[str]] = {}
    for candidate_scope in catalog.get("scopes", {}).values():
        if candidate_scope.get("execution") != "approved":
            continue
        for path, digest in candidate_scope.get("source_sha256", {}).items():
            approved_pins.setdefault(path, set()).add(digest)
    for changed_path in identity.get("app_delta_paths", []):
        if not (changed_path.startswith("v2/app/tests/") or changed_path.startswith("v2/app/evidence/")):
            raise RunnerError("product_source_drift", "the governed candidate changes frozen product implementation")
        pins = approved_pins.get(changed_path, set())
        if len(pins) != 1:
            raise RunnerError("app_overlay_pin", "an application test/evidence change lacks one consistent approved pin")
        if digest_file(repo_file(changed_path)) not in pins:
            raise RunnerError("app_overlay_pin", "an application test/evidence change differs from its approved pin")


def _guard_assignment(name: str) -> Any:
    guard = repo_file(SAFETY_PLUGIN)
    try:
        module = ast.parse(guard.read_text(encoding="utf-8"), filename=guard.name)
    except (OSError, SyntaxError, UnicodeError):
        raise RunnerError("native_guard", "the pinned native safety guard cannot be parsed") from None
    for item in module.body:
        if isinstance(item, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id == name for target in item.targets):
            if (isinstance(item.value, ast.Call) and isinstance(item.value.func, ast.Name)
                    and item.value.func.id == "Path" and len(item.value.args) == 1):
                try:
                    return ast.literal_eval(item.value.args[0])
                except (ValueError, TypeError):
                    break
            try:
                value = ast.literal_eval(item.value)
                if isinstance(value, dict):
                    return value
            except (ValueError, TypeError):
                break
    raise RunnerError("native_guard", f"the pinned native safety guard lacks {name}")


def _windows_token_state() -> dict[str, int]:
    if os.name != "nt":
        raise RunnerError("native_platform", "native Windows execution is unavailable on this platform")
    try:
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        advapi = ctypes.WinDLL("advapi32", use_last_error=True)
        token = wintypes.HANDLE()
        advapi.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
        advapi.OpenProcessToken.restype = wintypes.BOOL
        kernel.GetCurrentProcess.argtypes = []
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        advapi.GetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                                wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
        advapi.GetTokenInformation.restype = wintypes.BOOL
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel.CloseHandle.restype = wintypes.BOOL
        if not advapi.OpenProcessToken(kernel.GetCurrentProcess(), 0x0008, ctypes.byref(token)):
            raise RunnerError("native_token", "the current Windows token could not be queried",
                              details={"winerror": ctypes.get_last_error()})
        values: dict[str, int] = {}
        try:
            for label, information_class in (("elevation", 20), ("is_appcontainer", 29)):
                value = wintypes.DWORD()
                returned = wintypes.DWORD()
                if not advapi.GetTokenInformation(token, information_class, ctypes.byref(value),
                                                  ctypes.sizeof(value), ctypes.byref(returned)):
                    raise RunnerError("native_token", f"the Windows token {label} field could not be queried",
                                      details={"winerror": ctypes.get_last_error()})
                if returned.value != ctypes.sizeof(value):
                    raise RunnerError("native_token", f"the Windows token {label} field has an invalid size",
                                      details={"returned_bytes": int(returned.value)})
                values[label] = int(value.value)
        finally:
            if not kernel.CloseHandle(token):
                raise RunnerError("native_token_close", "the Windows token query handle did not close cleanly",
                                  details={"winerror": ctypes.get_last_error()})
        return values
    except RunnerError:
        raise
    except Exception:
        raise RunnerError("native_token", "Windows token state could not be verified") from None


def _windows_volume_info(path: Path) -> dict[str, Any]:
    if os.name != "nt":
        raise RunnerError("native_volume", "local NTFS volume verification requires Windows")
    try:
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetVolumePathNameW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD]
        kernel.GetVolumePathNameW.restype = wintypes.BOOL
        kernel.GetDriveTypeW.argtypes = [wintypes.LPCWSTR]
        kernel.GetDriveTypeW.restype = wintypes.UINT
        kernel.GetVolumeInformationW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD,
                                                 ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD),
                                                 ctypes.POINTER(wintypes.DWORD), wintypes.LPWSTR, wintypes.DWORD]
        kernel.GetVolumeInformationW.restype = wintypes.BOOL
        volume = ctypes.create_unicode_buffer(32768)
        raw = str(path.resolve(strict=True))
        if not kernel.GetVolumePathNameW(raw, volume, len(volume)):
            raise RunnerError("native_volume", "the path volume root could not be determined",
                              details={"winerror": ctypes.get_last_error()})
        drive_type = int(kernel.GetDriveTypeW(volume.value))
        fs_name = ctypes.create_unicode_buffer(64)
        serial, max_component, flags = wintypes.DWORD(), wintypes.DWORD(), wintypes.DWORD()
        if not kernel.GetVolumeInformationW(volume.value, None, 0, ctypes.byref(serial),
                                            ctypes.byref(max_component), ctypes.byref(flags),
                                            fs_name, len(fs_name)):
            raise RunnerError("native_volume", "volume filesystem information could not be verified",
                              details={"winerror": ctypes.get_last_error()})
        if drive_type != 3 or fs_name.value.upper() != "NTFS":
            raise RunnerError("native_volume", "native fixtures require a local fixed NTFS volume",
                              details={"drive_type": drive_type, "filesystem": fs_name.value})
        return {"volume_root": volume.value, "drive_type": drive_type,
                "filesystem": fs_name.value, "serial": f"{serial.value:08x}"}
    except RunnerError:
        raise
    except Exception:
        raise RunnerError("native_volume", "local NTFS volume state could not be verified") from None


def _native_preflight(identity: dict[str, Any], scope: dict[str, Any],
                      catalog: dict[str, Any]) -> dict[str, Any]:
    token = _windows_token_state()
    if token["is_appcontainer"] != 0:
        raise RunnerError("native_appcontainer", "native Windows scope is blocked inside an AppContainer",
                          details=token)
    if token["elevation"] != 0:
        raise RunnerError("native_elevated", "native Windows scope requires a standard non-elevated process",
                          details=token)
    expected_python = _guard_assignment("TG01_EXPECTED_PYTHON")
    if not isinstance(expected_python, str) or not Path(expected_python).is_absolute():
        raise RunnerError("native_python_pin", "the pinned safety guard Python path is invalid")
    expected_python_path = Path(expected_python).resolve(strict=True)
    current_python = Path(sys.executable).resolve(strict=True)
    if os.path.normcase(str(expected_python_path)) != os.path.normcase(str(current_python)):
        raise RunnerError("native_python_pin", "native tests require the exact interpreter pinned by the safety guard",
                          details={"expected_python": str(expected_python_path),
                                   "actual_python": str(current_python)})
    validate_product_target(identity, scope, catalog)
    configured_parent = os.environ.get("ZD_TG01_NATIVE_CROSS_ROOT_PARENT", "")
    if not configured_parent:
        raise RunnerError("native_cross_volume_config", "a separately provisioned, marked NTFS volume root is required")
    try:
        cross_parent = Path(configured_parent).resolve(strict=True)
    except (OSError, RuntimeError):
        raise RunnerError("native_cross_volume_config", "the configured cross-volume parent is unavailable") from None
    if not cross_parent.is_dir() or cross_parent.name != ".tg01-native-cross-volume-root":
        raise RunnerError("native_cross_volume_config", "the cross-volume parent must be the dedicated TG01 root")
    _assert_no_reparse_chain(cross_parent)
    protected = (ROOT.resolve(strict=True), Path.home().resolve(strict=True))
    if any(cross_parent == root or cross_parent.is_relative_to(root) or root.is_relative_to(cross_parent)
           for root in protected):
        raise RunnerError("native_cross_volume_config", "the cross-volume parent intersects protected product or user data")
    parent_marker = cross_parent / NATIVE_PARENT_MARKER
    try:
        parent_entries = {entry.name for entry in cross_parent.iterdir()}
        parent_marker_value = parent_marker.read_text(encoding="ascii").strip()
        parent_marker_valid = (parent_marker.is_file() and not parent_marker.is_symlink()
                               and not (getattr(parent_marker.lstat(), "st_file_attributes", 0) & 0x400)
                               and bool(re.fullmatch(r"[0-9a-f]{32}", parent_marker_value)))
    except (OSError, UnicodeError):
        parent_entries, parent_marker_valid = set(), False
    if not parent_marker_valid or parent_entries != {NATIVE_PARENT_MARKER}:
        raise RunnerError("native_cross_volume_marker", "the fresh cross-volume parent must contain only its valid ownership marker")
    primary_volume = _windows_volume_info(ROOT.parent)
    cross_volume = _windows_volume_info(cross_parent)
    if (os.path.normcase(primary_volume["volume_root"]) == os.path.normcase(cross_volume["volume_root"])
            or primary_volume["serial"] == cross_volume["serial"]):
        raise RunnerError("native_cross_volume_same", "native cross-volume tests require two distinct local NTFS volumes",
                          details={"primary_volume": primary_volume, "cross_volume": cross_volume})
    return {"token": token, "python": str(current_python), "cross_parent": str(cross_parent),
            "primary_volume": primary_volume, "cross_volume": cross_volume,
            "safety_plugin_sha256": digest_file(repo_file(SAFETY_PLUGIN)),
            "safety_plugin_explicitly_loaded": True}


def _native_source_map(scope: dict[str, Any]) -> dict[str, str]:
    mapping = _guard_assignment("TG01_FORMAL_SOURCE_HASHES")
    required_sources = {
        "v2/app/tests/file_organization_native/test_file_organization_native_windows_candidate.py",
        "v2/app/tests/file_organization_native/native_support.py",
        "v2/app/evidence/knowledge_core02_children/file_org_native_crash_child.py",
        "v2/app/evidence/knowledge_core02_children/file_org_junction_child.py",
        "v2/app/evidence/knowledge_core02_children/product_source_pins.json",
    }
    if (not isinstance(mapping, dict) or set(mapping) != required_sources
            or any(not isinstance(key, str) or not isinstance(value, str)
                   or scope.get("source_sha256", {}).get(key) != value for key, value in mapping.items())):
        raise RunnerError("native_source_map", "native safety source map differs from the reviewed scope pins")
    return mapping


def _validate_frozen_backend_manifest(pins: object, scope: dict[str, Any]) -> None:
    """Validate the full identity manifest without conflating its six fields with the four-field runtime contract."""
    if not isinstance(pins, dict) or set(pins) != {"product", "source_sha256"}:
        raise RunnerError("native_product_pins", "the frozen backend identity manifest has an invalid shape")
    product = pins.get("product")
    expected_product_fields = {
        "branch", "commit", "tree", "parent", "app_tree", "repository",
    }
    if not isinstance(product, dict) or set(product) != expected_product_fields:
        raise RunnerError("native_product_pins", "the frozen backend product identity fields are incomplete")
    expected_product = {
        "branch": FILE_ORGANIZATION_BRANCH,
        "commit": FROZEN_BACKEND_IDENTITY["HEAD"],
        "tree": FROZEN_BACKEND_IDENTITY["tree"],
        "parent": FROZEN_BACKEND_IDENTITY["parent"],
        "app_tree": FROZEN_BACKEND_IDENTITY["app_tree"],
    }
    if any(product.get(key) != value for key, value in expected_product.items()):
        raise RunnerError("native_backend_identity", "the frozen backend product identity changed")
    try:
        repository = Path(product["repository"]).resolve(strict=True)
        product_root = ROOT.resolve(strict=True)
    except (OSError, TypeError, ValueError):
        raise RunnerError("native_backend_identity", "the frozen backend repository identity is invalid") from None
    if os.path.normcase(str(repository)) != os.path.normcase(str(product_root)):
        raise RunnerError("native_backend_identity", "the frozen backend repository identity changed")

    source_hashes = pins.get("source_sha256")
    required_product_sources = {
        "v2/app/domain/file_organization_bridge.py",
        "v2/app/domain/file_organization_executor.py",
        "v2/app/domain/file_organization_permissions.py",
        "v2/app/domain/file_organization_plan.py",
        "v2/app/domain/file_organization_store.py",
        "v2/app/domain/file_organization_windows.py",
    }
    if not isinstance(source_hashes, dict) or set(source_hashes) != required_product_sources:
        raise RunnerError("native_product_pins", "the frozen backend source identity set is incomplete")
    scope_sources = scope.get("source_sha256", {})
    if any(not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)
           or scope_sources.get(rel) != digest
           or digest_file(ROOT / Path(*rel.split("/"))) != digest
           for rel, digest in source_hashes.items()):
        raise RunnerError("native_product_pins", "a frozen backend source identity differs from the reviewed scope")


def _native_file_organization_environment(run_id: str, base: dict[str, str],
                                          preflight: dict[str, Any],
                                          scope: dict[str, Any]) -> dict[str, str]:
    native_root = Path(base["ZD_FO_TEST_ROOT"]).resolve(strict=True)
    native_marker = uuid.uuid4().hex
    native_marker_path = native_root / NATIVE_ROOT_MARKER
    if native_marker_path.exists():
        raise RunnerError("native_environment", "the native root marker already exists in the fresh synthetic root")
    native_marker_path.write_text(native_marker, encoding="ascii")
    cross_parent = Path(preflight["cross_parent"])
    cross_root = cross_parent / f"tg01-native-{run_id}"
    cross_root.mkdir()
    cross_marker = uuid.uuid4().hex
    (cross_root / NATIVE_ROOT_MARKER).write_text(cross_marker, encoding="ascii")
    _assert_no_reparse_chain(native_root)
    _assert_no_reparse_chain(cross_root)
    pins_path = ROOT / Path(*PurePosixPath(NATIVE_PRODUCT_IDENTITY_REL_PATH).parts)
    try:
        pins = json.loads(pins_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raise RunnerError("native_product_pins", "the frozen backend identity manifest is unavailable") from None
    _validate_frozen_backend_manifest(pins, scope)
    source_map = _native_source_map(scope)
    return {
        **base,
        "ZD_FO_NATIVE_ENABLE": "1",
        "ZD_FO_NATIVE_ROOT": str(native_root),
        "ZD_FO_NATIVE_MARKER": native_marker,
        "ZD_FO_NATIVE_CROSS_ROOT": str(cross_root),
        "ZD_FO_NATIVE_CROSS_MARKER": cross_marker,
        "ZD_FO_NATIVE_CROSS_ROOT_PARENT": str(cross_parent),
        "ZD_TG01_NATIVE_SOURCE_ROOT": str(ROOT.resolve(strict=True)),
        "ZD_TG01_NATIVE_SOURCE_SHA256_JSON": json.dumps(source_map, sort_keys=True, separators=(",", ":")),
        "ZD_TG01_PRODUCT_IDENTITY_JSON": json.dumps(FROZEN_BACKEND_IDENTITY, sort_keys=True, separators=(",", ":")),
    }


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
    "file_organization_contract01", "file_organization_assembly01", "file_organization_native_windows01",
})
STRICT_COMPLETE_SCOPES = FILE_ORGANIZATION_SCOPES
FILE_ORGANIZATION_TARGET_APP_TREE = "7008d833702e4e536131041ac4c744209e8c76c8"
FILE_ORGANIZATION_BRANCH = "v2-final-batch05-layout-redesign-implement01"
NATIVE_PRODUCT_IDENTITY_REL_PATH = "v2/app/evidence/knowledge_core02_children/product_source_pins.json"
NATIVE_PARENT_MARKER = ".zd-tg01-native-parent-owned"
NATIVE_ROOT_MARKER = ".zd-tg01-native-owned"
FROZEN_BACKEND_IDENTITY = {
    "HEAD": "e027890c030196eebb81fba173b2d7036d3300de",
    "tree": "1942693c2e28d757673b81ee72893e880a6a40ed",
    "parent": "484d9bd2e7f2f9d9f916625898968a44c187cd3f",
    "app_tree": "7008d833702e4e536131041ac4c744209e8c76c8",
}


def reviewed_pythonpath(info: dict[str, str], scope_id: str) -> list[str]:
    pythonpath = []
    paths = [info["pyside_site"], info["pytest_site"], str(ROOT),
             str(ROOT / "v2" / "app" / "evidence"), str(TOOLS)]
    if scope_id in FILE_ORGANIZATION_SCOPES:
        paths.append(str(ROOT / "v2" / "app"))
    if scope_id == "file_organization_contract01":
        paths.append(str(ROOT / "src"))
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
    if scope_id in FILE_ORGANIZATION_SCOPES and action == "run":
        if not test_environment:
            raise RunnerError("synthetic_root", "the file-organization scope requires a dedicated synthetic root")
        env.update(test_environment)
    elif test_environment:
        raise RunnerError("environment_scope", "synthetic file-organization variables are not allowed for this scope")
    return env


def validate_child_environment(env: dict[str, str], info: dict[str, str], temp: Path,
                               scope_id: str, action: str, test_environment: dict[str, str] | None = None,
                               run_id: str | None = None, *, scope: dict[str, Any]) -> None:
    """Reject ambient pytest/Qt configuration and any environment drift before collection."""
    if scope_id in FILE_ORGANIZATION_SCOPES and action == "run" and not isinstance(scope, dict):
        raise RunnerError("scope_identity", "the selected approved scope is required for child environment validation")
    required_keys = {
        "SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP", "PYTHONPATH",
        "PYTHONUTF8", "PYTHONIOENCODING", "QT_QPA_PLATFORM", "QT_QUICK_BACKEND",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD", "PYTEST_ADDOPTS", "PYTEST_PLUGINS",
    }
    base_extra = {"ZD_FO_TEST_ROOT", "ZD_FO_EVIDENCE_ROOT", "ZD_FO_TEST_MARKER",
                  "ZD_TG01_HELPER_ROOT", "ZD_PRODUCT_REPO", "USERPROFILE"}
    native_extra = {
        "ZD_FO_NATIVE_ENABLE", "ZD_FO_NATIVE_ROOT", "ZD_FO_NATIVE_MARKER",
        "ZD_FO_NATIVE_CROSS_ROOT", "ZD_FO_NATIVE_CROSS_MARKER",
        "ZD_FO_NATIVE_CROSS_ROOT_PARENT", "ZD_TG01_NATIVE_SOURCE_ROOT",
        "ZD_TG01_NATIVE_SOURCE_SHA256_JSON", "ZD_TG01_PRODUCT_IDENTITY_JSON",
    }
    extra_keys = (base_extra | (native_extra if scope_id == "file_organization_native_windows01" else set())
                  if scope_id in FILE_ORGANIZATION_SCOPES and action == "run" else set())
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
    if scope_id not in FILE_ORGANIZATION_SCOPES or action != "run":
        if test_environment:
            raise RunnerError("environment_scope", "synthetic file-organization variables are not allowed for this scope")
        return
    if not test_environment or any(env.get(key) != value for key, value in test_environment.items()):
        raise RunnerError("synthetic_root", "the file-organization environment differs from its reviewed values")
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
        raise RunnerError("synthetic_root", "the file-organization root or helper escaped its fixed boundary")
    marker = test_root / ".zd-tg01-owned"
    if (not marker.is_file() or marker.is_symlink()
            or getattr(marker.lstat(), "st_file_attributes", 0) & 0x400
            or marker.read_text(encoding="ascii") != env["ZD_FO_TEST_MARKER"]):
        raise RunnerError("synthetic_root", "the synthetic file-organization root marker does not match")
    if (evidence_root.is_relative_to(ROOT.resolve(strict=True))
            or evidence_root.is_relative_to(Path.home().resolve(strict=True))):
        raise RunnerError("synthetic_root", "the synthetic file-organization root intersects protected data")
    _assert_no_reparse_chain(evidence_root)
    _assert_no_reparse_chain(test_root)
    if scope_id in {"file_organization_contract01", "file_organization_assembly01"}:
        return

    native_root = Path(env["ZD_FO_NATIVE_ROOT"]).resolve(strict=True)
    cross_parent = Path(env["ZD_FO_NATIVE_CROSS_ROOT_PARENT"]).resolve(strict=True)
    cross_root = Path(env["ZD_FO_NATIVE_CROSS_ROOT"]).resolve(strict=True)
    if (env["ZD_FO_NATIVE_ENABLE"] != "1" or native_root != test_root
            or cross_root.parent != cross_parent
            or env["ZD_FO_NATIVE_MARKER"] != env["ZD_FO_NATIVE_MARKER"].lower()
            or not re.fullmatch(r"[0-9a-f]{32}", env["ZD_FO_NATIVE_MARKER"])
            or not re.fullmatch(r"[0-9a-f]{32}", env["ZD_FO_NATIVE_CROSS_MARKER"])
            or env["ZD_TG01_NATIVE_SOURCE_ROOT"] != str(ROOT.resolve(strict=True))):
        raise RunnerError("native_environment", "native synthetic roots or explicit enable marker are invalid")
    for root, marker_name, marker_value in (
            (native_root, NATIVE_ROOT_MARKER, env["ZD_FO_NATIVE_MARKER"]),
            (cross_root, NATIVE_ROOT_MARKER, env["ZD_FO_NATIVE_CROSS_MARKER"])):
        ownership = root / marker_name
        if (not ownership.is_file() or ownership.is_symlink()
                or getattr(ownership.lstat(), "st_file_attributes", 0) & 0x400
                or ownership.read_text(encoding="ascii") != marker_value):
            raise RunnerError("native_environment", "a native synthetic root ownership marker is invalid")
        _assert_no_reparse_chain(root)
    _assert_no_reparse_chain(cross_parent)
    parent_marker = cross_parent / NATIVE_PARENT_MARKER
    if (not parent_marker.is_file() or parent_marker.is_symlink()
            or not re.fullmatch(r"[0-9a-f]{32}", parent_marker.read_text(encoding="ascii").strip())):
        raise RunnerError("native_environment", "the provisioned cross-volume marker is invalid")
    if cross_parent.is_relative_to(ROOT.resolve(strict=True)) or cross_parent.is_relative_to(Path.home().resolve(strict=True)):
        raise RunnerError("native_environment", "the cross-volume root intersects protected data")
    source_map = json.loads(env["ZD_TG01_NATIVE_SOURCE_SHA256_JSON"])
    if source_map != _native_source_map({"source_sha256": scope.get("source_sha256", {})}):
        raise RunnerError("native_source_map", "the child native source map differs from reviewed pins")
    identity = json.loads(env["ZD_TG01_PRODUCT_IDENTITY_JSON"])
    if identity != FROZEN_BACKEND_IDENTITY:
        raise RunnerError("native_backend_identity", "the frozen backend identity was not kept separate from the current app target")
    pins_path = ROOT / Path(*PurePosixPath(NATIVE_PRODUCT_IDENTITY_REL_PATH).parts)
    try:
        pins = json.loads(pins_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raise RunnerError("native_product_pins", "the frozen backend identity manifest is unavailable") from None
    _validate_frozen_backend_manifest(pins, scope)
    primary_volume = _windows_volume_info(ROOT.parent)
    cross_volume = _windows_volume_info(cross_parent)
    if (os.path.normcase(primary_volume["volume_root"]) == os.path.normcase(cross_volume["volume_root"])
            or primary_volume["serial"] == cross_volume["serial"]):
        raise RunnerError("native_cross_volume_same", "the configured native roots are not on distinct local NTFS volumes")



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


def _strict_pytest_summary(output: str) -> tuple[dict[str, int] | None, str | None]:
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    if not lines:
        return None, None
    line = lines[-1]
    label = r"passed|failed|errors?|skipped|xfailed|xpassed|warnings?"
    match = re.fullmatch(rf"(?P<body>\d+\s+(?:{label})(?:,\s*\d+\s+(?:{label}))*)\s+in\s+\d+(?:\.\d+)?s", line)
    if not match:
        return None, line
    outcome_names = ("passed", "failed", "skipped", "error", "xfailed", "xpassed")
    counts = {name: 0 for name in (*outcome_names, "warnings")}
    seen: set[str] = set()
    for item in re.finditer(r"(\d+)\s+(passed|failed|errors?|skipped|xfailed|xpassed|warnings?)", match.group("body")):
        raw_label = item.group(2)
        name = "error" if raw_label in {"error", "errors"} else (
            "warnings" if raw_label in {"warning", "warnings"} else raw_label
        )
        value = int(item.group(1))
        if name in seen or (value <= 0 and name != "warnings"):
            return None, line
        seen.add(name)
        counts[name] = value
    return counts, line


def parse_result(output: str, exit_code: int, collected: int,
                 strict_complete: bool = False) -> dict[str, Any]:
    if strict_complete:
        counts, summary_line = _strict_pytest_summary(output)
        failed_nodes = re.findall(r"(?m)^FAILED\s+([^\r\n]+)", output)
        skip_reasons = re.findall(r"(?m)^SKIPPED\s+\[[^\r\n]+", output)
        if counts is None:
            status, normalized_exit = "BLOCKED", 2
            accounted = 0
            reason = "missing_or_unparseable_pytest_summary"
            counts = {name: 0 for name in ("passed", "failed", "skipped", "error", "xfailed", "xpassed", "warnings")}
        else:
            accounted = sum(counts[name] for name in ("passed", "failed", "skipped", "error", "xfailed", "xpassed"))
            if counts["failed"] or counts["error"]:
                status, normalized_exit, reason = "FAIL", 1, "test_failure_or_error"
            elif exit_code != 0:
                status, normalized_exit, reason = "BLOCKED", 2, "pytest_nonzero_without_complete_failure_summary"
            elif collected <= 0 or accounted != collected:
                status, normalized_exit, reason = "BLOCKED", 2, "executed_count_does_not_match_collected_count"
            elif (counts["passed"] != collected or counts["skipped"] or counts["xfailed"] or counts["xpassed"]):
                status, normalized_exit, reason = "BLOCKED", 2, "strict_scope_requires_every_node_to_pass"
            else:
                status, normalized_exit, reason = "PASS", 0, None
        return {
            "status": status, "counts": counts, "accounted": accounted,
            "failed_nodes": failed_nodes, "skip_reasons": skip_reasons,
            "exit_code": normalized_exit, "pytest_exit_code": exit_code,
            "summary_line": summary_line, "strict_reason": reason,
        }

    # Historical scopes retain the existing skip/xfail interpretation.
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
        summary["expected_node_count"] = len(expected)
        validate_node_set(expected, expected, scope["files"], frozenset(scope.get("forbidden_signatures", [])))
        hashes = verify_sources(catalog, scope)
        summary["source"] = _source_record(scope, hashes)
        product_identity = None
        if scope_id in FILE_ORGANIZATION_SCOPES:
            product_identity = observe_product_git_identity()
            summary["product_identity"] = product_identity
            summary["target_app_tree"] = scope["target_app_tree"]
            summary["native_git_checkout"] = "VERIFIED"
            validate_product_target(product_identity, scope, catalog)
        if action == "verify" and scope["execution"] == "static_only":
            summary.update({"status": "STATIC_VERIFIED", "failure_phase": None,
                            "expected_node_count": len(expected), "exit_code": 0})
            summary["evidence_files"]["summary"] = _write_summary(summary, run_id)
            return 0, summary
        runtime = runtime_info()
        summary["runtime"] = {"python": runtime["python"], "pytest": runtime["pytest"],
                              "pyside6": runtime["pyside6"], "qt": "offscreen",
                              "autoload_plugins": "disabled"}
        native_preflight = None
        if action == "run" and scope_id == "file_organization_native_windows01":
            if product_identity is None:
                raise RunnerError("git_identity", "the native scope lacks an observed product identity")
            native_preflight = _native_preflight(product_identity, scope, catalog)
            summary["native_preflight"] = native_preflight
        with tempfile.TemporaryDirectory(prefix="ee01-tests-") as temp_name:
            temp = Path(temp_name).resolve(strict=True)
            test_environment = (_file_organization_test_environment(run_id)
                                if action == "run" and scope_id in FILE_ORGANIZATION_SCOPES else None)
            if scope_id == "file_organization_native_windows01" and action == "run":
                test_environment = _native_file_organization_environment(
                    run_id, test_environment or {}, native_preflight or {}, scope)
                summary["native_test_roots_created"] = True
            env = child_environment(runtime, temp, scope_id, action, test_environment)
            validate_child_environment(env, runtime, temp, scope_id, action, test_environment, run_id, scope=scope)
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
            strict_complete = scope_id in STRICT_COMPLETE_SCOPES
            outcome = parse_result(output, rc, len(actual), strict_complete=strict_complete)
            summary.update({
                "status": outcome["status"], "execution_status": outcome["status"],
                "failure_phase": "execution" if outcome["status"] in {"FAIL", "BLOCKED"} else None,
                "counts": outcome["counts"], "collected_node_count": len(actual),
                "accounted_node_count": outcome["accounted"], "duration_seconds": round(elapsed, 4),
                "durations_seconds": {**summary["durations_seconds"], "execution": round(elapsed, 4)},
                "exit_code": outcome["exit_code"] if strict_complete else rc,
                "skip_reasons": outcome["skip_reasons"], "failure_nodes": outcome["failed_nodes"],
            })
            if strict_complete:
                summary["pytest_exit_code"] = rc
                summary["strict_complete_scope"] = True
                summary["strict_reason"] = outcome.get("strict_reason")
                summary["pytest_summary_line"] = outcome.get("summary_line")
            summary["evidence_files"]["run_log"] = _write_log(run_id, "run", output, [(str(temp), "<TEST_TEMP>")])
            summary["evidence_files"]["summary"] = _write_summary(summary, run_id)
            if strict_complete:
                return outcome["exit_code"], summary
            return rc if outcome["status"] in {"PASS", "FAIL"} else 2, summary
    except RunnerError as exc:
        summary["status"] = "BLOCKED"
        summary["execution_status"] = "NOT_RUN"
        summary["failure_phase"] = exc.phase
        summary["failure_reason"] = {"code": exc.code, "message": str(exc)}
        if exc.details:
            summary["native_preflight"] = {"status": "BLOCKED", **exc.details}
        summary["exit_code"] = 2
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
        summary["exit_code"] = 2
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

