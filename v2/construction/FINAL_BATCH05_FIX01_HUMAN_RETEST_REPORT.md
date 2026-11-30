# FINAL-BATCH05-FIX01 Human Retest Archive

**Order:** FINAL-BATCH05-FIX01 正式 GO, followed by human-retest archival (t1015u / pt1015u).  
**Date:** 2026-11-30, Asia/Shanghai (UTC+8)  
**Worktree:** `D:\codex\zhangdeng-final-batch03`  
**Branch:** `v2-final-batch05` (local / unpushed)

This report archives the product owner's human retest of the FIX01 navigation fix. It does **not** close Batch 04 or Batch 05, does not start Batch 06, was not pushed or merged, and does not modify product source.

---

## 1. Construction baseline (verified before Phase B)

| Field | Value | Verified |
|---|---|---|
| Branch | `v2-final-batch05` | Yes (`HEAD -> v2-final-batch05`, worktree clean) |
| Commit | `15106f881a3452e6116258b9f405c562fa689402` | Yes, exact 40-character match |
| Tree | `6feeeb0f1bfbbcd10ad03c748747f14652155190` | Yes |
| Parent | `5072463f4b928695b347ae2bb05655008dfe2281` | Yes |
| Official guard | `lambda: not application_direct_launch.navigationBlocked` | Already present in this commit; not re-edited in this archival step |

No checkout, reset, stash, or source change was made when verifying the baseline.

---

## 2. Before-state (Phase A, automation-captured)

Captured 2026-11-30 **11:19:50** Asia/Shanghai (UTC+8), before the product owner clicked. Official isolated launch on this commit:

- Command (cwd = worktree): `D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe -u -B v2\app\main.py --dev-isolated-db --dev-window-size 900x650`
- Isolation: `C:\Users\16084\agent-tools\batch05-fix01-human-retest\runtime-20261130T111950`
- HWND `1837324`, title 掌灯, class `Qt683QWindowIcon`
- Launcher PID `13604`, child PID `18728`
- Window rect at capture: `[0, 0, 1143, 860]` (physical; official 900×650 plus chrome at 125%), visible, not minimized, then foreground
- **currentPageTitle: 工作台**

Before screenshot (full window, not a 199×34 minimized thumbnail):

- PC: `C:\Users\16084\agent-tools\batch05-fix01-human-retest\before\homepage-before.png`
- Box: `/workspace/final-batch05-fix01-human-retest/before/homepage-before.png`
- Size: **1143×860**, 165189 bytes
- SHA-256: `d2f09350e4ada6863d4cb555a4f9fded3ba7793aff5fc6cb1a59009aa8f1bc1a`

At that official 900×650 size, pocket 「设备与协同」 (`homePocketTools`) was **partially below the visible fold** (UIA `[532, 805, 714, 875]` vs window bottom 860; the before screenshot shows only the top edge of that button). This is a reachability fact, not a navigation-guard failure.

A later Phase A status check at 11:20:57 found the same HWND still running and not minimized, but the rectangle had become a maximized-looking `[-9, -9, 1929, 1029]`. That observation is retained; it is not an after-click screenshot.

---

## 3. Product-owner human confirmations

These four results are the product owner's confirmation **declared in chat** under 总控令 t1015u / pt1015u, on 2026-11-30 (message timestamp 11:31 Asia/Shanghai). They are **not** automation evidence. This archive does **not** fabricate per-click screenshots or logs to “match” each of those clicks.

Quoted outcome (owner declaration):

1. 六大侧栏导航及独立设置：通过。
2. 四次元口袋四项入口：通过。
3. Ctrl+K 命令面板及候选导航：通过。
4. 鼠标、Enter、Space、Tab 及导航无未经授权执行抽查：通过。

总控 has accepted FIX01 as 正式 GO on the basis of the earlier technical RED/GREEN evidence plus this owner confirmation.

---

## 4. After-state (Phase B, automation-captured)

Phase B began 2026-11-30 **11:32:09** Asia/Shanghai (UTC+8), after the owner's declaration. It was a read-only check of the same target window (HWND `1837324`, launcher `13604`, child `18728`).

| Item | Result |
|---|---|
| Window still present? | **No.** `IsWindow(1837324)` was false. |
| Launcher PID 13604 | Already gone (`OpenProcess` failed) |
| Child PID 18728 | Already gone (`OpenProcess` failed) |
| Other 掌灯 windows | None enumerated |
| After `currentPageTitle` | **Not observed.** The window was already gone; no title was read and none was invented. |
| After screenshot | **Not captured.** No replacement window was launched, and no screenshot was fabricated. |
| WM_CLOSE by this Phase B | **Not sent** (there was no window or process to close). |
| Exit codes | **Unknown** — both processes had already exited before Phase B; exit codes could not be read. |
| Isolation still on disk | Yes, `runtime-20261130T111950` (historical leftover, not deleted) |
| TEMP released? | **Not fully.** `temp\zhangdeng-v2-workspace-core01-3nyq2mx6\isolated-test.sqlite3` (606208 bytes, mtime 11:19:52) was still present at the 11:33:03 recheck. This sqlite is **not** committed. |
| Launcher stderr | Last write 11:26:48. Contains QML warnings from `AutomationPage.qml` (Unable to assign [undefined] to bool, lines 814/823), `PersonalKnowledgePage.qml` (`capturedKind` ReferenceError, several lines), and a `ZDButton.qml` deprecated signal-parameter injection notice. The previously OPEN close-period HomePage TypeError did **not** appear in this stderr capture. That TypeError remains OPEN and was not investigated or fixed here. |

Evidence: `C:\Users\16084\agent-tools\batch05-fix01-human-retest\after\` and `/workspace/final-batch05-fix01-human-retest/after/` (`AFTER_STATE.json`, `PHASE_B_CLOSE_SUMMARY.txt`, `launcher-stderr.txt`).

The owner had already finished the human clicks and the process was gone by the time Phase B ran. The missing after screenshot is an archival gap, not a reason to discount the owner's confirmation, and not a reason to recreate the session.

---

## 5. Distinction: human confirmation vs automation evidence

| Kind | What it covers | What it does not cover |
|---|---|---|
| Automation, Phase A | Isolated official launch on commit `15106f88…`; before title 工作台; full-window PNG and SHA-256; control rectangles; fold observation for `homePocketTools` | Does not prove the four human click groups |
| Product-owner declaration (t1015u) | The four retest groups listed in §3, as human confirmation that navigation now works | Not accompanied by per-click automation logs or after-navigation screenshots in this archive |
| Automation, Phase B | Target HWND/PIDs already gone at 11:32:09; TEMP not fully released; stderr warnings copied | No after title, no after screenshot, no exit codes |
| Earlier FIX01 technical RED/GREEN (separate report) | Programmatic and real-window Invoke/mouse/keyboard evidence on the official entry, already archived with commit `15106f88…` | Not a substitute for the owner's human click confirmation |

No screenshots or logs were manufactured to accompany individual owner clicks.

---

## 6. Close / leftover result

Phase B did not close the window; it was already gone. Child and launcher exit codes are unknown. The isolated TEMP directory was **not** fully released (sqlite leftover remains on disk and is left in place). Historical isolation directories were not deleted.

---

## 7. This archive does not claim

- Final PASS or closure of Batch 04 or Batch 05
- A measured after `currentPageTitle`
- A Phase B after screenshot
- A source fix for close-period TypeError, AutomationPage assignment warnings, or PersonalKnowledgePage `capturedKind` errors

Those last items, if still relevant, remain for later dedicated work. This commit is documentation and evidence only.
