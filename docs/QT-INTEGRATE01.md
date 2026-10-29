# QT-INTEGRATE01 review notes

## Verified references

- Repository: `w1608489012-star/zhangdeng`, private GitHub repository.
- Upstream `main` at inspection: `7a2b3a65ca3356068c3436a48209ac055558ec97`.
- Upstream tree: `e8adfe126965e999cd9a0e09b8b6bd467954ff59`.
- Accepted INTERACTION-FIX02 HTML SHA-256: `3872d9f4534a512344b9ad595f9ad25af9153a3063fcabadc0c80953677be1c1`.
- The verified delivery ZIP SHA-256 is `a045b842a6c2b247e37eac6397716500b714d77f1ea68b6e86c20a379797517e`; its embedded FIX02 HTML matches the accepted hash above.
- The earlier MOTION-QT-SHELL01 is a separate in-memory prototype. It has no formal Python service, database, or authorization connection and is not used as this interface's visual baseline.

## Implementation boundary

`--ui qt` starts a Qt Quick read-only status surface backed by the existing Tk application lifecycle. The Qt model only calls the existing `_refresh_control_status()` projection, which in turn uses `LocalStore.read_only_ui_status()`. It publishes short, bounded status strings and navigation to four local pages. It does not expose task execution, file operations, authorization, approval, or audit-writing calls.

The existing Tk workbench remains the default (`--ui tk`) and is available from the Qt screen. Python services, permission gates, approval flows, and audit records were not modified. On application startup, the existing store-open and recovery behavior remains the same as the Tk launch path; the UAT procedure below uses a fresh data directory so it does not touch the user's existing data.

The layout uses the accepted HTML palette and its sidebar, centered content, and context-rail structure. The current Qt screen has not passed Windows visual acceptance. HTML acceptance does not count as Qt acceptance.

## Reproducible Windows candidate

The checked-in candidate workflow is manual-only (`workflow_dispatch`). It pins Python `3.13.17`, PySide6 `6.12.0`, and PyInstaller `6.22.3`, runs the existing Windows regressions and the Qt offscreen tests, packages the QML and Qt runtime, then uploads a private Actions artifact with seven-day retention. The workflow was not triggered for this change.

To build a candidate, select branch `qt-integrate01` in the repository's Actions page and manually run **Windows candidate build**. Download the resulting `SuperBrain-windows-2022-<commit>` artifact into a new directory. Verify the included `SHA256SUMS.txt` before launch. Do not replace the installed or previously accepted EXE.

## Windows UAT procedure

1. Close any running 掌灯 instance; the existing single-instance guard is shared by Tk and Qt.
2. Extract the candidate into a new empty directory. In PowerShell, choose a new scratch location and set `LOCALAPPDATA` for that shell only:

   ```powershell
   $uatRoot = Join-Path $env:TEMP 'zhangdeng-qt-uat01'
   if (Test-Path -LiteralPath $uatRoot) { throw 'Choose a new empty UAT folder.' }
   New-Item -ItemType Directory -Path $uatRoot | Out-Null
   $env:LOCALAPPDATA = Join-Path $uatRoot 'LocalAppData'
   New-Item -ItemType Directory -Path $env:LOCALAPPDATA | Out-Null
   Set-Location 'C:\path\to\extracted\SuperBrain'
   .\SuperBrain.exe --ui qt
   ```

   The scratch data folder will be initialized by the normal application startup. Do not point it at the user's existing `%LOCALAPPDATA%` data directory.
3. Check the overview values, use **刷新**, and visit **设备状态**, **AI 与授权**, and **关于与回退**. Confirm that the values stay bounded and that missing samples appear as unknown.
4. Resize through approximately 1440×900, 1280×800, and 960×650. Confirm the context rail collapses and navigation compacts without hiding the content or refresh control.
5. Select **打开旧版工作台**. Confirm the original Tk window opens and its existing authorization and approval steps remain in place. Do not approve or execute anything during this read-only UAT.
6. Close the candidate normally. For the rollback check, relaunch the same candidate from the same scratch environment with `--ui tk`.
7. Record Windows version, display scale, candidate commit, pass/fail for each step, and any screenshots that contain no private user data. Keep the scratch folder until the result is reviewed.

## Verification record for this handoff

- Qt controller and QML tests: five passed in the existing isolated PySide6 6.12.0 environment with `QT_QPA_PLATFORM=offscreen`.
- Existing SB-009A/B/C UI regressions: 54 passed, one skipped.
- An offscreen 1440×900 render succeeded. Its host font set did not include usable CJK glyphs, so that image is not evidence of Windows typography or visual acceptance.
- Full-suite comparison on Windows with Python 3.12.4 and `PYTHONPATH=src`: the clean `main` snapshot had 672 passed, 11 skipped, 50 failed, and 3 teardown errors. The QT-INTEGRATE01 snapshot had 672 passed, 16 skipped, 50 failed, and the same 3 teardown errors and 50 failing tests. The five additional skips are the Qt tests when this general runner has no optional PySide6 install; the dedicated Qt environment ran all five successfully. This repository suite is not all-green on this host, but the comparison found no new failures or errors from this change.
- No visible Qt window, Windows interactive UAT, signed EXE, or candidate artifact was produced or tested in this handoff.
