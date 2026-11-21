from pathlib import Path
import sqlite3, sys
p = Path(sys.argv[1]).resolve(strict=True)
c = sqlite3.connect(p.as_uri() + "?mode=ro", uri=True)
c.row_factory = sqlite3.Row
try:
    cols = [r["name"] for r in c.execute("PRAGMA table_info(permission_audit)")]
    print("permission_audit.columns=" + ",".join(cols))
    row = c.execute("SELECT rowid, * FROM permission_audit ORDER BY rowid DESC LIMIT 1").fetchone()
    print("latest_row_present=" + str(row is not None).lower())
    if row:
        for key in ("action", "permission", "decision", "event_type", "reason_code", "resource_type", "created_at_utc"):
            if key in row.keys():
                print(f"latest.{key}={row[key]}")
finally:
    c.close()
