from __future__ import annotations

from concurrent.futures import Future
from datetime import datetime, timezone
from threading import Event
from types import SimpleNamespace

import super_brain.app as app_module
from super_brain.automation_gui import AutomationCenterWindow
from super_brain.coordination import SchedulingWait
import super_brain.file_gui as file_gui_module
from super_brain.file_gui import FileWorkspaceWindow
from super_brain.ui_preferences import UIPreferences


class FakeVar:
    def __init__(self, value=""):
        self.value = value

    def set(self, value):
        self.value = value


class FakeWidget:
    def __init__(self):
        self.configurations = []

    def configure(self, **kwargs):
        self.configurations.append(kwargs)

    def delete(self, *_args):
        pass


class FakeListbox(FakeWidget):
    def __init__(self):
        super().__init__()
        self.items = []

    def delete(self, *_args):
        self.items.clear()

    def insert(self, _index, value):
        self.items.append(value)

    def selection_clear(self, *_args):
        pass


class FakeTree:
    def __init__(self, rows=()):
        self.rows = list(rows)
        self.values = {}
        self._next_id = 0

    def get_children(self):
        return tuple(self.rows)

    def delete(self, row_id):
        self.rows.remove(row_id)
        self.values.pop(row_id, None)

    def insert(self, _parent, _index, *, values):
        self._next_id += 1
        row_id = f"row-{self._next_id}"
        self.rows.append(row_id)
        self.values[row_id] = values
        return row_id


class FakeExecutor:
    def __init__(self, futures=()):
        self.futures = list(futures)
        self.submissions = []

    def submit(self, function, *args):
        self.submissions.append((function, args))
        return self.futures.pop(0)


def test_workspace_count_uses_the_returned_persisted_target_items():
    window = AutomationCenterWindow.__new__(AutomationCenterWindow)
    window.workspaces = SimpleNamespace(list_workspaces=lambda: [{
        "workspace_id": "synthetic-1",
        "name": "合成工作台",
        "enabled": True,
        "items": [{"target_id": 1}, {"target_id": 2}],
    }])
    window.workspace_list = FakeListbox()
    window._workspace_ids = []

    window.refresh_workspaces()

    assert window.workspace_list.items == ["启用｜合成工作台｜2 个启动目标"]


def test_new_workspace_shows_a_persistent_draft_status():
    window = AutomationCenterWindow.__new__(AutomationCenterWindow)
    window.workspace_list = FakeListbox()
    window.workspace_name = FakeVar("old")
    window.workspace_description = FakeVar("old")
    window._workspace_items = [("application", 1)]
    window._render_workspace_items = lambda: None
    window.status_var = FakeVar()

    window.new_workspace()

    assert window.workspace_name.value == ""
    assert window.workspace_description.value == ""
    assert window._workspace_items == []
    assert "草稿已就绪" in window.status_var.value


def test_clipboard_write_success_is_not_overwritten_by_preview_cleanup():
    window = AutomationCenterWindow.__new__(AutomationCenterWindow)
    window._clipboard_generation = 0
    window._active_kind = None
    window._clipboard_render_after = None
    window._clipboard_preview = None
    window.clipboard_text = FakeWidget()
    window.write_clipboard_button = FakeWidget()
    window.clipboard_info = FakeVar()

    window._finish_successful_future(
        "clipboard_write", {}, SimpleNamespace(succeeded=True, category="completed"),
    )

    assert window.clipboard_info.value == "剪贴板已更新；预览正文已从当前界面清除。"


def test_theme_callback_does_not_destroy_the_active_settings_window(monkeypatch):
    class FakeStyle:
        def configure(self, *_args, **_kwargs):
            pass

    refresh = FakeWidget()
    refresh.refresh_state = lambda: refresh.configurations.append({"refreshed": True})
    app = app_module.SuperBrainApp.__new__(app_module.SuperBrainApp)
    app.root = object()
    app.ui_preferences = UIPreferences(theme="dark", density="compact")
    app._quick_control_panel = None
    app._settings_window = refresh
    app.header_logo_label = None
    app.preferences_note_var = FakeVar()
    app.history_list = FakeWidget()

    monkeypatch.setattr(app_module.ttk, "Style", lambda _root: FakeStyle())
    monkeypatch.setattr(app_module, "apply_preferences", lambda *_args: None)
    monkeypatch.setattr(app_module, "apply_brand", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(app_module, "load_brand_image", lambda *_args, **_kwargs: None)

    app._apply_ui_preferences()

    assert refresh.configurations == []


def test_dashboard_custom_styles_follow_dark_theme_and_density():
    configured = {}

    class FakeStyle:
        def configure(self, name, **options):
            configured[name] = options

    app = app_module.SuperBrainApp.__new__(app_module.SuperBrainApp)
    app.ui_preferences = UIPreferences(theme="dark", density="compact")

    app._configure_dashboard_styles(FakeStyle())

    assert configured["SB.TFrame"]["background"] == "#18212f"
    assert configured["SB.Title.TLabel"]["foreground"] == "#e7edf5"
    assert configured["SB.Subdued.TLabel"]["background"] == "#18212f"
    assert configured["SB.Card.TLabelframe"]["padding"] == (5, 2)


def test_main_window_geometry_bounds_common_screen_and_scaled_coordinates():
    cases = (
        (1366, 768, "1220x672+73+48", (820, 520)),
        (1920, 1080, "1220x790+350+145", (820, 520)),
        (1092, 614, "1044x518+24+48", (820, 518)),
        (911, 512, "863x416+24+48", (820, 416)),
    )
    for width, height, expected_geometry, expected_minimum in cases:
        assert app_module.responsive_main_window_geometry(width, height) == (
            expected_geometry, expected_minimum,
        )


def test_permission_change_clears_results_and_cancels_active_search():
    window = FileWorkspaceWindow.__new__(FileWorkspaceWindow)
    window._results_generation = 2
    window._active_kind = "search"
    window._active_cancel = Event()
    window._waiting_request = None
    window.results = FakeTree(("old-result",))
    window._hits = {"old-result": r"C:\synthetic\one.txt"}
    window.result_status = FakeVar()

    window._invalidate_search_results("目录权限已变化；旧搜索结果已清除。")

    assert window._results_generation == 3
    assert window._active_cancel.is_set()
    assert window.results.rows == []
    assert window._hits == {}
    assert "旧搜索结果已清除" in window.result_status.value


def test_late_search_completion_after_permission_change_is_discarded():
    future = Future()
    future.set_result(SimpleNamespace(
        hits=[SimpleNamespace(name="stale.txt", extension=".txt", size=1,
                               modified_at_utc=None, path=r"C:\synthetic\stale.txt")],
        errors=(), total_matches=1, scanned_entries=1, skipped_links=0,
        truncated=False, cancelled=False,
    ))
    window = FileWorkspaceWindow.__new__(FileWorkspaceWindow)
    window._closed = False
    window._poll_id = "after-id"
    window._active_future = future
    window._active_kind = "search"
    window._active_task_id = "synthetic-task"
    window._active_request = object()
    window._active_cancel = Event()
    window._active_search_generation = 1
    window._results_generation = 2
    window._closing_after_task = False
    window._waiting_request = None
    window.cancel_button = FakeWidget()
    window.retry_button = FakeWidget()
    window.results = FakeTree()
    window._hits = {}
    window.result_status = FakeVar()
    window.refresh_plans = lambda: None

    window._poll()

    assert window.results.rows == []
    assert window._hits == {}
    assert "已丢弃" in window.result_status.value


def _waiting_search_window(*, search_generation=4, results_generation=4):
    future = Future()
    future.set_exception(SchedulingWait("合成调度资源繁忙"))
    task = {"status": "pending", "execution_attempted_at_utc": None}
    cancel_calls = []
    cancel_error = [None]

    def cancel_task(task_id):
        cancel_calls.append(task_id)
        if cancel_error[0] is not None:
            raise cancel_error[0]
        task["status"] = "cancelled"

    window = FileWorkspaceWindow.__new__(FileWorkspaceWindow)
    window._closed = False
    window._poll_id = "scheduled-poll"
    window._active_future = future
    window._active_kind = "search"
    window._active_task_id = "synthetic-search-task"
    window._active_request = SimpleNamespace(authorization=SimpleNamespace(task_id="synthetic-search-task"))
    window._active_cancel = Event()
    window._active_search_generation = search_generation
    window._results_generation = results_generation
    window._closing_after_task = False
    window._waiting_request = None
    window._waiting_cancel_uncertain_task_id = None
    window.cancel_button = FakeWidget()
    window.retry_button = FakeWidget()
    window.results = FakeTree()
    window._hits = {}
    window.result_status = FakeVar()
    window.refresh_plans = lambda: None
    window._schedule_poll = lambda: None
    window.store = SimpleNamespace(
        database_path="synthetic-only.db",
        get_task=lambda task_id: task if task_id == "synthetic-search-task" else None,
    )
    window.service = SimpleNamespace(
        sample_interval_seconds=0.01,
        cancel_task=cancel_task,
    )
    window.executor = FakeExecutor()
    return window, task, cancel_calls, cancel_error


def test_scheduling_wait_retry_restores_generation_and_displays_successful_search():
    window, _task, _cancel_calls, _cancel_error = _waiting_search_window()
    hit = SimpleNamespace(
        name="synthetic.txt",
        extension=".txt",
        size=12,
        modified_at_utc=datetime(2025, 1, 1, tzinfo=timezone.utc),
        path=r"C:\synthetic\synthetic.txt",
    )
    successful_future = Future()
    successful_future.set_result(SimpleNamespace(
        hits=[hit], errors=(), total_matches=1, scanned_entries=1,
        skipped_links=0, truncated=False, cancelled=False,
    ))
    window.executor = FakeExecutor([successful_future])

    window._poll()
    assert window._waiting_request[4] == 4

    window.retry_waiting()

    assert window._active_search_generation == 4
    window._poll()

    assert window.results.rows == ["row-1"]
    assert window._hits == {"row-1": r"C:\synthetic\synthetic.txt"}
    assert "匹配 1 项" in window.result_status.value


def test_permission_change_cancels_waiting_search_without_retrying_old_generation():
    window, task, cancel_calls, _cancel_error = _waiting_search_window()

    window._poll()
    assert window._waiting_request is not None

    window._invalidate_search_results("目录权限已变化；旧搜索结果已清除。")
    window.retry_waiting()

    assert cancel_calls == ["synthetic-search-task"]
    assert task["status"] == "cancelled"
    assert window._waiting_request is None
    assert window.executor.submissions == []
    assert "旧搜索结果已清除" in window.result_status.value


def test_failed_waiting_search_cancellation_keeps_task_id_and_blocks_retry():
    window, task, cancel_calls, cancel_error = _waiting_search_window()
    window._poll()
    cancel_error[0] = RuntimeError("synthetic cancellation failure")

    window._invalidate_search_results("目录权限已变化；旧搜索结果已清除。")
    window.retry_waiting()

    assert window._waiting_request[3] == "synthetic-search-task"
    assert window._waiting_cancel_uncertain_task_id == "synthetic-search-task"
    assert window.retry_button.configurations[-1] == {"state": "disabled"}
    assert window.cancel_button.configurations[-1] == {"state": "normal"}
    assert "状态未知" in window.result_status.value
    assert "synthetic-search-task" in window.result_status.value
    assert window.executor.submissions == []

    cancel_error[0] = None
    window.cancel_active()

    assert task["status"] == "cancelled"
    assert window._waiting_request is None
    assert window._waiting_cancel_uncertain_task_id is None
    assert cancel_calls == ["synthetic-search-task", "synthetic-search-task"]


def test_stale_scheduling_wait_with_cancel_failure_remains_traceable():
    window, _task, cancel_calls, cancel_error = _waiting_search_window(
        search_generation=3, results_generation=4,
    )
    cancel_error[0] = RuntimeError("synthetic cancellation failure")

    window._poll()

    assert window._waiting_request[3] == "synthetic-search-task"
    assert window._waiting_request[4] == 3
    assert window._waiting_cancel_uncertain_task_id == "synthetic-search-task"
    assert cancel_calls == ["synthetic-search-task"]
    assert "状态未知" in window.result_status.value
    assert "synthetic-search-task" in window.result_status.value


def test_close_keeps_window_open_when_waiting_task_cancellation_fails(monkeypatch):
    window, _task, _cancel_calls, cancel_error = _waiting_search_window()
    window._poll()
    cancel_error[0] = RuntimeError("synthetic cancellation failure")
    destroyed = []
    window._destroy = lambda: destroyed.append(True)
    window.window = object()
    monkeypatch.setattr(file_gui_module.messagebox, "showwarning", lambda *_args, **_kwargs: None)

    window.close()

    assert destroyed == []
    assert window._waiting_request[3] == "synthetic-search-task"
    assert "状态未知" in window.result_status.value


def test_close_preserves_task_status_when_finished_future_returns_scheduling_wait():
    # Exercise both the still-current and already-invalidated search generation.
    for search_generation, results_generation in ((4, 4), (3, 4)):
        window, _task, cancel_calls, cancel_error = _waiting_search_window(
            search_generation=search_generation,
            results_generation=results_generation,
        )
        cancel_error[0] = RuntimeError("synthetic cancellation failure")
        destroyed = []
        window._destroy = lambda: destroyed.append(True)

        # The Future is already done and carries SchedulingWait when close()
        # synchronously enters _poll().
        window.close()

        assert destroyed == []
        assert window._waiting_request[3] == "synthetic-search-task"
        assert window._waiting_cancel_uncertain_task_id == "synthetic-search-task"
        assert window._closing_after_task is False
        assert window.retry_button.configurations[-1] == {"state": "disabled"}
        assert window.cancel_button.configurations[-1] == {"state": "normal"}
        assert "状态未知" in window.result_status.value
        assert "synthetic-search-task" in window.result_status.value
        assert cancel_calls == ["synthetic-search-task"]
