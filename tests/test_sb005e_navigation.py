from __future__ import annotations

import ast
import sys
from concurrent.futures import Future
from dataclasses import replace
from pathlib import Path

import pytest

from super_brain import PRODUCT_NAME, VERSION_LABEL, WINDOW_TITLE, __version__
from super_brain.app import SuperBrainApp, main
from super_brain.config import write_default_config
from super_brain.diagnostics import DiagnosticsService, ModuleStatus, SkillStatus
from super_brain.navigation import (
    NAVIGATION_FEATURES,
    NAVIGATION_GROUPS,
    feature_detail_lines,
    feature_status,
)
from super_brain import navigation_gui as navigation_gui_module
from super_brain.navigation_gui import FeatureNavigationCenter
from super_brain.storage import LocalStore, SCHEMA_VERSION
from super_brain.tasking import TaskService
from super_brain.window_lifecycle import raise_if_open, reuse_or_create_window


def _diagnostic_snapshot(tmp_path: Path):
    database = tmp_path / "super-brain.sqlite3"
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    write_default_config(data_dir / "config.ini")
    store = LocalStore(database)
    try:
        TaskService(store, 10)
        snapshot = DiagnosticsService(store, data_dir).run()
    finally:
        store.close()
    return snapshot


def test_navigation_catalog_covers_all_scenarios_and_diagnostic_modules(tmp_path):
    snapshot = _diagnostic_snapshot(tmp_path)
    catalog_modules = {feature.module_id for feature in NAVIGATION_FEATURES}
    status_modules = {module.module_id for module in snapshot.modules}

    assert len(NAVIGATION_GROUPS) == 6
    assert {feature.group_id for feature in NAVIGATION_FEATURES} == {
        group.group_id for group in NAVIGATION_GROUPS
    }
    assert catalog_modules == status_modules
    assert len({feature.feature_id for feature in NAVIGATION_FEATURES}) == len(NAVIGATION_FEATURES)
    assert {"device", "files", "desktop", "automation", "quick", "diagnostics"} == {
        group.group_id for group in NAVIGATION_GROUPS
    }


def test_navigation_status_uses_real_platform_skill_and_permission_state(tmp_path):
    snapshot = _diagnostic_snapshot(tmp_path)
    file_feature = next(item for item in NAVIGATION_FEATURES if item.feature_id == "files.center")
    file_module = next(item for item in snapshot.modules if item.module_id == "file_tools")
    disabled_skills = tuple(
        replace(item, enabled=False) if item.skill_id == "file.rename" else item
        for item in snapshot.skills
    )
    disabled_snapshot = replace(snapshot, skills=disabled_skills)

    assert feature_status(disabled_snapshot, file_feature) == "需要注意"
    lines = "\n".join(feature_detail_lines(disabled_snapshot, file_feature))
    assert "相关功能已停用" in lines
    assert "file.rename" not in lines
    assert "功能准备情况：已就绪" in lines
    assert "授权：" in lines and "执行状态：" in lines
    if sys.platform != "win32":
        window = next(item for item in snapshot.modules if item.module_id == "window_center")
        window_feature = next(item for item in NAVIGATION_FEATURES if item.feature_id == "windows.center")
        assert window.platform_support == "unsupported"
        assert feature_status(snapshot, window_feature) == "平台不支持"
    assert file_module.present is True


def test_navigation_reports_module_dependency_and_permission_failures(tmp_path):
    snapshot = _diagnostic_snapshot(tmp_path)
    feature = next(item for item in NAVIGATION_FEATURES if item.feature_id == "apps.center")
    modules = tuple(
        replace(item, dependencies_available=False, can_execute="blocked")
        if item.module_id == feature.module_id else item
        for item in snapshot.modules
    )
    altered = replace(snapshot, modules=modules)
    details = "\n".join(feature_detail_lines(altered, feature))

    assert feature_status(altered, feature) == "需要注意"
    assert "功能所需条件不满足" in details
    assert "模块依赖" not in details
    assert "当前不可用原因" in details
    no_permission = replace(
        next(item for item in altered.modules if item.module_id == feature.module_id),
        permission_configured="not_configured", can_execute="blocked",
    )
    altered = replace(altered, modules=tuple(
        no_permission if item.module_id == feature.module_id else item for item in altered.modules
    ))
    assert "尚未配置可用授权" in "\n".join(feature_detail_lines(altered, feature))


def test_navigation_status_marks_unknown_instead_of_claiming_success(tmp_path):
    snapshot = _diagnostic_snapshot(tmp_path)
    feature = next(item for item in NAVIGATION_FEATURES if item.feature_id == "workflows.center")
    altered = replace(snapshot, modules=tuple(
        replace(item, dependencies_available=None, can_execute="unknown",
                permission_configured="unknown", platform_support="unknown")
        if item.module_id == feature.module_id else item for item in snapshot.modules
    ))

    assert feature_status(altered, feature) == "状态未知"
    details = "\n".join(feature_detail_lines(altered, feature))
    assert "未知" in details
    assert "当前平台支持状态未知" in details
    assert "授权配置状态未知" in details


def test_navigation_routes_only_to_existing_application_entry_methods():
    app = object.__new__(SuperBrainApp)
    calls: list[tuple[str, tuple, dict]] = []
    methods = (
        "_show_monitor_home", "open_device_profile", "open_trends", "open_health_records",
        "generate_report", "open_file_workspace", "open_skills_center",
        "open_automation_center", "open_window_center", "open_automation_rules",
        "open_workflow_center", "open_coordination_center", "open_quick_command_center",
        "open_diagnostic_center", "open_scenario_center", "open_personal_knowledge_center",
        "open_personal_skill_center",
    )
    for name in methods:
        setattr(app, name, lambda *args, _name=name, **kwargs: calls.append((_name, args, kwargs)))
    expected = {
        "device.home": "_show_monitor_home", "device.profile": "open_device_profile",
        "device.trends": "open_trends", "device.health": "open_health_records",
        "device.report": "generate_report", "files.center": "open_file_workspace",
        "apps.center": "open_skills_center", "workspaces.center": "open_automation_center",
        "windows.center": "open_window_center", "skills.center": "open_skills_center",
        "rules.center": "open_automation_rules", "workflows.center": "open_workflow_center",
        "coordination.center": "open_coordination_center", "commands.center": "open_quick_command_center",
        "clipboard.center": "open_automation_center", "diagnostics.center": "open_diagnostic_center",
        "scenario.center": "open_scenario_center", "personal.center": "open_personal_knowledge_center",
        "personal.skills": "open_personal_skill_center",
    }
    for feature_id, method_name in expected.items():
        calls.clear()
        app._open_navigation_feature(feature_id)
        assert len(calls) == 1 and calls[0][0] == method_name
    assert len(expected) == len(NAVIGATION_FEATURES)
    assert calls == [("open_personal_skill_center", (), {})]


class _FakeWindow:
    def __init__(self, alive: bool = True) -> None:
        self.alive = alive
        self.lifts = 0

    def winfo_exists(self) -> bool:
        return self.alive

    def lift(self) -> None:
        self.lifts += 1


def test_window_reuse_avoids_duplicate_creation_and_recreates_after_close():
    current = _FakeWindow()
    creations: list[_FakeWindow] = []

    def create():
        result = _FakeWindow()
        creations.append(result)
        return result

    reused, created = reuse_or_create_window(current, create)
    assert reused is current and not created
    assert current.lifts == 1 and not creations
    assert raise_if_open(current)

    current.alive = False
    reopened, created = reuse_or_create_window(current, create)
    assert created and reopened is creations[0] and reopened is not current


def test_app_feature_navigation_reuses_the_existing_window(monkeypatch):
    from super_brain import navigation_gui

    created = []

    class FakeController:
        def __init__(self, *_args, **_kwargs):
            self.window = _FakeWindow()
            created.append(self)

    monkeypatch.setattr(navigation_gui, "FeatureNavigationCenter", FakeController)
    app = object.__new__(SuperBrainApp)
    app._navigation_window = None
    app._get_diagnostics_service = lambda: object()
    app._tracked_executor = object()
    app._open_navigation_feature = lambda _feature_id: None
    app.root = object()

    app.open_feature_navigation()
    first = app._navigation_window
    app.open_feature_navigation()
    assert len(created) == 1 and app._navigation_window is first
    assert first.window.lifts == 1


def test_app_simple_panel_reuses_one_window_and_releases_registry(monkeypatch):
    from super_brain import app as app_module

    class FakeWindow(_FakeWindow):
        def __init__(self):
            super().__init__()
            self.protocols = {}
            self.destroyed = False

        def protocol(self, name, callback):
            self.protocols[name] = callback

        def destroy(self):
            self.destroyed = True
            self.alive = False

    created: list[FakeWindow] = []
    monkeypatch.setattr(app_module.tk, "Toplevel", lambda _parent: created.append(FakeWindow()) or created[-1])
    app = object.__new__(SuperBrainApp)
    app.root = object()
    app._simple_windows = {}

    first, did_create = app._open_simple_window("device_profile")
    second, did_create_again = app._open_simple_window("device_profile")
    assert did_create and not did_create_again
    assert first is second and len(created) == 1 and first.lifts == 1
    app._close_simple_window("device_profile", first)
    assert first.destroyed and app._simple_windows == {}


def test_navigation_close_cancels_pending_check_and_releases_window():
    class Window:
        def __init__(self):
            self.cancelled = []
            self.destroyed = False

        def after_cancel(self, token):
            self.cancelled.append(token)

        def destroy(self):
            self.destroyed = True

    released: list[bool] = []
    future = Future()
    controller = object.__new__(FeatureNavigationCenter)
    controller.closed = False
    controller.cancel_event = __import__("threading").Event()
    controller.future = future
    controller._poll_id = "poll-token"
    controller.window = Window()
    controller.parent = object()
    controller._return_target_bindings = {}
    controller._return_target_focus = {}
    controller.snapshot = object()
    controller.on_close = lambda: released.append(True)
    controller.close()

    assert controller.closed and controller.cancel_event.is_set()
    assert future.cancelled()
    assert controller.window.cancelled == ["poll-token"]
    assert controller.window.destroyed
    assert controller.snapshot is None and controller.future is None
    assert released == [True]



def test_navigation_route_returns_the_existing_feature_window_for_focus_restore():
    app = object.__new__(SuperBrainApp)
    app.root = object()
    target = _FakeWindow()
    app._simple_windows = {"device_profile": target}
    app.open_device_profile = lambda: None

    assert app._open_navigation_feature("device.profile") is target

    app._show_monitor_home = lambda: None
    assert app._open_navigation_feature("device.home") is None


def test_app_navigation_returns_existing_controller_toplevel():
    app = object.__new__(SuperBrainApp)
    app.root = object()
    target = _FakeWindow()
    app._file_workspace = type("Controller", (), {"window": target})()
    app.open_file_workspace = lambda: None

    assert app._open_navigation_feature("files.center") is target


def test_navigation_child_close_restores_navigation_focus_context():
    class _FakeTopLevel(_FakeWindow):
        def __init__(self):
            super().__init__()
            self.owner = None
            self.bindings = {}
            self.scheduled = []
            self.focus_calls = 0
            self.lift_calls = 0

        def transient(self, owner=None):
            if owner is not None:
                self.owner = owner
            return self.owner

        def bind(self, sequence, callback, add=None):
            self.bindings[sequence] = callback
            return "destroy-binding"

        def unbind(self, sequence, funcid=None):
            self.bindings.pop(sequence, None)

        def after_idle(self, callback):
            self.scheduled.append(callback)

        def focus_get(self):
            return self.focus_widget

        def focus_set(self):
            self.focus_calls += 1

        def lift(self):
            self.lift_calls += 1

    class _FocusWidget:
        def __init__(self):
            self.alive = True
            self.focus_calls = 0

        def winfo_exists(self):
            return self.alive

        def focus_set(self):
            self.focus_calls += 1

    parent = _FakeTopLevel()
    navigator = _FakeTopLevel()
    target = _FakeTopLevel()
    focus_widget = _FocusWidget()
    navigator.focus_widget = focus_widget
    controller = object.__new__(FeatureNavigationCenter)
    controller.parent = parent
    controller.window = navigator
    controller.closed = False
    controller._return_target_bindings = {}
    controller._return_target_focus = {}
    controller._selected_feature = lambda: type("Feature", (), {"feature_id": "files.center"})()
    controller.on_open = lambda _feature_id: target

    controller.open_selected()
    assert target.owner is parent
    assert controller._return_target_focus[target] is focus_widget

    target.alive = False
    callback = target.bindings["<Destroy>"]
    callback(type("Event", (), {"widget": target})())
    assert len(navigator.scheduled) == 1
    navigator.scheduled.pop()()
    assert navigator.lift_calls == 1
    assert focus_widget.focus_calls == 1


def test_navigation_close_detaches_open_feature_window_without_closing_it():
    class _FakeTopLevel(_FakeWindow):
        def __init__(self):
            super().__init__()
            self.owner = None
            self.bindings = {}
            self.destroyed = False

        def transient(self, owner=None):
            if owner is not None:
                self.owner = owner
            return self.owner

        def bind(self, sequence, callback, add=None):
            self.bindings[sequence] = callback
            return "destroy-binding"

        def unbind(self, sequence, funcid=None):
            self.bindings.pop(sequence, None)

        def after_cancel(self, _token):
            pass

        def destroy(self):
            self.destroyed = True
            self.alive = False

    parent = _FakeTopLevel()
    navigator = _FakeTopLevel()
    target = _FakeTopLevel()
    controller = object.__new__(FeatureNavigationCenter)
    controller.parent = parent
    controller.window = navigator
    controller.closed = False
    controller._return_target_bindings = {}
    controller._return_target_focus = {target: None}
    controller.future = None
    controller.cancel_event = __import__("threading").Event()
    controller._poll_id = None
    controller.snapshot = None
    controller.on_close = None
    controller._track_return_target(target, None)

    controller.close()

    assert target.alive and target.owner is parent
    assert navigator.destroyed
    assert controller._return_target_bindings == {}


def test_real_tk_navigation_returns_to_source_and_escape_keeps_parent_alive():
    import tkinter as tk

    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"真实 Tk 窗口不可用：{exc}")

    class _Diagnostics:
        def run(self, _cancel_event):
            return None

    class _Executor:
        def submit(self, _function, *_args):
            future = Future()
            future.set_result(None)
            return future

    try:
        root.withdraw()
        target = tk.Toplevel(root)
        controller = FeatureNavigationCenter(
            root, _Diagnostics(), _Executor(), lambda _feature_id: target,
        )
        navigator = controller.window
        root.update_idletasks()

        controller.tree.selection_set("files.center")
        controller.tree.focus("files.center")
        navigator.focus_get = lambda: controller.open_button
        restore_calls = []
        navigator.lift = lambda: restore_calls.append("lift")
        controller.open_button.focus_set = lambda: restore_calls.append("focus")

        controller.open_selected()
        assert str(target.transient()) == root._w
        assert controller.tree.selection() == ("files.center",)
        assert controller.tree.focus() == "files.center"

        target.destroy()
        root.update()
        assert restore_calls == ["lift", "focus"]
        assert navigator.winfo_exists()
        assert controller.tree.selection() == ("files.center",)
        assert controller.tree.focus() == "files.center"

        # The real window registers Escape and the handler closes only this
        # navigator; direct invocation avoids depending on desktop focus timing.
        assert navigator.bind("<Escape>")
        controller._close_on_escape()
        root.update_idletasks()
        assert not navigator.winfo_exists()
        assert root.winfo_exists()
    finally:
        try:
            root.destroy()
        except tk.TclError:
            pass


def test_legacy_workspace_task_and_favorite_records_remain_readable(tmp_path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    write_default_config(data_dir / "config.ini")
    store = LocalStore(data_dir / "super-brain.sqlite3")
    try:
        TaskService(store, 10)
        store.create_workspace("legacy-workspace", "旧工作空间", "保留配置", [])
        favorite_id = store.add_favorite("workspace", "legacy-workspace", "旧收藏")
        store.create_task("legacy-task", "app.launch", origin="user")
        baseline = (
            store.schema_version,
            len(store.workspaces()),
            len(store.favorites()),
            len(store.list_tasks()),
        )
        snapshot = DiagnosticsService(store, data_dir).run()
        after = (
            store.schema_version,
            len(store.workspaces()),
            len(store.favorites()),
            len(store.list_tasks()),
        )
        assert baseline == after
        assert baseline[0] == SCHEMA_VERSION == 12
        assert store.favorite_for_target("workspace", "legacy-workspace")["favorite_id"] == favorite_id
        assert any(item["task_id"] == "legacy-task" for item in store.list_tasks())
        assert snapshot.aggregates["workspace_config"]["active"] == 1
    finally:
        store.close()


def test_version_metadata_is_shared_by_cli_and_main_window(monkeypatch, capsys):
    from super_brain import app as app_module

    assert VERSION_LABEL == f"V{__version__}"
    assert WINDOW_TITLE == f"{PRODUCT_NAME} {VERSION_LABEL}"
    monkeypatch.setattr(sys, "argv", ["super-brain", "--version"])
    with pytest.raises(SystemExit) as exit_info:
        main()
    assert exit_info.value.code == 0
    assert capsys.readouterr().out.strip() == WINDOW_TITLE
    source = Path(app_module.__file__).read_text(encoding="utf-8")
    assert "self.root.title(WINDOW_TITLE)" in source
    assert "V0.3A" not in source


def test_application_import_defers_feature_gui_modules():
    source = Path(SuperBrainApp.__module__.replace(".", "/") + ".py")
    if not source.exists():
        source = Path(__import__(SuperBrainApp.__module__, fromlist=["__file__"]).__file__)
    tree = ast.parse(source.read_text(encoding="utf-8"))
    top_imports = {
        node.module for node in tree.body if isinstance(node, ast.ImportFrom)
    }
    deferred = {
        "coordination_gui", "quick_commands_gui", "window_gui", "diagnostics_gui",
        "file_gui", "automation_gui", "automation_rules_gui", "workflow_gui",
        "diagnostics", "window_service",
    }
    assert not (top_imports & deferred)


def test_navigation_modules_add_no_network_shell_or_resident_worker():
    root = Path(__import__("super_brain").__file__).parent
    paths = [root / "navigation.py", root / "navigation_gui.py", root / "window_lifecycle.py"]
    blocked_imports = {"socket", "urllib", "http", "requests", "subprocess", "webbrowser"}
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imports = {
            alias.name.split(".", 1)[0]
            for node in ast.walk(tree) if isinstance(node, ast.Import)
            for alias in node.names
        }
        imports |= {
            node.module.split(".", 1)[0]
            for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module
        }
        names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
        assert not (imports & blocked_imports)
        assert not (names & {"eval", "exec", "Popen", "system"})
    gui_tree = ast.parse((root / "navigation_gui.py").read_text(encoding="utf-8"))
    assert not any(
        isinstance(node, ast.ImportFrom) and node.module == "concurrent.futures"
        and any(alias.name == "ThreadPoolExecutor" for alias in node.names)
        for node in gui_tree.body
    )




def test_navigation_search_prioritizes_the_matching_diagnostic_destination():
    from super_brain.navigation import filter_navigation_features

    results = filter_navigation_features("诊断")
    assert results
    assert results[0].feature_id == "diagnostics.center"
    assert any(item.feature_id == "device.home" for item in results)
    assert filter_navigation_features("  ") == NAVIGATION_FEATURES
    assert filter_navigation_features(None) == ()


def test_navigation_layout_adapts_and_keeps_full_selected_name_and_status():
    import tkinter as tk

    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"真实 Tk 窗口不可用：{exc}")

    class _Diagnostics:
        def run(self, _cancel_event):
            return None

    class _Executor:
        def submit(self, _function, *_args):
            future = Future()
            future.set_result(None)
            return future

    opened: list[str] = []
    controller = None
    try:
        root.geometry("320x220+0+0")
        root.deiconify()
        controller = FeatureNavigationCenter(
            root, _Diagnostics(), _Executor(), lambda feature_id: opened.append(feature_id),
        )
        controller.window.deiconify()
        root.update()
        for width, height in ((760, 500), (900, 620), (1200, 700)):
            controller.window.geometry(f"{width}x{height}+0+0")
            root.update()
            controller.window.update()
            controller._layout_navigation_panes()
            controller.window.update()

            body_width = controller.body.winfo_width()
            sash = controller.body.sashpos(0)
            assert body_width >= 680
            assert sash >= min(340, body_width - 320)
            assert body_width - sash >= 320

            longest_status = max(
                "状态", "状态未知", "平台不支持", "需要注意", "使用前需检查", "使用前需确认", "可打开",
                key=controller._tree_font.measure,
            )
            assert controller._tree_state_column_width >= controller._tree_font.measure(longest_status) + 24
            longest_feature_title = max(
                (item.title for item in NAVIGATION_FEATURES), key=controller._tree_font.measure,
            )
            assert int(controller.tree.column("#0", "width")) >= controller._tree_font.measure(longest_feature_title) + 24

            feature_id = "files.center"
            feature = next(item for item in NAVIGATION_FEATURES if item.feature_id == feature_id)
            controller.tree.selection_set(feature_id)
            controller.tree.focus(feature_id)
            controller._render_selected()
            details = controller.details.get("1.0", "end-1c")
            assert f"功能：{feature.title}" in details
            assert f"状态：{feature_status(None, feature)}" in details
            assert "状态：状态未知" in details
            assert str(controller.open_button.cget("state")) == "normal"
            assert all(child.winfo_manager() == "pack" for child in controller.controls.winfo_children())
            controls_bottom = controller.controls.winfo_rooty() + controller.controls.winfo_height()
            window_bottom = controller.window.winfo_rooty() + controller.window.winfo_height()
            assert controls_bottom <= window_bottom
            assert all(child.winfo_ismapped() for child in controller.controls.winfo_children())

            xview = tuple(map(float, controller.tree.xview()))
            scrollbar_visible = controller.tree_scrollbar.winfo_manager() == "pack"
            assert scrollbar_visible == (xview[0] > 0.001 or xview[1] < 0.999)
            opened.clear()
            controller.open_button.invoke()
            assert opened == [feature_id]
    finally:
        try:
            controller.close()
        except (NameError, tk.TclError):
            pass
        try:
            root.destroy()
        except tk.TclError:
            pass


@pytest.mark.parametrize(
    ("tk_scaling", "requested_work_area"),
    ((1.0, (760, 500)), (1.25, (900, 620)), (1.5, (640, 420)), (1.5, (1200, 800))),
)
def test_navigation_footer_and_scrollable_content_stay_inside_work_area(
    monkeypatch, tk_scaling, requested_work_area,
):
    """Tk scaling is simulated; native screen/work-area geometry stays real."""
    import tkinter as tk

    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"真实 Tk 窗口不可用：{exc}")

    diagnostic_calls = []
    opened = []

    class _Diagnostics:
        def run(self, _cancel_event):
            diagnostic_calls.append(True)
            return None

    class _Executor:
        def submit(self, function, *args):
            # The fixture is synchronous and operates only on synthetic
            # status data, so each button invocation is observable without
            # waiting for background timing.
            future = Future()
            try:
                future.set_result(function(*args))
            except Exception as exc:
                future.set_exception(exc)
            return future

    controller = None
    original_tk_scaling = None
    try:
        original_tk_scaling = float(root.tk.call("tk", "scaling"))
        root.tk.call("tk", "scaling", tk_scaling)
        screen_width = int(root.winfo_screenwidth())
        screen_height = int(root.winfo_screenheight())
        work_width = min(requested_work_area[0], screen_width - 40)
        work_height = min(requested_work_area[1], screen_height - 48)
        if work_width < 520 or work_height < 320:
            pytest.skip("当前测试桌面不足以模拟导航窗口工作区")
        work_area = navigation_gui_module._ScreenRect(
            20, 24, 20 + work_width, 24 + work_height,
        )
        monkeypatch.setattr(
            navigation_gui_module, "_get_window_work_area", lambda _window: work_area,
        )
        root.geometry("320x220+0+0")
        root.deiconify()
        controller = FeatureNavigationCenter(
            root, _Diagnostics(), _Executor(), lambda feature_id: opened.append(feature_id),
        )
        controller.window.deiconify()
        root.update_idletasks()
        root.update()

        # Exercise the requested default, compact, standard, and larger sizes.
        # The window must clamp to the mocked monitor work area each time.
        for requested in ((900, 620), (760, 500), (900, 620), (1200, 800)):
            controller.window.geometry(f"{requested[0]}x{requested[1]}+20+24")
            root.update_idletasks()
            root.update()
            root.update_idletasks()

            outer = navigation_gui_module._get_window_outer_rect(controller.window)
            assert outer.left >= work_area.left
            assert outer.top >= work_area.top
            assert outer.right <= work_area.right
            assert outer.bottom <= work_area.bottom

            buttons = (
                controller.refresh_button, controller.open_button, controller.close_button,
            )
            boxes = []
            for button in buttons:
                assert button.winfo_ismapped()
                x, y = button.winfo_rootx(), button.winfo_rooty()
                box = (x, y, x + button.winfo_width(), y + button.winfo_height())
                assert work_area.left <= box[0] < box[2] <= work_area.right
                assert work_area.top <= box[1] < box[3] <= work_area.bottom
                boxes.append(box)
            assert boxes[0][2] <= boxes[1][0] or boxes[1][2] <= boxes[0][0]
            assert boxes[2][0] >= boxes[1][2] or boxes[1][0] >= boxes[2][2]

        last_feature_id = NAVIGATION_FEATURES[-1].feature_id
        controller.tree.see(last_feature_id)
        root.update()
        controller.tree.yview_moveto(1.0)
        root.update()
        root.update_idletasks()
        last_row = controller.tree.bbox(last_feature_id)
        assert last_row
        assert 0 <= last_row[1] < controller.tree.winfo_height()
        assert last_row[1] + last_row[3] <= controller.tree.winfo_height()
        first_visible, last_visible = map(float, controller.tree.yview())
        assert first_visible >= 0.0 and last_visible <= 1.0
        assert controller.tree_vscrollbar.winfo_ismapped() or last_visible == 1.0

        controller._set_details([f"合成长说明第 {index:02d} 行" for index in range(80)])
        root.update_idletasks()
        root.update()
        assert controller.details_vscrollbar.winfo_ismapped()
        first, last = map(float, controller.details.yview())
        assert first == 0.0 and last < 1.0
        controller.details.yview_moveto(1.0)
        root.update_idletasks()
        details_first, details_last = map(float, controller.details.yview())
        assert details_first > 0.0 and details_last == 1.0
        assert controller.details.get("1.0", "end-1c").endswith("合成长说明第 79 行")

        # Each footer control must remain inside the simulated physical
        # work area and invoke its existing action.
        controller.tree.selection_set(last_feature_id)
        controller.tree.focus(last_feature_id)
        controller._render_selected()
        for button in (
            controller.refresh_button, controller.open_button, controller.close_button,
        ):
            x, y = button.winfo_rootx(), button.winfo_rooty()
            assert work_area.left <= x < x + button.winfo_width() <= work_area.right
            assert work_area.top <= y < y + button.winfo_height() <= work_area.bottom

        diagnostic_calls_before_button = len(diagnostic_calls)
        controller.refresh_button.invoke()
        assert controller.future is not None
        assert len(diagnostic_calls) == diagnostic_calls_before_button + 1
        controller.open_button.invoke()
        assert opened == [last_feature_id]
        controller.close_button.invoke()
        assert controller.closed
        assert not controller.window.winfo_exists()
        assert root.winfo_exists()
    finally:
        if controller is not None:
            controller.close()
        if original_tk_scaling is not None:
            try:
                root.tk.call("tk", "scaling", original_tk_scaling)
            except tk.TclError:
                pass
        try:
            root.destroy()
        except tk.TclError:
            pass


def test_navigation_native_window_and_footer_fit_reported_work_area():
    """Use the host's real Tk/Win32 coordinates, without a mocked work area."""
    import tkinter as tk

    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"真实 Tk 窗口不可用：{exc}")

    class _Diagnostics:
        def run(self, _cancel_event):
            return None

    class _Executor:
        def submit(self, function, *args):
            future = Future()
            future.set_result(function(*args))
            return future

    controller = None
    try:
        root.geometry("320x220+0+0")
        root.deiconify()
        controller = FeatureNavigationCenter(root, _Diagnostics(), _Executor(), lambda _id: None)
        controller.window.deiconify()
        root.update()
        root.update_idletasks()

        work_area = navigation_gui_module._get_window_work_area(controller.window)
        outer = navigation_gui_module._get_window_outer_rect(controller.window)
        assert work_area.width > 0 and work_area.height > 0
        assert outer.left >= work_area.left
        assert outer.top >= work_area.top
        assert outer.right <= work_area.right
        assert outer.bottom <= work_area.bottom

        for button in (controller.refresh_button, controller.open_button, controller.close_button):
            assert button.winfo_ismapped()
            left, top = button.winfo_rootx(), button.winfo_rooty()
            assert work_area.left <= left < left + button.winfo_width() <= work_area.right
            assert work_area.top <= top < top + button.winfo_height() <= work_area.bottom
    finally:
        if controller is not None:
            controller.close()
        try:
            root.destroy()
        except tk.TclError:
            pass
