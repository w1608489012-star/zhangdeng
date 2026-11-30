# FINAL-BATCH05 Session Evidence

Date: 2026-11-30 (Asia/Taipei)
Source commit: fd4b06fbe44efca8510d76f041b92df8b3d7fdc1
Source tree: eeb67476a025470f4f6d6ccec43cbc6f97becc0a
Mode: --dev-isolated-db --dev-window-size 900x650; no additional execution lab.
Preference root: dedicated temporary LOCALAPPDATA outside the repository.
Qt platform variables were cleared only for the child process; inherited shell remained unchanged.

Observed attempts:
- pythonw PID 28308: exited before a window was observed.
- python PID 20644: alive after initial wait; target absent from window inventory; later exited. stdout/stderr 0 bytes.
- python PID 2808: alive after initial wait; process MainWindowTitle was python.exe; Computer Use listWindows returned only ChatGPT and Edge; later exited. stdout/stderr 0 bytes.

Computer Use evidence:
- Initial app inventory listed ChatGPT and Edge windows.
- Two listWindows observations returned only ChatGPT (132782) and Edge (67394).
- Final app inventory did not contain a Zhangdeng window.
- No unrelated app was selected or manipulated.
- No target screenshot was captured because no target window was returned.

No exit code was captured. Root cause remains unconfirmed. No test, source edit, external task, clipboard read, system setting change, push, merge, or publish was performed.

Resource observation after exit:
- Target PIDs 28308, 20644, and 2808 were no longer running at final read-only check.
- The dedicated temp directory still contained two `zhangdeng-v2-workspace-core01-*` directories; both contained `isolated-test.sqlite3`.
- Dedicated preference root had no files.
- Temporary folders and SQLite were preserved; no cleanup/delete was attempted.
- No screenshots exist because no target window was exposed by Computer Use.

