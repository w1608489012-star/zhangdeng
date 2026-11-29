"""PRODUCT-REALUSE10 isolated persistence and navigation contracts."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QObject, QCoreApplication, QPoint, QPointF, QUrl, Qt, Property, Signal, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent, QQmlEngine
from PySide6.QtTest import QTest
from PySide6.QtQuickControls2 import QQuickStyle

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
for candidate in (APP_ROOT, REPOSITORY_ROOT / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from clipboard_read_bridge import ClipboardReadBridge
from command_nav_bridge import CommandNavigationBridge
from application_catalog_bridge import ApplicationCatalogBridge
from application_launch_preview_bridge import ApplicationLaunchPreviewBridge
from device_monitor_bridge import DeviceMonitorBridge
from domain.favorites import FavoritesBridge, FavoritesStore
from domain.device_monitor_preferences import DeviceMonitorPreferenceStore
from domain.settings_preferences import (
    PreferenceStore,
    SettingsPreferenceService,
)
from super_brain.clipboard import ClipboardOperationError, make_snapshot
from super_brain.storage import LocalStore
from super_brain.tasking import TaskService


@pytest.fixture(scope="module")
def qapp():
    assert os.environ.get("QT_QPA_PLATFORM") == "offscreen"
    assert os.environ.get("QT_QUICK_BACKEND") == "software"
    QQuickStyle.setStyle("Basic")
    return QGuiApplication.instance() or QGuiApplication([])


def _window(qapp, component_name: str, *, preferences=None, favorites=None,
            clipboard=None, scenario_insight=None, device_monitor=None,
            workspace_core=None, app_catalog=None, app_launch_preview=None,
            workspace_user_application=None, width: int = 900, height: int = 650):
    engine = QQmlApplicationEngine()
    context = engine.rootContext()
    context.setContextProperty("preferences", preferences)
    context.setContextProperty("favoritesStore", favorites)
    context.setContextProperty("clipboardReader", clipboard)
    context.setContextProperty("scenarioInsight", scenario_insight)
    context.setContextProperty("deviceMonitor", device_monitor)
    context.setContextProperty("workspaceCore", workspace_core)
    context.setContextProperty("appCatalog", app_catalog)
    context.setContextProperty("appLaunchPreview", app_launch_preview)
    context.setContextProperty("workspaceUserApplication", workspace_user_application)
    engine.addImportPath(str(APP_ROOT / "qml"))
    source = f'''\
import QtQuick
import QtQuick.Window
import "pages"
Window {{ width: {int(width)}; height: {int(height)}; visible: true
    {component_name} {{ anchors.fill: parent }}
}}
'''
    component = QQmlComponent(engine)
    component.setData(source.encode("utf-8"), QUrl.fromLocalFile(str(APP_ROOT / "qml" / "realuse10-test.qml")))
    window = component.create()
    if window is None:
        errors = " | ".join(error.toString() for error in component.errors())
        engine.deleteLater()
        raise AssertionError("QML load failed: " + errors)
    QCoreApplication.processEvents()
    return engine, component, window


def _find(root, name: str):
    matches = root.findChildren(QObject, name)
    stack = [root.contentItem() if callable(getattr(root, "contentItem", None)) else root]
    while stack:
        item = stack.pop()
        if item.objectName() == name and item not in matches:
            matches.append(item)
        children = getattr(item, "childItems", None)
        if callable(children):
            stack.extend(children())
    assert matches, f"QML item not found: {name}"
    visible = [item for item in matches if bool(item.property("visible"))]
    return visible[0] if visible else matches[0]


def _close(engine, window):
    window.close()
    QCoreApplication.processEvents()
    engine.deleteLater()
    QCoreApplication.processEvents()


class _ClipboardFixture:
    def __init__(self, text: str = "synthetic only"):
        self.text = text
        self.read_count = 0
        self.writes: list[str] = []

    def read_snapshot(self):
        self.read_count += 1
        return make_snapshot(self.text)

    def write_if_unchanged(self, expected_digest: str, replacement: str) -> None:
        current = make_snapshot(self.text)
        if current.digest != expected_digest:
            raise ClipboardOperationError("changed", "剪贴板内容已变化；拒绝覆盖。")
        self.writes.append(replacement)
        self.text = replacement


class _SettingsCoordinationFixture(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self._snapshot = {"paused": False, "doNotDisturb": False}
        self.calls = []

    @Property(bool, notify=changed)
    def enabled(self):
        return True

    @Property("QVariant", notify=changed)
    def snapshot(self):
        return dict(self._snapshot)

    @Property(str, notify=changed)
    def status(self):
        return "协调偏好已从合成服务读取。"

    @Slot(bool, bool, result=bool)
    def setGlobalControls(self, paused, do_not_disturb):
        self.calls.append((bool(paused), bool(do_not_disturb)))
        self._snapshot = {"paused": bool(paused), "doNotDisturb": bool(do_not_disturb)}
        self.changed.emit()
        return True


class _SettingsWorkspaceFixture(QObject):
    changed = Signal()

    def __init__(self, data_directory: Path):
        super().__init__()
        self._data_directory = str(data_directory)

    @Property(str, notify=changed)
    def dataDirectoryPath(self):
        return self._data_directory


class _WorkspaceRepository:
    def __init__(self, workspace):
        self.workspace = workspace

    def get_workspace(self, workspace_id):
        return self.workspace if str(self.workspace.workspace_id) == str(workspace_id) else None


class _WorkspaceEditor:
    def __init__(self, workspace):
        self.workspaces = [workspace]
        self.repository = _WorkspaceRepository(workspace)
        self.selected_workspace_id = ""
        self.version = 0


class _WorkspaceCore:
    enabled = True

    def __init__(self, workspace):
        self.editor = _WorkspaceEditor(workspace)

    def selectWorkspace(self, workspace_id):
        current = self.editor.repository.get_workspace(workspace_id)
        if current is None:
            return False
        self.editor.selected_workspace_id = str(workspace_id)
        self.editor.version = current.version
        return True


class _SkillTargets:
    enabled = True

    def __init__(self, target_id):
        self.favoriteTargets = [{"target_id": target_id, "name": "合成技能", "version": 2,
                                 "enabled": True, "available": True}]
        self.selected = ""

    def selectByStableId(self, target_id):
        if str(target_id) != str(self.favoriteTargets[0]["target_id"]):
            return False
        self.selected = str(target_id)
        return True


def test_shortcut_preferences_validate_persist_and_restore_only_app_local_values(qapp, tmp_path):
    service = SettingsPreferenceService(PreferenceStore(root_dir=tmp_path))
    assert service.openPaletteShortcut == "Ctrl+K"
    assert service.closePaletteShortcut == "Escape"
    assert service.validateShortcuts("Alt+J", "Escape")["success"]
    assert not service.validateShortcuts("Ctrl+K", "ctrl+k")["success"]
    assert not service.validateShortcuts("Ctrl+Q", "Escape")["success"]
    assert service.saveShortcuts("Alt+J", "Ctrl+Escape")
    assert service.openPaletteShortcut == "Alt+J"
    assert service.closePaletteShortcut == "Ctrl+Escape"
    raw = json.loads((tmp_path / "shortcuts.json").read_text(encoding="utf-8"))
    assert raw == {"schema_version": 1, "open_palette": "Alt+J", "close_palette": "Ctrl+Escape"}
    assert set(raw) == {"schema_version", "open_palette", "close_palette"}

    restarted = SettingsPreferenceService(PreferenceStore(root_dir=tmp_path))
    assert restarted.openPaletteShortcut == "Alt+J"
    assert restarted.closePaletteShortcut == "Ctrl+Escape"
    assert restarted.setTheme("dark")
    assert restarted.setDensity("compact")
    business_store = LocalStore(tmp_path / "business.sqlite3")
    try:
        favorite_id = business_store.add_favorite("application", "synthetic-app-01", "合成收藏")
        favorite_before = tuple(business_store.connection.execute(
            "SELECT target_type, target_id, label, enabled, sort_order FROM favorites WHERE favorite_id=?",
            (favorite_id,),
        ).fetchone())
        audit_before = int(business_store.connection.execute(
            "SELECT COUNT(*) FROM permission_audit"
        ).fetchone()[0])
        assert restarted.restoreDefaults()
        favorite_after = tuple(business_store.connection.execute(
            "SELECT target_type, target_id, label, enabled, sort_order FROM favorites WHERE favorite_id=?",
            (favorite_id,),
        ).fetchone())
        audit_after = int(business_store.connection.execute(
            "SELECT COUNT(*) FROM permission_audit"
        ).fetchone()[0])
        assert favorite_after == favorite_before
        assert audit_after == audit_before
    finally:
        business_store.close()
    again = SettingsPreferenceService(PreferenceStore(root_dir=tmp_path))
    assert (again.theme, again.density) == ("light", "standard")
    assert (again.openPaletteShortcut, again.closePaletteShortcut) == ("Ctrl+K", "Escape")

    shifted_symbols = {"0": ")", "1": "!", "2": "@", "3": "#", "4": "$",
                       "5": "%", "6": "^", "7": "&", "8": "*", "9": "("}
    for digit, symbol in shifted_symbols.items():
        assert again.saveShortcuts(f"Ctrl+Shift+{digit}", "Escape")
        assert list(again.openPaletteShortcutSequences) == [
            f"Ctrl+Shift+{digit}", f"Ctrl+Shift+{symbol}",
        ]
    assert again.validateShortcuts("Ctrl+Shift+1", "Escape")["success"]
    assert again.saveShortcuts("Ctrl+Shift+1", "Escape")
    assert list(again.openPaletteShortcutSequences) == ["Ctrl+Shift+1", "Ctrl+Shift+!"]
    engine = QQmlEngine()
    engine.rootContext().setContextProperty("preferences", again)
    component = QQmlComponent(engine)
    component.setData(b'''\
import QtQuick
import QtQuick.Window
Window {
    id: root
    width: 320; height: 180
    visible: true
    property int activations: 0
    Shortcut {
        objectName: "digitShortcut"
        sequences: preferences.openPaletteShortcutSequences
        context: Qt.ApplicationShortcut
        onActivated: root.activations += 1
    }
}
''', QUrl.fromLocalFile(str(APP_ROOT / "qml" / "shift-digit-test.qml")))
    window = component.create()
    assert window is not None, "shortcut QML failed to load: " + " | ".join(
        error.toString() for error in component.errors()
    )
    try:
        window.show()
        window.requestActivate()
        QCoreApplication.processEvents()
        modifiers = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier
        QTest.keyClick(window, Qt.Key.Key_1, modifiers)
        QCoreApplication.processEvents()
        assert int(window.property("activations")) == 1
        QTest.keyClick(window, Qt.Key.Key_Exclam, modifiers)
        QCoreApplication.processEvents()
        assert int(window.property("activations")) == 2
    finally:
        window.close()
        QCoreApplication.processEvents()
        engine.deleteLater()


def test_shortcut_save_failure_keeps_last_applied_binding_and_corrupt_data_is_not_overwritten(tmp_path):
    class _FailingStore:
        root_dir = tmp_path

        def load(self):
            from domain.settings_preferences import PreferenceLoadResult
            return PreferenceLoadResult("light", "standard", "missing")

        def save(self, _theme, _density):
            from domain.settings_preferences import PreferenceSaveResult
            return PreferenceSaveResult(True, "saved")

    service = SettingsPreferenceService(_FailingStore())
    service.shortcut_store.save = lambda *_args: (False, "Alt+J", "Escape", "save_failed")
    assert service.saveShortcuts("Alt+J", "Escape") is False
    assert service.openPaletteShortcut == "Ctrl+K"
    assert "未保存" in service.shortcutStatus

    path = tmp_path / "shortcuts.json"
    path.write_text("{not json", encoding="utf-8")
    corrupt = SettingsPreferenceService(PreferenceStore(root_dir=tmp_path))
    assert (corrupt.openPaletteShortcut, corrupt.closePaletteShortcut) == ("Ctrl+K", "Escape")
    assert corrupt.shortcutStatus.find("默认值") >= 0

    from domain.settings_preferences import MAX_SHORTCUT_BYTES
    oversized = b"x" * (MAX_SHORTCUT_BYTES + 1)
    path.write_bytes(oversized)
    bounded = SettingsPreferenceService(PreferenceStore(root_dir=tmp_path))
    assert bounded.shortcut_store.status_code == "too_large"
    assert (bounded.openPaletteShortcut, bounded.closePaletteShortcut) == ("Ctrl+K", "Escape")
    assert path.read_bytes() == oversized


def test_settings_qml_explicitly_saves_shortcuts_and_updates_session_service(qapp, tmp_path):
    service = SettingsPreferenceService(PreferenceStore(root_dir=tmp_path))
    engine, _component, window = _window(qapp, "SettingsPage", preferences=service)
    try:
        _find(window, "settingsShortcuts").click()
        opened = _find(window, "shortcutOpenPaletteDraft")
        closed = _find(window, "shortcutClosePaletteDraft")
        opened.setProperty("text", "Alt+J")
        closed.setProperty("text", "Ctrl+Escape")
        _find(window, "validateShortcutDrafts").click()
        assert "没有冲突" in str(_find(window, "shortcutDraftStatus").property("text"))
        assert service.openPaletteShortcut == "Ctrl+K"
        _find(window, "saveShortcutDrafts").click()
        assert service.openPaletteShortcut == "Alt+J"
        assert service.closePaletteShortcut == "Ctrl+Escape"
        assert "已保存并应用" in service.shortcutStatus
        app_qml = (APP_ROOT / "qml/App.qml").read_text(encoding="utf-8")
        assert 'sequences: (typeof preferences !== "undefined" && preferences' in app_qml
        assert "preferences.openPaletteShortcutSequences" in app_qml
        assert "preferences.closePaletteShortcut" in app_qml
    finally:
        _close(engine, window)


def test_favorites_persist_reorder_rename_and_keep_full_ids_inside_python(tmp_path, request):
    workspace_id = "ws-stable-00000000000000000001"
    skill_id = "skill-stable-00000000000000000002"
    workspace = SimpleNamespace(workspace_id=workspace_id, name="合成工作空间", version=3, enabled=True)
    core = _WorkspaceCore(workspace)
    skills = _SkillTargets(skill_id)
    class _Applications:
        enabled = True

        def __init__(self):
            self.selected = ""
            self.registered_targets = ({
                "target_id": 11, "display_name": "合成应用",
                "available": True, "launch_authorized": False,
                "reason": "合成身份已核验",
            },)

        def select_registered_target(self, target_id):
            if int(target_id) != 11:
                return False
            self.selected = int(target_id)
            return True

    class _DirectoryRegistry:
        def __init__(self):
            self.row = {
                "key": "directory-stable-000000000001", "v1_directory_id": 7,
                "display_name": "合成资料目录", "active": True,
                "requires_reauthorization": False,
            }

        def records(self):
            return (dict(self.row),)

        def get(self, key):
            return dict(self.row) if str(key) == self.row["key"] else None

        def permission_states(self, record):
            allowed = bool(record.get("active")) and not bool(record.get("requires_reauthorization"))
            return allowed, allowed, allowed

        def validate_path_identity(self, record):
            return bool(record.get("active"))

    class _FileSearch:
        def __init__(self):
            self.selected = ""

        def select_registered_directory(self, key):
            if str(key) != "directory-stable-000000000001":
                return False
            self.selected = str(key)
            return True

    legacy = LocalStore(tmp_path / "legacy-v1.sqlite3")
    request.addfinalizer(legacy.close)
    legacy.add_favorite("application", "11", r"C:\synthetic\Demo.exe")
    legacy.add_favorite("directory", "7", "合成资料目录")
    applications = _Applications()
    directory_registry = _DirectoryRegistry()
    file_search_adapter = _FileSearch()
    store = FavoritesStore(tmp_path)
    bridge = FavoritesBridge(
        store, core, skills, application_adapter=applications,
        directory_registry=directory_registry, file_search_adapter=file_search_adapter,
        legacy_store=legacy,
    )
    assert len(bridge.entries) == 2
    assert [row["kind"] for row in bridge.entries] == ["application", "directory"]
    assert all(row["available"] for row in bridge.entries)
    assert bridge.entries[0]["label"] == "Demo.exe"
    assert legacy.favorite_count() == 2
    assert [row["label"] for row in legacy.favorites()] == [
        r"C:\synthetic\Demo.exe", "合成资料目录",
    ]
    assert bridge.selectTarget(bridge.entries[0]["token"])
    assert applications.selected == 11
    assert bridge.selectTarget(bridge.entries[1]["token"])
    assert file_search_adapter.selected == "directory-stable-000000000001"

    workspace_candidate = next(row for row in bridge.candidates if row["kind"] == "workspace")
    skill_candidate = next(row for row in bridge.candidates if row["kind"] == "skill")
    assert "target_id" not in workspace_candidate and "target_id" not in skill_candidate
    assert bridge.addCandidate(workspace_candidate["token"])
    bridge.refreshTargets()
    skill_candidate = next(row for row in bridge.candidates if row["kind"] == "skill")
    assert bridge.addCandidate(skill_candidate["token"])
    assert bridge.move(1, -1)
    workspace_index = next(
        index for index, row in enumerate(bridge.entries) if row["kind"] == "workspace"
    )
    assert bridge.rename(workspace_index, "常用工作区")

    workspace_entry = next(row for row in bridge.entries if row["kind"] == "workspace")
    assert "target_id" not in workspace_entry
    assert "workspace_id" not in workspace_entry
    assert workspace_entry["available"] is True
    assert bridge.selectTarget(workspace_entry["token"])
    assert core.editor.selected_workspace_id == workspace_id

    skill_entry = next(row for row in bridge.entries if row["kind"] == "skill")
    assert bridge.selectTarget(skill_entry["token"])
    assert skills.selected == skill_id
    disk = json.loads((tmp_path / "favorites.json").read_text(encoding="utf-8"))
    assert len(disk["entries"]) == 4
    assert all(set(item) == {"kind", "target_id", "label"} for item in disk["entries"])

    restarted = FavoritesBridge(
        FavoritesStore(tmp_path), core, skills, application_adapter=applications,
        directory_registry=directory_registry, file_search_adapter=file_search_adapter,
        legacy_store=legacy,
    )
    assert len(restarted.entries) == 4
    assert legacy.favorite_count() == 2
    assert {entry["label"] for entry in restarted.entries} >= {
        "合成技能", "常用工作区", "Demo.exe", "合成资料目录",
    }
    workspace.workspace_id = "changed-identity"
    restarted.refreshTargets()
    workspace_index = next(
        index for index, row in enumerate(restarted.entries) if row["kind"] == "workspace"
    )
    assert restarted.resolve(workspace_index)["available"] is False
    assert restarted.remove(workspace_index)
    applications.registered_targets[0]["available"] = False
    directory_registry.row["active"] = False
    restarted.refreshTargets()
    application_index = next(
        index for index, row in enumerate(restarted.entries) if row["kind"] == "application"
    )
    directory_index = next(
        index for index, row in enumerate(restarted.entries) if row["kind"] == "directory"
    )
    assert restarted.resolve(application_index)["available"] is False
    assert restarted.resolve(directory_index)["available"] is False
    assert restarted.remove(application_index)
    directory_index = next(
        index for index, row in enumerate(restarted.entries) if row["kind"] == "directory"
    )
    assert restarted.remove(directory_index)
    final_entries = FavoritesBridge(
        FavoritesStore(tmp_path), core, skills, application_adapter=applications,
        directory_registry=directory_registry, file_search_adapter=file_search_adapter,
    ).entries
    assert len(final_entries) == 1 and final_entries[0]["kind"] == "skill"


def test_favorites_qml_uses_persistent_store_and_exposes_only_opaque_target_tokens(qapp, tmp_path):
    store = FavoritesStore(tmp_path)
    bridge = FavoritesBridge(store)
    engine, _component, window = _window(qapp, "FavoritesPage", favorites=bridge)
    try:
        page = _find(window, "favoritesPage")
        candidates = bridge.candidates
        files = next(row for row in candidates if row["route"] == "files")
        page.setProperty("selectedCandidateToken", files["token"])
        _find(window, "openAddFavoriteDialog").click()
        _find(window, "confirmAddFavorite").click()
        QCoreApplication.processEvents()
        assert len(bridge.entries) == 1
        assert bridge.entries[0]["route"] == "files"
        assert (tmp_path / "favorites.json").exists()
        assert "V2 专属收藏文件" in str(_find(window, "favoritesSessionNotice").property("text"))
        routes = []
        page.navigateTarget.connect(lambda route, kind, token: routes.append((route, kind, token)))
        _find(window, "openFavorite_0").click()
        assert routes and routes[0][0:2] == ("files", "route")
        assert "target_id" not in bridge.entries[0]
    finally:
        _close(engine, window)


def test_clipboard_bridge_requires_explicit_snapshot_and_rejects_stale_copy_or_clear(tmp_path):
    clipboard = _ClipboardFixture("synthetic clipboard only")
    store = LocalStore(tmp_path / "workspace.sqlite3")
    bridge = ClipboardReadBridge(backend_factory=lambda: clipboard, tasks=TaskService(store, 10))
    try:
        assert clipboard.read_count == 0 and clipboard.writes == []
        first = bridge.readText()
        assert first["success"] and clipboard.read_count == 1
        read_task = bridge.lastTaskId
        assert store.get_task(read_task)["status"] == "completed"
        copied = bridge.copyPreview(first["snapshot_token"])
        assert copied["success"] and clipboard.writes == ["synthetic clipboard only"]
        copy_task = bridge.lastTaskId
        assert store.get_task(copy_task)["status"] == "completed"
        replay = bridge.clearClipboard(first["snapshot_token"])
        assert replay["success"] is False
        assert replay["code"] == "confirmation_required"

        second = bridge.readText()
        clipboard.text = "changed elsewhere"
        clear_intent = bridge.prepareClearClipboard(second["snapshot_token"])
        assert clear_intent["success"] is True
        refused = bridge.clearClipboard(
            second["snapshot_token"], clear_intent["confirmation_token"],
        )
        assert refused["success"] is False and refused["code"] == "changed"
        assert clipboard.text == "changed elsewhere"
        assert clipboard.writes == ["synthetic clipboard only"]

        third = bridge.readText()
        assert bridge.discardSnapshot(third["snapshot_token"])
        clear_intent = bridge.prepareClearClipboard(third["snapshot_token"])
        assert clear_intent["success"] is False
        assert bridge.clearClipboard(third["snapshot_token"], "old-token")["success"] is False
        assert clipboard.writes == ["synthetic clipboard only"]
        audit = store.permission_audit(100)
        assert any(row["task_id"] == read_task and row["decision"] == "completed" for row in audit)
        assert any(row["task_id"] == copy_task and row["decision"] == "completed" for row in audit)
        assert "synthetic clipboard only" not in repr([tuple(row) for row in audit])
    finally:
        bridge.close()
        store.close()


def test_clipboard_qml_clear_requires_second_confirmation_and_copy_is_explicit(qapp, tmp_path):
    clipboard = _ClipboardFixture("synthetic UI clipboard")
    store = LocalStore(tmp_path / "workspace.sqlite3")
    bridge = ClipboardReadBridge(backend_factory=lambda: clipboard, tasks=TaskService(store, 10))
    engine, _component, window = _window(qapp, "ClipboardPage", clipboard=bridge)
    try:
        assert clipboard.read_count == 0
        assert str(_find(window, "clipboardTextContent").property("text")) == ""
        _find(window, "readClipboardOnce").click()
        QCoreApplication.processEvents()
        assert clipboard.read_count == 1
        assert str(_find(window, "clipboardTextContent").property("text")) == "synthetic UI clipboard"
        _find(window, "copyClipboardPreview").click()
        assert clipboard.writes == ["synthetic UI clipboard"]
        _find(window, "readClipboardOnce").click()
        _find(window, "confirmClearClipboard").click()
        assert clipboard.writes == ["synthetic UI clipboard"]
        _find(window, "cancelClearClipboard").click()
        assert clipboard.writes == ["synthetic UI clipboard"]
        _find(window, "confirmClearClipboard").click()
        _find(window, "applyClearClipboard").click()
        assert clipboard.text == ""
        assert clipboard.writes == ["synthetic UI clipboard", ""]
        assert str(_find(window, "clipboardTextContent").property("text")) == ""
    finally:
        _close(engine, window)
        bridge.close()
        store.close()


def test_quick_command_non_workspace_selection_routes_only_to_reviewed_page(tmp_path):
    class _Selected:
        command_id = "skill.file.search"
        name = "搜索文件"
        is_workspace = False

        @staticmethod
        def to_dict():
            return {"availability": "当前需要文件实验授权；本次只定位页面。"}

    class _Navigator:
        selected_result = _Selected()
        status = ""
        source_route = "home"
        confirm_calls = 0

        def confirm_selection(self):
            self.confirm_calls += 1
            raise AssertionError("non-workspace navigation must not call business confirmation")

        def open_palette(self, route):
            self.source_route = route

    class _Shell:
        currentPage = "home"
        prepared_calls = 0

        def navigate(self, route):
            self.currentPage = route
            return True

        def prepare_navigation(self, _route):
            return True

        def navigate_prepared(self, route):
            self.prepared_calls += 1
            self.currentPage = route
            return True

    navigator = _Navigator()
    shell = _Shell()
    bridge = CommandNavigationBridge(navigator, shell=shell)
    bridge.confirmSelection()
    assert shell.currentPage == "files"
    assert navigator.confirm_calls == 0
    assert "只定位页面" in bridge.status
    assert bridge.returnAvailable is True
    bridge.returnToSearch()
    assert shell.currentPage == "home"
    assert shell.prepared_calls == 1
    assert bridge.paletteOpen is True

    from domain.command_navigation import CommandNavigation
    from domain.workspace_core import WorkspaceEditor, WorkspaceRepository
    from main import build_command_navigation
    from super_brain.automation import WorkspaceService

    store = LocalStore(tmp_path / "workspace.sqlite3")
    tasks = TaskService(store, 10)
    repository = WorkspaceRepository(store, WorkspaceService(tasks))
    editor = WorkspaceEditor(repository)
    navigator = build_command_navigation(SimpleNamespace(tasks=tasks, editor=editor))
    commands = navigator.commands
    ui_features = tuple(item for item in commands.commands() if item.action == "ui_feature")
    assert len(ui_features) == 43
    assert len({item.command_id for item in ui_features}) == 43
    for item in ui_features:
        assert any(found.command_id == item.command_id for found in commands.search(item.name))

    settings_feature = next(item for item in ui_features if item.target_id == "settings-shortcut-editor")
    mapped = CommandNavigation._map_command(settings_feature)
    assert mapped.feature_route == "settings"
    assert mapped.feature_section == "shortcuts"
    routed = CommandNavigationBridge(SimpleNamespace(selected_result=mapped))
    requests = []
    routed.featureNavigationRequested.connect(lambda *args: requests.append(args))
    routed.confirmSelection()
    assert requests == [("settings", "shortcuts", "快捷键编辑")]
    assert routed.paletteOpen is False
    assert routed.returnAvailable is False
    assert "没有" not in routed.status
    store.close()


def test_unreviewed_quick_command_has_no_route_or_business_side_effect():
    class _Selected:
        command_id = "unreviewed.synthetic.command"
        name = "未审核命令"
        is_workspace = False

        @staticmethod
        def to_dict():
            return {"availability": "未知"}

    class _Navigator:
        selected_result = _Selected()
        confirm_calls = 0

        def confirm_selection(self):
            self.confirm_calls += 1

    class _Shell:
        currentPage = "home"
        calls = 0

        def navigate(self, _route):
            self.calls += 1
            return True

    navigator, shell = _Navigator(), _Shell()
    bridge = CommandNavigationBridge(navigator, shell=shell)
    bridge.confirmSelection()
    assert shell.calls == 0
    assert navigator.confirm_calls == 0
    assert bridge.paletteOpen is False
    assert "没有执行或导航" in bridge.status


def test_main_wires_persistent_favorites_and_keeps_private_data_boundaries_explicit():
    main = (APP_ROOT / "main.py").read_text(encoding="utf-8")
    favorites = (APP_ROOT / "domain/favorites.py").read_text(encoding="utf-8")
    app_qml = (APP_ROOT / "qml/App.qml").read_text(encoding="utf-8")
    assert "FavoritesStore(preferences.store.root_dir)" in main
    assert "if options.dev_isolated_db or product_mode:" in main
    assert "build_command_navigation(workspace_core, workspace_coordinator)" in main
    assert 'setContextProperty("favoritesStore", favorites_store)' in main
    assert 'favoritesStore.resolveToken(token)' in app_qml
    assert "favoritesStore.selectTarget(token)" in app_qml
    assert "shortcut" not in favorites.lower()
    assert "private" not in favorites.lower()


def test_dynamic_command_navigation_rechecks_identity_and_directory_selection_rechecks_grant(tmp_path):
    from domain.command_navigation import CommandNavigation
    from domain.workspace_core import WorkspaceEditor, WorkspaceRepository
    from domain.persistent_file_directories import PersistentFileDirectoryRegistry
    from domain.file_search import FileSearchAdapter
    from file_search_bridge import FileSearchBridge
    from super_brain.automation import WorkspaceService
    from super_brain.quick_commands import QuickCommand, QuickCommandService

    class Provider:
        def __init__(self):
            self.target_id = "41"

        def commands(self):
            return (QuickCommand(
                command_id="application:41", name="SyntheticApp", purpose="详情定位",
                module="测试对象", aliases=("测试应用",), action="application",
                required_skill="app.launch", target_type="application",
                target_id=self.target_id, enabled=False,
                unavailable_reason="测试中撤销了执行授权",
            ),)

    db_root = tmp_path / "workspace"
    db_root.mkdir()
    database = db_root / "workspace.sqlite3"
    store = LocalStore(database)
    tasks = TaskService(store, 10)
    provider = Provider()
    command_service = QuickCommandService(tasks, providers=(provider,))
    repository = WorkspaceRepository(store, WorkspaceService(tasks))
    editor = WorkspaceEditor(repository)
    navigator = CommandNavigation(command_service, repository, editor)
    assert len(navigator.search("SyntheticApp")) == 1
    assert navigator.select_index(0)

    class Shell:
        currentPage = "home"
        navigations = []

        def navigate(self, route):
            self.navigations.append(route)
            return True

    shell = Shell()
    bridge = CommandNavigationBridge(navigator, shell=shell)
    requests = []
    bridge.targetNavigationRequested.connect(lambda *args: requests.append(args))
    bridge.confirmSelection()
    assert requests == [("workspace", "41", "application", "SyntheticApp")]
    assert shell.navigations == []
    assert "本批不执行任何命令" in bridge.status

    provider.target_id = "42"
    bridge.confirmSelection()
    assert len(requests) == 1
    assert "身份或版本已变化" in bridge.status
    assert store.connection.execute("SELECT COUNT(*) FROM workspace_runs").fetchone()[0] == 0

    selected_root = tmp_path / "selected-directory"
    selected_root.mkdir()
    registry = PersistentFileDirectoryRegistry(
        tasks, store, isolated_root=db_root, database_path=database,
    )
    key = registry.register(str(selected_root))
    directory_id = registry.grant(key, "filesystem.open_directory")
    search = FileSearchAdapter(
        tasks, store, isolated_root=db_root, database_path=database,
        directory_registry=registry,
    )
    file_bridge = FileSearchBridge(search)
    try:
        assert file_bridge.selectRegisteredDirectoryByV1Id(str(directory_id))
        assert search.directory_registry.get(key) is not None
        assert registry.revoke(key, "filesystem.open_directory")
        assert not file_bridge.selectRegisteredDirectoryByV1Id(str(directory_id))
        app_qml = (APP_ROOT / "qml" / "App.qml").read_text(encoding="utf-8")
        assert "function openQuickCommandTarget" in app_qml
        assert "window.requestNavigate(route)" in app_qml
        assert "selectRegisteredDirectoryByV1Id" in app_qml
        assert "selectRegisteredTarget(Number(target.targetId))" in app_qml
    finally:
        file_bridge.shutdown()
        registry.close()
        store.close()


def test_quick_control_shortcut_and_coordination_controls_use_existing_preference_service(qapp):
    class _ScenarioInsight(QObject):
        changed = Signal()

        def __init__(self):
            super().__init__()
            self._snapshot = {"paused": False, "doNotDisturb": False}
            self.calls = []
            self.refreshes = 0

        @Property(bool, notify=changed)
        def enabled(self):
            return True

        @Property("QVariant", notify=changed)
        def snapshot(self):
            return dict(self._snapshot)

        @Property(str, notify=changed)
        def status(self):
            return "合成协调偏好已读取。"

        @Slot(result=bool)
        def refresh(self):
            self.refreshes += 1
            self.changed.emit()
            return True

        @Slot(bool, bool, result=bool)
        def setGlobalControls(self, paused, do_not_disturb):
            self.calls.append((bool(paused), bool(do_not_disturb)))
            self._snapshot = {"paused": bool(paused), "doNotDisturb": bool(do_not_disturb)}
            self.changed.emit()
            return True

    insight = _ScenarioInsight()
    engine, _component, window = _window(qapp, "QuickControlPage", scenario_insight=insight)
    try:
        pause = _find(window, "quickControlPauseSuggestions")
        dnd = _find(window, "quickControlDoNotDisturb")
        refresh = _find(window, "quickControlRefreshCoordination")
        assert bool(pause.property("enabled")) and bool(dnd.property("enabled"))
        assert not bool(pause.property("checked")) and not bool(dnd.property("checked"))

        for item in (pause, dnd):
            center = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
            QTest.mouseClick(
                window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                QPoint(round(center.x()), round(center.y())),
            )
            QCoreApplication.processEvents()
        assert insight.calls == [(True, False), (True, True)]
        refresh.click()
        assert insight.refreshes == 1

        app_qml = (APP_ROOT / "qml/App.qml").read_text(encoding="utf-8")
        assert 'objectName: "quickControlShortcut"' in app_qml
        assert 'sequence: "Ctrl+Shift+Space"' in app_qml
        assert "context: Qt.ApplicationShortcut" in app_qml
        assert 'onActivated: window.requestNavigate("quick-control")' in app_qml
        assert not SettingsPreferenceService(PreferenceStore(root_dir=None)).validateShortcuts(
            "Ctrl+Shift+Space", "Escape",
        )["success"]

        _close(engine, window)

        class _RegisteredApps(QObject):
            changed = Signal()

            def __init__(self):
                super().__init__()
                self.selected = 0

            @Property(bool, notify=changed)
            def enabled(self):
                return True

            @Property(str, notify=changed)
            def status(self):
                return "合成登记状态已回读。"

            @Property(int, notify=changed)
            def selectedTargetId(self):
                return self.selected

            @Property("QVariantList", notify=changed)
            def registeredTargets(self):
                return [{
                    "target_id": 42, "display_name": "合成记事应用",
                    "authorized": False, "available": True,
                    "reason": "合成目标未授予启动权限。",
                }]

            @Slot(int, result=bool)
            def selectRegisteredTarget(self, target_id):
                self.selected = int(target_id)
                self.changed.emit()
                return self.selected == 42

        registered = _RegisteredApps()
        engine, _component, window = _window(
            qapp, "AppsPage", app_catalog=ApplicationCatalogBridge(None),
            app_launch_preview=ApplicationLaunchPreviewBridge(None),
            workspace_user_application=registered,
        )
        try:
            card = _find(window, "appRegisteredTargetsCard")
            assert bool(card.property("visible"))
            assert not bool(_find(window, "appCatalogCandidateCard").property("visible"))
            assert _find(window, "appRegisteredTargetSelect_42") is not None
            assert "登记不等于授权" in str(_find(window, "appCatalogSafetyNotice").property("text"))
            _find(window, "appRegisteredTargetSelect_42").click()
            assert registered.selected == 42
        finally:
            _close(engine, window)
            engine = None
            window = None
    finally:
        if engine is not None and window is not None:
            _close(engine, window)


def test_settings_searches_nine_categories_and_syncs_real_session_controls(qapp, tmp_path):
    preferences = SettingsPreferenceService(PreferenceStore(root_dir=tmp_path / "prefs"))
    data_root = tmp_path / "data"
    data_root.mkdir()
    device_store = DeviceMonitorPreferenceStore(data_root)
    monitor = DeviceMonitorBridge(
        enabled=True, database_path=data_root / "workspace.sqlite3",
        sample_interval_seconds=10, preference_store=device_store,
        persistent_session=True,
    )
    coordination = _SettingsCoordinationFixture()
    workspace = _SettingsWorkspaceFixture(data_root)
    engine, _component, window = _window(
        qapp, "SettingsPage", preferences=preferences,
        device_monitor=monitor, scenario_insight=coordination,
        workspace_core=workspace,
    )
    try:
        page = _find(window, "settingsPage")
        assert int(page.property("categoryTotalCount")) == 9
        search = _find(window, "settingsCategorySearch")

        search.setProperty("text", "数据目录")
        QCoreApplication.processEvents()
        assert int(page.property("categoryCount")) == 1
        storage_row = _find(window, "settingsDataDirectory")
        assert str(storage_row.property("statusText")) == str(tmp_path / "data")

        search.setProperty("text", "协调")
        QCoreApplication.processEvents()
        pause = _find(window, "settingsPauseSuggestions")
        pause.click()
        QCoreApplication.processEvents()
        assert coordination.calls == [(True, False)]
        assert bool(_find(window, "settingsPauseSuggestions").property("checked"))

        search.setProperty("text", "采样")
        QCoreApplication.processEvents()
        interval = _find(window, "settingsDeviceIntervalValue")
        assert bool(interval.property("enabled"))
        interval.forceActiveFocus()
        QTest.keyClick(window, Qt.Key.Key_Up)
        QCoreApplication.processEvents()
        assert monitor.intervalSeconds == 15
        assert device_store.load().interval_seconds == 15
        assert not monitor.monitoring and not monitor.timerActive
    finally:
        _close(engine, window)
        monitor.shutdown()

