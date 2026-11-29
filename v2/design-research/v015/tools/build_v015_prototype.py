"""Build and validate the standalone V0.15 HTML design candidate in Edge headless."""
from __future__ import annotations

import hashlib
import html
import json
import re
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
BASE = ROOT / "v2/design-research/v015"
TEMPLATE = BASE / "prototypes/zhangdeng-v2-four-dimensional-v15.template.html"
OUTPUT = ROOT / "v2/design-research/prototypes/zhangdeng-v2-four-dimensional-v15.html"
EVIDENCE = BASE / "evidence/prototype"
EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")


def catalog_json() -> str:
    import sys

    sys.path.insert(0, str(ROOT / "v2/design-research/tools"))
    from build_v014 import catalog_data

    data = catalog_data()
    ids = [item["id"] for group in data for item in group["items"]]
    if len(data) != 9 or len(ids) != 43 or len(set(ids)) != 43:
        raise SystemExit("Stable catalog mismatch: expected 9 groups and 43 unique IDs")
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def css_tokens() -> str:
    tokens = json.loads((BASE / "design-system/tokens.json").read_text(encoding="utf-8"))

    def declarations(theme: dict[str, str]) -> str:
        names = {
            "canvas": "canvas", "railSurface": "rail", "surface": "surface", "surfaceRaised": "raised",
            "ink": "ink", "mutedInk": "muted", "primary": "primary", "onPrimary": "on-primary", "onDanger": "on-danger",
            "brandRed": "red", "brandGold": "gold", "border": "border", "focus": "focus",
            "success": "success", "successSurface": "success-surface", "warning": "warning",
            "warningSurface": "warning-surface", "danger": "danger", "dangerSurface": "danger-surface",
            "info": "info", "infoSurface": "info-surface",
        }
        return ";".join(f"--{names[key]}:{value}" for key, value in theme.items() if key in names)

    sky = declarations(tokens["theme"]["sky"])
    night = declarations(tokens["theme"]["night"])
    return f":root[data-theme=sky]{{{sky}}}\n:root[data-theme=night]{{{night}}}"


def build() -> None:
    template = TEMPLATE.read_text(encoding="utf-8")
    output = template.replace("__V015_CSS_TOKENS__", css_tokens()).replace("__V015_CATALOG__", catalog_json())
    if "__V015_" in output:
        raise SystemExit("Unresolved prototype template marker")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(output, encoding="utf-8", newline="\n")


def edge_json(url: str, width: int = 1366, height: int = 900) -> tuple[int, str, str]:
    with tempfile.TemporaryDirectory(prefix="zd-v015-edge-") as profile:
        result = subprocess.run(
            [str(EDGE), "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
             "--disable-extensions", "--dump-dom", f"--window-size={width},{height}", "--force-device-scale-factor=1",
             "--virtual-time-budget=4000", f"--user-data-dir={profile}", url],
            capture_output=True, timeout=40, check=False,
        )
    return result.returncode, result.stdout.decode("utf-8", "replace"), result.stderr.decode("utf-8", "replace")


def main() -> int:
    build()
    if not EDGE.is_file():
        raise SystemExit("Microsoft Edge not found; prototype browser verification BLOCKED")
    node = shutil.which("node")
    source = OUTPUT.read_text(encoding="utf-8")
    match = re.search(r"<script>(.*?)</script>", source, re.S)
    if not node or not match:
        raise SystemExit("Node or inline prototype script is unavailable")
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".js", delete=False) as file:
        file.write(match.group(1))
        script_path = Path(file.name)
    syntax = subprocess.run([node, "--check", str(script_path)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
    script_path.unlink(missing_ok=True)
    if syntax.returncode:
        raise SystemExit(syntax.stderr)

    code, stdout, stderr = edge_json(OUTPUT.as_uri() + "#test")
    count_match = re.search(r'data-regression="([0-9]+/[0-9]+)"', stdout)
    detail_match = re.search(r'data-regression-details="([^"]*)"', stdout)
    ids_match = re.search(r'data-stable-ids="([0-9]+)"', stdout)
    cases = []
    if detail_match:
        try:
            cases = json.loads(html.unescape(detail_match.group(1)))
        except json.JSONDecodeError:
            cases = []
    if code or not count_match or not cases or any(not item.get("pass") for item in cases) or not ids_match or ids_match.group(1) != "43":
        print(stdout[-3000:])
        print(stderr[-2000:])
        raise SystemExit("V0.15 HTML interaction checks failed")

    captures = []
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    for width, height in ((900, 650), (1366, 768), (1920, 1080)):
        for theme in ("sky", "night"):
            for density in ("standard", "compact"):
                image = EVIDENCE / f"v015-{width}x{height}-{theme}-{density}.png"
                with tempfile.TemporaryDirectory(prefix="zd-v015-shot-") as profile:
                    shot = subprocess.run(
                        [str(EDGE), "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
                         "--disable-extensions", f"--window-size={width},{height}", "--force-device-scale-factor=1",
                         "--virtual-time-budget=1800", f"--screenshot={image}", f"--user-data-dir={profile}",
                         OUTPUT.as_uri() + f"?theme={theme}&density={density}"],
                        capture_output=True, timeout=35, check=False,
                    )
                dimensions = None
                if image.is_file() and image.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n":
                    dimensions = list(struct.unpack(">II", image.read_bytes()[16:24]))
                if shot.returncode or dimensions != [width, height]:
                    raise SystemExit(f"Capture failed: {width}x{height} {theme}/{density}: {dimensions}")
                captures.append({"window_requested_px": [width, height], "theme": theme, "density": density,
                                 "rendering": "Edge headless HTML prototype; not a Windows app screenshot",
                                 "png_dimensions": dimensions, "sha256": hashlib.sha256(image.read_bytes()).hexdigest(),
                                 "file": image.relative_to(ROOT).as_posix()})
    summary = {
        "status": "PASS for offline HTML prototype interaction and capture only",
        "source": OUTPUT.relative_to(ROOT).as_posix(), "browser": "Microsoft Edge headless",
        "catalog_ids": 43, "interaction_cases": cases, "interaction_result": count_match.group(1),
        "capture_count": len(captures), "captures": captures,
        "real_windows_qml": "NOT_RUN", "real_windows_dpi": "NOT_RUN",
    }
    summary_path = EVIDENCE / "prototype-validation.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"V0.15 prototype {count_match.group(1)}; captures {len(captures)}/12; output {OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
