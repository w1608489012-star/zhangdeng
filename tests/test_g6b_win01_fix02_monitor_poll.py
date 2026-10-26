from __future__ import annotations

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
        self.after_error = after_error

    def after(self, delay, callback):
        if self.after_error is not None:
            raise self.after_error
        token = f"timer-{len(self.after_calls) + 1}"
        self.after_calls.append((delay, callback, token))
        return token


class FakeController:
    def __init__(self, tick_error=None):
        self.running = True
        self.tick_error = tick_error
        self.pause_calls = 0

    def tick(self):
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
    def __init__(self, recheck_error=None):
        self.recheck_error = recheck_error
        self.recheck_calls = 0
        self.alert_calls = 0

    def recheck_waiting(self):
        self.recheck_calls += 1
        if self.recheck_error is not None:
            raise self.recheck_error

    def refresh_device_alert(self):
        self.alert_calls += 1


class FakeAutomationRuntime:
    def __init__(self, error=None):
        self.error = error
        self.calls = 0

    def submit_device_observation(self, *_args):
        self.calls += 1
        if self.error is not None:
            raise self.error


def make_app(*, recheck_error=None, automation_error=None, tick_error=None, after_error=None):
    app = object.__new__(app_module.SuperBrainApp)
    app.after_id = None
    app._closing = False
    app.config = SimpleNamespace(sample_interval_seconds=10)
    app.controller = FakeController(tick_error=tick_error)
    app.store = SimpleNamespace(latest_sample=lambda: None)
    app.coordination = FakeCoordination(recheck_error=recheck_error)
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
    app._request_scenario_advice = lambda _trigger: None
    return app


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
        self.assertIn("RuntimeError", app.reason_var.value)

    def test_automation_error_does_not_interrupt_sampling_timer(self):
        app = make_app(automation_error=RuntimeError("automation unavailable"))
        app._poll()

        self.assertTrue(app.controller.running)
        self.assertEqual(len(app.root.after_calls), 1)
        self.assertIn("自动化", app.reason_var.value)

    def test_sample_render_error_is_visible_and_does_not_interrupt_sampling_timer(self):
        app = make_app()

        def fail_render(_sample):
            raise RuntimeError("sample view unavailable")

        app._render_sample = fail_render
        app._poll()

        self.assertTrue(app.controller.running)
        self.assertIsNotNone(app.latest_sample)
        self.assertEqual(len(app.root.after_calls), 1)
        self.assertIn("样本界面更新", app.reason_var.value)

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
        self.assertIn("已暂停", app.status_var.value)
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
        self.assertIn("采样定时器", app.status_var.value)
        self.assertEqual(len(shown), 1)


if __name__ == "__main__":
    unittest.main()
