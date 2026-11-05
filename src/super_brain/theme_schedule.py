"""Offline sunrise/sunset theme calculation and a low-frequency Tk scheduler.

The solar event threshold is -0.833 degrees (apparent sunrise/sunset: refraction
and the Sun's upper limb). The compact NOAA solar-position equations are intended
for theme changes, not navigation; expected event error is generally within a
few minutes and grows near polar limits.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
import math
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .ui_preferences import ScheduledUIPreferences, UIPreferences, solar_location_of, theme_mode_of

SOLAR_ALTITUDE_THRESHOLD = -0.833
CHECK_INTERVAL_MS = 15 * 60 * 1000
_MAX_TIMEZONE_LENGTH = 100
_TIMEZONE_KEY = re.compile(r"^[A-Za-z0-9._+-]+(?:/[A-Za-z0-9._+-]+)*$")


@dataclass(frozen=True)
class SolarEvent:
    kind: str
    at: datetime


@dataclass(frozen=True)
class ThemeDecision:
    theme: str
    status: str | None
    next_transition: datetime | None
    monitored: bool


def timezone_for_name(name: str) -> ZoneInfo:
    if (type(name) is not str or not name or len(name) > _MAX_TIMEZONE_LENGTH
            or not _TIMEZONE_KEY.fullmatch(name)
            or any(part in {"", ".", ".."} for part in name.split("/"))):
        raise ValueError("请填写有效的 IANA 时区，例如 Asia/Taipei。")
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
        raise ValueError("无法识别该 IANA 时区；请检查拼写或随程序提供的时区资料。") from exc


def _validated_location(latitude: float, longitude: float, timezone_name: str) -> ZoneInfo:
    candidate = ScheduledUIPreferences(
        theme_mode="sunrise_sunset",
        latitude=latitude,
        longitude=longitude,
        timezone=timezone_name,
    )
    candidate.validate()
    return timezone_for_name(timezone_name)


def _julian_day(instant_utc: datetime) -> float:
    if instant_utc.tzinfo is None or instant_utc.utcoffset() is None:
        raise ValueError("太阳计算需要带时区的时间。")
    utc = instant_utc.astimezone(timezone.utc)
    return utc.timestamp() / 86400.0 + 2440587.5


def solar_altitude_degrees(instant: datetime, latitude: float, longitude: float) -> float:
    """Return the Sun's geometric centre altitude, in degrees above the horizon."""
    if type(latitude) not in (int, float) or type(longitude) not in (int, float):
        raise ValueError("经纬度必须是数字。")
    if (not math.isfinite(latitude) or not -90.0 <= latitude <= 90.0
            or not math.isfinite(longitude) or not -180.0 <= longitude <= 180.0):
        raise ValueError("经纬度超出有效范围。")
    jd = _julian_day(instant)
    centuries = (jd - 2451545.0) / 36525.0
    mean_longitude = (280.46646 + centuries * (36000.76983 + centuries * 0.0003032)) % 360.0
    mean_anomaly = math.radians(357.52911 + centuries * (35999.05029 - 0.0001537 * centuries))
    equation_center = (
        math.sin(mean_anomaly) * (1.914602 - centuries * (0.004817 + 0.000014 * centuries))
        + math.sin(2.0 * mean_anomaly) * (0.019993 - 0.000101 * centuries)
        + math.sin(3.0 * mean_anomaly) * 0.000289
    )
    true_longitude = mean_longitude + equation_center
    omega = math.radians(125.04 - 1934.136 * centuries)
    apparent_longitude = math.radians(
        true_longitude - 0.00569 - 0.00478 * math.sin(omega)
    )
    mean_obliquity = 23.0 + (
        26.0 + (
            21.448 - centuries * (46.815 + centuries * (0.00059 - centuries * 0.001813))
        ) / 60.0
    ) / 60.0
    obliquity = math.radians(mean_obliquity + 0.00256 * math.cos(omega))
    declination = math.asin(math.sin(obliquity) * math.sin(apparent_longitude))
    right_ascension = math.atan2(
        math.cos(obliquity) * math.sin(apparent_longitude),
        math.cos(apparent_longitude),
    )
    sidereal = (
        280.46061837
        + 360.98564736629 * (jd - 2451545.0)
        + 0.000387933 * centuries**2
        - centuries**3 / 38710000.0
    )
    hour_angle = math.radians(((sidereal + longitude - math.degrees(right_ascension) + 180.0) % 360.0) - 180.0)
    latitude_radians = math.radians(latitude)
    altitude = math.asin(
        math.sin(latitude_radians) * math.sin(declination)
        + math.cos(latitude_radians) * math.cos(declination) * math.cos(hour_angle)
    )
    return math.degrees(altitude)


def sunrise_sunset_for_date(
    local_date: date,
    latitude: float,
    longitude: float,
    timezone_name: str,
    *,
    step_minutes: int = 20,
) -> tuple[SolarEvent, ...]:
    """Find apparent sunrise/set crossings within one local civil date.

    The search walks elapsed UTC time between two local midnights. This handles
    23/25-hour DST days without assuming every civil day is 24 hours.
    """
    if not isinstance(local_date, date):
        raise ValueError("日期无效。")
    if type(step_minutes) is not int or not 1 <= step_minutes <= 120:
        raise ValueError("搜索步长无效。")
    zone = _validated_location(latitude, longitude, timezone_name)
    next_date = local_date + timedelta(days=1)
    start_local = datetime.combine(local_date, time.min).replace(tzinfo=zone)
    end_local = datetime.combine(next_date, time.min).replace(tzinfo=zone)
    start = start_local.astimezone(timezone.utc)
    end = end_local.astimezone(timezone.utc)
    threshold = SOLAR_ALTITUDE_THRESHOLD

    def altitude(at: datetime) -> float:
        return solar_altitude_degrees(at, latitude, longitude)

    events: list[SolarEvent] = []
    left = start
    left_altitude = altitude(left)
    step = timedelta(minutes=step_minutes)
    while left < end:
        right = min(left + step, end)
        right_altitude = altitude(right)
        rising = left_altitude < threshold <= right_altitude
        setting = left_altitude >= threshold > right_altitude
        if rising or setting:
            low, high = left, right
            low_above = left_altitude >= threshold
            while (high - low).total_seconds() > 1:
                middle = low + (high - low) / 2
                middle_above = altitude(middle) >= threshold
                if middle_above == low_above:
                    low = middle
                else:
                    high = middle
            events.append(SolarEvent("sunrise" if rising else "sunset", high.astimezone(zone)))
        left, left_altitude = right, right_altitude
    return tuple(events)


def decide_theme(preferences: UIPreferences, now: datetime) -> ThemeDecision:
    """Calculate an effective light/dark theme without mutating preferences."""
    preferences.validate()
    mode = theme_mode_of(preferences)
    latitude, longitude, timezone_name = solar_location_of(preferences)
    if mode != "sunrise_sunset":
        return ThemeDecision(preferences.theme, None, None, False)
    if latitude is None or longitude is None or timezone_name is None:
        return ThemeDecision(
            preferences.theme,
            "自动主题尚未设置地区；请在外观设置中手动填写坐标和时区。当前主题保持不变。",
            None,
            False,
        )
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        return ThemeDecision(preferences.theme, "系统时间状态未知；当前主题保持不变。", None, False)

    try:
        zone = timezone_for_name(timezone_name)
        local_now = now.astimezone(zone)
        local_dates = []
        for offset in (-1, 0, 1, 2):
            try:
                local_dates.append(local_now.date() + timedelta(days=offset))
            except OverflowError:
                continue
        events: list[SolarEvent] = []
        events_today: tuple[SolarEvent, ...] = ()
        for day in local_dates:
            day_events = sunrise_sunset_for_date(
                day, latitude, longitude, timezone_name,
            )
            events.extend(day_events)
            if day == local_now.date():
                events_today = day_events

        current_altitude = solar_altitude_degrees(
            now, latitude, longitude,
        )
        theme = "light" if current_altitude >= SOLAR_ALTITUDE_THRESHOLD else "dark"
        next_transition = min(
            (event.at for event in events if event.at.astimezone(timezone.utc) > now.astimezone(timezone.utc)),
            default=None,
        )
        if len(events_today) >= 2:
            sunrise = next(event.at for event in events_today if event.kind == "sunrise")
            sunset = next(event.at for event in events_today if event.kind == "sunset")
            status = f"按 {timezone_name} 日出日落切换；今日约 {sunrise:%H:%M} 日出、{sunset:%H:%M} 日落。"
        elif events_today:
            status = "今日处于日照季节过渡期；主题按当前太阳高度计算。"
        else:
            noon = datetime.combine(local_now.date(), time(12), tzinfo=zone)
            noon_altitude = solar_altitude_degrees(noon, latitude, longitude)
            status = "当地处于极昼；自动使用浅色主题。" if noon_altitude >= SOLAR_ALTITUDE_THRESHOLD else "当地处于极夜；自动使用深色主题。"
        return ThemeDecision(theme, status, next_transition, True)
    except (ValueError, TypeError, OverflowError, OSError, ZoneInfoNotFoundError):
        return ThemeDecision(
            preferences.theme,
            "无法计算当地日出日落；当前主题保持不变，请检查日期、坐标和时区。",
            None,
            False,
        )


class SunriseSunsetScheduler:
    """A single Tk-thread timer; rechecks at most every 15 minutes."""

    def __init__(
        self,
        root,
        preferences_provider,
        on_theme_change,
        on_status_change,
        *,
        now_provider=None,
        interval_ms: int = CHECK_INTERVAL_MS,
    ) -> None:
        self.root = root
        self.preferences_provider = preferences_provider
        self.on_theme_change = on_theme_change
        self.on_status_change = on_status_change
        self.now_provider = now_provider or (lambda: datetime.now(timezone.utc))
        self.interval_ms = max(60_000, int(interval_ms))
        self._after_id = None
        self._closed = False

    def start(self) -> None:
        self.refresh()

    def preferences_changed(self) -> None:
        self.refresh()

    def _report_status(self, status: str | None) -> None:
        try:
            self.on_status_change(status)
        except Exception:
            # A closed settings window must not terminate the scheduler.
            pass

    def _queue_refresh(self, delay: int) -> None:
        if self._closed:
            return
        try:
            self._after_id = self.root.after(delay, self.refresh)
        except Exception:
            # Tk may already be shutting down; no background thread is used.
            self._after_id = None
            self._closed = True

    def refresh(self) -> None:
        if self._closed:
            return
        if self._after_id is not None:
            try:
                self.root.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None

        try:
            preferences = self.preferences_provider()
        except Exception:
            self._report_status("主题偏好暂时无法读取；当前主题保持不变，稍后重试。")
            self._queue_refresh(self.interval_ms)
            return
        if not isinstance(preferences, UIPreferences):
            self._report_status("主题偏好格式无效；当前主题保持不变，稍后重试。")
            self._queue_refresh(self.interval_ms)
            return

        try:
            now = self.now_provider()
            decision = decide_theme(preferences, now)
        except Exception:
            decision = ThemeDecision(
                preferences.theme,
                "自动主题计算失败；当前主题保持不变。",
                None,
                False,
            )

        if decision.theme != preferences.theme and theme_mode_of(preferences) == "sunrise_sunset":
            try:
                saved = self.on_theme_change(decision.theme)
            except Exception:
                saved = False
            if saved is False:
                decision = ThemeDecision(
                    preferences.theme,
                    "自动切换未能保存；界面保留原主题。",
                    decision.next_transition,
                    decision.monitored,
                )
        self._report_status(decision.status)

        if theme_mode_of(preferences) == "sunrise_sunset":
            delay = self.interval_ms
            if decision.monitored and decision.next_transition is not None:
                try:
                    current = self.now_provider().astimezone(timezone.utc)
                    seconds = (
                        decision.next_transition.astimezone(timezone.utc) - current
                    ).total_seconds()
                    if seconds > 0:
                        delay = min(delay, max(1_000, int(seconds * 1000) + 1_000))
                except Exception:
                    # Keep the bounded retry cadence if the clock changed mid-check.
                    pass
            self._queue_refresh(delay)

    def close(self) -> None:
        self._closed = True
        if self._after_id is not None:
            try:
                self.root.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None
