"""REALUSE06 read-only directory search tests over temporary data only."""

from __future__ import annotations

import hashlib
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import tempfile
import threading
import time
from unittest.mock import patch

import pytest

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))
if str(REPOSITORY_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

from domain.file_search import FileSearchAdapter  # noqa: E402
from domain.file_rename_preview import FileRenamePreviewAdapter, FileRenameRulePreferenceStore  # noqa: E402
from domain.file_task_history import FileTaskHistoryAdapter  # noqa: E402
from domain.persistent_file_directories import PersistentFileDirectoryRegistry  # noqa: E402
from file_search_bridge import FileSearchBridge  # noqa: E402
from file_rename_preview_bridge import FileRenamePreviewBridge  # noqa: E402
from file_task_history_bridge import FileTaskHistoryBridge  # noqa: E402
from shell_bridge import ShellBridge  # noqa: E402
from workspace_core_bridge import create_persistent_app_workspace_bridge  # noqa: E402


class PersistentFileSession:
    def __init__(self, base: Path, *, worker_fn=None):
        self.base = base
        self.local_app_data = base / "local-app-data"
        self.local_app_data.mkdir(parents=True, exist_ok=True)
        self.selected_root = base / "chosen-folder"
        self.selected_root.mkdir(parents=True, exist_ok=True)
        self.core = create_persistent_app_workspace_bridge(
            REPOSITORY_ROOT, local_app_data_root=self.local_app_data,
        )
        self.store = self.core.tasks.store
        self.registry = PersistentFileDirectoryRegistry(
            self.core.tasks, self.store,
            isolated_root=self.core.isolated_root,
            database_path=self.core.isolated_database_path,
        )
        self.search = FileSearchAdapter(
            self.core.tasks, self.store,
            isolated_root=self.core.isolated_root,
            database_path=self.core.isolated_database_path,
            directory_registry=self.registry,
            worker_fn=worker_fn,
        )
        self.history = FileTaskHistoryAdapter(
            self.store, self.search, isolated_root=self.core.isolated_root,
        )

    def close_adapters(self):
        self.history.close()
        self.search.close()
        self.registry.close()

    def close(self):
        self.close_adapters()
        self.core.close()

    def register(self):
        assert self.search.register_directory(str(self.selected_root)), self.search.status
        selected = next(row for row in self.search._directories if row.registry_key)
        return selected

    def grant(self, permission: str):
        intent = self.search.request_permission_confirmation(permission)
        assert intent.get("token"), self.search.status
        assert self.search.confirm_permission(str(intent["token"])), self.search.status

    def search_for(self, keyword="", extension=""):
        self.search.update_keyword(keyword)
        self.search.update_extension_filter(extension)
        assert self.search.start_search(), self.search.status
        task_id = str(self.search._context["task_id"])
        deadline = time.monotonic() + 10
        while self.search.busy and time.monotonic() < deadline:
            self.search.poll()
            time.sleep(0.005)
        self.search.poll()
        assert not self.search.busy, "bounded file search worker did not complete"
        return task_id


@pytest.fixture
def evidence_root():
    root = APP_ROOT.parents[1] / "tools" / "evidence"
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="product-realuse06-", dir=root) as value:
        yield Path(value)


@pytest.fixture
def session(evidence_root):
    current = PersistentFileSession(evidence_root)
    try:
        yield current
    finally:
        current.close()


def file_facts(root: Path):
    values = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            values[path.relative_to(root).as_posix()] = (
                hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_size,
                path.stat().st_mtime_ns,
            )
    return values


def test_user_registration_is_separate_from_search_consent_and_persists_across_sessions(session, evidence_root):
    for index in range(23):
        (session.selected_root / f"needle-{index:02}.txt").write_text(
            f"synthetic {index}", encoding="utf-8",
        )
    (session.selected_root / "needle-excluded.md").write_text("synthetic", encoding="utf-8")
    before_files = file_facts(session.selected_root)

    selected = session.register()
    assert selected.directory_id == 0
    assert not selected.grant_enabled
    first_key = str(selected.registry_key)
    assert session.store.connection.execute(
        "SELECT count(*) FROM file_directories WHERE canonical_path = ?",
        (str(session.selected_root),),
    ).fetchone()[0] == 0, "registration alone must not create a V1 permission target"
    second_root = session.base / "second-chosen-folder"
    second_root.mkdir()
    assert session.search.register_directory(str(second_root)), session.search.status
    assert len(session.registry.records()) == 2
    first_selection = next(row for row in session.search._directories if row.registry_key == first_key)
    assert session.search.select_directory(first_selection.selection_index)
    session.grant("filesystem.search")
    selected = next(row for row in session.search._directories if row.registry_key == first_key)
    assert selected.directory_id > 0 and selected.grant_enabled
    assert not selected.open_grant_enabled

    search_task = session.search_for("needle", ".txt")
    assert session.search.lifecycle == "completed", session.search.status
    assert session.search.total_matches == 23
    assert len(session.search.results) == 20
    assert session.search.can_next_page
    assert not session.search.selected_open_directory_enabled
    assert session.search.next_page()
    next_page_task = str(session.search._context["task_id"])
    assert next_page_task != search_task
    deadline = time.monotonic() + 10
    while session.search.busy and time.monotonic() < deadline:
        session.search.poll()
        time.sleep(0.005)
    session.search.poll()
    assert session.search.lifecycle == "completed", session.search.status
    assert len(session.search.results) == 3
    assert session.search._context is None
    assert file_facts(session.selected_root) == before_files
    assert session.store.connection.execute(
        "SELECT count(*) FROM tasks WHERE skill_id = 'file.search'",
    ).fetchone()[0] == 2

    workspace_id = session.core.editor.selected_workspace_id
    workspace = session.store.workspace(workspace_id)
    database_path = session.core.isolated_database_path
    session.close()

    reopened = PersistentFileSession(evidence_root)
    try:
        assert reopened.core.editor.selected_workspace_id == workspace_id
        assert reopened.store.workspace(workspace_id) == workspace
        assert len(reopened.registry.records()) == 2
        restored = next(row for row in reopened.search._directories if row.registry_key == first_key)
        assert restored.grant_enabled and restored.directory_id > 0
        assert restored.open_grant_enabled is False
        assert database_path.is_file()
    finally:
        reopened.close()


def test_search_and_location_permissions_are_independent_and_v1_open_is_rechecked(session):
    (session.selected_root / "locate-me.txt").write_text("synthetic", encoding="utf-8")
    session.register()
    session.grant("filesystem.search")
    task_count = int(session.store.connection.execute("SELECT count(*) FROM tasks").fetchone()[0])
    assert session.search_for("locate-me", ".txt")
    result = session.search.results[0]
    location_key = str(result["location_key"])
    assert not session.search.open_result_location(location_key)
    assert "单独授权" in session.search.status
    assert int(session.store.connection.execute("SELECT count(*) FROM tasks").fetchone()[0]) == task_count + 1

    session.grant("filesystem.open_directory")
    assert session.search.selected_open_directory_enabled
    session.search_for("locate-me", ".txt")
    location_key = str(session.search.results[0]["location_key"])
    # Validate V1's real operation-time permission and file-identity gate while
    # preventing the test from opening a visible Explorer window.
    with patch("os.startfile") as startfile:
        assert session.search.open_result_location(location_key), session.search.status
        startfile.assert_called_once_with(str(session.selected_root))
    assert int(session.store.connection.execute("SELECT count(*) FROM tasks").fetchone()[0]) == task_count + 2
    assert "请求 Windows 打开" in session.search.status


def test_revocation_directory_replacement_and_expired_result_fail_closed(session):
    (session.selected_root / "stale.txt").write_text("original", encoding="utf-8")
    session.register()
    session.grant("filesystem.search")
    session.grant("filesystem.open_directory")
    assert session.search_for("stale", ".txt")
    stale_key = str(session.search.results[0]["location_key"])
    selected = next(row for row in session.search._directories if row.registry_key)
    assert session.search.revoke_permission("filesystem.search")
    assert not session.search.can_search
    assert not session.search.open_result_location(stale_key)

    assert session.search.request_permission_confirmation("filesystem.search")
    directory_id = next(row for row in session.search._directories if row.registry_key).directory_id
    old = session.selected_root.with_name("chosen-folder-old")
    session.selected_root.rename(old)
    session.selected_root.mkdir()
    (session.selected_root / "stale.txt").write_text("replacement", encoding="utf-8")
    key = str(selected.registry_key)
    assert session.registry.register(str(session.selected_root)) == key
    session.search.refresh_directories()
    replacement = next(row for row in session.search._directories if row.registry_key == key)
    assert replacement.requires_reauthorization
    assert not replacement.to_dict()["search_enabled"]
    before = int(session.store.connection.execute("SELECT count(*) FROM tasks").fetchone()[0])
    session.search.select_directory(replacement.selection_index)
    assert not session.search.start_search()
    assert int(session.store.connection.execute("SELECT count(*) FROM tasks").fetchone()[0]) == before
    assert not bool(session.store.get_file_directory(directory_id)["enabled"])
    assert not session.search.confirm_permission("stale-token")


def test_revoked_permission_while_worker_waits_drops_result_before_publication(evidence_root):
    entered = threading.Event()
    release = threading.Event()

    def delayed_worker(database_path, sample_interval_seconds, request, cancel_event):
        entered.set()
        if not release.wait(5):
            raise TimeoutError("synthetic worker gate timed out")
        from super_brain.tasking import execute_file_search_and_audit
        return execute_file_search_and_audit(
            database_path, sample_interval_seconds, request, cancel_event,
        )

    current = PersistentFileSession(evidence_root, worker_fn=delayed_worker)
    try:
        (current.selected_root / "late.txt").write_text("synthetic", encoding="utf-8")
        current.register()
        current.grant("filesystem.search")
        assert current.search.start_search()
        assert entered.wait(5)
        assert current.search.revoke_permission("filesystem.search")
        release.set()
        deadline = time.monotonic() + 10
        while current.search.busy and time.monotonic() < deadline:
            current.search.poll()
            time.sleep(0.005)
        current.search.poll()
        assert not current.search.results
        assert current.search.lifecycle in {"cancelled", "failed", "permission_denied", "unknown"}
        assert int(current.store.connection.execute(
            "SELECT count(*) FROM tasks WHERE skill_id = 'file.search'",
        ).fetchone()[0]) == 1
    finally:
        release.set()
        current.close()


def test_search_cancel_is_verified_and_never_changes_source_files(evidence_root):
    entered = threading.Event()
    release = threading.Event()

    def delayed_worker(database_path, sample_interval_seconds, request, cancel_event):
        entered.set()
        if not release.wait(5):
            raise TimeoutError("synthetic cancel worker gate timed out")
        from super_brain.tasking import execute_file_search_and_audit
        return execute_file_search_and_audit(
            database_path, sample_interval_seconds, request, cancel_event,
        )

    current = PersistentFileSession(evidence_root, worker_fn=delayed_worker)
    try:
        (current.selected_root / "cancel-me.txt").write_text("synthetic", encoding="utf-8")
        before_files = file_facts(current.selected_root)
        current.register()
        current.grant("filesystem.search")
        assert current.search.start_search()
        assert entered.wait(5)
        assert current.search.cancel()
        release.set()
        deadline = time.monotonic() + 10
        while current.search.busy and time.monotonic() < deadline:
            current.search.poll()
            time.sleep(0.005)
        current.search.poll()
        assert current.search.lifecycle == "cancelled", current.search.status
        assert not current.search.results
        assert file_facts(current.selected_root) == before_files
    finally:
        release.set()
        current.close()


def test_history_reads_only_registered_search_facts_without_database_writes(session):
    (session.selected_root / "history.txt").write_text("synthetic", encoding="utf-8")
    session.register()
    session.grant("filesystem.search")
    session.search_for("history", ".txt")
    task_count = int(session.store.connection.execute("SELECT count(*) FROM tasks").fetchone()[0])
    before_changes = int(session.store.connection.total_changes)
    assert session.history.refresh()
    assert len(session.history.entries) == 1
    assert "已登记目录" in session.history.status
    entry = session.history.entries[0]
    assert entry["kind"] == "文件搜索"
    assert entry["verification"] == "verified"
    assert session.history.select_entry(entry["selection_key"])
    assert session.history.selected_detail["kind"] == "文件搜索"
    assert "history.txt" not in repr(session.history.selected_detail)
    assert int(session.store.connection.total_changes) == before_changes
    assert int(session.store.connection.execute("SELECT count(*) FROM tasks").fetchone()[0]) == task_count
    assert "未包含路径" in session.history.status


def test_search_applies_size_and_utc_modified_time_filters_without_source_changes(session):
    now = datetime.now(timezone.utc)
    samples = {
        "small-recent.txt": (b"ab", now.timestamp()),
        "match-recent.txt": (b"12345", now.timestamp()),
        "large-recent.txt": (b"1234567890", now.timestamp()),
        "match-old.txt": (b"abcde", (now - timedelta(days=2)).timestamp()),
    }
    for name, (body, modified) in samples.items():
        path = session.selected_root / name
        path.write_bytes(body)
        os.utime(path, (modified, modified))
    before_files = file_facts(session.selected_root)
    session.register()
    session.grant("filesystem.search")

    session.search.update_metadata_filters(
        "3", "7",
        (now - timedelta(hours=1)).isoformat(),
        (now + timedelta(hours=1)).isoformat(),
    )
    before_tasks = int(session.store.connection.execute("SELECT count(*) FROM tasks").fetchone()[0])
    assert session.search.start_search(), session.search.status
    deadline = time.monotonic() + 10
    while session.search.busy and time.monotonic() < deadline:
        session.search.poll()
        time.sleep(0.005)
    session.search.poll()
    assert session.search.lifecycle == "completed", session.search.status
    assert [row["name"] for row in session.search.results] == ["match-recent.txt"]
    assert int(session.store.connection.execute("SELECT count(*) FROM tasks").fetchone()[0]) == before_tasks + 1
    match = session.search.results[0]
    assert match["organization_suggestion"] == "文本"
    assert not match["organization_adopted"]
    before_adoption_tasks = int(session.store.connection.execute("SELECT count(*) FROM tasks").fetchone()[0])
    assert session.search.accept_organization_suggestion(str(match["organization_key"]), True)
    assert session.search.results[0]["organization_adopted"]
    assert "没有移动" in session.search.status
    assert session.search.accept_organization_suggestion(str(match["organization_key"]), False)
    assert not session.search.results[0]["organization_adopted"]
    assert int(session.store.connection.execute("SELECT count(*) FROM tasks").fetchone()[0]) == before_adoption_tasks
    assert file_facts(session.selected_root) == before_files

    session.search.update_metadata_filters("9", "2", "", "")
    before_invalid = int(session.store.connection.execute("SELECT count(*) FROM tasks").fetchone()[0])
    assert not session.search.start_search()
    assert session.search.lifecycle == "permission_denied"
    assert int(session.store.connection.execute("SELECT count(*) FROM tasks").fetchone()[0]) == before_invalid

    session.search.update_metadata_filters("", "", "2026-11-28T00:00:00", "")
    assert not session.search.start_search()
    assert int(session.store.connection.execute("SELECT count(*) FROM tasks").fetchone()[0]) == before_invalid


def test_registered_paths_reject_traversal_reparse_and_v2_data_area(session):
    with pytest.raises((ValueError, OSError)):
        session.registry.register(str(session.core.isolated_root))
    with pytest.raises((ValueError, OSError)):
        session.registry.register(str(session.selected_root / ".." / "outside"))

    target = session.base / "outside-target"
    target.mkdir()
    link = session.base / "selected-link"
    try:
        link.symlink_to(target, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Windows symlink creation is unavailable without changing system policy")
    with pytest.raises((ValueError, OSError)):
        session.registry.register(str(link))
    assert not session.registry.records()


def test_persistent_qml_exposes_registration_consent_and_location_without_rename_controls(session):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("QT_QUICK_BACKEND", "software")
    from PySide6.QtCore import QObject, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQuick import QQuickWindow
    from PySide6.QtQml import QQmlComponent, QQmlEngine

    app = QGuiApplication.instance() or QGuiApplication(["product-realuse06-offscreen"])
    assert app is not None
    (session.selected_root / "plan.txt").write_text("synthetic", encoding="utf-8")
    session.register()
    session.grant("filesystem.search")
    session.search_for()
    assert len(session.search.results) == 1
    assert session.search.results[0]["organization_key"]
    preference_store = FileRenameRulePreferenceStore(session.base / "preferences")
    rename_adapter = FileRenamePreviewAdapter(
        session.core.tasks, session.store, session.search,
        isolated_root=session.core.isolated_root,
        rule_preference_store=preference_store,
    )
    assert rename_adapter.set_rule("suffix", "-review", "")
    rename_adapter.close()
    rename_adapter = FileRenamePreviewAdapter(
        session.core.tasks, session.store, session.search,
        isolated_root=session.core.isolated_root,
        rule_preference_store=preference_store,
    )
    assert rename_adapter.rule_mode == "suffix"
    assert rename_adapter.rule.value == "-review"
    assert not rename_adapter.can_generate
    shell = ShellBridge(session_mode="isolated_persistent_app_workspace")
    bridge = FileSearchBridge(session.search, shell)
    rename = FileRenamePreviewBridge(rename_adapter, bridge, shell)
    history = FileTaskHistoryBridge(session.history, bridge)
    engine = QQmlEngine()
    context = engine.rootContext()
    context.setContextProperty("fileSearch", bridge)
    context.setContextProperty("fileRenamePreview", rename)
    context.setContextProperty("fileTaskHistory", history)
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(APP_ROOT / "qml" / "pages" / "FilesPage.qml")))
    page = component.create(context)
    if page is None:
        pytest.fail("FilesPage.qml failed to load: " + "\n".join(item.toString() for item in component.errors()))
    window = QQuickWindow()
    window.resize(960, 800)
    page.setParentItem(window.contentItem())
    page.setProperty("width", 960)
    page.setProperty("height", 800)
    window.show()
    app.processEvents()
    scroll = page.findChild(QObject, "fileSearchScrollView")
    flickable = scroll.property("contentItem") if scroll is not None else None
    if flickable is not None:
        flickable.setProperty("contentY", 10000)
    app.processEvents()
    try:
        assert bridge.persistentMode
        assert bridge.renameCapabilityEnabled
        assert page.objectName() == "filesPage"
        assert page.findChild(QObject, "fileDirectoryRegisterButton") is not None
        assert page.findChild(QObject, "fileSearchPermissionButton") is not None
        assert page.findChild(QObject, "fileSearchMinimumSizeInput") is not None
        assert page.findChild(QObject, "fileSearchMaximumSizeInput") is not None
        assert page.findChild(QObject, "fileSearchModifiedAfterInput") is not None
        assert page.findChild(QObject, "fileSearchModifiedBeforeInput") is not None
        assert page.findChild(QObject, "fileDirectoryPicker") is not None
        assert page.findChild(QObject, "fileRenameRuleGrid") is not None
        generate = page.findChild(QObject, "fileRenameGenerateButton")
        assert generate is not None and not bool(generate.property("enabled"))
        assert "fileOrganizationSuggestion_" in (APP_ROOT / "qml" / "pages" / "FilesPage.qml").read_text(encoding="utf-8")
        organization_key = str(session.search.results[0]["organization_key"])
        assert bridge.acceptOrganizationSuggestion(organization_key, True)
        assert bridge.results[0]["organization_adopted"]
        assert bridge.acceptOrganizationSuggestion(organization_key, False)
        assert not bridge.results[0]["organization_adopted"]
    finally:
        history.shutdown()
        rename.shutdown()
        bridge.shutdown()
        window.close()
        window.deleteLater()
        page.deleteLater()
        engine.deleteLater()
