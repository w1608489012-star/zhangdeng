"""Fixed-choice real-process crash helper for run-owned NTFS test cases only."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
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
    parser.add_argument("--scenario", required=True, choices=sorted(SCENARIOS))
    parser.add_argument("--root", required=True)
    parser.add_argument("--marker", required=True)
    parser.add_argument("--case-name", required=True)
    parser.add_argument("--cross-root", default="")
    parser.add_argument("--cross-marker", default="")
    args = parser.parse_args()

    root = _owned_root(args.root, args.marker, ".zd-tg01-native-owned")
    expected_prefix = "crash-"
    if (not args.case_name.startswith(expected_prefix)
            or len(args.case_name) != len(expected_prefix) + 32
            or any(ch not in "0123456789abcdef" for ch in args.case_name[len(expected_prefix):])):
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

    app_root = Path(os.environ.get("ZD_PRODUCT_REPO", "")) / "v2" / "app"
    candidate_root = Path(__file__).resolve().parents[1]
    if not app_root.is_dir():
        raise RuntimeError("product application source is missing")
    sys.path.insert(0, str(app_root))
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
