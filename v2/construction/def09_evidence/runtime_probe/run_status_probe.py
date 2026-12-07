from __future__ import annotations
import os
import sys
sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
from pathlib import Path
from PySide6.QtCore import QObject, Property, Signal, Slot, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine

ROOT = Path(__file__).resolve().parents[4]
PROBE = Path(__file__).resolve().with_name("StatusProbe.qml")
PROFILE = sys.argv[1] if len(sys.argv) > 1 else "nominal"
if PROFILE not in {"nominal", "service_failures", "mixed_connectivity"}:
    raise SystemExit("invalid profile")

class ProbeBridge(QObject):
    changed = Signal()
    def __init__(self, **values):
        super().__init__()
        self.values = values
    def get(self, name, default):
        return self.values.get(name, default)
    def set(self, name, value):
        self.values[name] = value
        self.changed.emit()
    def get_property(self, name, default):
        return self.values.get(name, default)
    enabled = Property(bool, lambda s: bool(s.get("enabled", True)), lambda s,v: s.set("enabled", bool(v)), notify=changed)
    connected = Property(bool, lambda s: bool(s.get("connected", True)), notify=changed)
    catalogNotice = Property(str, lambda s: str(s.get_property("catalogNotice", "")),
                             lambda s,v: s.set("catalogNotice", str(v)), notify=changed)
    statusCode = Property(str, lambda s: str(s.get("statusCode", "loaded")),
                          lambda s,v: s.set("statusCode", str(v)), notify=changed)
    shortcutStatusCode = Property(str, lambda s: str(s.get("shortcutStatusCode", "loaded")),
                                  lambda s,v: s.set("shortcutStatusCode", str(v)), notify=changed)
    lifecycle = Property(str, lambda s: str(s.get("lifecycle", "idle")), lambda s,v: s.set("lifecycle", str(v)), notify=changed)
    state = Property(str, lambda s: str(s.get("state", "ready")),
                     lambda s,v: s.set("state", str(v)), notify=changed)
    unresolved = Property(bool, lambda s: bool(s.get("unresolved", False)),
                          lambda s,v: s.set("unresolved", bool(v)), notify=changed)
    managementUnresolved = Property(bool, lambda s: bool(s.get("managementUnresolved", False)),
                                    lambda s,v: s.set("managementUnresolved", bool(v)), notify=changed)
    stale = Property(bool, lambda s: bool(s.get("stale", False)),
                     lambda s,v: s.set("stale", bool(v)), notify=changed)
    executionUnresolved = Property(bool, lambda s: bool(s.get("executionUnresolved", False)), notify=changed)
    selectedSearchAuthorized = Property(bool, lambda s: bool(s.get("selectedSearchAuthorized", True)), lambda s,v: s.set("selectedSearchAuthorized", bool(v)), notify=changed)
    indexEnabled = Property(bool, lambda s: bool(s.get("indexEnabled", True)), notify=changed)
    indexStatus = Property("QVariantMap", lambda s: s.get("indexStatus", {"state":"ready", "bodyAuthorized":True}),
                           lambda s,v: s.set("indexStatus", dict(v)), notify=changed)
    lastError = Property(str, lambda s: str(s.get("lastError", "")), notify=changed)
    deviceHistoryEnabled = Property(bool, lambda s: bool(s.get("deviceHistoryEnabled", True)), notify=changed)
    deviceHistoryLoading = Property(bool, lambda s: bool(s.get("deviceHistoryLoading", False)), notify=changed)
    deviceHistoryDataFresh = Property(bool, lambda s: bool(s.get("deviceHistoryDataFresh", True)), notify=changed)
    deviceEnabled = Property(bool, lambda s: bool(s.get("deviceEnabled", True)), notify=changed)
    deviceState = Property(str, lambda s: str(s.get("deviceState", "idle")), notify=changed)
    sessionMode = Property(str, lambda s: str(s.get("sessionMode", "product")),
                           lambda s,v: s.set("sessionMode", str(v)), notify=changed)
    currentPage = Property(str, lambda s: str(s.get("currentPage", "all")), notify=changed)

class UnreportedBridge(QObject):
    """Connected object that does not publish the boolean capability contract."""
    changed = Signal()

class ProbeRecorder(QObject):
    def __init__(self):
        super().__init__()
        self.rows = []
    @Slot(str, str, str)
    def record(self, kind, key, value):
        self.rows.append((str(kind), str(key), str(value)))

failed = PROFILE == "service_failures"
disconnected = PROFILE == "mixed_connectivity"
services = {
    "shell": ProbeBridge(sessionMode="demo" if disconnected else "product", currentPage="all",
                         deviceEnabled=not disconnected, deviceState="failed" if failed else "idle",
                         deviceHistoryEnabled=not disconnected, deviceHistoryDataFresh=True),
    "workspaceCore": ProbeBridge(enabled=not disconnected),
    "commandNav": ProbeBridge(enabled=not disconnected),
    "planPreview": ProbeBridge(enabled=True, lifecycle="idle"),
    "workspaceExecution": ProbeBridge(), "workspaceUserApplication": ProbeBridge(enabled=not disconnected),
    "applicationDirectLaunch": ProbeBridge(), "workspaceHistory": ProbeBridge(),
    "fileSearch": ProbeBridge(enabled=not disconnected, selectedSearchAuthorized=(PROFILE != "nominal"),
                               lifecycle="failed" if failed else "idle"),
    "fileRenamePreview": ProbeBridge(enabled=False, lifecycle="disabled"),
    "fileTaskHistory": ProbeBridge(enabled=True),
    "deviceCore04": ProbeBridge(enabled=True, state="failed" if failed else "idle"),
    "deviceMonitor": ProbeBridge(), "appCatalog": ProbeBridge(), "appLaunchPreview": ProbeBridge(),
    "appExecution": ProbeBridge(), "windowSwitchLab": ProbeBridge(enabled=True),
    "personalKnowledge": ProbeBridge(enabled=not disconnected, state="ready",
        indexEnabled=False, indexStatus={"state":"not_authorized", "bodyAuthorized":False}),
    "clipboardReader": ProbeBridge(enabled=not disconnected), "skillCatalog": ProbeBridge(connected=True),
    "personalSkills": ProbeBridge(),
    "favoritesStore": ProbeBridge(statusCode="corrupt" if PROFILE == "nominal" else "missing"),
    "workspaceAssociations": ProbeBridge(),
    "automationRules": ProbeBridge(enabled=True, unresolved=(PROFILE == "nominal")),
    "workflowCenter": ProbeBridge(enabled=True),
    "scenarioInsight": ProbeBridge(enabled=True, lastError="read failed" if failed or PROFILE == "nominal" else ""),
    "preferences": ProbeBridge(statusCode="save_failed" if failed else "loaded",
                                shortcutStatusCode="corrupt" if PROFILE == "nominal" else "missing"),
}
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
app = QGuiApplication([])
engine = QQmlApplicationEngine()
engine.addImportPath(str(ROOT / "v2" / "app" / "qml"))
engine.rootContext().setContextProperty("def09ProbeProfile", PROFILE)
recorder = ProbeRecorder()
engine.rootContext().setContextProperty("def09ProbeRecorder", recorder)
for name, service in services.items():
    engine.rootContext().setContextProperty(name, service)
unknown_window_bridge = None
if PROFILE == "service_failures":
    unknown_window_bridge = UnreportedBridge()
    engine.rootContext().setContextProperty("windowSwitchLab", unknown_window_bridge)
errors = []
engine.warnings.connect(lambda warnings: errors.extend(w.toString() for w in warnings))
engine.load(QUrl.fromLocalFile(str(PROBE)))
if not engine.rootObjects():
    for item in errors: print("QML_WARNING", item)
    raise SystemExit("AllFeaturesPage runtime probe failed to load")
result = app.exec()
for item in errors: print("QML_WARNING", item)
for kind, key, value in recorder.rows:
    print("PROBE", kind, key, value)
outcome = next((row for row in reversed(recorder.rows) if row[0] == "RESULT"), None)
if result != 0 or outcome is None or not outcome[2].startswith("PASS"):
    raise SystemExit(1)
raise SystemExit(0)
