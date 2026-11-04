# ZD-UI-MMLR01-HOME-LOOP01 evidence

- **PR:** [#35](https://github.com/w1608489012-star/zhangdeng/pull/35), Draft, branch `zd-ux-fix01`, base `zd-ui-copy01`
- **Product source SHA:** `788eb1aa9022f5a75f4e8190a34d45baee1bb8cb`
- **`app.py` Git blob:** `aa56879a6fb1e4a9d013f5afb6882e5461f29048`
- **Approved reference:** [original approved sketch](approved-work-order-sketch.png), 1448×1086, SHA-256 `1a3bf93d209768bf69ca84a7abc7d2114035a2bb92a8289bf2a5aea4abe9ce83`

The sketch was read from `D:\codex\ZD-PR35-UIFINAL-work\work-order-sketch.png` and copied here so reviewers can compare it without access to the local workstation. The referenced DOCX was not read directly in this task.

## Real Tk renderings

All images are captures of the production `SuperBrainApp._build_widgets()` Tk/ttk widget tree, using synthetic initial state and inert callbacks. The capture reads only the Tk window's client device context; it does not capture the desktop. No services, database, hardware sampler, files, or business actions were invoked. The native title bar is not included in the client-area images.

| View | Image | Client size | Theme |
|---|---|---:|---|
| Standard | [Light](screenshots/home-light-1366x768.png) | 1366×768 | Light |
| Standard | [Dark](screenshots/home-dark-1366x768.png) | 1366×768 | Dark |
| Compact | [900×650](screenshots/home-compact-900x650.png) | 900×650 | Light |
| Wide | [1450×800](screenshots/home-wide-1450x800.png) | 1450×800 | Light |

Capture environment: Windows 11 build 26300, Python 3.12.4 x64, Tk 8.6.14. The window API reported DPI 96 while Tk scaling was 1.3346469622; the true physical-pixel behavior at Windows 125% scaling is therefore **UNKNOWN**. Capture dimensions are the exact Tk client dimensions, not a DPI certification.

## What changed

- Constrained the left navigation to its configured width using the geometry manager actually used by its children (`pack`). This prevents the bottom decorative canvas from expanding the navigation column.
- Restored the approved homepage structure: persistent brand navigation, command search, device and runtime cards, 2×2 shortcuts, and recent records.
- Put CPU, memory, and frequency into the runtime overview; kept power and device/sample status in the device card. A neutral Tk laptop silhouette follows the sketch without implying a device model or sample. All values use existing variables. Before a valid sample, CPU/memory/frequency remain “等待采样” and power remains “未知”.
- Runtime metrics use three columns at standard widths and two/one columns as space narrows. The card layouts and existing controls are not rebuilt during responsive reflow.
- Kept Ctrl+K, the quick-control panel, monitor start/stop, existing navigation callbacks, recent-record source, and exit controls.

## Visual decision

See [design comparison](design-comparison.md) and [test record](test-results.txt). This is a homepage sample only; it does not certify visual consistency across all secondary pages or constitute product-owner visual approval.

Rollback is limited to reverting the HOME-LOOP01 commits on PR #35. No schema, permission, security, data-path, or sampling behavior changed. No EXE was built, no PR was merged, and no release was made.
