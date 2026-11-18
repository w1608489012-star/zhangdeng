# DEVICE-CORE01 test commands

All commands used the existing Python 3.12.4 / PySide6 6.8.3 virtual environment. No dependencies were installed. `QT_QPA_PLATFORM=offscreen` was set only for automated QML tests; the visible app run explicitly left it unset.

```powershell
$env:QT_QPA_PLATFORM = 'offscreen'
$env:PYTHONPATH = 'src;v2\app;C:\Users\16084\anaconda3\Lib\site-packages'
& 'D:\codex\zhangdeng-v2-win11-uat01\.venv-win11-uat\Scripts\python.exe' -m pytest -q v2\app\tests\test_device_core01_mode.py v2\app\tests\test_device_core01.py v2\app\tests\test_device_core01_qml.py
```

The targeted command returned `10 passed`.

```powershell
$env:QT_QPA_PLATFORM = 'offscreen'
$env:PYTHONPATH = 'src;v2\app;C:\Users\16084\anaconda3\Lib\site-packages'
& 'D:\codex\zhangdeng-v2-win11-uat01\.venv-win11-uat\Scripts\python.exe' -m pytest -q v2\app\tests
```

The V2 full command returned `222 passed, 1 skipped`.

```powershell
$env:QT_QPA_PLATFORM = 'offscreen'
$env:PYTHONPATH = 'src;v2\app;C:\Users\16084\anaconda3\Lib\site-packages'
& 'D:\codex\zhangdeng-v2-win11-uat01\.venv-win11-uat\Scripts\python.exe' -m pytest -q tests\test_sb005b_quick_commands.py tests\test_v03c.py tests\test_v04c.py tests\test_g6b_win01_fix02_monitor_poll.py tests\test_zd_ui_unify02_device_family.py tests\test_zd_ui_unify03_all_pages.py
```

The related V1 command returned `107 passed`.

```powershell
& 'D:\codex\zhangdeng-v2-win11-uat01\.venv-win11-uat\Scripts\python.exe' -m compileall -q src v2\app
git diff --check -- v2\app\main.py v2\app\shell_bridge.py v2\app\qml\App.qml v2\app\qml\pages\HomePage.qml
```

`compileall` and the scoped source whitespace check returned exit code 0. The full local `git diff --check` result is preserved separately because this test worktree was reconstructed from an older local HEAD and contains unrelated baseline overlay differences.
