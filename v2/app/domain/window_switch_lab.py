"""Isolated and persistent-session window switching through V1 task services.

The synthetic mode uses only a fixed in-memory substitute. The explicitly
enabled persistent mode injects the registered-application Windows backend;
both paths keep full window identities in Python and expose opaque UI tokens.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import ntpath
import os
from pathlib import Path
import re
import sqlite3
import stat
import time
from typing import Any
from uuid import uuid4

from super_brain.window_service import (
    WINDOW_PERMISSION,
    WINDOW_SKILL_ID,
    WindowSwitchRequest,
    WindowSwitchService,
)
from super_brain.windowing import (
    WindowIdentity,
    WindowInfo,
    WindowListing,
    WindowSwitchResult,
    filter_and_sort_windows,
    identity_token,
    match_workspace_windows,
    same_window_identity,
    sanitize_window_title,
)


_MAX_WINDOWS = 40
_MAX_QUERY = 80
_MAX_HISTORY = 20
_PREVIEW_TTL_SECONDS = 60.0
_DIGEST = re.compile(r"^[0-9a-f]{64}$")

_SCENARIOS = (
    ("normal", "模拟前台确认"),
    ("foreground_activation_denied", "模拟前台切换被拒绝"),
    ("foreground_not_confirmed", "模拟前台未确认"),
    ("window_restore_failed", "模拟最小化窗口恢复失败"),
    ("stale_during_activation", "模拟操作前窗口身份变化"),
    ("window_target_binding_failed", "模拟目标绑定失败"),
    ("unknown_result", "模拟结果未知"),
    ("contradictory_result", "模拟矛盾回执"),
    ("partial_listing", "模拟部分枚举"),
    ("enumeration_failed", "模拟枚举失败"),
    ("window_disappeared", "模拟窗口消失"),
    ("identity_recycled", "模拟句柄或进程身份复用"),
)
_SCENARIO_IDS = {item[0] for item in _SCENARIOS}


@dataclass(frozen=True)
class _Entry:
    info: WindowInfo
    ui_token: str
    generation: int


class _FixedSyntheticWindowBackend:
    """Finite, in-memory substitute. It never invokes Win32 or enumerates the host."""

    def __init__(self, target_paths: dict[str, str]) -> None:
        path_a, path_b = target_paths["editor_a"], target_paths["editor_b"]
        self._base = (
            WindowInfo(WindowIdentity(4101, 5101, 6101, 7101, path_a, "SyntheticEditor"),
                       "Editor.exe", "合成窗口 · 研究文档", True, True, "可尝试模拟切换"),
            WindowInfo(WindowIdentity(4102, 5102, 6102, 7102, path_a, "SyntheticEditor"),
                       "Editor.exe", "合成窗口 · 研究文档", False, True, "可尝试模拟切换"),
            WindowInfo(WindowIdentity(4201, 5201, 6201, 7201, path_b, "SyntheticEditor"),
                       "Editor.exe", "合成窗口 · 研究文档", False, True, "可尝试模拟切换"),
            WindowInfo(WindowIdentity(4301, 5301, 6301, 7301, path_a, "SyntheticReadOnly"),
                       "Editor.exe", "合成窗口 · 只读不可操作", False, False, "合成样例不可操作"),
        )
        self.scenario = "normal"
        self._current = self._base
        self.enumeration_count = 0
        self._activation_identities: list[WindowIdentity] = []

    @property
    def activation_count(self) -> int:
        return len(self._activation_identities)

    def set_scenario(self, scenario: str) -> None:
        if scenario not in _SCENARIO_IDS:
            raise ValueError("窗口实验场景无效")
        self.scenario = scenario
        self._current = self._base
        if scenario == "identity_recycled":
            first = self._base[0]
            changed = WindowIdentity(
                first.identity.hwnd, first.identity.process_id + 100,
                first.identity.thread_id + 100, first.identity.process_created + 1,
                first.identity.executable_path, first.identity.class_name,
            )
            self._current = (WindowInfo(
                changed, first.application_name, first.title, first.minimized,
                first.operable, first.reason,
            ), *self._base[1:])

    def enumerate_windows(self) -> WindowListing:
        self.enumeration_count += 1
        if self.scenario == "enumeration_failed":
            return WindowListing((), False, 1, "固定实验替身报告枚举失败")
        if self.scenario == "partial_listing":
            return WindowListing(tuple(self._current[:2]), False, 2, "固定实验替身报告部分枚举")
        if self.scenario == "window_disappeared":
            return WindowListing(tuple(self._current[:-1]), True, 0, "固定实验替身隐藏一个样例窗口")
        return WindowListing(tuple(self._current), True, 0, "")

    def current_window(self, identity: WindowIdentity) -> WindowInfo | None:
        """Revalidate a fixed sample without counting this as a new enumeration."""
        if self.scenario == "enumeration_failed":
            return None
        rows = self._current[:2] if self.scenario == "partial_listing" else self._current
        if self.scenario == "window_disappeared":
            rows = rows[:-1]
        return next((row for row in rows if same_window_identity(identity, row.identity)
                     and row.operable), None)

    def activate_window(self, identity: WindowIdentity) -> WindowSwitchResult:
        self._activation_identities.append(identity)
        current = next((row for row in self._current
                        if row.identity.hwnd == identity.hwnd), None)
        if self.scenario == "stale_during_activation" and current is not None:
            changed = WindowIdentity(
                current.identity.hwnd, current.identity.process_id + 1,
                current.identity.thread_id, current.identity.process_created + 1,
                current.identity.executable_path, current.identity.class_name,
            )
            self._current = tuple(
                WindowInfo(changed, current.application_name, current.title,
                          current.minimized, current.operable, current.reason)
                if row.identity.hwnd == identity.hwnd else row for row in self._current
            )
            return WindowSwitchResult(False, "stale_window_identity", detail="固定替身检测到身份变化")
        if current is None or not same_window_identity(identity, current.identity):
            return WindowSwitchResult(False, "stale_window_identity", detail="固定替身检测到身份变化")
        if not current.operable:
            return WindowSwitchResult(False, "foreground_activation_denied", detail="固定替身样例不可操作")
        if self.scenario == "unknown_result":
            raise RuntimeError("synthetic-result-unknown")
        if self.scenario == "contradictory_result":
            return WindowSwitchResult(True, "foreground_activation_denied", False, False,
                                      "合成矛盾回执，仅用于核验 fail-closed")
        if self.scenario == "window_restore_failed" and current.minimized:
            return WindowSwitchResult(False, "window_restore_failed", detail="固定替身恢复失败")
        if self.scenario == "foreground_activation_denied":
            return WindowSwitchResult(False, "foreground_activation_denied", detail="固定替身拒绝")
        if self.scenario == "foreground_not_confirmed":
            return WindowSwitchResult(False, "foreground_not_confirmed", restored=current.minimized,
                                      detail="固定替身未确认前台")
        if self.scenario == "window_target_binding_failed":
            return WindowSwitchResult(False, "window_target_binding_failed", detail="固定替身目标绑定失败")
        return WindowSwitchResult(True, "foreground_confirmed", restored=current.minimized,
                                  foreground_confirmed=True, detail="固定替身确认")


class WindowSwitchLabAdapter:
    """Owns ephemeral UI tokens and delegates confirmed operations to V1 services."""

    def __init__(
        self, tasks, *, isolated_root: str | Path, fixture: dict[str, Any] | None,
        live_backend=None, application_adapter=None, workspace_core=None,
    ) -> None:
        self._live_mode = live_backend is not None
        self._tasks = tasks
        self._store = tasks.store
        self._root = Path(isolated_root).resolve(strict=True)
        self._application_adapter = application_adapter
        self._workspace_core = workspace_core
        self._fixture_root = None
        self._allowed_paths: dict[str, str] = {}
        self._fixture_target_ids: dict[int, str] = {}
        self._fixture_paths: dict[str, str] = {}
        self._fixture_workspace_ids: set[str] = set()
        self._fixture_workspace_targets: dict[str, int] = {}
        if self._live_mode:
            if (application_adapter is None or workspace_core is None
                    or not bool(getattr(workspace_core, "persistent_workspace_mode", False))
                    or getattr(workspace_core, "tasks", None) is not tasks):
                raise ValueError("真实窗口管理只允许接入 REALUSE04 的持久隔离会话")
            self._backend = live_backend
        else:
            if (not isinstance(fixture, dict) or not isinstance(fixture.get("target_paths"), dict)
                    or not isinstance(fixture.get("target_ids"), dict)
                    or not isinstance(fixture.get("workspace_ids"), (tuple, list))
                    or not isinstance(fixture.get("workspace_target_ids"), dict)):
                raise ValueError("隔离窗口样例未初始化；窗口功能保持关闭")
            self._fixture_root = Path(fixture.get("root", "")).resolve(strict=True)
            if self._fixture_root.parent != self._root or self._fixture_root.name != "synthetic-window-lab":
                raise ValueError("窗口实验目录不在固定合成根内")
            paths = {key: str(value) for key, value in fixture["target_paths"].items()}
            target_ids = dict(fixture["target_ids"])
            workspace_ids = {str(value) for value in fixture["workspace_ids"]}
            workspace_target_ids = {str(key): value for key, value in fixture["workspace_target_ids"].items()}
            if (set(paths) != {"editor_a", "editor_b"} or set(target_ids) != set(paths)
                    or len(workspace_ids) != 2 or set(workspace_target_ids) != workspace_ids
                    or any(type(value) is not int for value in target_ids.values())
                    or any(type(value) is not int for value in workspace_target_ids.values())
                    or set(workspace_target_ids.values()) != set(target_ids.values())):
                raise ValueError("固定窗口样例清单无效")
            self._allowed_paths = {os.path.normcase(os.path.normpath(value)): value for value in paths.values()}
            self._fixture_target_ids = {int(value): key for key, value in target_ids.items()}
            self._fixture_paths = paths
            self._fixture_workspace_ids = workspace_ids
            self._fixture_workspace_targets = workspace_target_ids
            self._verify_allowed_files()
            self._backend = _FixedSyntheticWindowBackend(paths)
        # Inject the selected backend explicitly. In live mode this is the V2
        # registered-app filter over the frozen V1 identity/activation service.
        self._service = WindowSwitchService(tasks, backend=self._backend)
        if self._service.backend is not self._backend:
            raise RuntimeError("指定窗口后端未被 V1 服务持有；窗口切换保持阻断")
        self._active = False
        self._closed = False
        self._generation = 0
        self._listing: WindowListing | None = None
        self._entries: dict[str, _Entry] = {}
        self._workspace_tokens: dict[str, str] = {}
        self._workspace_ids_by_token: dict[str, str] = {}
        self._workspace_rows: list[dict[str, object]] = []
        self._workspace_window_tokens: dict[str, set[str]] = {}
        self._active_workspace_id: str | None = None
        self._window_rows: list[dict[str, object]] = []
        self._query = ""
        self._selected_token = ""
        self._preview: dict[str, object] | None = None
        self._request: WindowSwitchRequest | None = None
        self._last_task_id = ""
        self._last_result: dict[str, str] = {}
        self._unresolved_reason = ""
        self._abandon_confirmed = False
        self._status = "尚未刷新真实运行窗口列表。" if self._live_mode else "尚未刷新合成窗口列表。"
        self._history_rows: list[dict[str, str]] = []
        self._history_truncated = False
        self._view_mode = "all"
        self.refresh_history()

    @property
    def enabled(self) -> bool:
        return not self._closed

    @property
    def live_mode(self) -> bool:
        return self._live_mode

    @property
    def status(self) -> str:
        return self._status

    @property
    def mode_notice(self) -> str:
        if self._live_mode:
            return ("仅在用户按下刷新时，核验已登记应用的进程与窗口身份；标题只在匹配的登记应用后读取。"
                    "切换需逐次确认，并由 V1 检查 HWND、PID、进程创建时间、文件身份和前台回执。"
                    "不启动或关闭应用，不持续扫描。")
        return ("隔离实验启动时已通过 V1 服务预置两条合成应用登记/授权和工作空间记录；"
                "当前窗口列表仅来自固定 Python 替身。操作需要逐次确认，只记录隔离任务和模拟结果，"
                "不会调用真实桌面、窗口接口、进程或文件执行。")

    @property
    def scenario(self) -> str:
        return self._backend.scenario if not self._live_mode else "registered_windows"

    @property
    def scenario_options(self) -> list[dict[str, str]]:
        return [] if self._live_mode else [{"id": key, "label": label} for key, label in _SCENARIOS]

    @property
    def view_mode(self) -> str:
        return self._view_mode

    @property
    def query(self) -> str:
        return self._query

    @property
    def window_rows(self) -> list[dict[str, object]]:
        return [dict(row) for row in self._window_rows]

    @property
    def workspace_rows(self) -> list[dict[str, object]]:
        return [dict(row) for row in self._workspace_rows]

    @property
    def selected_token(self) -> str:
        return self._selected_token

    @property
    def selected_workspace_token(self) -> str:
        return self._workspace_tokens.get(self._active_workspace_id, "") if self._active_workspace_id else ""

    @property
    def selected(self) -> dict[str, object]:
        row = next((row for row in self._window_rows if row.get("token") == self._selected_token), None)
        return dict(row) if row else {}

    @property
    def preview(self) -> dict[str, str]:
        if self._preview is None:
            return {}
        return dict(self._preview["public"])

    @property
    def preview_open(self) -> bool:
        return self._preview is not None

    @property
    def history_rows(self) -> list[dict[str, str]]:
        return [dict(row) for row in self._history_rows]

    @property
    def history_truncated(self) -> bool:
        return self._history_truncated

    @property
    def history_notice(self) -> str:
        return "仅显示最近 20 条隔离窗口任务事实。" if self._history_truncated else ""

    @property
    def last_result(self) -> dict[str, str]:
        return dict(self._last_result)

    @property
    def listing_partial(self) -> bool:
        return bool(self._listing and (not self._listing.enumeration_ok or self._listing.skipped_unidentified))

    @property
    def listing_notice(self) -> str:
        if self._listing is None:
            return "尚未刷新；不会自动枚举。"
        if not self._listing.enumeration_ok or self._listing.skipped_unidentified:
            return "窗口身份清单不完整；未核验项目保持未知，当前列表不允许切换。"
        if len(self._entries) >= _MAX_WINDOWS:
            return "列表已达到安全展示上限。"
        if self._live_mode:
            return "仅显示与已登记应用身份匹配的窗口；标题在身份匹配后才读取。"
        return "当前显示固定合成窗口，不代表真实桌面运行状态。"

    @property
    def unresolved(self) -> bool:
        return bool(self._unresolved_reason)

    @property
    def close_prompt(self) -> str:
        return self._unresolved_reason

    @property
    def backend_activation_count(self) -> int:
        return self._backend.activation_count

    @property
    def enumeration_count(self) -> int:
        return int(getattr(self._backend, "enumeration_count", 0))

    def _verify_allowed_files(self) -> None:
        root = self._fixture_root
        if root is None:
            raise ValueError("真实应用目标不使用合成窗口根目录")
        try:
            root_facts = self._fixture_root.lstat()
            if (not stat.S_ISDIR(root_facts.st_mode)
                    or stat.S_ISLNK(root_facts.st_mode)
                    or int(getattr(root_facts, "st_file_attributes", 0)) & 0x400):
                raise ValueError("窗口实验根目录不是普通目录")
        except OSError as exc:
            raise ValueError("无法核对窗口实验根目录") from exc
        for canonical in self._allowed_paths:
            path = Path(self._allowed_paths[canonical])
            try:
                lexical = os.path.normcase(os.path.normpath(str(path.absolute())))
                if lexical != canonical or os.path.commonpath([str(root), str(path.absolute())]) != str(root):
                    raise ValueError("窗口合成目标越界")
                current = path
                while True:
                    facts = current.lstat()
                    attrs = int(getattr(facts, "st_file_attributes", 0))
                    if stat.S_ISLNK(facts.st_mode) or attrs & 0x400:
                        raise ValueError("窗口合成目标含链接")
                    if current == path:
                        if not stat.S_ISREG(facts.st_mode) or getattr(facts, "st_nlink", 1) != 1:
                            raise ValueError("窗口合成目标不是唯一普通文件")
                    elif not stat.S_ISDIR(facts.st_mode):
                        raise ValueError("窗口合成路径组件无效")
                    if current == root:
                        break
                    current = current.parent
                if os.path.normcase(os.path.normpath(str(path.resolve(strict=True)))) != canonical:
                    raise ValueError("窗口合成目标身份变化")
            except (OSError, RuntimeError) as exc:
                raise ValueError("无法核对固定窗口合成文件") from exc

    def _invalidate(self, *, clear_listing: bool = False) -> None:
        self._generation += 1
        self._preview = None
        self._selected_token = ""
        self._entries.clear()
        self._workspace_tokens.clear()
        self._workspace_ids_by_token.clear()
        self._workspace_window_tokens.clear()
        self._workspace_rows = []
        self._window_rows = []
        self._active_workspace_id = None
        if clear_listing:
            self._listing = None

    def set_page_active(self, active: bool) -> None:
        active = bool(active)
        if active == self._active:
            return
        self._active = active
        self._invalidate(clear_listing=not active)
        if self._live_mode:
            self._status = "已离开运行窗口页；本次选择和确认已失效。" if not active else "请显式刷新已登记应用的运行窗口。"
        else:
            self._status = "已离开运行窗口页；本次选择和确认已失效。" if not active else "请显式刷新合成窗口列表。"

    def set_scenario(self, scenario: str) -> None:
        if self._live_mode or self._closed or scenario not in _SCENARIO_IDS:
            self._status = "窗口实验场景无效；未刷新列表。"
            return
        if scenario == self._backend.scenario:
            return
        self._backend.set_scenario(scenario)
        self._invalidate(clear_listing=True)
        self._status = "固定替身场景已改变；旧列表和预览已失效，请重新刷新。"

    def set_view_mode(self, value: str) -> None:
        if value not in {"all", "workspaces"}:
            return
        self._view_mode = value

    def set_search_query(self, value: str) -> None:
        query = sanitize_window_title(str(value), _MAX_QUERY).strip()
        if query == self._query:
            return
        self._query = query
        self._preview = None
        self._selected_token = ""
        self._build_window_rows()
        self._status = "筛选条件已更新；请重新选择并预览窗口。"

    def refresh(self) -> bool:
        if self._closed or not self._active:
            self._status = "运行窗口页未激活；没有读取窗口列表。"
            return False
        self._invalidate(clear_listing=True)
        try:
            if self._live_mode:
                targets = self._application_adapter.window_target_snapshots()
                self._backend.set_targets(targets)
            else:
                self._verify_allowed_files()
            listing = self._service.enumerate_windows()
            if not self._live_mode:
                listing = self._filter_listing_to_allowlist(listing)
            self._listing = listing
            self._generation += 1
            if self._live_mode:
                self._build_live_workspace_rows()
            else:
                self._build_workspace_rows()
            self._build_window_rows()
            if self._live_mode:
                self._status = ("已登记应用窗口列表不完整；未核验项目保持未知，切换入口阻断。"
                                if self.listing_partial else "已登记应用窗口列表已按请求刷新。")
            else:
                self._status = ("合成窗口列表已刷新；列表不完整，匹配缺失项保持未知。"
                                if self.listing_partial else "合成窗口列表已刷新。")
            return True
        except Exception:
            self._listing = WindowListing((), False, 1, "窗口列表读取失败")
            self._status = "窗口列表读取失败；运行状态未知，没有尝试切换。"
            return False

    def _filter_listing_to_allowlist(self, listing: WindowListing) -> WindowListing:
        accepted: list[WindowInfo] = []
        for row in listing.windows[:_MAX_WINDOWS]:
            normalized = os.path.normcase(os.path.normpath(row.identity.executable_path))
            if normalized in self._allowed_paths and self._allowed_paths[normalized] == row.identity.executable_path:
                accepted.append(row)
        bounded = len(listing.windows) > _MAX_WINDOWS
        rejected = len(accepted) != len(listing.windows)
        safe = WindowListing(
            tuple(accepted), listing.enumeration_ok and not bounded and not rejected,
            listing.skipped_unidentified + int(bounded) + int(rejected),
            "固定列表截断、身份未列入白名单或部分不可核验" if bounded or rejected else listing.reason,
        )
        return safe

    def _build_workspace_rows(self) -> None:
        self._verify_allowed_files()
        listing = self._listing or WindowListing((), False, 1, "尚无窗口列表")
        raw_workspaces = self._service.workspaces.list_workspaces()
        safe_workspaces: list[dict[str, object]] = []
        by_id: dict[str, dict[str, object]] = {}
        for workspace in raw_workspaces[:100]:
            workspace_id = str(workspace.get("workspace_id", ""))
            if workspace_id not in self._fixture_workspace_ids:
                continue
            expected_workspace_target = self._fixture_workspace_targets[workspace_id]
            safe_items: list[dict[str, object]] = []
            items = workspace.get("items", [])
            if isinstance(items, list):
                for item in items[:30]:
                    if not isinstance(item, dict) or item.get("target_type") != "application":
                        continue
                    target_path = item.get("target_path")
                    normalized = os.path.normcase(os.path.normpath(str(target_path))) if isinstance(target_path, str) else ""
                    target_id = item.get("target_id")
                    # Resolve only against the two prevalidated fixture identities.
                    # A case-normalized lookup is needed on Windows, but the path
                    # passed to V1 is the trusted fixture spelling, never DB text.
                    fixture_key = (self._fixture_target_ids.get(target_id)
                                   if type(target_id) is int and target_id == expected_workspace_target else None)
                    expected_path = self._fixture_paths.get(fixture_key or "")
                    expected_normalized = (os.path.normcase(os.path.normpath(expected_path))
                                           if isinstance(expected_path, str) else "")
                    safe_path = expected_path if normalized and normalized == expected_normalized else None
                    safe_items.append({
                        "target_type": "application",
                        "display_name": sanitize_window_title(str(item.get("display_name", "合成应用")), 80),
                        "target_path": safe_path or "",
                    })
            safe_workspace = {
                "workspace_id": workspace_id,
                "name": sanitize_window_title(str(workspace.get("name", "合成工作空间")), 80),
                "enabled": bool(workspace.get("enabled")),
                "version": int(workspace.get("version", 0)),
                "items": safe_items,
            }
            safe_workspaces.append(safe_workspace)
            by_id[workspace_id] = safe_workspace

        matches = match_workspace_windows(safe_workspaces, listing)
        windows_for_workspace: dict[str, set[str]] = {}
        statuses_for_workspace: dict[str, list[str]] = {}
        for status in matches:
            windows_for_workspace.setdefault(status.workspace_id, set()).update(
                identity_token(row.identity) for row in status.windows
            )
            statuses_for_workspace.setdefault(status.workspace_id, []).append(status.status)

        self._workspace_rows = []
        self._workspace_tokens.clear()
        self._workspace_ids_by_token.clear()
        self._workspace_window_tokens.clear()
        for workspace_id, workspace in by_id.items():
            if not workspace["items"]:
                continue
            token = uuid4().hex
            self._workspace_tokens[workspace_id] = token
            self._workspace_ids_by_token[token] = workspace_id
            window_digests = windows_for_workspace.get(workspace_id, set())
            self._workspace_window_tokens[token] = window_digests
            status_values = statuses_for_workspace.get(workspace_id, [])
            if "present" in status_values:
                state, state_text = "present", "已在合成列表中"
            elif "unknown" in status_values:
                state, state_text = "unknown", "匹配状态未知"
            else:
                state, state_text = "not_found", "当前合成列表未匹配"
            self._workspace_rows.append({
                "token": token,
                "name": workspace["name"],
                "version": workspace["version"],
                "enabled": workspace["enabled"],
                "enabled_text": "已启用" if workspace["enabled"] else "已停用",
                "status": state,
                "status_text": state_text if listing.enumeration_ok and not listing.skipped_unidentified else "列表不完整 · 未知",
                "window_count": len(window_digests),
            })

    def _build_live_workspace_rows(self) -> None:
        """Bind runtime status to the saved workspace's full target IDs."""
        self._workspace_rows = []
        self._workspace_tokens.clear()
        self._workspace_ids_by_token.clear()
        self._workspace_window_tokens.clear()
        saved = getattr(getattr(self._workspace_core, "editor", None), "saved", None)
        if saved is None:
            return
        token = uuid4().hex
        self._workspace_tokens[str(saved.workspace_id)] = token
        self._workspace_ids_by_token[token] = str(saved.workspace_id)
        states = getattr(self._backend, "process_states", {})
        windows_by_target: dict[int, list[WindowInfo]] = {}
        for window in (self._listing.windows if self._listing else ()):
            target = self._backend.target_for_identity(window.identity)
            if target is not None:
                windows_by_target.setdefault(int(target["target_id"]), []).append(window)
        target_rows = {int(row["target_id"]): row
                       for row in self._application_adapter.window_target_snapshots()}
        summaries = []
        all_window_tokens: set[str] = set()
        for item in saved.items[:30]:
            if item.target_type != "application":
                continue
            target = target_rows.get(int(item.target_id))
            if target is None or not bool(target.get("available")):
                state, label = "unknown", "身份无法核验"
            else:
                state = str(states.get(int(item.target_id), "unknown"))
                labels = {
                    "not_running": "未运行", "process_no_window": "进程运行中 · 无可用窗口",
                    "window_available": "窗口可切换", "window_minimized": "窗口已最小化",
                    "unknown": "状态未知 · 切换受阻",
                }
                label = labels.get(state, "状态未知 · 切换受阻")
            related = windows_by_target.get(int(item.target_id), [])
            for row in related:
                all_window_tokens.add(identity_token(row.identity))
            summaries.append(f"{sanitize_window_title(item.display_name, 80)}：{label}")
        self._workspace_window_tokens[token] = all_window_tokens
        self._workspace_rows.append({
            "token": token, "name": sanitize_window_title(saved.name, 80),
            "version": int(saved.version), "enabled": bool(saved.enabled),
            "enabled_text": "已启用" if saved.enabled else "已停用",
            "status": "present" if all_window_tokens else "not_found",
            "status_text": "运行状态来自本次显式刷新；未启动或关闭任何应用",
            "window_count": len(all_window_tokens),
            "application_summary": "；".join(summaries) if summaries else "工作空间未包含应用目标",
        })

    def _build_window_rows(self) -> None:
        self._window_rows = []
        if self._listing is None:
            return
        info_rows = filter_and_sort_windows(self._listing.windows, self._query)
        if self._active_workspace_id is not None:
            token = self._workspace_tokens.get(self._active_workspace_id, "")
            digests = self._workspace_window_tokens.get(token, set())
            info_rows = tuple(row for row in info_rows if identity_token(row.identity) in digests)
        self._entries.clear()
        for info in info_rows[:_MAX_WINDOWS]:
            ui_token = uuid4().hex
            self._entries[ui_token] = _Entry(info, ui_token, self._generation)
            workspace_names = []
            digest = identity_token(info.identity)
            for workspace in self._workspace_rows:
                if digest in self._workspace_window_tokens.get(str(workspace["token"]), set()):
                    workspace_names.append(str(workspace["name"]))
            self._window_rows.append({
                "token": ui_token,
                "application_name": sanitize_window_title(info.application_name, 80),
                "title": sanitize_window_title(info.title, 120),
                "minimized": bool(info.minimized),
                "minimized_text": "最小化" if info.minimized else "当前可见",
                "operable": bool(info.operable) and not self.listing_partial,
                "operable_text": "可预览" if info.operable and not self.listing_partial else "不可操作或列表不完整",
                "workspace_labels": "、".join(workspace_names) if workspace_names else "未匹配工作空间",
                "selected": False,
            })

    def select_workspace(self, token: str) -> bool:
        workspace_id = self._workspace_ids_by_token.get(str(token))
        if not workspace_id:
            self._status = "工作空间选择已失效；请刷新后重试。"
            return False
        self._active_workspace_id = workspace_id
        self._preview = None
        self._selected_token = ""
        self._build_window_rows()
        self._status = "工作空间运行视图已筛选；未启动工作空间内的应用。"
        return True

    def show_all_windows(self) -> None:
        self._active_workspace_id = None
        self._preview = None
        self._selected_token = ""
        self._build_window_rows()

    def select_window(self, token: str) -> bool:
        if self._closed or not self._active or self._listing is None or self.listing_partial:
            self._status = "窗口列表不可用于选择或切换。"
            return False
        entry = self._entries.get(str(token))
        if entry is None or entry.generation != self._generation:
            self._status = "窗口选择已失效；请刷新列表。"
            return False
        if not entry.info.operable:
            self._status = (
                "该已登记应用窗口当前不可操作；没有创建任务。"
                if self._live_mode else "该固定窗口样例不可操作；没有创建任务。"
            )
            return False
        self._selected_token = entry.ui_token
        self._preview = None
        for row in self._window_rows:
            row["selected"] = row.get("token") == self._selected_token
        self._status = (
            "已选择完整身份绑定的已登记应用窗口；尚未创建任务。"
            if self._live_mode else "已选择一个完整身份绑定的合成窗口；尚未创建任务。"
        )
        return True

    def prepare_preview(self, token: str) -> bool:
        if self._closed or not self._active or self._unresolved_reason:
            self._status = self._unresolved_reason or "运行窗口页未激活；未创建预览。"
            return False
        if str(token) != self._selected_token:
            self._status = "选择令牌与当前窗口不一致；未创建预览。"
            return False
        entry = self._entries.get(self._selected_token)
        if entry is None or entry.generation != self._generation or self._listing is None or self.listing_partial:
            self._status = "窗口列表已失效或不完整；没有创建任务。"
            return False
        if not entry.info.operable or self._current_identity(entry.info.identity) is None:
            self._status = "窗口身份或可操作状态已变化；没有创建任务。"
            return False
        workspace_id = self._active_workspace_id
        workspace_version = None
        workspace_label = "全部窗口"
        if workspace_id is not None:
            workspace = self._store.workspace(workspace_id)
            if workspace is None or not bool(workspace["enabled"]):
                self._status = "所选工作空间已停用或不存在；没有创建预览。"
                return False
            workspace_version = int(workspace["version"])
            workspace_label = sanitize_window_title(str(workspace["name"]), 80)
            if identity_token(entry.info.identity) not in self._workspace_window_tokens.get(
                self._workspace_tokens.get(workspace_id, ""), set(),
            ):
                self._status = "窗口已不属于当前工作空间视图；没有创建预览。"
                return False
        confirmation = uuid4().hex
        self._preview = {
            "ui_token": confirmation,
            "identity": entry.info.identity,
            "generation": self._generation,
            "window_token": entry.ui_token,
            "workspace_id": workspace_id,
            "workspace_version": workspace_version,
            "workspace_label": workspace_label,
            "expires_at": time.monotonic() + _PREVIEW_TTL_SECONDS,
            "scenario": self._backend.scenario,
            "public": {
                "token": confirmation,
                "application_name": sanitize_window_title(entry.info.application_name, 80),
                "title": sanitize_window_title(entry.info.title, 120),
                "workspace_label": workspace_label,
                "minimized_text": (
                    "确认后可能恢复最小化窗口；仍须由 Windows 回读前台状态"
                    if self._live_mode and entry.info.minimized else
                    "将由固定替身模拟恢复后复核" if entry.info.minimized else "窗口当前未最小化"
                ),
                "notice": (
                    "确认后 V1 会写入隔离任务及一次性授权，再核验当前完整窗口身份并请求 Windows 前台切换；"
                    "系统拒绝时如实反馈，不绕过限制。"
                    if self._live_mode else
                    "确认后会写入隔离任务与一次性授权记录，再调用固定替身；不会操作真实桌面。"
                ),
            },
        }
        self._status = "纯内存预览已生成；取消不会创建任务或写入审计。"
        return True

    def cancel_preview(self, token: str) -> bool:
        if self._preview is None or str(token) != str(self._preview["ui_token"]):
            self._status = "预览令牌已失效；未影响其他预览。"
            return False
        self._preview = None
        self._status = "预览已取消；没有创建 V1 任务或授权审计。"
        return True

    def confirm_switch(self, token: str) -> bool:
        preview = self._preview
        if preview is None or str(token) != str(preview["ui_token"]):
            self._status = "确认令牌已失效；未创建任务。"
            return False
        if (self._closed or not self._active or preview["generation"] != self._generation
                or preview["scenario"] != self._backend.scenario
                or time.monotonic() > float(preview["expires_at"])):
            self._preview = None
            self._status = "窗口列表、场景或确认有效期已变化；旧确认失效。"
            return False
        entry = self._entries.get(str(preview["window_token"]))
        if entry is None or not same_window_identity(entry.info.identity, preview["identity"]):
            self._preview = None
            self._status = "窗口身份已变化；旧确认失效。"
            return False
        if self._current_identity(preview["identity"]) is None:
            self._preview = None
            self._status = "固定窗口替身已不再识别原身份；没有调用替身。"
            return False
        if preview["workspace_id"] is not None:
            workspace = self._store.workspace(str(preview["workspace_id"]))
            if (workspace is None or not bool(workspace["enabled"])
                    or int(workspace["version"]) != int(preview["workspace_version"])):
                self._preview = None
                self._status = "工作空间版本或状态发生变化；旧确认失效。"
                return False

        if self._live_mode:
            return self._confirm_live_switch(preview)

        expected_digest = identity_token(preview["identity"])
        try:
            watermark = self._task_row_watermark()
        except Exception:
            watermark = None
        try:
            request = self._service.prepare_switch(preview["identity"], user_confirmed=True)
        except Exception:
            self._preview = None
            task_id = None
            if watermark is not None:
                try:
                    task_id = self._task_created_after(watermark, expected_digest)
                except Exception:
                    task_id = None
            if task_id is not None:
                self._last_task_id = task_id
                facts = self._verify_task(task_id, expected_identity_token=expected_digest)
                if facts["state"] == "verified_denied":
                    self._last_result = {"state": facts["state"], "label": facts["label"]}
                    self._status = facts["label"]
                    self.refresh_history()
                    return False
            self._unresolved_reason = (
                "V1 确认阶段无法绑定准确任务；结果未知，已锁定后续操作。"
                "可只读核验或明确放弃本次临时实验记录。"
            )
            self._status = "确认阶段任务归属未知；没有重试，也没有调用窗口替身。"
            self.refresh_history()
            return False
        if request is None:
            self._preview = None
            task_id = None
            if watermark is not None:
                try:
                    task_id = self._task_created_after(watermark, expected_digest)
                except Exception:
                    task_id = None
            if task_id is not None:
                self._last_task_id = task_id
                facts = self._verify_task(task_id, expected_identity_token=expected_digest)
                if facts["state"] == "verified_denied":
                    self._last_result = {"state": facts["state"], "label": facts["label"]}
                    self._status = facts["label"]
                    self.refresh_history()
                    return False
            self._unresolved_reason = "V1 未返回请求且不能唯一绑定本次任务；后续切换保持锁定。"
            self._status = "V1 未返回本次请求；任务归属未知，没有调用窗口替身。"
            return False

        self._request = request
        task_id = str(request.authorization.task_id)
        self._last_task_id = task_id
        if (identity_token(request.target) != expected_digest
                or str(request.authorization.resource_id or "") != expected_digest
                or request.authorization.skill_id != WINDOW_SKILL_ID
                or request.authorization.permission != WINDOW_PERMISSION):
            self._unresolved_reason = "V1 请求、授权资源与当前完整窗口身份不一致；后续切换保持锁定。"
            self._preview = None
            self._status = "V1 请求目标无法绑定当前选择；没有调用窗口替身。"
            return False
        prepared = self._verify_task(
            task_id, expected_identity_token=expected_digest, request=request,
        )
        if prepared["state"] != "awaiting_execution":
            self._unresolved_reason = "V1 任务、事件、审计与当前完整选择不一致；已阻止窗口切换。"
            self._preview = None
            self._status = "V1 请求确认未能通过精确回读；没有调用窗口替身。"
            self.refresh_history()
            return False

        self._preview = None
        activation_before = self._backend.activation_count
        try:
            result = self._service.execute_switch(request)
        except Exception as exc:
            facts = self._verify_task(
                task_id, expected_identity_token=expected_digest, request=request,
            )
            activation_delta = self._backend.activation_count - activation_before
            if facts["state"] == "verified_execution_gate_denied" and activation_delta == 0:
                self._request = None
                self._unresolved_reason = ""
                self._last_result = {"state": facts["state"], "label": facts["label"]}
                self._status = facts["label"]
                self.refresh_history()
                return False
            try:
                from super_brain.coordination import SchedulingWait
            except ImportError:  # pragma: no cover
                SchedulingWait = ()
            if isinstance(exc, SchedulingWait) and facts["state"] == "awaiting_execution" and activation_delta == 0:
                self._unresolved_reason = (
                    "V1 协调门要求等待；没有自动重试或调用固定替身。"
                    "可明确取消未尝试请求，或确认放弃本次临时实验记录后退出。"
                )
                self._last_result = {"state": "awaiting_schedule", "label": "等待协调准入 · 尚未尝试"}
                self._status = self._last_result["label"]
                self.refresh_history()
                return False
            self._unresolved_reason = (
                "一次性授权消费后的任务结果未能确认；没有自动重试，后续操作已锁定。"
                "请只读核验当前隔离任务或明确放弃本次临时记录。"
            )
            self._status = "执行区间结果未知；没有自动重试。"
            self._last_result = {"state": "unknown", "label": "结果未知 · 操作已锁定"}
            self.refresh_history()
            return False

        marker_ok = self._record_simulation_marker(task_id, result, activation_before)
        facts = self._verify_task(
            task_id, expected_identity_token=expected_digest, request=request,
            expected_activation_before=activation_before,
        )
        if not marker_ok or facts["state"] not in {"verified_simulated_result", "verified_simulated_unknown"}:
            self._unresolved_reason = "模拟结果或任务/授权审计不能形成一致因果证据；后续操作已锁定。"
            state = "unknown"
            label = "结果未知 · 任务事实存在矛盾"
        else:
            state = str(facts["state"])
            label = str(facts["label"])
            if state == "verified_simulated_unknown":
                self._unresolved_reason = "固定替身结果未知；不得重试或宣称切换成功。后续操作已锁定。"
        self._last_result = {"state": state, "label": label}
        self._request = None
        self._status = label
        self.refresh_history()
        return state == "verified_simulated_result"

    def _confirm_live_switch(self, preview: dict[str, object]) -> bool:
        identity = preview["identity"]
        expected_digest = identity_token(identity)
        try:
            watermark = self._task_row_watermark()
        except Exception:
            self._preview = None
            self._status = "确认前无法核验任务边界；没有创建任务或调用 Windows。"
            return False
        self._preview = None
        try:
            request = self._service.prepare_switch(identity, user_confirmed=True)
        except Exception:
            task_id = None
            try:
                task_id = self._task_created_after(watermark, expected_digest)
            except Exception:
                pass
            if task_id is not None:
                facts = self._verify_live_task(task_id, expected_identity_token=expected_digest)
                self._last_task_id = task_id
                if facts["state"] == "verified_denied":
                    self._last_result = facts
                    self._status = facts["label"]
                    self.refresh_history()
                    return False
            self._unresolved_reason = "V1 确认结果无法唯一回读；真实窗口切换保持锁定。"
            self._last_result = {"state": "unknown", "label": self._unresolved_reason}
            self._status = self._unresolved_reason
            self.refresh_history()
            return False
        if request is None:
            self._unresolved_reason = "V1 未返回确认请求；任务身份未能核验，切换保持锁定。"
            self._last_result = {"state": "unknown", "label": self._unresolved_reason}
            self._status = self._unresolved_reason
            return False

        self._request = request
        task_id = str(request.authorization.task_id)
        self._last_task_id = task_id
        auth = request.authorization
        if (identity_token(request.target) != expected_digest
                or str(auth.resource_id or "") != expected_digest
                or auth.skill_id != WINDOW_SKILL_ID or auth.permission != WINDOW_PERMISSION):
            self._unresolved_reason = "V1 一次性授权与本次窗口完整身份不一致；后续切换保持锁定。"
            self._last_result = {"state": "unknown", "label": self._unresolved_reason}
            self._status = self._unresolved_reason
            return False
        prepared = self._verify_live_task(
            task_id, expected_identity_token=expected_digest, request=request,
        )
        if prepared["state"] != "awaiting_execution":
            self._unresolved_reason = "V1 任务、确认审计与窗口身份无法一致核验；没有切换窗口。"
            self._last_result = {"state": "unknown", "label": self._unresolved_reason}
            self._status = self._unresolved_reason
            self.refresh_history()
            return False

        before = self._backend.activation_count
        try:
            self._service.execute_switch(request)
        except Exception:
            # V1 may have consumed the one-time permit before the caller lost
            # the response. Never issue another request; read the same task.
            pass
        facts = self._verify_live_task(
            task_id, expected_identity_token=expected_digest, request=request,
            expected_activation_before=before,
        )
        state = str(facts["state"])
        if state == "verified_live_unknown":
            self._unresolved_reason = "Windows 前台切换结果未知；不重试，离页与关闭保持保护。"
            facts = {"state": state, "label": self._unresolved_reason}
        elif state not in {"verified_live_success", "verified_live_failure", "verified_denied"}:
            self._unresolved_reason = "V1 任务、事件或授权审计相互矛盾；窗口切换结果未知并已锁定。"
            facts = {"state": "unknown", "label": self._unresolved_reason}
        else:
            self._request = None
            self._unresolved_reason = ""
        self._last_result = facts
        self._status = str(facts["label"])
        self.refresh_history()
        return facts["state"] == "verified_live_success"

    def _verify_live_task(
        self, task_id: str, *, expected_identity_token: str | None = None,
        request: WindowSwitchRequest | None = None,
        expected_activation_before: int | None = None,
    ) -> dict[str, str]:
        try:
            task, events, audits = self._read_task_snapshot(task_id)
        except (OSError, sqlite3.Error, ValueError, RuntimeError):
            return {"state": "unknown", "label": "V1 窗口任务只读回读失败 · 未知"}
        if task is None:
            return {"state": "unknown", "label": "窗口任务事实缺失 · 未知"}
        target_path = str(task.get("target_path") or "")
        marker = target_path.removeprefix("window:")
        if (task.get("task_id") != task_id or task.get("skill_id") != WINDOW_SKILL_ID
                or task.get("origin") != "user" or task.get("target_id") is not None
                or not _DIGEST.fullmatch(marker)
                or (expected_identity_token is not None and marker != expected_identity_token)):
            return {"state": "unknown", "label": "任务未绑定当前完整窗口身份 · 未知"}
        if request is not None:
            auth = request.authorization
            if (str(auth.task_id) != task_id or str(auth.resource_id or "") != marker
                    or auth.skill_id != WINDOW_SKILL_ID or auth.permission != WINDOW_PERMISSION
                    or identity_token(request.target) != marker):
                return {"state": "unknown", "label": "V1 一次性授权目标不匹配 · 未知"}
        if not events or len(events) > 4 or len(audits) > 3:
            return {"state": "unknown", "label": "V1 任务事件或授权审计数量异常 · 未知"}
        if any(row.get("task_id") != task_id or row.get("skill_id") != WINDOW_SKILL_ID
               or row.get("permission") != WINDOW_PERMISSION or row.get("target_id") is not None
               for row in audits):
            return {"state": "unknown", "label": "窗口权限审计身份不匹配 · 未知"}
        audit_names = [str(row.get("action")) for row in audits]
        confirmation = [row for row in audits if row.get("action") == "window_switch_confirmation"]
        if len(confirmation) != 1 or self._decode_details(confirmation[0].get("details_json")) != {
                "operation": "activate_selected_window"}:
            return {"state": "unknown", "label": "窗口确认审计缺失或矛盾 · 未知"}
        event_names = [str(row.get("event_name")) for row in events]
        statuses = [(row.get("previous_status"), row.get("status")) for row in events]
        first = self._decode_details(events[0].get("details_json"))
        if (events[0].get("previous_status") is not None
                or events[0].get("status") != "awaiting_authorization"
                or events[0].get("event_name") != "window_switch_confirmation_requested"
                or not first or first.get("skill_id") != WINDOW_SKILL_ID
                or first.get("origin") != "user"
                or first.get("operation") != "activate_selected_window"):
            return {"state": "unknown", "label": "窗口任务初始事件不一致 · 未知"}
        if (task.get("status") == "failed" and confirmation[0].get("decision") == "denied"
                and task.get("authorization_decision") == "denied" and len(events) == 2
                and event_names[1] == "window_switch_authorization_denied"
                and statuses[1] == ("awaiting_authorization", "failed")
                and audit_names == ["window_switch_confirmation"]):
            details = self._decode_details(events[1].get("details_json"))
            if details == {"category": "window_permission_denied"}:
                return {"state": "verified_denied", "label": "V1 窗口权限拒绝 · 未尝试切换"}
        if task.get("status") == "cancelled":
            cancel = [row for row in audits if row.get("action") == "window_switch_cancel"]
            cancel_details = self._decode_details(cancel[0].get("details_json")) if len(cancel) == 1 else None
            if (confirmation[0].get("decision") == "approved"
                    and task.get("authorization_decision") == "denied"
                    and len(events) == 3 and statuses[2] == ("pending", "cancelled")
                    and event_names[2] == "window_switch_cancelled_before_activation"
                    and audit_names == ["window_switch_confirmation", "window_switch_cancel"]
                    and len(cancel) == 1 and cancel[0].get("decision") == "denied"
                    and cancel_details == {"operation": "activate_selected_window"}
                    and not task.get("execution_attempted_at_utc")):
                return {"state": "verified_cancelled_unattempted", "label": "已取消 · 未调用 Windows 窗口接口"}
            return {"state": "unknown", "label": "取消事件或审计矛盾 · 未知"}
        if (confirmation[0].get("decision") != "approved"
                or task.get("authorization_decision") != "approved"
                or len(events) < 2 or event_names[1] != "window_switch_approved"
                or statuses[1] != ("awaiting_authorization", "pending")):
            return {"state": "unknown", "label": "用户确认和任务状态不一致 · 未知"}
        if (len(events) == 2 and task.get("status") == "pending"
                and not task.get("execution_attempted_at_utc")
                and audit_names == ["window_switch_confirmation"]):
            return {"state": "awaiting_execution", "label": "V1 已批准 · 尚未尝试切换"}
        if (len(events) != 4 or statuses[2] != ("pending", "running")
                or event_names[2] != "local_operation_claimed"
                or task.get("execution_attempted_at_utc") is None or len(audits) != 2
                or audit_names != ["window_switch_confirmation", "execution_gate"]):
            return {"state": "unknown", "label": "V1 窗口执行链缺少关键事实 · 未知"}
        gate = audits[1]
        gate_details = self._decode_details(gate.get("details_json"))
        claim_details = self._decode_details(events[2].get("details_json"))
        if (gate.get("decision") != "approved" or gate_details != {"operation": "activate_selected_window"}
                or claim_details != {"permission": WINDOW_PERMISSION}):
            return {"state": "unknown", "label": "V1 一次性领取与执行门事实不一致 · 未知"}
        result = self._decode_details(task.get("result_json"))
        if not isinstance(result, dict) or not isinstance(result.get("category"), str):
            return {"state": "unknown", "label": "Windows 切换结果缺失 · 未知"}
        category = str(result["category"])
        details = self._decode_details(events[3].get("details_json")) if len(events) == 4 else None
        terminal = "completed" if category == "foreground_confirmed" else "failed"
        terminal_event = "local_operation_completed" if terminal == "completed" else "local_operation_failed"
        if (task.get("status") != terminal or statuses[3] != ("running", terminal)
                or event_names[3] != terminal_event or details != {"category": category}):
            return {"state": "unknown", "label": "Windows 切换结果与 SQLite 终态矛盾 · 未知"}
        if expected_activation_before is not None and self._backend.activation_count not in {
                expected_activation_before, expected_activation_before + 1}:
            return {"state": "unknown", "label": "窗口后端调用计数矛盾 · 未知"}
        if category == "foreground_confirmed":
            if not result.get("detail") or gate.get("decision") != "approved":
                return {"state": "unknown", "label": "前台成功回执缺少必要事实 · 未知"}
            return {"state": "verified_live_success", "label": "Windows 已回读确认目标窗口位于前台"}
        if category == "window_switch_result_unknown":
            return {"state": "verified_live_unknown", "label": "Windows 前台结果未知 · 已阻止重试"}
        if category not in {"foreground_activation_denied", "foreground_not_confirmed",
                            "window_restore_failed", "stale_window_identity",
                            "window_target_binding_failed", "windows_only"}:
            return {"state": "unknown", "label": "Windows 返回未识别状态 · 未知"}
        return {"state": "verified_live_failure", "label": "Windows 未确认前台切换 · 失败状态已回读"}

    def _record_simulation_marker(
        self, task_id: str, result: WindowSwitchResult, activation_before: int,
    ) -> bool:
        category = str(result.category)
        allowed = {
            "foreground_confirmed", "foreground_activation_denied", "foreground_not_confirmed",
            "window_restore_failed", "stale_window_identity", "window_switch_result_unknown",
            "window_target_binding_failed",
        }
        if category not in allowed:
            category = "window_switch_result_unknown"
        activation_after = self._backend.activation_count
        activation_delta = activation_after - activation_before
        decision = "unknown" if category == "window_switch_result_unknown" else "simulated"
        details = {
            "provenance": "fixed_synthetic_window_substitute",
            "category": category,
            "scenario": self._backend.scenario,
            "fake_backend_calls": activation_delta,
            "activation_count_before": activation_before,
            "activation_count_after": activation_after,
            "succeeded": bool(result.succeeded),
            "foreground_confirmed": bool(result.foreground_confirmed),
            "restored": bool(result.restored),
        }
        try:
            self._store.record_permission_decision(
                task_id=task_id, skill_id=WINDOW_SKILL_ID, permission=WINDOW_PERMISSION,
                target_id=None, action="v2_window_switch_simulation", decision=decision,
                reason="V2 fixed synthetic window substitute; never changed the real desktop.",
                details=details,
            )
            return True
        except Exception:
            facts = self._read_task_snapshot(task_id)
            _task, _events, audits = facts
            matching = [row for row in audits if row["action"] == "v2_window_switch_simulation"]
            return len(matching) == 1 and self._marker_matches(matching[0], details, decision)

    def _current_identity(self, identity: WindowIdentity) -> WindowInfo | None:
        if self._service.backend is not self._backend:
            return None
        if not self._live_mode:
            self._verify_allowed_files()
        return self._backend.current_window(identity)

    def refresh_workspace_runtime(self) -> list[dict[str, object]]:
        """Explicitly refresh saved workspace status without activating any app."""
        if not self._live_mode or self._closed or self._unresolved_reason:
            self._status = "持久工作空间运行状态不可刷新；未读取或操作窗口。"
            return []
        try:
            self._invalidate(clear_listing=True)
            self._backend.set_targets(self._application_adapter.window_target_snapshots())
            self._listing = self._service.enumerate_windows()
            self._generation += 1
            self._build_live_workspace_rows()
            self._build_window_rows()
            self._status = "已显式刷新当前已保存工作空间的应用运行及窗口状态；没有启动或关闭应用。"
            return self.workspace_rows
        except Exception:
            self._listing = WindowListing((), False, 1, "工作空间运行状态读取失败")
            self._workspace_rows = []
            self._status = "工作空间运行状态读取失败；结果保持未知。"
            return []

    def _task_row_watermark(self) -> int:
        return int(self._store.connection.execute(
            "SELECT COALESCE(MAX(rowid), 0) FROM tasks"
        ).fetchone()[0])

    def _task_created_after(self, watermark: int, expected_digest: str) -> str | None:
        rows = self._store.connection.execute(
            """SELECT task_id, skill_id, origin, target_path FROM tasks
                 WHERE rowid > ? ORDER BY rowid LIMIT 2""",
            (int(watermark),),
        ).fetchall()
        if (len(rows) != 1 or str(rows[0]["skill_id"]) != WINDOW_SKILL_ID
                or str(rows[0]["origin"]) != "user"
                or str(rows[0]["target_path"]) != f"window:{expected_digest}"):
            return None
        return str(rows[0]["task_id"])

    def _read_task_snapshot(self, task_id: str):
        path = Path(self._store.database_path).resolve(strict=True)
        connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=3.0)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("PRAGMA query_only = ON")
            connection.execute("PRAGMA busy_timeout = 3000")
            connection.execute("BEGIN")
            task = connection.execute(
                "SELECT * FROM tasks WHERE task_id = ? LIMIT 1", (task_id,),
            ).fetchone()
            if task is None:
                connection.rollback()
                return None, [], []
            events = connection.execute(
                """SELECT id, previous_status, status, event_name, occurred_at_utc, details_json
                     FROM task_events WHERE task_id = ? ORDER BY id LIMIT 9""",
                (task_id,),
            ).fetchall()
            audits = connection.execute(
                """SELECT id, task_id, skill_id, permission, target_id, action, decision,
                          occurred_at_utc, details_json
                     FROM permission_audit WHERE task_id = ? ORDER BY id LIMIT 9""",
                (task_id,),
            ).fetchall()
            connection.commit()
            return dict(task), [dict(row) for row in events], [dict(row) for row in audits]
        finally:
            connection.close()

    @staticmethod
    def _decode_details(value: object) -> dict[str, object] | None:
        try:
            result = json.loads(str(value))
        except (TypeError, ValueError, json.JSONDecodeError):
            return None
        return result if isinstance(result, dict) else None

    def _verify_task(
        self, task_id: str, *, expected_identity_token: str | None = None,
        request: WindowSwitchRequest | None = None,
        expected_activation_before: int | None = None,
    ) -> dict[str, str]:
        try:
            task, events, audits = self._read_task_snapshot(task_id)
        except (OSError, sqlite3.Error, ValueError, RuntimeError):
            return {"state": "unknown", "label": "任务一致快照不可读取 · 未知"}
        if task is None:
            return {"state": "unknown", "label": "任务记录缺失 · 未知"}
        target_path = str(task.get("target_path") or "")
        marker = target_path.removeprefix("window:")
        if (task.get("task_id") != task_id or task.get("skill_id") != WINDOW_SKILL_ID
                or task.get("origin") != "user" or task.get("target_id") is not None
                or not _DIGEST.fullmatch(marker)
                or (expected_identity_token is not None and marker != expected_identity_token)):
            return {"state": "unknown", "label": "任务目标或完整身份绑定异常 · 未知"}
        if request is not None:
            auth = request.authorization
            if (str(auth.task_id) != task_id or str(auth.resource_id or "") != marker
                    or auth.skill_id != WINDOW_SKILL_ID or auth.permission != WINDOW_PERMISSION
                    or identity_token(request.target) != marker):
                return {"state": "unknown", "label": "V1 请求、权限资源与完整窗口身份不一致 · 未知"}
        if not events or len(events) > 4 or len(audits) > 3:
            return {"state": "unknown", "label": "任务事件或授权审计数量异常 · 未知"}
        if any(row.get("task_id") != task_id or row.get("skill_id") != WINDOW_SKILL_ID
               or row.get("permission") != WINDOW_PERMISSION or row.get("target_id") is not None
               for row in audits):
            return {"state": "unknown", "label": "权限审计身份或目标不匹配 · 未知"}

        audit_names = [str(row.get("action")) for row in audits]
        confirmation_rows = [row for row in audits if row["action"] == "window_switch_confirmation"]
        if len(confirmation_rows) != 1:
            return {"state": "unknown", "label": "用户确认审计缺失或重复 · 未知"}
        confirmation = confirmation_rows[0]
        confirmation_details = self._decode_details(confirmation.get("details_json"))
        if confirmation_details != {"operation": "activate_selected_window"}:
            return {"state": "unknown", "label": "确认审计内容与窗口操作不一致 · 未知"}
        event_names = [str(row["event_name"]) for row in events]
        statuses = [(row.get("previous_status"), row.get("status")) for row in events]
        first_details = self._decode_details(events[0].get("details_json"))
        if (events[0]["previous_status"] is not None
                or events[0]["status"] != "awaiting_authorization"
                or events[0]["event_name"] != "window_switch_confirmation_requested"
                or not first_details or first_details.get("skill_id") != WINDOW_SKILL_ID
                or first_details.get("origin") != "user"
                or first_details.get("operation") != "activate_selected_window"):
            return {"state": "unknown", "label": "任务初始事件链异常 · 未知"}

        if task.get("status") == "failed" and confirmation.get("decision") == "denied":
            details = self._decode_details(events[1].get("details_json")) if len(events) == 2 else None
            if (len(events) == 2 and event_names[1] == "window_switch_authorization_denied"
                    and statuses[1] == ("awaiting_authorization", "failed")
                    and audit_names == ["window_switch_confirmation"]
                    and details == {"category": "window_permission_denied"}
                    and task.get("authorization_decision") == "denied"
                    and not task.get("execution_attempted_at_utc")):
                return {"state": "verified_denied", "label": "V1 授权拒绝 · 未调用固定替身"}
            return {"state": "unknown", "label": "授权拒绝记录矛盾 · 未知"}

        if task.get("status") == "cancelled":
            cancel_audits = [row for row in audits if row["action"] == "window_switch_cancel"]
            cancel_details = self._decode_details(cancel_audits[0].get("details_json")) if len(cancel_audits) == 1 else None
            if (confirmation.get("decision") == "approved"
                    and task.get("authorization_decision") == "denied"
                    and len(events) == 3 and statuses[2] == ("pending", "cancelled")
                    and event_names[2] == "window_switch_cancelled_before_activation"
                    and audit_names == ["window_switch_confirmation", "window_switch_cancel"]
                    and len(cancel_audits) == 1 and cancel_audits[0]["decision"] == "denied"
                    and cancel_details == {"operation": "activate_selected_window"}
                    and not task.get("execution_attempted_at_utc")):
                return {"state": "verified_cancelled_unattempted", "label": "已取消 · 未调用固定替身"}
            return {"state": "unknown", "label": "取消状态或审计矛盾 · 未知"}

        if (task.get("status") == "failed" and task.get("authorization_decision") == "denied"
                and len(events) == 3 and event_names[2] == "local_operation_execution_denied"
                and statuses[2] == ("pending", "failed") and len(audits) == 2
                and task.get("execution_attempted_at_utc")):
            denial_details = self._decode_details(events[2].get("details_json"))
            gate_details = self._decode_details(audits[1].get("details_json"))
            if (audit_names == ["window_switch_confirmation", "execution_gate"]
                    and confirmation.get("decision") == "approved"
                    and denial_details == {"category": "execution_gate_denied"}
                    and audits[1].get("action") == "execution_gate"
                    and audits[1].get("decision") == "denied" and gate_details == {}):
                return {"state": "verified_execution_gate_denied",
                        "label": "V1 执行门拒绝 · 已记录失败，未调用固定替身"}
            return {"state": "unknown", "label": "执行门拒绝审计矛盾 · 未知"}

        if (confirmation.get("decision") != "approved"
                or task.get("authorization_decision") != "approved"
                or len(events) < 2 or event_names[1] != "window_switch_approved"
                or statuses[1] != ("awaiting_authorization", "pending")):
            return {"state": "unknown", "label": "批准事实与任务状态不一致 · 未知"}
        if (len(events) == 2 and task.get("status") == "pending"
                and not task.get("execution_attempted_at_utc")):
            if audit_names == ["window_switch_confirmation"]:
                return {"state": "awaiting_execution", "label": "V1 已批准 · 尚未尝试"}
            return {"state": "unknown", "label": "等待执行审计存在额外记录 · 未知"}

        if (len(events) != 4 or statuses[2] != ("pending", "running")
                or event_names[2] != "local_operation_claimed"
                or task.get("execution_attempted_at_utc") is None or len(audits) != 3):
            return {"state": "unknown", "label": "一次性领取或结果事件缺失 · 未知"}
        claim_details = self._decode_details(events[2].get("details_json"))
        if not claim_details or claim_details != {"permission": WINDOW_PERMISSION}:
            return {"state": "unknown", "label": "领取事件权限不匹配 · 未知"}
        gate, marker_row = audits[1], audits[2]
        gate_details = self._decode_details(gate.get("details_json"))
        if (audit_names != ["window_switch_confirmation", "execution_gate", "v2_window_switch_simulation"]
                or gate.get("decision") != "approved" or gate_details != {"operation": "activate_selected_window"}):
            return {"state": "unknown", "label": "执行门或模拟审计顺序/内容异常 · 未知"}
        try:
            result = json.loads(str(task.get("result_json") or ""))
        except (ValueError, TypeError, json.JSONDecodeError):
            result = None
        if not isinstance(result, dict) or not isinstance(result.get("category"), str):
            return {"state": "unknown", "label": "任务结果无法读取 · 未知"}
        category = result["category"]
        marker_ok = self._marker_matches(marker_row, {
            "provenance": "fixed_synthetic_window_substitute",
            "category": category,
        }, "unknown" if category == "window_switch_result_unknown" else "simulated", partial=True)
        terminal_expected = "completed" if category == "foreground_confirmed" else "failed"
        event_expected = "local_operation_completed" if terminal_expected == "completed" else "local_operation_failed"
        terminal_details = self._decode_details(events[3].get("details_json"))
        if (task.get("status") != terminal_expected or events[3]["status"] != terminal_expected
                or events[3]["previous_status"] != "running" or event_names[3] != event_expected
                or terminal_details != {"category": category} or not marker_ok):
            return {"state": "unknown", "label": "任务终态与模拟结果不一致 · 未知"}
        marker_details = self._decode_details(marker_row.get("details_json"))
        if marker_details is None:
            return {"state": "unknown", "label": "替身回执缺失 · 未知"}
        try:
            activation_before = int(marker_details.get("activation_count_before"))
            activation_after = int(marker_details.get("activation_count_after"))
            activation_delta = activation_after - activation_before
        except (TypeError, ValueError):
            return {"state": "unknown", "label": "替身调用计数无法核验 · 未知"}
        if ((expected_activation_before is not None and activation_before != expected_activation_before)
                or marker_details.get("fake_backend_calls") != 1 or activation_delta != 1
                or marker_details.get("succeeded") is not (category == "foreground_confirmed")
                or marker_details.get("foreground_confirmed") is not (category == "foreground_confirmed")
                or not isinstance(marker_details.get("restored"), bool)):
            return {"state": "unknown", "label": "替身回执与任务结果矛盾 · 未知"}
        if category == "window_switch_result_unknown":
            return {"state": "verified_simulated_unknown", "label": "固定替身结果未知 · 已阻止重试"}
        labels = {
            "foreground_confirmed": "模拟前台状态已确认 · 不代表真实窗口切换",
            "foreground_activation_denied": "模拟前台切换被拒绝 · 未绕过限制",
            "foreground_not_confirmed": "模拟结果未确认 · 不代表成功",
            "window_restore_failed": "模拟恢复失败 · 未确认前台",
            "stale_window_identity": "模拟检测到窗口身份变化 · 未作用于新身份",
            "window_target_binding_failed": "模拟目标绑定失败 · 未切换",
        }
        if category not in labels:
            return {"state": "unknown", "label": "模拟结果类别未知"}
        return {"state": "verified_simulated_result", "label": labels[category]}

    def _marker_matches(self, row: dict[str, object], expected: dict[str, object],
                        decision: str, *, partial: bool = False) -> bool:
        details = self._decode_details(row.get("details_json"))
        if (row.get("action") != "v2_window_switch_simulation"
                or row.get("decision") != decision):
            return False
        if details is None:
            return False
        return all(details.get(key) == value for key, value in expected.items()) and (
            partial or details.get("provenance") == "fixed_synthetic_window_substitute"
        )

    def refresh_history(self) -> None:
        rows = self._store.connection.execute(
            "SELECT task_id FROM tasks WHERE skill_id=? ORDER BY created_at_utc DESC, task_id DESC LIMIT ?",
            (WINDOW_SKILL_ID, _MAX_HISTORY + 1),
        ).fetchall()
        self._history_truncated = len(rows) > _MAX_HISTORY
        result = []
        for row in rows[:_MAX_HISTORY]:
            facts = (self._verify_live_task(str(row["task_id"])) if self._live_mode
                     else self._verify_task(str(row["task_id"])))
            result.append({"label": facts["label"], "verification": facts["state"]})
        self._history_rows = result

    def cancel_unattempted(self) -> bool:
        request = self._request
        if request is None:
            self._status = "没有可核验的一次性请求；未执行取消。"
            return False
        try:
            self._service.cancel_request(request)
        except Exception:
            pass
        facts = (self._verify_live_task(str(request.authorization.task_id)) if self._live_mode
                 else self._verify_task(request.authorization.task_id))
        if facts["state"] == "verified_cancelled_unattempted":
            self._request = None
            self._unresolved_reason = ""
            self._last_result = {"state": facts["state"], "label": facts["label"]}
            self._status = facts["label"]
            self.refresh_history()
            return True
        self._unresolved_reason = "未能核验 V1 是否在一次性领取前取消；后续切换保持锁定。"
        self._status = "取消结果未知；不会重试或调用固定替身。"
        return False

    def prepare_close(self) -> bool:
        if self._abandon_confirmed:
            return True
        if not self._unresolved_reason:
            return True
        # A close retry is a fresh, bounded read-only reconciliation. It cannot
        # erase an unresolved state or claim that a transition occurred.
        self.refresh_history()
        if self._live_mode and self._last_task_id:
            facts = self._verify_live_task(self._last_task_id)
            if facts["state"] in {"verified_live_success", "verified_live_failure", "verified_denied",
                                  "verified_cancelled_unattempted"}:
                self._request = None
                self._unresolved_reason = ""
                self._last_result = facts
                self._status = "已通过只读 SQLite 回读核实最终状态；可以安全关闭会话。"
                return True
        if self._request is not None:
            facts = self._verify_task(self._request.authorization.task_id)
            if facts["state"] == "verified_cancelled_unattempted":
                self._request = None
                self._unresolved_reason = ""
                self._last_result = {"state": facts["state"], "label": facts["label"]}
                self._status = "只读核验确认请求已在领取前取消。"
                return True
        self._status = "已重新只读核验隔离任务；状态仍未能解除，退出继续受保护。"
        return False

    def navigation_blocked(self) -> None:
        self._status = "存在未知或未尝试的窗口任务；先取消未尝试请求，或确认放弃实验记录后再离开。"

    def confirm_abandon(self) -> bool:
        if not self._unresolved_reason or self._live_mode:
            return False
        self._abandon_confirmed = True
        self._request = None
        self._status = "已确认放弃本次临时窗口任务事实；退出后隔离数据清理。"
        return True

    def close(self) -> None:
        if self._live_mode and self._unresolved_reason and not self.prepare_close():
            return
        self._active = False
        self._closed = True
        self._invalidate(clear_listing=True)


