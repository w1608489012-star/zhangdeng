# SKILL-VISIBLE-UAT01-FIX01 evidence

- `tests/` contains EE01 named-runner collection logs, original run logs, and JSON summaries. Absolute worktree and virtual-environment paths were redacted; exact node IDs, assertions, counts, duration, and exit codes remain.
- `red-initial-*` is the first six-node RED. `red-focus-reacquire-*` records that the test harness needed to reacquire button focus before every key event; this is retained as a harness correction, not represented as an additional product defect.
- `red-long-content-*` is the confirmed long-card-name width regression. `green-final-*` is the final six-node GREEN.
- `skill_core01-final-*`, `skill_core02-final-*`, and `efficiency-smoke-final-*` are the final regression runs. `*-verify-final-*` are the matching named-scope inventory checks.
- The EE01 summary field `baseline_sha=50e7...` is its historical test-inventory anchor. The task's product parent is separately verified as `d98a3364...` / tree `32b3a4ce...`.
- The exported local source directory has no `.git`; native Git checkout and `git diff --check` are BLOCKED. No claim of native clone/fetch is made.
- `visible-900-launch-and-cua.json` and `computer-use-error.txt` preserve the real GUI launch and exact CUA failure. A real window appeared at the Home page, but navigation failed after CUA reported the window minimized. The returned image could not be exported as a repository screenshot; no synthetic or offscreen screenshot is included.
- `evidence-sha256.txt` hashes committed evidence files (excluding itself).