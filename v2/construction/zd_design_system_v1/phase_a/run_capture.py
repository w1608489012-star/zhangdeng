from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import tempfile
from contextlib import redirect_stderr, redirect_stdout

REPO = Path(__file__).resolve().parents[4]
SOURCE = REPO / "v2/construction/product_language_fix02/probes/official_qt6_product_scenes.py"
OUTPUT = Path(__file__).resolve().parent
PROFILE = Path(tempfile.gettempdir()) / f"zd-design-system-v1-phase-a-{os.getpid()}"


def main() -> int:
    spec = importlib.util.spec_from_file_location("zd_qt6_product_capture", SOURCE)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load the existing Qt 6 capture helper: {SOURCE}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.EVIDENCE_ROOT = OUTPUT
    module.PROFILE_ROOT = PROFILE
    module.SCREENSHOT_ROOT = OUTPUT / "screenshots"
    module.RESULT_PATH = OUTPUT / "qt6_product_scenes.json"
    with (OUTPUT / "run.log").open("w", encoding="utf-8") as log:
        with redirect_stdout(log), redirect_stderr(log):
            return module.main()


if __name__ == "__main__":
    raise SystemExit(main())
