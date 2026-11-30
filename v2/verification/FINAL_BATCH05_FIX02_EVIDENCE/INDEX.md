# FINAL-BATCH05-FIX02 evidence index

This directory contains byte-for-byte copies of selected EE01 source logs and summary JSON files. Original runner outputs remain untouched in `v2/tools/evidence/`. Logs are runner-sanitized; they contain no raw personal data.

## RED / diagnostic runs

- RED: `20261130T064720926716Z` gui_closure02; `20261130T064742739161Z` gui_closure03 (test-source sentinel assumption); `20261130T064753171701Z` gui_closure04; `20261130T064806304592Z` product_realuse09; `20261130T064815587282Z` final_batch01 (safety plug-in blocked child process); `20261130T070810204406Z` gui_closure03 (bridge lifetime in test fixture); `20261130T070925494788Z` product_realuse09 (test expected old source expression).

## GREEN runs

- `20261130T070436988539Z` gui_closure02.
- `20261130T070855266951Z` gui_closure03.
- `20261130T070906725157Z` gui_closure04 (earlier green, before the final warning-assertion strengthening).
- `20261130T071026095968Z` product_realuse09.
- `20261130T071326562927Z` function_closure02.
- `20261130T071334911934Z` product_realuse06 (8 PASS, 1 pre-existing Windows symlink SKIP).
- `20261130T071342238913Z` product_realuse10.
- `20261130T072711489570Z` gui_closure04 final: 21 PASS, 0 FAIL, 0 ERROR.

## Final-catalog VERIFY

- `20261130T072737823528Z` final_batch01, 11 nodes VERIFIED.
- `20261130T072737708646Z` function_closure02, 17 nodes VERIFIED.
- `20261130T072737719226Z` product_realuse06, 9 nodes VERIFIED.
- `20261130T072737822540Z` product_realuse10, 13 nodes VERIFIED.
- `20261130T072737766692Z` gui_closure02, 15 nodes VERIFIED.
- `20261130T072737857579Z` gui_closure03, 10 nodes VERIFIED.
- `20261130T072737736020Z` gui_closure04, 21 nodes VERIFIED.
- `20261130T072737734799Z` product_realuse09, 10 nodes VERIFIED.

All listed QML runs use the approved EE01 runner with Python 3.12.4, pytest 7.4.4 and PySide6 6.8.3; they are Qt offscreen/programmatic checks, not visible Windows acceptance. No `static_only` range was executed.
## Related archive comparison

See FINAL_CHECK_ZIP_COMPARISON.md for Desktop ZIP hash and the 73-entry checksum comparison. The Desktop ZIP was read-only and remains in place.
