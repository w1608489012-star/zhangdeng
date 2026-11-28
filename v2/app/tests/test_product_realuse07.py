"""REALUSE07 private knowledge tests using only synthetic files and temp data."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading

import pytest

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
EVIDENCE_ROOT = REPOSITORY_ROOT / "v2" / "tools" / "evidence"
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))
if str(REPOSITORY_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

from domain.file_search import FileSearchAdapter  # noqa: E402
from domain.personal_knowledge_lab import (  # noqa: E402
    KnowledgeLabError,
    create_persistent_knowledge_adapter,
)
from clipboard_read_bridge import ClipboardReadBridge  # noqa: E402
from domain.persistent_file_directories import PersistentFileDirectoryRegistry  # noqa: E402
from personal_knowledge_bridge import PersonalKnowledgeBridge  # noqa: E402
from workspace_core_bridge import create_persistent_app_workspace_bridge  # noqa: E402


class PersistentKnowledgeSession:
    def __init__(self, base: Path, *, local_app_data: Path | None = None):
        self.base = base
        self.local_app_data = local_app_data or base / "local-app-data"
        self.local_app_data.mkdir(parents=True, exist_ok=True)
        self.source_root = base / "chosen-synthetic-folder"
        self.source_root.mkdir(parents=True, exist_ok=True)
        self.core = create_persistent_app_workspace_bridge(
            REPOSITORY_ROOT, local_app_data_root=self.local_app_data,
        )
        self.store = self.core.tasks.store
        self.registry = PersistentFileDirectoryRegistry(
            self.core.tasks, self.store, isolated_root=self.core.isolated_root,
            database_path=self.core.isolated_database_path,
        )
        self.core.register_resource_closer(self.registry.close)
        self.file_search = FileSearchAdapter(
            self.core.tasks, self.store, isolated_root=self.core.isolated_root,
            database_path=self.core.isolated_database_path, directory_registry=self.registry,
        )
        self.core.register_resource_closer(self.file_search.close)
        self.knowledge = create_persistent_knowledge_adapter(self.core, self.registry)
        self.private_database = self.knowledge._database_path

    def register_and_grant_search(self) -> str:
        assert self.file_search.register_directory(str(self.source_root)), self.file_search.status
        record = next(row for row in self.registry.records() if row["canonical_path"] == str(self.source_root))
        selected = next(row for row in self.file_search._directories if row.registry_key == record["key"])
        assert self.file_search.select_directory(selected.selection_index), self.file_search.status
        preview = self.file_search.request_permission_confirmation("filesystem.search")
        assert preview.get("token"), self.file_search.status
        assert self.file_search.confirm_permission(str(preview["token"])), self.file_search.status
        return str(record["key"])

    def allow_index_page(self, directory_key: str) -> None:
        assert self.knowledge.set_index_view_active(True)
        assert self.knowledge.select_index_directory(directory_key), self.knowledge.status
        self.drain_index()

    def drain_index(self) -> bool:
        future = self.knowledge._index_future
        if future is None:
            return True
        generation = self.knowledge._index_job_generation
        future.result(timeout=20)
        return self.knowledge.finish_index_job(generation, future)

    def authorize_body(self) -> None:
        preview = self.knowledge.preview_index_body_consent()
        assert preview.get("token"), self.knowledge.status
        assert self.knowledge.confirm_index_body_consent(str(preview["token"])), self.knowledge.status

    def build_index(self) -> bool:
        preview = self.knowledge.preview_index_build()
        assert preview.get("token"), self.knowledge.status
        assert self.knowledge.confirm_index_build(str(preview["token"])), self.knowledge.status
        return self.drain_index()

    def search_index(self, query: str) -> bool:
        assert self.knowledge.search_index(query), self.knowledge.status
        return self.drain_index()

    def close(self) -> None:
        if not self.core._isolated_resource.closed:
            adapter = self.knowledge
            index_future = adapter._index_future
            if index_future is not None:
                generation = adapter._index_job_generation
                index_future.result(timeout=20)
                adapter.finish_index_job(generation, index_future)
            note_future = adapter._future
            if note_future is not None:
                generation = adapter._generation
                note_future.result(timeout=20)
                adapter.finish_search(generation, note_future)
            clear_future = adapter._clear_future
            if clear_future is not None:
                clear_future.result(timeout=20)
                adapter.finish_clear(clear_future)
            if not self.knowledge.close():
                raise RuntimeError(
                    "private knowledge adapter refused close: "
                    f"unresolved={self.knowledge.unresolved}; dirty={self.knowledge.dirty}; "
                    f"busy={self.knowledge.busy}; index_unresolved={self.knowledge.index_unresolved}; "
                    f"shutdown_ready={self.knowledge.shutdown_ready}; status={self.knowledge.status}"
                )
            self.file_search.close()
            self.registry.close()
            self.core.close()


@pytest.fixture
def evidence_root():
    EVIDENCE_ROOT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="product-realuse07-", dir=EVIDENCE_ROOT) as value:
        yield Path(value)


@pytest.fixture
def session(evidence_root):
    current = PersistentKnowledgeSession(evidence_root)
    try:
        yield current
    finally:
        current.close()


def _save_note(adapter, *, title: str, body: str, tags=("合成",), source="实验输入") -> str:
    assert adapter.activate(), adapter.status
    assert adapter.new_note()
    adapter.edit_draft(title=title, body=body, tags=tags, source_note=source)
    preview = adapter.preview_save()
    assert preview.get("token")
    assert adapter.confirm_save(str(preview["token"])), adapter.status
    return str(adapter._service.list_notes()[0].note_id)


def _private_counts(adapter, directory_id: int) -> tuple[int, int]:
    connection = sqlite3.connect(adapter._database_path)
    try:
        notes = int(connection.execute("SELECT COUNT(*) FROM flash_notes").fetchone()[0])
        indexed = int(connection.execute(
            "SELECT COUNT(*) FROM indexed_text_files WHERE directory_id=?", (directory_id,),
        ).fetchone()[0])
        return notes, indexed
    finally:
        connection.close()


def _private_note_count(adapter) -> int:
    # Use the real V1 read path: before the first confirmed save the private
    # database is intentionally lazy-created and must not be created by this
    # assertion itself.
    return len(adapter._service.list_notes())


def _main_database_contains(adapter, needle: str) -> bool:
    connection = sqlite3.connect(adapter._main_path)
    try:
        tables = [str(row[0]) for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'",
        )]
        for table in tables:
            columns = [str(row[1]) for row in connection.execute(f'PRAGMA table_info("{table}")')]
            if not columns:
                continue
            projection = ",".join(f'"{column}"' for column in columns)
            for row in connection.execute(f'SELECT {projection} FROM "{table}"'):
                if any(isinstance(value, str) and needle in value for value in row):
                    return True
        return False
    finally:
        connection.close()


def _authorize_and_index(session: PersistentKnowledgeSession, directory_key: str) -> int:
    session.allow_index_page(directory_key)
    session.authorize_body()
    assert session.knowledge.index_status["bodyAuthorized"]
    assert session.build_index(), session.knowledge.status
    return int(session.knowledge._index_directory_ids[directory_key])


def test_persistent_knowledge_mode_only_joins_realuse04_session():
    from main import resolve_session_mode

    assert resolve_session_mode(
        isolated_db=True, plan_lab=False, knowledge_lab=True,
    ) == "isolated_knowledgelab"
    assert resolve_session_mode(
        isolated_db=True, plan_lab=False, knowledge_lab=True,
        workspace_user_app_lab=True, persistent_app_workspace_lab=True,
    ) == "isolated_persistent_app_workspace"
    with pytest.raises(ValueError):
        resolve_session_mode(
            isolated_db=True, plan_lab=False, knowledge_lab=True,
            workspace_user_app_lab=True,
        )
    with pytest.raises(ValueError):
        resolve_session_mode(
            isolated_db=True, plan_lab=False, file_lab=True, knowledge_lab=True,
            workspace_user_app_lab=True, persistent_app_workspace_lab=True,
        )


def test_flash_notes_create_edit_delete_survive_new_persistent_session(evidence_root):
    first = PersistentKnowledgeSession(evidence_root)
    local_app_data = first.local_app_data
    private_path = first.private_database
    main_path = first.core.isolated_database_path
    try:
        note_id = _save_note(
            first.knowledge, title="合成便笺", body="PRIVATE-NOTE-REALUSE07", tags=("本地",),
        )
        token = str(first.knowledge.rows[0]["token"])
        assert first.knowledge.select_note(token)
        first.knowledge.edit_draft(title="已编辑便笺", body="PRIVATE-NOTE-REALUSE07-EDITED")
        preview = first.knowledge.preview_save()
        assert first.knowledge.confirm_save(str(preview["token"]))
        assert first.knowledge._service.get_note(note_id).body == "PRIVATE-NOTE-REALUSE07-EDITED"
        assert first.knowledge.search_sync_for_test("PRIVATE-NOTE-REALUSE07-EDITED") is True
        assert first.knowledge.rows[0]["title"] == "已编辑便笺"
        assert private_path != main_path
        assert _main_database_contains(first.knowledge, "PRIVATE-NOTE-REALUSE07") is False
    finally:
        first.close()

    reopened = PersistentKnowledgeSession(evidence_root, local_app_data=local_app_data)
    try:
        assert reopened.private_database == private_path
        assert reopened.private_database.is_file()
        assert reopened.knowledge.activate()
        assert len(reopened.knowledge.rows) == 1
        token = str(reopened.knowledge.rows[0]["token"])
        assert reopened.knowledge.select_note(token)
        assert reopened.knowledge.draft_title == "已编辑便笺"
        assert reopened.knowledge.draft_body == "PRIVATE-NOTE-REALUSE07-EDITED"
        preview = reopened.knowledge.prepare_delete()
        assert preview and reopened.knowledge.confirm_delete(str(preview["token"]))
        assert reopened.knowledge._service.list_notes() == ()
    finally:
        reopened.close()


def test_flash_note_search_returns_matching_private_summary(session):
    _save_note(
        session.knowledge,
        title="合成搜索便笺",
        body="PrivateSearchNeedle is synthetic private text",
        tags=("检索",),
    )

    assert session.knowledge.search_sync_for_test("PrivateSearchNeedle") is True
    assert len(session.knowledge.rows) == 1
    assert session.knowledge.rows[0]["title"] == "合成搜索便笺"
    assert "PrivateSearchNeedle" not in str(session.knowledge.rows)


def test_flash_note_unknown_blocks_close_until_read_only_recovery(session, monkeypatch):
    adapter = session.knowledge
    assert adapter.activate()
    assert adapter.new_note()
    adapter.edit_draft(title="隔离未决便笺", body="synthetic unknown recovery")
    preview = adapter.preview_save()
    assert preview.get("token")

    service = adapter._service
    original_save = service.save_note
    original_get = service.get_note

    def commit_then_lose_readback(*args, **kwargs):
        note_id = original_save(*args, **kwargs)

        def unavailable_readback(_note_id):
            raise OSError("synthetic readback interruption")

        monkeypatch.setattr(service, "get_note", unavailable_readback)
        return note_id

    monkeypatch.setattr(service, "save_note", commit_then_lose_readback)
    assert adapter.confirm_save(str(preview["token"])) is False
    assert adapter.unresolved is True
    assert adapter.state == "unknown"
    assert _private_note_count(adapter) == 1
    with pytest.raises(KnowledgeLabError):
        adapter.preview_save()
    assert adapter.close() is False
    assert _private_note_count(adapter) == 1

    monkeypatch.setattr(service, "get_note", original_get)
    assert adapter.verify_uncertain() is True
    assert adapter.unresolved is False
    assert _private_note_count(adapter) == 1
    assert adapter.close() is True


def test_file_registration_and_search_grant_do_not_authorize_private_body_read(session):
    (session.source_root / "synthetic.txt").write_text("IndexNeedle-REALUSE07", encoding="utf-8")
    key = session.register_and_grant_search()
    rows = {str(row["key"]): row for row in session.knowledge.index_directories}
    assert rows[key]["authorized"] is True
    assert rows[key]["available"] is True
    session.allow_index_page(key)
    assert session.knowledge.index_status["bodyAuthorized"] is False
    assert session.knowledge.index_status["state"] in {"never", "not_authorized"}
    assert session.knowledge.preview_index_build() == {}
    assert not session.private_database.exists(), "directory search grant must not initialize private body storage"
    assert session.authorize_body() is None
    assert session.knowledge.index_status["bodyAuthorized"] is True
    assert _private_counts(session.knowledge, int(session.knowledge._index_directory_ids[key]))[1] == 0


def test_v1_index_search_keeps_source_unchanged_and_private_text_out_of_main_store(session):
    source = session.source_root / "offline-notes.txt"
    source.write_text("IndexNeedle-REALUSE07 仅供合成检索。", encoding="utf-8")
    before = (hashlib.sha256(source.read_bytes()).hexdigest(), source.stat().st_size, source.stat().st_mtime_ns)
    key = session.register_and_grant_search()
    session.allow_index_page(key)
    directory_id = _authorize_and_index(session, key)
    assert session.search_index("IndexNeedle-REALUSE07")
    assert session.knowledge.index_results
    assert session.knowledge.index_results[0]["fileName"] == source.name
    assert str(session.source_root) not in str(session.knowledge.index_results)
    assert session.knowledge.index_results[0]["relativePath"] == source.name
    assert "IndexNeedle-REALUSE07" in session.knowledge.index_results[0]["snippet"]
    assert _private_counts(session.knowledge, directory_id) == (0, 1)
    assert not _main_database_contains(session.knowledge, "IndexNeedle-REALUSE07")
    after = (hashlib.sha256(source.read_bytes()).hexdigest(), source.stat().st_size, source.stat().st_mtime_ns)
    assert after == before


def test_refresh_reindexes_changed_synthetic_text_without_publishing_old_match(session):
    source = session.source_root / "refresh.md"
    source.write_text("OldRefreshNeedle", encoding="utf-8")
    key = session.register_and_grant_search()
    session.allow_index_page(key)
    _authorize_and_index(session, key)
    assert session.search_index("OldRefreshNeedle") and session.knowledge.index_results
    source.write_text("NewRefreshNeedle", encoding="utf-8")
    assert session.build_index(), session.knowledge.status
    assert session.search_index("OldRefreshNeedle")
    assert session.knowledge.index_results == ()
    assert session.search_index("NewRefreshNeedle")
    assert session.knowledge.index_results


def test_body_and_directory_revocation_clear_v1_private_cache_and_drop_results(session):
    source = session.source_root / "revoke.csv"
    source.write_text("kind,value\nsynthetic,RevokeNeedle\n", encoding="utf-8")
    key = session.register_and_grant_search()
    session.allow_index_page(key)
    directory_id = _authorize_and_index(session, key)
    assert session.search_index("RevokeNeedle") and session.knowledge.index_results

    preview = session.knowledge.preview_index_body_revoke()
    assert preview.get("token") and preview.get("clearsCache") is True
    assert session.knowledge.confirm_index_body_revoke(str(preview["token"]))
    assert session.drain_index()
    assert not session.knowledge.index_results
    assert session.knowledge.index_status["bodyAuthorized"] is False
    assert _private_counts(session.knowledge, directory_id)[1] == 0

    session.authorize_body()
    assert session.build_index()
    assert session.search_index("RevokeNeedle") and session.knowledge.index_results
    assert session.file_search.revoke_permission("filesystem.search")
    assert not session.knowledge.search_index("RevokeNeedle")
    assert not session.knowledge.index_results
    assert session.knowledge.index_status["bodyAuthorized"] is False
    assert _private_counts(session.knowledge, directory_id)[1] == 1
    assert "尚未清除" in str(session.knowledge.index_status["reason"])


def test_explicit_directory_revoke_clears_cache_and_both_permissions(session):
    source = session.source_root / "directory-revoke.txt"
    source.write_text("DirectoryRevokeNeedle synthetic only", encoding="utf-8")
    before = (hashlib.sha256(source.read_bytes()).hexdigest(), source.stat().st_size, source.stat().st_mtime_ns)
    key = session.register_and_grant_search()
    session.allow_index_page(key)
    directory_id = _authorize_and_index(session, key)
    assert session.search_index("DirectoryRevokeNeedle") and session.knowledge.index_results

    preview = session.knowledge.preview_index_directory_revoke()
    assert preview.get("token") and preview.get("clearsCache") is True
    assert session.knowledge.confirm_index_directory_revoke(str(preview["token"]))
    assert session.drain_index() is True, session.knowledge.status

    grant = session.store.file_directory_grant(
        directory_id, "file.search", "filesystem.search",
    )
    assert grant is None or not bool(grant["enabled"])
    assert session.knowledge.index_status["bodyAuthorized"] is False
    assert session.knowledge.index_status["fileCount"] == 0
    assert _private_counts(session.knowledge, directory_id)[1] == 0
    assert session.knowledge.index_results == ()
    assert "已由回读核验清除" in str(session.knowledge.index_status["reason"])
    after = (hashlib.sha256(source.read_bytes()).hexdigest(), source.stat().st_size, source.stat().st_mtime_ns)
    assert after == before


def test_directory_identity_replacement_blocks_old_index_results(session):
    source = session.source_root / "identity.txt"
    source.write_text("IdentityNeedle", encoding="utf-8")
    key = session.register_and_grant_search()
    session.allow_index_page(key)
    _authorize_and_index(session, key)
    assert session.search_index("IdentityNeedle") and session.knowledge.index_results
    moved = session.base / "moved-synthetic-folder"
    session.source_root.rename(moved)
    session.source_root.mkdir()
    (session.source_root / "identity.txt").write_text("ReplacementIdentityNeedle", encoding="utf-8")
    assert not session.knowledge.search_index("IdentityNeedle")
    assert not session.knowledge.index_results
    assert session.knowledge.index_status["bodyAuthorized"] is False
    assert session.knowledge.index_status["state"] == "blocked"
    assert "IdentityNeedle" not in str(session.knowledge.index_results)


def test_indexed_source_open_requires_one_confirmation_and_uses_v1_association_guard(session, monkeypatch):
    from pathlib import Path
    from super_brain import tasking as tasking_module

    source = session.source_root / "approved-original.md"
    source.write_text("Synthetic source that is never sent to a real application.", encoding="utf-8")
    key = session.register_and_grant_search()
    directory_id = _authorize_and_index(session, key)
    assert session.search_index("Synthetic source")
    row = session.knowledge.index_results[0]
    assert row["fileName"] == source.name
    assert set(row).issubset({"fileName", "relativePath", "snippet", "sourceToken"})
    assert row.get("sourceToken")
    assert str(source) not in str(row)

    opened = []
    monkeypatch.setattr(
        tasking_module, "_open_local_text_file_with_association",
        lambda path: opened.append(Path(path)),
    )
    preview = session.knowledge.preview_index_source_open(str(row["sourceToken"]))
    assert preview.get("token")
    assert preview["fileName"] == source.name
    assert preview["relativePath"] == source.name
    assert "Synthetic source that is never sent to a real application." not in json.dumps(preview, ensure_ascii=False)
    assert session.knowledge.cancel_index_source_open(str(preview["token"]))
    assert not session.knowledge.confirm_index_source_open(str(preview["token"]))
    assert opened == []

    second = session.knowledge.preview_index_source_open(str(row["sourceToken"]))
    assert second.get("token")
    assert session.knowledge.confirm_index_source_open(str(second["token"]))
    assert opened == [source]
    assert "已向 Windows 请求" in session.knowledge.status
    assert not session.knowledge.confirm_index_source_open(str(second["token"]))
    assert opened == [source]
    assert session.store.get_file_directory(directory_id) is not None
    assert source.read_text(encoding="utf-8").startswith("Synthetic source")


def test_indexed_source_open_rechecks_file_identity_and_body_consent_at_confirmation(session, monkeypatch):
    from super_brain import tasking as tasking_module

    source = session.source_root / "change-before-open.txt"
    source.write_text("OriginalSyntheticMarker", encoding="utf-8")
    key = session.register_and_grant_search()
    _authorize_and_index(session, key)
    assert session.search_index("OriginalSyntheticMarker")
    first = session.knowledge.index_results[0]
    preview = session.knowledge.preview_index_source_open(str(first["sourceToken"]))
    assert preview.get("token")
    source.write_text("ReplacedSyntheticMarker", encoding="utf-8")
    opened = []
    monkeypatch.setattr(tasking_module, "_open_local_text_file_with_association", lambda path: opened.append(path))
    assert not session.knowledge.confirm_index_source_open(str(preview["token"]))
    assert opened == []
    assert "没有打开原件" in session.knowledge.status

    # Rebuild the cache and prepare another preview, then revoke the separate
    # body consent. The older preview must no longer be consumable.
    assert session.build_index(), session.knowledge.status
    assert session.search_index("ReplacedSyntheticMarker")
    second = session.knowledge.index_results[0]
    body_preview = session.knowledge.preview_index_source_open(str(second["sourceToken"]))
    assert body_preview.get("token")
    revoke = session.knowledge.preview_index_body_revoke()
    assert revoke.get("token")
    assert session.knowledge.confirm_index_body_revoke(str(revoke["token"]))
    assert session.drain_index()
    assert not session.knowledge.confirm_index_source_open(str(body_preview["token"]))
    assert opened == []
    assert session.knowledge.index_status["bodyAuthorized"] is False


def test_index_cancel_calls_v1_service_and_reports_cancelled_partial_result(session, monkeypatch):
    for index in range(32):
        (session.source_root / f"cancel-{index:02}.txt").write_text(
            f"CancelNeedle synthetic document {index}", encoding="utf-8",
        )
    key = session.register_and_grant_search()
    session.allow_index_page(key)
    session.authorize_body()

    entered = threading.Event()
    release = threading.Event()
    original = session.knowledge._service.build_index

    def gated_v1_build(*args, **kwargs):
        entered.set()
        assert release.wait(5)
        return original(*args, **kwargs)

    monkeypatch.setattr(session.knowledge._service, "build_index", gated_v1_build)
    preview = session.knowledge.preview_index_build()
    assert preview.get("token")
    assert session.knowledge.confirm_index_build(str(preview["token"]))
    assert entered.wait(5)
    assert session.knowledge.cancel_index_build()
    release.set()
    assert session.drain_index() is True
    assert session.knowledge.index_status["state"] in {"incomplete", "cancelled", "partial"}
    assert session.knowledge.index_status["bodyAuthorized"] is True


def test_index_readback_unknown_blocks_close_until_read_only_v1_recovery(session, monkeypatch):
    source = session.source_root / "readback-unknown.txt"
    source.write_text("ReadbackUnknownNeedle synthetic text", encoding="utf-8")
    key = session.register_and_grant_search()
    session.allow_index_page(key)
    session.authorize_body()

    preview = session.knowledge.preview_index_build()
    assert preview.get("token")
    assert session.knowledge.confirm_index_build(str(preview["token"]))
    future = session.knowledge._index_future
    assert future is not None
    generation = session.knowledge._index_job_generation
    future.result(timeout=20)

    service = session.knowledge._service
    original_status = service.index_status
    calls = 0

    def fail_first_status_read(directory_id):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise OSError("synthetic independent status readback interruption")
        return original_status(directory_id)

    monkeypatch.setattr(service, "index_status", fail_first_status_read)
    assert session.knowledge.finish_index_job(generation, future) is False
    assert session.knowledge.index_unresolved is True
    assert session.knowledge.unresolved is True
    assert session.knowledge.index_results == ()
    with pytest.raises(KnowledgeLabError):
        session.knowledge.preview_index_build()
    assert session.knowledge.close() is False

    monkeypatch.setattr(service, "index_status", original_status)
    assert session.knowledge.verify_index_state() is True
    assert session.knowledge.index_unresolved is False
    assert session.knowledge.unresolved is False
    directory_id = int(session.knowledge._index_directory_ids[key])
    assert _private_counts(session.knowledge, directory_id)[1] == 1
    assert session.knowledge.close() is True


def test_existing_private_database_is_read_only_checked_and_corruption_is_preserved(evidence_root):
    session = PersistentKnowledgeSession(evidence_root)
    local_app_data = session.local_app_data
    database = session.private_database
    _save_note(
        session.knowledge, title="损坏核验样本", body="SYNTHETIC-CORRUPTION-CHECK",
    )
    assert database.is_file()
    session.close()
    original = database.read_bytes()
    database.write_bytes(b"not a sqlite database")
    corrupted = database.read_bytes()
    reopened_core = create_persistent_app_workspace_bridge(
        REPOSITORY_ROOT, local_app_data_root=local_app_data,
    )
    registry = PersistentFileDirectoryRegistry(
        reopened_core.tasks, reopened_core.tasks.store,
        isolated_root=reopened_core.isolated_root,
        database_path=reopened_core.isolated_database_path,
    )
    try:
        with pytest.raises(KnowledgeLabError) as error:
            create_persistent_knowledge_adapter(reopened_core, registry)
        assert error.value.code == "private_database_untrusted"
        assert database.read_bytes() == corrupted
    finally:
        registry.close()
        reopened_core.close()
    assert original != corrupted


def test_persistent_knowledge_qml_loads_registered_directory_mode_without_fixed_paths(session):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QObject, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlComponent, QQmlEngine

    app = QGuiApplication.instance() or QGuiApplication(["product-realuse07-offscreen"])
    assert app is not None
    bridge = PersonalKnowledgeBridge(session.knowledge)
    engine = QQmlEngine()
    engine.rootContext().setContextProperty("personalKnowledge", bridge)
    component = QQmlComponent(
        engine, QUrl.fromLocalFile(str(APP_ROOT / "qml" / "pages" / "PersonalKnowledgePage.qml")),
    )
    page = component.create(engine.rootContext())
    assert page is not None, "PersonalKnowledgePage.qml failed to load: " + "\n".join(
        error.toString() for error in component.errors()
    )
    try:
        assert page.objectName() == "personalKnowledgePage"
        assert page.findChild(QObject, "knowledgeModeTabs") is not None
        assert page.findChild(QObject, "knowledgeIndexDirectoryChoice") is not None
        assert page.findChild(QObject, "knowledgeRegisterDirectoryHint") is not None
        assert bridge.persistentMode is True
        qml = (APP_ROOT / "qml" / "pages" / "PersonalKnowledgePage.qml").read_text(encoding="utf-8")
        assert 'selectIndexDirectory(String(directories[0].key))' in qml
        assert "仅使用你在文件工具中登记并授予搜索权限" in qml
        assert 'text: personalKnowledge.persistentMode ? "已登记目录" : "固定实验目录"' in qml
        assert 'modelData.source_path' not in qml
        assert page.findChild(QObject, "knowledgeIndexSourceOpenDialog") is not None
        assert 'previewIndexSourceOpen' in qml and 'confirmIndexSourceOpen' in qml
    finally:
        page.deleteLater()
        engine.deleteLater()
        app.processEvents()


def test_explicit_clipboard_import_becomes_private_note_draft_before_confirmed_save(session):
    from PySide6.QtCore import QObject, QCoreApplication, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from PySide6.QtQuickControls2 import QQuickStyle
    from super_brain.clipboard import make_snapshot

    QQuickStyle.setStyle("Basic")
    app = QGuiApplication.instance() or QGuiApplication(["clipboard-private-import-offscreen"])
    assert session.knowledge.activate()
    private_bridge = PersonalKnowledgeBridge(session.knowledge)
    imported_text = "SYNTHETIC-CLIPBOARD-PRIVATE-IMPORT"

    class _Clipboard:
        reads = 0
        writes = []

        def read_snapshot(self):
            self.reads += 1
            return make_snapshot(imported_text)

    clipboard = _Clipboard()
    clipboard_bridge = ClipboardReadBridge(
        backend_factory=lambda: clipboard, tasks=session.core.tasks,
    )
    engine = QQmlEngine()
    engine.rootContext().setContextProperty("personalKnowledge", private_bridge)
    engine.rootContext().setContextProperty("clipboardReader", clipboard_bridge)
    source = '''
import QtQuick
import QtQuick.Window
import "pages"
Window {
    id: root
    width: 900
    height: 650
    visible: true
    property string lastRoute: ""
    ClipboardPage {
        anchors.fill: parent
        onNavigate: function(route) { root.lastRoute = route }
    }
}
'''
    component = QQmlComponent(engine)
    component.setData(source.encode("utf-8"), QUrl.fromLocalFile(str(APP_ROOT / "qml" / "clipboard-import-test.qml")))
    window = component.create()
    assert window is not None, "ClipboardPage failed to load: " + " | ".join(
        error.toString() for error in component.errors()
    )
    try:
        QCoreApplication.processEvents()
        read_button = window.findChild(QObject, "readClipboardOnce")
        import_button = window.findChild(QObject, "importClipboardToPrivateNote")
        assert read_button is not None and import_button is not None
        assert clipboard.reads == 0
        assert _private_note_count(session.knowledge) == 0
        read_button.click()
        QCoreApplication.processEvents()
        assert clipboard.reads == 1
        page = window.findChild(QObject, "clipboardTextPage")
        assert page is not None
        snapshot_token = str(page.property("snapshotToken"))
        assert snapshot_token
        assert str(window.findChild(QObject, "clipboardTextContent").property("text")) == imported_text
        assert _private_note_count(session.knowledge) == 0
        assert bool(import_button.property("enabled"))
        import_button.click()
        QCoreApplication.processEvents()
        assert session.knowledge.dirty is True
        assert session.knowledge.draft_title == ""
        assert session.knowledge.draft_body == imported_text
        assert "显式导入" in session.knowledge.draft_source
        assert _private_note_count(session.knowledge) == 0
        assert str(window.property("lastRoute")) == "personal-knowledge"
        assert clipboard_bridge.snapshotTextForPrivateImport(snapshot_token)["success"] is False

        session.knowledge.edit_draft(title="合成剪贴板闪记")
        preview = session.knowledge.preview_save()
        assert preview.get("token")
        assert _private_note_count(session.knowledge) == 0
        assert session.knowledge.confirm_save(str(preview["token"]))
        stored = session.knowledge._service.list_notes()
        assert len(stored) == 1
        assert stored[0].title == "合成剪贴板闪记"
        full_note = session.knowledge._service.get_note(stored[0].note_id)
        assert full_note is not None and full_note.body == imported_text
        assert "显式导入" in full_note.source_note
        assert _private_note_count(session.knowledge) == 1
        assert _main_database_contains(session.knowledge, imported_text) is False
        assert clipboard.reads == 1 and clipboard.writes == []
    finally:
        window.close()
        QCoreApplication.processEvents()
        engine.deleteLater()
        clipboard_bridge.close()
        QCoreApplication.processEvents()
