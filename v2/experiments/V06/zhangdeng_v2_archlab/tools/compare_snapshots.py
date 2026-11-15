"""Compare Python, TypeScript, and optional C# snapshot files semantically, not bytewise."""
import json,sys
from pathlib import Path
files=[Path(x) for x in sys.argv[1:]]
if len(files)<2:
    raise SystemExit("usage: python compare_snapshots.py python.json ts.json [csharp.json]")
results=[json.loads(f.read_text(encoding='utf-8-sig')) for f in files]
base=results[0]
for path, r in zip(files[1:],results[1:]):
    if len(base)!=len(r):raise SystemExit(f"FAIL {path}: case count {len(r)} != {len(base)}")
    for i,(a,b) in enumerate(zip(base,r)):
        if a!=b:
            import difflib
            x=json.dumps(a,ensure_ascii=False,indent=2,sort_keys=True).splitlines()
            y=json.dumps(b,ensure_ascii=False,indent=2,sort_keys=True).splitlines()
            print('\n'.join(difflib.unified_diff(x,y,fromfile=str(files[0]),tofile=str(path))))
            raise SystemExit(f"FAIL {path} case {a['id']}")
print(f"PASS: {len(base)} identical scenarios across {len(files)} independent model runners: "+', '.join(x.name for x in files))
