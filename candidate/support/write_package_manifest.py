from __future__ import annotations
import hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/"SHA256SUMS.txt"
EXCLUDE={"SHA256SUMS.txt","DELIVERY_SHA256SUMS.txt","FINAL_BATCH05_FILE_ORGANIZATION_TEST_GOVERNANCE01.zip","FINAL_BATCH05_FILE_ORGANIZATION_TEST_GOVERNANCE01.bundle"}
rows=[]
for path in sorted(ROOT.rglob("*")):
    if ".git" in path.parts or not path.is_file() or path.name in EXCLUDE:
        continue
    if any(part in {"__pycache__", ".pytest_cache"} for part in path.parts):
        continue
    if path.is_symlink():
        raise SystemExit(f"refusing reparse/symlink in package: {path}")
    digest=hashlib.sha256(path.read_bytes()).hexdigest()
    rows.append(f"{digest}  {path.relative_to(ROOT).as_posix()}")
OUT.write_text("\n".join(rows)+"\n",encoding="utf-8")
print(f"manifest_entries={len(rows)}")
