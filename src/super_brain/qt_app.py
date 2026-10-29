"""Qt Quick read-only desktop shell backed by the existing Tk application."""

from __future__ import annotations

import sys
import tkinter as tk
from pathlib import Path

from PySide6.QtCore import QObject, Property, QTimer, Signal, Slot, QUrl
from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine


_PAGES = (
    ("overview", "总览"),
    ("device", "设备状态"),
    ("safety", "AI 与授权"),
    ("about", "关于与回退"),
)
_PAGE_INDEX = {page_id: index for index, (page_id, _title) in enumerate(_PAGES)}


class QtReadOnlyStatusModel(QObject):
    """Expose only bounded status strings and safe window/navigation actions."""

    statusChanged = Signal()
    pageChanged = Signal()

    def __init__(self, tk_root: tk.Tk, desktop_app) -> None:
        super().__init__()
        self._tk_root = tk_root
        self._desktop_app = desktop_app
        self._current_page = "overview"
        self._status = {
            "ai": "未知",
            "proactive": "未知",
            "do_not_disturb": "未知",
            "approvals": "待确认数量未知",
            "monitoring": "未知",
            "diagnosis": "未知",
            "sample_freshness": "未知",
            "cpu": "数据不可用",
            "frequency": "数据不可用",
            "memory": "数据不可用",
            "power": "未知",
            "captured_at": "尚无有效采样",
        }

    @staticmethod
    def _safe_text(value: object, fallback: str) -> str:
        if not isinstance(value, str) or not value.strip():
            return fallback
        return " ".join(value.split())[:160]

    def refresh(self) -> None:
        """Read the existing field-level UI projection; this method never writes."""
        try:
            snapshot = self._desktop_app._refresh_control_status()
        except (AttributeError, OSError, RuntimeError, tk.TclError):
            snapshot = None
        if snapshot is None:
            values = {}
        else:
            values = {
                "ai": snapshot.ai,
                "proactive": snapshot.proactive,
                "do_not_disturb": snapshot.do_not_disturb,
                "approvals": snapshot.approvals,
                "monitoring": snapshot.monitoring,
                "diagnosis": snapshot.diagnosis,
                "sample_freshness": snapshot.sample_freshness,
                "cpu": snapshot.cpu,
                "frequency": snapshot.frequency,
                "memory": snapshot.memory,
                "power": snapshot.power,
                "captured_at": snapshot.captured_at,
            }
        fallbacks = {
            "ai": "未知",
            "proactive": "未知",
            "do_not_disturb": "未知",
            "approvals": "待确认数量未知",
            "monitoring": "未知",
            "diagnosis": "未知",
            "sample_freshness": "未知",
            "cpu": "数据不可用",
            "frequency": "数据不可用",
            "memory": "数据不可用",
            "power": "未知",
            "captured_at": "尚无有效采样",
        }
        self._status = {
            key: self._safe_text(values.get(key), fallback)
            for key, fallback in fallbacks.items()
        }
        self.statusChanged.emit()

    @Property(bool, constant=True)
    def readOnly(self) -> bool:
        return True

    @Property(str, notify=pageChanged)
    def currentPage(self) -> str:
        return self._current_page

    @Property(int, notify=pageChanged)
    def currentPageIndex(self) -> int:
        return _PAGE_INDEX[self._current_page]

    @Property(str, notify=pageChanged)
    def currentPageTitle(self) -> str:
        return _PAGES[_PAGE_INDEX[self._current_page]][1]

    @Property(str, notify=statusChanged)
    def theme(self) -> str:
        preferences = getattr(self._desktop_app, "ui_preferences", None)
        return "dark" if getattr(preferences, "theme", None) == "dark" else "light"

    @Property(str, notify=statusChanged)
    def ai(self) -> str:
        return self._status["ai"]

    @Property(str, notify=statusChanged)
    def proactive(self) -> str:
        return self._status["proactive"]

    @Property(str, notify=statusChanged)
    def doNotDisturb(self) -> str:
        return self._status["do_not_disturb"]

    @Property(str, notify=statusChanged)
    def approvals(self) -> str:
        return self._status["approvals"]

    @Property(str, notify=statusChanged)
    def monitoring(self) -> str:
        return self._status["monitoring"]

    @Property(str, notify=statusChanged)
    def diagnosis(self) -> str:
        return self._status["diagnosis"]

    @Property(str, notify=statusChanged)
    def sampleFreshness(self) -> str:
        return self._status["sample_freshness"]

    @Property(str, notify=statusChanged)
    def cpu(self) -> str:
        return self._status["cpu"]

    @Property(str, notify=statusChanged)
    def frequency(self) -> str:
        return self._status["frequency"]

    @Property(str, notify=statusChanged)
    def memory(self) -> str:
        return self._status["memory"]

    @Property(str, notify=statusChanged)
    def power(self) -> str:
        return self._status["power"]

    @Property(str, notify=statusChanged)
    def capturedAt(self) -> str:
        return self._status["captured_at"]

    @Slot(str)
    def selectPage(self, page_id: str) -> None:
        if page_id not in _PAGE_INDEX or page_id == self._current_page:
            return
        self._current_page = page_id
        self.pageChanged.emit()

    @Slot()
    def showLegacy(self) -> None:
        """Reveal the existing Tk workbench; its original approvals remain in force."""
        try:
            self._tk_root.deiconify()
            self._tk_root.lift()
            self._tk_root.focus_force()
        except tk.TclError:
            return

    @Slot()
    def shutdown(self) -> None:
        """Use the existing application shutdown and pending-task cancellation path."""
        if not getattr(self._desktop_app, "_closing", False):
            self._desktop_app.close()


def run_qt_app(tk_root: tk.Tk, desktop_app) -> int:
    """Run Qt Quick while pumping the existing Tk-owned application lifecycle."""
    qt_app = QGuiApplication.instance() or QGuiApplication([sys.argv[0]])
    qt_app.setApplicationName("掌灯 · 本机工作台")
    qt_app.setQuitOnLastWindowClosed(False)
    font = qt_app.font()
    font.setFamilies(["Segoe UI Variable", "Microsoft YaHei UI", "Microsoft JhengHei UI", "Segoe UI"])
    qt_app.setFont(font)

    engine = QQmlApplicationEngine()
    controller = QtReadOnlyStatusModel(tk_root, desktop_app)
    engine.rootContext().setContextProperty("controller", controller)
    qml_path = Path(__file__).resolve().parent / "qml" / "Main.qml"
    engine.load(QUrl.fromLocalFile(str(qml_path)))

    pump_timer = QTimer()
    pump_timer.setInterval(16)
    status_timer = QTimer()
    status_timer.setInterval(1000)

    def finish_qt_loop() -> None:
        status_timer.stop()
        pump_timer.stop()
        qt_app.exit(0)

    def pump_tk_events() -> None:
        try:
            tk_root.update()
            if not tk_root.winfo_exists():
                finish_qt_loop()
        except tk.TclError:
            finish_qt_loop()

    pump_timer.timeout.connect(pump_tk_events)
    pump_timer.start()

    if not engine.rootObjects():
        controller.shutdown()
        run_event_loop = qt_app.exec
        return run_event_loop()

    status_timer.timeout.connect(controller.refresh)
    status_timer.start()
    controller.refresh()
    # Keep the Qt event-loop call explicit without invoking any application code dynamically.
    run_event_loop = qt_app.exec
    return run_event_loop()
