from __future__ import annotations

from concurrent.futures import Future
from datetime import datetime, timezone
from threading import Event, Lock
from types import SimpleNamespace

import super_brain.app as app_module
from super_brain.automation_gui import AutomationCenterWindow
from super_brain.automation_rules_gui import AutomationRulesWindow
from super_brain.coordination import SchedulingWait
import super_brain.file_gui as file_gui_module
from super_brain.file_gui import FileWorkspaceWindow
import super_brain.settings_gui as settings_gui_module
from super_brain.quick_commands import QuickCommand, QuickCommandService
from super_brain.settings_gui import SettingsCenterWindow
from super_brain.ui_preferences import (
    DEFAULT_PREFERENCES, UIPreferences, load_preferences, save_preferences,
)
from super_brain.workflow_gui import WorkflowCenterWindow


class FakeVar:
    def __init__(self, value=""):
        self.value = value

    def set(self, value):
        self.value = value

    def get(self):
        return self.value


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


def test_settings_focus_from_descendant_does_not_rebuild_focused_control():
    window = SettingsCenterWindow.__new__(SettingsCenterWindow)
    window._closed = False
    window.window = object()
    refreshes = []
    window.refresh_state = lambda **kwargs: refreshes.append(kwargs)

    child = SimpleNamespace(winfo_toplevel=lambda: window.window)
    window._on_focus(SimpleNamespace(widget=child))
    assert refreshes == []

    window._on_focus(SimpleNamespace(widget=window.window))
    assert refreshes == [{"redraw": False}]


def test_appearance_changes_and_reset_persist_with_visible_feedback(tmp_path, monkeypatch):
    app = object.__new__(app_module.SuperBrainApp)
    app.ui_preferences_path = tmp_path / "ui-preferences.json"
    app.ui_preferences = DEFAULT_PREFERENCES
    app._dashboard_ready = False

    window = SettingsCenterWindow.__new__(SettingsCenterWindow)
    window._preferences = DEFAULT_PREFERENCES
    window.window = object()
    window.status_var = FakeVar()
    window.on_preferences_change = lambda value: app._save_ui_preferences(value)
    refreshes = []

    def refresh_state(*, redraw=True):
        refreshes.append(redraw)
        window._preferences, notice = load_preferences(app.ui_preferences_path)
        window.status_var.set(notice or "状态已刷新")

    window.refresh_state = refresh_state
    window._change_preference("theme", FakeVar("深色"))
    saved, _notice = load_preferences(app.ui_preferences_path)
    assert saved.theme == "dark"
    assert window.status_var.value == "界面主题已保存为深色。"

    window._change_preference("density", FakeVar("紧凑"))
    saved, _notice = load_preferences(app.ui_preferences_path)
    assert saved.theme == "dark"
    assert saved.density == "compact"
    assert window.status_var.value == "内容密度已保存为紧凑。"
    assert refreshes == [False, False]

    prompts = []
    monkeypatch.setattr(
        settings_gui_module.messagebox, "askyesno",
        lambda *args, **kwargs: prompts.append((args, kwargs)) or True,
    )
    warnings = []
    monkeypatch.setattr(
        settings_gui_module.messagebox, "showwarning",
        lambda *args, **kwargs: warnings.append(args),
    )
    window.reset_preferences()

    saved, _notice = load_preferences(app.ui_preferences_path)
    assert saved == DEFAULT_PREFERENCES
    assert prompts and prompts[0][1]["parent"] is window.window
    assert warnings == []
    assert window.status_var.value == "默认界面设置已恢复并保存。"
    assert refreshes[-1] is True


def test_quick_command_keyword_search_and_read_only_workflow_route():
    service = QuickCommandService.__new__(QuickCommandService)
    service._commands = (
        QuickCommand(
            command_id="quick.device.trends", name="历史趋势分析",
            purpose="查看本地 CPU 趋势", module="设备健康",
            aliases=("CPU 趋势",), action="device_trends",
        ),
    )
    service.last_search_intent = None

    assert [item.command_id for item in service.search("CPU 趋势")] == ["quick.device.trends"]
    assert service.search("不存在的关键词") == ()

    workflow_view = QuickCommand(
        command_id="intent:view_workflow|workflow:7", name="示例工作流",
        purpose="仅打开现有工作流查看", module="工作流", aliases=(),
        action="view_workflow", target_type="workflow", target_id="wf-7",
        enabled=False, route_intent="view_workflow",
    )
    routed = []
    app = object.__new__(app_module.SuperBrainApp)
    app.root = object()
    app._quick_command_service = SimpleNamespace(
        get=lambda command_id, *, refresh: workflow_view if command_id == workflow_view.command_id and refresh else None,
    )
    app.open_workflow_center = lambda **kwargs: routed.append(kwargs)

    assert app.activate_quick_command(workflow_view.command_id) is True
    assert routed == [{"select_workflow_id": "wf-7"}]
    assert "start_selected_workflow" not in routed[0]


def test_workflow_and_automation_center_default_open_does_not_start_tasks(monkeypatch):
    import super_brain.automation_rules_gui as automation_rules_gui_module
    import super_brain.workflow_gui as workflow_gui_module

    calls = []

    class ReadOnlyWindow:
        def __init__(self, *_args):
            calls.append("opened")
            self.window = SimpleNamespace(winfo_exists=lambda: True, lift=lambda: None)

        def close(self):
            calls.append("closed")

    monkeypatch.setattr(workflow_gui_module, "WorkflowCenterWindow", ReadOnlyWindow)
    monkeypatch.setattr(automation_rules_gui_module, "AutomationRulesWindow", ReadOnlyWindow)
    app = object.__new__(app_module.SuperBrainApp)
    app.root = object()
    app.workflow_service = object()
    app._submit_workflow = lambda _run_id: calls.append("submitted")
    app._workflow_window = None
    app.open_workflow_center()
    app._workflow_window.close()

    app._automation_rules_window = None
    app.automation_rule_service = object()
    app.automation_runtime = object()
    app.task_service = object()
    app.launcher = object()
    app._tracked_executor = object()
    app.open_automation_rules()
    app._automation_rules_window.close()

    assert calls == ["opened", "closed", "opened", "closed"]


def test_workflow_and_automation_window_close_releases_timers_and_toplevel():
    class Window:
        def __init__(self):
            self.cancelled = []
            self.destroyed = False

        def after_cancel(self, callback_id):
            self.cancelled.append(callback_id)

        def destroy(self):
            self.destroyed = True

        def winfo_exists(self):
            return True

    workflow_top = Window()
    workflow = WorkflowCenterWindow.__new__(WorkflowCenterWindow)
    workflow._closed = False
    workflow._poll_id = "workflow-poll"
    workflow.window = workflow_top
    workflow.close()
    assert workflow_top.cancelled == ["workflow-poll"]
    assert workflow_top.destroyed is True

    rules_top = Window()
    rules = AutomationRulesWindow.__new__(AutomationRulesWindow)
    rules._closed = False
    rules._poll_id = "rule-poll"
    rules._refresh_id = "rule-refresh"
    rules._active_future = Future()
    rules.window = rules_top
    rules.close()
    assert rules_top.cancelled == ["rule-poll", "rule-refresh"]
    assert rules._active_future is None
    assert rules_top.destroyed is True


def test_idle_shutdown_closes_controller_and_root_but_pending_work_waits():
    class Root:
        def __init__(self):
            self.after_calls = []
            self.destroyed = False

        def after(self, delay, callback):
            self.after_calls.append((delay, callback))
            return f"after-{len(self.after_calls)}"

        def destroy(self):
            self.destroyed = True

    def make_app(pending=(), automation_alive=False):
        app = object.__new__(app_module.SuperBrainApp)
        app._pending_futures_lock = Lock()
        app._pending_futures = set(pending)
        app.automation_runtime = SimpleNamespace(is_alive=automation_alive)
        app._shutdown_poll_id = "old-poll"
        app.root = Root()
        app.controller = SimpleNamespace(close=lambda: setattr(app, "controller_closed", True))
        return app

    idle = make_app()
    app_module.SuperBrainApp._finish_shutdown_when_idle(idle)
    assert idle.controller_closed is True
    assert idle.root.destroyed is True
    assert idle.root.after_calls == []

    for app in (make_app((Future(),)), make_app(automation_alive=True)):
        app_module.SuperBrainApp._finish_shutdown_when_idle(app)
        assert not hasattr(app, "controller_closed")
        assert app.root.destroyed is False
        assert len(app.root.after_calls) == 1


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
