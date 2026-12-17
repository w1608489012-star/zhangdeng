"""Read-only Windows system sampler, with explicit unavailable states elsewhere."""

from __future__ import annotations

import math
import platform
import sys
import time
from datetime import datetime, timezone

from .models import Sample


class WindowsSystemSampler:
    """Reads CPU, memory, and power through read-only Windows APIs.

    CPU frequency is read from the Windows Processor Information performance
    counter. If that counter is absent or invalid, frequency remains unavailable.
    """

    def __init__(self) -> None:
        self._previous_cpu_times: tuple[int, int, int] | None = None
        self._cpu_name = self._read_cpu_name()

    def reset(self) -> None:
        self._previous_cpu_times = None

    def sample(self) -> Sample:
        reasons: dict[str, str] = {}
        cpu_percent, cpu_reason = self._read_cpu_percent()
        frequency, frequency_reason = self._read_cpu_frequency_ghz()
        total_memory, memory_percent, memory_reason = self._read_memory()
        power, power_reason = self._read_power_state()
        if self._cpu_name is None:
            reasons["cpu_name"] = "无法从 Windows CPU 信息注册表项读取名称"
        if cpu_reason:
            reasons["cpu_percent"] = cpu_reason
        if frequency_reason:
            reasons["cpu_frequency_ghz"] = frequency_reason
        if memory_reason:
            reasons["memory"] = memory_reason
        if power_reason:
            reasons["power_state"] = power_reason
        return Sample(
            collected_at=datetime.now(timezone.utc),
            monotonic_seconds=time.monotonic(),
            cpu_name=self._cpu_name,
            cpu_percent=cpu_percent,
            cpu_frequency_ghz=frequency,
            memory_total_bytes=total_memory,
            memory_percent=memory_percent,
            power_state=power,
            unavailable_reasons=reasons,
        )

    def device_facts(self) -> dict[str, tuple[object, str]]:
        """Read static profile facts once on demand; never substitutes target specs."""
        facts: dict[str, tuple[object, str]] = {
            "operating_system": (f"{platform.system()} {platform.release()}", "Python platform API"),
            "architecture": (platform.machine(), "Python platform API"),
        }
        if self._cpu_name:
            facts["cpu_name"] = (
                self._cpu_name,
                r"Windows registry: HARDWARE\DESCRIPTION\System\CentralProcessor\0\ProcessorNameString",
            )
        total_memory, _, _ = self._read_memory()
        if total_memory is not None:
            facts["physical_memory_bytes"] = (total_memory, "Windows GlobalMemoryStatusEx")
        try:
            import winreg

            path = r"HARDWARE\DESCRIPTION\System\BIOS"
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path, 0, winreg.KEY_READ) as key:
                for fact_key, registry_value in (
                    ("manufacturer", "SystemManufacturer"),
                    ("system_model", "SystemProductName"),
                ):
                    try:
                        value, _ = winreg.QueryValueEx(key, registry_value)
                    except OSError:
                        continue
                    if str(value).strip():
                        facts[fact_key] = (str(value).strip(), f"Windows BIOS registry: {registry_value}")
        except (ImportError, OSError, ValueError):
            pass
        return facts

    @staticmethod
    def _read_cpu_name() -> str | None:
        try:
            import winreg

            key_path = r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path, 0, winreg.KEY_READ) as key:
                value, _ = winreg.QueryValueEx(key, "ProcessorNameString")
            return str(value).strip() or None
        except (ImportError, OSError, ValueError):
            return None

    def _read_cpu_percent(self) -> tuple[float | None, str | None]:
        if sys.platform != "win32":
            return None, "当前不是 Windows；CPU 使用率不可用"
        try:
            import ctypes
            from ctypes import wintypes

            class FILETIME(ctypes.Structure):
                _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]

                def as_int(self) -> int:
                    return (self.dwHighDateTime << 32) | self.dwLowDateTime

            idle, kernel, user = FILETIME(), FILETIME(), FILETIME()
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            get_system_times = kernel32.GetSystemTimes
            get_system_times.argtypes = [
                ctypes.POINTER(FILETIME), ctypes.POINTER(FILETIME), ctypes.POINTER(FILETIME)
            ]
            get_system_times.restype = wintypes.BOOL
            if not get_system_times(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
                return None, f"GetSystemTimes 读取失败（Windows 错误 {ctypes.get_last_error()}）"
            current = (idle.as_int(), kernel.as_int(), user.as_int())
            previous = self._previous_cpu_times
            self._previous_cpu_times = current
            if previous is None:
                return None, "等待下一次采样以计算 CPU 使用率"
            idle_delta = current[0] - previous[0]
            total_delta = (current[1] - previous[1]) + (current[2] - previous[2])
            if total_delta <= 0 or idle_delta < 0 or idle_delta > total_delta:
                return None, "CPU 计时器增量无效"
            value = (total_delta - idle_delta) * 100.0 / total_delta
            return min(100.0, max(0.0, value)), None
        except (AttributeError, OSError, ValueError) as exc:
            return None, f"Windows CPU 使用率读取失败：{exc}"

    @staticmethod
    def _read_cpu_frequency_ghz() -> tuple[float | None, str | None]:
        if sys.platform != "win32":
            return None, "当前不是 Windows；CPU 频率不可用"
        query = None
        try:
            import ctypes
            from ctypes import wintypes

            class ValueUnion(ctypes.Union):
                _fields_ = [("doubleValue", ctypes.c_double), ("longValue", ctypes.c_long),
                            ("largeValue", ctypes.c_longlong), ("ansiStringValue", ctypes.c_char_p),
                            ("wideStringValue", ctypes.c_wchar_p)]

            class CounterValue(ctypes.Structure):
                _fields_ = [("CStatus", wintypes.DWORD), ("value", ValueUnion)]

            pdh = ctypes.WinDLL("pdh", use_last_error=True)
            pdh.PdhOpenQueryW.argtypes = [
                wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p)
            ]
            pdh.PdhOpenQueryW.restype = wintypes.DWORD
            query_handle = ctypes.c_void_p()
            status = pdh.PdhOpenQueryW(None, 0, ctypes.byref(query_handle))
            if status != 0:
                return None, f"PDH 查询初始化失败（状态 0x{status & 0xFFFFFFFF:08X}）"
            query = query_handle
            add_counter = getattr(pdh, "PdhAddEnglishCounterW", None)
            if add_counter is None:
                return None, "系统不支持英文性能计数器接口"
            add_counter.argtypes = [
                ctypes.c_void_p, wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p)
            ]
            add_counter.restype = wintypes.DWORD
            counter = ctypes.c_void_p()
            status = add_counter(
                query, r"\Processor Information(_Total)\Processor Frequency", 0,
                ctypes.byref(counter),
            )
            if status != 0:
                return None, f"CPU 频率性能计数器不可用（状态 0x{status & 0xFFFFFFFF:08X}）"
            pdh.PdhCollectQueryData.argtypes = [ctypes.c_void_p]
            pdh.PdhCollectQueryData.restype = wintypes.DWORD
            status = pdh.PdhCollectQueryData(query)
            if status != 0:
                return None, f"CPU 频率采集失败（状态 0x{status & 0xFFFFFFFF:08X}）"
            result = CounterValue()
            pdh.PdhGetFormattedCounterValue.argtypes = [
                ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
                ctypes.POINTER(CounterValue),
            ]
            pdh.PdhGetFormattedCounterValue.restype = wintypes.DWORD
            status = pdh.PdhGetFormattedCounterValue(
                counter, 0x00000200, None, ctypes.byref(result)
            )  # PDH_FMT_DOUBLE
            if status != 0 or result.CStatus not in (0, 1):
                return None, f"CPU 频率读数无效（状态 0x{result.CStatus:08X}）"
            ghz = result.value.doubleValue / 1000.0  # Windows counter unit: MHz
            if not math.isfinite(ghz) or not 0.1 <= ghz <= 10.0:
                return None, "CPU 频率性能计数器返回超出合理范围的数值"
            return ghz, None
        except (AttributeError, OSError, ValueError, TypeError) as exc:
            return None, f"Windows CPU 频率读取失败：{exc}"
        finally:
            if query:
                try:
                    pdh.PdhCloseQuery.argtypes = [ctypes.c_void_p]
                    pdh.PdhCloseQuery.restype = wintypes.DWORD
                    pdh.PdhCloseQuery(query)
                except (NameError, AttributeError, OSError, UnboundLocalError):
                    pass

    @staticmethod
    def _read_memory() -> tuple[int | None, float | None, str | None]:
        if sys.platform != "win32":
            return None, None, "当前不是 Windows；物理内存指标不可用"
        try:
            import ctypes
            from ctypes import wintypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            status = MEMORYSTATUSEX()
            status.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            function = kernel32.GlobalMemoryStatusEx
            function.argtypes = [ctypes.POINTER(MEMORYSTATUSEX)]
            function.restype = wintypes.BOOL
            if not function(ctypes.byref(status)):
                return None, None, f"GlobalMemoryStatusEx 读取失败（Windows 错误 {ctypes.get_last_error()}）"
            if status.ullTotalPhys <= 0 or not 0 <= status.dwMemoryLoad <= 100:
                return None, None, "Windows 物理内存读数无效"
            return int(status.ullTotalPhys), float(status.dwMemoryLoad), None
        except (AttributeError, OSError, ValueError) as exc:
            return None, None, f"Windows 物理内存读取失败：{exc}"

    @staticmethod
    def _read_power_state() -> tuple[str, str | None]:
        if sys.platform != "win32":
            return "unknown", "当前不是 Windows；电源状态不可用"
        try:
            import ctypes
            from ctypes import wintypes

            class SYSTEM_POWER_STATUS(ctypes.Structure):
                _fields_ = [
                    ("ACLineStatus", wintypes.BYTE), ("BatteryFlag", wintypes.BYTE),
                    ("BatteryLifePercent", wintypes.BYTE), ("SystemStatusFlag", wintypes.BYTE),
                    ("BatteryLifeTime", wintypes.DWORD), ("BatteryFullLifeTime", wintypes.DWORD),
                ]

            status = SYSTEM_POWER_STATUS()
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            function = kernel32.GetSystemPowerStatus
            function.argtypes = [ctypes.POINTER(SYSTEM_POWER_STATUS)]
            function.restype = wintypes.BOOL
            if not function(ctypes.byref(status)):
                return "unknown", f"GetSystemPowerStatus 读取失败（Windows 错误 {ctypes.get_last_error()}）"
            if status.ACLineStatus == 1:
                return "plugged_in", None
            if status.ACLineStatus == 0:
                return "unplugged", None
            return "unknown", "Windows 未提供有效的交流电源状态"
        except (AttributeError, OSError, ValueError) as exc:
            return "unknown", f"Windows 电源状态读取失败：{exc}"


class UnavailableSystemSampler:
    """Non-Windows fallback; never substitutes guessed hardware readings."""

    def reset(self) -> None:
        pass

    def sample(self) -> Sample:
        reason = "V0.1 硬件采集仅支持 Windows；当前平台不提供 Windows API 数据"
        return Sample(
            collected_at=datetime.now(timezone.utc),
            monotonic_seconds=time.monotonic(),
            cpu_name=None,
            cpu_percent=None,
            cpu_frequency_ghz=None,
            memory_total_bytes=None,
            memory_percent=None,
            power_state="unknown",
            unavailable_reasons={
                "cpu_name": reason,
                "cpu_percent": reason,
                "cpu_frequency_ghz": reason,
                "memory": reason,
                "power_state": reason,
            },
        )

    def device_facts(self) -> dict[str, tuple[object, str]]:
        return {}


def create_system_sampler() -> WindowsSystemSampler | UnavailableSystemSampler:
    return WindowsSystemSampler() if sys.platform == "win32" else UnavailableSystemSampler()
