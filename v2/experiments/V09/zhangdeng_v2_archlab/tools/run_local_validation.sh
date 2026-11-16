#!/bin/sh
# Isolated prototype validation; never downloads dependencies or touches V1.
set -eu
cd "$(dirname "$0")/.."
mkdir -p evidence
python -m unittest discover -s tests -v > evidence/python_unittest_v02.log 2>&1
python tools/run_python_contract.py > evidence/python_contract_snapshots.json 2> evidence/python_contract_v02.log
node tools/run_typescript_contract.cjs > evidence/typescript_contract_snapshots.json 2> evidence/typescript_contract_v02.log
python tools/compare_snapshots.py evidence/python_contract_snapshots.json evidence/typescript_contract_snapshots.json > evidence/cross_language_parity_v02.log
# Strict TS typecheck against test-only API declarations (not installed native Tauri dependencies).
tsc --target ES2022 --module ESNext --moduleResolution Bundler --strict --skipLibCheck --noEmit --lib ES2022,DOM tools/tauri_test_shims.d.ts tauri_rust_ts/src/state.ts tauri_rust_ts/src/main.ts > evidence/typescript_typecheck_stub_v02.log 2>&1
node tools_make_browser_harness.js tauri_rust_ts/src/main.ts common/fixture.json tauri_rust_ts/src/style.css reference/tauri_frontend_browser_harness.html > evidence/frontend_transpile_v02.log 2>&1
python tests/browser_harness_check.py > evidence/browser_frontend_v02.log 2>&1
printf 'V02 LOCAL TESTS: PASS (unit, Python/TS 13-case parity, TS test-shim typecheck, browser-only frontend)\n'
printf 'NATIVE Qt/WinUI/Tauri + C# + Rust: NOT RUN\n'
