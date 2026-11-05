from __future__ import annotations

import ast
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path

import pytest

from super_brain import BRAND_NAME, WINDOW_TITLE, VERSION_LABEL
from super_brain.control_center import SETTINGS_CATEGORIES, search_settings
from super_brain.models import Sample
from super_brain.ui_preferences import (
    DEFAULT_PREFERENCES, MAX_PREFERENCES_BYTES, SHORTCUT_IDS, UIPreferences,
    PreferenceFileError, apply_preferences, decode_preferences, encode_preferences,
    load_preferences, preferences_path, save_preferences,
)
from super_brain.s1_ui_theme import tokens_for_theme


def test_ui_preferences_are_versioned_strict_and_bounded(tmp_path):
    path = preferences_path(tmp_path)
    assert path == tmp_path / "ui-preferences.json"
    loaded, notice = load_preferences(path)
    assert loaded == DEFAULT_PREFERENCES
    assert notice and "默认" in notice
    assert not path.exists()

    custom = UIPreferences("dark", "compact", tuple(reversed(SHORTCUT_IDS)), ("files", "apps"))
    save_preferences(path, custom)
    assert path.stat().st_size <= MAX_PREFERENCES_BYTES
    assert load_preferences(path) == (custom, None)
    assert not list(tmp_path.glob(".ui-preferences-*.tmp"))


@pytest.mark.parametrize("raw", [
    b"{", b'{"version":1,"version":1}',
    b'{"version":2,"theme":"light","density":"standard","shortcut_order":[],"hidden_shortcuts":[]}',
    b'{"version":1,"theme":"light","density":"standard","shortcut_order":["shell"],"hidden_shortcuts":[]}',
    b'{"version":1,"theme":"light","density":"standard","shortcut_order":[],"hidden_shortcuts":[],"private":"x"}',
    b"\xff",
])
def test_ui_preferences_reject_malformed_duplicate_unknown_and_unsupported(raw):
    with pytest.raises(PreferenceFileError):
        decode_preferences(raw)


def test_ui_preferences_bad_or_oversized_file_falls_back_without_rewriting(tmp_path):
    path = preferences_path(tmp_path)
    path.write_bytes(b"{}")
    loaded, notice = load_preferences(path)
    assert loaded == DEFAULT_PREFERENCES
    assert notice and "默认" in notice
    assert path.read_bytes() == b"{}"
    path.write_bytes(b"x" * (MAX_PREFERENCES_BYTES + 1))
    loaded, notice = load_preferences(path)
    assert loaded == DEFAULT_PREFERENCES and notice
    assert path.stat().st_size == MAX_PREFERENCES_BYTES + 1


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="FIFO safety check is POSIX-only")
def test_ui_preferences_reject_non_regular_path_without_blocking(tmp_path):
    path = preferences_path(tmp_path)
    os.mkfifo(path)
    loaded, notice = load_preferences(path)
    assert loaded == DEFAULT_PREFERENCES
    assert notice and "普通文件" in notice


def test_ui_preferences_do_not_accept_arbitrary_shortcut_ids_or_types():
    with pytest.raises(ValueError):
        UIPreferences(shortcut_order=("shell",)).validate()
    with pytest.raises(ValueError):
        UIPreferences(theme=True).validate()
    with pytest.raises(ValueError):
        UIPreferences(hidden_shortcuts=("files", "files")).validate()


def test_ui_preference_save_failure_does_not_leave_temp_file(tmp_path, monkeypatch):
    path = preferences_path(tmp_path)
    import super_brain.ui_preferences as module

    def fail_replace(*_args):
        raise OSError("fixture")

    monkeypatch.setattr(module.os, "replace", fail_replace)
    with pytest.raises(PreferenceFileError):
        save_preferences(path, UIPreferences(theme="dark"))
    assert not path.exists()
    assert not list(tmp_path.glob(".ui-preferences-*.tmp"))


def test_theme_and_density_apply_through_existing_tk_style_api():
    class FakeStyle:
        def __init__(self):
            self.calls = []
            self.active_theme = "default"

        def theme_names(self):
            return ("clam",)

        def theme_use(self, value=None):
            if value is None:
                return self.active_theme
            if value != self.active_theme:
                self.calls.append(("theme", value))
                self.active_theme = value

        def configure(self, name, **kwargs):
            self.calls.append((name, kwargs))

        def map(self, name, **kwargs):
            self.calls.append((name, kwargs))

    class FakeRoot:
        def __init__(self):
            self.options = {}

        def configure(self, **kwargs):
            self.options.update(kwargs)

    style, root = FakeStyle(), FakeRoot()
    apply_preferences(style, root, UIPreferences("dark", "compact"))
    assert ("theme", "clam") in style.calls
    assert root.options["background"] == tokens_for_theme("dark").window_bg
    assert any(name == "TButton" and kwargs.get("padding") == (5, 2) for name, kwargs in style.calls if isinstance(kwargs, dict))


def test_quick_control_settings_have_only_static_routes_and_real_controls():
    entries = {entry.entry_id: entry for category in SETTINGS_CATEGORIES for entry in category.entries}
    assert entries["proactive.pause"].control_id == "pause"
    assert entries["notifications.dnd"].control_id == "dnd"
    assert entries["appearance.theme"].control_id == "theme"
    assert entries["appearance.density"].control_id == "density"
    assert entries["appearance.shortcuts"].control_id == "shortcuts"
    assert entries["appearance.reset"].control_id == "reset"
    assert {value for value in SHORTCUT_IDS} == {
        "diagnostics", "files", "apps", "workspace", "windows", "automation",
    }
    assert any(result.control_id == "pause" for result in search_settings("暂停主动建议"))
    assert any(result.control_id == "theme" for result in search_settings("深色主题"))


def test_app_scenario_control_write_is_read_back_before_success():
    from super_brain.app import SuperBrainApp

    class Store:
        def __init__(self, value):
            self.value = value

        def read_only_ui_status(self):
            return {"advice_settings": {"paused": self.value, "do_not_disturb": False}}

    class Advice:
        def __init__(self, store):
            self.store = store

        def set_global(self, *, paused=None, do_not_disturb=None):
            if paused is not None:
                self.store.value = paused

    app = object.__new__(SuperBrainApp)
    app.store = Store(True)
    app._ui_status_snapshot = {}
    app._get_scenario_advice_service = lambda: Advice(app.store)
    app._refresh_control_status = lambda: None
    app._on_scenario_advice_controls_changed = lambda _message: None
    app._scenario_window = None
    assert SuperBrainApp._save_scenario_control(app, "pause", True) is True
    assert app._ui_status_snapshot["advice_settings"]["paused"] is True

    app._get_scenario_advice_service = lambda: type("Advice", (), {
        "set_global": lambda self, **kwargs: None,
    })()
    app.store.value = False
    assert SuperBrainApp._save_scenario_control(app, "pause", True) is False


def test_stopped_monitor_marks_last_sample_as_historical():
    from super_brain.app import SuperBrainApp

    class Var:
        def __init__(self, value=""):
            self.value = value

        def get(self):
            return self.value

        def set(self, value):
            self.value = value

    class Store:
        def read_only_ui_status(self):
            return {
                "advice_settings": {"paused": False, "do_not_disturb": False},
                "active_advice_cards": 0, "pending_confirmations": 0,
            }

    now = datetime.now(timezone.utc)
    sample = Sample(
        collected_at=now - timedelta(seconds=2), monotonic_seconds=1,
        cpu_name="fixture", cpu_percent=10, cpu_frequency_ghz=2.3,
        memory_total_bytes=1024, memory_percent=40, power_state="plugged_in",
    )
    app = object.__new__(SuperBrainApp)
    app.store = Store()
    app.latest_sample = sample
    app.controller = type("Controller", (), {"running": False})()
    app.config = type("Config", (), {"sample_interval_seconds": 10})()
    app.status_var = Var("当前状态")
    for name in ("proactive_status_var", "dnd_status_var", "approvals_status_var", "freshness_var",
                 "cpu_var", "freq_var", "memory_var", "power_var"):
        setattr(app, name, Var())
    status = SuperBrainApp._refresh_control_status(app)
    assert status.sample_freshness == "新鲜"
    assert app.freshness_var.get() == "最近样本 · 非实时"
    assert app.cpu_var.get() == "10.0%"


def test_brand_metadata_and_static_assets_are_present():
    from super_brain.brand_assets import ASSET_ROOT

    assert BRAND_NAME == "掌灯"
    assert WINDOW_TITLE == f"{BRAND_NAME} {VERSION_LABEL}"
    assert len(tuple((ASSET_ROOT / "ico").glob("*.ico"))) >= 2
    assert len(tuple((ASSET_ROOT / "png").glob("*.png"))) >= 6


def test_new_ui_modules_do_not_add_shell_or_network_execution_paths():
    root = Path(__file__).parents[1] / "src" / "super_brain"
    for filename in ("ui_preferences.py", "quick_control_gui.py", "brand_assets.py", "settings_gui.py"):
        tree = ast.parse((root / filename).read_text(encoding="utf-8"))
        names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
        attrs = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
        assert not ({"socket", "requests", "urlopen", "Popen", "startfile"} & names)
        assert not ({"Popen", "startfile", "urlopen"} & attrs)
        assert all(not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                        and node.func.id in {"eval", "exec"}) for node in ast.walk(tree))



def test_home_dnd_toggle_failure_restores_authoritative_state_and_warns(monkeypatch):
    from unittest.mock import Mock, patch
    from super_brain.app import SuperBrainApp

    class Variable:
        def __init__(self, value):
            self.value = value
        def get(self):
            return self.value
        def set(self, value):
            self.value = value

    class Toggle:
        def __init__(self):
            self.states = []
        def state(self, values):
            self.states.append(tuple(values))

    app = object.__new__(SuperBrainApp)
    app.home_dnd_var = Variable(True)
    app.home_dnd_label_var = Variable("勿扰模式：已开启")
    app.home_dnd_toggle_button = Toggle()
    app.root = None
    def refresh_from_stored_state():
        app.home_dnd_var.set(False)
        app.home_dnd_label_var.set("勿扰模式：已关闭")

    def reject_and_restore(_control_id, _value):
        refresh_from_stored_state()
        return False

    app._save_scenario_control = Mock(side_effect=reject_and_restore)
    app._refresh_control_status = Mock(side_effect=AssertionError(
        "toggle must not duplicate the service-owned rollback refresh"
    ))
    with patch("super_brain.app.messagebox.showwarning") as warning:
        SuperBrainApp._toggle_home_dnd(app)

    app._save_scenario_control.assert_called_once_with("dnd", True)
    app._refresh_control_status.assert_called_once()
    assert app.home_dnd_var.get() is False
    assert app.home_dnd_label_var.get() == "勿扰模式：已关闭"
    warning.assert_called_once()



def test_home_dnd_toggle_uses_existing_service_and_refreshes_status_on_success():
    from unittest.mock import Mock
    from super_brain.app import SuperBrainApp

    class Variable:
        def __init__(self, value):
            self.value = value
        def get(self):
            return self.value
        def set(self, value):
            self.value = value

    app = object.__new__(SuperBrainApp)
    app.home_dnd_var = Variable(True)
    app._save_scenario_control = Mock(return_value=True)
    app._refresh_control_status = Mock()

    SuperBrainApp._toggle_home_dnd(app)

    app._save_scenario_control.assert_called_once_with("dnd", True)
    app._refresh_control_status.assert_called_once_with()
