"""Asynchronous application-close guard for device workers and lab resources."""
from __future__ import annotations

import time

from PySide6.QtCore import QObject, Property, QTimer, Signal


class DeferredDeviceShutdown(QObject):
    waitingTooLong = Signal()
    cleanupFailed = Signal(str)
    changed = Signal()

    def __init__(
        self, application, *, history_bridge, device_core04_bridge,
        close_resources, pause_sampling=None, parent=None, poll_interval_ms: int = 25,
        warn_after_seconds: float = 5.0, begin_resource_shutdown=None,
        resources_ready=None, preflight=None,
    ) -> None:
        super().__init__(parent)
        self.application = application
        self.history_bridge = history_bridge
        self.device_core04_bridge = device_core04_bridge
        self.close_resources = close_resources
        self.pause_sampling = pause_sampling or (lambda: None)
        self.begin_resource_shutdown = begin_resource_shutdown or (lambda: None)
        self.resources_ready = resources_ready or (lambda: True)
        self.preflight = preflight or (lambda: True)
        self.poll_interval_ms = max(10, int(poll_interval_ms))
        self.warn_after_seconds = max(0.1, float(warn_after_seconds))
        self._requested = False
        self._complete = False
        self._failed = False
        self._warned = False
        self._started_at = 0.0
        self._shutdown_steps = {
            "pause_sampling": False,
            "history": False,
            "device_core04": False,
            "resources": False,
        }
        self._timer = QTimer(self)
        self._timer.setInterval(self.poll_interval_ms)
        self._timer.timeout.connect(self._poll)

    @Property(bool, notify=changed)
    def complete(self) -> bool:
        return self._complete

    @Property(str, notify=changed)
    def state(self) -> str:
        if self._complete:
            return "complete"
        if self._failed:
            return "cleanup_failed"
        return "waiting" if self._requested else "idle"

    def request_shutdown(self) -> bool:
        if self._complete:
            return True
        if self._failed:
            self._failed = False
            self._warned = False
        if self._requested:
            return True
        try:
            allowed = self.preflight()
        except Exception:
            allowed = False
        if allowed is False:
            self._failed = True
            self._requested = False
            self.cleanupFailed.emit(
                "关闭核验未通过；后台服务尚未停止，隔离数据库与未完成草稿仍保留。处理阻断项后可重试。"
            )
            self.changed.emit()
            return False
        self._requested = True
        self._started_at = time.monotonic()
        # All close gates have passed. Begin each teardown action once; retries
        # after a later close failure resume from the first unfinished action.
        for key, callback in (
            ("pause_sampling", self.pause_sampling),
            ("history", self.history_bridge.shutdown),
            ("device_core04", self.device_core04_bridge.shutdown),
            ("resources", self.begin_resource_shutdown),
        ):
            if self._shutdown_steps[key]:
                continue
            try:
                callback()
            except Exception:
                self._failed = True
                self._requested = False
                self.cleanupFailed.emit(
                    "关闭过程中有后台服务未能完成停止；隔离数据库与草稿保留，已完成的清理步骤不会重复执行。"
                )
                self.changed.emit()
                return False
            self._shutdown_steps[key] = True
        self._timer.start()
        self.changed.emit()
        return True

    def _poll(self) -> None:
        if not self._requested or self._complete or self._failed:
            return
        if (self.history_bridge.shutdownComplete and self.device_core04_bridge.shutdownComplete
                and self.resources_ready()):
            self._timer.stop()
            try:
                if self.close_resources() is False:
                    raise RuntimeError("an isolated resource owner refused to close")
            except Exception:
                self._failed = True
                self._requested = False
                self.cleanupFailed.emit(
                    "部分后台服务已停止；仍未关闭的业务数据库与未完成草稿已保留。不可用服务不会继续报告为可用，请处理阻断项后重试。"
                )
                self.changed.emit()
                return
            self._complete = True
            self.changed.emit()
            QTimer.singleShot(0, self.application.quit)
            return
        if not self._warned and time.monotonic() - self._started_at >= self.warn_after_seconds:
            self._warned = True
            self.waitingTooLong.emit()
            self.changed.emit()

    def wait_bounded_and_close(self, timeout_ms: int = 250) -> bool:
        """For unexpected event-loop exits only; normal close is timer-polled."""
        if self._complete:
            return True
        if not self.request_shutdown():
            return False
        if self._complete:
            return True
        history_stopped = self.history_bridge.waitForShutdown(timeout_ms)
        core04_stopped = self.device_core04_bridge.waitForShutdown(timeout_ms)
        if not (history_stopped and core04_stopped and self.resources_ready()):
            return False
        try:
            if self.close_resources() is False:
                raise RuntimeError("an isolated resource owner refused to close")
        except Exception:
            self._timer.stop()
            self._failed = True
            self._requested = False
            self.cleanupFailed.emit(
                "部分后台服务已停止；仍未关闭的业务数据库与未完成草稿已保留。不可用服务不会继续报告为可用，请处理阻断项后重试。"
            )
            self.changed.emit()
            return False
        self._timer.stop()
        self._complete = True
        self.changed.emit()
        return True
