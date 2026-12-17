from __future__ import annotations

from concurrent.futures import Future
from concurrent.futures import ThreadPoolExecutor
import ast
import inspect
import textwrap
import pytest
from datetime import datetime, timezone
from threading import Event, Lock
from types import SimpleNamespace

import super_brain.app as app_module
import super_brain.automation_gui as automation_gui_module
from super_brain.automation_gui import AutomationCenterWindow
from super_brain.automation_rules_gui import AutomationRulesWindow
from super_brain.coordination import SchedulingWait
import super_brain.file_gui as file_gui_module
from super_brain.file_gui import FileWorkspaceWindow
import super_brain.settings_gui as settings_gui_module
import super_brain.quick_control_gui as quick_control_gui_module
import super_brain.window_gui as window_gui_module
from super_brain.quick_commands import QuickCommand, QuickCommandService
from super_brain.quick_control_gui import QuickControlPanel
from super_brain.settings_gui import SettingsCenterWindow
from super_brain.window_gui import WindowCenterWindow
from super_brain.ui_preferences import (
    DEFAULT_PREFERENCES, UIPreferences, configure_ui_styles, load_preferences,
    save_preferences, ui_palette,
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

    def delete(self, *row_ids):
        for row_id in row_ids:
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


class FakeAfterWindow:
    def __init__(self):
        self.callbacks = {}
        self.cancelled = []
        self.destroyed = False
        self._next_id = 0

    def after(self, _delay, callback):
        self._next_id += 1
        callback_id = f"after-{self._next_id}"
        self.callbacks[callback_id] = callback
        return callback_id

    def after_cancel(self, callback_id):
        self.cancelled.append(callback_id)
        self.callbacks.pop(callback_id, None)

    def destroy(self):
        self.destroyed = True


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
    window.status_var = FakeVar()

    window.refresh_workspaces()

    assert window.workspace_list.items == ["启用｜合成工作台｜2 个启动目标"]
    assert window.status_var.value == "已读取 1 个工作空间，共 2 个启动目标。"


def test_workspace_refresh_distinguishes_empty_workspace_from_no_workspaces():
    window = AutomationCenterWindow.__new__(AutomationCenterWindow)
    window.workspaces = SimpleNamespace(list_workspaces=lambda: [{
        "workspace_id": "synthetic-empty",
        "name": "空工作空间",
        "enabled": True,
        "items": [],
    }])
    window.workspace_list = FakeListbox()
    window._workspace_ids = []
    window.status_var = FakeVar()

    window.refresh_workspaces()

    assert window.workspace_list.items == ["启用｜空工作空间｜0 个启动目标"]
    assert window.status_var.value == "已读取 1 个工作空间，共 0 个启动目标。"

    window.workspaces.list_workspaces = lambda: []
    window.refresh_workspaces()

    assert window.workspace_list.items == []
    assert window._workspace_ids == []
    assert window.status_var.value == "当前没有已保存的工作空间。"


def test_workspace_refresh_failure_is_not_rendered_as_an_empty_list():
    window = AutomationCenterWindow.__new__(AutomationCenterWindow)
    window.workspaces = SimpleNamespace(
        list_workspaces=lambda: (_ for _ in ()).throw(RuntimeError("synthetic read error")),
    )
    window.workspace_list = FakeListbox()
    window.workspace_list.items = ["启用｜旧缓存｜1 个启动目标"]
    window._workspace_ids = ["synthetic-old"]
    window.status_var = FakeVar()

    window.refresh_workspaces()

    assert window.workspace_list.items == ["启用｜旧缓存｜1 个启动目标"]
    assert window._workspace_ids == ["synthetic-old"]
    assert "读取失败" in window.status_var.value
    assert "未更新" in window.status_var.value
    assert "0 个" not in window.status_var.value


def _workspace_check_window(executor, listing):
    window = WindowCenterWindow.__new__(WindowCenterWindow)
    window._closed = False
    window._listing = listing
    window._listing_generation = 7
    window._visible_windows = {}
    window._workspace_windows = {}
    window._enumeration_future = None
    window._workspace_check_future = None
    window._workspace_check_poll_id = None
    window._workspace_check_generation = 0
    window._workspace_check_listing_generation = None
    window._workspace_check_listing = None
    window._switch_future = None
    window._switch_request = None
    window._cancel_if_waiting = Event()
    window._poll_id = None
    window.window = FakeAfterWindow()
    window.status = FakeVar()
    window.workspace_tree = FakeTree()
    workspaces = [{
        "workspace_id": "synthetic-workspace",
        "name": "合成工作空间",
        "items": [{"target_type": "application", "target_path": r"C:\synthetic\app.exe"}],
    }]
    window.service = SimpleNamespace(
        workspaces=SimpleNamespace(list_workspaces=lambda: workspaces),
    )
    window.executor = executor
    return window


def test_workspace_window_matching_is_submitted_and_polled_without_blocking_ui(monkeypatch):
    future = Future()
    listing = object()
    executor = FakeExecutor([future])
    window = _workspace_check_window(executor, listing)
    calls = []

    def match(workspaces, submitted_listing):
        calls.append((workspaces, submitted_listing))
        return ()

    monkeypatch.setattr(window_gui_module, "match_workspace_windows", match)

    window.check_workspaces()

    assert calls == []
    assert executor.submissions == [(match, (window.service.workspaces.list_workspaces(), listing))]
    assert "正在按完整路径检查 1 个" in window.status.value
    assert window._workspace_check_future is future

    future.set_result(())
    window._watch_workspace_check(window._workspace_check_generation)

    assert window.status.value == "已按完整路径检查 0 个工作空间应用目标；不会自动启动未匹配的应用。"
    assert window.workspace_tree.rows == []
    assert calls == []


def test_slow_workspace_match_does_not_block_and_close_discards_its_result(monkeypatch):
    started = Event()
    release = Event()
    listing = object()

    def slow_match(_workspaces, _listing):
        started.set()
        if not release.wait(timeout=3):
            raise TimeoutError("synthetic match was not released")
        return ()

    monkeypatch.setattr(window_gui_module, "match_workspace_windows", slow_match)
    with ThreadPoolExecutor(max_workers=1) as executor:
        window = _workspace_check_window(executor, listing)
        window.check_workspaces()
        generation = window._workspace_check_generation

        assert started.wait(timeout=1)
        assert window.status.value.startswith("正在按完整路径检查")
        assert not window._workspace_check_future.done()
        pending_poll = window._workspace_check_poll_id

        window.close()
        release.set()
        assert window._workspace_check_future is None
        assert pending_poll in window.window.cancelled
        assert window.window.destroyed
        assert window.workspace_tree.rows == []
        window._watch_workspace_check(generation)
        assert window.workspace_tree.rows == []


def test_file_workspace_route_reuses_its_window_for_cross_window_permission_state():
    app = object.__new__(app_module.SuperBrainApp)
    calls = []
    app._file_workspace = SimpleNamespace(
        window=SimpleNamespace(
            winfo_exists=lambda: True,
            lift=lambda: calls.append("lift"),
        ),
    )

    app.open_file_workspace()

    assert calls == ["lift"]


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

        def map(self, *_args, **_kwargs):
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


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_dashboard_custom_styles_keep_card_inner_frames_on_surface(theme, monkeypatch):
    configured = {}

    class FakeStyle:
        def configure(self, name, **options):
            configured[name] = options

        def map(self, *_args, **_kwargs):
            pass

    app = app_module.SuperBrainApp.__new__(app_module.SuperBrainApp)
    app.root = object()
    app.ui_preferences = UIPreferences(theme=theme, density="compact")
    monkeypatch.setattr(app_module, "font_family_for", lambda _root: "Segoe UI")

    app._configure_dashboard_styles(FakeStyle())

    palette = ui_palette(app.ui_preferences)
    assert configured["SB.TFrame"]["background"] == palette["bg"]
    assert configured["SB.Card.TLabelframe"]["background"] == palette["surface"]
    assert configured["SB.CardInner.TFrame"]["background"] == palette["surface"]
    assert configured["SB.Body.TLabel"]["background"] == palette["surface"]
    assert configured["SB.Title.TLabel"]["foreground"] == palette["fg"]
    assert configured["SB.Subdued.TLabel"]["background"] == palette["bg"]
    assert configured["SB.Muted.TLabel"]["font"][1] == 10
    assert configured["SB.Card.TLabelframe"]["padding"] == (5, 2)

    source = ast.parse(textwrap.dedent(inspect.getsource(app_module.SuperBrainApp._build_widgets)))
    runtime_frames = [
        node for node in ast.walk(source)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "ttk"
        and node.func.attr == "Frame"
        and node.args
        and isinstance(node.args[0], ast.Name)
        and node.args[0].id == "runtime"
    ]
    assert runtime_frames
    assert all(
        next(keyword.value.value for keyword in node.keywords if keyword.arg == "style")
        == "SB.Home.Inner.TFrame"
        for node in runtime_frames
    )


def test_file_authorization_toolbar_uses_two_full_width_sibling_rows():
    source = ast.parse(textwrap.dedent(inspect.getsource(FileWorkspaceWindow._build)))
    frame_parents = {}
    full_width_rows = set()
    for node in ast.walk(source):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            target_names = [item.id for item in node.targets if isinstance(item, ast.Name)]
            call = node.value
            if (target_names and isinstance(call.func, ast.Attribute)
                    and isinstance(call.func.value, ast.Name)
                    and call.func.value.id == "ttk" and call.func.attr == "Frame"
                    and call.args and isinstance(call.args[0], ast.Name)):
                frame_parents[target_names[0]] = call.args[0].id
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "pack" and isinstance(node.func.value, ast.Name)
                and node.func.value.id in {"directory_row", "permission_actions"}
                and any(keyword.arg == "fill" and isinstance(keyword.value, ast.Constant)
                        and keyword.value.value == "x" for keyword in node.keywords)):
            full_width_rows.add(node.func.value.id)
    assert frame_parents["directory_row"] == "roots"
    assert frame_parents["permission_actions"] == "roots"
    assert full_width_rows == {"directory_row", "permission_actions"}

    source_text = inspect.getsource(FileWorkspaceWindow._build)
    assert "self.directory_combo = ttk.Combobox(directory_row," in source_text
    assert 'ttk.Button(directory_row, text="登记本地目录…", command=self.register_directory)' in source_text
    assert 'ttk.Button(permission_actions, text="停用 / 恢复目录", command=self.toggle_directory)' in source_text
    assert 'command=lambda: self.toggle_grant("file.search", "filesystem.search")' in source_text
    assert 'command=lambda: self.toggle_grant("file.rename", "filesystem.rename")' in source_text
    assert 'command=lambda: self.toggle_grant("filesystem.open_directory", "filesystem.open_directory")' in source_text
    assert "permission_actions.pack(fill=\"x\", pady=(6, 0))" in source_text


def test_main_window_geometry_bounds_common_screen_and_scaled_coordinates():
    cases = (
        (1366, 768, "1220x672+73+48", (640, 360)),
        (1920, 1080, "1220x790+350+145", (640, 360)),
        (1092, 614, "1044x518+24+48", (640, 360)),
        (911, 512, "863x416+24+48", (640, 360)),
        (640, 480, "592x384+24+48", (592, 360)),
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
    assert "取消结果尚未确认" in window.result_status.value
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


class _FakePreviewWidget:
    def __init__(self, *_args, **kwargs):
        self.options = kwargs
        self.bindings = {}
        self.protocols = {}
        self.children = []
        self.destroyed = False
        self.lift_count = 0
        self.configurations = []

    def pack(self, *_args, **_kwargs):
        return self

    def grid(self, *_args, **_kwargs):
        return self

    def bind(self, sequence, callback, add=None):
        self.bindings[sequence] = callback

    def protocol(self, name, callback):
        self.protocols[name] = callback

    def title(self, *_args):
        pass

    def geometry(self, *_args):
        pass

    def transient(self, *_args):
        pass

    def winfo_exists(self):
        return not self.destroyed

    def lift(self):
        self.lift_count += 1

    def destroy(self):
        self.destroyed = True
        for child in list(self.children):
            if hasattr(child, "destroy"):
                child.destroy()

    def configure(self, **kwargs):
        self.configurations.append(kwargs)

    def yview(self, *_args):
        return (0.0, 1.0)

    def xview(self, *_args):
        return (0.0, 1.0)

    def set(self, *_args):
        pass

    def state(self, values=None):
        self.state_values = values

    def winfo_children(self):
        return list(self.children)

    def columnconfigure(self, *_args, **_kwargs):
        pass

    def grid_rowconfigure(self, *_args, **_kwargs):
        pass

    def grid_columnconfigure(self, *_args, **_kwargs):
        pass

    def heading(self, *_args, **_kwargs):
        pass

    def column(self, *_args, **_kwargs):
        pass

    def insert(self, *_args, **_kwargs):
        pass


class _FakePreviewButton(_FakePreviewWidget):
    instances = []

    def __init__(self, *_args, **kwargs):
        super().__init__(*_args, **kwargs)
        self.command = kwargs.get("command")
        self.text = kwargs.get("text")
        self.__class__.instances.append(self)


class _FakeShortcutButton(_FakePreviewWidget):
    def __init__(self, master, **kwargs):
        super().__init__(master, **kwargs)
        self.master = master
        self.destroy_count = 0
        self.command = kwargs.get("command")
        self.master.children.append(self)

    def destroy(self):
        self.destroy_count += 1
        self.destroyed = True
        if self in self.master.children:
            self.master.children.remove(self)


def _install_fake_preview_widgets(monkeypatch, module, parent=None):
    _FakePreviewButton.instances = []
    dialog = _FakePreviewWidget()

    def create_dialog(master):
        if hasattr(master, "children"):
            master.children.append(dialog)
        return dialog

    monkeypatch.setattr(module.tk, "Toplevel", create_dialog)
    monkeypatch.setattr(module.tk, "Text", _FakePreviewWidget)
    monkeypatch.setattr(module.ttk, "Frame", _FakePreviewWidget)
    monkeypatch.setattr(module.ttk, "Label", _FakePreviewWidget)
    monkeypatch.setattr(module.ttk, "Treeview", _FakePreviewWidget)
    monkeypatch.setattr(module.ttk, "Scrollbar", _FakePreviewWidget)
    monkeypatch.setattr(module.ttk, "Button", _FakePreviewButton)
    return dialog


def _file_preview_window(state, cancel_error=None):
    window = FileWorkspaceWindow.__new__(FileWorkspaceWindow)
    window.window = _FakePreviewWidget()
    window.result_status = FakeVar()
    window.refresh_plans = lambda: None
    window._active_future = None
    window._active_kind = None
    window._active_task_id = None
    window._waiting_request = None
    window._poll_id = None
    window._closed = False
    window._rename_preview_dialog = None
    window._rename_preview_preview = None
    window._rename_preview_task_id = None
    window._rename_preview_resolving = False

    class Store:
        def get_task(self, _task_id):
            return {"status": state["task"]}

        def get_file_directory(self, _directory_id):
            return {"canonical_path": "C:\\Synthetic"}

    class Service:
        def __init__(self):
            self.cancelled = []
            self.approved = []

        def cancel_file_plan(self, task_id):
            self.cancelled.append(task_id)
            if cancel_error is not None:
                raise cancel_error
            state["task"] = "cancelled"

        def approve_file_rename(self, task_id, *, user_confirmed):
            self.approved.append((task_id, user_confirmed))
            state["task"] = "pending"
            return SimpleNamespace(authorization=SimpleNamespace(task_id=task_id))

        def prepare_file_rename(self, *_args):
            state["prepare_calls"] = state.get("prepare_calls", 0) + 1
            raise AssertionError("an open preview must be reused before preparing another plan")

        def prepare_file_recovery(self, _task_id):
            state["recovery_prepare_calls"] = state.get("recovery_prepare_calls", 0) + 1
            return window._recovery_preview

    window.store = Store()
    window.service = Service()
    window._start_rename = lambda _request: None
    preview = SimpleNamespace(
        task_id="synthetic-rename-task", directory_id=1, plan_version=1,
        items=(), conflicts=(),
    )
    return window, preview


def _workspace_preview_window(state, cancel_error=None):
    window = AutomationCenterWindow.__new__(AutomationCenterWindow)
    window.window = _FakePreviewWidget()
    window.status_var = FakeVar()
    window.refresh_recent_run = lambda: None
    window._workspace_preview_dialog = None
    window._workspace_preview = None
    window._workspace_preview_resolving = False
    window._active_kind = None
    window._active_future = None
    window._active_meta = {}
    window._poll_id = None
    window._clipboard_preview = None
    window._clipboard_render_after = None
    window._closed = False
    preview = SimpleNamespace(
        run_id="synthetic-run", task_id="synthetic-workspace-task",
        workspace_id="synthetic-workspace", workspace_name="合成工作空间",
        workspace_version=1, device_state="normal", device_warning="", items=(),
    )

    class Store:
        def get_task(self, _task_id):
            return {"status": state["task"]}

        def workspace_run(self, _run_id):
            return {"state": state["run"]}

    class Workspaces:
        def __init__(self):
            self.approvals = []

        def approve_launch(self, received_preview, *, user_confirmed):
            self.approvals.append((received_preview, user_confirmed))
            if cancel_error is not None and not user_confirmed:
                raise cancel_error
            if user_confirmed:
                state["task"] = "pending"
                state["run"] = "pending"
                return SimpleNamespace(run_id=received_preview.run_id)
            state["task"] = "cancelled"
            state["run"] = "cancelled"
            return None

        execute_launch_request = lambda *_args: None
        cancel_event = lambda *_args: None

    window.store = Store()
    window.workspaces = Workspaces()
    window.launcher = object()
    window._start_future = lambda *_args, **_kwargs: None
    return window, preview


class _FakeShortcutFrame:
    def __init__(self):
        self.children = []
        self.destroy_count = 0

    def winfo_children(self):
        return list(self.children)

    def columnconfigure(self, *_args, **_kwargs):
        pass


def test_quick_control_ignores_descendant_focus_and_preserves_shortcut_widgets(monkeypatch):
    current = {"preferences": UIPreferences()}
    frame = _FakeShortcutFrame()
    reads = {"status": 0}
    monkeypatch.setattr(quick_control_gui_module.ttk, "Button", _FakeShortcutButton)
    monkeypatch.setattr(quick_control_gui_module.ttk, "Label", _FakePreviewWidget)
    panel = QuickControlPanel.__new__(QuickControlPanel)
    panel._closed = False
    panel.window = _FakePreviewWidget()
    panel.shortcut_frame = frame
    panel.routes = {"diagnostics": lambda: None}
    panel.preferences_provider = lambda: current["preferences"]

    def status_provider():
        reads["status"] += 1
        return SimpleNamespace(
            proactive="正常", do_not_disturb="关闭", approvals="0",
            monitoring="中", sample_freshness="新鲜", cpu="10%",
            frequency="1 秒", memory="20%", power="交流电", captured_at="now",
        )

    panel.status_provider = status_provider
    panel.settings_provider = lambda: {"paused": False, "do_not_disturb": False}
    panel.values = {key: FakeVar() for key in ("proactive", "dnd", "approvals", "sample", "read_at")}
    panel.pause_var = FakeVar(False)
    panel.dnd_var = FakeVar(False)
    panel.pause_check = _FakePreviewWidget()
    panel.dnd_check = _FakePreviewWidget()
    panel._applied_theme = "light"
    panel._rendered_shortcut_signature = None
    panel._reveal_focused_shortcut = lambda _event: None
    panel._scroll_shortcuts_wheel = lambda _event: "break"

    child = SimpleNamespace(winfo_toplevel=lambda: panel.window)
    panel._on_focus(SimpleNamespace(widget=child))
    assert reads["status"] == 0
    panel._on_focus(SimpleNamespace(widget=panel.window))
    assert reads["status"] == 1

    original_children = list(frame.children)
    assert len(original_children) == len(UIPreferences().shortcut_order)
    panel.refresh()
    assert reads["status"] == 2
    assert frame.children == original_children
    assert all(button.destroy_count == 0 for button in original_children)

    changed = tuple(reversed(UIPreferences().shortcut_order))
    current["preferences"] = UIPreferences(shortcut_order=changed)
    panel.refresh()
    assert reads["status"] == 3
    assert all(button.destroy_count == 1 for button in original_children)
    assert frame.children != original_children


@pytest.mark.parametrize("close_action", ["window_close", "escape", "cancel_button"])
def test_file_rename_preview_close_paths_cancel_only_waiting_plan(monkeypatch, close_action):
    state = {"task": "awaiting_authorization"}
    window, preview = _file_preview_window(state)
    dialog = _install_fake_preview_widgets(monkeypatch, file_gui_module, window.window)
    window._show_rename_preview(preview)

    if close_action == "window_close":
        dialog.protocols["WM_DELETE_WINDOW"]()
    elif close_action == "escape":
        assert dialog.bindings["<Escape>"](SimpleNamespace()) == "break"
    else:
        cancel = next(button for button in _FakePreviewButton.instances if button.text == "取消计划")
        cancel.command()

    assert window.service.cancelled == [preview.task_id]
    assert state["task"] == "cancelled"
    assert dialog.destroyed is True
    assert window._rename_preview_dialog is None


def test_file_rename_preview_confirm_then_close_does_not_revoke_committed_task(monkeypatch):
    state = {"task": "awaiting_authorization"}
    window, preview = _file_preview_window(state)
    dialog = _install_fake_preview_widgets(monkeypatch, file_gui_module)
    monkeypatch.setattr(file_gui_module.messagebox, "askyesno", lambda *_args, **_kwargs: True)
    window._show_rename_preview(preview)

    confirm = next(button for button in _FakePreviewButton.instances if button.text == "确认并执行")
    close = dialog.protocols["WM_DELETE_WINDOW"]
    confirm.command()
    confirm.command()
    close()

    assert window.service.approved == [(preview.task_id, True)]
    assert window.service.cancelled == []
    assert state["task"] == "pending"
    assert dialog.destroyed is True


def test_file_rename_preview_cancel_failure_is_visible_and_blocks_duplicate_prepare(monkeypatch):
    state = {"task": "awaiting_authorization"}
    window, preview = _file_preview_window(state, RuntimeError("synthetic cancel failure"))
    dialog = _install_fake_preview_widgets(monkeypatch, file_gui_module)
    warnings = []
    monkeypatch.setattr(
        file_gui_module.messagebox, "showwarning",
        lambda *args, **_kwargs: warnings.append(args),
    )
    window._show_rename_preview(preview)

    dialog.protocols["WM_DELETE_WINDOW"]()
    assert "取消状态未知" in window.result_status.value
    assert preview.task_id in window.result_status.value
    assert dialog.destroyed is False
    assert window._rename_preview_dialog is dialog
    assert warnings
    window.preview_rename()
    assert state.get("prepare_calls", 0) == 0
    assert dialog.lift_count == 1


@pytest.mark.parametrize("close_action", ["window_close", "escape", "cancel_button"])
def test_workspace_preview_close_paths_use_existing_denial_once(monkeypatch, close_action):
    state = {"task": "awaiting_authorization", "run": "awaiting_authorization"}
    window, preview = _workspace_preview_window(state)
    dialog = _install_fake_preview_widgets(monkeypatch, automation_gui_module, window.window)
    window._show_workspace_preview(preview)

    if close_action == "window_close":
        dialog.protocols["WM_DELETE_WINDOW"]()
    elif close_action == "escape":
        assert dialog.bindings["<Escape>"](SimpleNamespace()) == "break"
    else:
        cancel = next(button for button in _FakePreviewButton.instances if button.text == "取消")
        cancel.command()

    assert len(window.workspaces.approvals) == 1
    assert window.workspaces.approvals[0] == (preview, False)
    assert state == {"task": "cancelled", "run": "cancelled"}
    assert window._workspace_preview_dialog is None
    assert dialog.destroyed is True


def test_workspace_preview_confirm_then_close_does_not_deny_committed_run(monkeypatch):
    state = {"task": "awaiting_authorization", "run": "awaiting_authorization"}
    window, preview = _workspace_preview_window(state)
    dialog = _install_fake_preview_widgets(monkeypatch, automation_gui_module)
    window._show_workspace_preview(preview)

    confirm = next(button for button in _FakePreviewButton.instances if button.text == "确认本次计划")
    close = dialog.protocols["WM_DELETE_WINDOW"]
    confirm.command()
    confirm.command()
    close()

    assert len(window.workspaces.approvals) == 1
    assert window.workspaces.approvals[0] == (preview, True)
    assert state == {"task": "pending", "run": "pending"}
    assert dialog.destroyed is True


def test_workspace_preview_cancel_failure_is_visible_and_retains_review(monkeypatch):
    state = {"task": "awaiting_authorization", "run": "awaiting_authorization"}
    window, preview = _workspace_preview_window(state, RuntimeError("synthetic reject failure"))
    dialog = _install_fake_preview_widgets(monkeypatch, automation_gui_module)
    warnings = []
    monkeypatch.setattr(
        automation_gui_module.messagebox, "showwarning",
        lambda *args, **_kwargs: warnings.append(args),
    )
    window._show_workspace_preview(preview)

    assert dialog.bindings["<Escape>"](SimpleNamespace()) == "break"
    assert "取消状态未知" in window.status_var.value
    assert preview.task_id in window.status_var.value
    assert preview.run_id in window.status_var.value
    assert "任务状态：等待你确认" in window.status_var.value
    assert "运行状态：待确认" in window.status_var.value
    assert "awaiting_authorization" not in window.status_var.value
    assert dialog.destroyed is False
    assert window._workspace_preview_dialog is dialog
    assert warnings


def test_existing_workspace_preview_is_lifted_before_another_plan_is_prepared():
    window = AutomationCenterWindow.__new__(AutomationCenterWindow)
    dialog = _FakePreviewWidget()
    window._workspace_preview_dialog = dialog
    window._workspace_preview = SimpleNamespace(run_id="synthetic-run")
    window._workspace_preview_resolving = False
    window.status_var = FakeVar()
    window.selected_workspace_id = lambda: "another-workspace"
    calls = []
    window.workspaces = SimpleNamespace(
        prepare_launch=lambda *_args, **_kwargs: calls.append("prepare"),
    )

    window.preview_workspace()

    assert calls == []
    assert dialog.lift_count == 1


def test_file_parent_close_cancels_open_preview_once():
    state = {"task": "awaiting_authorization"}
    window, preview = _file_preview_window(state)
    dialog = _FakePreviewWidget()
    window._rename_preview_dialog = dialog
    window._rename_preview_preview = preview
    window._rename_preview_task_id = preview.task_id
    window._rename_preview_resolving = False

    window.close()
    window.close()

    assert window.service.cancelled == [preview.task_id]
    assert state["task"] == "cancelled"
    assert dialog.destroyed is True
    assert window.window.destroyed is True


def test_file_parent_close_stays_open_when_preview_cancel_is_uncertain(monkeypatch):
    state = {"task": "awaiting_authorization"}
    window, preview = _file_preview_window(state, RuntimeError("synthetic cancel failure"))
    monkeypatch.setattr(file_gui_module.messagebox, "showwarning", lambda *_args, **_kwargs: None)
    dialog = _FakePreviewWidget()
    window._rename_preview_dialog = dialog
    window._rename_preview_preview = preview
    window._rename_preview_task_id = preview.task_id
    window._rename_preview_resolving = False

    window.close()

    assert state["task"] == "awaiting_authorization"
    assert window._rename_preview_dialog is dialog
    assert dialog.destroyed is False
    assert window.window.destroyed is False
    assert preview.task_id in window.result_status.value
    assert "取消状态未知" in window.result_status.value


def test_file_application_exit_keeps_uncertain_preview_task_traceable(monkeypatch):
    state = {"task": "awaiting_authorization"}
    window, preview = _file_preview_window(state, RuntimeError("synthetic cancel failure"))
    dialog = _FakePreviewWidget()
    window._rename_preview_dialog = dialog
    window._rename_preview_preview = preview
    window._rename_preview_task_id = preview.task_id
    window._rename_preview_resolving = False
    window.window.children.append(dialog)
    warnings = []
    monkeypatch.setattr(
        file_gui_module.messagebox, "showwarning",
        lambda *args, **_kwargs: warnings.append(args),
    )

    window.close_from_app()

    assert state["task"] == "awaiting_authorization"
    assert window.service.cancelled == [preview.task_id]
    assert dialog.destroyed is True
    assert window.window.destroyed is True
    assert preview.task_id in window.result_status.value
    assert "应用正在退出" in window.result_status.value
    assert "取消状态未知" in window.result_status.value
    assert "未宣称已取消" in window.result_status.value
    assert warnings == []


def test_recovery_preview_uses_same_parent_close_cancellation_path(monkeypatch):
    state = {"task": "awaiting_authorization"}
    window, preview = _file_preview_window(state)
    window._selected_plan_id = lambda: "old-file-plan"
    window._recovery_preview = preview
    dialog = _install_fake_preview_widgets(monkeypatch, file_gui_module)

    window.prepare_selected_recovery()
    assert state["recovery_prepare_calls"] == 1
    assert window._rename_preview_dialog is dialog

    window.close()

    assert window.service.cancelled == [preview.task_id]
    assert state["task"] == "cancelled"
    assert dialog.destroyed is True
    assert window.window.destroyed is True


def test_file_parent_close_after_confirmation_does_not_cancel_authorized_task(monkeypatch):
    state = {"task": "awaiting_authorization"}
    window, preview = _file_preview_window(state)
    dialog = _install_fake_preview_widgets(monkeypatch, file_gui_module)
    monkeypatch.setattr(file_gui_module.messagebox, "askyesno", lambda *_args, **_kwargs: True)
    window._show_rename_preview(preview)
    confirm = next(button for button in _FakePreviewButton.instances if button.text == "确认并执行")

    confirm.command()
    window.close()

    assert window.service.approved == [(preview.task_id, True)]
    assert window.service.cancelled == []
    assert state["task"] == "pending"
    assert window.window.destroyed is True


def test_workspace_parent_close_cancels_open_preview_once():
    state = {"task": "awaiting_authorization", "run": "awaiting_authorization"}
    window, preview = _workspace_preview_window(state)
    dialog = _FakePreviewWidget()
    window._workspace_preview_dialog = dialog
    window._workspace_preview = preview
    window._workspace_preview_resolving = False

    window.close()
    window.close()

    assert window.workspaces.approvals == [(preview, False)]
    assert state == {"task": "cancelled", "run": "cancelled"}
    assert dialog.destroyed is True
    assert window.window.destroyed is True


def test_workspace_parent_close_stays_open_when_preview_rejection_is_uncertain(monkeypatch):
    state = {"task": "awaiting_authorization", "run": "awaiting_authorization"}
    window, preview = _workspace_preview_window(state, RuntimeError("synthetic reject failure"))
    monkeypatch.setattr(automation_gui_module.messagebox, "showwarning", lambda *_args, **_kwargs: None)
    dialog = _FakePreviewWidget()
    window._workspace_preview_dialog = dialog
    window._workspace_preview = preview
    window._workspace_preview_resolving = False

    window.close()

    assert state == {"task": "awaiting_authorization", "run": "awaiting_authorization"}
    assert window._workspace_preview_dialog is dialog
    assert dialog.destroyed is False
    assert window.window.destroyed is False
    assert preview.task_id in window.status_var.value
    assert preview.run_id in window.status_var.value
    assert "取消状态未知" in window.status_var.value


def test_workspace_parent_close_keeps_inconsistent_task_run_pair_traceable(monkeypatch):
    state = {"task": "pending", "run": "awaiting_authorization"}
    window, preview = _workspace_preview_window(state)
    monkeypatch.setattr(automation_gui_module.messagebox, "showwarning", lambda *_args, **_kwargs: None)
    dialog = _FakePreviewWidget()
    window._workspace_preview_dialog = dialog
    window._workspace_preview = preview
    window._workspace_preview_resolving = False

    window.close()

    assert state == {"task": "pending", "run": "awaiting_authorization"}
    assert window.workspaces.approvals == []
    assert window._workspace_preview_dialog is dialog
    assert dialog.destroyed is False
    assert window.window.destroyed is False
    assert preview.task_id in window.status_var.value
    assert preview.run_id in window.status_var.value
    assert "取消状态未知" in window.status_var.value
    assert "任务状态：等待处理" in window.status_var.value
    assert "运行状态：待确认" in window.status_var.value
    assert "pending" not in window.status_var.value
    assert "awaiting_authorization" not in window.status_var.value


def test_workspace_application_exit_preserves_uncertain_run_record_without_claiming_cancel(monkeypatch):
    state = {"task": "awaiting_authorization", "run": "awaiting_authorization"}
    window, preview = _workspace_preview_window(state, RuntimeError("synthetic reject failure"))
    dialog = _FakePreviewWidget()
    window._workspace_preview_dialog = dialog
    window._workspace_preview = preview
    window._workspace_preview_resolving = False
    window.window.children.append(dialog)
    warnings = []
    monkeypatch.setattr(
        automation_gui_module.messagebox, "showwarning",
        lambda *args, **_kwargs: warnings.append(args),
    )

    window.close_from_app()

    assert state == {"task": "awaiting_authorization", "run": "awaiting_authorization"}
    assert window.workspaces.approvals == [(preview, False)]
    assert window.window.destroyed is True
    assert dialog.destroyed is True
    assert preview.task_id in window.status_var.value
    assert preview.run_id in window.status_var.value
    assert "应用正在退出" in window.status_var.value
    assert "取消状态未知" in window.status_var.value
    assert "未宣称已取消" in window.status_var.value
    assert warnings == []


def test_workspace_parent_close_after_confirmation_does_not_deny_authorized_run(monkeypatch):
    state = {"task": "awaiting_authorization", "run": "awaiting_authorization"}
    window, preview = _workspace_preview_window(state)
    dialog = _install_fake_preview_widgets(monkeypatch, automation_gui_module)
    window._show_workspace_preview(preview)
    confirm = next(button for button in _FakePreviewButton.instances if button.text == "确认本次计划")

    confirm.command()
    window.close()

    assert window.workspaces.approvals == [(preview, True)]
    assert state == {"task": "pending", "run": "pending"}
    assert window.window.destroyed is True
