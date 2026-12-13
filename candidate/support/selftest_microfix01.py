"""Safe structural and argument-contract checks for MICROFIX01 helpers."""
from __future__ import annotations

import contextlib
import ctypes
from ctypes import wintypes
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE_ROOT = ROOT / "evidence" / "microfix01_selftests"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"could not load candidate helper: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> dict[str, object]:
    identity = {
        "HEAD": "bd95b204bd07f3ff225e1f6ab881805b7fc9f3f8",
        "tree": "25fa3bf5b5d0da25950f49086d28e1ea5d0e76ea",
        "parent": "cc6a42ac2105b95cbec4724f590dc262d2968141",
        "app_tree": "eb2eeafba489b27647fdec42fa2ce5938899efdd",
    }
    candidate_files = (
        "candidate/native_tests/test_file_organization_native_windows_candidate.py",
        "candidate/native_tests/native_support.py",
        "candidate/helpers/file_org_native_crash_child.py",
        "candidate/helpers/file_org_junction_child.py",
        "candidate/contracts/product_source_pins.json",
    )
    source_map = {
        rel: hashlib.sha256((ROOT / Path(*rel.split("/"))).read_bytes()).hexdigest()
        for rel in candidate_files
    }
    old_env = dict(os.environ)
    os.environ.update({
        "ZD_TG01_NATIVE_SOURCE_ROOT": str(ROOT),
        "ZD_TG01_NATIVE_SOURCE_SHA256_JSON": json.dumps(source_map, sort_keys=True, separators=(",", ":")),
        "ZD_TG01_PRODUCT_IDENTITY_JSON": json.dumps(identity, sort_keys=True, separators=(",", ":")),
        "ZD_PRODUCT_REPO": r"D:\\codex\\zhangdeng-final-batch05-layout-redesign-implement01",
    })
    junction = _load("tg01_microfix_junction", ROOT / "candidate/helpers/file_org_junction_child.py")
    native = _load("tg01_microfix_native", ROOT / "candidate/helpers/file_org_native_crash_child.py")
    checks: list[dict[str, object]] = []

    def record(name: str, passed: bool, observed: object) -> None:
        checks.append({"check": name, "status": "PASS" if passed else "FAIL", "observed": observed})

    target = Path(r"C:\TG01-SYNTHETIC\target")
    buffer = junction._mount_point_buffer(target)
    tag, data_length, reserved, sub_offset, sub_length, print_offset, print_length = (
        __import__("struct").unpack_from("<IHHHHHH", buffer)
    )
    header_size = 16
    sub_end = header_size + sub_offset + sub_length
    print_end = header_size + print_offset + print_length
    layout_ok = (
        tag == junction.IO_REPARSE_TAG_MOUNT_POINT
        and reserved == 0
        and data_length == len(buffer) - 8
        and len(buffer) == 8 + data_length
        and sub_offset == 0
        and print_offset == sub_length + 2
        and buffer[sub_end:sub_end + 2] == b"\x00\x00"
        and buffer[print_end:print_end + 2] == b"\x00\x00"
        and print_end + 2 == len(buffer)
    )
    record("mount-point structure lengths and both UTF-16 terminators", layout_ok, {
        "tag": f"0x{tag:08x}", "data_length": data_length, "buffer_length": len(buffer),
        "substitute_offset": sub_offset, "substitute_length": sub_length,
        "print_offset": print_offset, "print_length": print_length,
        "substitute_terminator": buffer[sub_end:sub_end + 2].hex(),
        "print_terminator": buffer[print_end:print_end + 2].hex(),
    })

    api_calls: list[dict[str, object]] = []

    class FakeKernel:
        @staticmethod
        def DeviceIoControl(*args):
            returned_ptr = ctypes.cast(args[6], ctypes.POINTER(wintypes.DWORD))
            before = int(returned_ptr.contents.value)
            returned_ptr.contents.value = 13
            api_calls.append({
                "argument_count": len(args), "control_code": int(args[1]),
                "output_buffer": args[4], "output_size": int(args[5]),
                "bytes_returned_argument_present": args[6] is not None,
                "bytes_returned_initial": before,
                "bytes_returned_after_fake_call": int(returned_ptr.contents.value),
                "overlapped": args[7],
            })
            return 1

    input_buffer = ctypes.create_string_buffer(buffer)
    junction._set_reparse_point(FakeKernel(), ctypes.c_void_p(17), input_buffer, len(buffer))
    call = api_calls[0]
    record("synchronous DeviceIoControl lpBytesReturned ABI argument", (
        call["argument_count"] == 8
        and call["control_code"] == junction.FSCTL_SET_REPARSE_POINT
        and call["output_buffer"] is None
        and call["output_size"] == 0
        and call["bytes_returned_argument_present"]
        and call["bytes_returned_initial"] == 0
        and call["bytes_returned_after_fake_call"] == 13
        and call["overlapped"] is None
    ), call)

    rejected = []
    original_verify = native._verify_source_identity
    original_argv = list(sys.argv)
    def forbidden_identity_probe():
        raise AssertionError("import-smoke arguments must be rejected before source probing")
    native._verify_source_identity = forbidden_identity_probe
    for extra in (
        ["--scenario", "before_same_volume_move"],
        ["--root", r"C:\outside"],
        ["--case-name", "crash-" + "a" * 32],
        ["--cross-root", r"D:\outside"],
        ["--cross-marker", "a" * 32],
    ):
        native.sys.argv = [str(ROOT / "candidate/helpers/file_org_native_crash_child.py"),
                           "--import-smoke", *extra]
        stderr = io.StringIO()
        try:
            with contextlib.redirect_stderr(stderr):
                native.main()
            exit_code = 0
        except SystemExit as exc:
            exit_code = int(exc.code or 0)
        rejected.append({"argv": native.sys.argv[1:], "exit_code": exit_code,
                         "error_mentions_import_smoke": "--import-smoke accepts no additional arguments" in stderr.getvalue()})
    native._verify_source_identity = original_verify
    sys.argv[:] = original_argv
    parser_refusal_ok = all(
        item["exit_code"] == 2 and item["error_mentions_import_smoke"] for item in rejected
    )
    record("import-smoke rejects directory, scenario and file-operation arguments before identity probing",
           parser_refusal_ok, rejected)
    os.environ.clear()
    os.environ.update(old_env)

    status = "PASS" if all(item["status"] == "PASS" for item in checks) else "FAIL"
    run_id = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + uuid.uuid4().hex[:8]
    run_dir = EVIDENCE_ROOT / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    result = {
        "status": status,
        "test_type": "isolated candidate helper contract self-test; no product/file operation",
        "python": sys.executable,
        "checks": checks,
        "native_api_called": False,
        "filesystem_calls_by_import_smoke_tests": 0,
        "import_smoke_rejections": rejected,
        "evidence_directory": str(run_dir),
    }
    out = run_dir / "microfix01_selftest.json"
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if status != "PASS":
        raise RuntimeError(f"MICROFIX01 self-test failed; evidence: {out}")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2, ensure_ascii=False))
