"""GUI-CLOSURE03 offscreen UI contracts; no visible desktop or real user data."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys

import pytest

from PySide6.QtCore import QObject, Property, Signal, QCoreApplication, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtTest import QTest

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
for candidate in (APP_ROOT, REPOSITORY_ROOT / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))


def _read(relative: str) -> str:
    return (REPOSITORY_ROOT / relative).read_text(encoding="utf-8")


class _FlagBridge(QObject):
    enabledChanged = Signal()

    def __init__(self, enabled: bool = False):
        super().__init__()
        self._enabled = enabled

    @Property(bool, notify=enabledChanged)
    def enabled(self) -> bool:
        return self._enabled


class _Shell(QObject):
    sessionModeChanged = Signal()

    def __init__(self, mode: str = "demo"):
        super().__init__()
        self._mode = mode

    @Property(str, notify=sessionModeChanged)
    def sessionMode(self) -> str:
        return self._mode

    @Property(str, constant=True)
    def modeLabel(self) -> str:
        return "隔离验收"

    @Property(str, constant=True)
    def sidebarModeNotice(self) -> str:
        return "仅使用合成数据"


@pytest.fixture(scope="module")
def qapp():
    assert os.environ.get("QT_QPA_PLATFORM") == "offscreen"
    assert os.environ.get("QT_QUICK_BACKEND") == "software"
    QQuickStyle.setStyle("Basic")
    return QGuiApplication.instance() or QGuiApplication([])


def _settings_window(qapp, preferences=None, mode: str = "demo", width: int = 900, height: int = 650):
    engine = QQmlApplicationEngine()
    context = engine.rootContext()
    context.setContextProperty("preferences", preferences)
    context.setContextProperty("shell", _Shell(mode))
    for name in ("workspaceCore", "planPreview", "workspaceHistory", "fileSearch",
                 "fileRenamePreview", "fileTaskHistory"):
        context.setContextProperty(name, _FlagBridge())
    context.setContextProperty("deviceCore04", _FlagBridge(mode == "isolated_devicelab"))
    context.setContextProperty("appCatalog", _FlagBridge(mode in {
        "isolated_applab", "isolated_app_execution_lab"
    }))
    engine.addImportPath(str(APP_ROOT / "qml"))
    source = f'''\
import QtQuick
import QtQuick.Window
import "pages"
Window {{
    objectName: "guiClosure03SettingsWindow"
    width: {int(width)}
    height: {int(height)}
    visible: true
    SettingsPage {{ anchors.fill: parent }}
}}
'''
    component = QQmlComponent(engine)
    component.setData(source.encode("utf-8"), QUrl.fromLocalFile(str(APP_ROOT / "qml" / "gui-closure03-test.qml")))
    window = component.create()
    if window is None:
        errors = " | ".join(error.toString() for error in component.errors())
        engine.deleteLater()
        raise AssertionError("QML load failed: " + errors)
    QCoreApplication.processEvents()
    QTest.qWait(20)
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


def _knowledge_window(qapp, width: int, height: int):
    from personal_knowledge_bridge import PersonalKnowledgeBridge

    engine = QQmlApplicationEngine()
    engine._fix02_warnings = []
    engine.warnings.connect(lambda errors: engine._fix02_warnings.extend(error.toString() for error in errors))
    engine._fix02_bridge = PersonalKnowledgeBridge(None)
    engine.rootContext().setContextProperty("personalKnowledge", engine._fix02_bridge)
    engine.addImportPath(str(APP_ROOT / "qml"))
    source = f'''\
import QtQuick
import QtQuick.Window
import "pages"
Window {{
    objectName: "guiClosure03KnowledgeWindow"
    width: {int(width)}
    height: {int(height)}
    visible: true
    PersonalKnowledgePage {{ anchors.fill: parent }}
}}
'''
    component = QQmlComponent(engine)
    component.setData(source.encode("utf-8"), QUrl.fromLocalFile(str(APP_ROOT / "qml" / "gui-closure03-knowledge-test.qml")))
    window = component.create()
    if window is None:
        errors = " | ".join(error.toString() for error in component.errors())
        engine.deleteLater()
        raise AssertionError("QML load failed: " + errors)
    QCoreApplication.processEvents()
    QTest.qWait(20)
    return engine, component, window


def test_private_knowledge_page_keeps_draft_preview_authorization_and_unknown_states_separate(qapp):
    source = _read("v2/app/qml/pages/PersonalKnowledgePage.qml")
    for marker in (
        'objectName: "knowledgeModeTabs"', 'objectName: "flashNotesTab"',
        'objectName: "textIndexTab"', 'objectName: "knowledgeSearchInput"',
        'objectName: "knowledgeBodyScroll"', 'objectName: "knowledgeConfirmationDialog"',
        'objectName: "discardKnowledgeDraftDialog"',
        'objectName: "knowledgeIndexAuthorizationDialog"',
        "personalKnowledge.cancelIndexBuild()", "personalKnowledge.status",
    ):
        assert marker in source
    assert "textFormat: TextEdit.PlainText" in source
    dialog_start = source.index('id: confirmationDialog')
    dialog_body = source[dialog_start:]
    assert "confirmationDialog.capturedKind" in dialog_body
    assert "visible: capturedKind" not in dialog_body
    engine, _component, window = _knowledge_window(qapp, 900, 650)
    try:
        dialog = _find(window, "knowledgeConfirmationDialog")
        dialog.setProperty("capturedKind", "clear")
        dialog.open()
        QCoreApplication.processEvents()
        assert _find(window, "confirmKnowledgeOperation")
        runtime_warnings = getattr(engine, "_fix02_warnings", [])
        assert not any("ReferenceError" in warning or "TypeError" in warning
                       for warning in runtime_warnings), " | ".join(runtime_warnings)
    finally:
        window.close()
        QCoreApplication.processEvents()
        engine.deleteLater()
        QCoreApplication.processEvents()


def test_private_knowledge_page_has_bounded_long_content_and_explicit_clear_scope():
    source = _read("v2/app/qml/pages/PersonalKnowledgePage.qml")
    assert 'objectName: "knowledgeListScroll"' in source
    assert 'objectName: "knowledgeBodyScroll"' in source
    assert 'objectName: "knowledgeSavePreviewBody"' in source
    assert 'capturedKind === "clear"' in source
    assert "personalKnowledge.confirmClear(token)" in source
    assert "仅限本次隔离实验和合成文本" in source
    assert "Layout.preferredWidth: Math.max(250, Math.min(360, root.width * 0.31))" in source


def test_private_knowledge_page_panels_fit_both_programmatic_logic_sizes(qapp):
    for width, height in ((900, 650), (1366, 768)):
        engine, _component, window = _knowledge_window(qapp, width, height)
        try:
            page = _find(window, "personalKnowledgePage")
            list_panel = _find(window, "knowledgeListPanel")
            editor_panel = _find(window, "knowledgeEditorPanel")
            assert list_panel.x() >= 0
            assert editor_panel.x() >= list_panel.x() + list_panel.width() - 1
            assert editor_panel.x() + editor_panel.width() <= page.width() + 1
            assert _find(window, "knowledgeListScroll")
            assert _find(window, "knowledgeBodyScroll")
        finally:
            window.close()
            QCoreApplication.processEvents()
            engine.deleteLater()
            QCoreApplication.processEvents()


def test_personal_skills_page_keeps_fixed_templates_and_confirmed_config_generation():
    source = _read("v2/app/qml/pages/PersonalSkillsPage.qml")
    for marker in (
        'objectName: "personalSkillCardList"', 'objectName: "personalSkillEditorDialog"',
        'objectName: "skillInvocationConfirmation"', 'objectName: "skillTemplateKind"',
        'objectName: "skillEditorTargetOrder"', 'objectName: "skillEditorWorkspaceBindings"',
        'objectName: "cancelSkillInvocation"', 'objectName: "confirmSkillInvocation"',
        "personalSkills.confirmInvocation(invocationDialog.capturedToken)",
        "personalSkills.cancelPreview(capturedToken)",
    ):
        assert marker in source
    assert "不会执行步骤或创建运行记录" in source
    assert "不会启动应用或打开目录" in source


def test_settings_center_has_real_categories_live_preferences_and_mode_statuses():
    source = _read("v2/app/qml/pages/SettingsPage.qml")
    for marker in (
        'objectName: "settingsCategoryPanel"', 'objectName: "settingsContentScrollView"',
        'objectName: "themeLightButton"', 'objectName: "themeDarkButton"',
        'objectName: "densityStandardButton"', 'objectName: "densityCompactButton"',
        'objectName: "settingsWorkspaceStatus"', 'objectName: "settingsFileStatus"',
        'objectName: "settingsSafetyNotice"', 'objectName: "restoreSettingsDialog"',
        "shell.modeLabel", "shell.modeNotice", "function fileStatus()",
        "return search.persistentMode",
    ):
        assert marker in source
    assert "Pages.PlaceholderPage" not in source


def test_settings_shortcut_editor_is_draft_only_with_conflict_and_cancel_feedback():
    source = _read("v2/app/qml/pages/SettingsPage.qml")
    for marker in (
        'id: "shortcuts"', 'modelData.id === "shortcuts" ? "settingsShortcuts"',
        'objectName: "shortcutOpenPaletteDraft"', 'objectName: "shortcutClosePaletteDraft"',
        'objectName: "validateShortcutDrafts"', 'objectName: "cancelShortcutDrafts"',
        'objectName: "shortcutDraftStatus"',
    ):
        assert marker in source
    assert "不会注册系统热键" in source
    assert "不会保存或更改当前快捷键" in source


def test_settings_module_statuses_follow_the_active_isolated_mode(qapp):
    for mode, device_expected, app_expected in (
        ("demo", "尚未接入设备监测", "尚未接入应用登记"),
        ("isolated_devicelab", "设备只读服务已接入", "当前会话尚未接入应用登记"),
        ("isolated_applab", "当前会话尚未接入设备监测", "当前合成应用登记实验已接入"),
    ):
        engine, _component, window = _settings_window(qapp, mode=mode)
        try:
            _find(window, "settingsSystemCategory").click()
            QCoreApplication.processEvents()
            assert device_expected in str(_find(window, "settingsDeviceStatus").property("statusText"))
            assert app_expected in str(_find(window, "settingsApplicationStatus").property("statusText"))
        finally:
            window.close()
            QCoreApplication.processEvents()
            engine.deleteLater()
            QCoreApplication.processEvents()


def test_settings_page_loads_in_two_programmatic_logic_sizes_and_shortcut_draft_stays_inert(qapp):
    for width, height in ((900, 650), (1366, 768)):
        engine, _component, window = _settings_window(qapp, width=width, height=height)
        try:
            assert window.width() == width
            assert window.height() == height
            _find(window, "settingsCategoryPanel")
            _find(window, "settingsContentScrollView")
            shortcuts = _find(window, "settingsShortcuts")
            shortcuts.click()
            QCoreApplication.processEvents()
            open_field = _find(window, "shortcutOpenPaletteDraft")
            close_field = _find(window, "shortcutClosePaletteDraft")
            open_field.setProperty("text", "Ctrl+K")
            close_field.setProperty("text", "ctrl + k")
            _find(window, "validateShortcutDrafts").click()
            QCoreApplication.processEvents()
            assert "冲突" in str(_find(window, "shortcutDraftStatus").property("text"))
            _find(window, "cancelShortcutDrafts").click()
            QCoreApplication.processEvents()
            assert str(open_field.property("text")) == "Ctrl+K"
            assert str(close_field.property("text")) == "Esc"
        finally:
            window.close()
            QCoreApplication.processEvents()
            engine.deleteLater()
            QCoreApplication.sendPostedEvents(None, 52)
            QCoreApplication.processEvents()


def test_settings_theme_density_and_restore_use_only_the_injected_v2_preference_root(qapp, tmp_path):
    from domain.settings_preferences import PreferenceStore, SettingsPreferenceService

    service = SettingsPreferenceService(PreferenceStore(root_dir=tmp_path))
    engine, _component, window = _settings_window(qapp, service)
    try:
        _find(window, "themeDarkButton").click()
        _find(window, "densityCompactButton").click()
        QCoreApplication.processEvents()
        assert service.theme == "dark"
        assert service.density == "compact"
        payload = json.loads((tmp_path / "preferences.json").read_text(encoding="utf-8"))
        assert payload == {"schema_version": 1, "theme": "dark", "density": "compact"}
        next_process = SettingsPreferenceService(PreferenceStore(root_dir=tmp_path))
        assert (next_process.theme, next_process.density) == ("dark", "compact")
        _find(window, "restoreSettingsButton").click()
        _find(window, "confirmRestoreSettings").click()
        QCoreApplication.processEvents()
        assert (service.theme, service.density) == ("light", "standard")
        assert json.loads((tmp_path / "preferences.json").read_text(encoding="utf-8")) == {
            "schema_version": 1, "theme": "light", "density": "standard"
        }
        next_process = SettingsPreferenceService(PreferenceStore(root_dir=tmp_path))
        assert (next_process.theme, next_process.density) == ("light", "standard")
    finally:
        window.close()
        QCoreApplication.processEvents()
        engine.deleteLater()
        QCoreApplication.sendPostedEvents(None, 52)
        QCoreApplication.processEvents()


def test_preference_errors_fall_back_and_failed_save_keeps_session_value_in_temp_root(tmp_path):
    from domain.settings_preferences import PreferenceStore, SettingsPreferenceService

    missing_root = tmp_path / "missing-v2-preferences"
    clean = SettingsPreferenceService(PreferenceStore(root_dir=missing_root))
    assert (clean.theme, clean.density, clean.statusCode) == ("light", "standard", "missing")
    assert not missing_root.exists()

    corrupt_root = tmp_path / "corrupt-v2-preferences"
    corrupt_root.mkdir()
    (corrupt_root / "preferences.json").write_bytes(b"\xff")
    corrupt = SettingsPreferenceService(PreferenceStore(root_dir=corrupt_root))
    assert (corrupt.theme, corrupt.density, corrupt.statusCode) == ("light", "standard", "corrupt")

    def fail_replace(_source, _destination):
        raise OSError("injected test-only replace failure")

    failed_root = tmp_path / "failed-v2-preferences"
    failed = SettingsPreferenceService(PreferenceStore(root_dir=failed_root, replace_func=fail_replace))
    assert failed.setTheme("dark") is False
    assert failed.theme == "dark"
    assert failed.statusCode == "save_failed"
    assert not (failed_root / "preferences.json").exists()


def test_app_loads_the_v2_preference_service_before_using_shared_theme_tokens():
    main = _read("v2/app/main.py")
    app = _read("v2/app/qml/App.qml")
    palette = _read("v2/app/qml/theme/Palette.qml")
    assert "from domain.settings_preferences import SettingsPreferenceService" in main
    assert 'setContextProperty("preferences", preferences)' in main
    assert "Theme.Palette.themeMode = preferences.theme" in app
    assert "Theme.Palette.densityMode = preferences.density" in app
    assert "readonly property bool compactDensity: densityMode === \"compact\"" in palette
