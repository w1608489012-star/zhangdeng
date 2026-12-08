from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile


REPO = Path(__file__).resolve().parents[4]
BASE = "0a07a182fc42307aaef5266ac7e0058317af8c9c"
FILES = (
    "packaging/windows/v2/Install-V2.ps1",
    "packaging/windows/v2/Uninstall-V2.ps1",
)


def parse_with_windows_powershell(path: Path) -> dict[str, object]:
    safe_path = str(path).replace("'", "''")
    script = (
        "$tokens=$null; $errors=$null; "
        f"[System.Management.Automation.Language.Parser]::ParseFile('{safe_path}',[ref]$tokens,[ref]$errors)|Out-Null; "
        "@{parserErrors=$errors.Count; errorIds=@($errors | ForEach-Object { $_.ErrorId }); "
        "lines=@($errors | ForEach-Object { $_.Extent.StartLineNumber })} | ConvertTo-Json -Compress"
    )
    encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    completed = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
        cwd=REPO,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"Windows PowerShell parser command failed: {completed.stdout}\n{completed.stderr}")
    return json.loads(completed.stdout.strip())


def main() -> int:
    evidence_root = REPO / "v2" / "construction" / "product_language_fix02" / "evidence"
    result: dict[str, object] = {
        "base_commit": BASE,
        "purpose": "RED reproduction only; historical scripts are parsed, never executed",
        "powershell_executable": subprocess.check_output(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", "$PSHOME"],
            text=True,
            encoding="utf-8",
        ).strip(),
        "files": {},
    }
    observations: dict[str, object] = result["files"]  # type: ignore[assignment]
    with tempfile.TemporaryDirectory(prefix="plf02-ps51-baseline-") as directory:
        root = Path(directory)
        for relative in FILES:
            payload = subprocess.check_output(["git", "show", f"{BASE}:{relative}"], cwd=REPO)
            path = root / Path(relative).name
            path.write_bytes(payload)
            parser = parse_with_windows_powershell(path)
            observations[relative] = {
                "baseline_bytes_sha256": hashlib.sha256(payload).hexdigest(),
                "baseline_has_utf8_bom": payload.startswith(b"\xef\xbb\xbf"),
                **parser,
            }
    result["red_expected"] = {FILES[0]: 4, FILES[1]: 3}
    result["red_observed"] = {
        path: item["parserErrors"]  # type: ignore[index]
        for path, item in observations.items()
    }
    if result["red_observed"] != result["red_expected"]:
        raise AssertionError(result)
    target = evidence_root / "ps51_baseline_red_probe.json"
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
