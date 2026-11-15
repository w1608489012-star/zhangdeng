#!/bin/sh
# V06 isolated laboratory validation. No package install, network, V1 or Git operations.
set -eu
cd "$(dirname "$0")/.."
mkdir -p evidence
python -m unittest discover -s tests -v > evidence/python_unittest_v06.log 2>&1
python tools/run_python_contract.py > evidence/python_contract_snapshots_v06.json 2> evidence/python_contract_v06.log
node tools/run_typescript_contract.cjs > evidence/typescript_contract_snapshots_v06.json 2> evidence/typescript_contract_v06.log
python tools/compare_snapshots.py evidence/python_contract_snapshots_v06.json evidence/typescript_contract_snapshots_v06.json > evidence/cross_language_parity_v06.log
if command -v tsc >/dev/null 2>&1; then
 tsc --target ES2022 --module ESNext --moduleResolution Bundler --strict --skipLibCheck --noEmit --lib ES2022,DOM tools/tauri_test_shims.d.ts tauri_rust_ts/src/state.ts tauri_rust_ts/src/main.ts > evidence/typescript_typecheck_stub_v06.log 2>&1
else
 echo 'NOT_RUN: tsc not installed' > evidence/typescript_typecheck_stub_v06.log
fi
node tools_make_browser_harness.js tauri_rust_ts/src/main.ts common/fixture.json tauri_rust_ts/src/style.css reference/tauri_frontend_browser_harness.html > evidence/frontend_transpile_v06.log 2>&1
python tests/browser_harness_check.py > evidence/browser_frontend_v06.log 2>&1
python - <<'PY'
import json,re
from pathlib import Path
log=Path('evidence/python_unittest_v06.log').read_text()
assert 'OK' in log
n=int(re.search(r'Ran (\d+) tests',log).group(1))
a=json.loads(Path('evidence/python_contract_snapshots_v06.json').read_text())
b=json.loads(Path('evidence/typescript_contract_snapshots_v06.json').read_text())
assert a==b and len(a)==19
print(f'V06: Python {n} tests PASS; Python/TypeScript 19/19 identical scenarios; browser front-end PASS.')
print('C# runner, WinUI, Qt, Tauri native and Windows NTFS: NOT_RUN (Linux environment).')
PY
