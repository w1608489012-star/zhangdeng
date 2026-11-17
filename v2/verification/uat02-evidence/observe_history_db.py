"""Read only observer for one explicitly selected isolated UAT database."""
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

root = Path(__file__).parent / "session-temp"
databases = list(root.glob("*/isolated-test.sqlite3"))
if len(databases) != 1:
    raise SystemExit(f"expected one isolated database, found {len(databases)}")
db = sqlite3.connect(databases[0].resolve().as_uri() + "?mode=ro", uri=True)
db.execute("PRAGMA query_only=ON")
def snapshot(stage):
    tables = [row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
    digest = hashlib.sha256()
    for table in tables:
        quoted = '"' + table.replace('"', '""') + '"'
        rows = sorted(repr(tuple(row)) for row in db.execute(f"SELECT * FROM {quoted}"))
        digest.update(repr((table, rows)).encode("utf-8"))
    print(json.dumps({"stage": stage, "data_version": db.execute("PRAGMA data_version").fetchone()[0],
                      "observer_total_changes": db.total_changes,
                      "task_count": db.execute("SELECT COUNT(*) FROM tasks").fetchone()[0],
                      "all_table_rows_sha256": digest.hexdigest()}), flush=True)
snapshot("before_history")
input()
snapshot("after_history")
db.close()
