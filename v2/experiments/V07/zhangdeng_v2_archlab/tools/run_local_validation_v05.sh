#!/bin/sh
# V05 Linux-side checks: no installer, network, V1 data, or GitHub writes.
set -eu
cd "$(dirname "$0")/.."
mkdir -p evidence
python -m unittest discover -s tests -v > evidence/python_unittest_v05.log 2>&1
python tools/run_python_contract.py > evidence/python_contract_snapshots_v05.json 2> evidence/python_contract_v05.log
node tools/run_typescript_contract.cjs > evidence/typescript_contract_snapshots_v05.json 2> evidence/typescript_contract_v05.log
python tools/compare_snapshots.py evidence/python_contract_snapshots_v05.json evidence/typescript_contract_snapshots_v05.json > evidence/cross_language_parity_v05.log
# A Windows-only probe MUST explicitly return NOT_RUN=3 on this Linux host.
set +e
python tools/windows_ntfs_probe_v05.py > evidence/windows_ntfs_probe_linux_notrun_v05.json
status=$?
set -e
if [ "$status" -ne 3 ]; then echo "Unexpected Windows NTFS probe status on Linux: $status" >&2; exit 1; fi
python -m tools.run_durable_journal_demo > evidence/posix_durable_journal_v05.json
if command -v tsc >/dev/null 2>&1; then
 tsc --target ES2022 --module ESNext --moduleResolution Bundler --strict --skipLibCheck --noEmit --lib ES2022,DOM tools/tauri_test_shims.d.ts tauri_rust_ts/src/state.ts tauri_rust_ts/src/main.ts > evidence/typescript_typecheck_stub_v05.log 2>&1
fi
node tools_make_browser_harness.js tauri_rust_ts/src/main.ts common/fixture.json tauri_rust_ts/src/style.css reference/tauri_frontend_browser_harness.html > evidence/frontend_transpile_v05.log 2>&1
python tests/browser_harness_check.py > evidence/browser_frontend_v05.log 2>&1
python - <<'PY'
from pathlib import Path
import json,re
p=Path('evidence/python_unittest_v05.log').read_text()
assert 'OK' in p
n=int(re.search(r'Ran (\d+) tests',p).group(1))
pys=json.loads(Path('evidence/python_contract_snapshots_v05.json').read_text())
win=json.loads(Path('evidence/windows_ntfs_probe_linux_notrun_v05.json').read_text())
assert win['status']=='NOT_RUN'
print(f'V05: {n} automated tests PASS; Python/TypeScript parity: {len(pys)} identical case snapshots; browser regression PASS.')
print('Linux/POSIX temporary-file journal tests PASS; Windows NTFS / WinUI / Qt GUI / Tauri native / PowerShell: NOT RUN.')
PY
