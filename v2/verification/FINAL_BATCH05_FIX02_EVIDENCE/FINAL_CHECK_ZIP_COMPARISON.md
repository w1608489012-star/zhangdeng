# FINAL-CHECK ZIP comparison

Input archive: `Desktop/FINAL_BATCH05_VISIBLE_UAT02_FINAL_CHECK.zip` (read-only; not copied or modified). SHA-256: `c257cf0b133ed5515ff569b7eaca47334749647f2a97b49f436837c0d0381b7c`.

## Findings

- The original Git snapshot at FIX02 start contains 73 entries in `FINAL_BATCH05_VISIBLE_UAT02_FINAL_CHECK_SHA256SUMS.txt`; all 73 matched the tracked files before the FIX02 page-number correction.
- The ZIP has 34 entries. Against those 73 rows: 28 match byte-for-byte, 5 path collisions use a different archived pass, and 40 referenced evidence files are absent (30 pass1/pass2 files plus 10 other session evidence files).
- The five differing PNGs are not corrupt: each ZIP hash matches a same-named Git copy under `device-pass1` or `skill-pass2`, while the flat `device` / `skill` copy named by the full manifest is a later/different screenshot. The package flattened the paths and selected an alternate pass.
- The separate visual manifest contains 17 PNG entries; all 17 ZIP PNGs match it. Visual manifest SHA-256: `395bb8d30b9189c92739adead31effce1965e7ca15ab66ad23525e7101cfc3c0`.
- The full manifest hash listed in the earlier receipt (`65732b...`) is the pre-receipt version. `HEAD^` verifies to that hash. The receipt commit appended its own receipt hash row to the full manifest; the resulting tracked Git file and ZIP file both hash to `082f0f435afafa5dcfa04b6b3e3d688fec342294a0dbc17e205357e62bd33177`. This is a stale receipt value caused by a later manifest update, not an upload conversion or ZIP corruption.
- The original defects handoff file hash in the Git snapshot and ZIP is `acf4d6c3080661ed4fe508da6c270e47f79bcbd1cb72991d7caf35c6a571c007`. FIX02 changes only its D-UAT02-09 page reference and appends an amendment; the historical checksum file is intentionally left untouched.

No archived screenshot, sum, receipt, or prior report was overwritten. The ZIP remains on Desktop; this artifact records the comparison only.