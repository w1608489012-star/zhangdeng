"""Private flash-note adapter tests using fresh synthetic SQLite databases only."""
from __future__ import annotations

import hashlib
import json
import os
import ast
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import time
import tracemalloc

import pytest

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
for candidate in (APP_ROOT, REPOSITORY_ROOT / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from super_brain.storage import LocalStore  # noqa: E402
from super_brain.tasking import TaskService  # noqa: E402
from workspace_core_bridge import _IsolatedResource  # noqa: E402
from deferred_device_shutdown import DeferredDeviceShutdown  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from domain.personal_knowledge_lab import (  # noqa: E402
    KnowledgeLabError,
    PersonalKnowledgeLabAdapter,
)


def _lab(root: Path) -> PersonalKnowledgeLabAdapter:
    main_path = root / "isolated-main.sqlite3"
    store = LocalStore(main_path)
    store.close()
    return PersonalKnowledgeLabAdapter.from_isolated_paths(root, main_path)


def _index_lab(root: Path):
    main_path = root / "isolated-main.sqlite3"
    store = LocalStore(main_path)
    tasks = TaskService(store, sample_interval_seconds=5)
    lab = PersonalKnowledgeLabAdapter.from_isolated_paths(root, main_path, tasks=tasks)
    lab.attach_fixed_index_lab(tasks)
    if hasattr(lab, "set_index_view_active"):
        assert lab.set_index_view_active(True)
    return lab, store, tasks


def _wait_index_job(lab: PersonalKnowledgeLabAdapter, timeout: float = 20.0) -> bool:
    future = lab._index_future
    assert future is not None
    generation = lab._index_job_generation
    future.result(timeout=timeout)
    return lab.finish_index_job(generation, future)


def _wait_clear_job(lab: PersonalKnowledgeLabAdapter, timeout: float = 20.0) -> bool:
    future = lab._clear_future
    assert future is not None
    future.result(timeout=timeout)
    return lab.finish_clear(future)


def _drain_index_future(lab: PersonalKnowledgeLabAdapter) -> None:
    future = lab._index_future
    if future is None:
        return
    try:
        future.result(timeout=20)
    except BaseException:
        pass
    if lab._index_busy:
        try:
            lab.finish_index_job(lab._index_job_generation, future)
        except BaseException:
            pass


def _authorize_index_directory(lab: PersonalKnowledgeLabAdapter, alias="research", recursive=True):
    assert lab.select_index_directory(alias)
    preview = lab.preview_index_directory_authorization(alias, recursive)
    assert preview and preview["token"]
    confirmed = lab.confirm_index_directory_authorization(str(preview["token"]))
    assert confirmed, lab.status
    return confirmed

def _start_index_build(lab: PersonalKnowledgeLabAdapter) -> bool:
    if not hasattr(lab, "preview_index_build"):
        return lab.start_index_build()
    preview = lab.preview_index_build()
    assert preview and preview["token"]
    return lab.confirm_index_build(str(preview["token"]))


def _revoke_index_body(lab: PersonalKnowledgeLabAdapter) -> bool:
    if not hasattr(lab, "preview_index_body_revoke"):
        return lab.revoke_index_body_consent()
    preview = lab.preview_index_body_revoke()
    assert preview and preview["token"]
    return lab.confirm_index_body_revoke(str(preview["token"]))


def _revoke_index_directory(lab: PersonalKnowledgeLabAdapter) -> bool:
    if not hasattr(lab, "preview_index_directory_revoke"):
        return lab.revoke_index_directory_search()
    preview = lab.preview_index_directory_revoke()
    assert preview and preview["token"]
    return lab.confirm_index_directory_revoke(str(preview["token"]))


def _set_index_view_active(lab: PersonalKnowledgeLabAdapter, active: bool) -> bool:
    if not hasattr(lab, "set_index_view_active"):
        return True
    return lab.set_index_view_active(active)


def _authorize_index_body(lab: PersonalKnowledgeLabAdapter):
    preview = lab.preview_index_body_consent()
    assert preview and preview["token"]
    return lab.confirm_index_body_consent(str(preview["token"]))


def _save(lab: PersonalKnowledgeLabAdapter, *, title="合成闪记", body="合成正文",
          tags=("合成",), source="测试输入") -> str:
    assert lab.new_note()
    lab.edit_draft(title=title, body=body, tags=tags, source_note=source)
    preview = lab.preview_save()
    assert preview and preview["kind"] == "save"
    assert lab.confirm_save(str(preview["token"]))
    return str(lab._service.list_notes()[0].note_id)


def _private_count(lab: PersonalKnowledgeLabAdapter) -> int:
    return len(lab._service.list_notes())


def _file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_red_pk02_04_isolated_resource_owner_preserves_database_when_closer_refuses():
    with tempfile.TemporaryDirectory(prefix="knowledge-fix01-resource-close-refusal-") as tmp:
        temporary = tempfile.TemporaryDirectory(prefix="knowledge-fix01-resource-root-", dir=tmp)
        root = Path(temporary.name)
        database = root / "owner.sqlite3"
        store = LocalStore(database)
        resource = _IsolatedResource(store, None, temporary, database)
        resource.register_closer(lambda: False)
        try:
            with pytest.raises(RuntimeError):
                resource.close()
            assert not resource.closed
            assert root.exists()
            assert database.exists()
            assert store.connection.execute("SELECT 1").fetchone()[0] == 1
        finally:
            store.close()
            temporary.cleanup()


def test_red_pk02_04_deferred_shutdown_rejects_false_resource_close_in_both_paths():
    app = QGuiApplication.instance() or QGuiApplication([])

    class IdleBridge:
        shutdownComplete = True

        @staticmethod
        def shutdown():
            return None

        @staticmethod
        def waitForShutdown(_timeout_ms):
            return True

    normal = DeferredDeviceShutdown(
        app, history_bridge=IdleBridge(), device_core04_bridge=IdleBridge(),
        close_resources=lambda: False,
    )
    normal._requested = True
    normal._poll()
    assert not normal.complete
    assert normal.state == "cleanup_failed"

    unexpected = DeferredDeviceShutdown(
        app, history_bridge=IdleBridge(), device_core04_bridge=IdleBridge(),
        close_resources=lambda: False,
    )
    assert not unexpected.wait_bounded_and_close(1)
    assert not unexpected.complete
    assert unexpected.state == "cleanup_failed"


def _source_facts(root: Path):
    return tuple(sorted(
        (path.relative_to(root).as_posix(), path.stat().st_size,
         path.stat().st_mtime_ns, _file_hash(path))
        for path in root.rglob("*") if path.is_file()
    ))


def test_read_preview_cancel_and_search_are_lazy_and_do_not_write_main_database():
    with tempfile.TemporaryDirectory(prefix="knowledge-lazy-") as tmp:
        root = Path(tmp)
        main_path = root / "isolated-main.sqlite3"
        store = LocalStore(main_path)
        store.close()
        before = _file_hash(main_path)
        lab = PersonalKnowledgeLabAdapter.from_isolated_paths(root, main_path)
        try:
            assert lab.activate()
            assert lab.state == "not_initialized"
            assert not lab.initialized
            assert not lab._database_path.exists()
            assert lab.new_note()
            lab.edit_draft(title="合成预览", body="draft-only")
            preview = lab.preview_save()
            assert preview and not lab.initialized
            assert lab.cancel_confirmation(str(preview["token"]))
            assert lab.search_sync_for_test("不存在的合成词")
            assert lab.state == "not_initialized"
            assert not lab.initialized
            assert _file_hash(main_path) == before
        finally:
            lab.close()


def test_real_v1_save_unicode_tags_source_and_private_identity_tokens():
    with tempfile.TemporaryDirectory(prefix="knowledge-save-") as tmp:
        root = Path(tmp)
        lab = _lab(root)
        try:
            main_before = _file_hash(root / "isolated-main.sqlite3")
            note_id = _save(
                lab, title="  闪记 🏮  ", body="跨进程 UTF-8 合成正文",
                tags=("标签", " 标签 ", "实验"), source="  人工合成输入  ",
            )
            assert len(lab._service.list_notes()) == 1
            note = lab._service.get_note(note_id)
            assert note is not None
            assert note.title == "闪记 🏮"
            assert note.tags == ("标签", "实验")
            assert note.source_note == "人工合成输入"
            assert note.body == "跨进程 UTF-8 合成正文"
            assert lab._database_path.parent != (root / "isolated-main.sqlite3").parent
            assert lab._database_path != root / "isolated-main.sqlite3"
            lab.activate()
            row = lab.rows[0]
            assert set(row) == {"token", "title", "tags", "updatedAt"}
            assert note_id not in json.dumps(row, ensure_ascii=False)
            assert "跨进程 UTF-8 合成正文" not in json.dumps(row, ensure_ascii=False)
            assert lab.select_note(str(row["token"]))
            assert lab.draft_body == "跨进程 UTF-8 合成正文"
            assert lab.search_sync_for_test("utf-8")
            assert lab.count == 1
            assert _file_hash(root / "isolated-main.sqlite3") == main_before
        finally:
            lab.close()


def test_utf8_size_boundary_matches_v1_bytes_not_character_count():
    with tempfile.TemporaryDirectory(prefix="knowledge-boundary-") as tmp:
        lab = _lab(Path(tmp))
        try:
            assert lab.new_note()
            body_65536 = "a" * 65533 + "界"
            assert len(body_65536.encode("utf-8")) == 65536
            lab.edit_draft(title="边界", body=body_65536)
            preview = lab.preview_save()
            assert preview["utf8Bytes"] == 65536
            assert lab.confirm_save(str(preview["token"]))
            row = lab.rows[0]
            assert lab.select_note(str(row["token"]))
            lab.edit_draft(body=body_65536 + "a")
            assert lab.preview_save() == {}
            assert _private_count(lab) == 1
            assert lab.dirty
        finally:
            lab.close()


def test_no_change_save_and_old_or_repeated_confirmation_are_zero_write():
    with tempfile.TemporaryDirectory(prefix="knowledge-token-") as tmp:
        lab = _lab(Path(tmp))
        try:
            note_id = _save(lab)
            row = lab.rows[0]
            assert lab.select_note(str(row["token"]))
            assert lab.preview_save() == {}
            assert _private_count(lab) == 1
            lab.edit_draft(title="修改后草稿")
            preview = lab.preview_save()
            token = str(preview["token"])
            lab.edit_draft(body="令牌编辑后失效")
            assert not lab.confirm_save(token)
            current = lab._service.get_note(note_id)
            assert current is not None and current.title == "合成闪记"
            next_preview = lab.preview_save()
            next_token = str(next_preview["token"])
            assert lab.confirm_save(next_token)
            assert not lab.confirm_save(next_token)
            assert _private_count(lab) == 1
        finally:
            lab.close()


def test_stale_deleted_edit_never_resurrects_v1_upsert_identity():
    with tempfile.TemporaryDirectory(prefix="knowledge-stale-id-") as tmp:
        lab = _lab(Path(tmp))
        try:
            note_id = _save(lab)
            assert lab.select_note(str(lab.rows[0]["token"]))
            lab.edit_draft(title="本地草稿")
            preview = lab.preview_save()
            assert lab._service.delete_note(note_id)
            assert not lab.confirm_save(str(preview["token"]))
            assert lab._service.get_note(note_id) is None
            assert lab.dirty
            assert "草稿" in lab.status
        finally:
            lab.close()


def test_external_same_id_change_after_preview_is_detected_and_draft_preserved():
    with tempfile.TemporaryDirectory(prefix="knowledge-drift-") as tmp:
        lab = _lab(Path(tmp))
        try:
            note_id = _save(lab)
            assert lab.select_note(str(lab.rows[0]["token"]))
            lab.edit_draft(title="本地草稿")
            preview = lab.preview_save()
            lab._service.save_note("外部新值", "外部合成正文", note_id=note_id)
            assert not lab.confirm_save(str(preview["token"]))
            current = lab._service.get_note(note_id)
            assert current is not None and current.title == "外部新值"
            assert lab.draft_title == "本地草稿"
            assert lab.dirty
            assert "没有写入" in lab.status
        finally:
            lab.close()


def test_same_named_notes_have_distinct_opaque_tokens_and_old_refresh_tokens_expire():
    with tempfile.TemporaryDirectory(prefix="knowledge-same-name-") as tmp:
        lab = _lab(Path(tmp))
        try:
            id1 = _save(lab, body="第一条")
            assert lab.new_note()
            lab.edit_draft(title="合成闪记", body="第二条")
            preview = lab.preview_save()
            assert lab.confirm_save(str(preview["token"]))
            lab.activate()
            rows = [row for row in lab.rows if row["title"] == "合成闪记"]
            assert len(rows) == 2
            ids = {row.note_id for row in lab._service.list_notes()}
            assert id1 in ids and len(ids) == 2
            tokens = [str(row["token"]) for row in rows]
            assert len(set(tokens)) == 2
            assert lab.refresh()
            assert not lab.select_note(tokens[0])
            assert "过期" in lab.status
        finally:
            lab.close()


def test_search_and_preview_are_plain_data_and_not_duplicated_to_main_or_task_tables():
    with tempfile.TemporaryDirectory(prefix="knowledge-privacy-") as tmp:
        root = Path(tmp)
        lab = _lab(root)
        try:
            sentinel = "<script>synthetic-private-sentinel</script>"
            _save(lab, title="合成隐私测试", body=sentinel, tags=("私密哨兵",))
            lab.activate()
            assert lab.search_sync_for_test("synthetic-private-sentinel")
            assert lab.count == 1
            token = str(lab.rows[0]["token"])
            assert lab.select_note(token)
            assert lab.draft_body == sentinel
            conn = sqlite3.connect(root / "isolated-main.sqlite3")
            try:
                tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                assert "tasks" not in tables or conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 0
                assert "task_events" not in tables or conn.execute("SELECT COUNT(*) FROM task_events").fetchone()[0] == 0
            finally:
                conn.close()
            assert sentinel not in lab.status
        finally:
            lab.close()


def test_save_exception_after_commit_is_verified_once_without_duplicate():
    with tempfile.TemporaryDirectory(prefix="knowledge-after-commit-") as tmp:
        lab = _lab(Path(tmp))
        try:
            assert lab.new_note()
            lab.edit_draft(title="提交后异常", body="合成证据")
            preview = lab.preview_save()
            original = lab._service.save_note
            called = 0

            def commit_then_raise(*args, **kwargs):
                nonlocal called
                called += 1
                result = original(*args, **kwargs)
                raise RuntimeError("synthetic post-commit failure")

            lab._service.save_note = commit_then_raise
            assert lab.confirm_save(str(preview["token"]))
            assert called == 1
            assert _private_count(lab) == 1
            assert "回读核验" in lab.status
        finally:
            lab.close()


def test_save_failure_before_commit_keeps_draft_and_does_not_claim_success():
    with tempfile.TemporaryDirectory(prefix="knowledge-before-commit-") as tmp:
        lab = _lab(Path(tmp))
        try:
            assert lab.new_note()
            lab.edit_draft(title="提交前异常", body="合成草稿")
            preview = lab.preview_save()

            def fail_before_commit(*args, **kwargs):
                raise RuntimeError("synthetic failure")

            lab._service.save_note = fail_before_commit
            assert not lab.confirm_save(str(preview["token"]))
            assert lab.dirty
            assert not lab.initialized
            assert "未完成" in lab.status
        finally:
            lab.close()


def test_readback_failure_locks_writes_until_explicit_read_only_recovery():
    with tempfile.TemporaryDirectory(prefix="knowledge-readback-unknown-") as tmp:
        lab = _lab(Path(tmp))
        try:
            assert lab.new_note()
            lab.edit_draft(title="回读异常", body="合成数据")
            preview = lab.preview_save()
            original = lab._service.get_note
            calls = 0

            def fail_once(note_id):
                nonlocal calls
                calls += 1
                if calls == 2:
                    raise RuntimeError("synthetic readback failure")
                return original(note_id)

            lab._service.get_note = fail_once
            assert not lab.confirm_save(str(preview["token"]))
            assert lab.unresolved
            assert lab.state == "unknown"
            with pytest.raises(KnowledgeLabError):
                lab.preview_save()
            lab._service.get_note = original
            assert lab.verify_uncertain()
            assert not lab.unresolved
            assert _private_count(lab) == 1
        finally:
            lab.close()


def test_delete_requires_exact_confirmation_and_readback_and_cancel_is_no_write():
    with tempfile.TemporaryDirectory(prefix="knowledge-delete-") as tmp:
        lab = _lab(Path(tmp))
        try:
            note_id = _save(lab)
            lab.activate()
            assert lab.select_note(str(lab.rows[0]["token"]))
            before = _private_count(lab)
            preview = lab.prepare_delete()
            assert preview["kind"] == "delete"
            token = str(preview["token"])
            assert lab.cancel_confirmation(token)
            assert not lab.confirm_delete(token)
            assert _private_count(lab) == before
            preview = lab.prepare_delete()
            assert lab.confirm_delete(str(preview["token"]))
            assert lab._service.get_note(note_id) is None
            assert _private_count(lab) == 0
            assert not lab.confirm_delete(str(preview["token"]))
        finally:
            lab.close()


def test_delete_exception_after_change_stays_unknown_and_locks_mutations():
    with tempfile.TemporaryDirectory(prefix="knowledge-delete-unknown-") as tmp:
        lab = _lab(Path(tmp))
        try:
            note_id = _save(lab)
            lab.activate()
            assert lab.select_note(str(lab.rows[0]["token"]))
            preview = lab.prepare_delete()
            original = lab._service.delete_note

            def delete_then_raise(note_id_arg):
                original(note_id_arg)
                raise RuntimeError("synthetic post-delete failure")

            lab._service.delete_note = delete_then_raise
            assert not lab.confirm_delete(str(preview["token"]))
            assert lab._service.get_note(note_id) is None
            assert lab.state == "unknown"
            assert "无法确认" in lab.status
            with pytest.raises(KnowledgeLabError):
                lab.prepare_clear()
            assert "锁定" in lab.status
            assert not lab.prepare_close()
            assert lab.confirm_abandon_temporary_record()
            assert not lab.unresolved
        finally:
            lab.close()


def test_clear_snapshot_drift_cancel_and_confirmed_clear_are_verified():
    with tempfile.TemporaryDirectory(prefix="knowledge-clear-") as tmp:
        lab = _lab(Path(tmp))
        try:
            id1 = _save(lab, title="同名", body="一")
            assert lab.new_note()
            lab.edit_draft(title="同名", body="二")
            p = lab.preview_save()
            assert lab.confirm_save(str(p["token"]))
            lab.activate()
            rows_before = _private_count(lab)
            assert rows_before == 2
            stale = lab.prepare_clear()
            lab._service.save_note("并发新增", "合成值", note_id="synthetic-external-id")
            assert not lab.confirm_clear(str(stale["token"]))
            assert _private_count(lab) == 3
            lab.refresh()
            p = lab.prepare_clear()
            assert p["count"] == 3
            token = str(p["token"])
            assert lab.cancel_confirmation(token)
            assert not lab.confirm_clear(token)
            assert _private_count(lab) == 3
            p = lab.prepare_clear()
            assert lab.confirm_clear(str(p["token"]))
            assert lab.busy
            assert _wait_clear_job(lab)
            assert _private_count(lab) == 0
            assert lab.state == "empty"
            assert id1
        finally:
            lab.close()


def test_clear_confirmation_preflight_catches_same_summary_body_change_without_delete():
    with tempfile.TemporaryDirectory(prefix="knowledge-clear-content-race-") as tmp:
        lab = _lab(Path(tmp))
        try:
            note_id = _save(lab, body="before")
            preview = lab.prepare_clear()
            connection = sqlite3.connect(lab._database_path)
            try:
                connection.execute(
                    "UPDATE flash_notes SET body=? WHERE note_id=?", ("after", note_id),
                )
                connection.commit()
            finally:
                connection.close()
            assert not lab.confirm_clear(str(preview["token"]))
            assert lab._clear_future is None
            current = lab._service.get_note(note_id)
            assert current is not None and current.body == "after"
            assert lab.state == "conflict"
            assert not lab.unresolved
        finally:
            lab.close()


def test_clear_worker_preflight_catches_note_added_after_confirm_before_worker_runs():
    with tempfile.TemporaryDirectory(prefix="knowledge-clear-add-race-") as tmp:
        lab = _lab(Path(tmp))
        try:
            _save(lab, title="已确认集合", body="合成正文")
            preview = lab.prepare_clear()
            original_submit = lab._executor.submit

            def insert_then_submit(callback, *args, **kwargs):
                lab._service.save_note("确认后新增", "合成内容", note_id="synthetic-added-after-confirm")
                return original_submit(callback, *args, **kwargs)

            lab._executor.submit = insert_then_submit
            assert lab.confirm_clear(str(preview["token"]))
            future = lab._clear_future
            assert future is not None
            assert future.result(timeout=10)["outcome"] == "changed_before_write"
            assert not lab.finish_clear(future)
            assert _private_count(lab) == 2
            assert not lab.unresolved
            assert "变化" in lab.status
        finally:
            lab.close()


def test_confirmation_expiry_is_fail_closed_and_keeps_note_data():
    with tempfile.TemporaryDirectory(prefix="knowledge-expiry-") as tmp:
        lab = _lab(Path(tmp))
        try:
            assert lab.new_note()
            lab.edit_draft(title="过期确认", body="合成值")
            preview = lab.preview_save()
            lab._intent = lab._intent.__class__(
                lab._intent.token, lab._intent.kind, lab._intent.generation,
                lab._intent.target_id, lab._intent.baseline, lab._intent.draft,
                lab._intent.summaries, lab._intent.full_notes, time.monotonic() - 1,
            )
            assert not lab.confirm_save(str(preview["token"]))
            assert not lab.initialized
            assert lab.dirty
        finally:
            lab.close()


def test_unexpected_preexisting_database_is_rejected_before_v1_service_use():
    with tempfile.TemporaryDirectory(prefix="knowledge-preexisting-") as tmp:
        root = Path(tmp)
        main = root / "isolated-main.sqlite3"
        LocalStore(main).close()
        data = root / "app-data" / "knowledge"
        data.mkdir(parents=True)
        (data / "personal-knowledge.sqlite3").write_bytes(b"synthetic unexpected sentinel")
        with pytest.raises(KnowledgeLabError):
            PersonalKnowledgeLabAdapter.from_isolated_paths(root, main)


def test_hard_linked_private_database_and_unknown_directory_content_are_rejected():
    with tempfile.TemporaryDirectory(prefix="knowledge-hardlink-") as tmp:
        root = Path(tmp)
        main = root / "isolated-main.sqlite3"
        LocalStore(main).close()
        data = root / "app-data" / "knowledge"
        data.mkdir(parents=True)
        private = data / "personal-knowledge.sqlite3"
        try:
            os.link(main, private)
        except (OSError, NotImplementedError) as exc:
            pytest.skip(f"hard links are not available in this environment: {type(exc).__name__}")
        with pytest.raises(KnowledgeLabError):
            PersonalKnowledgeLabAdapter.from_isolated_paths(root, main)

    with tempfile.TemporaryDirectory(prefix="knowledge-unknown-child-") as tmp:
        root = Path(tmp)
        main = root / "isolated-main.sqlite3"
        LocalStore(main).close()
        data = root / "app-data" / "knowledge"
        data.mkdir(parents=True)
        (data / "synthetic-unknown-child.bin").write_bytes(b"synthetic sentinel")
        with pytest.raises(KnowledgeLabError):
            PersonalKnowledgeLabAdapter.from_isolated_paths(root, main)


def test_database_file_replacement_after_first_save_is_blocked():
    with tempfile.TemporaryDirectory(prefix="knowledge-replaced-") as tmp:
        lab = _lab(Path(tmp))
        try:
            _save(lab)
            path = lab._database_path
            original = path.read_bytes()
            replacement = path.with_suffix(".replacement")
            replacement.write_bytes(original)
            path.unlink()
            replacement.replace(path)
            assert not lab.refresh()
            assert "身份" in lab.status or "安全" in lab.status
        finally:
            lab.close()


def test_mode_route_and_qml_privacy_contract_are_explicit():
    app_main = (APP_ROOT / "main.py").read_text(encoding="utf-8")
    routes = (APP_ROOT / "domain" / "workspace_state.py").read_text(encoding="utf-8")
    app_qml = (APP_ROOT / "qml" / "App.qml").read_text(encoding="utf-8")
    page_qml = (APP_ROOT / "qml" / "pages" / "PersonalKnowledgePage.qml").read_text(encoding="utf-8")
    assert "--dev-knowledge-lab" in app_main
    assert "knowledge_lab=options.dev_knowledge_lab" in app_main
    assert "personal-knowledge" in routes
    assert 'shell.currentPage === "personal-knowledge"' in app_qml
    assert "TextEdit.PlainText" in page_qml
    assert "personalKnowledge.confirmSave(token)" in page_qml
    assert "personalKnowledge.confirmDelete(token)" in page_qml
    assert "personalKnowledge.confirmClear(token)" in page_qml
    assert "note_id" not in page_qml
    domain_source = (APP_ROOT / "domain" / "personal_knowledge_lab.py").read_text(encoding="utf-8")
    assert "enable_indexing" in domain_source
    assert "build_index" in domain_source
    assert "clipboard" not in domain_source.lower()
    assert "subprocess" not in domain_source


def test_knowledge_mode_requires_isolated_store_and_excludes_other_labs():
    pytest.importorskip("PySide6")
    from main import resolve_session_mode

    assert resolve_session_mode(isolated_db=True, plan_lab=False, knowledge_lab=True) == "isolated_knowledgelab"
    with pytest.raises(ValueError, match="require the isolated workspace database"):
        resolve_session_mode(isolated_db=False, plan_lab=False, knowledge_lab=True)
    with pytest.raises(ValueError, match="mutually exclusive"):
        resolve_session_mode(isolated_db=True, plan_lab=False, knowledge_lab=True, file_lab=True)


def test_delete_preview_bridge_slot_accepts_the_zero_argument_qml_call():
    bridge_source = (APP_ROOT / "personal_knowledge_bridge.py").read_text(encoding="utf-8")
    qml_source = (APP_ROOT / "qml" / "pages" / "PersonalKnowledgePage.qml").read_text(encoding="utf-8")
    tree = ast.parse(bridge_source)
    method = next(
        node for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == "prepareDelete"
    )
    slot = method.decorator_list[0]
    assert isinstance(slot, ast.Call) and isinstance(slot.func, ast.Name) and slot.func.id == "Slot"
    assert not slot.args, "QML calls prepareDelete() without arguments"
    assert any(keyword.arg == "result" for keyword in slot.keywords)
    assert "personalKnowledge.prepareDelete()" in qml_source


def test_isolated_qml_page_component_loads_when_qt_is_available():
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from personal_knowledge_bridge import PersonalKnowledgeBridge

    app = QGuiApplication.instance() or QGuiApplication([])
    engine = QQmlEngine()
    bridge = PersonalKnowledgeBridge(None)
    assert bridge.metaObject().indexOfSlot("prepareDelete()") >= 0
    engine.rootContext().setContextProperty("personalKnowledge", bridge)
    component = QQmlComponent(engine)
    component.loadUrl(QUrl.fromLocalFile(str(APP_ROOT / "qml" / "pages" / "PersonalKnowledgePage.qml")))
    assert component.status() == QQmlComponent.Ready, "\n".join(error.toString() for error in component.errors())
    page = component.create()
    assert page is not None
    assert page.objectName() == "personalKnowledgePage"
    page.deleteLater()
    engine.deleteLater()
    app.processEvents()


def test_search_worker_discards_stale_result_and_close_waits_for_connection_owner():
    with tempfile.TemporaryDirectory(prefix="knowledge-worker-") as tmp:
        lab = _lab(Path(tmp))
        try:
            _save(lab)
            lab.activate()
            assert lab.rows
            original = lab._service.search_notes
            entered = threading.Event()
            release = threading.Event()

            def delayed(query, limit=500):
                entered.set()
                assert release.wait(5)
                return original(query, limit)

            lab._service.search_notes = delayed
            generation, future = lab.begin_search("合成")
            assert future is not None and entered.wait(2)
            lab.edit_draft(title="搜索期间草稿")
            release.set()
            future.result(timeout=5)
            assert not lab.finish_search(generation, future)
            assert lab.draft_title == "搜索期间草稿"
            assert lab.state == "draft"
        finally:
            lab.close()


def test_close_refuses_while_inflight_v1_search_owns_connection_without_blocking():
    with tempfile.TemporaryDirectory(prefix="knowledge-close-owner-") as tmp:
        lab = _lab(Path(tmp))
        _save(lab)
        lab.activate()
        entered = threading.Event()
        release = threading.Event()
        original = lab._service.search_notes

        def delayed(query, limit=500):
            entered.set()
            assert release.wait(5)
            return original(query, limit)

        lab._service.search_notes = delayed
        _, future = lab.begin_search("合成")
        assert future is not None and entered.wait(2)
        started = time.monotonic()
        try:
            assert not lab.close(), "close must refuse rather than block the GUI owner"
            assert time.monotonic() - started < 0.25
            assert lab.shutdown_ready is False
            assert future.running()
        finally:
            release.set()
        future.result(timeout=5)
        lab.finish_search(lab._generation, future)
        assert lab.close()
        assert future.done()
        assert lab._closed


@pytest.mark.parametrize("kind", ["delete", "clear"])
def test_red_postcommit_readback_failure_keeps_mutation_locked(kind, monkeypatch):
    """RED: V1 commit succeeds, then the first result readback fails."""
    with tempfile.TemporaryDirectory(prefix="knowledge-pk01-01-red-") as tmp:
        lab = _lab(Path(tmp))
        try:
            note_id = _save(lab)
            if kind == "delete":
                assert lab.select_note(lab.rows[0]["token"])
                preview = lab.prepare_delete()
                token = str(preview["token"])
                mutator_name = "delete_note"
                original_mutator = lab._service.delete_note
                original_summaries = lab._summaries
                committed = {"value": False}

                def commit_then_read_fails(target):
                    result = original_mutator(target)
                    committed["value"] = True
                    return result

                def fail_after_commit():
                    if committed["value"]:
                        raise OSError("synthetic post-commit readback failure")
                    return original_summaries()

                monkeypatch.setattr(lab._service, mutator_name, commit_then_read_fails)
                monkeypatch.setattr(lab, "_summaries", fail_after_commit)
                assert not lab.confirm_delete(token)
                assert lab._service.get_note(note_id) is None  # independent fact
            else:
                preview = lab.prepare_clear()
                token = str(preview["token"])
                original_mutator = lab._service.clear_notes
                original_summaries = lab._summaries
                committed = {"value": False}

                def commit_then_read_fails():
                    result = original_mutator()
                    committed["value"] = True
                    return result

                def fail_after_commit():
                    if committed["value"]:
                        raise OSError("synthetic post-commit readback failure")
                    return original_summaries()

                monkeypatch.setattr(lab._service, "clear_notes", commit_then_read_fails)
                monkeypatch.setattr(lab, "_summaries", fail_after_commit)
                assert lab.confirm_clear(token)
                assert not _wait_clear_job(lab)
                assert lab._service.list_notes() == ()  # independent fact
            assert committed["value"]
            assert lab.unresolved
            assert lab._unknown_intent is not None
            assert lab.state == "unknown"
            with pytest.raises(KnowledgeLabError):
                lab.preview_save()
            monkeypatch.setattr(lab, "_summaries", original_summaries)
            assert lab.verify_uncertain()
            assert not lab.unresolved
        finally:
            lab.close()


def test_red_prepare_close_blocks_and_cancels_inflight_private_worker():
    """RED: close protection currently ignores an in-flight private read."""
    with tempfile.TemporaryDirectory(prefix="knowledge-pk01-02-red-") as tmp:
        lab = _lab(Path(tmp))
        entered = threading.Event()
        release = threading.Event()
        try:
            _save(lab)
            lab.activate()
            original = lab._service.search_notes

            def delayed(query, limit=500):
                entered.set()
                assert release.wait(5)
                return original(query, limit)

            lab._service.search_notes = delayed
            _, future = lab.begin_search("合成")
            assert future is not None and entered.wait(2)
            assert not lab.prepare_close()
            assert lab.busy
            assert not lab._closed
        finally:
            release.set()
            if lab._future is not None:
                lab._future.result(timeout=5)
                lab.finish_search(lab._generation, lab._future)
            lab.close()


def test_red_close_cannot_discard_an_unresolved_private_write_anchor():
    """RED: direct owner close currently clears unknown evidence silently."""
    with tempfile.TemporaryDirectory(prefix="knowledge-pk01-02-anchor-red-") as tmp:
        lab = _lab(Path(tmp))
        try:
            _save(lab)
            preview = lab.prepare_clear()
            intent = lab._intent
            assert intent is not None and preview
            lab._uncertain = True
            lab._unknown_intent = intent
            lab._state = "unknown"
            assert not lab.close()
            assert lab.unresolved
            assert lab._unknown_intent is intent
        finally:
            # Test cleanup models the user's explicitly confirmed temporary discard.
            if not lab._closed:
                lab.confirm_abandon_temporary_record()
                lab.close()


def test_confirmed_clear_worker_is_drained_before_private_store_close(monkeypatch):
    with tempfile.TemporaryDirectory(prefix="knowledge-clear-close-") as tmp:
        lab = _lab(Path(tmp))
        _save(lab)
        preview = lab.prepare_clear()
        entered = threading.Event()
        release = threading.Event()
        original = lab._service.clear_notes

        def delayed_clear():
            entered.set()
            assert release.wait(5)
            return original()

        monkeypatch.setattr(lab._service, "clear_notes", delayed_clear)
        try:
            started = time.perf_counter()
            assert lab.confirm_clear(str(preview["token"]))
            submit_ms = (time.perf_counter() - started) * 1000
            future = lab._clear_future
            assert future is not None and entered.wait(2)
            close_started = time.perf_counter()
            assert not lab.prepare_close()
            close_guard_ms = (time.perf_counter() - close_started) * 1000
            assert lab.shutdown_ready is False
            assert not lab.close()
            release.set()
            future.result(timeout=10)
            assert lab.finish_clear(future)
            assert lab.prepare_close()
            final_close_started = time.perf_counter()
            assert lab.close()
            final_close_ms = (time.perf_counter() - final_close_started) * 1000
            print(
                "PK01_02 clear lifecycle: "
                f"confirm_submit_ms={submit_ms:.3f} close_guard_ms={close_guard_ms:.3f} "
                f"final_close_ms={final_close_ms:.3f} worker_drained=True store_closed=True"
            )
        finally:
            release.set()
            if lab._clear_future is not None:
                future = lab._clear_future
                future.result(timeout=10)
                lab.finish_clear(future)
            if not lab._closed:
                lab._abandoned_for_close = True
                lab.close()


def test_bridge_polls_clear_and_displays_verified_completion():
    with tempfile.TemporaryDirectory(prefix="knowledge-clear-bridge-") as tmp:
        from PySide6.QtGui import QGuiApplication
        from personal_knowledge_bridge import PersonalKnowledgeBridge

        app = QGuiApplication.instance() or QGuiApplication([])
        lab = _lab(Path(tmp))
        _save(lab)
        bridge = PersonalKnowledgeBridge(lab)
        try:
            assert bridge.prepareClear()
            token = str(lab.preview["token"])
            assert bridge.confirmClear(token)
            deadline = time.monotonic() + 10
            while bridge.busy and time.monotonic() < deadline:
                app.processEvents()
                time.sleep(0.001)
            app.processEvents()
            assert not bridge.busy
            assert bridge.state == "empty"
            assert "回读核验" in bridge.status
            assert lab.count == 0
        finally:
            bridge.close()
            app.processEvents()


def test_two_layer_index_build_search_privacy_revoke_and_source_immutability():
    with tempfile.TemporaryDirectory(prefix="knowledge-index-layers-") as tmp:
        root = Path(tmp)
        lab, store, tasks = _index_lab(root)
        sources = root / "knowledge-synthetic-sources"
        before = _source_facts(sources)
        try:
            assert len(lab.index_directories) == 3
            assert not lab.initialized
            assert tasks.store.list_file_directories(limit=10) == []
            assert lab.select_index_directory("research")
            before_audit = int(tasks.store.connection.execute(
                "SELECT COUNT(*) FROM permission_audit",
            ).fetchone()[0])
            preview = lab.preview_index_directory_authorization("research", True)
            assert preview["kind"] == "directory"
            assert lab.cancel_index_confirmation(str(preview["token"]))
            assert int(tasks.store.connection.execute(
                "SELECT COUNT(*) FROM permission_audit",
            ).fetchone()[0]) == before_audit
            assert not lab.initialized

            assert _authorize_index_directory(lab, "research", recursive=True)
            rows = tasks.store.list_file_directories(limit=10)
            assert len(rows) == 1
            directory_id = int(rows[0]["id"])
            grant = tasks.store.file_directory_grant(
                directory_id, "file.search", "filesystem.search",
            )
            rename_grant = tasks.store.file_directory_grant(
                directory_id, "file.rename", "filesystem.rename",
            )
            assert grant is not None and grant["enabled"] and grant["recursive"]
            assert rename_grant is not None and not rename_grant["enabled"]
            assert not lab.initialized  # first layer never opens the private index DB

            # First-layer directory permission alone never submits a body query.
            assert not lab.search_index("纸灯")
            assert "尚未发送" in lab.status
            assert not lab.index_busy
            assert not lab.initialized

            body_preview = lab.preview_index_body_consent()
            assert body_preview["kind"] == "body"
            assert lab.cancel_index_confirmation(str(body_preview["token"]))
            assert not lab.initialized
            assert _authorize_index_body(lab)
            assert lab.initialized
            assert lab.index_status["state"] == "never"
            source_bytes = sum(
                item.stat().st_size for item in lab._index_roots["research"].rglob("*")
                if item.is_file()
            )
            build_started = time.perf_counter()
            assert _start_index_build(lab)
            assert _wait_index_job(lab)
            build_ms = (time.perf_counter() - build_started) * 1000
            assert lab.index_status["state"] == "incomplete"  # invalid/oversize fixture is explicit
            assert lab.index_status["fileCount"] >= 3
            search_started = time.perf_counter()
            assert lab.search_index("纸灯")
            assert _wait_index_job(lab)
            search_ms = (time.perf_counter() - search_started) * 1000
            assert lab.index_results
            assert all(set(hit) == {"fileName", "relativePath", "snippet"} for hit in lab.index_results)
            assert all(len(hit["snippet"]) <= 240 for hit in lab.index_results)
            assert all(":" not in hit["relativePath"] and "\\" not in hit["relativePath"]
                       for hit in lab.index_results)
            assert str(lab._index_roots["research"]) not in json.dumps(lab.index_results, ensure_ascii=False)
            assert "纸灯".encode("utf-8") not in Path(lab._main_path).read_bytes()

            audit_json = json.dumps([
                tuple(row) for row in tasks.store.connection.execute("SELECT * FROM permission_audit")
            ], ensure_ascii=False)
            task_json = json.dumps([
                tuple(row) for row in tasks.store.connection.execute("SELECT * FROM tasks")
            ], ensure_ascii=False)
            assert "纸灯" not in audit_json and "纸灯" not in task_json
            print(
                f"PERF file_index synthetic_files=6 source_bytes={source_bytes} "
                f"build_ms={build_ms:.3f} search_ms={search_ms:.3f} "
                f"indexed_count={lab.index_status['fileCount']} state={lab.index_status['state']}"
            )
            assert _revoke_index_body(lab)
            assert _wait_index_job(lab)
            assert lab.index_status["state"] == "not_authorized"
            connection = sqlite3.connect(lab._database_path)
            try:
                assert connection.execute("SELECT COUNT(*) FROM indexed_text_files").fetchone()[0] == 0
            finally:
                connection.close()
            assert not lab.search_index("纸灯")
            assert _source_facts(sources) == before
        finally:
            if lab._index_future is not None:
                lab._index_future.result(timeout=20)
                lab.finish_index_job(lab._index_job_generation, lab._index_future)
            lab.close()
            store.close()


def test_fixed_root_path_swap_blocked_and_first_layer_revoke_clears_cache():
    with tempfile.TemporaryDirectory(prefix="knowledge-index-scope-") as tmp:
        root = Path(tmp)
        lab, store, tasks = _index_lab(root)
        try:
            assert _authorize_index_directory(lab, recursive=True)
            directory_id = lab._index_directory_ids["research"]
            connection = sqlite3.connect(lab._main_path, timeout=1.0)
            try:
                with pytest.raises(sqlite3.IntegrityError):
                    connection.execute(
                        "UPDATE file_directories SET canonical_path=?,display_path=? WHERE id=?",
                        (str(root / "outside-synthetic-sentinel"), "synthetic tamper", directory_id),
                    )
            finally:
                connection.close()
            assert str(lab._index_roots["research"]).casefold() == str(
                tasks.store.get_file_directory(directory_id)["canonical_path"],
            ).casefold()
            assert _authorize_index_body(lab)
            assert _start_index_build(lab) and _wait_index_job(lab)
            assert lab.search_index("夜航") and _wait_index_job(lab)
            assert any("子目录" in hit["relativePath"] for hit in lab.index_results)

            assert _revoke_index_directory(lab)
            assert _wait_index_job(lab)
            assert not lab.index_status["bodyAuthorized"]
            conn = sqlite3.connect(lab._database_path)
            try:
                assert conn.execute("SELECT COUNT(*) FROM indexed_text_files").fetchone()[0] == 0
            finally:
                conn.close()
            assert not lab.search_index("夜航")

            # Reinstating layer one does not restore layer two or old cache.
            assert _authorize_index_directory(lab, recursive=False)
            assert not lab.index_status["bodyAuthorized"]
            assert _authorize_index_body(lab)
            assert _start_index_build(lab) and _wait_index_job(lab)
            assert lab.search_index("夜航") and _wait_index_job(lab)
            assert not lab.index_results
        finally:
            if lab._index_future is not None:
                lab._index_future.result(timeout=20)
                lab.finish_index_job(lab._index_job_generation, lab._index_future)
            lab.close()
            store.close()


def test_empty_and_oversize_fixed_roots_keep_distinct_bounded_states():
    with tempfile.TemporaryDirectory(prefix="knowledge-index-boundaries-") as tmp:
        lab, store, tasks = _index_lab(Path(tmp))
        try:
            assert lab.select_index_directory("empty")
            assert _authorize_index_directory(lab, "empty", recursive=False)
            assert _authorize_index_body(lab)
            assert _start_index_build(lab) and _wait_index_job(lab)
            assert lab.index_status["state"] == "complete"
            assert lab.index_status["fileCount"] == 0
            assert lab.search_index("不存在") and _wait_index_job(lab)
            assert not lab.index_results

            assert lab.select_index_directory("briefs")
            assert _authorize_index_directory(lab, "briefs", recursive=False)
            assert _authorize_index_body(lab)
            assert _start_index_build(lab) and _wait_index_job(lab)
            assert lab.index_status["state"] == "incomplete"
            assert lab.index_status["fileCount"] == 1
            assert lab.index_status["skippedCount"] >= 1
            assert "超过" in str(lab.index_status["reason"])
            assert tasks.store.list_file_directories(limit=10)
        finally:
            if lab._index_future is not None:
                lab._index_future.result(timeout=20)
                lab.finish_index_job(lab._index_job_generation, lab._index_future)
            lab.close()
            store.close()


def test_index_cancellation_is_partial_and_stale_async_search_is_discarded():
    with tempfile.TemporaryDirectory(prefix="knowledge-index-cancel-") as tmp:
        lab, store, _tasks = _index_lab(Path(tmp))
        entered = threading.Event()
        release = threading.Event()
        try:
            assert _authorize_index_directory(lab, recursive=True)
            assert _authorize_index_body(lab)
            original_build = lab._service.build_index

            def delayed_build(directory_id, *, user_requested=False, cancel_event=None):
                entered.set()
                assert release.wait(5)
                return original_build(directory_id, user_requested=user_requested, cancel_event=cancel_event)

            lab._service.build_index = delayed_build
            assert _start_index_build(lab)
            assert entered.wait(2)
            generation, queued_search = lab.begin_search("合成查询不入日志")
            assert queued_search is None and not lab._search_busy
            cancel_started = time.perf_counter()
            assert lab.cancel_index_build()
            cancel_request_ms = (time.perf_counter() - cancel_started) * 1000
            assert lab.index_busy  # cancellation is a request, not a claim of completion
            release.set()
            drain_started = time.perf_counter()
            assert _wait_index_job(lab)
            cancel_drain_ms = (time.perf_counter() - drain_started) * 1000
            assert lab.index_status["state"] == "incomplete"
            assert "取消" in str(lab.index_status["reason"])
            print(
                "PERF file_index_cancel synthetic_files=6 "
                f"request_ms={cancel_request_ms:.3f} worker_drain_after_release_ms={cancel_drain_ms:.3f} "
                "result=incomplete"
            )

            original_search = lab._service.search_index
            entered.clear()
            release.clear()

            def delayed_search(directory_id, query, limit=100):
                entered.set()
                assert release.wait(5)
                return original_search(directory_id, query, limit)

            lab._service.search_index = delayed_search
            assert lab.search_index("纸灯")
            old_generation = lab._index_job_generation
            future = lab._index_future
            assert entered.wait(2)
            assert not lab.leave_page()
            assert lab.index_results == ()
            release.set()
            future.result(timeout=10)
            assert not lab.finish_index_job(old_generation, future)
            assert lab.index_results == ()
        finally:
            release.set()
            if lab._index_future is not None:
                lab._index_future.result(timeout=20)
                lab.finish_index_job(lab._index_job_generation, lab._index_future)
            lab.close()
            store.close()


def test_real_v1_bounded_maximum_search_uses_worker_and_leaves_rows_unchanged():
    with tempfile.TemporaryDirectory(prefix="knowledge-32mib-") as tmp:
        lab = _lab(Path(tmp))
        try:
            _save(lab, title="seed", body="seed")
            body = "x" * MAX_BODY_BYTES
            stamp = "2026-11-20T00:00:00+00:00"
            conn = sqlite3.connect(lab._database_path)
            try:
                conn.executemany(
                    "INSERT INTO flash_notes(note_id,title,tags_json,source_note,body,created_at_utc,updated_at_utc) VALUES (?,?,?,?,?,?,?)",
                    [
                        (f"synthetic-load-{index:03d}", f"Synthetic {index:03d}", "[]", "synthetic fixture", body, stamp, stamp)
                        for index in range(499)
                    ],
                )
                conn.commit()
            finally:
                conn.close()
            before = _private_count(lab)
            assert before == 500
            assert lab.activate()
            search_thread_ids = []
            original_search = lab._service.search_notes

            def record_search_thread(query, limit=500):
                search_thread_ids.append(threading.get_ident())
                return original_search(query, limit)

            lab._service.search_notes = record_search_thread
            tracemalloc.start()
            started = time.perf_counter()
            assert lab.search_sync_for_test("__absent_synthetic_query__")
            elapsed = time.perf_counter() - started
            _, peak_memory = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            assert search_thread_ids and search_thread_ids[0] != threading.get_ident()
            assert lab.rows == ()
            assert _private_count(lab) == before
            assert elapsed < 30
            lab.refresh()
            assert lab.rows
            assert lab.select_note(str(lab.rows[0]["token"]))
            lab.edit_draft(title="容量中的已有条")
            assert lab.preview_save()
            preview = lab.preview
            assert lab.cancel_confirmation(str(preview["token"]))
            lab.discard_draft()
            assert lab.new_note()
            lab.edit_draft(title="第 501 条")
            assert lab.preview_save() == {}
            assert _private_count(lab) == before
            print(
                "PERF synthetic_rows=500 body_bytes_per_row=65536 "
                f"total_body_bytes={500 * 65536} worker_search_ms={elapsed * 1000:.2f} "
                f"python_tracemalloc_peak_bytes={peak_memory}"
            )
        finally:
            lab.close()


def test_pk01_03_maximum_note_clear_measures_size_and_owner_thread_delay():
    with tempfile.TemporaryDirectory(prefix="knowledge-pk01-03-clear-") as tmp:
        lab = _lab(Path(tmp))
        try:
            _save(lab, title="seed", body="x" * MAX_BODY_BYTES)
            body = "x" * MAX_BODY_BYTES
            stamp = "2026-11-20T00:00:00+00:00"
            connection = sqlite3.connect(lab._database_path)
            try:
                connection.executemany(
                    "INSERT INTO flash_notes(note_id,title,tags_json,source_note,body,created_at_utc,updated_at_utc) "
                    "VALUES (?,?,?,?,?,?,?)",
                    [
                        (f"synthetic-clear-{index:03d}", f"Synthetic {index:03d}", "[]",
                         "synthetic fixture", body, stamp, stamp)
                        for index in range(499)
                    ],
                )
                connection.commit()
                assert connection.execute("SELECT COUNT(*) FROM flash_notes").fetchone()[0] == 500
                total_bytes = int(connection.execute(
                    "SELECT SUM(length(CAST(body AS BLOB))) FROM flash_notes",
                ).fetchone()[0])
                assert total_bytes == 500 * MAX_BODY_BYTES
            finally:
                connection.close()

            from PySide6.QtCore import QTimer
            from PySide6.QtGui import QGuiApplication
            app = QGuiApplication.instance() or QGuiApplication([])
            owner_thread = threading.get_ident()
            preview_heartbeat = []
            preview_start = time.perf_counter()
            QTimer.singleShot(0, lambda: preview_heartbeat.append(time.perf_counter()))
            preview = lab.prepare_clear()
            preview_end = time.perf_counter()
            app.processEvents()
            assert preview and preview["count"] == 500

            confirm_heartbeat = []
            confirm_start = time.perf_counter()
            QTimer.singleShot(0, lambda: confirm_heartbeat.append(time.perf_counter()))
            assert lab.confirm_clear(str(preview["token"]))
            confirm_end = time.perf_counter()
            app.processEvents()
            future = lab._clear_future
            assert future is not None
            deadline = time.monotonic() + 30
            while future is not None and not future.done():
                app.processEvents()
                assert time.monotonic() < deadline
                time.sleep(0.001)
            finished = lab.finish_clear(future)
            total_clear_ms = (time.perf_counter() - confirm_start) * 1000
            preview_ms = (preview_end - preview_start) * 1000
            confirm_ms = (confirm_end - confirm_start) * 1000
            preview_heartbeat_ms = (preview_heartbeat[0] - preview_start) * 1000 if preview_heartbeat else -1.0
            confirm_heartbeat_ms = (confirm_heartbeat[0] - confirm_start) * 1000 if confirm_heartbeat else -1.0
            assert finished
            assert preview_heartbeat and confirm_heartbeat
            owner_thread_matches = owner_thread == threading.get_ident()
            print(
                "PK01_03 measurement: notes=500 body_bytes=32768000 "
                f"prepare_ms={preview_ms:.3f} prepare_heartbeat_delay_ms={preview_heartbeat_ms:.3f} "
                f"confirm_submit_ms={confirm_ms:.3f} confirm_heartbeat_delay_ms={confirm_heartbeat_ms:.3f} "
                f"worker_total_clear_ms={total_clear_ms:.3f} owner_thread_matches={owner_thread_matches} returned=500"
            )
            assert confirm_ms < 100  # the large DELETE runs on the private worker
            connection = sqlite3.connect(lab._database_path)
            try:
                assert connection.execute("SELECT COUNT(*) FROM flash_notes").fetchone()[0] == 0
            finally:
                connection.close()
        finally:
            lab.close()


MAX_BODY_BYTES = 64 * 1024


def _confirm_index_operation(lab: PersonalKnowledgeLabAdapter, preview_method: str,
                             confirm_method: str) -> bool:
    preview = getattr(lab, preview_method)()
    assert preview and preview.get("token")
    return bool(getattr(lab, confirm_method)(str(preview["token"])))


def test_red_pk02_01_index_first_then_flash_uses_one_verified_private_database():
    with tempfile.TemporaryDirectory(prefix="knowledge-fix01-index-first-") as tmp:
        lab, store, tasks = _index_lab(Path(tmp))
        try:
            assert _authorize_index_directory(lab, recursive=True)
            assert _authorize_index_body(lab)
            assert lab.initialized
            assert _start_index_build(lab) and _wait_index_job(lab)
            assert lab.search_index("夜航") and _wait_index_job(lab)
            assert lab.index_results
            # The index service is used first. Flash notes must share only this
            # explicitly initialized, path-protected private database.
            assert _set_index_view_active(lab, False)
            assert lab.activate()
            note_id = _save(lab, title="索引后闪记", body="共享资料库记录")
            assert _private_count(lab) == 1
            assert lab._db_identity is not None
            token = str(lab.rows[0]["token"])
            assert lab.select_note(token)
            lab.edit_draft(title="索引后闪记已编辑", body="编辑后的合成内容", tags=("索引后",))
            edit_preview = lab.preview_save()
            assert edit_preview and lab.confirm_save(str(edit_preview["token"]))
            edited = lab._service.get_note(note_id)
            assert edited and edited.title == "索引后闪记已编辑"
            assert edited.body == "编辑后的合成内容"
            token = str(lab.rows[0]["token"])
            assert lab.select_note(token)
            delete_preview = lab.prepare_delete()
            assert delete_preview and lab.confirm_delete(str(delete_preview["token"]))
            assert _private_count(lab) == 0
            assert _set_index_view_active(lab, True)
            assert lab.select_index_directory("research")
            if lab.index_busy:
                assert _wait_index_job(lab)
            assert lab.index_status["bodyAuthorized"]
            assert lab.search_index("夜航") and _wait_index_job(lab)
            assert lab.index_results
            directory_id = lab._index_directory_ids["research"]
            connection = sqlite3.connect(lab._database_path)
            try:
                assert connection.execute("SELECT COUNT(*) FROM flash_notes").fetchone()[0] == 0
                assert connection.execute(
                    "SELECT COUNT(*) FROM directory_index_consents WHERE directory_id=?", (directory_id,),
                ).fetchone()[0] == 1
                assert connection.execute(
                    "SELECT COUNT(*) FROM indexed_text_files WHERE directory_id=?", (directory_id,),
                ).fetchone()[0] > 0
            finally:
                connection.close()
        finally:
            if lab._index_future is not None:
                lab._index_future.result(timeout=20)
                if lab._index_busy:
                    lab.finish_index_job(lab._index_job_generation, lab._index_future)
            lab._abandoned_for_close = True
            lab.close()
            store.close()


def test_pk02_01_flash_first_and_repeated_alternation_keeps_shared_db_identity():
    with tempfile.TemporaryDirectory(prefix="knowledge-fix01-flash-first-") as tmp:
        lab, store, _tasks = _index_lab(Path(tmp))
        try:
            assert lab.activate()
            _save(lab, title="先有闪记", body="合成正文")
            original_identity = lab._db_identity
            assert original_identity is not None
            assert _authorize_index_directory(lab, recursive=True)
            assert _authorize_index_body(lab)
            for index in range(3):
                _save(lab, title=f"交替 {index}", body="共同私人数据库")
                assert lab.select_index_directory("research")
                if lab.index_busy:
                    assert _wait_index_job(lab)
                assert _start_index_build(lab) and _wait_index_job(lab)
                assert lab._db_identity == original_identity
            assert _private_count(lab) == 4
        finally:
            if lab._index_future is not None:
                lab._index_future.result(timeout=20)
                if lab._index_busy:
                    lab.finish_index_job(lab._index_job_generation, lab._index_future)
            if lab.unresolved:
                lab.confirm_abandon_temporary_record()
            lab.close()
            store.close()


def test_red_pk02_02_permission_revocation_after_worker_result_blocks_publication():
    with tempfile.TemporaryDirectory(prefix="knowledge-fix01-publish-permission-") as tmp:
        lab, store, tasks = _index_lab(Path(tmp))
        try:
            assert _authorize_index_directory(lab, recursive=True)
            assert _authorize_index_body(lab)
            assert _start_index_build(lab) and _wait_index_job(lab)
            assert lab.search_index("夜航")
            future = lab._index_future
            generation = lab._index_job_generation
            assert future is not None
            future.result(timeout=20)  # worker has results; UI has not published them
            directory_id = lab._index_directory_ids["research"]
            tasks.set_file_directory_grant(
                directory_id, "file.search", "filesystem.search", False,
            )
            assert not lab.finish_index_job(generation, future)
            assert lab.index_results == ()
            assert lab.index_status["state"] in {"blocked", "not_authorized", "unknown"}
            connection = sqlite3.connect(lab._database_path)
            try:
                remaining_cache = int(connection.execute(
                    "SELECT COUNT(*) FROM indexed_text_files WHERE directory_id=?", (directory_id,),
                ).fetchone()[0])
            finally:
                connection.close()
            assert remaining_cache > 0  # blocked access must not be mislabeled cache-cleared
            assert "尚未清除" in str(lab.index_status["reason"])
        finally:
            if lab._index_future is not None:
                lab._index_future.result(timeout=20)
                if lab._index_busy:
                    lab.finish_index_job(lab._index_job_generation, lab._index_future)
            lab._abandoned_for_close = True
            lab.close()
            store.close()


def test_red_pk02_02_body_consent_revocation_after_result_blocks_publication():
    with tempfile.TemporaryDirectory(prefix="knowledge-fix01-publish-consent-") as tmp:
        lab, store, _tasks = _index_lab(Path(tmp))
        try:
            assert _authorize_index_directory(lab, recursive=True)
            assert _authorize_index_body(lab)
            assert _start_index_build(lab) and _wait_index_job(lab)
            assert lab.search_index("夜航")
            future = lab._index_future
            generation = lab._index_job_generation
            assert future is not None
            future.result(timeout=20)  # worker has results; owner thread has not published
            directory_id = lab._index_directory_ids["research"]
            assert lab._service.disable_indexing(directory_id)
            assert not lab.finish_index_job(generation, future)
            assert lab.index_results == ()
            assert lab.index_status["bodyAuthorized"] is False
            assert "授权" in str(lab.status) or "阻止" in str(lab.status)
        finally:
            if lab._index_future is not None:
                lab._index_future.result(timeout=20)
                if lab._index_busy:
                    lab.finish_index_job(lab._index_job_generation, lab._index_future)
            lab._abandoned_for_close = True
            lab.close()
            store.close()


def test_red_pk02_03_build_and_revoke_cannot_bypass_confirmation_tokens():
    with tempfile.TemporaryDirectory(prefix="knowledge-fix01-token-gate-") as tmp:
        lab, store, _tasks = _index_lab(Path(tmp))
        try:
            assert _authorize_index_directory(lab, recursive=True)
            assert _authorize_index_body(lab)
            assert not lab.start_index_build()
            assert not lab.index_busy
            assert not lab.revoke_index_body_consent()
            assert not lab.revoke_index_directory_search()
            assert lab.index_status["bodyAuthorized"]
        finally:
            if lab._index_future is not None:
                lab._index_future.result(timeout=20)
                if lab._index_busy:
                    lab.finish_index_job(lab._index_job_generation, lab._index_future)
            if lab.unresolved:
                lab.confirm_abandon_temporary_record()
            lab.close()
            store.close()


def test_red_pk02_03_authorization_intent_expires_and_permission_change_invalidates_it():
    with tempfile.TemporaryDirectory(prefix="knowledge-fix01-token-expiry-") as tmp:
        lab, store, tasks = _index_lab(Path(tmp))
        try:
            assert _authorize_index_directory(lab, recursive=True)
            preview = lab.preview_index_body_consent()
            assert preview and preview["token"]
            lab._index_intent["expiresAt"] = time.monotonic() - 1
            assert not lab.confirm_index_body_consent(str(preview["token"]))
            assert lab.index_status["bodyAuthorized"] is False

            preview = lab.preview_index_body_consent()
            assert preview and preview["token"]
            directory_id = lab._index_directory_ids["research"]
            connection = sqlite3.connect(lab._main_path)
            try:
                connection.execute(
                    "UPDATE file_directory_grants SET recursive=0 WHERE directory_id=? AND permission='filesystem.search'",
                    (directory_id,),
                )
                connection.commit()
            finally:
                connection.close()
            assert not lab.confirm_index_body_consent(str(preview["token"]))
            assert not lab.index_status["bodyAuthorized"]
        finally:
            lab._abandoned_for_close = True
            lab.close()
            store.close()


def test_pk02_03_confirmation_is_invalid_after_leaving_and_reopening_index_tab():
    with tempfile.TemporaryDirectory(prefix="knowledge-fix01-tab-token-") as tmp:
        lab, store, _tasks = _index_lab(Path(tmp))
        try:
            assert _authorize_index_directory(lab, recursive=True)
            preview = lab.preview_index_body_consent()
            assert preview and preview["token"]
            assert lab.set_index_view_active(False)
            assert lab.set_index_view_active(True)
            assert not lab.confirm_index_body_consent(str(preview["token"]))
            assert not lab.initialized
            assert not lab.index_status["bodyAuthorized"]
        finally:
            if lab.unresolved:
                lab.confirm_abandon_temporary_record()
            lab.close()
            store.close()


def test_pk02_04_blocked_access_allows_only_confirmed_cache_cleanup_retry():
    with tempfile.TemporaryDirectory(prefix="knowledge-fix01-cleanup-retry-") as tmp:
        lab, store, _tasks = _index_lab(Path(tmp))
        try:
            assert _authorize_index_directory(lab, recursive=True)
            assert _authorize_index_body(lab)
            assert _start_index_build(lab) and _wait_index_job(lab)
            directory_id = lab._index_directory_ids["research"]
            original_disable = lab._service.disable_indexing

            def fail_cache_cleanup(_directory_id):
                raise RuntimeError("synthetic cache cleanup failure")

            lab._service.disable_indexing = fail_cache_cleanup
            assert _revoke_index_directory(lab)
            failed_future = lab._index_future
            assert failed_future is not None
            with pytest.raises(RuntimeError, match="synthetic cache cleanup failure"):
                failed_future.result(timeout=20)
            assert not lab.finish_index_job(lab._index_job_generation, failed_future)
            assert lab.unresolved
            assert lab.index_cleanup_retry_available
            assert not lab.index_status["bodyAuthorized"]
            assert "访问已阻止" in lab.index_status["reason"]
            assert "仍存在" in lab.index_status["reason"]
            connection = sqlite3.connect(lab._database_path)
            try:
                assert connection.execute(
                    "SELECT COUNT(*) FROM indexed_text_files WHERE directory_id=?", (directory_id,),
                ).fetchone()[0] > 0
            finally:
                connection.close()

            lab._service.disable_indexing = original_disable
            preview = lab.preview_index_cleanup_retry()
            assert preview and preview["token"] and preview["clearsCache"]
            assert lab.confirm_index_cleanup_retry(str(preview["token"]))
            assert _wait_index_job(lab)
            assert not lab.unresolved
            connection = sqlite3.connect(lab._database_path)
            try:
                assert connection.execute(
                    "SELECT COUNT(*) FROM indexed_text_files WHERE directory_id=?", (directory_id,),
                ).fetchone()[0] == 0
            finally:
                connection.close()
        finally:
            if lab._index_future is not None:
                _drain_index_future(lab)
            if lab.unresolved:
                lab.confirm_abandon_temporary_record()
            lab.close()
            store.close()


def test_pk02_01_private_database_replacement_after_index_use_fails_closed():
    with tempfile.TemporaryDirectory(prefix="knowledge-fix01-db-identity-") as tmp:
        lab, store, _tasks = _index_lab(Path(tmp))
        try:
            assert _authorize_index_directory(lab, recursive=True)
            assert _authorize_index_body(lab)
            original_identity = lab._db_identity
            assert original_identity is not None
            database = lab._database_path
            replacement = Path(tmp) / "synthetic-replacement.sqlite3"
            replacement.write_bytes(database.read_bytes())
            os.replace(replacement, database)
            assert not lab.activate()
            assert lab._db_identity == original_identity
            assert lab.state == "blocked", f"state={lab.state}; status={lab.status}"
            assert "身份" in lab.status or "不安全" in lab.status
        finally:
            if lab.unresolved:
                lab.confirm_abandon_temporary_record()
            lab.close()
            store.close()


def test_red_pk02_01_directory_guard_rejects_preexisting_heterogeneous_rows():
    with tempfile.TemporaryDirectory(prefix="knowledge-fix01-heterogeneous-directory-") as tmp:
        lab, store, _tasks = _index_lab(Path(tmp))
        try:
            connection = sqlite3.connect(lab._main_path)
            try:
                connection.execute("DROP TRIGGER v2_kc02_index_insert_guard")
                connection.execute("DROP TRIGGER v2_kc02_index_path_guard")
                connection.execute("DROP TRIGGER v2_kc02_index_delete_guard")
                connection.execute(
                    """INSERT INTO file_directories(
                         display_path,canonical_path,directory_identity_json,enabled,created_at_utc,updated_at_utc
                       ) VALUES(?,?,?,?,?,?)""",
                    ("synthetic outsider", str(Path(tmp) / "outside"), "{}", 1, "t", "t"),
                )
                connection.commit()
            finally:
                connection.close()
            with pytest.raises(KnowledgeLabError):
                lab._install_fixed_directory_guards()
            assert lab._index_directory_ids == {}
        finally:
            lab._abandoned_for_close = True
            lab.close()
            store.close()


def test_red_pk02_01_directory_guard_rejects_spoofed_existing_trigger_definition():
    with tempfile.TemporaryDirectory(prefix="knowledge-fix01-trigger-spoof-") as tmp:
        lab, store, _tasks = _index_lab(Path(tmp))
        try:
            connection = sqlite3.connect(lab._main_path)
            try:
                connection.execute("DROP TRIGGER v2_kc02_index_insert_guard")
                connection.execute(
                    """CREATE TRIGGER v2_kc02_index_insert_guard
                       BEFORE INSERT ON file_directories
                       BEGIN SELECT RAISE(IGNORE); END"""
                )
                connection.commit()
            finally:
                connection.close()
            with pytest.raises(KnowledgeLabError):
                lab._install_fixed_directory_guards()
        finally:
            lab._abandoned_for_close = True
            lab.close()
            store.close()


def test_red_pk02_01_directory_guard_blocks_cross_connection_identity_id():
    with tempfile.TemporaryDirectory(prefix="knowledge-fix01-trigger-cross-connection-") as tmp:
        lab, store, _tasks = _index_lab(Path(tmp))
        try:
            assert _authorize_index_directory(lab, recursive=True)
            alias = "research"
            directory_id = lab._index_directory_ids[alias]
            connection = sqlite3.connect(lab._main_path)
            try:
                row = connection.execute(
                    "SELECT display_path,canonical_path,directory_identity_json FROM file_directories WHERE id=?",
                    (directory_id,),
                ).fetchone()
                assert row is not None
                with pytest.raises(sqlite3.IntegrityError):
                    connection.execute(
                        "UPDATE file_directories SET id=id+1000 WHERE id=?", (directory_id,),
                    )
                    connection.commit()
            finally:
                connection.close()
        finally:
            lab._abandoned_for_close = True
            lab.close()
            store.close()


def test_red_pk02_01_directory_guard_blocks_cross_connection_replace():
    with tempfile.TemporaryDirectory(prefix="knowledge-fix01-trigger-replace-") as tmp:
        lab, store, _tasks = _index_lab(Path(tmp))
        try:
            assert _authorize_index_directory(lab, recursive=True)
            directory_id = lab._index_directory_ids["research"]
            connection = sqlite3.connect(lab._main_path)
            try:
                row = connection.execute(
                    "SELECT display_path,canonical_path,directory_identity_json FROM file_directories WHERE id=?",
                    (directory_id,),
                ).fetchone()
                assert row is not None
                with pytest.raises(sqlite3.IntegrityError):
                    connection.execute(
                        "REPLACE INTO file_directories(id,display_path,canonical_path,directory_identity_json,enabled,created_at_utc,updated_at_utc) "
                        "VALUES(?,?,?,?,1,'t','t')",
                        (directory_id + 1000, *row),
                    )
                    connection.commit()
            finally:
                connection.close()
        finally:
            lab._abandoned_for_close = True
            lab.close()
            store.close()


def test_red_pk02_01_directory_guard_blocks_cross_connection_wrong_identity_insert():
    with tempfile.TemporaryDirectory(prefix="knowledge-fix01-trigger-identity-insert-") as tmp:
        lab, store, _tasks = _index_lab(Path(tmp))
        try:
                # A valid fixed path paired with a false identity must also be rejected.
                other_root = lab._index_roots["empty"]
                connection = sqlite3.connect(lab._main_path)
                try:
                    with pytest.raises(sqlite3.IntegrityError):
                        connection.execute(
                            """INSERT INTO file_directories(display_path,canonical_path,directory_identity_json,enabled,created_at_utc,updated_at_utc)
                               VALUES(?,?,?,1,'t','t')""",
                            (str(other_root), str(other_root), "{\"device\":-1,\"inode\":-1}"),
                        )
                        connection.commit()
                finally:
                    connection.close()
        finally:
            lab._abandoned_for_close = True
            lab.close()
            store.close()


def test_red_pk02_01_directory_authorization_rejects_stored_root_identity_mismatch():
    with tempfile.TemporaryDirectory(prefix="knowledge-fix01-root-identity-mismatch-") as tmp:
        lab, store, _tasks = _index_lab(Path(tmp))
        try:
            assert _authorize_index_directory(lab, recursive=True)
            directory_id = lab._index_directory_ids["research"]
            connection = sqlite3.connect(lab._main_path)
            try:
                connection.execute(
                    "DROP TRIGGER v2_kc02_index_path_guard"
                )
                connection.execute(
                    "UPDATE file_directories SET directory_identity_json=? WHERE id=?",
                    ('{"device":-1,"inode":-1}', directory_id),
                )
                connection.commit()
            finally:
                connection.close()
            with pytest.raises(KnowledgeLabError):
                lab._authorized_directory_id("research")
        finally:
            lab._abandoned_for_close = True
            lab.close()
            store.close()


def test_red_pk02_04_unknown_index_operation_cannot_switch_target_or_be_cleared_by_other_target():
    with tempfile.TemporaryDirectory(prefix="knowledge-fix01-unknown-target-") as tmp:
        lab, store, _tasks = _index_lab(Path(tmp))
        try:
            assert _authorize_index_directory(lab, recursive=True)
            assert _authorize_index_body(lab)
            original = lab._service.build_index

            def commit_then_raise(directory_id, *, user_requested=False, cancel_event=None):
                original(directory_id, user_requested=user_requested, cancel_event=cancel_event)
                raise RuntimeError("synthetic post-commit readback failure")

            lab._service.build_index = commit_then_raise
            assert _start_index_build(lab)
            future = lab._index_future
            generation = lab._index_job_generation
            assert future is not None
            try:
                future.result(timeout=20)
            except RuntimeError:
                pass  # The synthetic V1 wrapper committed, then failed its readback receipt.
            assert not lab.finish_index_job(generation, future)
            assert lab.unresolved
            unresolved = getattr(lab, "_index_unknown_operation", None)
            assert unresolved and unresolved["alias"] == "research"
            assert not lab.select_index_directory("empty")
            assert lab.index_selected_alias == "research"
            assert not lab.verify_index_state()
            assert lab.unresolved
            assert getattr(lab, "_index_unknown_operation", None) == unresolved
        finally:
            _drain_index_future(lab)
            if lab.unresolved:
                lab.confirm_abandon_temporary_record()
            lab.close()
            store.close()


def test_red_pk02_04_completed_but_unverified_worker_blocks_close_and_temp_cleanup():
    with tempfile.TemporaryDirectory(prefix="knowledge-fix01-close-unverified-") as tmp:
        lab, store, _tasks = _index_lab(Path(tmp))
        database = lab._database_path
        try:
            assert _authorize_index_directory(lab, recursive=True)
            assert _authorize_index_body(lab)
            assert _start_index_build(lab)
            future = lab._index_future
            assert future is not None
            future.result(timeout=20)
            assert not lab.shutdown_ready
            assert not lab.close()
            assert not lab._closed
            assert database.exists()
            assert lab.unresolved
        finally:
            if lab._index_future is not None:
                lab._index_future.result(timeout=20)
                if lab._index_busy:
                    lab.finish_index_job(lab._index_job_generation, lab._index_future)
            if lab.unresolved:
                lab.confirm_abandon_temporary_record()
            if not lab._closed:
                lab.close()
            store.close()


def test_red_pk01_delete_noop_does_not_hide_same_summary_body_change():
    with tempfile.TemporaryDirectory(prefix="knowledge-fix01-delete-facts-") as tmp:
        lab = _lab(Path(tmp))
        try:
            assert lab.activate()
            _save(lab, title="身份不变", body="原始合成正文")
            token = str(lab.rows[0]["token"])
            assert lab.select_note(token)
            preview = lab.prepare_delete()
            assert preview and preview["token"]
            original_delete = lab._service.delete_note

            def mutate_body_then_noop(note_id):
                connection = sqlite3.connect(lab._database_path)
                try:
                    connection.execute("UPDATE flash_notes SET body='外部合成变化' WHERE note_id=?", (note_id,))
                    connection.commit()
                finally:
                    connection.close()
                return False

            lab._service.delete_note = mutate_body_then_noop
            assert not lab.confirm_delete(str(preview["token"]))
            assert lab.unresolved
            assert lab._unknown_intent is not None
            assert lab._uncertain_receipt == {"kind": "delete", "outcome": "returned_false"}
            assert original_delete is not None
        finally:
            if lab.unresolved:
                lab.confirm_abandon_temporary_record()
            lab.close()


def _closure01_private_index_snapshot(lab: PersonalKnowledgeLabAdapter, directory_id: int):
    connection = sqlite3.connect(lab._database_path)
    try:
        consent = connection.execute(
            """SELECT state,consent_recursive,first_layer_audit_id
               FROM directory_index_consents WHERE directory_id=?""",
            (directory_id,),
        ).fetchone()
        cache = connection.execute(
            """SELECT COUNT(*),COALESCE(SUM(file_size),0),
                      SUM(CASE WHEN instr(relative_path,'/')>0 OR instr(relative_path,char(92))>0 THEN 1 ELSE 0 END)
               FROM indexed_text_files WHERE directory_id=?""",
            (directory_id,),
        ).fetchone()
        return {
            "consent": consent,
            "cache_rows": int(cache[0]),
            "cache_bytes": int(cache[1]),
            "nested_rows": int(cache[2] or 0),
        }
    finally:
        connection.close()


def test_red_closure01_first_layer_scope_changes_keep_v1_consent_in_known_state():
    """V1 may preserve root consent while shrinking recursive authorization."""
    with tempfile.TemporaryDirectory(prefix="knowledge-closure01-scope-") as tmp:
        lab, store, _tasks = _index_lab(Path(tmp))
        try:
            assert _authorize_index_directory(lab, "research", recursive=True)
            assert _authorize_index_body(lab)
            assert _start_index_build(lab) and _wait_index_job(lab)
            directory_id = lab._index_directory_ids["research"]
            before = _closure01_private_index_snapshot(lab, directory_id)
            assert before["consent"] is not None
            assert before["nested_rows"] > 0

            preview = lab.preview_index_directory_authorization("research", False)
            assert preview and preview["token"]
            assert lab.confirm_index_directory_authorization(str(preview["token"])), lab.status
            assert not lab.unresolved
            narrowed = _closure01_private_index_snapshot(lab, directory_id)
            assert narrowed["consent"] is not None
            assert int(narrowed["consent"][1]) == 0
            assert narrowed["nested_rows"] == 0
            assert lab.index_status["bodyAuthorized"] is True
            assert lab.index_status["state"] == "incomplete"

            # Re-expansion is a valid first-layer change but must not revive
            # the old recursive body-consent scope.
            preview = lab.preview_index_directory_authorization("research", True)
            assert preview and preview["token"]
            assert lab.confirm_index_directory_authorization(str(preview["token"])), lab.status
            assert not lab.unresolved
            expanded = _closure01_private_index_snapshot(lab, directory_id)
            assert expanded["consent"] is not None
            assert int(expanded["consent"][1]) == 0
            assert expanded["nested_rows"] == 0

            # A fresh, explicit body-consent cycle may restore recursive scope.
            assert _authorize_index_body(lab)
            assert _start_index_build(lab) and _wait_index_job(lab)
            before_duplicate = _closure01_private_index_snapshot(lab, directory_id)
            assert int(before_duplicate["consent"][1]) == 1
            assert before_duplicate["nested_rows"] > 0

            # V1 records a duplicate grant and safely reduces the old recursive
            # consent rather than treating the valid update as an unknown write.
            preview = lab.preview_index_directory_authorization("research", True)
            assert preview and preview["token"]
            assert lab.confirm_index_directory_authorization(str(preview["token"])), lab.status
            assert not lab.unresolved
            duplicate = _closure01_private_index_snapshot(lab, directory_id)
            assert duplicate["consent"] is not None
            assert int(duplicate["consent"][1]) == 0
            assert duplicate["nested_rows"] == 0
        finally:
            if lab._index_future is not None:
                lab._index_future.result(timeout=20)
                if lab._index_busy:
                    lab.finish_index_job(lab._index_job_generation, lab._index_future)
            if lab.unresolved:
                lab.confirm_abandon_temporary_record()
            lab.close()
            store.close()


def test_red_closure01_old_search_result_is_rejected_after_v1_consent_cycle():
    """A returned V1 result must not survive revoke, cache purge and re-consent."""
    with tempfile.TemporaryDirectory(prefix="knowledge-closure01-search-cycle-") as tmp:
        lab, store, _tasks = _index_lab(Path(tmp))
        try:
            assert _authorize_index_directory(lab, "research", recursive=True)
            assert _authorize_index_body(lab)
            assert _start_index_build(lab) and _wait_index_job(lab)
            assert lab.search_index("夜航")
            future = lab._index_future
            generation = lab._index_job_generation
            assert future is not None
            worker_result = future.result(timeout=20)
            assert worker_result.hits and any("夜航" in hit.snippet for hit in worker_result.hits)

            directory_id = lab._index_directory_ids["research"]
            assert lab._service.disable_indexing(directory_id)
            lab._service.enable_indexing(directory_id, user_confirmed=True)
            after_cycle = _closure01_private_index_snapshot(lab, directory_id)
            assert after_cycle["consent"] is not None
            assert str(after_cycle["consent"][0]) == "never"
            assert after_cycle["cache_rows"] == 0

            assert not lab.finish_index_job(generation, future)
            assert lab.index_results == ()
            assert "旧" in lab.status or "授权周期" in lab.status or "授权" in lab.status
            assert lab.index_status["bodyAuthorized"] is False
        finally:
            if lab._index_future is not None:
                lab._index_future.result(timeout=20)
                if lab._index_busy:
                    lab.finish_index_job(lab._index_job_generation, lab._index_future)
            if lab.unresolved:
                lab.confirm_abandon_temporary_record()
            lab.close()
            store.close()


def test_red_closure01_reconsent_invalidates_confirmation_without_cache_difference():
    """Private DB data-version change must invalidate even an otherwise equal token snapshot."""
    with tempfile.TemporaryDirectory(prefix="knowledge-closure01-token-cycle-") as tmp:
        lab, store, _tasks = _index_lab(Path(tmp))
        try:
            assert _authorize_index_directory(lab, "research", recursive=True)
            assert _authorize_index_body(lab)
            directory_id = lab._index_directory_ids["research"]
            before = _closure01_private_index_snapshot(lab, directory_id)
            assert before["consent"] is not None and before["cache_rows"] == 0
            preview = lab.preview_index_body_consent()
            assert preview and preview["token"]
            assert lab._service.disable_indexing(directory_id)
            lab._service.enable_indexing(directory_id, user_confirmed=True)
            after = _closure01_private_index_snapshot(lab, directory_id)
            assert after["consent"] is not None and after["cache_rows"] == 0

            calls = []
            original = lab._service.enable_indexing

            def counted_enable(target_id, *, user_confirmed=False):
                calls.append((target_id, user_confirmed))
                return original(target_id, user_confirmed=user_confirmed)

            lab._service.enable_indexing = counted_enable
            assert not lab.confirm_index_body_consent(str(preview["token"]))
            assert calls == []
            assert lab._index_intent == {}
        finally:
            if lab.unresolved:
                lab.confirm_abandon_temporary_record()
            lab.close()
            store.close()


def test_red_closure01_stale_confirmation_and_cancel_do_not_clear_replacement():
    with tempfile.TemporaryDirectory(prefix="knowledge-closure01-stale-token-") as tmp:
        lab, store, _tasks = _index_lab(Path(tmp))
        try:
            assert _authorize_index_directory(lab, "research", recursive=True)
            preview_a = lab.preview_index_body_consent()
            assert preview_a and preview_a["token"]
            token_a = str(preview_a["token"])
            assert lab.cancel_index_confirmation(token_a)

            preview_b = lab.preview_index_body_consent()
            assert preview_b and preview_b["token"]
            token_b = str(preview_b["token"])
            assert token_b != token_a
            assert not lab.confirm_index_body_consent(token_a)
            assert lab._index_intent.get("token") == token_b
            assert not lab.cancel_index_confirmation(token_a)
            assert lab._index_intent.get("token") == token_b
            assert lab.confirm_index_body_consent(token_b)
            assert lab._index_intent == {}
            assert lab.index_status["bodyAuthorized"] is True
        finally:
            if lab.unresolved:
                lab.confirm_abandon_temporary_record()
            lab.close()
            store.close()
