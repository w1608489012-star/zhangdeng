"""Launch with: pip install PySide6; python main.py. Isolated in-memory prototype."""
import sys
from pathlib import Path

from PySide6.QtCore import QObject, Property, Signal, Slot, QUrl
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtGui import QGuiApplication

from model import DemoState, fixture


class Bridge(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self._data = fixture()
        self.model = DemoState.from_fixture(self._data)
        self._page = "首页"

    @Property(str, notify=changed)
    def page(self): return self._page

    @Property(str, notify=changed)
    def status(self): return self.model.status

    @Property(str, notify=changed)
    def draft(self): return self.model.draft_name

    @Property(str, notify=changed)
    def saved(self): return self.model.saved_name

    @Property(bool, notify=changed)
    def dirty(self): return self.model.dirty

    @Property(str, notify=changed)
    def result(self): return self.model.result

    @Property(str, notify=changed)
    def theme(self): return self.model.theme

    @Property(str, notify=changed)
    def density(self): return self.model.density

    @Slot(str)
    def navigate(self, page):
        self._page = page; self.changed.emit()

    @Slot(str)
    def edit(self, name):
        self.model.edit(name); self.changed.emit()

    @Slot()
    def save(self):
        self.model.save(); self.changed.emit()

    @Slot()
    def previewWorkspace(self):
        self.model.preview_workspace(); self.changed.emit()

    @Slot(str)
    def searchFiles(self, query):
        self.model.search(self._data, query)
        self.changed.emit()

    @Slot()
    def previewRename(self):
        pairs = self.model.preview_rename(self._data["rename_prefix"], self._data)
        self.changed.emit()

    @Slot()
    def confirmRename(self):
        self.model.confirm_rename(); self.changed.emit()

    @Slot()
    def cancelDemo(self):
        self.model.cancel_demo(self._data); self.changed.emit()

    @Slot(str)
    def setTheme(self, value):
        if value in ("light", "dark"):
            self.model.set_theme(value)
            self.changed.emit()

    @Slot(str)
    def setDensity(self, value):
        if value in ("standard", "compact"):
            self.model.set_density(value)
            self.changed.emit()

    @Slot()
    def resetSettings(self):
        self.model.reset_settings(self._data); self.changed.emit()


def main():
    app = QGuiApplication(sys.argv)
    engine = QQmlApplicationEngine()
    bridge = Bridge()
    engine.rootContext().setContextProperty("demoBridge", bridge)
    engine.load(QUrl.fromLocalFile(str(Path(__file__).with_name("Main.qml"))))
    if not engine.rootObjects():
        raise SystemExit("QML could not load")
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
