# Windows visible session record

- Actual command: `D:\codex\zhangdeng-v2-win11-uat01\.venv-win11-uat\Scripts\python.exe main.py --dev-isolated-db --dev-device-lab`
- Work directory: isolated `v2/app` checkout; mode flags are visible in the app's sidebar.
- `QT_QPA_PLATFORM`, `QT_QUICK_BACKEND`, and `PYTHONUTF8` were unset. The visible screenshots show a native Qt window; no offscreen setting was used for this session.
- First detached Start-Process attempt closed before exposing a window and had empty redirected stdout/stderr. A second foreground PowerShell invocation opened the native window. It remained open while the user-facing interactions were performed and returned exit code 0 after the window was closed normally.
- UI sequence: home (zero samples) → device page → explicit start → 7 real V1 sampler rows → pause → resume → additional sample rows → pause → refresh profile (6 automatic facts with source/time; no values exported here) → home status summary → device page → close.
- Final CUA window list contained no V2 window. The foreground process session exited with code 0. `zhangdeng-v2-workspace-core01-*` temporary directories were absent after close.
- Screen: 1536×864; system DPI 96 (100%). The V1 platform profile displayed Windows 11. Registry `ProductName` separately reported Windows 10 Pro, build 26300.9818; CIM access failed. This mismatch remains documented rather than reconciled by assumption.
- The app's QML default is 1366×820; window screenshot bounds at capture were 1368×851 including frame. 900×650 and 1366×768 native visible checks were not reached. Attempts through the available CUA surface did not produce stable requested dimensions; no screenshots were resized or synthesized.
- Latest sample reported CPU 5.8%, memory 74.0%, total physical memory 15.4 GiB, power connected, sample time 2026-11-18 17:59:54 Asia/Taipei. CPU frequency was unavailable with `0xC0000BC8`. Sample operation duration varied from 6.2 ms to 17.2 ms.
- App process CPU and memory could not be read: the shell process view did not expose the CUA desktop process; the filtered `tasklist` query failed. The figures above are system sampler readings, not app-process usage.