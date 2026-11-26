# FINAL-BATCH00 Windows GUI acceptance runbook

Use only after Windows receives and verifies the new FIX01 Bundle. Preserve this directory and prior evidence. Do not use Qt offscreen or a manually constructed bridge as GUI evidence.

## Real application launch gate

Use the bundle's existing Windows Python environment (Python 3.12.4, PySide6 6.8.3). Create two separate, user-private directories first: an evidence directory outside the source checkout, and a fresh isolated LocalAppData directory outside both the source checkout and evidence directory. Pass both paths explicitly:

```powershell
& '<venv>\Scripts\python.exe' 'v2\verification\final-batch00\launch_real_windows_gui.py' `
  --evidence-dir 'C:\Users\<user>\Documents\FINAL-BATCH00-evidence' `
  --isolated-local-app-data 'C:\Users\<user>\AppData\Local\FINAL-BATCH00-isolated' `
  --window-size 1366x768
```

This harness imports the project's actual `v2/app/main.py`, uses its real dependency assembly and QML engine, and adds no substitute bridge. It clears Qt platform overrides and keeps source, evidence, temp files, and the explicitly selected isolated LocalAppData separate. The app's existing persistent-data ACL and identity checks remain active; the launcher does not change ACLs. REM-012 uses the app's actual synthetic user-app/persistent workspace mode, which is the mode in `main.py` that assembles `ScenarioInsightLabAdapter` and its real V1 services. The gate must log `qt_platform: windows`, `window_visible: true`, and `visible_window_gate: PASS` before any interaction counts. Capture the native desktop screenshot with the approved Windows PID process-tree capture tool; the JSON event log is not a screenshot.

If launch fails or platform is not `windows`, stop GUI steps and record BLOCKED with the actual exception/process exit. Do not substitute offscreen output.

## REM-011 — truthful state and capability copy

1. Capture Home and All Features at 1366×768 and 900×650.
2. Open Settings. Record mode label and notice, and compare them with the session mode shown by the real app. Verify isolated/demo and read-only/locked labels remain distinct.
3. Inspect file search, rename, and history separately. Search may report its actual isolated capability while rename/write remains locked; history must state its real source/availability. Inspect device status and record whether it is actually connected or unavailable.
4. In All Features, inspect the search/rename/history entries and the automation/workflow/scenario descriptions. Confirm no description implies formal execution, approval, or user-data access in this isolated session.
5. Capture each view and append timestamped actions plus observed wording to `operations.jsonl`. Record discrepancies verbatim; do not edit the evidence copy.

## REM-012 — scenario-card dirty draft protection

Use only the fresh isolated LocalAppData directory passed to the launcher; use synthetic names and available synthetic targets.

1. Open Coordination → Scenario Cards → New Scenario. Record the initial clean draft state.
2. Enter a synthetic name and description; select a condition type and value; add two available synthetic targets; change their order. Confirm the unsaved indicator appears after each field/target/order change.
3. Try a different shell page. Confirm navigation is blocked and the draft remains intact. Request normal window close; confirm the unsaved-draft guard offers continue editing or discard. Choose continue, then verify all fields and order remain.
4. Choose Cancel Draft and verify the editor returns to the card list, fields clear, and dirty state clears. Confirm no card was created.
5. Repeat the draft, save successfully, and verify the card appears in the list. Reopen it, change a field and target order, cancel, and verify the saved card remains unchanged after reopening.
6. Reopen the card and exercise a controlled save failure only against the isolated synthetic database. Before doing so, verify the database path is under the explicitly passed isolated LocalAppData's `ZhangdengV2-Lab\product-realuse04`; add a temporary SQLite `BEFORE UPDATE ON scenario_cards` trigger that raises `ABORT`, attempt the edit/save, and verify the UI reports failure while retaining dirty edits. Remove the trigger, retry only after explicit user action, verify persisted values, then close normally. If the trigger setup cannot be independently verified or removed, stop and preserve the isolated data; do not call the failed save successful.

Record each action/result with UTC time and screenshot filename in `operations.jsonl`. After normal close, independently query the isolated database for the synthetic card's name/version/ordered item count and verify the trigger is absent. Save sanitized structured facts only; no real LocalAppData paths or user data belong in the package. Do not delete the run root until database facts and screenshot artifacts are verified and copied into the evidence archive.
