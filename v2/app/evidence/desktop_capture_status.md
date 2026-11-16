# Desktop evidence status

- Visible-session launch was run by foreground PowerShell with `QT_QPA_PLATFORM`, `QT_QUICK_BACKEND`, and `PYTHONUTF8` unset. The command remained active for more than 10 seconds without Qt or QML error output. See `visible_launch_final.txt`.
- A preliminary hidden `Start-Process` attempt was observed running after 3 seconds but had exited by a later query; its exit code was not captured and its redirected logs were empty. It is retained as an unverified attempt in `visible_launch.txt` and is not counted as the final launch result.
- Screenshot capture: **NOT_RUN**. Initializing the bundled `@oai/sky` desktop-control runtime through `mcp__node_repl` returned `failed to write kernel assets: 系统找不到指定的路径。 (os error 3)`. No UI automation action was performed and no screenshot was fabricated.
- Manual GUI acceptance: **NOT_RUN** at the user's direction. This includes the four research pages, unsaved-draft preview warning, save then preview, and the 900×650 visible resize.
- Offscreen Qt procedure results are recorded separately in `shell01_tests_final.log`; they are not visual or human acceptance evidence.
