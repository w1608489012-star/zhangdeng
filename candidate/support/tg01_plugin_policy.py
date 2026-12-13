"""Proposed exact TG01 helper gate inserted into an isolated plugin copy."""
import json
import re
from pathlib import Path

TG01_HELPER_HASHES = __TG01_HELPER_HASHES__
TG01_CANDIDATE_SOURCE_HASHES = __TG01_CANDIDATE_HASHES__
TG01_FORMAL_SOURCE_HASHES = __TG01_FORMAL_HASHES__
TG01_PROFILE = re.compile(r"^tg01-[0-9a-f]{32}$")
TG01_MARKER = re.compile(r"^[0-9a-f]{32}$")
TG01_PLAN = re.compile(
    r"^(?:tg01-[0-9a-f]{32}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$"
)
TG01_EXPECTED_PYTHON = Path(r"D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe")
TG01_PRODUCT_ROOT = Path(r"D:\codex\zhangdeng-final-batch05-layout-redesign-implement01")
TG01_SCENARIOS = {
    "before_same_volume_move", "after_same_volume_move",
    "after_category_directory_create", "during_cross_volume_chunk",
    "after_temp_verify_before_publish", "after_cross_volume_publish",
}
TG01_CROSS_SCENARIOS = {
    "during_cross_volume_chunk", "after_temp_verify_before_publish",
    "after_cross_volume_publish",
}
TG01_PLACEMENTS = {"root", "intermediate", "leaf-parent", "destination-category"}


def _tg01_inside(path, parent):
    try:
        Path(path).absolute().relative_to(Path(parent).absolute())
        return True
    except (ValueError, OSError):
        return False


def _tg01_no_reparse(path):
    try:
        current = Path(path).absolute()
        while True:
            info = current.lstat()
            if current.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
                return False
            if current.parent == current:
                return True
            current = current.parent
    except (OSError, ValueError):
        return False


def _tg01_run_root():
    try:
        root = Path(os.environ["ZD_FO_TEST_ROOT"]).absolute()
        evidence = Path(os.environ["ZD_FO_EVIDENCE_ROOT"]).absolute()
        marker_text = os.environ["ZD_FO_TEST_MARKER"]
        marker = root / ".zd-tg01-owned"
        if (not TG01_MARKER.fullmatch(marker_text) or root.parent != evidence
                or not root.is_dir() or marker.is_symlink() or not marker.is_file()
                or marker.read_text(encoding="ascii") != marker_text
                or _tg01_inside(evidence, REPOSITORY_ROOT)
                or _tg01_inside(REPOSITORY_ROOT, evidence)
                or _tg01_inside(evidence, Path.home())
                or _tg01_inside(Path.home(), evidence)
                or not _tg01_no_reparse(evidence)):
            return None
        return root
    except (KeyError, OSError, ValueError):
        return None


def _tg01_owned_case(root):
    run_root = _tg01_run_root()
    return bool(run_root and Path(root).absolute() != run_root
                and _tg01_inside(root, run_root)
                and re.fullmatch(r"case-[0-9a-f]{32}", Path(root).name)
                and Path(root).is_dir() and _tg01_no_reparse(root))


def _tg01_native_root(root, marker, root_env, marker_env):
    try:
        expected = Path(os.environ[root_env]).absolute()
        marker_value = os.environ[marker_env]
        native_marker = expected / ".zd-tg01-native-owned"
        if root_env == "ZD_FO_NATIVE_CROSS_ROOT":
            parent = Path(os.environ["ZD_FO_NATIVE_CROSS_ROOT_PARENT"]).absolute()
            in_scope = (expected.parent == parent
                        and not _tg01_inside(parent, REPOSITORY_ROOT)
                        and not _tg01_inside(REPOSITORY_ROOT, parent)
                        and not _tg01_inside(parent, Path.home())
                        and not _tg01_inside(Path.home(), parent)
                        and _tg01_no_reparse(parent))
        else:
            in_scope = _tg01_inside(expected, Path(os.environ["ZD_FO_TEST_ROOT"]))
        return bool(_tg01_run_root() and Path(root).absolute() == expected
                    and in_scope
                    and TG01_MARKER.fullmatch(marker_value) and marker == marker_value
                    and expected.is_dir() and native_marker.is_file()
                    and not native_marker.is_symlink()
                    and native_marker.read_text(encoding="ascii") == marker_value
                    and _tg01_no_reparse(expected))
    except (KeyError, OSError, ValueError):
        return False


def _tg01_source_map_ok():
    try:
        source_root = Path(os.environ["ZD_TG01_NATIVE_SOURCE_ROOT"]).absolute()
        source_map = json.loads(os.environ["ZD_TG01_NATIVE_SOURCE_SHA256_JSON"])
        identity = json.loads(os.environ["ZD_TG01_PRODUCT_IDENTITY_JSON"])
        expected_identity = {
            "HEAD": "bd95b204bd07f3ff225e1f6ab881805b7fc9f3f8",
            "tree": "25fa3bf5b5d0da25950f49086d28e1ea5d0e76ea",
            "parent": "cc6a42ac2105b95cbec4724f590dc262d2968141",
            "app_tree": "eb2eeafba489b27647fdec42fa2ce5938899efdd",
        }
        if identity != expected_identity:
            return False
        if source_map not in (TG01_CANDIDATE_SOURCE_HASHES, TG01_FORMAL_SOURCE_HASHES):
            return False
        if _normalized(source_root) != _normalized(REPOSITORY_ROOT):
            return False
        return all(_sha256(source_root / Path(*rel.split("/"))) == digest
                   for rel, digest in source_map.items())
    except (KeyError, OSError, ValueError, TypeError, json.JSONDecodeError):
        return False


def _tg01_kwargs_ok(kwargs, timeout):
    return (_normalized(kwargs.get("cwd", "")) == _normalized(REPOSITORY_ROOT)
            and _safe_kwargs(kwargs, timeout=timeout, env_delta=None)
            and kwargs.get("shell", False) is False
            and kwargs.get("encoding", "utf-8") == "utf-8")


def _tg01_runtime_identity_ok(command):
    try:
        return (_normalized(command[0]) == _normalized(TG01_EXPECTED_PYTHON)
                and _normalized(sys.executable) == _normalized(TG01_EXPECTED_PYTHON)
                and _normalized(os.environ.get("ZD_PRODUCT_REPO", ""))
                == _normalized(TG01_PRODUCT_ROOT))
    except (IndexError, OSError, TypeError):
        return False


def _tg01_child_allowed(command, kwargs):
    if not isinstance(command, (list, tuple)) or len(command) < 2:
        return False
    name = Path(str(command[1])).name
    if name not in TG01_HELPER_HASHES:
        return False
    helper = CHILD_ROOT / name
    if (not _tg01_runtime_identity_ok(command)
            or _normalized(command[1]) != _normalized(helper)
            or _sha256(helper) != TG01_HELPER_HASHES[name]):
        return False
    args = [str(item) for item in command[2:]]

    if name == "file_org_latch_child.py":
        if len(args) != 6 or not _tg01_kwargs_ok(kwargs, 15):
            return False
        if args[0] != "--root" or args[2] != "--marker" or args[4] != "--profile-id":
            return False
        return (_tg01_owned_case(args[1])
                and args[3] == os.environ.get("ZD_FO_TEST_MARKER")
                and TG01_PROFILE.fullmatch(args[5]) is not None)

    if name == "file_org_sidecar_crash_child.py":
        if not _tg01_kwargs_ok(kwargs, 20):
            return False
        if len(args) not in (10, 12) or args[:2] != ["--root", args[1]]:
            return False
        if (args[2] != "--marker" or args[3] != os.environ.get("ZD_FO_TEST_MARKER")
                or args[4] != "--profile-id" or not TG01_PROFILE.fullmatch(args[5])
                or args[6] != "--plan-id" or not TG01_PLAN.fullmatch(args[7])
                or args[8] != "--scenario" or not _tg01_owned_case(args[1])):
            return False
        if args[9] == "claim_precommit":
            return (len(args) == 12 and args[10] == "--ticket-hash"
                    and re.fullmatch(r"[0-9a-f]{64}", args[11]) is not None)
        return args[9] == "preserve_unknown" and len(args) == 10

    if not _tg01_kwargs_ok(kwargs, 40 if name == "file_org_native_crash_child.py" else 15):
        return False
    if not _tg01_source_map_ok():
        return False

    if name == "file_org_native_crash_child.py":
        if args == ["--import-smoke"]:
            return _tg01_kwargs_ok(kwargs, 40) and _tg01_source_map_ok()
        if len(args) not in (8, 12) or args[0] != "--scenario":
            return False
        scenario = args[1]
        try:
            root_i, marker_i, case_i = args.index("--root"), args.index("--marker"), args.index("--case-name")
            root, marker, case = args[root_i + 1], args[marker_i + 1], args[case_i + 1]
        except (ValueError, IndexError):
            return False
        if (scenario not in TG01_SCENARIOS or not TG01_MARKER.fullmatch(marker)
                or not re.fullmatch(r"crash-[0-9a-f]{32}", case)
                or not _tg01_native_root(root, marker, "ZD_FO_NATIVE_ROOT", "ZD_FO_NATIVE_MARKER")):
            return False
        if scenario in TG01_CROSS_SCENARIOS:
            if len(args) != 12 or args[-4:-2] != ["--cross-root", args[-3]] or args[-2] != "--cross-marker":
                return False
            cross_root, cross_marker = args[-3], args[-1]
            if not _tg01_native_root(cross_root, cross_marker,
                                     "ZD_FO_NATIVE_CROSS_ROOT", "ZD_FO_NATIVE_CROSS_MARKER"):
                return False
            try:
                return Path(root).stat().st_dev != Path(cross_root).stat().st_dev
            except OSError:
                return False
        return len(args) == 8

    if len(args) != 8 or args[0] != "--root" or args[2] != "--marker" or args[4] != "--case-name" or args[6] != "--placement":
        return False
    root, marker, case, placement = args[1], args[3], args[5], args[7]
    return (placement in TG01_PLACEMENTS
            and re.fullmatch(r"junction-" + re.escape(placement) + r"-[0-9a-f]{32}", case) is not None
            and _tg01_native_root(root, marker, "ZD_FO_NATIVE_ROOT", "ZD_FO_NATIVE_MARKER"))
