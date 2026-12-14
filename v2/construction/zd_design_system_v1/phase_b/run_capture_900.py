from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import tempfile
from contextlib import redirect_stderr, redirect_stdout

REPO = Path(__file__).resolve().parents[4]
SOURCE = Path(__file__).with_name("official_qt6_product_scenes_900.py")
OUTPUT = Path(__file__).resolve().parent / "final_900"
PROFILE = Path(tempfile.gettempdir()) / f"zd-design-system-v1-phase-b-final-900-{os.getpid()}"


def main() -> int:
    spec = importlib.util.spec_from_file_location("zd_qt6_product_capture_900", SOURCE)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load the Qt 6 capture helper: {SOURCE}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.EVIDENCE_ROOT = OUTPUT
    module.PROFILE_ROOT = PROFILE
    module.SCREENSHOT_ROOT = OUTPUT / "screenshots_900"
    module.RESULT_PATH = OUTPUT / "qt6_product_scenes_900.json"
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with (OUTPUT / "run_900.log").open("w", encoding="utf-8") as log:
        with redirect_stdout(log), redirect_stderr(log):
            return module.main()


if __name__ == "__main__":
    raise SystemExit(main())
