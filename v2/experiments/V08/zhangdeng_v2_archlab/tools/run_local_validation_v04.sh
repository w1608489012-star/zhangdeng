#!/bin/sh
# Independent V04 laboratory: writes only within this lab and disposable POSIX roots.
# No package installation, no network, no V1 database, no GitHub modification.
set -eu
cd "$(dirname "$0")/.."
mkdir -p evidence
python -m unittest discover -s tests -v > evidence/python_unittest_v04.log 2>&1
python tools/run_python_contract.py > evidence/python_contract_snapshots.json 2> evidence/python_contract_v04.log
node tools/run_typescript_contract.cjs > evidence/typescript_contract_snapshots.json 2> evidence/typescript_contract_v04.log
python tools/compare_snapshots.py evidence/python_contract_snapshots.json evidence/typescript_contract_snapshots.json > evidence/cross_language_parity_v04.log
tsc --target ES2022 --module ESNext --moduleResolution Bundler --strict --skipLibCheck --noEmit --lib ES2022,DOM tools/tauri_test_shims.d.ts tauri_rust_ts/src/state.ts tauri_rust_ts/src/main.ts > evidence/typescript_typecheck_stub_v04.log 2>&1
node tools_make_browser_harness.js tauri_rust_ts/src/main.ts common/fixture.json tauri_rust_ts/src/style.css reference/tauri_frontend_browser_harness.html > evidence/frontend_transpile_v04.log 2>&1
python tests/browser_harness_check.py > evidence/browser_frontend_v04.log 2>&1
python -m tools.run_durable_journal_demo > evidence/posix_durable_journal_v04.json
python - <<'PY'
from pathlib import Path
import json,re
p=Path('evidence/python_unittest_v04.log').read_text()
unit=int(re.search(r'Ran (\d+) tests',p).group(1))
snaps=json.loads(Path('evidence/python_contract_snapshots.json').read_text())
print(f'V04: {unit} tests PASS; Python/TypeScript parity: {len(snaps)} same cases; Chromium frontend PASS.')
print('POSIX disposable journal: hard-crash and recovered state verified. Native Qt/WinUI/Tauri/C#/.NET/Windows/NTFS: NOT RUN.')
PY
