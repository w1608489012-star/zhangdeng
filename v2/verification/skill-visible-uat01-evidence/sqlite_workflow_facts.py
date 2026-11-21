from pathlib import Path
import json, sqlite3, sys
p = Path(sys.argv[1]).resolve(strict=True)
out = Path(sys.argv[2])
c = sqlite3.connect(p.as_uri() + "?mode=ro", uri=True)
c.row_factory = sqlite3.Row
lines = []
try:
    workspace_cols = {row[1] for row in c.execute('PRAGMA table_info("workspaces")')}
    id_col = "workspace_id" if "workspace_id" in workspace_cols else "id"
    workspaces = {row[id_col]: row["name"] for row in c.execute(f'SELECT "{id_col}", name FROM workspaces')}
    rows = c.execute("SELECT workflow_id,name,version,enabled,authorized_version FROM workflows WHERE deleted_at_utc IS NULL ORDER BY created_at_utc,workflow_id").fetchall()
    lines.append(f"database_mode=read-only URI")
    lines.append(f"workflow_count={len(rows)}")
    for row in rows:
        rec = c.execute("SELECT definition_json FROM workflow_versions WHERE workflow_id=? AND version=?", (row["workflow_id"], row["version"])).fetchone()
        definition = json.loads(rec[0]) if rec else {}
        steps = definition.get("steps", []) if isinstance(definition, dict) else []
        facts = {"name":row["name"],"version":row["version"],"enabled":bool(row["enabled"]),"authorized_version":row["authorized_version"],"step_count":len(steps)}
        lines.append("workflow=" + json.dumps(facts, ensure_ascii=False, sort_keys=True))
        for i, step in enumerate(steps, 1):
            bound = set()
            def walk(value):
                if isinstance(value, dict):
                    for child in value.values(): walk(child)
                elif isinstance(value, list):
                    for child in value: walk(child)
                elif isinstance(value, str) and value in workspaces: bound.add(workspaces[value])
            walk(step)
            lines.append("step=" + json.dumps({"index":i,"keys":sorted(step.keys()) if isinstance(step,dict) else [],"workspace_binding_names":sorted(bound)}, ensure_ascii=False, sort_keys=True))
finally:
    c.close()
out.write_text("\n".join(lines) + "\n", encoding="utf-8")