from pathlib import Path
import json
import sqlite3
import sys

path = Path(sys.argv[1]).resolve(strict=True)
uri = path.as_uri() + "?mode=ro"
connection = sqlite3.connect(uri, uri=True)
connection.row_factory = sqlite3.Row
try:
    names = [row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    print(f"database_file={path.name}")
    print("database_mode=read-only URI")
    for name in names:
        count = connection.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
        print(f"table.{name}.rows={count}")
    if 'workflows' in names and 'workflow_versions' in names:
        for row in connection.execute("SELECT workflow_id,name,version,enabled,authorized_version FROM workflows WHERE deleted_at_utc IS NULL ORDER BY created_at_utc,workflow_id"):
            version = connection.execute("SELECT definition_json FROM workflow_versions WHERE workflow_id=? AND version=?", (row['workflow_id'], row['version'])).fetchone()
            step_ids = []
            if version:
                definition = json.loads(version[0])
                step_ids = [str(step.get('step_id', step.get('kind', 'unknown'))) for step in definition.get('steps', [])]
            print("workflow=" + json.dumps({"name": row['name'], "version": row['version'], "enabled": row['enabled'], "authorized_version": row['authorized_version'], "step_ids": step_ids}, ensure_ascii=False, sort_keys=True))
finally:
    connection.close()
