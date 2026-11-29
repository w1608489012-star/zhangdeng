"""Verify the standalone prototype against the stable catalog using Edge headless."""
from __future__ import annotations

import html
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import hashlib
import tempfile

from build_v014 import catalog_data

ROOT = Path(__file__).resolve().parents[3]
PROTOTYPE = ROOT / "v2/design-research/prototypes/zhangdeng-v2-four-dimensional-v14.html"
EVIDENCE = ROOT / "v2/design-research/evidence"
EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")


def main() -> int:
    groups = catalog_data()
    source = PROTOTYPE.read_text(encoding="utf-8")
    if len(groups) != 9 or sum(len(group["items"]) for group in groups) != 43:
        raise SystemExit("catalog identity mismatch")
    ids = [item["id"] for group in groups for item in group["items"]]
    if len(set(ids)) != 43:
        raise SystemExit("duplicate stable UI ID")
    if not EDGE.is_file():
        raise SystemExit("Edge unavailable; prototype browser validation BLOCKED")
    script_match = re.search(r"<script>(.*?)</script>", source, re.S)
    node = shutil.which("node")
    if not script_match or not node:
        raise SystemExit("prototype script or Node syntax checker unavailable")
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".js", delete=False) as temp_script:
        temp_script.write(script_match.group(1))
        script_path = Path(temp_script.name)
    syntax = subprocess.run([node, "--check", str(script_path)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15)
    script_path.unlink(missing_ok=True)

    url = PROTOTYPE.as_uri() + "?theme=sky&density=standard#test"
    with tempfile.TemporaryDirectory(prefix="zd-v014-edge-") as profile:
        command = [
            str(EDGE), "--headless=new", "--disable-gpu", "--no-first-run",
            "--no-default-browser-check", "--disable-extensions", "--dump-dom",
            "--virtual-time-budget=6000", f"--user-data-dir={profile}", url,
        ]
        result = subprocess.run(command, capture_output=True, timeout=45, check=False)
    stdout = result.stdout.decode("utf-8", errors="replace")
    stderr = result.stderr.decode("utf-8", errors="replace")
    # Attribute order can change between Chromium versions.
    count = re.search(r'data-regression="([0-9]+/[0-9]+)"', stdout)
    details = re.search(r'data-regression-details="([^"]*)"', stdout)
    runtime_error = re.search(r'data-regression-error="([^"]*)"', stdout)
    cases: list[dict[str, object]] = []
    if count and details:
        try:
            cases = json.loads(html.unescape(details.group(1)))
        except (json.JSONDecodeError, TypeError):
            cases = []
    screenshot_results: list[dict[str, object]] = []
    for width, height in ((900, 650), (1366, 768)):
        for theme in ("sky", "night"):
            for density in ("standard", "compact"):
                image = EVIDENCE / f"prototype-{width}x{height}-{theme}-{density}.png"
                capture_url = PROTOTYPE.as_uri() + f"?theme={theme}&density={density}"
                with tempfile.TemporaryDirectory(prefix="zd-v014-capture-") as profile:
                    capture = subprocess.run(
                        [str(EDGE), "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--disable-extensions", f"--window-size={width},{height}", "--force-device-scale-factor=1", "--virtual-time-budget=1800", f"--screenshot={image}", f"--user-data-dir={profile}", capture_url],
                        capture_output=True,
                        timeout=30,
                        check=False,
                    )
                dimensions = None
                if image.is_file():
                    payload = image.read_bytes()
                    if payload[:8] == b"\x89PNG\r\n\x1a\n":
                        dimensions = list(struct.unpack(">II", payload[16:24]))
                screenshot_results.append({
                    "window_requested": [width, height],
                    "theme": theme,
                    "density": density,
                    "exit_code": capture.returncode,
                    "png_dimensions": dimensions,
                    "sha256": hashlib.sha256(image.read_bytes()).hexdigest() if image.is_file() else None,
                    "file": image.relative_to(ROOT).as_posix() if image.is_file() else None,
                })
    summary = {
        "browser": "Microsoft Edge headless; local standalone prototype only",
        "javascript_syntax_exit_code": syntax.returncode,
        "javascript_syntax_error": syntax.stderr[-1600:] if syntax.returncode else "",
        "source": "v2/design-research/prototypes/zhangdeng-v2-four-dimensional-v14.html",
        "stable_ui_ids": 43,
        "catalog_groups": 9,
        "result_count": count.group(1) if count else None,
        "runtime_error": html.unescape(runtime_error.group(1)).replace(str(ROOT), "<WORKTREE>") if runtime_error else "",
        "case_count": len(cases),
        "pass_count": sum(bool(item.get("pass")) for item in cases),
        "failures": [item["name"] for item in cases if not item.get("pass")],
        "cases": cases,
        "prototype_capture_count": sum(item["file"] is not None and item["exit_code"] == 0 for item in screenshot_results),
        "prototype_captures": screenshot_results,
        "process_exit_code": result.returncode,
        "browser_error": stderr[-1200:] if result.returncode or not count else "",
        "document_head": stdout[:1600].replace(str(ROOT), "<WORKTREE>") if not count else "",
        "document_tail": stdout[-2200:].replace(str(ROOT), "<WORKTREE>") if not count else "",
        "real_visible_windows_gui": "NOT_RUN",
    }
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    (EVIDENCE / "v014-prototype-regression.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Prototype regression {summary['result_count'] or 'NO RESULT'}: {summary['pass_count']}/{summary['case_count']} PASS")
    if summary["failures"]:
        print("Failures: " + ", ".join(str(x) for x in summary["failures"]))
    return 0 if cases and summary["pass_count"] == summary["case_count"] and result.returncode == 0 and syntax.returncode == 0 and summary["prototype_capture_count"] == 8 else 1


if __name__ == "__main__":
    raise SystemExit(main())
