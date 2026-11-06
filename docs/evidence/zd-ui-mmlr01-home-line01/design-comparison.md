# HOME-LINE01 before/after comparison

Design target remains the product-approved《微光设计系统 V1.0》homepage sketch bundled with the prior HOME-LOOP01 evidence. This pass does not change its composition: brand/navigation on the left, command entry on top, paired device/runtime cards, common actions, and recent records remain in place.

| Group | Before | After | Assessment |
|---|---|---|---|
| Device summary → power/sample | Existing vertical spacing only; no explicit grouping cue. | A 1-pixel inset rule sits in the existing gap before the two status tiles. | **KEEP** — ties the summary to the card while distinguishing the two compact status fields. No tile borders were added. |
| Runtime metrics → local statuses | Existing spacing only between the three headline metrics and the three local-status fields. | A 1-pixel inset rule separates the metric row from the status group. | **KEEP** — clarifies the change from machine measurements to local task/status information without boxing each value. |
| Common actions | Existing 2×2 action composition. | Unchanged; no extra lines. | **KEEP AS IS** — extra rules would make the area look tabular. |
| Recent records | Existing empty state and action link. | Unchanged; no line around the empty state. | **KEEP AS IS** — a rule would add weight without useful grouping. |
| Navigation and title | Existing stable navigation and amber title accent. | Unchanged. | **KEEP AS IS** — no sidebar rule or duplicate accent was needed. |

## Visual evidence

The light, dark, compact, and wide before/after captures are linked in [README.md](README.md). The final lines render at `#E7ECF3` (light) and `#354155` (dark), exactly one Tk client pixel high. They are inset 8 pixels from the inner card edges. The two rules clarify grouping but do not form a grid, add card borders, or change the card layout.

The first ttk implementation was not retained: Windows' `vista` theme rendered its separator in system gray despite the requested style color. The real Tk capture exposed that mismatch. The final non-focusable Tk frame renders the intended palette directly; the regression checks confirm it is updated in place on theme change and cannot take keyboard focus.

## Boundaries

- Before images are the actual Tk capture from product source `d8c4e3aa41bffeaab5663fa339b2e65b4265f01e`, with no new dividers.
- After images are actual Tk captures from product source `b4c7967c029375d70e9ae0e9ebb55c77ff1775db`.
- Both sets show synthetic unknown/empty values and inert callbacks, not live device data.
- Window DPI was 96. Tk-only scale simulations cover separator pixel height; physical 125% and 150% Windows DPI remain **UNKNOWN**.
