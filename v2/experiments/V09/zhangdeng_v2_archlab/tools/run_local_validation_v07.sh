#!/bin/sh
# V07 isolated regression tests. No package installation, network or user-file changes.
set -eu
cd "$(dirname "$0")/.."
mkdir -p evidence
python -m unittest discover -s tests -v > evidence/python_unittest_v07.log 2>&1
python tools/run_python_contract.py > evidence/python_contract_snapshots_v07.json 2> evidence/python_contract_v07.log
node tools/run_typescript_contract.cjs > evidence/typescript_contract_snapshots_v07.json 2> evidence/typescript_contract_v07.log
python tools/compare_snapshots.py evidence/python_contract_snapshots_v07.json evidence/typescript_contract_snapshots_v07.json > evidence/cross_language_parity_v07.log
node tools/test_preview_freshness_v07.cjs > evidence/typescript_freshness_v07.log 2>&1
if command -v tsc >/dev/null 2>&1; then
  tsc --target ES2022 --module ESNext --moduleResolution Bundler --strict --skipLibCheck --noEmit --lib ES2022,DOM tools/tauri_test_shims.d.ts tauri_rust_ts/src/state.ts tauri_rust_ts/src/main.ts > evidence/typescript_typecheck_stub_v07.log 2>&1
else
  echo 'NOT_RUN: tsc not installed' > evidence/typescript_typecheck_stub_v07.log
fi
node tools_make_browser_harness.js tauri_rust_ts/src/main.ts common/fixture.json tauri_rust_ts/src/style.css reference/tauri_frontend_browser_harness.html > evidence/frontend_transpile_v07.log 2>&1
python tests/browser_harness_check.py > evidence/browser_frontend_v07.log 2>&1
python - <<'PY'
import json,re
from pathlib import Path
log=Path('evidence/python_unittest_v07.log').read_text()
assert 'OK' in log
count=int(re.search(r'Ran (\d+) tests',log).group(1))
a=json.loads(Path('evidence/python_contract_snapshots_v07.json').read_text())
b=json.loads(Path('evidence/typescript_contract_snapshots_v07.json').read_text())
assert a==b and len(a)==19
s=Path('evidence/typescript_freshness_v07.log').read_text()
assert '8/8 PASS' in s
print(f'V07: Python {count} unit tests PASS; TS stale preview 8/8 PASS; Python/TS contracts 19/19 parity; browser PASS.')
print('C# compilation, native GUI and Windows NTFS: NOT_RUN.')
PY
