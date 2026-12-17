from __future__ import annotations

import threading
import unittest
from concurrent.futures import Future
from types import SimpleNamespace
from unittest.mock import Mock

from super_brain.app import SuperBrainApp


def _app_for_shutdown(*, automation_alive: bool = False) -> SuperBrainApp:
    app = object.__new__(SuperBrainApp)
    app._shutdown_poll_id = None
    app._pending_futures = set()
    app._pending_futures_lock = threading.Lock()
    app.automation_runtime = SimpleNamespace(is_alive=automation_alive)
    app.controller = Mock()
    app.root = Mock()
    app.root.after.return_value = "shutdown-poll"
    return app


class ShutdownTests(unittest.TestCase):
    def test_idle_shutdown_closes_controller_and_destroys_root(self) -> None:
        app = _app_for_shutdown()

        app._finish_shutdown_when_idle()

        app.controller.close.assert_called_once_with()
        app.root.destroy.assert_called_once_with()
        app.root.after.assert_not_called()

    def test_pending_future_keeps_shutdown_polling(self) -> None:
        app = _app_for_shutdown()
        pending = Future()
        app._track_future(pending)

        app._finish_shutdown_when_idle()

        app.root.after.assert_called_once()
        app.controller.close.assert_not_called()
        app.root.destroy.assert_not_called()

    def test_shutdown_completes_after_tracked_future_finishes(self) -> None:
        app = _app_for_shutdown()
        pending = Future()
        app._track_future(pending)

        app._finish_shutdown_when_idle()
        scheduled_check = app.root.after.call_args.args[1]
        pending.set_result(None)
        self.assertNotIn(pending, app._pending_futures)

        scheduled_check()

        app.controller.close.assert_called_once_with()
        app.root.destroy.assert_called_once_with()
        app.root.after.assert_called_once()

    def test_running_automation_keeps_shutdown_polling_until_idle(self) -> None:
        app = _app_for_shutdown(automation_alive=True)

        app._finish_shutdown_when_idle()

        app.root.after.assert_called_once()
        app.controller.close.assert_not_called()
        app.root.destroy.assert_not_called()

        scheduled_check = app.root.after.call_args.args[1]
        app.automation_runtime.is_alive = False
        scheduled_check()

        app.controller.close.assert_called_once_with()
        app.root.destroy.assert_called_once_with()
        app.root.after.assert_called_once()


if __name__ == "__main__":
    unittest.main()
