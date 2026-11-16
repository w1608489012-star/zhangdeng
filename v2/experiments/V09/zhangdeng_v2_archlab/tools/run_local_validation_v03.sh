#!/bin/sh
# Research only. Never use user data. Linux/POSIX file spike writes only to its self-created TemporaryDirectory.
set -eu
cd "$(dirname "$0")/.."
mkdir -p evidence
python -m unittest discover -s tests -v > evidence/python_unittest_v03.log 2>&1
python tools/run_python_contract.py > evidence/python_contract_snapshots.json 2> evidence/python_contract_v03.log
node tools/run_typescript_contract.cjs > evidence/typescript_contract_snapshots.json 2> evidence/typescript_contract_v03.log
python tools/compare_snapshots.py evidence/python_contract_snapshots.json evidence/typescript_contract_snapshots.json > evidence/cross_language_parity_v03.log
tsc --target ES2022 --module ESNext --moduleResolution Bundler --strict --skipLibCheck --noEmit --lib ES2022,DOM tools/tauri_test_shims.d.ts tauri_rust_ts/src/state.ts tauri_rust_ts/src/main.ts > evidence/typescript_typecheck_stub_v03.log 2>&1
node tools_make_browser_harness.js tauri_rust_ts/src/main.ts common/fixture.json tauri_rust_ts/src/style.css reference/tauri_frontend_browser_harness.html > evidence/frontend_transpile_v03.log 2>&1
python tests/browser_harness_check.py > evidence/browser_frontend_v03.log 2>&1
# The following test does NOT use any user-provided path or V1 file.
python tools/run_sandbox_demo.py > evidence/posix_sandbox_fs_v03.json
python - <<'PY'
from pathlib import Path
import json,re
p=Path('evidence/python_unittest_v03.log').read_text()
unit=int(re.search(r'Ran (\d+) tests',p).group(1))
snap=json.loads(Path('evidence/python_contract_snapshots.json').read_text())
print(f'V03 local: {unit} unittest methods PASS; {len(snap)} Python/TS common scenarios match; browser harness PASS')
print('POSIX sandbox real file effects PASS. Native Qt/WinUI/Tauri/C# compiler/Rust/Windows 11/NTFS: NOT RUN')
PY
