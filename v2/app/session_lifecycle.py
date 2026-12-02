"""Single ordered shutdown coordinator for a composed V2 product session."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class LifecycleResult:
    success: bool
    state: str
    component: str = ""
    message: str = ""


class SessionLifecycleCoordinator:
    """Run close gates before cleanup, once per component and in a fixed order.

    The coordinator does not terminate child applications. A failed gate or
    cleanup leaves later resources open so their database/lock owners remain
    valid. Successfully completed idempotent cleanup steps are not repeated.
    """

    def __init__(self):
        self._checks: list[tuple[str, Callable[[], object]]] = []
        self._closers: list[tuple[str, Callable[[], object]]] = []
        self._closer_index = 0
        self._checks_prepared = False
        self._state = "running"
        self._last_result = LifecycleResult(True, self._state)

    @property
    def state(self) -> str:
        return self._state

    @property
    def last_result(self) -> LifecycleResult:
        return self._last_result

    def add_check(self, name: str, callback: Callable[[], object]) -> Callable[[], None]:
        return self._add(self._checks, name, callback)

    def add_closer(self, name: str, callback: Callable[[], object]) -> Callable[[], None]:
        return self._add(self._closers, name, callback)

    def prepare_close(self) -> LifecycleResult:
        """Run all close gates before any asynchronous or irreversible cleanup."""
        if self._state == "closed":
            return LifecycleResult(True, "closed")
        if self._state == "closing":
            return LifecycleResult(False, "closing", message="已有关闭操作正在执行。")
        self._state = "checking"
        self._checks_prepared = False
        for name, callback in tuple(self._checks):
            try:
                result = callback()
            except Exception:
                self._state = "blocked"
                self._last_result = LifecycleResult(
                    False, self._state, name, "关闭状态核验失败；资源保持打开。",
                )
                return self._last_result
            if result is False:
                self._state = "blocked"
                self._last_result = LifecycleResult(
                    False, self._state, name, "组件拒绝关闭；后续资源保持打开。",
                )
                return self._last_result
        self._checks_prepared = True
        self._state = "prepared"
        self._last_result = LifecycleResult(True, self._state)
        return self._last_result

    @staticmethod
    def _add(target, name: str, callback: Callable[[], object]) -> Callable[[], None]:
        if not name or not callable(callback):
            raise ValueError("生命周期组件需要名称及可调用处理器")
        if any(existing_name == name for existing_name, _ in target):
            raise ValueError(f"生命周期组件已登记：{name}")
        entry = (str(name), callback)
        target.append(entry)
        removed = False

        def unregister() -> None:
            nonlocal removed
            if removed:
                return
            removed = True
            if entry in target:
                target.remove(entry)

        return unregister

    def close(self) -> LifecycleResult:
        if self._state == "closed":
            return LifecycleResult(True, "closed")
        if self._state == "closing":
            return LifecycleResult(False, "closing", message="已有关闭操作正在执行。")
        if not self._checks_prepared:
            result = self.prepare_close()
            if not result.success:
                return result
        self._checks_prepared = False
        self._state = "closing"
        while self._closer_index < len(self._closers):
            name, callback = self._closers[self._closer_index]
            try:
                result = callback()
            except Exception:
                self._state = "blocked"
                self._last_result = LifecycleResult(
                    False, self._state, name, "资源关闭失败；未继续释放后续组件。",
                )
                return self._last_result
            if result is False:
                self._state = "blocked"
                self._last_result = LifecycleResult(
                    False, self._state, name, "资源所有者拒绝关闭；后续组件保持打开。",
                )
                return self._last_result
            self._closer_index += 1
        self._state = "closed"
        self._last_result = LifecycleResult(True, self._state)
        return self._last_result
