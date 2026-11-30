# FINAL-BATCH05-FIX01 Report

**Order:** FINAL-BATCH05-FIX01 (revised) — official GUI interaction-chain investigation and minimal source fix.  
**Date:** 2026-11-30, Asia/Taipei (UTC+8)  
**Worktree:** `D:\codex\zhangdeng-final-batch03`  
**Branch:** `v2-final-batch05` (local / unpushed)  
**Baseline before this commit:** `5072463f4b928695b347ae2bb05655008dfe2281` (tree `031561ae3cb85737c60d9837cf5ba3bf9d267214`, parent `2e5081b6f96f04f3c4a323bf3bd9803d47245b65`)  
**Original product source anchor:** `fd4b06fbe44efca8510d76f041b92df8b3d7fdc1`  
**Scope kept out of this change:** the close-period QML TypeError remains OPEN and was not modified.

This report does **not** claim product-owner human-click PASS, does not close Batch 04, does not start Batch 06, and was not pushed or merged.

---

## 0. Human-compare Phase B

Phase A had left an isolated official 掌灯 running (isolation `C:\Users\16084\agent-tools\batch05-human-compare01\runtime-20261130T101831`, HWND `723454` / `0xB09BE`, launcher PID `25408`, child PID `17076`, Session 10). Before-state `currentPageTitle` was `工作台`.

Phase B captured AFTER-state only at **2026-11-30 10:27:48 Asia/Taipei**. No additional Invoke, mouse, or Enter was sent.

| Item | Result |
|---|---|
| Window still running? | Yes. Child PID 17076 and launcher PID 25408 were still alive. |
| After `currentPageTitle` | **工作台** (`page_changed_from_before: false`) |
| Sidebar 工作空间 / 文件 / pocket 工作空间 | Still present and enabled; page did not change after the owner's human clicks |
| After screenshot | PrintWindow `homepage-after.bmp` SHA-256 `3f24d29c48c15c451b6543a68dc55104fb6cc5ed6521bdce9f6bd4337c123bd0`, **199×34** — the window was minimized (UIA rectangles near −32000). This is a capture of a minimized frame, not a layout regression. |
| Close | `WM_CLOSE` to HWND 723454. Child exit **0**, launcher exit **0**. That run's isolated `TEMP` was released (empty). Historical leftovers were not deleted. |

Owner-confirmed observations are retained: left sidebar 工作空间 no response; left sidebar 文件 no response; four-dimensional pocket 工作空间 no response; Ctrl+K works normally.

Evidence: `C:\Users\16084\agent-tools\batch05-human-compare01\after\` and `/workspace/final-batch05-human-compare01/after/`. No separate human-compare Git commit was made, so the source-fix commit parent remains `5072463f…`.

---

## 1. Exact root cause and source locations

### What is not the root cause (tested)

The defect is **not** “buttons never receive clicks”, and it is **not** an artifact of Computer Use or pywinauto alone.

On the official isolated process **before the fix**:

1. UIA Invoke, real mouse, and Enter all caused the official `nav_workspace` `clicked` signal to fire (`enabled: true`, `visible: true`).
2. `window.requestNavigate("workspace")` did call `shell.navigate("workspace")`.
3. Offscreen `QTest.mouseClick` on the same official `ZDButton` / pocket controls already succeeded in the thin Batch04 harness (`test_formal_home_pocket_is_symmetric_and_routes_once_without_writes`).
4. There was no App.qml full-window `MouseArea`, and the command palette was not open (`popups: []`, `paletteOpen` false).
5. Official `--dev-isolated-db` navigation guards other than the one below returned `True` from home (personal-knowledge / personal-skills / automation / workflow / scenario / workspace-execution / `WindowSwitchLabBridge.prepareClose()` with adapter `None`).

### What is the root cause (evidenced)

Official `v2/app/main.py` always registers this ShellBridge navigation guard, including for `--dev-isolated-db` with no labs:

```python
bridge.add_navigation_guard(
    lambda: not (application_direct_launch.adapter is not None
                 and application_direct_launch.adapter.navigation_blocked)
)
```

`ApplicationDirectLaunchBridge` does **not** expose a public `adapter` attribute. It stores `self._adapter` and already publishes the intended state as the Qt property `navigationBlocked`:

```python
# v2/app/application_direct_launch_bridge.py
def __init__(self, adapter=None, parent=None):
    ...
    self._adapter = adapter

@Property(bool, notify=changed)
def navigationBlocked(self):
    return bool(self._adapter and self._adapter.navigation_blocked)
```

Evaluating the official lambda therefore raises:

```text
AttributeError: 'ApplicationDirectLaunchBridge' object has no attribute 'adapter'
```

`ShellBridge._allow_navigation` **fails closed** on any exception (`v2/app/shell_bridge.py`, `_allow_navigation`, “Navigation safety checks fail closed.”). Because this guard is not page-limited, **every** real route change (`route != currentPage`) was rejected. Same-page navigation (for example already being on `home` and requesting `home`) does not run the guards, which is why a later `navigate("home")` could still return true in instrumentation.

This matches every confirmed symptom:

- Sidebar 工作空间 / 文件 / other destinations: `clicked` fires, `shell.navigate` returns `False`, `currentPageTitle` stays 工作台.
- Pocket 工作空间: same path (`onClicked: root.navigate("workspace")` → `window.requestNavigate`).
- Tab can move focus: no call to `shell.navigate`.
- Ctrl+K opens the palette: `Shortcut` → `window.openCommandPalette()`, not `shell.navigate`. Choosing a candidate would still have been blocked before this fix.
- Official isolated `--dev-isolated-db` does not attach a direct-launch adapter, so the intended value of `navigationBlocked` is already `False`; the guard should have allowed navigation.

Instrument traces (unfixed official process, 2026-11-30 10:40:21 and 10:41:02 Asia/Taipei):

- Programmatic `shell.navigate("workspace")` in official `main.py`: `allowed: false`, `result: false`, `current` stayed `home`, `navigationBlocked` signal `home → workspace`. Failing guard: `main.py` line 775 lambda, `AttributeError` as above.
- Real-window UIA Invoke of `nav_workspace`: `clicked` fired, then the same guard / same blocked navigation.

---

## 2. Why Batch04 regression missed a real interaction failure

1. Formal GUI-04 / product integration tests build a **thin harness** (`_formal_app`, `ProductIntegrationQmlTests.start_session`, etc.). They set `shell` / `workspaceCore` / `commandNav` and sometimes call `QTest.mouseClick`, but they **do not install the official `main.py` always-on guards**, including the `ApplicationDirectLaunchBridge` lambda.
2. Most navigation assertions call `shell.navigate(route)` on that thin `ShellBridge`, which has no failing guard, so they pass.
3. The one official-looking pocket mouse test (`test_formal_home_pocket_is_symmetric_and_routes_once_without_writes`) proves QTest can activate `ZDButton` **without** official `main.py` guards; it never executed the broken lambda.
4. There was no source contract that the official main.py guard must use the public `navigationBlocked` property.
5. Offscreen QTest and `visualHoverPreview` therefore could not see a fail-closed `AttributeError` that only exists on the official entry path.

The real-machine failure is in official `main.py` composition, not in ZDButton hit-testing and not only in the automation tool.

---

## 3. Minimal fix

One official-entry lambda in `v2/app/main.py` was changed to use the public property that already encodes “adapter present and blocking”:

```diff
     bridge.add_navigation_guard(
-        lambda: not (application_direct_launch.adapter is not None
-                     and application_direct_launch.adapter.navigation_blocked)
+        lambda: not application_direct_launch.navigationBlocked
     )
```

Intent preserved:

- When no adapter is connected (official isolated-db / ordinary demo): `navigationBlocked` is `False` → navigation allowed.
- When a live adapter sets `navigation_blocked`: `navigationBlocked` is `True` → navigation still blocked.
- No visual, page-responsibility, UI-ID, theme, density, Qt version, or business-contract change.
- No close-lifecycle TypeError edits.
- No other `application_direct_launch.adapter` call sites existed.

Impact scope: this single always-on official guard. Every official `shell.navigate` / `window.requestNavigate` consumer is affected **for the better** (sidebar six destinations, independent `nav_settings`, four pocket entries, command-palette candidate confirmation, and other `requestNavigate` shortcuts). Shared `ZDButton` was not rewritten.

---

## 4. RED / GREEN evidence

Programmatic tests and real Windows interaction are recorded separately. Success here is **not** proved only by emitting `clicked` or by calling `shell.navigate` in a thin harness.

### 4.1 Programmatic

| Case | Result |
|---|---|
| **RED** — old official lambda against real `ApplicationDirectLaunchBridge(None)` | `shell.navigate("workspace")` is `False`; page stays `home`. Test: `test_buggy_adapter_attribute_guard_fail_closes_all_navigation`. |
| **GREEN** — fixed guard, idle / no adapter | `workspace`, `files`, `settings` navigate successfully. Test: `test_fixed_guard_allows_navigation_when_direct_launch_is_idle`. |
| **GREEN** — fixed guard still blocks when adapter `navigation_blocked` is true, then allows after it clears | `test_fixed_guard_still_blocks_when_direct_launch_is_unresolved`. |
| Source contract | `main.py` no longer references `application_direct_launch.adapter`; uses `lambda: not application_direct_launch.navigationBlocked`. |
| Official-process programmatic (after fix, isolated official `main.py`, 10:44:14 Asia/Taipei) | `shell.navigate("workspace")` returned `True` (`home → workspace`); return `home` succeeded. All post-fix `allow_navigation` results in that process were `True` (25/25). |

`pytest v2/app/tests/test_final_batch05_fix01_navigation.py` — **4 passed** (official venv Python 3.12.4, pytest 7.4.4, 2026-11-30).

Offscreen QTest pocket/nav activation already worked before the fix in the thin harness; those tests were not the RED for this defect.

### 4.2 Real Windows (isolated official GUI on this machine)

Launch recipe (unchanged from DIAG01 / POC01): official venv `D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe`, `v2/app/main.py --dev-isolated-db --dev-window-size 900x650`, isolation under `C:\Users\16084\agent-tools\` (not under `D:\codex` or real LocalAppData), only `QT_QPA_PLATFORM` / `QT_QUICK_BACKEND` / `PYTHONUTF8` cleared, wait ≥3s, identify by title 掌灯 + class `Qt683QWindowIcon` + child PID, close with `WM_CLOSE`. pywinauto 0.6.9 in the existing isolated POC venv was reused; no new software was installed.

**RED (unfixed official build, runtime-20261130T104017, HWND later 1247580, PID 14708):**

- Programmatic official `navigate("workspace")` blocked as in §1.
- UIA Invoke of `QGuiApplication.appWindow.nav_workspace` at 10:41:02: `clicked` fired; same `AttributeError` guard; `navigationBlocked home → workspace`; page stayed `home`.

**GREEN (fixed official build, runtime-20261130T104411, HWND 526206, child PID 22448, launcher PID 16844, 10:44–10:47 Asia/Taipei):**

| Priority case | Method | Result |
|---|---|---|
| Left nav 工作空间 / 文件 / 自动化 / 资料与技能 / 全部工具 / 工作台 | UIA Invoke | PASS — titles 工作空间, 文件, 自动化, 个人技能, 全部工具, 工作台 |
| Independent settings (`nav_settings`) | UIA Invoke | PASS — title 设置 |
| Pocket 工作空间 / 资料与技能 / 自动化与工作流 | Real mouse click | PASS — titles 工作空间, 私人资料, 自动化 |
| Pocket 设备与协同 (`homePocketTools` → route `all`) | First mouse miss, then UIA Invoke | **Partial.** At official 900×650 (physical window `0,0,1143,860` including frame) the control rect was `[498,833,680,903]`, below the visible bottom; a raw mouse click at `(589,868)` did not change the page. After an Invoke (button still slightly below the frame), title became **全部工具**. This is a viewport/fold issue at this window size, not a remaining navigate-guard failure. `nav_all` Invoke already reached the same route. |
| Enter | Focus `nav_files` + Enter | PASS — 文件 |
| Space | Focus `nav_automation` + Space | PASS — 自动化 |
| Tab | Focus `nav_workspace` + Tab | PASS — focus moved to `nav_files` |
| Ctrl+K search | Ctrl+K | PASS for **opening** the palette (mode notice visible; page stayed 工作台). No `commandResult_*` candidate was auto-invoked in this run. |
| Disabled button must not activate | UIA Invoke of disabled `homeRefreshCoordination` (“刷新本地摘要”) | PASS — page stayed 工作台 |
| Navigation must not imply unauthorized execution | Isolated session only; no lab execution adapters; disabled refresh did not run; no additional business feature was exercised | No execution side effect observed in this isolated GUI session. Not a substitute for owner confirmation. |

GREEN close at 10:47:28 Asia/Taipei: `WM_CLOSE`, child exit **0**, launcher exit **0**, that run's isolated `TEMP` released, official process `main_system_exit` code 0. A later `0xC0000005` after a clean return was **not** seen here.

Current-page reads used UIA `Element.Name` (`element_info.name`). `window_text()` on `currentPageTitle` is empty on this Qt build; that was a test-harness pitfall, not a product title bug (legacy Name / element Name remain 工作台, 工作空间, …).

---

## 5. Affected-component list

| Component | Role in the defect | Change? |
|---|---|---|
| `v2/app/main.py` official always-on guard (was lines 774–777) | Root cause: wrong attribute, fail-closed | **Yes — minimal lambda fix** |
| `v2/app/application_direct_launch_bridge.py` | Already correct (`_adapter`, `navigationBlocked`) | No |
| `v2/app/shell_bridge.py` `_allow_navigation` fail-closed policy | Amplified the typo into a total navigation outage | No (policy kept) |
| `v2/app/qml/components/ZDButton.qml` | Click / Enter / Space work; not the root cause | No |
| `v2/app/qml/components/Sidebar.qml` (`nav_*`, `nav_settings`) | Bindings were already correct (`onClicked: root.navigate(route)`) | No |
| `v2/app/qml/pages/HomePage.qml` pocket buttons | Bindings were already correct | No |
| `v2/app/qml/App.qml` `requestNavigate` / page loader | Called `shell.navigate` as designed | No |
| Ctrl+K `Shortcut` / command palette | Open path does not use `shell.navigate`; candidate confirm does | No source change |

---

## 6. Directed regression results

See §4. Summary:

- Programmatic RED of the old lambda: reproduced.
- Programmatic GREEN of the fixed guard, including still-blocked unresolved direct-launch: passed.
- Official-process programmatic navigate after the fix: passed.
- Real-window Invoke of the six left destinations and settings: passed.
- Real-window mouse of three visible pocket entries: passed.
- Real-window Enter, Space, Tab, Ctrl+K open, disabled-button non-activation: passed.
- Real-window mouse of `homePocketTools` at 900×650: not demonstrated (below the visible fold); Invoke of the same official button: passed.

The close-period HomePage/App.qml TypeError was not part of this regression and remains OPEN.

---

## 7. Remaining real-machine verification (product owner)

These must not be marked PASS until the owner has clicked them on this official isolated (or equivalent official) GUI:

1. Left sidebar: 工作台, 工作空间, 文件, 自动化, 资料与技能, 全部工具 — each should change the top title accordingly.
2. Independent settings entry (`设置`) — title should become 设置.
3. Four-dimensional pocket: 工作空间, 资料与技能, 自动化与工作流, and 设备与协同 (scroll the home page if 设备与协同 sits under the 900×650 fold).
4. Ctrl+K: palette still opens; **choose a candidate with the keyboard and with the mouse** and confirm the page (or object) actually switches. This path was blocked before the fix and was not fully automated in GREEN (open-only).
5. A spot-check of mouse, Enter, and Space on at least one sidebar button, plus Tab moving focus, matching the owner's usual habit.
6. Confirm that mere navigation still does not launch apps, write unauthorized business records, or skip existing permission prompts.
7. Optional: after those clicks, close the window normally and note whether the already-OPEN close-period TypeError still appears (it is expected to remain until a later dedicated fix).

---

## 8. Evidence paths

Sanitized copies live with this report under `v2/construction/final-batch05-fix01-evidence/` (no sqlite, no venv, no `logs/*.log`). Machine-local working files remain at `C:\Users\16084\agent-tools\batch05-fix01\` and `...\batch05-human-compare01\`. Box copies: `/workspace/final-batch05-fix01/` and `/workspace/final-batch05-human-compare01/after/`.

This change was not pushed, was not merged to `main`, and does not start Batch 06.
