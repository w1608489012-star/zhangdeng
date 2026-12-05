# FULL-FIX01 evidence index and handling notes

This directory preserves the original diagnostic files, visible Windows Qt captures, probe JSON, intermediate attempts and the copied FULL-REVIEW01 baseline archive. No historical evidence was deleted or overwritten.

## Capture classes

- `none-final/`, `knowledge-final/`, `skills-final/`, `device-final4/`, `apps-final2/`, and `p2-pages/` contain the selected candidate captures indexed as post-fix evidence.
- `apps/` contains the five pre-minimum-width-fix RED captures for MAJ-FR07. `apps-final2/` contains the corresponding candidate captures, including the 1039/1040 content-width boundary.
- Other folders preserve exploratory and incomplete diagnostic attempts. They are retained for provenance, but the final capture index does not represent them as completed validation.
- `baseline_full_review01/` is an unmodified copy of the prior independent review archive. Its original 32 listed SHA-256 entries were checked against the copied files.

All selected screen images came from the visible Windows Qt platform plugin using `QQuickWindow.grabWindow` in an isolated synthetic session. This is native QML rendering evidence, not full Computer Use or physical keyboard/mouse certification. It does not establish 100%/150% DPI or a physical 1920x1080 display result.

See `../FINAL_BATCH05_FULL_FIX01_CAPTURE_INDEX.csv` for page/route, logical viewport, theme, density, evidence classification and PNG SHA-256. The root `probe-*.json` files remain the raw geometry and action observations.
