from __future__ import annotations

import ctypes
import json
import os
import sqlite3
import threading
from contextlib import closing
from pathlib import Path

import pytest

from super_brain.file_operations import (
    DirectoryIdentity,
    FileSafetyError,
    file_identity,
)
from super_brain.personal_knowledge import (
    MAX_NOTE_BODY_BYTES,
    PersonalKnowledgeError,
    PersonalKnowledgeService,
    _read_file_no_reparse,
)
from super_brain.storage import LocalStore, SCHEMA_VERSION
from super_brain.tasking import TaskService


def _windows_short_path(path: Path) -> str:
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    get_short_path = kernel32.GetShortPathNameW
    get_short_path.argtypes = (wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD)
    get_short_path.restype = wintypes.DWORD
    buffer = ctypes.create_unicode_buffer(32768)
    length = int(get_short_path(str(path), buffer, len(buffer)))
    if not length or length >= len(buffer):
        return str(path)
    return buffer.value


def _authorized_fixture(tmp_path: Path):
    root = tmp_path / "authorized"
    root.mkdir()
    (root / "课程-笔记.md").write_text("局部离线搜索示例：青山绿水。\n第二行内容。", encoding="utf-8")
    (root / "table.csv").write_text("姓名,备注\n小明,資料検索", encoding="utf-8")
    (root / "ignore.bin").write_bytes(b"\x00\xff\x00")
    (root / "invalid.txt").write_bytes(b"\xff\xfe\xff")
    main_path = tmp_path / "main.sqlite3"
    store = LocalStore(main_path)
    tasks = TaskService(store, 10)
    directory_id = tasks.register_file_directory(
        str(root), allow_search=True, allow_rename=False, recursive=True,
    )
    service = PersonalKnowledgeService(main_path, tmp_path / "app-data")
    return root, store, tasks, directory_id, service


def test_personal_database_is_lazy_and_note_save_search_delete_and_clear_are_local(tmp_path: Path):
    service = PersonalKnowledgeService(tmp_path / "main.sqlite3", tmp_path / "private")
    assert not service.initialized
    assert service.list_notes() == ()
    assert not service.database_path.exists()

    note_id = service.save_note("课程摘要", "青山绿水\n周五复习", ["课程", "复习"], "手工摘录")
    assert service.initialized
    assert len(service.list_notes()) == 1
    assert service.search_notes("青山") [0].note_id == note_id
    note = service.get_note(note_id)
    assert note is not None and note.body == "青山绿水\n周五复习"
    assert note.tags == ("课程", "复习")
    service.save_note("课程摘要更新", "新的正文", ["修改"], note_id=note_id)
    assert service.search_notes("青山") == ()
    assert service.search_notes("新的正文")[0].note_id == note_id
    edited = service.get_note(note_id)
    assert edited is not None and edited.title == "课程摘要更新" and edited.tags == ("修改",)
    assert service.delete_note(note_id)
    assert service.search_notes("新的正文") == ()
    service.save_note("另一个", "私密片段")
    service.save_note("重复一", "允许的重复内容")
    service.save_note("重复二", "允许的重复内容")
    assert len(service.search_notes("允许的重复内容")) == 2
    assert service.clear_notes() == 3
    assert service.search_notes("私密片段") == ()


def test_personal_database_path_cannot_alias_main_business_database(tmp_path: Path):
    main_path = tmp_path / "personal-knowledge.sqlite3"
    store = LocalStore(main_path)
    try:
        with pytest.raises(PersonalKnowledgeError, match="路径与主业务数据库冲突"):
            PersonalKnowledgeService(main_path, tmp_path)
        assert store.schema_version == SCHEMA_VERSION == 12
        assert "flash_notes" not in {
            str(row[0]) for row in store.connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'",
            ).fetchall()
        }
    finally:
        store.close()


def test_flash_note_has_utf8_limit_and_note_cap(tmp_path: Path):
    service = PersonalKnowledgeService(tmp_path / "main.sqlite3", tmp_path / "private")
    with pytest.raises(PersonalKnowledgeError, match="64 KiB"):
        service.save_note("太长", "中" * (MAX_NOTE_BODY_BYTES // 3 + 1))
    service.save_note("n0", "body")
    connection = sqlite3.connect(service.database_path)
    try:
        connection.executemany(
            """INSERT INTO flash_notes
               (note_id,title,tags_json,source_note,body,created_at_utc,updated_at_utc)
               VALUES (?,?, '[]', '', 'body', '2026-10-24T00:00:00+00:00', '2026-10-24T00:00:00+00:00')""",
            [(f"n{index}", f"n{index}") for index in range(1, 500)],
        )
        connection.commit()
    finally:
        connection.close()
    with pytest.raises(PersonalKnowledgeError, match="500 条"):
        service.save_note("overflow", "body")


def test_filename_search_grant_does_not_implicitly_authorize_content_indexing(tmp_path: Path):
    _root, store, _tasks, directory_id, service = _authorized_fixture(tmp_path)
    try:
        assert not service.initialized
        assert service.search_index(directory_id, "青山").state == "not_indexed"
        assert service.search_index(directory_id, "青山").hits == ()
        assert not service.database_path.exists()
        assert store.schema_version == SCHEMA_VERSION == 12
    finally:
        store.close()


def test_explicit_index_consent_builds_bounded_unicode_search_and_revokes_cache(tmp_path: Path):
    root, store, _tasks, directory_id, service = _authorized_fixture(tmp_path)
    try:
        service.enable_indexing(directory_id, user_confirmed=True)
        result = service.build_index(directory_id, user_requested=True)
        assert result.state == "incomplete"  # Invalid UTF-8 is safely skipped and reported.
        assert result.file_count == 2
        assert result.text_bytes > 0
        hits = service.search_index(directory_id, "青山")
        assert hits.state == "incomplete"
        assert len(hits.hits) == 1
        assert hits.hits[0].file_name == "课程-笔记.md"
        assert "青山绿水" in hits.hits[0].snippet
        assert Path(hits.hits[0].source_path) == root / "课程-笔记.md"

        with closing(sqlite3.connect(service.database_path)) as personal:
            cached_before = personal.execute("SELECT COUNT(*) FROM indexed_text_files").fetchone()[0]
        assert cached_before == 2
        assert service.disable_indexing(directory_id)
        assert service.search_index(directory_id, "青山").state == "not_indexed"
        with closing(sqlite3.connect(service.database_path)) as personal:
            assert personal.execute("SELECT COUNT(*) FROM indexed_text_files").fetchone()[0] == 0
            assert personal.execute("SELECT COUNT(*) FROM directory_index_consents").fetchone()[0] == 0
        assert store.schema_version == 12
    finally:
        store.close()


def test_no_user_confirmation_or_background_invocation_can_enable_or_build_index(tmp_path: Path):
    _root, store, _tasks, directory_id, service = _authorized_fixture(tmp_path)
    try:
        with pytest.raises(PersonalKnowledgeError, match="本次确认"):
            service.enable_indexing(directory_id)
        service.enable_indexing(directory_id, user_confirmed=True)
        with pytest.raises(PersonalKnowledgeError, match="用户主动启动"):
            service.build_index(directory_id)
    finally:
        store.close()


def test_directory_grant_revocation_blocks_search_and_deletes_cached_text(tmp_path: Path):
    _root, store, tasks, directory_id, service = _authorized_fixture(tmp_path)
    try:
        service.enable_indexing(directory_id, user_confirmed=True)
        service.build_index(directory_id, user_requested=True)
        tasks.set_file_directory_grant(directory_id, "file.search", "filesystem.search", False)
        with pytest.raises(PersonalKnowledgeError, match="授权已撤销"):
            service.search_index(directory_id, "青山")
        with closing(sqlite3.connect(service.database_path)) as personal:
            assert personal.execute("SELECT COUNT(*) FROM indexed_text_files").fetchone()[0] == 0
    finally:
        store.close()


def test_directory_identity_change_does_not_reuse_prior_opt_in(tmp_path: Path):
    root, store, tasks, directory_id, service = _authorized_fixture(tmp_path)
    try:
        service.enable_indexing(directory_id, user_confirmed=True)
        service.build_index(directory_id, user_requested=True)
        # Re-registering after replacement updates the first-layer identity, but
        # cannot silently carry the separate personal-index consent forward.
        moved = tmp_path / "replacement"
        root.rename(moved)
        root.mkdir()
        (root / "new.txt").write_text("different", encoding="utf-8")
        tasks.register_file_directory(str(root), allow_search=True, allow_rename=False, recursive=True)
        with pytest.raises(PersonalKnowledgeError):
            service.search_index(directory_id, "青山")
        assert service.index_status(directory_id) is None
    finally:
        store.close()


def test_changed_source_file_is_not_returned_from_stale_index(tmp_path: Path):
    root, store, _tasks, directory_id, service = _authorized_fixture(tmp_path)
    try:
        service.enable_indexing(directory_id, user_confirmed=True)
        result = service.build_index(directory_id, user_requested=True)
        assert result.state == "incomplete"
        source = root / "课程-笔记.md"
        source.write_text("文件已变更", encoding="utf-8")
        hits = service.search_index(directory_id, "青山")
        assert hits.hits == ()
        assert hits.state == "incomplete"
        assert "身份已变化" in hits.reason
    finally:
        store.close()


def test_cancelled_index_is_never_reported_complete_and_has_no_search_hits(tmp_path: Path):
    _root, store, _tasks, directory_id, service = _authorized_fixture(tmp_path)
    try:
        service.enable_indexing(directory_id, user_confirmed=True)
        cancellation = threading.Event()
        cancellation.set()
        result = service.build_index(directory_id, user_requested=True, cancel_event=cancellation)
        assert result.state == "incomplete"
        assert "取消" in result.reason
        assert service.index_status(directory_id).state == "incomplete"
        assert service.search_index(directory_id, "青山").hits == ()
    finally:
        store.close()


def test_locked_personal_database_does_not_mark_index_complete(tmp_path: Path):
    _root, store, _tasks, directory_id, service = _authorized_fixture(tmp_path)
    try:
        service.enable_indexing(directory_id, user_confirmed=True)
        blocker = sqlite3.connect(service.database_path, timeout=0.05)
        try:
            blocker.execute("BEGIN EXCLUSIVE")
            with pytest.raises(PersonalKnowledgeError, match="暂时不可用"):
                service.build_index(directory_id, user_requested=True)
        finally:
            blocker.rollback()
            blocker.close()
        assert service.index_status(directory_id).state == "never"
    finally:
        store.close()


def test_source_open_guard_rechecks_second_layer_and_directory_identity(tmp_path: Path, monkeypatch):
    import super_brain.tasking as tasking_module

    root, store, tasks, directory_id, service = _authorized_fixture(tmp_path)
    opened: list[Path] = []
    monkeypatch.setattr(tasking_module, "_open_local_text_file_with_association", opened.append)
    try:
        service.enable_indexing(directory_id, user_confirmed=True)
        result = service.build_index(directory_id, user_requested=True)
        hit = service.search_index(directory_id, "青山").hits[0]
        assert result.state == "incomplete"
        tasks.open_authorized_indexed_text_file(
            directory_id, hit.source_path, expected_identity=hit.identity,
            second_layer_guard=lambda authorized_root, candidate, recursive, authorization_connection: service.source_open_guard(
                directory_id, authorized_root, candidate, hit.identity, recursive,
                authorization_connection,
            ),
        )
        assert opened == [Path(hit.source_path)]

        # A replacement registered at the same pathname must not inherit the
        # prior second-layer text consent, even if a stale index row remains.
        old_root = tmp_path / "old-authorized"
        root.rename(old_root)
        root.mkdir()
        replacement = root / "课程-笔记.md"
        replacement.write_text("青山绿水\n第二行内容。", encoding="utf-8")
        tasks.register_file_directory(str(root), allow_search=True, allow_rename=False, recursive=True)
        replacement_identity = __import__("super_brain.file_operations", fromlist=["file_identity"]).file_identity(replacement)
        with pytest.raises(PersonalKnowledgeError):
            tasks.open_authorized_indexed_text_file(
                directory_id, str(replacement), expected_identity=replacement_identity,
                second_layer_guard=lambda authorized_root, candidate, recursive, authorization_connection: service.source_open_guard(
                    directory_id, authorized_root, candidate, replacement_identity, recursive,
                    authorization_connection,
                ),
            )
        assert opened == [Path(hit.source_path)]
    finally:
        store.close()


def test_recursive_permission_narrowing_purges_nested_cache_and_blocks_reexpansion(tmp_path: Path):
    root, store, tasks, directory_id, service = _authorized_fixture(tmp_path)
    nested_dir = root / "nested"
    nested_dir.mkdir()
    nested = nested_dir / "nested-only.md"
    nested.write_text("SCOPE_NARROW_SECRET_007B", encoding="utf-8")
    try:
        service.enable_indexing(directory_id, user_confirmed=True)
        service.build_index(directory_id, user_requested=True)
        assert service.search_index(directory_id, "SCOPE_NARROW_SECRET").hits

        tasks.register_file_directory(str(root), allow_search=True, allow_rename=False, recursive=False)
        narrowed = service.search_index(directory_id, "SCOPE_NARROW_SECRET")
        assert narrowed.hits == ()
        assert narrowed.state == "incomplete"
        assert "授权" in narrowed.reason and "重新明确同意" in narrowed.reason
        with closing(sqlite3.connect(service.database_path)) as personal:
            assert personal.execute(
                "SELECT COUNT(*) FROM indexed_text_files WHERE directory_id=? AND instr(relative_path,'/')>0",
                (directory_id,),
            ).fetchone()[0] == 0

        # A later first-layer expansion cannot reuse the old nested cache or
        # the prior recursive second-layer consent.
        tasks.register_file_directory(str(root), allow_search=True, allow_rename=False, recursive=True)
        assert service.search_index(directory_id, "SCOPE_NARROW_SECRET").hits == ()
        with pytest.raises(PersonalKnowledgeError, match="重新明确同意"):
            service.build_index(directory_id, user_requested=True)
        service.enable_indexing(directory_id, user_confirmed=True)
        assert service.build_index(directory_id, user_requested=True).state == "incomplete"
        assert service.search_index(directory_id, "SCOPE_NARROW_SECRET").hits
    finally:
        store.close()


def test_unobserved_narrow_then_expand_invalidates_old_recursive_consent(tmp_path: Path, monkeypatch):
    import super_brain.tasking as tasking_module
    from super_brain.file_operations import file_identity

    root, store, tasks, directory_id, service = _authorized_fixture(tmp_path)
    nested_dir = root / "nested"
    nested_dir.mkdir()
    nested = nested_dir / "never-revive.md"
    nested.write_text("UNOBSERVED_SCOPE_TOGGLE_SECRET", encoding="utf-8")
    opened: list[Path] = []
    monkeypatch.setattr(tasking_module, "_open_local_text_file_with_association", opened.append)
    try:
        service.enable_indexing(directory_id, user_confirmed=True)
        service.build_index(directory_id, user_requested=True)
        assert service.search_index(directory_id, "UNOBSERVED_SCOPE_TOGGLE").hits

        # Toggle first-layer recursive scope twice without calling the private
        # service while narrowed. Current state alone must not resurrect the
        # old nested cache or its prior second-layer consent.
        tasks.register_file_directory(str(root), allow_search=True, allow_rename=False, recursive=False)
        tasks.register_file_directory(str(root), allow_search=True, allow_rename=False, recursive=True)

        result = service.search_index(directory_id, "UNOBSERVED_SCOPE_TOGGLE")
        assert result.hits == ()
        assert result.state == "incomplete"
        assert "发生变化" in result.reason or "重新明确同意" in result.reason
        with closing(sqlite3.connect(service.database_path)) as personal:
            assert personal.execute(
                "SELECT COUNT(*) FROM indexed_text_files WHERE directory_id=? AND instr(relative_path,'/')>0",
                (directory_id,),
            ).fetchone()[0] == 0
        with pytest.raises(PersonalKnowledgeError, match="正文同意不包含子目录"):
            tasks.open_authorized_indexed_text_file(
                directory_id, str(nested), expected_identity=file_identity(nested),
                second_layer_guard=lambda authorized_root, candidate, recursive, authorization_connection:
                    service.source_open_guard(
                        directory_id, authorized_root, candidate,
                        file_identity(nested), recursive, authorization_connection,
                    ),
            )
        assert opened == []
        with pytest.raises(PersonalKnowledgeError, match="重新明确同意"):
            service.build_index(directory_id, user_requested=True)

        service.enable_indexing(directory_id, user_confirmed=True)
        refreshed = service.build_index(directory_id, user_requested=True)
        assert refreshed.state in {"complete", "incomplete"}
        assert service.search_index(directory_id, "UNOBSERVED_SCOPE_TOGGLE").hits
    finally:
        store.close()


def test_narrowed_scope_blocks_open_and_clears_nested_cache_before_shell_handoff(tmp_path: Path, monkeypatch):
    import super_brain.tasking as tasking_module
    from super_brain.file_operations import file_identity

    root, store, tasks, directory_id, service = _authorized_fixture(tmp_path)
    nested_dir = root / "nested"
    nested_dir.mkdir()
    nested = nested_dir / "open-only.md"
    nested.write_text("SCOPE_OPEN_SECRET_007B", encoding="utf-8")
    opened: list[Path] = []
    monkeypatch.setattr(tasking_module, "_open_local_text_file_with_association", opened.append)
    try:
        service.enable_indexing(directory_id, user_confirmed=True)
        service.build_index(directory_id, user_requested=True)
        identity = file_identity(nested)
        tasks.register_file_directory(str(root), allow_search=True, allow_rename=False, recursive=False)
        with pytest.raises(PersonalKnowledgeError, match="不包含子目录"):
            tasks.open_authorized_indexed_text_file(
                directory_id, str(nested), expected_identity=identity,
                second_layer_guard=lambda authorized_root, candidate, recursive, authorization_connection: service.source_open_guard(
                    directory_id, authorized_root, candidate, identity, recursive,
                    authorization_connection,
                ),
            )
        assert opened == []
        with closing(sqlite3.connect(service.database_path)) as personal:
            assert personal.execute(
                "SELECT COUNT(*) FROM indexed_text_files WHERE directory_id=? AND relative_path LIKE 'nested/%'",
                (directory_id,),
            ).fetchone()[0] == 0
    finally:
        store.close()


def test_private_schema_v1_migrates_notes_and_fails_closed_for_unknown_scope(tmp_path: Path):
    from super_brain.file_operations import file_identity

    root, store, _tasks, directory_id, service = _authorized_fixture(tmp_path)
    nested_dir = root / "nested"
    nested_dir.mkdir()
    nested = nested_dir / "legacy.md"
    nested.write_text("LEGACY_SCOPE_SECRET_007B", encoding="utf-8")
    direct = root / "visible.md"
    direct.write_text("legacy direct text", encoding="utf-8")
    try:
        service.database_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(service.database_path)
        try:
            connection.executescript(
                """CREATE TABLE flash_notes (
                       note_id TEXT PRIMARY KEY,title TEXT NOT NULL,tags_json TEXT NOT NULL,
                       source_note TEXT NOT NULL,body TEXT NOT NULL,created_at_utc TEXT NOT NULL,
                       updated_at_utc TEXT NOT NULL,CHECK(length(title) BETWEEN 1 AND 160),
                       CHECK(length(CAST(body AS BLOB)) <= 65536));
                   CREATE INDEX idx_flash_notes_updated ON flash_notes(updated_at_utc DESC,note_id);
                   CREATE TABLE directory_index_consents (
                       directory_id INTEGER PRIMARY KEY CHECK(directory_id>0),canonical_path TEXT NOT NULL,
                       directory_identity_json TEXT NOT NULL,
                       state TEXT NOT NULL CHECK(state IN ('never','building','complete','incomplete')),
                       indexed_at_utc TEXT,file_count INTEGER NOT NULL DEFAULT 0 CHECK(file_count>=0),
                       text_bytes INTEGER NOT NULL DEFAULT 0 CHECK(text_bytes>=0),reason TEXT NOT NULL DEFAULT '');
                   CREATE TABLE indexed_text_files (
                       directory_id INTEGER NOT NULL REFERENCES directory_index_consents(directory_id) ON DELETE CASCADE,
                       relative_path TEXT NOT NULL,file_name TEXT NOT NULL,body TEXT NOT NULL,
                       identity_json TEXT NOT NULL,file_size INTEGER NOT NULL CHECK(file_size>=0),
                       modified_ns INTEGER NOT NULL,indexed_at_utc TEXT NOT NULL,
                       PRIMARY KEY(directory_id,relative_path),CHECK(length(CAST(body AS BLOB))<=1048576));
                   CREATE INDEX idx_indexed_text_name ON indexed_text_files(directory_id,file_name);
                   PRAGMA user_version=1;"""
            )
            root_identity = DirectoryIdentity(*map(int, (root.stat().st_dev, root.stat().st_ino)))
            connection.execute(
                """INSERT INTO flash_notes
                   VALUES ('legacy-note','保留的旧闪记','[]','','LEGACY_NOTE_BODY',
                           '2026-10-24T00:00:00+00:00','2026-10-24T00:00:00+00:00')"""
            )
            connection.execute(
                """INSERT INTO directory_index_consents
                   (directory_id,canonical_path,directory_identity_json,state,indexed_at_utc,file_count,text_bytes,reason)
                   VALUES (?,?,?,'complete','2026-10-24T00:00:00+00:00',2,100,'legacy')""",
                (directory_id, str(root), json.dumps(root_identity.as_dict(), sort_keys=True)),
            )
            for path, relative, text in (
                (direct, "visible.md", "legacy direct text"),
                (nested, "nested/legacy.md", "LEGACY_SCOPE_SECRET_007B"),
            ):
                identity = file_identity(path)
                connection.execute(
                    """INSERT INTO indexed_text_files
                       VALUES (?,?,?,?,?,?,?,?)""",
                    (directory_id, relative, path.name, text,
                     json.dumps(identity.as_dict(), sort_keys=True), identity.size,
                     identity.modified_ns, '2026-10-24T00:00:00+00:00'),
                )
            connection.commit()
        finally:
            connection.close()

        assert service.get_note("legacy-note").body == "LEGACY_NOTE_BODY"
        with closing(sqlite3.connect(service.database_path)) as migrated:
            assert migrated.execute("PRAGMA user_version").fetchone()[0] == 3
            assert migrated.execute("SELECT COUNT(*) FROM flash_notes").fetchone()[0] == 1
        result = service.search_index(directory_id, "LEGACY_SCOPE_SECRET")
        assert result.hits == ()
        assert result.state == "incomplete"
        assert service.search_index(directory_id, "legacy direct text").hits
        with closing(sqlite3.connect(service.database_path)) as migrated:
            assert migrated.execute(
                "SELECT COUNT(*) FROM indexed_text_files WHERE relative_path LIKE 'nested/%'",
            ).fetchone()[0] == 0
    finally:
        store.close()


def test_private_note_content_and_index_activity_never_enter_main_task_or_audit_logs(tmp_path: Path):
    private = "UNIQUE_PRIVATE_SENTENCE_SB007B"
    private_title = "UNIQUE_PRIVATE_TITLE_SB007B"
    private_tag = "UNIQUE_PRIVATE_TAG_SB007B"
    private_source = "UNIQUE_PRIVATE_SOURCE_SB007B"
    root = tmp_path / "secret-user-path"
    root.mkdir()
    (root / "private.md").write_text(private, encoding="utf-8")
    store = LocalStore(tmp_path / "main.sqlite3")
    tasks = TaskService(store, 10)
    directory_id = tasks.register_file_directory(str(root), allow_search=True,
                                                  allow_rename=False, recursive=True)
    service = PersonalKnowledgeService(store.database_path, tmp_path / "app-data")
    try:
        tasks_before = store.connection.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        audit_before = store.connection.execute("SELECT COUNT(*) FROM permission_audit").fetchone()[0]
        service.save_note(private_title, private, [private_tag], private_source)
        service.enable_indexing(directory_id, user_confirmed=True)
        service.build_index(directory_id, user_requested=True)
        store.connection.commit()
        rows = store.connection.execute(
            "SELECT sql FROM sqlite_master WHERE type='table'"
        ).fetchall()
        assert all("private-knowledge" not in str(row[0]) for row in rows)
        tables = [row[0] for row in store.connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )]
        for table in tables:
            # Search only serialized main DB tables for a secret that belongs
            # exclusively to the independent personal DB.
            columns = store.connection.execute(f"PRAGMA table_info({table})").fetchall()
            text_columns = [str(column[1]) for column in columns if str(column[2]).upper() in {"TEXT", ""}]
            for column in text_columns:
                assert store.connection.execute(
                    f'SELECT COUNT(*) FROM "{table}" WHERE CAST("{column}" AS TEXT) LIKE ?',
                    ("%SB007B%",),
                ).fetchone()[0] == 0
        assert store.connection.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == tasks_before
        assert store.connection.execute("SELECT COUNT(*) FROM permission_audit").fetchone()[0] == audit_before
        assert service.search_index(directory_id, "UNIQUE_PRIVATE_SENTENCE").hits
    finally:
        store.close()


def test_restart_reports_abandoned_build_as_incomplete(tmp_path: Path):
    _root, store, _tasks, directory_id, service = _authorized_fixture(tmp_path)
    try:
        service.enable_indexing(directory_id, user_confirmed=True)
        connection = service._open_for_write()
        try:
            connection.execute(
                "UPDATE directory_index_consents SET state='building' WHERE directory_id=?",
                (directory_id,),
            )
            connection.commit()
        finally:
            connection.close()
        assert service.index_status(directory_id).state == "incomplete"
        assert "中断" in service.index_status(directory_id).reason
    finally:
        store.close()


def test_depth_and_total_text_capacity_limits_are_reported_as_incomplete(tmp_path: Path, monkeypatch):
    import super_brain.personal_knowledge as knowledge_module

    root, store, _tasks, directory_id, service = _authorized_fixture(tmp_path)
    try:
        nested = root
        for index in range(knowledge_module.MAX_INDEX_DEPTH + 1):
            nested = nested / f"level{index}"
            nested.mkdir()
        (nested / "deep.md").write_text("nested text", encoding="utf-8")
        service.enable_indexing(directory_id, user_confirmed=True)
        result = service.build_index(directory_id, user_requested=True)
        assert result.state == "incomplete"
        assert "深度 4 上限" in result.reason
        assert service.search_index(directory_id, "nested").hits == ()
    finally:
        store.close()


def test_index_total_text_capacity_is_bounded(tmp_path: Path, monkeypatch):
    import super_brain.personal_knowledge as knowledge_module

    root, store, _tasks, directory_id, service = _authorized_fixture(tmp_path)
    try:
        service.enable_indexing(directory_id, user_confirmed=True)
        monkeypatch.setattr(knowledge_module, "MAX_INDEXED_TEXT_BYTES", 8)
        monkeypatch.setattr(knowledge_module, "MAX_TEXT_FILE_BYTES", 1024)
        result = service.build_index(directory_id, user_requested=True)
        assert result.state == "incomplete"
        assert result.text_bytes <= 8
        assert "容量上限" in result.reason
    finally:
        store.close()


def test_index_file_count_limit_is_bounded_and_incomplete(tmp_path: Path, monkeypatch):
    import super_brain.personal_knowledge as knowledge_module

    root, store, _tasks, directory_id, service = _authorized_fixture(tmp_path)
    try:
        service.enable_indexing(directory_id, user_confirmed=True)
        monkeypatch.setattr(knowledge_module, "MAX_INDEXED_FILES", 1)
        result = service.build_index(directory_id, user_requested=True)
        assert result.state == "incomplete"
        assert result.file_count <= 1
        assert "文件上限" in result.reason
    finally:
        store.close()


def test_directory_entry_limit_is_bounded_and_reported(tmp_path: Path, monkeypatch):
    import super_brain.personal_knowledge as knowledge_module

    root, store, _tasks, directory_id, service = _authorized_fixture(tmp_path)
    try:
        service.enable_indexing(directory_id, user_confirmed=True)
        monkeypatch.setattr(knowledge_module, "MAX_INDEX_ENTRIES", 2)
        result = service.build_index(directory_id, user_requested=True)
        assert result.state == "incomplete"
        assert "目录项上限" in result.reason
        assert result.file_count <= 2
    finally:
        store.close()


def test_symlinked_text_is_skipped_and_scope_is_reported_incomplete(tmp_path: Path, monkeypatch):
    import os

    root, store, _tasks, directory_id, service = _authorized_fixture(tmp_path)
    external = tmp_path / "outside.md"
    external.write_text("outside secret", encoding="utf-8")
    try:
        try:
            os.symlink(external, root / "linked.md")
        except (OSError, NotImplementedError):
            pytest.skip("当前测试环境不允许创建符号链接")
        service.enable_indexing(directory_id, user_confirmed=True)
        result = service.build_index(directory_id, user_requested=True)
        assert result.state == "incomplete"
        assert "链接、重解析点" in result.reason
        assert not service.search_index(directory_id, "outside secret").hits
    finally:
        store.close()


def test_individual_text_file_limit_stops_scan(tmp_path: Path, monkeypatch):
    import super_brain.personal_knowledge as knowledge_module

    root, store, _tasks, directory_id, service = _authorized_fixture(tmp_path)
    try:
        service.enable_indexing(directory_id, user_confirmed=True)
        monkeypatch.setattr(knowledge_module, "MAX_TEXT_FILE_BYTES", 20)
        result = service.build_index(directory_id, user_requested=True)
        assert result.state == "incomplete"
        assert "单文件" in result.reason and "停止" in result.reason
    finally:
        store.close()


def test_skipped_cloud_placeholder_is_reported_as_incomplete(tmp_path: Path, monkeypatch):
    import super_brain.file_operations as file_operations_module

    root, store, _tasks, directory_id, service = _authorized_fixture(tmp_path)
    placeholder = root / "placeholder.md"
    placeholder.write_bytes(b"cloud-only")
    monkeypatch.setattr(
        file_operations_module, "_is_cloud_placeholder_stat",
        lambda info: int(info.st_size) == len(b"cloud-only"),
    )
    try:
        service.enable_indexing(directory_id, user_confirmed=True)
        result = service.build_index(directory_id, user_requested=True)
        assert result.state == "incomplete"
        assert "链接、重解析点或不支持的云同步项目" in result.reason
        assert result.skipped_files >= 1
        assert not service.search_index(directory_id, "cloud-only").hits
    finally:
        store.close()


def test_indexing_is_cancelable_and_cross_service_revoke_serializes_with_file_read(
    tmp_path: Path, monkeypatch,
):
    import super_brain.personal_knowledge as knowledge_module

    root, store, _tasks, directory_id, service = _authorized_fixture(tmp_path)
    service.enable_indexing(directory_id, user_confirmed=True)
    started = threading.Event()
    release = threading.Event()
    original_read = knowledge_module._read_file_no_reparse

    def gated_read(current_root, path, identity):
        started.set()
        assert release.wait(2)
        return original_read(current_root, path, identity)

    monkeypatch.setattr(knowledge_module, "_read_file_no_reparse", gated_read)
    outcome = []

    def build():
        try:
            outcome.append(service.build_index(directory_id, user_requested=True))
        except Exception as exc:  # capture worker result for assertion below
            outcome.append(exc)

    worker = threading.Thread(target=build)
    revoke_ready = threading.Event()
    revoke_go = threading.Event()
    revoke_done = threading.Event()
    revoke_errors = []

    def revoke():
        other_store = LocalStore(store.database_path)
        try:
            other_tasks = TaskService(other_store, 10)
            revoke_ready.set()
            assert revoke_go.wait(4)
            other_tasks.set_file_directory_grant(directory_id, "file.search", "filesystem.search", False)
            revoke_done.set()
        except Exception as exc:
            revoke_errors.append(exc)
        finally:
            other_store.close()

    revoker = threading.Thread(target=revoke)
    revoker.start()
    assert revoke_ready.wait(2)
    worker.start()
    assert started.wait(2)
    revoke_go.set()
    assert not revoke_done.wait(0.05)
    release.set()
    worker.join(10)
    revoker.join(10)
    try:
        assert not worker.is_alive() and not revoker.is_alive()
        assert revoke_done.is_set()
        assert revoke_errors == []
        assert outcome
        with pytest.raises(PersonalKnowledgeError):
            service.search_index(directory_id, "青山")
    finally:
        store.close()


def test_second_layer_revoke_waits_for_bounded_read_and_clears_cache(tmp_path: Path, monkeypatch):
    import super_brain.personal_knowledge as knowledge_module

    _root, store, _tasks, directory_id, service = _authorized_fixture(tmp_path)
    service.enable_indexing(directory_id, user_confirmed=True)
    started = threading.Event()
    release = threading.Event()
    revoked = threading.Event()
    outcome = []
    original_read = knowledge_module._read_file_no_reparse

    def gated_read(root, path, identity):
        if not started.is_set():
            started.set()
            assert release.wait(3)
        return original_read(root, path, identity)

    monkeypatch.setattr(knowledge_module, "_read_file_no_reparse", gated_read)

    def build():
        try:
            outcome.append(service.build_index(directory_id, user_requested=True))
        except Exception as exc:
            outcome.append(exc)

    def revoke():
        try:
            service.disable_indexing(directory_id)
            revoked.set()
        except Exception as exc:
            outcome.append(exc)

    worker = threading.Thread(target=build)
    revoker = threading.Thread(target=revoke)
    worker.start()
    assert started.wait(2)
    revoker.start()
    assert not revoked.wait(0.05)
    release.set()
    worker.join(10)
    revoker.join(10)
    try:
        assert not worker.is_alive() and not revoker.is_alive()
        assert revoked.is_set()
        assert service.index_status(directory_id) is None
        assert service.search_index(directory_id, "青山").state == "not_indexed"
        with closing(sqlite3.connect(service.database_path)) as personal:
            assert personal.execute("SELECT COUNT(*) FROM indexed_text_files").fetchone()[0] == 0
    finally:
        release.set()
        store.close()


def test_diagnostic_package_never_includes_private_database_text_or_path(tmp_path: Path):
    import zipfile

    from super_brain.diagnostics import DiagnosticsService, write_diagnostic_package

    private = "PRIVATE_DIAG_SENTENCE_NEVER_EXPORT"
    root, store, _tasks, directory_id, service = _authorized_fixture(tmp_path)
    service.save_note("PRIVATE_DIAG_TITLE", private, ["PRIVATE_DIAG_TAG"], "PRIVATE_DIAG_SOURCE")
    service.enable_indexing(directory_id, user_confirmed=True)
    service.build_index(directory_id, user_requested=True)
    snapshot = DiagnosticsService(store, tmp_path / "app-data").run()
    target = tmp_path / "support.zip"
    try:
        write_diagnostic_package(snapshot, target)
        with zipfile.ZipFile(target) as archive:
            names = archive.namelist()
            payload = b"".join(archive.read(name) for name in names)
        assert "personal-knowledge.sqlite3" not in names
        assert private.encode() not in payload
        assert b"PRIVATE_DIAG_TITLE" not in payload
        assert b"PRIVATE_DIAG_TAG" not in payload
        assert b"PRIVATE_DIAG_SOURCE" not in payload
        assert str(root).encode() not in payload
    finally:
        store.close()


def test_quick_command_and_navigation_route_open_existing_personal_center(tmp_path: Path):
    from super_brain.navigation import NAVIGATION_FEATURES
    from super_brain.quick_commands import QuickCommandService

    store = LocalStore(tmp_path / "main.sqlite3")
    tasks = TaskService(store, 10)
    try:
        command = next(item for item in QuickCommandService(tasks).search("闪记")
                       if item.command_id == "quick.personal.knowledge")
        assert command.action == "personal_knowledge"
        assert command.required_skill is None  # Opening notes does not require file-search permission.
        feature = next(item for item in NAVIGATION_FEATURES if item.feature_id == "personal.center")
        assert feature.module_id == "quick_commands"
        assert "单独同意" in feature.description
    finally:
        store.close()


def test_gui_clipboard_import_is_one_time_read_only_and_close_cancels_index_without_waiting(monkeypatch):
    from concurrent.futures import Future
    from types import SimpleNamespace
    from unittest.mock import Mock

    import super_brain.personal_knowledge_gui as gui_module

    class FakeText:
        def __init__(self):
            self.value = ""

        def delete(self, *_args):
            self.value = ""

        def insert(self, _index, value):
            self.value += value

    class FakeClipboard:
        def __init__(self, *, owner_handle):
            assert owner_handle == 77

        def read_snapshot(self):
            return SimpleNamespace(text="one-time clipboard text")

    monkeypatch.setattr(gui_module, "WindowsClipboard", FakeClipboard)
    view = object.__new__(gui_module.PersonalKnowledgeWindow)
    view.window = SimpleNamespace(winfo_id=lambda: 77)
    view.note_body = FakeText()
    view.clear_preview = Mock()
    view.status_var = SimpleNamespace(set=Mock())
    view.read_clipboard_once()
    assert view.note_body.value == "one-time clipboard text"
    view.clear_preview.assert_called_once_with()
    assert "没有修改剪贴板" in view.status_var.set.call_args.args[0]

    running = Future()
    running.set_running_or_notify_cancel()
    event = threading.Event()
    destroyed = Mock()
    closed = Mock()
    view.closed = False
    view._cancel_event = event
    view._future = running
    view._future_kind = "index_build"
    view._poll_id = None
    view._pending_note = ("t", (), "", "private", None)
    view._note_rows = (SimpleNamespace(title="private title"),)
    view._directories = [{"canonical_path": "/private/path"}]
    view._selected_note_id = "private-id"
    for name in (
        "note_title_var", "note_tags_var", "note_source_var",
        "note_search_var", "directory_var", "index_query_var",
    ):
        setattr(view, name, SimpleNamespace(set=Mock()))
    view._hits = ()
    view._hit_by_id = {}
    view.note_body = SimpleNamespace(delete=Mock())
    view.preview = SimpleNamespace(configure=Mock(), delete=Mock())
    view.snippet = SimpleNamespace(configure=Mock(), delete=Mock())
    view.directory_combo = SimpleNamespace(configure=Mock())
    view.note_list = SimpleNamespace(get_children=lambda: (), delete=Mock())
    view.index_results = SimpleNamespace(get_children=lambda: (), delete=Mock())
    view.window = SimpleNamespace(destroy=destroyed)
    view.on_close = closed
    view.close_from_app()
    assert event.is_set()
    assert view.closed
    assert view._note_rows == ()
    assert view._directories == []
    assert view._selected_note_id is None
    view.directory_combo.configure.assert_called_once_with(values=())
    view.note_list.delete.assert_called_once_with()
    view.index_results.delete.assert_called_once_with()
    for name in (
        "note_title_var", "note_tags_var", "note_source_var",
        "note_search_var", "directory_var", "index_query_var",
    ):
        getattr(view, name).set.assert_called_once_with("")
    destroyed.assert_called_once_with()
    closed.assert_called_once_with()


def test_main_schema_and_historical_sample_survive_personal_feature_use(tmp_path: Path):
    store = LocalStore(tmp_path / "main.sqlite3")
    tasks = TaskService(store, 10)
    store.connection.execute(
        """INSERT INTO samples
           (collected_at_utc,cpu_name,cpu_percent,cpu_frequency_ghz,memory_total_bytes,
            memory_percent,power_state,unavailable_reasons_json)
           VALUES ('2026-10-24T00:00:00+00:00','fixture cpu',12.5,2.1,17179869184,40,
                   'plugged_in','{}')"""
    )
    store.create_task("legacy-task", "app.launch", origin="user", target_path="C:\\fixture.exe")
    store.connection.commit()
    schema_before = store.schema_version
    sample_count_before = store.connection.execute("SELECT COUNT(*) FROM samples").fetchone()[0]
    service = PersonalKnowledgeService(store.database_path, tmp_path / "app-data")
    try:
        service.save_note("personal", "not in the main store")
        assert store.schema_version == schema_before == 12
        assert store.connection.execute("SELECT COUNT(*) FROM samples").fetchone()[0] == sample_count_before
        assert store.get_task("legacy-task")["target_path"] == "C:\\fixture.exe"
        assert not store.connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name LIKE 'personal_%'"
        ).fetchone()
    finally:
        store.close()


def test_note_preview_clear_does_not_write_before_explicit_save(tmp_path: Path):
    from types import SimpleNamespace
    from unittest.mock import Mock

    from super_brain.personal_knowledge_gui import PersonalKnowledgeWindow

    class FakeVar:
        def __init__(self, value):
            self.value = value

        def get(self):
            return self.value

        def set(self, value):
            self.value = value

    class FakeText:
        def __init__(self, value=""):
            self.value = value

        def get(self, *_args):
            return self.value

        def configure(self, **_kwargs):
            return None

        def delete(self, *_args):
            self.value = ""

        def insert(self, _index, value):
            self.value = value

    view = object.__new__(PersonalKnowledgeWindow)
    view.note_title_var = FakeVar("preview title")
    view.note_tags_var = FakeVar("one, two")
    view.note_source_var = FakeVar("manual source")
    view.note_body = FakeText("not persisted until confirmed")
    view.preview = FakeText()
    view.preview_metrics_var = FakeVar("")
    view.save_button = SimpleNamespace(configure=Mock())
    view.status_var = FakeVar("")
    view._selected_note_id = None
    view.preview_note()
    assert view._pending_note is not None
    assert view.preview.value == "not persisted until confirmed"
    view.clear_preview()
    assert view._pending_note is None
    assert view.preview.value == ""
    assert not (tmp_path / "private" / "personal-knowledge.sqlite3").exists()


def test_preview_cancel_does_not_save_but_confirm_saves_locally(tmp_path: Path, monkeypatch):
    from concurrent.futures import Future
    from types import SimpleNamespace
    from unittest.mock import Mock

    import super_brain.personal_knowledge_gui as gui_module

    class FakeVar:
        def __init__(self, value):
            self.value = value

        def get(self):
            return self.value

        def set(self, value):
            self.value = value

    class FakeText:
        def __init__(self, value=""):
            self.value = value

        def get(self, *_args):
            return self.value

        def configure(self, **_kwargs):
            return None

        def delete(self, *_args):
            self.value = ""

        def insert(self, _index, value):
            self.value = value

    class ImmediateExecutor:
        def submit(self, function):
            future = Future()
            try:
                future.set_result(function())
            except BaseException as exc:
                future.set_exception(exc)
            return future

    service = PersonalKnowledgeService(tmp_path / "main.sqlite3", tmp_path / "private")
    view = object.__new__(gui_module.PersonalKnowledgeWindow)
    view.service = service
    view.executor = ImmediateExecutor()
    view.closed = False
    view._future = None
    view._future_kind = None
    view._cancel_event = None
    view._selected_note_id = None
    view.status_var = FakeVar("")
    view.note_title_var = FakeVar("临时资料")
    view.note_tags_var = FakeVar("课程, 复习")
    view.note_source_var = FakeVar("用户手动粘贴")
    view.note_body = FakeText("本地留存内容")
    view.preview = FakeText()
    view.preview_metrics_var = FakeVar("")
    view.save_button = SimpleNamespace(configure=Mock())
    view.window = SimpleNamespace()
    view._schedule_poll = Mock()
    view._on_success = None
    view.preview_note()

    decisions = iter((False, True))
    monkeypatch.setattr(gui_module.messagebox, "askyesno", lambda *_args, **_kwargs: next(decisions))
    view.confirm_save()
    assert not service.database_path.exists()
    view.confirm_save()
    assert service.search_notes("本地留存内容")
    assert service.get_note(service.search_notes("本地留存内容")[0].note_id).body == "本地留存内容"



@pytest.mark.skipif(os.name != "nt", reason="Windows file identity and 8.3 alias coverage")
def test_windows_read_handle_uses_python_identity_units_and_alias_aware_scope(tmp_path: Path):
    root = tmp_path / "authorized"
    root.mkdir()
    source = root / "indexed text.txt"
    source.write_text("private indexed text", encoding="utf-8")
    short_root = Path(_windows_short_path(root))
    if str(short_root).casefold() == str(root).casefold():
        pytest.skip("This volume does not expose an 8.3 alias for the fixture")

    expected = file_identity(source)
    assert _read_file_no_reparse(short_root, source, expected) == b"private indexed text"
    assert file_identity(Path(_windows_short_path(source))) == expected

    outside = tmp_path / "outside.txt"
    outside.write_text("not authorized", encoding="utf-8")
    with pytest.raises(FileSafetyError):
        _read_file_no_reparse(short_root, outside, file_identity(outside))
