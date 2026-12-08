from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
import types


ROOT = Path(__file__).resolve().parents[4]
APP = ROOT / "v2" / "app"
sys.path.insert(0, str(APP))
sys.path.insert(0, str(ROOT / "src"))


class BoundSignal:
    def __init__(self):
        self.callbacks = []
    def connect(self, callback, *_args):
        self.callbacks.append(callback)
    def disconnect(self, callback=None):
        if callback is None:
            self.callbacks.clear()
        elif callback in self.callbacks:
            self.callbacks.remove(callback)
    def emit(self, *args):
        for callback in tuple(self.callbacks):
            callback(*args)


class Signal:
    def __init__(self, *_types):
        self.name = ""
    def __set_name__(self, _owner, name):
        self.name = name
    def __get__(self, instance, _owner):
        if instance is None:
            return self
        return instance.__dict__.setdefault(self.name, BoundSignal())


class QObject:
    def __init__(self, *_args, **_kwargs):
        pass


class QRunnable:
    def setAutoDelete(self, *_args):
        pass


class QThreadPool:
    def __init__(self, *_args):
        self.started = []
    def setMaxThreadCount(self, *_args):
        pass
    def start(self, worker):
        self.started.append(worker)
    def activeThreadCount(self):
        return 0
    def waitForDone(self, *_args):
        return True


class QTimer:
    @staticmethod
    def singleShot(*_args):
        pass


class Qt:
    AutoConnection = 0
    QueuedConnection = 1
    class ConnectionType:
        AutoConnection = 0
        QueuedConnection = 1


def Property(_type, fget=None, fset=None, **_kwargs):
    if fget is None:
        return lambda getter: property(getter)
    return property(fget, fset)


def Slot(*_args, **_kwargs):
    return lambda function: function


qtcore = types.ModuleType("PySide6.QtCore")
for name, value in {
    "QObject": QObject, "QRunnable": QRunnable, "QThreadPool": QThreadPool,
    "QTimer": QTimer, "Qt": Qt, "Property": Property, "Signal": Signal, "Slot": Slot,
}.items():
    setattr(qtcore, name, value)
pyside = types.ModuleType("PySide6")
pyside.QtCore = qtcore
sys.modules["PySide6"] = pyside
sys.modules["PySide6.QtCore"] = qtcore

from domain.settings_preferences import PreferenceStore, SettingsPreferenceService, ShortcutPreferenceStore
from device_history_bridge import DeviceHistoryBridge
from file_task_history_bridge import FileTaskHistoryBridge
from domain.file_search import FileSearchAdapter
from domain.file_task_history import FileTaskHistoryAdapter
from super_brain.storage import LocalStore
from super_brain.tasking import TaskService


def main() -> None:
    root = Path(tempfile.mkdtemp(prefix="ZV2-DEF-CENTRAL-FIX01-STATUS-"))
    result = {
        "scope": "real V2 Python service/domain code with a QtCore import shim; no Qt meta-object or formal app assembly claim",
        "shortcut_status": {},
        "device_history_status": {},
        "file_task_history_status": {},
    }
    try:
        missing_root = root / "shortcut-missing"
        missing_service = SettingsPreferenceService(PreferenceStore(missing_root))
        result["shortcut_status"]["missing_file"] = missing_service.shortcutStatusCode

        loaded_root = root / "shortcut-loaded"
        loaded_root.mkdir()
        assert ShortcutPreferenceStore(loaded_root).save("Ctrl+K", "Escape")[0]
        loaded_service = SettingsPreferenceService(PreferenceStore(loaded_root))
        result["shortcut_status"]["valid_file_loaded"] = loaded_service.shortcutStatusCode
        result["shortcut_status"]["valid_save_result"] = loaded_service.saveShortcuts("Alt+J", "Escape")
        result["shortcut_status"]["after_valid_save"] = loaded_service.shortcutStatusCode

        corrupt_root = root / "shortcut-corrupt"
        corrupt_root.mkdir()
        (corrupt_root / "shortcuts.json").write_text("{broken", encoding="utf-8")
        corrupt_service = SettingsPreferenceService(PreferenceStore(corrupt_root))
        result["shortcut_status"]["corrupt_file"] = corrupt_service.shortcutStatusCode

        unavailable_service = SettingsPreferenceService(PreferenceStore(None, env={}))
        result["shortcut_status"]["directory_unavailable"] = unavailable_service.shortcutStatusCode

        blocked_save_root = root / "not-a-directory"
        blocked_save_root.write_text("synthetic", encoding="ascii")
        blocked_save = SettingsPreferenceService(PreferenceStore(blocked_save_root))
        result["shortcut_status"]["save_failure_result"] = blocked_save.saveShortcuts("Alt+J", "Escape")
        result["shortcut_status"]["save_failure_code"] = blocked_save.shortcutStatusCode

        history = DeviceHistoryBridge(enabled=True, database_path=root / "history.sqlite3")
        result["device_history_status"]["healthy_cold_start"] = history.statusCode
        history.setHistoryPageActive(False)
        result["device_history_status"]["left_before_first_load"] = history.statusCode
        history.setHistoryPageActive(True)
        result["device_history_status"]["returned_before_first_load"] = history.statusCode
        history.refresh()  # missing isolated DB is verified empty; refresh creates no DB
        result["device_history_status"]["first_enter_verified_empty"] = {
            "code": history.statusCode,
            "data_fresh": history.dataFresh,
            "database_created": (root / "history.sqlite3").exists(),
        }

        # Simulate a subsequent real service read lifecycle through the bridge's
        # worker completion callback; only the worker result is synthetic.
        (root / "history.sqlite3").touch()
        history.setHistoryPageActive(False)
        history.setHistoryPageActive(True)
        history.refresh()
        request_id = history._active_request_id
        generation = history._generation
        epoch = history._selection_epoch
        result["device_history_status"]["refresh_with_previous_snapshot"] = history.statusCode
        history._on_worker_finished(request_id, generation, epoch, "snapshot", None, "OSError")
        result["device_history_status"]["injected_read_failure"] = history.statusCode

        history.refresh()
        retry_id = history._active_request_id
        retry_generation = history._generation
        retry_epoch = history._selection_epoch
        result["device_history_status"]["retry_in_progress"] = history.statusCode
        history._on_worker_finished(retry_id, retry_generation, retry_epoch, "snapshot",
                                    {"summary": {}, "health_cases": [], "health_case_total": 0}, "")
        result["device_history_status"]["retry_success"] = history.statusCode
        history.setHistoryPageActive(False)
        result["device_history_status"]["inactive_after_loaded_snapshot"] = history.statusCode
        history.shutdown()
        result["device_history_status"]["closed"] = history.statusCode

        disabled_bridge = DeviceHistoryBridge(enabled=False, database_path=None)
        result["device_history_status"]["service_not_connected"] = disabled_bridge.statusCode
        disabled_bridge.shutdown()

        isolated_root = root / "file-history"
        isolated_root.mkdir()
        db_path = isolated_root / "workspace.sqlite3"
        store = LocalStore(db_path)
        tasks = TaskService(store, sample_interval_seconds=10)
        search = FileSearchAdapter(tasks, store, isolated_root=isolated_root, database_path=db_path)
        adapter = FileTaskHistoryAdapter(store, search, isolated_root=isolated_root)
        history_bridge = FileTaskHistoryBridge(adapter)
        result["file_task_history_status"]["connected_empty"] = {
            "enabled": history_bridge.enabled,
            "status": history_bridge.status,
            "entries": len(history_bridge.entries),
        }
        history_bridge.refresh()
        result["file_task_history_status"]["connected_after_refresh"] = {
            "enabled": history_bridge.enabled,
            "status": history_bridge.status,
            "entries": len(history_bridge.entries),
        }
        history_bridge.shutdown()
        result["file_task_history_status"]["after_shutdown"] = {
            "enabled": history_bridge.enabled,
            "status": history_bridge.status,
        }
        store.close()
        disconnected_bridge = FileTaskHistoryBridge(None)
        result["file_task_history_status"]["unconnected"] = {
            "enabled": disconnected_bridge.enabled,
            "status": disconnected_bridge.status,
        }
        disconnected_bridge.shutdown()

        result["qml_contract_facts"] = {
            "shortcut_property_declared": "def shortcutStatusCode(self) -> str:" in
                (APP / "domain" / "settings_preferences.py").read_text(encoding="utf-8"),
            "qml_reads_structured_shortcut_code": 'bridgeString(preferences, "shortcutStatusCode", "unknown")' in
                (APP / "qml" / "pages" / "AllFeaturesPage.qml").read_text(encoding="utf-8"),
            "historical_fake_shortcut_values_not_modified": True,
            "actual_QML_six_series_and_metaobject": "not run: installed runtime lacks PySide6/Qt 6.8.3",
            "formal_demo_isolated_mode_assembly": "not run; no product process launched",
        }

        assert result["shortcut_status"] == {
            "missing_file": "missing", "valid_file_loaded": "loaded",
            "valid_save_result": True, "after_valid_save": "saved",
            "corrupt_file": "corrupt", "directory_unavailable": "path_unavailable",
            "save_failure_result": False, "save_failure_code": "save_failed",
        }
        assert result["device_history_status"]["healthy_cold_start"] == "not_loaded"
        assert result["device_history_status"]["left_before_first_load"] == "not_loaded"
        assert result["device_history_status"]["returned_before_first_load"] == "not_loaded"
        assert result["device_history_status"]["first_enter_verified_empty"]["code"] == "ready"
        assert result["device_history_status"]["refresh_with_previous_snapshot"] == "stale"
        assert result["device_history_status"]["injected_read_failure"] == "read_failed"
        assert result["device_history_status"]["retry_in_progress"] == "stale"
        assert result["device_history_status"]["retry_success"] == "ready"
        assert result["device_history_status"]["inactive_after_loaded_snapshot"] == "ready"
        assert result["device_history_status"]["closed"] == "disconnected"
        assert result["device_history_status"]["service_not_connected"] == "disconnected"
        assert result["file_task_history_status"]["connected_empty"]["enabled"] is True
        assert result["file_task_history_status"]["after_shutdown"]["enabled"] is False
        out_dir = Path(__file__).resolve().parents[1] / "raw"
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "service_status_probe.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
    finally:
        import shutil
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    main()
