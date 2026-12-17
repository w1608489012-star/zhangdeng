from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from types import SimpleNamespace
import unittest

import super_brain.app as app_module


class FakeVar:
    def __init__(self, value=""):
        self.value = value

    def set(self, value):
        self.value = value


class FakeRoot:
    def __init__(self, after_error=None):
        self.after_calls = []
        self.after_cancel_calls = []
        self.after_error = after_error

    def after(self, delay, callback):
        if self.after_error is not None:
            raise self.after_error
        token = f"timer-{len(self.after_calls) + 1}"
        self.after_calls.append((delay, callback, token))
        return token

    def after_cancel(self, token):
        self.after_cancel_calls.append(token)


class FakeController:
    def __init__(self, tick_error=None):
        self.running = True
        self.tick_error = tick_error
        self.pause_calls = 0
        self.tick_calls = 0

    def start(self):
        self.running = True

    def tick(self):
        self.tick_calls += 1
        if self.tick_error is not None:
            raise self.tick_error
        sample = SimpleNamespace(
            power_state="plugged_in",
            timestamp_utc=datetime(2026, 10, 26, 13, 14, 40, tzinfo=timezone.utc),
        )
        transition = SimpleNamespace(started=None, ended_at=None)
        return sample, transition

    def pause(self):
        self.pause_calls += 1
        self.running = False


class FakeCoordination:
    def __init__(self, recheck_error=None, alert_error=None):
        self.recheck_error = recheck_error
        self.alert_error = alert_error
        self.recheck_calls = 0
        self.alert_calls = 0
        self.device_events = []

    def recheck_waiting(self):
        self.recheck_calls += 1
        if self.recheck_error is not None:
            raise self.recheck_error

    def refresh_device_alert(self):
        self.alert_calls += 1
        if self.alert_error is not None:
            raise self.alert_error

    def record_device_event(self, *args, **kwargs):
        self.device_events.append((args, kwargs))


class FakeAutomationRuntime:
    def __init__(self, error=None):
        self.error = error
        self.calls = 0
        self.observations = []

    def submit_device_observation(self, *args):
        self.calls += 1
        self.observations.append(args)
        if self.error is not None:
            raise self.error


def make_app(
    *,
    recheck_error=None,
    alert_error=None,
    automation_error=None,
    tick_error=None,
    after_error=None,
    previous_samples=(),
):
    app = object.__new__(app_module.SuperBrainApp)
    app.after_id = None
    app._closing = False
    app.config = SimpleNamespace(sample_interval_seconds=10)
    app.controller = FakeController(tick_error=tick_error)
    previous_samples = iter(previous_samples)
    app.store = SimpleNamespace(latest_sample=lambda: next(previous_samples, None))
    app.coordination = FakeCoordination(
        recheck_error=recheck_error,
        alert_error=alert_error,
    )
    app.automation_runtime = FakeAutomationRuntime(error=automation_error)
    app.root = FakeRoot(after_error=after_error)
    app.latest_sample = None
    app.rendered_samples = []
    app.toggle_button = SimpleNamespace(configure=lambda **_kwargs: None)
    app.status_var = FakeVar()
    app.reason_var = FakeVar()
    app._render_sample = lambda sample: app.rendered_samples.append(sample)
    app._render_status = lambda: None
    app._render_history = lambda: None
    app._render_coordination_alert = lambda: None
    app.scenario_advice_requests = []
    app._request_scenario_advice = lambda trigger: app.scenario_advice_requests.append(trigger)
    return app


def make_sqlite_rows(*power_states):
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute("CREATE TABLE samples (power_state TEXT NOT NULL)")
    rows = []
    for power_state in power_states:
        cursor = connection.execute(
            "INSERT INTO samples (power_state) VALUES (?)",
            (power_state,),
        )
        rows.append(
            connection.execute(
                "SELECT * FROM samples WHERE rowid = ?",
                (cursor.lastrowid,),
            ).fetchone()
        )
    return connection, rows


class MonitorPollRecoveryTests(unittest.TestCase):
    def test_coordination_error_does_not_interrupt_sampling_timer(self):
        app = make_app(recheck_error=RuntimeError("coordination unavailable"))
        app._poll()

        self.assertTrue(app.controller.running)
        self.assertIsNotNone(app.latest_sample)
        self.assertEqual(app.rendered_samples, [app.latest_sample])
        self.assertEqual(app.root.after_calls[0][0], 10_000)
        self.assertEqual(app.coordination.alert_calls, 1)
        self.assertEqual(app.automation_runtime.calls, 1)
        self.assertIn("监测仍在运行", app.status_var.value)
        self.assertIn("待处理事项检查", app.reason_var.value)
        self.assertNotIn("RuntimeError", app.reason_var.value)

    def test_automation_error_does_not_interrupt_sampling_timer(self):
        app = make_app(automation_error=RuntimeError("automation unavailable"))
        app._poll()

        self.assertTrue(app.controller.running)
        self.assertEqual(len(app.root.after_calls), 1)
        self.assertIn("自动化状态检查", app.reason_var.value)

    def test_sample_render_error_is_visible_and_does_not_interrupt_sampling_timer(self):
        app = make_app()

        def fail_render(_sample):
            raise RuntimeError("sample view unavailable")

        app._render_sample = fail_render
        app._poll()

        self.assertTrue(app.controller.running)
        self.assertIsNotNone(app.latest_sample)
        self.assertEqual(len(app.root.after_calls), 1)
        self.assertIn("设备信息显示", app.reason_var.value)

    def test_tick_error_stops_monitoring_and_reports_instead_of_claiming_running(self):
        app = make_app(tick_error=OSError("sampler failed"))
        original_showerror = app_module.messagebox.showerror
        shown = []
        app_module.messagebox.showerror = lambda *args, **kwargs: shown.append(args)
        try:
            app._poll()
        finally:
            app_module.messagebox.showerror = original_showerror

        self.assertFalse(app.controller.running)
        self.assertEqual(app.controller.pause_calls, 1)
        self.assertFalse(app.root.after_calls)
        self.assertIn("监测已暂停", app.status_var.value)
        self.assertNotIn("sampler failed", app.reason_var.value)
        self.assertNotIn("OSError", app.reason_var.value)
        self.assertEqual(len(shown), 1)

    def test_timer_schedule_error_stops_monitoring_and_reports(self):
        app = make_app(after_error=RuntimeError("timer unavailable"))
        original_showerror = app_module.messagebox.showerror
        shown = []
        app_module.messagebox.showerror = lambda *args, **kwargs: shown.append(args)
        try:
            app._poll()
        finally:
            app_module.messagebox.showerror = original_showerror

        self.assertFalse(app.controller.running)
        self.assertEqual(app.controller.pause_calls, 1)
        self.assertIn("下次检查安排", app.status_var.value)
        self.assertNotIn("timer unavailable", app.reason_var.value)
        self.assertNotIn("RuntimeError", app.reason_var.value)
        self.assertEqual(len(shown), 1)

    def test_existing_sqlite_row_is_normalized_before_power_checks_and_automation(
        self,
    ):
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("CREATE TABLE samples (power_state TEXT NOT NULL)")
            connection.execute("INSERT INTO samples (power_state) VALUES (?)", ("plugged_in",))
            previous_row = connection.execute("SELECT * FROM samples").fetchone()
            self.assertIsInstance(previous_row, sqlite3.Row)

            app = make_app()
            app.store = SimpleNamespace(latest_sample=lambda: previous_row)
            observations = []
            app.automation_runtime.submit_device_observation = (
                lambda *args: observations.append(args)
            )

            app._poll()

            self.assertEqual(app.reason_var.value, "")
            self.assertTrue(app.controller.running)
            self.assertEqual(app.rendered_samples, [app.latest_sample])
            self.assertEqual(len(app.root.after_calls), 1)
            self.assertEqual(len(observations), 1)
            self.assertEqual(observations[0][0], {"power_state": "plugged_in"})
        finally:
            connection.close()
    def test_alert_error_does_not_interrupt_sampling_or_automation(self):
        app = make_app(alert_error=RuntimeError("alert unavailable"))
        app._poll()

        self.assertTrue(app.controller.running)
        self.assertEqual(app.coordination.alert_calls, 1)
        self.assertEqual(app.automation_runtime.calls, 1)
        self.assertEqual(len(app.root.after_calls), 1)
        self.assertIn("设备提醒检查", app.reason_var.value)

    def test_power_change_is_recorded_once_across_consecutive_samples(self):
        connection, rows = make_sqlite_rows("unplugged", "plugged_in")
        try:
            app = make_app(previous_samples=rows)
            app._poll()
            app._poll()

            self.assertEqual(len(app.rendered_samples), 2)
            self.assertEqual(len(app.root.after_calls), 2)
            self.assertEqual(len(app.coordination.device_events), 1)
            self.assertEqual(app.coordination.device_events[0][0], ("power_changed",))
            self.assertEqual(
                [event[0]["power_state"] for event in app.automation_runtime.observations],
                ["unplugged", "plugged_in"],
            )
            self.assertEqual(app.scenario_advice_requests, ["device_state_changed"])
            self.assertEqual(app.reason_var.value, "")
        finally:
            connection.close()

    def test_pause_and_resume_continue_sampling_with_existing_row(self):
        connection, rows = make_sqlite_rows("plugged_in", "plugged_in")
        try:
            app = make_app(previous_samples=rows)
            app._poll()
            first_timer = app.after_id

            app.pause_monitoring()

            self.assertFalse(app.controller.running)
            self.assertEqual(app.root.after_cancel_calls, [first_timer])
            self.assertIsNone(app.after_id)

            app.toggle_monitoring()

            self.assertTrue(app.controller.running)
            self.assertEqual(app.controller.tick_calls, 2)
            self.assertEqual(len(app.rendered_samples), 2)
            self.assertEqual(len(app.root.after_calls), 2)
            self.assertEqual(app.coordination.device_events, [])
            self.assertEqual(app.reason_var.value, "")
        finally:
            connection.close()


if __name__ == "__main__":
    unittest.main()
