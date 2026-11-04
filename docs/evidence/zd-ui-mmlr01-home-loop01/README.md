# ZD-UI-MMLR01-HOME-LOOP02 evidence

- **PR:** [#35](https://github.com/w1608489012-star/zhangdeng/pull/35), Draft, branch `zd-ux-fix01`, base `zd-ui-copy01`
- **Product source SHA:** `d8c4e3aa41bffeaab5663fa339b2e65b4265f01e`
- **`app.py` Git blob:** `401a3ccbd2887b16c487e26ea8582ee92c05aa61`
- **Approved design reference:** [`approved-work-order-sketch.png`](approved-work-order-sketch.png), SHA-256 `1a3bf93d209768bf69ca84a7abc7d2114035a2bb92a8289bf2a5aea4abe9ce83`

This is one bounded homepage refinement pass. The approved sketch remains the sole design target; the existing composition and destinations are retained.

## Real Tk renderings

The captures use the production `SuperBrainApp._build_widgets()` Tk/ttk widget tree at the exact product SHA above. Initial values are synthetic waiting/unknown/empty states; service callbacks are inert. No business route, monitoring, file, application, database, or system action ran. The capture reads only the Tk root window's client device context; the native Windows title bar and other desktop windows are excluded.

| View | Capture | Client size | Theme |
|---|---|---:|---|
| Standard | [Light](screenshots/home-light-1366x768.png) | 1366×768 | Light |
| Standard | [Dark](screenshots/home-dark-1366x768.png) | 1366×768 | Dark |
| Compact | [900×650](screenshots/home-compact-900x650.png) | 900×650 | Light |
| Wide | [1450×800](screenshots/home-wide-1450x800.png) | 1450×800 | Light |

Capture environment: Windows 11 build 26300, Python 3.12.4 x64, Tk 8.6.14; the screen reported 1536×864 Tk pixels. `GetDpiForWindow` reported 96 and Tk scaling was 1.3346469622. The actual physical display scaling behavior is **UNKNOWN**; these captures do not certify 100%, 125%, or 150% Windows DPI behavior.

## HOME-LOOP02 refinement

- Kept the approved brand/navigation/search header, paired device and runtime cards, 2×2 common-action area, and recent-records area.
- Rebalanced the device summary and status area within the existing card so its empty vertical space is less concentrated at the bottom. It continues to show only existing values: CPU, memory, and frequency remain “等待采样”; power remains “未知”; the history area remains genuinely empty.
- Reduced homepage card and runtime-tile spacing for a denser but still separated surface. In the 900×650 layout, the two-column overview remains intact and the first primary action plus its full short description fit in the initial scroll viewport.
- Shortened the four existing action descriptions without changing their destinations. The primary workspace action keeps its gentle emphasis; monitoring and navigation buttons use calmer treatments so saturated actions do not compete.
- Preserved existing S1 light/dark tokens and real Tk status variables. No sample values or recent activity were fabricated.

See [design comparison](design-comparison.md), [test record](test-results.txt), and the per-capture [manifest](capture-manifest.json). Each image has a JSON sidecar with source SHA, runtime details, dimensions, theme, data state, and capture hash.

## Scope and rollback

Only the homepage implementation and its two directly related regression-test files changed in the product commit. No permission, file operation, database, monitoring service, data path, or business safety behavior changed. To roll back the product refinement, revert commit `d8c4e3aa41bffeaab5663fa339b2e65b4265f01e`; the evidence-only follow-up commit may be reverted separately. No EXE was built, no PR was merged, and no release was made.
