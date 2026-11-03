#!/usr/bin/env python3
"""Reproducible, isolated SB-004C queue micro-benchmark (no real user database)."""

from __future__ import annotations

import argparse
import json
import platform
import tempfile
import threading
import time
from pathlib import Path

from super_brain.coordination import CoordinationService, execute_diagnostic_summary_job
from super_brain.storage import LocalStore


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=50, help="number of isolated local summaries (1–200)")
    args = parser.parse_args()
    if type(args.jobs) is not int or not 1 <= args.jobs <= 200:
        parser.error("--jobs must be between 1 and 200")

    threads_before = threading.active_count()
    with tempfile.TemporaryDirectory(prefix="sb004c-measure-") as temp_dir:
        db_path = Path(temp_dir) / "coordination.sqlite3"
        store = LocalStore(db_path)
        try:
            service = CoordinationService(store)
            job_ids = [service.create_background_diagnostic_summary_job() for _ in range(args.jobs)]
            cpu_start = time.process_time()
            wall_start = time.perf_counter()
            outcomes = [execute_diagnostic_summary_job(db_path, job_id) for job_id in job_ids]
            wall_seconds = time.perf_counter() - wall_start
            cpu_seconds = time.process_time() - cpu_start
            final_states = [str(item.get("state")) for item in outcomes]
            queue_rows = int(store.connection.execute(
                "SELECT COUNT(*) FROM coordination_jobs WHERE source_kind='maintenance'"
            ).fetchone()[0])
            decision_rows = int(store.connection.execute(
                "SELECT COUNT(*) FROM coordination_decisions"
            ).fetchone()[0])
            page_count = int(store.connection.execute("PRAGMA page_count").fetchone()[0])
            page_size = int(store.connection.execute("PRAGMA page_size").fetchone()[0])
        finally:
            store.close()
        database_bytes = db_path.stat().st_size if db_path.exists() else 0

    print(json.dumps({
        "environment": {
            "python": platform.python_version(),
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
        },
        "measurement": {
            "job_kind": "real local read-only health summary over empty synthetic history",
            "jobs": args.jobs,
            "completed": final_states.count("completed"),
            "other_states": {state: final_states.count(state) for state in sorted(set(final_states) - {"completed"})},
            "wall_seconds": round(wall_seconds, 6),
            "process_cpu_seconds": round(cpu_seconds, 6),
            "wall_milliseconds_per_job": round(wall_seconds * 1000 / args.jobs, 4),
            "database_bytes_before_temp_cleanup": database_bytes,
            "sqlite_page_count": page_count,
            "sqlite_page_size": page_size,
            "sqlite_connections_created": args.jobs + 1,
            "coordinator_immediate_transactions": args.jobs * 3,
            "coordination_rows": queue_rows,
            "decision_rows": decision_rows,
            "worker_thread_delta": threading.active_count() - threads_before,
            "real_device_samples": 0,
            "external_processes_started": 0,
            "network_access": "none",
        },
    }, ensure_ascii=False, indent=2))
    return 0 if final_states.count("completed") == args.jobs else 1


if __name__ == "__main__":
    raise SystemExit(main())
