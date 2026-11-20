"""Intentional RED reproducer for V1 save_note upsert semantics; synthetic temp DB only."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from super_brain.personal_knowledge import PersonalKnowledgeService

with tempfile.TemporaryDirectory(prefix="knowledge-red-") as temporary:
    root = Path(temporary)
    service = PersonalKnowledgeService(root / "main.sqlite3", root / "private")
    note_id = "synthetic-stale-id"
    service.save_note("Synthetic note", "Synthetic body", note_id=note_id)
    assert service.get_note(note_id) is not None
    assert service.delete_note(note_id)
    assert service.get_note(note_id) is None
    # This assertion intentionally fails against V1's supported upsert contract:
    # a missing supplied ID is inserted again, so V2 must refuse stale edits first.
    service.save_note("Synthetic replacement", "Synthetic body", note_id=note_id)
    if service.get_note(note_id) is not None:
        print("RED: V1 upsert re-created a deleted note ID; V2 adapter must reject stale edits.")
        raise SystemExit(1)
    print("Unexpected: V1 stale ID was not re-created.")
    raise SystemExit(0)