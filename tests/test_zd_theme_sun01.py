from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
import json
import tkinter as tk
from tkinter import ttk
from zoneinfo import ZoneInfo

import pytest

from super_brain import app as app_module
from super_brain.control_center import SETTINGS_CATEGORIES
from super_brain.settings_gui import SettingsCenterWindow, ShortcutEditor
from super_brain.s1_ui_theme import tokens_for_theme
from super_brain.theme_schedule import (
    CHECK_INTERVAL_MS,
    SunriseSunsetScheduler,
    decide_theme,
    sunrise_sunset_for_date,
)
from super_brain.ui_preferences import (
    SHORTCUT_IDS,
    PreferenceFileError,
    ScheduledUIPreferences,
    UIPreferences,
    as_scheduled_preferences,
    decode_preferences,
    encode_preferences,
    load_preferences,
    replace_preferences,
    save_preferences,
    theme_mode_of,
    solar_location_of,
    ui_palette,
)


def _auto_preferences(theme: str = "dark", *, latitude=25.033, longitude=121.5654, timezone_name="Asia/Taipei"):
    return ScheduledUIPreferences(
        theme=theme,
        density="compact",
        shortcut_order=tuple(reversed(SHORTCUT_IDS)),
        hidden_shortcuts=("files",),
        theme_mode="sunrise_sunset",
        latitude=latitude,
        longitude=longitude,
        timezone=timezone_name,
    )


def test_v1_preferences_load_as_manual_and_upgrade_without_losing_other_fields(tmp_path):
    path = tmp_path / "ui-preferences.json"
    v1 = {
        "version": 1,
        "theme": "dark",
        "density": "compact",
        "shortcut_order": list(reversed(SHORTCUT_IDS)),
        "hidden_shortcuts": ["files"],
    }
    original = (json.dumps(v1, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
    path.write_bytes(original)

    loaded, notice = load_preferences(path)
    assert notice is None
    assert loaded.theme == "dark"
    assert theme_mode_of(loaded) == "dark"
    assert solar_location_of(loaded) == (None, None, None)
    assert loaded.density == "compact"
    assert loaded.shortcut_order == tuple(reversed(SHORTCUT_IDS))
    assert loaded.hidden_shortcuts == ("files",)
    assert path.read_bytes() == original  # Loading a legacy file does not rewrite it.

    upgraded = replace(
        as_scheduled_preferences(loaded), theme_mode="sunrise_sunset", latitude=25.033,
        longitude=121.5654, timezone="Asia/Taipei",
    )
    save_preferences(path, upgraded)
    encoded = json.loads(path.read_text(encoding="utf-8"))
    assert encoded["version"] == 2
    assert encoded["theme"] == "dark"  # Effective palette remains light/dark.
    assert encoded["theme_mode"] == "sunrise_sunset"
    assert encoded["density"] == "compact"
    assert encoded["shortcut_order"] == list(reversed(SHORTCUT_IDS))
    assert encoded["hidden_shortcuts"] == ["files"]
    assert load_preferences(path) == (upgraded, None)


def test_auto_mode_uses_effective_theme_for_existing_palette_and_rejects_auto_palette():
    preferences = _auto_preferences("dark")
    assert preferences.theme == "dark"
    assert ui_palette(preferences)["bg"] == tokens_for_theme("dark").window_bg
    with pytest.raises(ValueError):
        ScheduledUIPreferences(theme="auto", theme_mode="sunrise_sunset").validate()
    with pytest.raises(ValueError):
        tokens_for_theme("auto")


@pytest.mark.parametrize(
    "changes",
    [
        {"latitude": 91.0},
        {"longitude": float("nan")},
        {"latitude": 25.0, "longitude": 121.0, "timezone": "../UTC"},
        {"theme_mode": "automatic"},
        {"theme": "light", "theme_mode": "dark"},
    ],
)
def test_preference_validation_rejects_bad_solar_fields(changes):
    with pytest.raises(ValueError):
        replace_preferences(UIPreferences(), **changes).validate()


def test_v2_preference_file_rejects_missing_unknown_and_nonfinite_fields():
    valid = json.loads(encode_preferences(_auto_preferences()))
    missing = dict(valid)
    missing.pop("timezone")
    unknown = dict(valid, private="not-allowed")
    nonfinite = dict(valid, latitude=float("inf"))
    for value in (missing, unknown, nonfinite):
        with pytest.raises(PreferenceFileError):
            decode_preferences(json.dumps(value).encode("utf-8"))


def test_shortcut_editor_preserves_theme_mode_and_region():
    base = _auto_preferences()
    editor = ShortcutEditor.__new__(ShortcutEditor)
    editor.base_preferences = base
    editor.order = list(reversed(SHORTCUT_IDS))
    editor.hidden = {"files", "apps"}
    updated, notice = editor._current_preferences()
    assert notice is None
    assert updated.theme == base.theme
    assert updated.theme_mode == base.theme_mode
    assert (updated.latitude, updated.longitude, updated.timezone) == (
        base.latitude, base.longitude, base.timezone,
    )
    assert updated.hidden_shortcuts == ("apps", "files")


def test_taipei_solar_events_and_day_night_decisions_are_local_and_cross_day():
    prefs = _auto_preferences()
    zone = ZoneInfo(prefs.timezone)
    events = sunrise_sunset_for_date(date(2026, 6, 21), prefs.latitude, prefs.longitude, prefs.timezone)
    assert [event.kind for event in events] == ["sunrise", "sunset"]
    sunrise, sunset = events
    assert sunrise.at.tzinfo is not None and sunset.at.tzinfo is not None
    assert sunrise.at.date() == sunset.at.date() == date(2026, 6, 21)
    assert 4 <= sunrise.at.hour <= 6
    assert 17 <= sunset.at.hour <= 19

    before_sunrise = datetime(2026, 6, 21, 3, 0, tzinfo=zone)
    after_sunrise = datetime(2026, 6, 21, 8, 0, tzinfo=zone)
    before_sunset = datetime(2026, 6, 21, 17, 0, tzinfo=zone)
    after_sunset = datetime(2026, 6, 21, 21, 0, tzinfo=zone)
    assert decide_theme(prefs, before_sunrise).theme == "dark"
    assert decide_theme(prefs, after_sunrise).theme == "light"
    assert decide_theme(prefs, before_sunset).theme == "light"
    assert decide_theme(prefs, after_sunset).theme == "dark"
    assert "日出" in decide_theme(prefs, after_sunrise).status

    next_day_before_sunrise = datetime(2026, 6, 22, 4, 0, tzinfo=zone)
    next_day_after_sunrise = datetime(2026, 6, 22, 7, 0, tzinfo=zone)
    assert decide_theme(prefs, next_day_before_sunrise).theme == "dark"
    assert decide_theme(prefs, next_day_after_sunrise).theme == "light"


def test_timezone_change_uses_user_selected_iana_zone_not_system_zone():
    instant = datetime(2026, 6, 21, 10, 0, tzinfo=timezone.utc)
    taipei = replace(
        _auto_preferences("dark"),
        latitude=25.033, longitude=121.5654, timezone="Asia/Taipei",
    )
    new_york = replace(
        taipei, latitude=40.7128, longitude=-74.006,
        timezone="America/New_York",
    )
    assert decide_theme(taipei, instant).theme == "light"
    assert decide_theme(new_york, instant).theme == "light"
    # Region changes recompute against the selected coordinates and IANA zone;
    # the host computer's time-zone setting is never used as a location source.
    assert decide_theme(taipei, instant).status != decide_theme(new_york, instant).status


def test_region_timezone_change_rechecks_immediately_and_only_saves_light_or_dark():
    clock = {"now": datetime(2026, 6, 21, 1, 0, tzinfo=timezone.utc)}
    current = [_auto_preferences("dark")]
    saved = []
    scheduler = SunriseSunsetScheduler(
        _FakeTkRoot(),
        lambda: current[0],
        lambda theme: saved.append(theme) or current.__setitem__(0, replace_preferences(current[0], theme=theme)) or True,
        lambda _status: None,
        now_provider=lambda: clock["now"],
    )
    scheduler.start()
    assert current[0].theme == "light"
    assert current[0].theme_mode == "sunrise_sunset"
    current[0] = replace(
        current[0], latitude=40.7128, longitude=-74.006,
        timezone="America/New_York",
    )
    scheduler.preferences_changed()
    assert current[0].theme == "dark"
    assert current[0].theme_mode == "sunrise_sunset"
    assert set(saved).issubset({"light", "dark"})
    scheduler.close()


def test_scheduler_survives_temporary_preference_read_failure():
    preferences = _auto_preferences("dark")
    reads = [0]
    root = _FakeTkRoot()
    statuses = []
    saved = []
    def provider():
        reads[0] += 1
        if reads[0] == 1:
            raise OSError("synthetic read failure")
        return preferences

    scheduler = SunriseSunsetScheduler(
        root, provider, saved.append, statuses.append,
        now_provider=lambda: datetime(2026, 6, 21, 8, tzinfo=ZoneInfo("Asia/Taipei")),
    )
    scheduler.start()
    assert "无法读取" in statuses[-1]
    assert root.pending
    root.run_next()
    assert saved == ["light"]
    scheduler.close()
    assert not root.pending


def test_dst_date_uses_iana_zone_and_polar_days_are_honest():
    previous = sunrise_sunset_for_date(
        date(2026, 3, 7), 40.7128, -74.006, "America/New_York",
    )
    transition_day = sunrise_sunset_for_date(
        date(2026, 3, 8), 40.7128, -74.006, "America/New_York",
    )
    assert len(previous) == len(transition_day) == 2
    assert previous[0].at.utcoffset() == timedelta(hours=-5)
    assert transition_day[0].at.utcoffset() == timedelta(hours=-4)
    assert transition_day[0].at.date() == date(2026, 3, 8)

    arctic_day = _auto_preferences("dark", latitude=78.2232, longitude=15.6469, timezone_name="Arctic/Longyearbyen")
    summer = decide_theme(arctic_day, datetime(2026, 6, 21, 12, tzinfo=ZoneInfo(arctic_day.timezone)))
    winter = decide_theme(arctic_day, datetime(2026, 12, 21, 12, tzinfo=ZoneInfo(arctic_day.timezone)))
    assert summer.theme == "light" and "极昼" in summer.status
    assert winter.theme == "dark" and "极夜" in winter.status


def test_manual_missing_location_bad_timezone_and_bad_clock_have_safe_fallback():
    manual = decide_theme(UIPreferences(theme="light"), datetime(2026, 6, 21, 23, tzinfo=timezone.utc))
    assert manual.theme == "light" and manual.status is None and not manual.monitored

    missing = decide_theme(
        ScheduledUIPreferences(theme="dark", theme_mode="sunrise_sunset"),
        datetime(2026, 6, 21, 12, tzinfo=timezone.utc),
    )
    assert missing.theme == "dark" and "未设置地区" in missing.status and not missing.monitored

    bad_zone = _auto_preferences(timezone_name="Not/A_Real_Zone")
    unknown = decide_theme(bad_zone, datetime(2026, 6, 21, 12, tzinfo=timezone.utc))
    assert unknown.theme == "dark" and "无法计算" in unknown.status and not unknown.monitored

    bad_clock = decide_theme(_auto_preferences(), datetime(2026, 6, 21, 12))
    assert bad_clock.theme == "dark" and "时间状态未知" in bad_clock.status


class _FakeTkRoot:
    def __init__(self):
        self._next = 0
        self.pending = {}

    def after(self, delay, callback):
        self._next += 1
        self.pending[self._next] = (delay, callback)
        return self._next

    def after_cancel(self, callback_id):
        self.pending.pop(callback_id, None)

    def run_next(self):
        callback_id = next(iter(self.pending))
        _delay, callback = self.pending.pop(callback_id)
        callback()


def test_scheduler_rechecks_after_sleep_and_persists_only_effective_light_dark():
    zone = ZoneInfo("Asia/Taipei")
    clock = {"now": datetime(2026, 6, 21, 8, tzinfo=zone)}
    preferences = [_auto_preferences("dark")]
    saved = []
    statuses = []
    root = _FakeTkRoot()
    scheduler = SunriseSunsetScheduler(
        root,
        lambda: preferences[0],
        lambda theme: saved.append(theme) or preferences.__setitem__(0, replace(preferences[0], theme=theme)) or True,
        statuses.append,
        now_provider=lambda: clock["now"],
    )
    scheduler.start()
    assert saved == ["light"]
    assert preferences[0].theme == "light"
    assert preferences[0].theme_mode == "sunrise_sunset"
    assert root.pending
    assert next(iter(root.pending.values()))[0] <= CHECK_INTERVAL_MS

    clock["now"] = datetime(2026, 6, 21, 21, tzinfo=zone)  # Simulated wake after sleep.
    root.run_next()
    assert saved[-1] == "dark"
    assert preferences[0].theme == "dark"
    assert preferences[0].theme_mode == "sunrise_sunset"
    assert any("日落" in status for status in statuses if status)

    scheduler.close()
    assert not root.pending


def test_settings_theme_mode_and_location_controls_keep_all_preferences_in_place():
    root = tk.Tk()
    root.withdraw()
    state = [_auto_preferences("dark")]
    window = None
    try:
        window = SettingsCenterWindow(
            root,
            lambda _route: None,
            lambda: {},
            preferences_provider=lambda: (state[0], None),
            on_preferences_change=lambda value: state.__setitem__(0, value) or True,
        )
        window.window.withdraw()
        category = next(item for item in SETTINGS_CATEGORIES if item.category_id == "appearance")
        window.show_category(category, reload=False)
        root.update_idletasks()

        control = window._theme_mode_widget
        assert control is not None
        assert tuple(control.cget("values")) == ("浅色", "深色", "跟随日出日落")
        assert control.get() == "跟随日出日落"
        original_shortcuts = state[0].shortcut_order

        window.theme_latitude_var.set("25.033")
        window.theme_longitude_var.set("121.5654")
        window.theme_timezone_var.set("Asia/Taipei")
        window.theme_mode_var.set("深色")
        window._change_preference("theme", window.theme_mode_var)
        root.update_idletasks()
        assert state[0].theme == "dark" and state[0].theme_mode == "dark"
        assert (state[0].latitude, state[0].longitude, state[0].timezone) == (
            25.033, 121.5654, "Asia/Taipei",
        )
        assert state[0].density == "compact"
        assert state[0].shortcut_order == original_shortcuts
        assert window._theme_mode_widget is control and control.winfo_exists()

        window.theme_mode_var.set("跟随日出日落")
        window._change_preference("theme", window.theme_mode_var)
        window._save_solar_location()
        assert state[0].theme_mode == "sunrise_sunset"
        assert state[0].theme == "dark"
        assert state[0].latitude == 25.033
        assert state[0].timezone == "Asia/Taipei"
        assert window._theme_mode_widget is control and control.winfo_exists()

        window._change_preference("density", tk.StringVar(value="标准"))
        assert state[0].density == "standard"
        assert state[0].theme_mode == "sunrise_sunset"
        assert state[0].timezone == "Asia/Taipei"
    finally:
        if window is not None:
            window.close()
        root.destroy()


def test_effective_theme_refresh_updates_multiple_open_toplevels_without_rebuilding():
    root = tk.Tk()
    root.withdraw()
    app = app_module.SuperBrainApp.__new__(app_module.SuperBrainApp)
    app.root = root
    app.ui_preferences = UIPreferences(theme="light")
    app._dashboard_ready = True
    app.dashboard_canvas = tk.Canvas(root)
    app.history_list = tk.Listbox(root)
    app._file_workspace = None
    app.header_logo_label = None
    app.preferences_note_var = tk.StringVar(root, value="")
    app._quick_control_panel = None
    app._settings_window = None
    app._window_center = None
    tops = []
    try:
        for _ in range(2):
            top = tk.Toplevel(root)
            top.withdraw()
            frame = ttk.Frame(top, style="S1.TFrame")
            frame.pack(fill="both", expand=True)
            ttk.Label(frame, text="合成主题测试", style="S1.TLabel").pack()
            tops.append((top, frame))

        app._apply_ui_preferences()
        root.update_idletasks()
        light_bg = tokens_for_theme("light").window_bg
        assert all(top.cget("background") == light_bg for top, _frame in tops)

        app.ui_preferences = replace_preferences(app.ui_preferences, theme="dark", theme_mode="dark")
        app._apply_ui_preferences()
        root.update_idletasks()
        dark_bg = tokens_for_theme("dark").window_bg
        assert dark_bg != light_bg
        assert all(top.cget("background") == dark_bg for top, _frame in tops)
        assert app.ui_preferences.theme == "dark"
        assert ttk.Style(root).lookup("S1.TFrame", "background") == dark_bg
        assert all(top.winfo_exists() and frame.winfo_exists() for top, frame in tops)
    finally:
        root.destroy()
