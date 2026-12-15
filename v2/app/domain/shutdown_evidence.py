"""Read-only evidence for stopping a session without resolving UNKNOWN work."""


def persisted_unknown_only(connection, kind: str, required_run_id: str | None = None) -> bool:
    # Fixed SQL contracts keep this check independent of display state.
    contracts = {
        "automation": ("automation_runs", "automation_run_events",
                       ("queued", "claimed", "running", "awaiting_confirmation")),
        "workflow": ("workflow_runs", "workflow_events",
                     ("queued", "running", "awaiting_approval", "needs_review")),
    }
    if kind not in contracts:
        return False
    table, events, active = contracts[kind]
    try:
        if connection.in_transaction:
            return False
        marks = ",".join("?" for _ in active)
        if connection.execute(f"SELECT 1 FROM {table} WHERE state IN ({marks}) LIMIT 1", active).fetchone():
            return False
        rows = connection.execute(
            f"SELECT run_id,ended_at_utc FROM {table} WHERE state='unknown'").fetchall()
        if not rows or required_run_id is not None and not any(
                str(row["run_id"]) == required_run_id for row in rows):
            return False
        for row in rows:
            event = connection.execute(
                f"SELECT state FROM {events} WHERE run_id=? ORDER BY event_id DESC LIMIT 1",
                (row["run_id"],)).fetchone()
            if not row["ended_at_utc"] or not event or event["state"] != "unknown":
                return False
        return True
    except Exception:
        return False
