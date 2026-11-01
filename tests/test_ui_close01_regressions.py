from __future__ import annotations

from concurrent.futures import Future
from threading import Event
from types import SimpleNamespace

import super_brain.app as app_module
from super_brain.automation_gui import AutomationCenterWindow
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

    def get_children(self):
        return tuple(self.rows)

    def delete(self, row_id):
        self.rows.remove(row_id)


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
