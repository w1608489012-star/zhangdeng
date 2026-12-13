from __future__ import annotations
import hashlib, json, subprocess
from pathlib import Path
REPO=Path(r"D:\codex\zhangdeng-final-batch05-layout-redesign-implement01")
EXPECTED={"head":"bd95b204bd07f3ff225e1f6ab881805b7fc9f3f8","tree":"25fa3bf5b5d0da25950f49086d28e1ea5d0e76ea","parent":"cc6a42ac2105b95cbec4724f590dc262d2968141","app_tree":"eb2eeafba489b27647fdec42fa2ce5938899efdd"}
def git(*args): return subprocess.check_output(["git","-C",str(REPO),*args], text=True).strip()
def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""): h.update(chunk)
    return h.hexdigest()
def canonical_runner(path):
    text=path.read_text(encoding="utf-8")
    import re
    norm,n=re.subn(r'(?m)^EXPECTED_CATALOG_SHA256 = "[0-9a-fA-F_]+"$', 'EXPECTED_CATALOG_SHA256 = "__CATALOG_SHA256__"', text, count=1)
    if n!=1: raise RuntimeError(f"canonical anchor count={n}")
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()
actual={"head":git("rev-parse","HEAD"),"tree":git("rev-parse","HEAD^{tree}"),"parent":git("rev-parse","HEAD^"),"app_tree":git("rev-parse","HEAD:v2/app")}
if actual!=EXPECTED: raise SystemExit(f"baseline identity mismatch: {actual}")
if git("status","--porcelain"): raise SystemExit("product worktree is not clean")
cat=json.loads((REPO/"v2/tools/test_scopes.json").read_text(encoding="utf-8"))
nodes=json.loads((REPO/"v2/tools/approved_nodes.json").read_text(encoding="utf-8"))["scopes"]
approved=[n for n,s in cat["scopes"].items() if s["execution"]=="approved"]
static=[n for n,s in cat["scopes"].items() if s["execution"]=="static_only"]
if set(approved)|set(static)!=set(cat["scopes"]): raise SystemExit("unknown execution mode")
if set(nodes)!=set(cat["scopes"]): raise SystemExit("approved_nodes scope keys differ")
if sum(len(nodes[n]) for n in approved)!=380: raise SystemExit("approved node total drift")
if sum(len(nodes[n]) for n in static)!=1002: raise SystemExit("static node total drift")
runner=REPO/"v2/tools/test_runner.py"
if canonical_runner(runner)!="17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534": raise SystemExit("runner canonical hash drift")
rows=[]; external=[]
for mode,names in (("approved",approved),("static_only",static)):
    refs=0; mismatched_scopes=set(); mismatched_files=set(); total_refs=0
    for name in names:
        scope=cat["scopes"][name]
        for key,want in scope["source_sha256"].items():
            total_refs+=1
            if key.startswith("@v09/"):
                external.append({"scope":name,"path":key,"expected":want,"status":"external_source_unverified_not_read"})
                continue
            p=REPO/Path(*key.split("/"))
            if not p.is_file():
                rows.append({"scope":name,"path":key,"expected":want,"actual":None,"status":"missing"})
                refs+=1;mismatched_scopes.add(name);mismatched_files.add(key);continue
            actual_hash=canonical_runner(p) if key=="v2/tools/test_runner.py" else sha(p)
            if actual_hash!=want:
                rows.append({"scope":name,"path":key,"expected":want,"actual":actual_hash,"status":"mismatch"})
                refs+=1;mismatched_scopes.add(name);mismatched_files.add(key)
print(json.dumps({"identity":actual,"branch":git("branch","--show-current"),"worktree":"clean","approved_scope_count":len(approved),"approved_node_count":sum(len(nodes[n]) for n in approved),"static_scope_count":len(static),"static_node_count":sum(len(nodes[n]) for n in static),"approved_pin_reference_count":sum(len(cat["scopes"][n]["source_sha256"]) for n in approved),"static_pin_reference_count":sum(len(cat["scopes"][n]["source_sha256"]) for n in static),"runner_canonical_sha256":canonical_runner(runner),"approved_pin_differences":rows,"external_unverified_pins":external},indent=2,sort_keys=True))

