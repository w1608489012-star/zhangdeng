"""Fixed-choice real-process crash helper for run-owned NTFS test cases only."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys

EXIT_AT_INJECTED_BOUNDARY = 79
SCENARIOS = {
    "before_same_volume_move",
    "after_same_volume_move",
    "after_category_directory_create",
    "during_cross_volume_chunk",
    "after_temp_verify_before_publish",
    "after_cross_volume_publish",
}
EXPECTED_PRODUCT_IDENTITY = {
    "HEAD": "bd95b204bd07f3ff225e1f6ab881805b7fc9f3f8",
    "tree": "25fa3bf5b5d0da25950f49086d28e1ea5d0e76ea",
    "parent": "cc6a42ac2105b95cbec4724f590dc262d2968141",
    "app_tree": "eb2eeafba489b27647fdec42fa2ce5938899efdd",
}
EXPECTED_CANDIDATE_FILES = {
    "candidate/native_tests/test_file_organization_native_windows_candidate.py",
    "candidate/native_tests/native_support.py",
    "candidate/helpers/file_org_native_crash_child.py",
    "candidate/helpers/file_org_junction_child.py",
    "candidate/contracts/product_source_pins.json",
}
FORMAL_CANDIDATE_FILES = {
    "v2/app/tests/file_organization_native/test_file_organization_native_windows_candidate.py",
    "v2/app/tests/file_organization_native/native_support.py",
    "v2/app/evidence/knowledge_core02_children/file_org_native_crash_child.py",
    "v2/app/evidence/knowledge_core02_children/file_org_junction_child.py",
    "v2/app/evidence/knowledge_core02_children/product_source_pins.json",
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _verify_source_identity() -> tuple[Path, Path, Path, bool]:
    repository = Path(os.environ.get("ZD_TG01_NATIVE_SOURCE_ROOT", "")).absolute()
    if not repository.is_dir():
        raise RuntimeError("fixed candidate source root is unavailable")
    expected_text = os.environ.get("ZD_TG01_NATIVE_SOURCE_SHA256_JSON", "")
    identity_text = os.environ.get("ZD_TG01_PRODUCT_IDENTITY_JSON", "")
    try:
        expected_sources = json.loads(expected_text)
        supplied_identity = json.loads(identity_text)
    except json.JSONDecodeError as exc:
        raise RuntimeError("child source identity environment is malformed") from exc
    if not isinstance(expected_sources, dict):
        raise RuntimeError("child source identity set is malformed")
    formal_layout = set(expected_sources) == FORMAL_CANDIDATE_FILES
    allowed_sources = FORMAL_CANDIDATE_FILES if formal_layout else EXPECTED_CANDIDATE_FILES
    if set(expected_sources) != allowed_sources:
        raise RuntimeError("child source identity set differs from the fixed candidate or formal package")
    helper_rel = ("v2/app/evidence/knowledge_core02_children/file_org_native_crash_child.py"
                  if formal_layout else "candidate/helpers/file_org_native_crash_child.py")
    manifest_rel = ("v2/app/evidence/knowledge_core02_children/product_source_pins.json"
                    if formal_layout else "candidate/contracts/product_source_pins.json")
    native_test_root = repository / ("v2/app/tests/file_organization_native"
                                     if formal_layout else "candidate/native_tests")
    if formal_layout and os.path.normcase(str(repository)) != os.path.normcase(
            r"D:\codex\zhangdeng-final-batch05-layout-redesign-implement01"):
        raise RuntimeError("formal candidate source root is not the approved product checkout")
    if Path(__file__).resolve() != (repository / Path(*helper_rel.split("/"))).resolve():
        raise RuntimeError("crash helper is not at its exact approved source path")
    for relative, expected in expected_sources.items():
        if not re.fullmatch(r"[A-Za-z0-9_./-]+", relative) or ".." in Path(relative).parts:
            raise RuntimeError("child source identity path is not a fixed relative path")
        source = repository / Path(*relative.split("/"))
        if (source.is_symlink() or not source.is_file()
                or getattr(source.lstat(), "st_file_attributes", 0) & 0x400
                or not re.fullmatch(r"[0-9a-f]{64}", str(expected))
                or _sha256(source) != expected):
            raise RuntimeError(f"child candidate source identity mismatch: {relative}")
    if supplied_identity != EXPECTED_PRODUCT_IDENTITY:
        raise RuntimeError("child product Git identity differs from the approved baseline")
    manifest_path = repository / Path(*manifest_rel.split("/"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("product", {}) != {
        "branch": "v2-final-batch05-layout-redesign-implement01",
        "commit": EXPECTED_PRODUCT_IDENTITY["HEAD"],
        "tree": EXPECTED_PRODUCT_IDENTITY["tree"],
        "parent": EXPECTED_PRODUCT_IDENTITY["parent"],
        "app_tree": EXPECTED_PRODUCT_IDENTITY["app_tree"],
        "repository": "D:/codex/zhangdeng-final-batch05-layout-redesign-implement01",
    }:
        raise RuntimeError("fixed product source manifest identity mismatch")
    product = Path(os.environ.get("ZD_PRODUCT_REPO", "")).absolute()
    expected_product = Path(r"D:\codex\zhangdeng-final-batch05-layout-redesign-implement01")
    if os.path.normcase(str(product)) != os.path.normcase(str(expected_product)):
        raise RuntimeError("child product repository path differs from the approved baseline")
    app_root = product / "v2" / "app"
    if not app_root.is_dir() or app_root.is_symlink():
        raise RuntimeError("approved product application source is unavailable")
    for relative, expected in manifest.get("source_sha256", {}).items():
        if not re.fullmatch(r"v2/app/domain/file_organization_[a-z_]+\.py", relative):
            raise RuntimeError("unexpected fixed product source path")
        module = product / Path(*relative.split("/"))
        if (module.is_symlink() or not module.is_file()
                or getattr(module.lstat(), "st_file_attributes", 0) & 0x400
                or not re.fullmatch(r"[0-9a-f]{64}", str(expected))
                or _sha256(module) != expected):
            raise RuntimeError(f"child product source identity mismatch: {relative}")
    if len(manifest.get("source_sha256", {})) != 6:
        raise RuntimeError("fixed product source manifest is incomplete")
    return repository, app_root, native_test_root, formal_layout


def _owned_root(path_text: str, marker_text: str, marker_name: str) -> Path:
    root = Path(path_text).absolute()
    marker = root / marker_name
    if not root.is_dir() or root.is_symlink() or not marker.is_file() or marker.is_symlink():
        raise RuntimeError("test-owned root or marker is missing")
    if marker.read_text(encoding="ascii") != marker_text:
        raise RuntimeError("test-owned root marker mismatch")
    current = root
    while True:
        info = current.lstat()
        if current.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
            raise RuntimeError(f"test root ancestry contains a reparse point: {current}")
        if current.parent == current:
            break
        current = current.parent
    return root


def _inside(path: Path, root: Path) -> bool:
    try:
        path.absolute().relative_to(root.absolute())
        return True
    except ValueError:
        return False


def _write_boundary(path: Path, facts: dict[str, object]) -> None:
    with path.open("x", encoding="utf-8", newline="") as stream:
        stream.write(json.dumps(facts, ensure_ascii=False, sort_keys=True) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--import-smoke", action="store_true",
                        help="verify pinned imports only; performs no file operation")
    parser.add_argument("--scenario", choices=sorted(SCENARIOS))
    parser.add_argument("--root")
    parser.add_argument("--marker")
    parser.add_argument("--case-name")
    parser.add_argument("--cross-root", default="")
    parser.add_argument("--cross-marker", default="")
    args = parser.parse_args()

    # Import smoke is a zero-filesystem contract and accepts only its single
    # fixed switch. Reject extra options before source probing or imports.
    if args.import_smoke and sys.argv[1:] != ["--import-smoke"]:
        parser.error("--import-smoke accepts no additional arguments")

    candidate_root, app_root, native_test_root, formal_layout = _verify_source_identity()

    if args.import_smoke:
        sys.path.insert(0, str(app_root))
        if formal_layout:
            sys.path.insert(0, str(native_test_root))
            from native_support import build_native_plan, read_plan_and_items, target_path
        else:
            sys.path.insert(0, str(candidate_root))
            from candidate.native_tests.native_support import build_native_plan, read_plan_and_items, target_path
        from domain.file_organization_executor import FileOrganizationExecutor
        from domain.file_organization_plan import FileOrganizationPlanner
        from domain.file_organization_store import FileOrganizationStore
        from domain.file_organization_windows import WindowsFileSystem
        print(json.dumps({
            "status": "import_smoke_passed",
            "product_identity": EXPECTED_PRODUCT_IDENTITY,
            "formal_layout": formal_layout,
            "imported": [
                "native_support.build_native_plan", "native_support.read_plan_and_items",
                "native_support.target_path", "FileOrganizationExecutor",
                "FileOrganizationPlanner", "FileOrganizationStore", "WindowsFileSystem",
            ],
            "filesystem_calls": 0,
        }, sort_keys=True))
        return 0

    if not args.scenario or not args.root or not args.marker or not args.case_name:
        parser.error("--scenario, --root, --marker, and --case-name are required outside --import-smoke")

    root = _owned_root(args.root, args.marker, ".zd-tg01-native-owned")
    if not re.fullmatch(r"crash-[0-9a-f]{32}", args.case_name):
        raise RuntimeError("case name is not a fixed-format synthetic identifier")
    case_dir = root / args.case_name
    source_dir = case_dir / "source"
    if not case_dir.is_dir() or not source_dir.is_dir() or not _inside(source_dir, root):
        raise RuntimeError("case or source directory is outside the run-owned root")

    cross_root = None
    if args.scenario in {
        "during_cross_volume_chunk", "after_temp_verify_before_publish", "after_cross_volume_publish"
    }:
        if not args.cross_root or not args.cross_marker:
            raise RuntimeError("scenario requires a separately marked second-volume root")
        cross_root = _owned_root(args.cross_root, args.cross_marker, ".zd-tg01-native-owned")
        destination_dir = cross_root / (args.case_name + "-destination")
    else:
        destination_dir = case_dir / "destination"
    if not destination_dir.is_dir() or destination_dir.is_symlink():
        raise RuntimeError("synthetic destination directory is missing")
    allowed = (root, cross_root) if cross_root else (root,)
    if not any(_inside(destination_dir, base) for base in allowed):
        raise RuntimeError("destination is outside the fixed synthetic roots")

    sys.path.insert(0, str(app_root))
    if formal_layout:
        sys.path.insert(0, str(native_test_root))
        from native_support import build_native_plan, read_plan_and_items, target_path
    else:
        sys.path.insert(0, str(candidate_root))
        from candidate.native_tests.native_support import build_native_plan, read_plan_and_items, target_path

    profile_id = "tg01-" + args.case_name.removeprefix("crash-")
    native = build_native_plan(case_dir, source_dir, destination_dir, profile_id=profile_id)
    plan, items = read_plan_and_items(native)
    if len(items) != 1 or str(items[0]["state"]) != "planned":
        raise RuntimeError("crash child requires exactly one fully planned synthetic item")
    target = target_path(native, items[0])
    # Stored JSON is validated by the product planner; decode without accepting
    # arbitrary paths from the caller.
    import json as _json
    source_parts = _json.loads(str(items[0]["source_relative_parts_json"]))
    if not isinstance(source_parts, list) or len(source_parts) != 1:
        raise RuntimeError("crash child source is not one fixed relative component")
    source = source_dir / source_parts[0]
    boundary = case_dir / ".tg01-native-crash-boundary.json"
    base_facts = {
        "scenario": args.scenario, "plan_id": native.plan_id,
        "profile_id": profile_id, "source": str(source),
        "destination": str(target), "sidecar": str(native.store.path),
    }

    if args.scenario in {"before_same_volume_move", "after_same_volume_move"}:
        original = native.fs.move_same_volume

        def move_hook(*call_args, **call_kwargs):
            if args.scenario == "before_same_volume_move":
                _write_boundary(boundary, {**base_facts, "hook": "before_same_volume_move"})
                os._exit(EXIT_AT_INJECTED_BOUNDARY)
            result = original(*call_args, **call_kwargs)
            _write_boundary(boundary, {**base_facts, "hook": "after_same_volume_move"})
            os._exit(EXIT_AT_INJECTED_BOUNDARY)

        native.fs.move_same_volume = move_hook
    elif args.scenario == "after_category_directory_create":
        original = native.fs.create_directory

        def create_hook(*call_args, **call_kwargs):
            result = original(*call_args, **call_kwargs)
            _write_boundary(boundary, {**base_facts, "hook": "after_category_directory_create"})
            os._exit(EXIT_AT_INJECTED_BOUNDARY)

        native.fs.create_directory = create_hook
    elif args.scenario == "during_cross_volume_chunk":
        original = native.fs._write_all
        fired = False

        def write_hook(*call_args, **call_kwargs):
            nonlocal fired
            result = original(*call_args, **call_kwargs)
            if not fired:
                fired = True
                _write_boundary(boundary, {**base_facts, "hook": "after_first_temp_chunk"})
                os._exit(EXIT_AT_INJECTED_BOUNDARY)
            return result

        native.fs._write_all = write_hook
    else:
        original = native.fs._set_rename

        def publish_hook(*call_args, **call_kwargs):
            if args.scenario == "after_temp_verify_before_publish":
                _write_boundary(boundary, {**base_facts, "hook": "before_temp_publish"})
                os._exit(EXIT_AT_INJECTED_BOUNDARY)
            result = original(*call_args, **call_kwargs)
            _write_boundary(boundary, {**base_facts, "hook": "after_temp_publish"})
            os._exit(EXIT_AT_INJECTED_BOUNDARY)

        native.fs._set_rename = publish_hook

    native.executor.execute(native.plan_id, native.ticket, user_confirmed=True)
    return 69  # Reaching normal completion means the requested crash boundary was missed.


if __name__ == "__main__":
    raise SystemExit(main())
