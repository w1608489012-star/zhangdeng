# HOME-LOOP02 design comparison

**Product source:** `d8c4e3aa41bffeaab5663fa339b2e65b4265f01e`  
**Reference:** [approved V1.0 sketch](approved-work-order-sketch.png), SHA-256 `1a3bf93d209768bf69ca84a7abc7d2114035a2bb92a8289bf2a5aea4abe9ce83`  
**Rendered evidence:** the four real Tk client captures listed in [README](README.md); synthetic unknown/empty state.

| Area | Approved sketch | HOME-LOOP02 result | Status |
|---|---|---|---|
| Overall composition | Fixed brand navigation; top command search; paired device/runtime cards; 2×2 shortcuts; recent activity | All regions stay in the same order. No page or business destination was added. | PASS |
| Device card whitespace | Compact identity and state content within a balanced card | Existing neutral device illustration and “等待采样/未知” summary share the card's vertical space; smaller card padding and runtime gaps reduce the oversized row. No hardware identity or readings are invented. | PASS |
| Runtime information | Clearly grouped CPU, memory, storage and status | Existing CPU, memory, frequency, approvals, suggestions, do-not-disturb and alert state remain grouped in the runtime card. No reliable existing homepage disk reading was found, so none was added. | PARTIAL |
| Action hierarchy | Four grouped entries with one emphasized primary action | The same four routes remain in a 2×2 grid. Workspace is the gently emphasized primary action; permissions, monitoring and settings remain secondary. Monitor CTA uses a restrained style. | PASS |
| Compact first screen | Core destinations and a meaningful next step remain quickly reachable | At 900×650, the two-column overview is retained; the first primary button and its complete short description fit inside the visible canvas. Lower content remains scrollable. | PASS |
| Light/dark material | Soft surfaces, subtle edges and restrained brand colors | Existing S1 tokens remain. Cards use flat ttk surfaces with low-contrast boundaries; metric/status surfaces are quiet and the amber accent stays small. | PARTIAL |
| Light/dark hierarchy | Same structure and clear emphasis in both themes | 1366×768 captures show matching hierarchy in light and dark; the home links, selected navigation and primary button use distinct but readable values. Related contrast tests pass. | PASS |
| Wide rendering | Composition expands without losing the content order | The paired cards and 2×2 action layout remain at 1450×800; record area and overview have room to breathe. | PASS |
| Design fidelity limits | Sketch shows rounded cards, resource bars and a more detailed device drawing | Portable native ttk stays rectangular and does not add faux shadows or raster corners. The neutral device mark and flat surface treatment are an intentional Tk-compatible approximation. | PARTIAL |
| DPI and target machine | Real Windows rendering | Captured on Windows 11 build 26300 with Tk scaling 1.3346469622; `GetDpiForWindow` reported 96. Actual physical 100/125/150% display behavior and the product owner's target machine are **UNKNOWN**. | NOT VERIFIED |

## Measured compact layout

- Tk client size: 900×650; dashboard canvas: 610×520.
- Device/runtime overview row: 268 px, down from 289 px before this pass.
- The real Tk regression checks both the first action button and its full description against the canvas bottom, not just widget existence.
- The page still scrolls; the footer's monitoring and exit controls remain outside the scroll area as before.

## Limits

- No live hardware sampling or personal history was accessed. All visible values are the truthful first-run state.
- No Windows 11 standard-account UAT or packaged executable was tested in this pass.
- The result is an internal real-Tk rendering and functional regression review, not final product-owner visual approval.
