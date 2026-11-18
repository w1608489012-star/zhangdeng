"""Settings UI state and interaction checks; offscreen checks are not GUI UAT."""

import os
import tempfile
from pathlib import Path
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, Property, QCoreApplication, Signal, QEvent, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtTest import QTest

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))
if str(REPOSITORY_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

from shell_bridge import ShellBridge  # noqa: E402
from domain.settings_preferences import PreferenceStore, SettingsPreferenceService  # noqa: E402


class EnabledState(QObject):
    changed = Signal()

    def __init__(self, enabled=False):
        super().__init__()
        self._enabled = enabled

    @Property(bool, notify=changed)
    def enabled(self):
        return self._enabled

    def set_enabled(self, enabled):
        if self._enabled != enabled:
            self._enabled = enabled
            self.changed.emit()


class SettingsUiQmlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        QQuickStyle.setStyle("Basic")
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def setUp(self):
        self.preference_temp = tempfile.TemporaryDirectory()
        self.preference_root = Path(self.preference_temp.name) / "preferences"
        self.preferences = SettingsPreferenceService(
            PreferenceStore(root_dir=self.preference_root)
        )
        self.engine = QQmlApplicationEngine()
        self.shell = ShellBridge()
        self.workspace = EnabledState()
        self.plan = EnabledState()
        self.files = EnabledState()
        self.history = EnabledState()
        self.rename = EnabledState()
        self.file_history = EnabledState()
        self.qml_warnings = []
        context = self.engine.rootContext()
        context.setContextProperty("preferences", self.preferences)
        context.setContextProperty("shell", self.shell)
        context.setContextProperty("workspaceCore", self.workspace)
        context.setContextProperty("planPreview", self.plan)
        context.setContextProperty("fileSearch", self.files)
        context.setContextProperty("workspaceHistory", self.history)
        context.setContextProperty("fileRenamePreview", self.rename)
        context.setContextProperty("fileTaskHistory", self.file_history)
        self.engine.warnings.connect(
            lambda errors: self.qml_warnings.extend(str(error) for error in errors)
        )
        self.engine.load(QUrl.fromLocalFile(str(APP_ROOT / "tests" / "settings_test_host.qml")))
        self.assertTrue(self.engine.rootObjects(), "settings test host failed to load")
        self.window = self.engine.rootObjects()[0]
        self.window.show()
        QCoreApplication.processEvents()
        QTest.qWait(30)


    def tearDown(self):
        self.window.close()
        QCoreApplication.processEvents()
        self.engine.clearComponentCache()
        self.engine.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        QCoreApplication.processEvents()
        self.preference_temp.cleanup()

    def find(self, name):
        item = self.window.findChild(QObject, name)
        if item is None:
            stack = [self.window.contentItem()]
            while stack and item is None:
                candidate = stack.pop()
                if candidate.objectName() == name:
                    item = candidate
                    break
                stack.extend(candidate.childItems())
        return item

    def test_theme_and_density_reload_from_disk_for_a_new_service(self):
        self.find("themeDarkButton").click()
        self.find("densityCompactButton").click()
        QCoreApplication.processEvents()
        reloaded = SettingsPreferenceService(PreferenceStore(root_dir=self.preference_root))
        self.assertEqual((reloaded.theme, reloaded.density), ("dark", "compact"))
        self.assertEqual(reloaded.statusCode, "loaded")

    def test_settings_page_has_categories_actual_values_and_full_risk_notice(self):
        self.assertEqual(self.find("settingsPage").property("categoryCount"), 6)
        self.assertIsNotNone(self.find("settingsAppearanceCategory"))
        self.assertIsNotNone(self.find("themeDarkButton"))
        self.assertIsNotNone(self.find("densityCompactButton"))
        self.find("settingsFilesCategory").click()
        QCoreApplication.processEvents()
        self.assertEqual(self.find("settingsPage").property("selectedCategory"), "files")
        notice = self.find("settingsSafetyNotice")
        self.assertIsNotNone(notice)
        notice_text = notice.property("text")
        self.assertIn("下次启动", notice_text)
        self.assertIn("偏好文件", notice_text)
        self.assertIn("Windows", notice_text)
        self.assertIn("数据库", notice_text)
        self.assertIn("授权", notice_text)
        self.assertIn("不会触发", notice_text)
        self.assertEqual(self.qml_warnings, [])

    def test_mode_and_bridge_statuses_are_truthful_and_reactive(self):
        self.assertIsNotNone(self.find("settingsWorkspaceStatus"))
        self.assertIsNotNone(self.find("settingsPlanStatus"))
        self.assertIsNotNone(self.find("settingsFileStatus"))
        self.assertIn("演示", self.find("settingsModeStatus").property("text"))
        self.assertIn("尚未接入", self.find("settingsFileStatus").property("statusText"))

        self.shell._session_mode = "isolated_filelab"
        self.shell.changed.emit()
        self.find("settingsFilesCategory").click()
        QCoreApplication.processEvents()
        self.files.set_enabled(True)
        QCoreApplication.processEvents()
        self.assertIn("临时文件实验可用", self.find("settingsFileStatus").property("statusText"))
        self.files.set_enabled(False)
        QCoreApplication.processEvents()
        self.assertIn("未接入", self.find("settingsFileStatus").property("statusText"))

        self.shell._session_mode = "isolated_planlab"
        self.shell.changed.emit()
        self.find("settingsWorkspaceCategory").click()
        self.plan.set_enabled(True)
        QCoreApplication.processEvents()
        self.assertIn("启动前计划实验可用", self.find("settingsPlanStatus").property("statusText"))
        self.shell._session_mode = "isolated_workspace"
        self.shell.changed.emit()
        self.workspace.set_enabled(True)
        QCoreApplication.processEvents()
        self.assertIn("当前隔离会话可用", self.find("settingsWorkspaceStatus").property("statusText"))

    def test_theme_and_density_change_shared_window_and_layout(self):
        self.assertIsNotNone(self.find("themeDarkButton"))
        self.assertIsNotNone(self.find("densityCompactButton"))
        window_color_before = self.window.property("color")
        sidebar_item_before = self.find("settingsTestSidebar").property("navigationItemHeight")
        topbar_before = self.find("topBar").property("height")

        self.find("themeDarkButton").click()
        QCoreApplication.processEvents()
        self.assertNotEqual(self.window.property("color"), window_color_before)
        self.assertEqual(self.find("settingsThemeValue").property("text"), "深色")
        self.assertIn("深色", self.find("settingsThemeRow").property("statusText"))

        self.find("densityCompactButton").click()
        QCoreApplication.processEvents()
        QTest.qWait(30)
        self.assertEqual(self.find("settingsPage").property("currentDensity"), "compact")
        self.assertIn("紧凑", self.find("settingsDensityRow").property("statusText"))
        self.assertLess(
            self.find("settingsTestSidebar").property("navigationItemHeight"),
            sidebar_item_before,
        )
        self.assertLess(self.find("topBar").property("height"), topbar_before)
        self.assertEqual(self.find("settingsDensityValue").property("text"), "紧凑")

    def test_failed_disk_save_keeps_visible_change_and_reports_next_launch_risk(self):
        def fail_replace(_source, _destination):
            raise OSError("simulated preference save failure")

        self.preferences.store = PreferenceStore(
            root_dir=self.preference_root, replace_func=fail_replace
        )
        self.find("themeDarkButton").click()
        QCoreApplication.processEvents()
        self.assertEqual(self.find("settingsPage").property("currentTheme"), "dark")
        self.assertEqual(self.preferences.statusCode, "save_failed")
        self.assertIn(
            "本次已生效，未能保存到下次启动",
            self.find("settingsPreferenceFeedback").property("text"),
        )
        self.assertIn(
            "本次已生效，未能保存到下次启动",
            self.find("settingsPreferenceNextLaunch").property("statusText"),
        )
        self.find("restoreSettingsButton").click()
        self.find("confirmRestoreSettings").click()
        QCoreApplication.processEvents()
        self.assertEqual(
            (self.preferences.theme, self.preferences.density),
            ("light", "standard"),
        )
        self.assertEqual(self.preferences.statusCode, "save_failed")
        self.assertIn(
            "本次已生效，未能保存到下次启动",
            self.find("settingsPreferenceFeedback").property("text"),
        )
        self.assertNotIn(
            "已保存",
            self.find("settingsPreferenceFeedback").property("text"),
        )

    def test_restore_default_is_confirmed_and_limited_to_session_preferences(self):
        self.assertIsNotNone(self.find("restoreSettingsButton"))
        self.find("themeDarkButton").click()
        self.find("densityCompactButton").click()
        self.find("restoreSettingsButton").click()
        dialog = self.find("restoreSettingsDialog")
        self.assertIsNotNone(dialog)
        self.assertTrue(dialog.property("visible"))
        scope = self.find("restoreSettingsScope")
        self.assertIn("确认后将主题", scope.property("text"))
        self.assertIn("工作空间", scope.property("text"))
        self.assertIn("任务", scope.property("text"))
        self.assertIn("授权", scope.property("text"))
        self.assertIn("下次启动", scope.property("text"))

        self.find("cancelRestoreSettings").click()
        self.assertEqual(self.find("settingsThemeValue").property("text"), "深色")
        self.assertEqual(self.find("settingsDensityValue").property("text"), "紧凑")
        self.find("restoreSettingsButton").click()
        self.find("confirmRestoreSettings").click()
        QCoreApplication.processEvents()
        self.assertEqual(self.find("settingsThemeValue").property("text"), "浅色")
        self.assertEqual(self.find("settingsDensityValue").property("text"), "标准")
        self.assertFalse(self.find("restoreSettingsDialog").property("visible"))
        reloaded = SettingsPreferenceService(PreferenceStore(root_dir=self.preference_root))
        self.assertEqual((reloaded.theme, reloaded.density), ("light", "standard"))


if __name__ == "__main__":
    unittest.main()



