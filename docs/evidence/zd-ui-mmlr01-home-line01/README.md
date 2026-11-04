# ZD-UI-MMLR01-HOME-LINE01 evidence

- PR: [#35](https://github.com/w1608489012-star/zhangdeng/pull/35), branch `zd-ux-fix01`, remains Draft.
- Product commit: `b4c7967c029375d70e9ae0e9ebb55c77ff1775db` (parent `a0f82863f0c2622213bfe81909cac32b75007d2b`).
- Base: `zd-ui-copy01@05757caca69c8e86ced627250c488fac116b4138`.
- Product source file `src/super_brain/app.py` blob: `23369b1fd695c2657adebe39026c5a109d0b6415`.
- Approved sketch: the existing [HOME-LOOP01 evidence reference](../zd-ui-mmlr01-home-loop01/approved-work-order-sketch.png), SHA-256 `1a3bf93d209768bf69ca84a7abc7d2114035a2bb92a8289bf2a5aea4abe9ce83`.

## Scope

This is a single, bounded structural-line refinement. It keeps the existing approved home composition and adds only two separators:

1. Device card: between the device identity/summary and the power/sample group.
2. Runtime card: between the CPU/memory/frequency metrics and local-status group.

The action tiles and recent-record area receive no new rules or grid lines. The dividers are one Tk client pixel, inset by 8 pixels, non-focusable, and use the approved soft line colors: light `#E7ECF3`, dark `#354155`. The existing spacing was replaced in place; the card structure and callbacks were not changed.

An initial real Tk check showed that Windows' `vista` ttk theme drew `ttk.Separator` using its system gray instead of the requested palette color. The final implementation uses a one-pixel, non-focusable Tk frame so the rendered line follows the explicit light/dark token and remains stable across Tk scaling simulations.

## Real Tk captures

All “after” images use the production `SuperBrainApp._build_widgets()` tree at the product commit above, synthetic waiting/unknown/empty values, and inert callbacks. The capture reads only the Tk root HWND client DC with Win32 `BitBlt`; it does not capture the desktop or other windows. It does not instantiate application services, access a database, sample hardware, move the mouse, or run business callbacks. It briefly raises each isolated Tk window for capture, then destroys it. The native title bar is excluded.

| View | Before (no new dividers) | After | Client size | Theme |
|---|---|---|---:|---|
| Standard | [Light](../zd-ui-mmlr01-home-loop02/screenshots/home-light-1366x768.png) | [Light](screenshots/home-light-1366x768.png) | 1366×768 | Light |
| Standard | [Dark](../zd-ui-mmlr01-home-loop02/screenshots/home-dark-1366x768.png) | [Dark](screenshots/home-dark-1366x768.png) | 1366×768 | Dark |
| Compact | [900×650](../zd-ui-mmlr01-home-loop02/screenshots/home-compact-900x650.png) | [900×650](screenshots/home-compact-900x650.png) | 900×650 | Light |
| Wide | [1450×800](../zd-ui-mmlr01-home-loop02/screenshots/home-wide-1450x800.png) | [1450×800](screenshots/home-wide-1450x800.png) | 1450×800 | Light |

Capture environment: Windows 11 build 26300, Python 3.12.4 x64, Tk 8.6.14, screen 1536×864 Tk pixels. `GetDpiForWindow` reported 96 DPI and Tk scaling was `1.3346469622`. The captures are real Tk renders; they do not certify physical 125% or 150% Windows display scaling.

`capture-manifest.json` and each screenshot sidecar record the exact product SHA, app blob, capture dimensions, SHA-256, environment, synthetic state, and capture method. `SHA256SUMS.txt` covers the evidence files except itself.

## Test evidence

See [test-results.txt](test-results.txt). The targeted suite passed 11/11; compile checks passed. A real Tk test also simulated Tk scaling values corresponding approximately to 100%, 125%, and 150% metrics and confirmed each divider remains one client pixel. This changes Tk's own scaling only; Windows remained at 96 DPI.

No full Windows CI was run for this refinement, as authorized. No EXE was built, no merge or release occurred, and no user data or application services were used.
