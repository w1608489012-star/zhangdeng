# FINAL-BATCH05-VISIBLE-UAT02 Session Evidence

## Source identity
- Requested product source: fd4b06fbe44efca8510d76f041b92df8b3d7fdc1
- Requested source tree: eeb67476a025470f4f6d6ccec43cbc6f97becc0a
- Local HEAD at acceptance start: a9a1e7d394b45ad4f0285b8473e304282d0c639b (parent fd4b06fbe44efca8510d76f041b92df8b3d7fdc1); docs/evidence only.
- Product blobs main.py: f5b2d834f109d28149ff3b69578fce0cee77ba06 in parent and archive commit.
- Product blobs App.qml: c192bc31892be55fbb08456403471aca62af2c6c in parent and archive commit.

## Launch
- Command: `python.exe -u -B v2/app/main.py --dev-isolated-db --dev-window-size 900x650`
- Interpreter: Python 3.12.4 environment at D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe
- PySide6/Qt: 6.8.3
- A preliminary launch occurred at about 09:04 local time before the startup-diagnosis report was read. It used TEMP under D:\codex and cleared more Qt environment variables than the accepted procedure allows. It is explicitly excluded from this UAT and its residue was not cleaned.
- Valid UAT launch at about 09:10 local time followed the archived procedure: dedicated LOCALAPPDATA and TEMP/TMP under C:\Users\16084\agent-tools\batch05-uat02-runtime; only child QT_QPA_PLATFORM, QT_QUICK_BACKEND, and PYTHONUTF8 were removed. Other environment variables were retained.
- After 4 seconds launcher PID 17148 was still alive; its console MainWindowHandle was 0xB09DA and its title was the Python executable path, not the app window.
- Valid-run stdout/stderr: each 0 bytes. No launcher exit code captured.

## Discovery
- Computer Use listWindows contained no window titled 掌灯.
- A first process-query script was invalid because its PowerShell session did not define the ZDNativeSnapshot type. A later read-only Toolhelp32 query, defined and run in one script, found no launcher PID or descendants. No app restart was performed.
- Read-only EnumWindows query limited to launcher descendants or exact title 掌灯 returned no top-level windows. No target Qt683QWindowIcon was found in that scope.
- Computer Use window listing also had no 掌灯 target. This was not a case where Windows found a target but Computer Use failed to recognize it.
- The system did not find a target window; this is not evidence that Computer Use missed a system-visible target.
- CIM query was denied by the execution environment. Toolhelp32 snapshot was used for the explicitly requested process-tree check.
- No screenshot was possible because no target window was exposed.

## Resources and boundaries
- The valid dedicated TEMP contained `zhangdeng-v2-workspace-core01-eej1us_l\isolated-test.sqlite3` (606208 bytes) after the process disappeared. Preserved; only file metadata was read, database contents were not read, and no deletion was attempted.
- The excluded preliminary runtime directory `D:\codex\handoff\final-batch05-visible-uat02-runtime` contained `zhangdeng-v2-workspace-core01-2b_v88jn\isolated-test.sqlite3` (606208 bytes) and empty stdout/stderr logs. Preserved and excluded from UAT evidence.
- The LOCALAPPDATA preference root had no files. The noncompliant preliminary runtime residue was not cleaned or used as evidence.
- Dedicated LOCALAPPDATA preference root had no files.
- Existing UAT01 report/evidence and Batch05 startup diagnosis archive were preserved.
- No other app was selected or controlled; no source edits, tests, clipboard access, real data access, external task, settings change, push, merge, or publish.
