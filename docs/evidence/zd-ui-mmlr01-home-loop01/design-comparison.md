# Approved sketch comparison

**Compared product source:** `788eb1aa9022f5a75f4e8190a34d45baee1bb8cb`  
**Reference:** [`approved-work-order-sketch.png`](approved-work-order-sketch.png), SHA-256 `1a3bf93d209768bf69ca84a7abc7d2114035a2bb92a8289bf2a5aea4abe9ce83`  
**Evidence:** real Tk screenshots in [`screenshots/`](screenshots/); synthetic initial state only.

| Area | Approved sketch | Current Tk result | Status |
|---|---|---|---|
| Overall model | Persistent left brand/navigation; command search; paired device/runtime cards; 2×2 actions and recent records | Same order and major regions. At 1366×768 all four main cards and shortcuts are visible. | PASS |
| Navigation proportion | Left rail about one fifth of the application mockup, five main destinations, distinct selected state | Fixed-width rail with the same five destinations; current client capture rail is slightly narrower in proportion than the reference. “全部功能” stays secondary. | PARTIAL |
| Device card | Device identity, status, concise hardware summary, detail route | Neutral native Tk laptop silhouette, existing monitor/power/sample states, honest no-sample text and detail route. No machine identity or invented hardware values are inserted in capture mode. | PARTIAL |
| Runtime overview | CPU/memory/disk measures shown as compact horizontal indicators | Existing CPU, memory and frequency values use three responsive metric tiles; disk is not shown because no reliable existing homepage value was identified. Existing pending/advice/DND status remains below. | PARTIAL |
| Common actions | Four similarly grouped 2×2 entries with one emphasized primary action | Existing workspace, app permissions, device monitoring and settings routes; 2×2 arrangement and one primary action. | PASS |
| Recent records | Recent activity rows with “view all” route | Existing locally stored device-anomaly records only; truthful empty state when none exist. The sketch's demo rows are not copied. | PASS |
| Materials | Soft surfaces, rounded corners, light borders, restrained blue and amber | Reuses the existing S1 light/dark tokens, typography hierarchy, button states and restrained amber. Native ttk uses flat rectangular controls and 1px borders; no faux shadow or rounded raster effect was added. | PARTIAL |
| Lighting | Clear title/card/action hierarchy; warm accent and readable contrast | Title, card headings, selected navigation, primary action, status and muted text have separate hierarchy. Light/dark captures render the same structure. A full contrast audit across all OS themes was not performed. | PARTIAL |
| Rendering | One application composition, flexible at smaller sizes | Real Tk client captures at 1366×768, 1450×800, and 900×650. At 900×650 the page scrolls and fixed monitor/exit controls remain visible. 640px is covered by automated widget-layout tests, not a submitted screenshot. | PARTIAL |
| Unified product | Main and secondary pages follow the same design language | Shared S1 style tokens are reused on this homepage. Other secondary pages were intentionally outside this round. | NOT VERIFIED |

## Fidelity and technical limits

- The original reference includes a laptop drawing, resource bars, hand-drawn brand landscape, and rounded card treatment. The running app uses a simple native Tk laptop silhouette, keeps the approved structure and brand palette, and uses existing real state sources.
- Runtime metrics use actual existing sample variables. Initial state is “等待采样”/“未知”; the screenshots do not contain mock measurements.
- The existing anomaly history remains the only source for recent records; it is not replaced with demo activity.
- Tk/ttk does not provide portable native rounded cards or soft shadows through the current shared style layer. Surfaces and spacing provide separation instead.
- The captured client reports `GetDpiForWindow=96`; Tk reports scaling `1.3346469622`. Actual Windows display scaling behavior and target-machine DPI remain UNKNOWN.
- These screenshots exclude the native title bar, are not from a packaged EXE, and are not Windows 11 standard-user UAT.
