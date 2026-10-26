"""Reproducible, temp-database timing for the SB-006A read-only path."""

from __future__ import annotations

import importlib
import json
import platform
import statistics
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from super_brain.config import write_default_config
from super_brain.models import Sample
from super_brain.scenarios import ScenarioService
from super_brain.storage import LocalStore
from super_brain.tasking import TaskService


def main() -> int:
    import_started = time.perf_counter()
    importlib.import_module("super_brain.scenarios_gui")
    import_seconds = time.perf_counter() - import_started
    with tempfile.TemporaryDirectory(prefix="sb006a-measure-") as temporary:
        root = Path(temporary)
        store = LocalStore(root / "measurement.sqlite3")
        try:
            TaskService(store, 10)
            write_default_config(root / "config.ini")
            now = datetime.now(timezone.utc)
            store.record_sample(Sample(
                collected_at=now, monotonic_seconds=1.0, cpu_percent=12,
                cpu_frequency_ghz=2.4, memory_total_bytes=16 * 1024**3,
                memory_percent=40, power_state="plugged_in",
            ))
            service = ScenarioService(store, root, now=lambda: now)
            service.create_card(
                "measurement", "temporary", [("feature", "coordination.center")],
                {"power_state": "plugged_in"},
            )
            before = (root / "measurement.sqlite3").read_bytes()
            elapsed: list[float] = []
            for _ in range(5):
                start = time.perf_counter()
                service.recommendations()
                elapsed.append(time.perf_counter() - start)
            after = (root / "measurement.sqlite3").read_bytes()
            print(json.dumps({
                "environment": platform.platform(),
                "python": platform.python_version(),
                "scenario_gui_import_seconds": round(import_seconds, 6),
                "recommendation_refresh_runs": len(elapsed),
                "recommendation_refresh_median_seconds": round(statistics.median(elapsed), 6),
                "recommendation_refresh_max_seconds": round(max(elapsed), 6),
                "read_only_refresh_preserved_database_bytes": before == after,
                "temporary_database_only": True,
            }, ensure_ascii=False, sort_keys=True))
        finally:
            store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
