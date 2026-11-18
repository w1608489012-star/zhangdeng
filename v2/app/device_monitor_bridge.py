"""Qt bridge for explicit, foreground-only V1-backed device monitoring."""
from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject, Property, QTimer, Signal, Slot


def _default_sampler_factory():
    from super_brain.sampler import create_system_sampler

    return create_system_sampler()


class DeviceMonitorBridge(QObject):
    changed = Signal()

    def __init__(
        self,
        *,
        enabled: bool,
        database_path: Path | None,
        sampler_factory=None,
        sample_interval_seconds: int = 10,
        timer_interval_ms: int | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._enabled = bool(enabled)
        self._database_path = Path(database_path) if database_path is not None else None
        if self._enabled and self._database_path is None:
            raise ValueError("设备实验模式必须绑定临时隔离数据库")
        self._sampler_factory = sampler_factory or _default_sampler_factory
        self._sample_interval_seconds = int(sample_interval_seconds)
        if self._sample_interval_seconds < 1:
            raise ValueError("采样间隔必须为正整数秒")
        self._timer = QTimer(self)
        self._timer.setInterval(
            int(timer_interval_ms) if timer_interval_ms is not None
            else self._sample_interval_seconds * 1000
        )
        self._timer.timeout.connect(self._on_timeout)
        self._session = None
        self._state = "idle"
        self._status = ""
        self._profile_status = "尚未刷新设备档案。"
        self._profile_facts: list[dict[str, str]] = []
        self._last_sample_time = ""
        self._cpu_text = "等待采样"
        self._frequency_text = "等待采样"
        self._memory_text = "等待采样"
        self._memory_total_text = "等待采样"
        self._power_text = "等待采样"
        self._unavailable_summary = "尚无采样。"
        self._sample_count = 0
        self._last_sample_duration_ms = 0.0
        self._sample_in_progress = False
        self._closed = False
        if not self._enabled:
            self._status = "当前模式不会读取设备数据；需要显式启动隔离设备实验。"
        else:
            self._status = "设备实验已准备；尚未采样。点击“开始监测”后才读取本机指标。"

    @Property(bool, notify=changed)
    def enabled(self) -> bool:
        return self._enabled

    @Property(str, notify=changed)
    def modeNotice(self) -> str:
        if not self._enabled:
            return "默认演示与其它实验模式不会读取设备数据。"
        return (
            "本次设备实验只写入临时隔离数据库。开始或刷新后才调用本机只读接口；"
            "不读取个人目录、网络或序列号，不执行诊断、启动或文件操作。"
        )

    @Property(str, notify=changed)
    def statusSummary(self) -> str:
        if not self._enabled:
            return "当前会话未启用设备采样；演示模式不会自动读取本机状态。"
        if self._state == "idle":
            return "尚未开始监测。只有点击开始后才读取设备指标。"
        if self._state == "waiting":
            return "监测已开始，正在等待首个样本。"
        if self._state == "monitoring":
            if self._sample_count == 0:
                return "监测中，正在等待首个样本。"
            return f"监测中 · 最近样本 {self._last_sample_time}"
        if self._state == "paused":
            if self._sample_count:
                return f"已暂停 · 最近样本 {self._last_sample_time}；不会继续新增样本。"
            return "已暂停 · 尚无样本；不会继续新增采样。"
        if self._state == "failed":
            return self._status
        if self._state == "closed":
            return "设备采样会话已关闭。"
        return self._status

    @Property(str, notify=changed)
    def state(self) -> str:
        return self._state

    @Property(str, notify=changed)
    def status(self) -> str:
        return self._status

    @Property(bool, notify=changed)
    def monitoring(self) -> bool:
        return self._timer.isActive()

    @Property(bool, notify=changed)
    def timerActive(self) -> bool:
        return self._timer.isActive()

    @Property(int, notify=changed)
    def timerCount(self) -> int:
        # Exactly one QTimer belongs to this app-level bridge.
        return 1

    @Property(int, notify=changed)
    def intervalSeconds(self) -> int:
        return self._sample_interval_seconds

    @Property(int, notify=changed)
    def sampleCount(self) -> int:
        return self._sample_count

    @Property(float, notify=changed)
    def lastSampleDurationMs(self) -> float:
        return self._last_sample_duration_ms

    @Property(str, notify=changed)
    def lastSampleTime(self) -> str:
        return self._last_sample_time or "尚无采样"

    @Property(str, notify=changed)
    def cpuText(self) -> str:
        return self._cpu_text

    @Property(str, notify=changed)
    def frequencyText(self) -> str:
        return self._frequency_text

    @Property(str, notify=changed)
    def memoryText(self) -> str:
        return self._memory_text

    @Property(str, notify=changed)
    def memoryTotalText(self) -> str:
        return self._memory_total_text

    @Property(str, notify=changed)
    def powerText(self) -> str:
        return self._power_text

    @Property(str, notify=changed)
    def unavailableSummary(self) -> str:
        return self._unavailable_summary

    @Property(str, notify=changed)
    def profileStatus(self) -> str:
        return self._profile_status

    @Property("QVariantList", notify=changed)
    def profileFacts(self) -> list[dict[str, str]]:
        return list(self._profile_facts)

    def _ensure_session(self):
        if self._closed:
            raise RuntimeError("设备采样会话已关闭")
        if not self._enabled or self._database_path is None:
            raise RuntimeError("当前模式未启用设备采样")
        if self._session is None:
            from domain.device_monitor import DeviceMonitorSession

            self._session = DeviceMonitorSession(
                self._database_path,
                sampler_factory=self._sampler_factory,
                sample_interval_seconds=self._sample_interval_seconds,
            )
        return self._session

    @Slot()
    def startMonitoring(self) -> None:
        if not self._enabled:
            self._status = "当前模式未启用设备采样。"
            self.changed.emit()
            return
        if self._closed:
            self._state = "failed"
            self._status = "采样会话已经关闭；请重新启动应用。"
            self.changed.emit()
            return
        if self._timer.isActive():
            return
        try:
            self._ensure_session().start()
            self._state = "waiting" if self._sample_count == 0 else "monitoring"
            self._status = (
                f"监测已开始；首个样本预计在 {self._sample_interval_seconds} 秒内到达。"
                if self._sample_count == 0
                else f"监测已恢复；下次采样间隔约 {self._sample_interval_seconds} 秒。"
            )
            self._timer.start()
        except Exception as exc:
            self._state = "failed"
            self._status = f"无法开始本机采样：{type(exc).__name__}。"
            self._timer.stop()
        self.changed.emit()

    @Slot()
    def pauseMonitoring(self) -> None:
        self._timer.stop()
        if self._session is not None and not self._closed:
            try:
                self._session.pause()
                self._state = "paused"
                self._status = "监测已暂停；不会继续新增样本。"
            except Exception as exc:
                self._state = "failed"
                self._status = f"暂停采样时发生错误：{type(exc).__name__}。"
        self.changed.emit()

    @Slot()
    def refreshProfile(self) -> None:
        if not self._enabled:
            self._profile_status = "当前模式未启用设备档案读取。"
            self.changed.emit()
            return
        try:
            session = self._ensure_session()
            facts, inserted = session.refresh_automatic_facts()
            self._profile_facts = [
                {**fact, "source_label": self._source_label(fact["source"])}
                for fact in facts
            ]
            if inserted:
                self._profile_status = f"已读取并记录 {inserted} 项自动设备事实；来源与时间随记录保存。"
            elif facts:
                self._profile_status = "本次读取未发现变化；保留已记录的自动设备事实。"
            else:
                self._profile_status = "本次没有可保存的自动设备事实；未知项保持未知。"
        except Exception as exc:
            self._profile_status = f"设备档案刷新失败：{type(exc).__name__}；已有记录保留。"
        self.changed.emit()

    @Slot()
    def shutdown(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._timer.stop()
        if self._session is not None:
            try:
                self._session.close()
            finally:
                self._session = None
        self._state = "closed"
        self.changed.emit()

    @staticmethod
    def _source_label(source: str) -> str:
        value = str(source).casefold()
        if value.startswith("python platform api"):
            return "系统平台信息"
        if "globalmemorystatusex" in value:
            return "Windows 内存接口"
        if "registry" in value:
            return "Windows 本机登记信息"
        if "synthetic" in value or "合成" in value:
            return "合成测试来源"
        return "本机只读接口"

    def _on_timeout(self) -> None:
        if self._sample_in_progress or self._closed or not self._timer.isActive():
            return
        self._sample_in_progress = True
        started = time.perf_counter()
        try:
            session = self._ensure_session()
            sample = session.tick()
            if sample is None:
                return
            self._sample_count += 1
            self._last_sample_time = sample.collected_at.astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
            self._cpu_text = self._value(sample.cpu_percent, "%")
            self._frequency_text = self._value(sample.cpu_frequency_ghz, " GHz")
            self._memory_text = self._value(sample.memory_percent, "%")
            self._memory_total_text = self._memory_total(sample.memory_total_bytes)
            self._power_text = {
                "plugged_in": "已接通电源",
                "unplugged": "未接通电源",
                "unknown": "未知",
            }.get(sample.power_state, "未知")
            reasons = sample.unavailable_reasons
            fields = (
                ("cpu_percent", "CPU 使用率"),
                ("cpu_frequency_ghz", "CPU 频率"),
                ("memory", "内存"),
                ("power_state", "供电状态"),
            )
            self._unavailable_summary = "；".join(
                f"{label}：{reasons[key]}"
                for key, label in fields if reasons.get(key)
            ) or "本次样本未报告不可用项。"
            self._state = "monitoring" if self._timer.isActive() else "paused"
            self._status = (
                f"采样完成 · 间隔约 {self._sample_interval_seconds} 秒；"
                "采样状态不构成诊断结论。"
            )
        except Exception as exc:
            self._timer.stop()
            if self._session is not None and not self._closed:
                try:
                    self._session.pause()
                except Exception:
                    pass
            self._state = "failed"
            self._status = f"采样失败：{type(exc).__name__}；监测已停止。"
            self._unavailable_summary = "未能取得本次样本；请查看本机权限或系统 API 状态。"
        finally:
            self._last_sample_duration_ms = (time.perf_counter() - started) * 1000.0
            self._sample_in_progress = False
            self.changed.emit()

    @staticmethod
    def _value(value, suffix: str) -> str:
        return "不可用" if value is None else f"{float(value):.1f}{suffix}"

    @staticmethod
    def _memory_total(value) -> str:
        if value is None:
            return "不可用"
        return f"{int(value) / (1024 ** 3):.1f} GiB"
