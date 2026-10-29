from __future__ import annotations

import os
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtCore import QObject, QTimer, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuick import QQuickItem
    from super_brain.qt_app import (QtReadOnlyStatusModel, install_qt_legacy_close_handler, run_qt_app)
except ImportError:  # Qt remains an optional extra for the legacy Tk application.
    QObject = QTimer = QUrl = QGuiApplication = QQmlApplicationEngine = QQuickItem = None
    QtReadOnlyStatusModel = None
    run_qt_app = None
    install_qt_legacy_close_handler = None


ROOT = Path(__file__).resolve().parents[1]


@unittest.skipIf(QGuiApplication is None, "install the optional PySide6 Qt extra")
class QtReadOnlyUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.qt_app = QGuiApplication.instance() or QGuiApplication([])

    def setUp(self) -> None:
        self.root = Mock()
        self.root.tk = Mock()
        self.desktop = Mock()
        self.desktop.ui_preferences = SimpleNamespace(theme="light")
        self.desktop._closing = False
        self.desktop._refresh_control_status.return_value = SimpleNamespace(
            ai="关闭（默认）",
            proactive="已暂停",
            do_not_disturb="开启",
            approvals="2 项待确认",
            monitoring="已暂停",
            diagnosis="数据不完整，当前不可判定",
            sample_freshness="最近采样 3 秒前",
            cpu="18.2%",
            frequency="1.42 GHz",
            memory="42.0%",
            power="已插电",
            captured_at="2026-10-29 09:00:00",
        )
        self.controller = QtReadOnlyStatusModel(self.root, self.desktop)

    def test_controller_exposes_only_readonly_status_and_window_navigation(self) -> None:
        self.assertTrue(self.controller.readOnly)
        self.assertFalse(hasattr(self.controller, "authorize"))
        self.assertFalse(hasattr(self.controller, "executeTask"))
        self.assertFalse(hasattr(self.controller, "moveFile"))
        self.controller.refresh()
        self.desktop._refresh_control_status.assert_called_once_with()
        self.assertEqual(self.controller.cpu, "18.2%")
        self.assertEqual(self.controller.approvals, "2 项待确认")

    def test_status_values_are_bounded_and_invalid_data_becomes_unknown(self) -> None:
        long_status = "状态 " + "x" * 500
        self.desktop._refresh_control_status.return_value.cpu = long_status
        self.desktop._refresh_control_status.return_value.power = None
        self.controller.refresh()
        self.assertLessEqual(len(self.controller.cpu), 160)
        self.assertEqual(self.controller.power, "未知")

    def test_known_navigation_and_existing_tk_fallback(self) -> None:
        self.controller.selectPage("device")
        self.assertEqual(self.controller.currentPage, "device")
        self.assertEqual(self.controller.currentPageIndex, 1)
        self.controller.selectPage("file-operation")
        self.assertEqual(self.controller.currentPage, "device")
        self.controller.showLegacy()
        self.root.deiconify.assert_called_once_with()
        self.root.lift.assert_called_once_with()
        self.root.focus_force.assert_called_once_with()

    def test_qml_loads_and_context_rail_collapses_at_narrow_width(self) -> None:
        engine = QQmlApplicationEngine()
        engine.rootContext().setContextProperty("controller", self.controller)
        engine.load(QUrl.fromLocalFile(str(ROOT / "src" / "super_brain" / "qml" / "Main.qml")))
        self.assertTrue(engine.rootObjects(), "Main.qml did not create a QML root")
        window = engine.rootObjects()[0]
        window.show()
        self.qt_app.processEvents()
        rail = window.findChild(QQuickItem, "contextRail")
        page_stack = window.findChild(QObject, "pageStack")
        metric_grid = window.findChild(QQuickItem, "overviewMetricGrid")
        legacy_button = window.findChild(QObject, "openLegacyButton")
        self.assertIsNotNone(rail)
        self.assertIsNotNone(page_stack)
        self.assertIsNotNone(metric_grid)
        self.assertIsNotNone(legacy_button)
        self.assertEqual(legacy_button.property("text"), "打开旧版工作台")
        self.assertGreater(float(metric_grid.width()), 700)
        for width, rail_visible, compact in ((1440, True, False), (1319, False, False), (1119, False, True), (960, False, True)):
            with self.subTest(width=width):
                window.setWidth(width)
                self.qt_app.processEvents()
                self.assertEqual(bool(rail.property("visible")), rail_visible)
                self.assertEqual(bool(window.property("compactNav")), compact)
        self.controller.selectPage("safety")
        self.qt_app.processEvents()
        self.assertEqual(int(page_stack.property("currentIndex")), 2)
        window.close()
        engine.deleteLater()

    def test_button_content_displays_labels_at_wide_and_compact_widths(self) -> None:
        """Inspect the rendered Button.contentItem Text, not only Button.text."""
        engine = QQmlApplicationEngine()
        engine.rootContext().setContextProperty("controller", self.controller)
        engine.load(QUrl.fromLocalFile(str(ROOT / "src" / "super_brain" / "qml" / "Main.qml")))
        self.assertTrue(engine.rootObjects())
        window = engine.rootObjects()[0]
        window.show()
        self.qt_app.processEvents()

        def visual_items(item):
            """Repeater delegates are visual children; do not rely on QObject names."""
            yield item
            for child in item.childItems():
                yield from visual_items(child)

        def assert_visible_button_label(expected: str) -> None:
            candidates = [
                item for item in visual_items(window.contentItem())
                if item.property("text") == expected
                and item.property("contentItem") is not None
                and bool(item.property("visible"))
            ]
            self.assertTrue(candidates, f"No visible button with text {expected!r}")
            for button in candidates:
                content_item = button.property("contentItem")
                self.assertEqual(content_item.property("text"), expected)
                self.assertTrue(bool(content_item.property("visible")))
                self.assertGreater(float(content_item.property("width")), 0.0)
                self.assertGreater(float(content_item.property("height")), 0.0)

        for label in (
            "⌂   总览",
            "◉   设备状态",
            "◇   AI 与授权",
            "⋯   关于与回退",
            "打开旧版工作台",
            "刷新",
        ):
            assert_visible_button_label(label)

        self.controller.selectPage("about")
        self.qt_app.processEvents()
        assert_visible_button_label("打开旧版 Tk 工作台")

        window.setWidth(960)
        self.qt_app.processEvents()
        for label in ("⌂", "◉", "◇", "⋯", "Tk", "刷新"):
            assert_visible_button_label(label)

        window.close()
        engine.deleteLater()

    def test_manual_refresh_shows_a_result_but_never_requests_a_new_sample(self) -> None:
        self.desktop._refresh_control_status.return_value.captured_at = "尚无有效采样"
        self.controller.manualRefresh()
        self.desktop._refresh_control_status.assert_called_once_with()
        self.assertIn("第 1 次刷新", self.controller.refreshFeedback)
        self.assertIn("监测已暂停，暂无有效采样", self.controller.refreshFeedback)
        self.assertIn("没有启动新采样", self.controller.refreshFeedback)
        self.controller.manualRefresh()
        self.assertIn("第 2 次刷新", self.controller.refreshFeedback)
        self.desktop._refresh_control_status.side_effect = OSError("unavailable")
        self.controller.manualRefresh()
        self.assertIn("读取失败", self.controller.refreshFeedback)
        self.assertIn("第 3 次刷新", self.controller.refreshFeedback)

    def test_qml_displays_manual_refresh_feedback(self) -> None:
        engine = QQmlApplicationEngine()
        engine.rootContext().setContextProperty("controller", self.controller)
        engine.load(QUrl.fromLocalFile(str(ROOT / "src" / "super_brain" / "qml" / "Main.qml")))
        self.assertTrue(engine.rootObjects())
        window = engine.rootObjects()[0]
        window.show()
        self.qt_app.processEvents()
        label = window.findChild(QObject, "refreshFeedbackText")
        self.assertIsNotNone(label)
        self.assertFalse(bool(label.property("visible")))
        self.controller.manualRefresh()
        self.qt_app.processEvents()
        self.assertTrue(bool(label.property("visible")))
        self.assertEqual(label.property("text"), self.controller.refreshFeedback)
        self.controller.manualRefresh()
        self.qt_app.processEvents()
        self.assertIn("第 2 次刷新", label.property("text"))
        window.close()
        engine.deleteLater()

    def test_closing_embedded_tk_returns_to_qt_without_global_shutdown(self) -> None:
        root = Mock()
        desktop = Mock()
        desktop._closing = False
        qt_window = Mock()
        install_qt_legacy_close_handler(root, desktop, qt_window)
        self.assertEqual(root.protocol.call_args.args[0], "WM_DELETE_WINDOW")
        close_tk = root.protocol.call_args.args[1]
        close_tk()
        root.withdraw.assert_called_once_with()
        desktop.close.assert_not_called()
        qt_window.show.assert_called_once_with()
        qt_window.raise_.assert_called_once_with()
        qt_window.requestActivate.assert_called_once_with()
        desktop._closing = True
        close_tk()
        root.withdraw.assert_called_once_with()

    def test_qt_exit_uses_the_existing_tk_shutdown_lifecycle(self) -> None:
        desktop = Mock()
        desktop.ui_preferences = SimpleNamespace(theme="light")
        desktop._closing = False
        desktop.close.side_effect = lambda: setattr(desktop, "_closing", True)
        desktop._refresh_control_status.return_value = SimpleNamespace(
            ai="关闭（默认）", proactive="已暂停", do_not_disturb="开启",
            approvals="无待确认操作", monitoring="已暂停", diagnosis="未知",
            sample_freshness="尚无有效采样", cpu="数据不可用",
            frequency="数据不可用", memory="数据不可用", power="未知",
            captured_at="尚无有效采样",
        )

        class TkEventPump:
            updates = 0
            protocols = None

            def protocol(self, name, callback) -> None:
                if self.protocols is None:
                    self.protocols = {}
                self.protocols[name] = callback

            def update(self) -> None:
                self.updates += 1

            def winfo_exists(self) -> bool:
                return not desktop._closing

        tk_root = TkEventPump()

        def close_qt_window() -> None:
            for window in self.qt_app.allWindows():
                if window.objectName() == "qtMainWindow":
                    window.close()
                    return
            self.fail("Qt main window was not created")

        QTimer.singleShot(80, close_qt_window)
        result = run_qt_app(tk_root, desktop)
        self.assertEqual(result, 0)
        desktop.close.assert_called_once_with()
        self.assertGreater(tk_root.updates, 0)
        self.assertIn("WM_DELETE_WINDOW", tk_root.protocols)


if __name__ == "__main__":
    unittest.main()
