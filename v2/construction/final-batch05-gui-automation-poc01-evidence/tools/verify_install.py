# -*- coding: utf-8 -*-
import json
import subprocess
from pathlib import Path

poc = r"C:\Users\16084\agent-tools\batch05-poc01-venv\Scripts\python.exe"
official = r"D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe"
uat = r"D:\codex\zhangdeng-v2-win11-uat01\.venv-win11-uat\Scripts\python.exe"
out_dir = Path(r"C:\Users\16084\agent-tools\batch05-poc01")


def run(exe, args):
    r = subprocess.run([exe] + args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return {"rc": r.returncode, "stdout": r.stdout, "stderr": r.stderr}


report = {}
report["poc_pywinauto"] = run(poc, ["-c", "import sys,pywinauto,pathlib; print(sys.executable); print(pywinauto.__version__); print(pathlib.Path(pywinauto.__file__).resolve())"])
report["poc_pip_show"] = run(poc, ["-m", "pip", "show", "pywinauto"])
report["poc_pip_freeze"] = run(poc, ["-m", "pip", "freeze"])

meta = {}
base = Path(r"C:\Users\16084\agent-tools\batch05-poc01-venv\Lib\site-packages")
for p in sorted(base.glob("pywinauto-*.dist-info/*")):
    meta[str(p)] = p.stat().st_size
    if p.name.upper() in {"LICENSE", "LICENSE.TXT", "LICENCE", "METADATA"}:
        text = p.read_text(encoding="utf-8", errors="replace")
        meta[p.name + "_head"] = text[:2500]
report["metadata_files"] = meta

# also package license if any
for p in base.glob("pywinauto/**/LICENSE*"):
    report.setdefault("pkg_license_files", []).append(str(p))

probe = "import importlib.util,sys; s=importlib.util.find_spec('pywinauto'); print(sys.executable); print('FOUND' if s else 'MISSING'); print((s.origin if s else '') or '')"
report["official_spec"] = run(official, ["-c", probe])
report["official_pip_show"] = run(official, ["-m", "pip", "show", "pywinauto"])
report["uat_spec"] = run(uat, ["-c", probe])
report["uat_pip_show"] = run(uat, ["-m", "pip", "show", "pywinauto"])

path = out_dir / "install-verification.json"
path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print("WROTE", path)
for k in ("poc_pywinauto", "poc_pip_show", "poc_pip_freeze", "official_spec", "official_pip_show", "uat_spec", "uat_pip_show"):
    print("====", k)
    print(report[k]["stdout"] or report[k]["stderr"])
print("META KEYS", list(meta)[:20])
if "METADATA_head" in meta:
    print("METADATA_HEAD")
    print(meta["METADATA_head"][:1500])
if "LICENSE_head" in meta:
    print("LICENSE_HEAD")
    print(meta["LICENSE_head"][:800])
