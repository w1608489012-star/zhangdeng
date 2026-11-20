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
from domain.personal_knowledge_lab import (  # noqa: E402
    KnowledgeLabError,
    PersonalKnowledgeLabAdapter,
)


def _lab(root: Path) -> PersonalKnowledgeLabAdapter:
    main_path = root / "isolated-main.sqlite3"
    store = LocalStore(main_path)
    store.close()
    return PersonalKnowledgeLabAdapter.from_isolated_paths(root, main_path)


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
            assert _private_count(lab) == 0
            assert lab.state == "empty"
            assert id1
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
    assert "enable_indexing" not in domain_source
    assert "build_index" not in domain_source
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


def test_close_waits_for_inflight_v1_search_before_owner_cleanup():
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
        close_thread = threading.Thread(target=lab.close, daemon=True)
        close_thread.start()
        try:
            time.sleep(0.05)
            assert close_thread.is_alive(), "close must wait while V1 search owns its connection"
            assert future.running()
        finally:
            release.set()
        close_thread.join(5)
        assert not close_thread.is_alive()
        assert future.done()
        assert lab._closed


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


MAX_BODY_BYTES = 64 * 1024
