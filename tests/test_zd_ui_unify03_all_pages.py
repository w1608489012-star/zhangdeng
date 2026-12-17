from __future__ import annotations

import tkinter as tk
from concurrent.futures import Future

import pytest
from tkinter import ttk

from super_brain.navigation_gui import FeatureNavigationCenter
from super_brain.automation_rules_gui import AutomationRulesWindow
from super_brain.file_gui import FileWorkspaceWindow
from super_brain.personal_knowledge_gui import PersonalKnowledgeWindow
from super_brain.personal_skill_templates import PersonalSkillInvocationPreview
from super_brain.personal_skill_templates_gui import (
    PersonalSkillCenterWindow,
    PersonalSkillInvocationDialog,
)
from super_brain.quick_commands import QuickCommand
from super_brain.quick_commands_gui import QuickCommandCenter
from super_brain.workflow_gui import WorkflowCenterWindow
from super_brain.ui_preferences import (
    UIPreferences,
    apply_preferences,
    create_scrolled_treeview,
)


class _HoldExecutor:
    def submit(self, *_args, **_kwargs):
        return Future()


class _NeverDiagnostics:
    def run(self, *_args, **_kwargs):
        raise AssertionError("visual regression must not run a diagnostic")


class _SyntheticCommands:
    catalog_notice = ""
    last_search_intent = ""

    def __init__(self):
        self.rows = tuple(
            QuickCommand(
                command_id=f"synthetic.{index}",
                name=f"合成入口 {index:02d}",
                purpose="合成示例：仅验证快速命令列表布局；不会启动程序或执行功能。",
                module="本地功能",
                aliases=(),
                action="view",
            )
            for index in range(24)
        )

    def search(self, _query):
        return self.rows

    def clear(self):
        return None


def _make_root():
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk display is unavailable: {exc}")
    root.title("合成测试宿主")
    root.geometry("260x120+10+10")
    apply_preferences(ttk.Style(root), root, UIPreferences(theme="light"))
    return root


@pytest.fixture(scope="module")
def tk_root():
    root = _make_root()
    yield root
    root.destroy()


@pytest.mark.parametrize(("geometry", "min_rows"), [("820x590", 7), ("680x460", 3)])
def test_quick_command_details_and_actions_remain_visible_at_compact_sizes(tk_root, geometry, min_rows):
    root = tk_root
    view = None
    try:
        view = QuickCommandCenter(
            root, _SyntheticCommands(),
            on_activate=lambda _command_id: (_ for _ in ()).throw(
                AssertionError("visual regression must not activate a command")
            ),
        )
        root.geometry("260x120+10+10")
        root.deiconify()
        view.window.geometry(geometry)
        view.window.deiconify()
        root.update_idletasks()
        root.update()

        assert view.window.winfo_ismapped()
        assert view.tree.winfo_height() > 0
        assert view.tree_scrollbar.winfo_ismapped()
        assert view.clear_query_button.winfo_ismapped()
        assert view.refresh_button.winfo_ismapped()
        first, last = map(float, view.tree.yview())
        assert first == 0.0 and last < 1.0
        view.tree.yview_moveto(1.0)
        root.update_idletasks()
        assert float(view.tree.yview()[0]) > 0.0
        view.tree.yview_moveto(0.0)
        root.update_idletasks()
        assert view.tree.winfo_height() >= min_rows * 18
        assert view.detail_label.winfo_ismapped()
        assert view.activate_button.winfo_ismapped()
        assert view.close_button.winfo_ismapped()
        window_bottom = view.window.winfo_rooty() + view.window.winfo_height()
        for widget in (view.detail_label, view.activate_button, view.close_button):
            assert widget.winfo_rooty() + widget.winfo_height() <= window_bottom

        view.query.set("合成")
        view.render_results()
        selected = view.tree.selection()
        assert selected
        view.window.geometry("680x460")
        root.update_idletasks()
        root.update()
        assert view.query.get() == "合成"
        assert view.tree.selection() == selected
        assert view.activate_button.winfo_rooty() + view.activate_button.winfo_height() <= (
            view.window.winfo_rooty() + view.window.winfo_height()
        )
    finally:
        if view is not None:
            view.close()


@pytest.mark.parametrize(("geometry", "min_columns"), [("900x620", 255), ("760x500", 250)])
def test_feature_navigation_status_column_is_visible_without_losing_selection(tk_root, geometry, min_columns):
    root = tk_root
    view = None
    try:
        view = FeatureNavigationCenter(
            root, _NeverDiagnostics(), _HoldExecutor(),
            on_open=lambda _feature_id: (_ for _ in ()).throw(
                AssertionError("visual regression must not open a business feature")
            ),
        )
        view.window.geometry(geometry)
        root.update_idletasks()
        root.update()
        selection = view.tree.selection()
        assert selection
        displayed_columns = int(view.tree.column("#0", "width")) + int(
            view.tree.column("state", "width")
        )
        assert displayed_columns <= view.tree.winfo_width()
        assert displayed_columns >= min_columns - 5
        assert view.tree.heading("state", "text") == "状态"

        view.window.geometry("760x500")
        root.update_idletasks()
        root.update()
        assert view.tree.selection() == selection
        displayed_columns = int(view.tree.column("#0", "width")) + int(
            view.tree.column("state", "width")
        )
        assert displayed_columns <= view.tree.winfo_width()
    finally:
        if view is not None:
            view.close()


def test_shared_treeview_keeps_native_scrollbars_visible_and_selection_stable(tk_root):
    host = ttk.Frame(tk_root)
    host.pack(fill="both", expand=True)
    tree, vertical, horizontal = create_scrolled_treeview(
        host, columns=("name",), show="headings", height=4, horizontal=True,
    )
    tree.heading("name", text="合成长中文名称")
    tree.column("name", width=720, stretch=False)
    for index in range(16):
        tree.insert("", "end", iid=f"synthetic-{index}", values=(f"合成记录 {index:02d} · 仅用于显示测试",))
    tk_root.geometry("320x180")
    tk_root.update_idletasks()
    tk_root.update()

    assert tree.cget("style") == "Treeview"
    assert vertical.winfo_ismapped()
    assert horizontal.winfo_ismapped()
    assert float(tree.yview()[1]) < 1.0
    selection = "synthetic-0"
    tree.selection_set(selection)
    tree.yview_moveto(1.0)
    tk_root.update_idletasks()
    assert tree.selection() == (selection,)


def test_private_tool_windows_use_shared_surfaces_and_visible_native_scrollbars(tk_root):
    class _Skills:
        def get(self, _skill_id):
            return type("Skill", (), {"enabled": False})()

    class _TaskService:
        skills = _Skills()

    class _Store:
        def list_file_directories(self, *, limit):
            assert limit == 512
            return []

    class _KnowledgeService:
        def list_notes(self):
            return []

    class _TemplateService:
        def list_cards(self):
            return []

    knowledge = PersonalKnowledgeWindow(
        tk_root, _KnowledgeService(), _TaskService(), _Store(), _HoldExecutor(),
    )
    templates = PersonalSkillCenterWindow(
        tk_root, _TemplateService(), on_workspace_created=lambda *_args: None,
        on_workflow_created=lambda *_args: None,
    )
    try:
        tk_root.update_idletasks()
        tk_root.update()
        assert knowledge.note_list_vscroll.winfo_ismapped()
        assert knowledge.note_list_hscroll.winfo_ismapped()
        assert knowledge.note_body_vscroll.winfo_ismapped()
        knowledge.tabs.select(1)
        tk_root.update_idletasks()
        tk_root.update()
        assert knowledge.index_results_vscroll.winfo_ismapped()
        assert knowledge.index_results_hscroll.winfo_ismapped()
        assert templates.card_list_vscroll.winfo_ismapped()
        assert templates.detail_vscroll.winfo_ismapped()
        assert templates.window.winfo_children()[0].cget("style") == "SB.TFrame"
        assert templates.card_list.winfo_width() > 200
        assert templates.card_actions.winfo_y() >= templates.card_list_frame.winfo_y() + templates.card_list_frame.winfo_height()
    finally:
        knowledge.close()
        templates.close()


def test_sensitive_page_windows_keep_shared_surfaces_and_native_scrollbars(tk_root):
    class _EmptyStore:
        def list_file_directories(self, *_args, **_kwargs):
            return []

        def list_file_operation_plans(self, *_args, **_kwargs):
            return []

    class _EmptyWorkflowService:
        def list_workflows(self):
            return []

        def list_runs(self, *, limit):
            assert limit == 100
            return []

        def pending_approvals(self):
            return []

    class _EmptyRules:
        def global_enabled(self):
            return False

        def list_rules(self):
            return []

        def list_runs(self, *, limit):
            assert limit == 100
            return []

        def activities(self, *, limit):
            assert limit == 100
            return []

    class _Tasks:
        store = _EmptyStore()

    class _Runtime:
        def refresh(self):
            raise AssertionError("visual regression must not refresh or execute automation")

    file_window = FileWorkspaceWindow(tk_root, object(), _EmptyStore(), _HoldExecutor())
    workflow_window = WorkflowCenterWindow(tk_root, _EmptyWorkflowService(), _HoldExecutor())
    rules_window = AutomationRulesWindow(
        tk_root, _EmptyRules(), _Runtime(), _Tasks(), object(), _HoldExecutor(),
    )
    try:
        tk_root.geometry("1200x900+0+0")
        tk_root.deiconify()
        for window in (file_window.window, workflow_window.window, rules_window.window):
            window.geometry("1100x780+0+0")
            window.deiconify()
        workflow_window.run_detail.configure(state="normal")
        workflow_window.run_detail.delete("1.0", "end")
        workflow_window.run_detail.insert(
            "1.0", "\n".join(
                f"合成运行记录 {index:02d}：用于验证执行详情区域可见且能够纵向滚动。"
                for index in range(24)
            ),
        )
        workflow_window.run_detail.configure(state="disabled")
        tk_root.update_idletasks()
        tk_root.update()
        assert file_window.page_scrollbar.winfo_ismapped()
        assert file_window.results_vscroll.winfo_ismapped()
        assert workflow_window.workflow_list_vscroll.winfo_ismapped()
        assert workflow_window.workflow_detail_vscroll.winfo_ismapped()
        assert workflow_window.approval_list_vscroll.winfo_ismapped()
        assert workflow_window.approval_detail_vscroll.winfo_ismapped()
        assert workflow_window.run_list_vscroll.winfo_ismapped()
        assert workflow_window.run_detail_vscroll.winfo_ismapped()
        assert workflow_window.run_detail.winfo_height() > 0
        assert float(workflow_window.run_detail.yview()[1]) < 1.0
        rules_window.tabs.select(rules_window.rules_tab)
        tk_root.update_idletasks()
        tk_root.update()
        assert rules_window.rule_tree_vscroll.winfo_ismapped()
        assert rules_window.rule_detail_vscroll.winfo_ismapped()
        rules_window.tabs.select(rules_window.runs_tab)
        tk_root.update_idletasks()
        tk_root.update()
        assert rules_window.run_tree_vscroll.winfo_ismapped()
        assert rules_window.run_detail_vscroll.winfo_ismapped()
        rules_window.tabs.select(rules_window.activity_tab)
        tk_root.update_idletasks()
        tk_root.update()
        assert rules_window.activity_tree_vscroll.winfo_ismapped()
        assert rules_window.activity_detail_vscroll.winfo_ismapped()
        assert file_window.window.winfo_children()[0].cget("style") == "SB.TFrame"
        assert workflow_window.window.winfo_children()[0].cget("style") == "SB.TFrame"
        assert rules_window.window.winfo_children()[0].cget("style") == "SB.TFrame"
    finally:
        file_window.close()
        workflow_window.close()
        rules_window.close()


@pytest.mark.parametrize("geometry", ["760x520", "650x480"])
def test_personal_skill_invocation_preview_keeps_controls_visible_and_long_text_scrollable(
    tk_root, geometry,
):
    class _InvocationService:
        def workspace_choices(self):
            return [], False

        def prepare_invocation(self, card_id, version, *, output_name, selected_workspace_id=None):
            return PersonalSkillInvocationPreview(
                "synthetic-preview", card_id, version, "workflow", output_name,
                "合成说明", selected_workspace_id,
                tuple(
                    f"合成步骤 {index:02d}：这是一段用于验证预览滚动与按钮可见性的中文长文本。"
                    for index in range(24)
                ),
                ("后续仍须由工作流中心单独审核",),
                self,
            )

        def discard_preview(self, _preview):
            return None

    dialog = PersonalSkillInvocationDialog(
        tk_root,
        _InvocationService(),
        {
            "card_id": "synthetic-card",
            "name": "合成只读技能卡",
            "description": "仅用于布局测试",
            "kind": "workflow",
            "version": 1,
            "bindings": [],
            "template": {"definition": {"steps": [{"type": "device_status"}]}},
        },
        on_materialized=lambda _result: (_ for _ in ()).throw(
            AssertionError("layout test must not materialize a skill card")
        ),
    )
    try:
        dialog.window.geometry(geometry)
        tk_root.update_idletasks()
        tk_root.update()

        button_frame = next(
            child for child in dialog.window.winfo_children()[0].winfo_children()
            if isinstance(child, ttk.Frame)
            and any(isinstance(item, ttk.Button) for item in child.winfo_children())
        )
        buttons = {
            button.cget("text"): button
            for button in button_frame.winfo_children()
            if isinstance(button, ttk.Button)
        }
        assert set(buttons) == {"确认生成配置", "取消"}
        for button in buttons.values():
            assert button.winfo_ismapped()
            assert button.winfo_y() + button.winfo_height() <= button_frame.winfo_height()
        assert dialog.preview_vscroll.winfo_ismapped()

        dialog.preview_text.yview_moveto(1.0)
        tk_root.update_idletasks()
        assert float(dialog.preview_text.yview()[0]) > 0.0
    finally:
        dialog.close()



def test_feature_navigation_search_and_both_scrollbars_are_available_at_compact_size(tk_root):
    root = tk_root
    view = None
    try:
        view = FeatureNavigationCenter(
            root, _NeverDiagnostics(), _HoldExecutor(),
            on_open=lambda _feature_id: (_ for _ in ()).throw(
                AssertionError("navigation search regression must not open a feature")
            ),
        )
        root.deiconify()
        view.window.geometry("760x500")
        view.window.deiconify()
        root.update_idletasks()
        root.update()
        assert view.tree_vscrollbar.winfo_ismapped()
        xview = tuple(map(float, view.tree.xview()))
        assert (view.tree_scrollbar.winfo_manager() == "pack") == (
            xview[0] > 0.001 or xview[1] < 0.999
        )
        # The compact default layout should avoid an unnecessary horizontal
        # scrollbar. Verify that the same native scrollbar appears and works
        # when the Treeview is deliberately wider than its viewport.
        view.tree.unbind("<Configure>")
        view.tree.column("#0", width=900, minwidth=160, stretch=False)
        root.update_idletasks()
        root.update()
        assert view.tree_scrollbar.winfo_ismapped()
        xview = tuple(map(float, view.tree.xview()))
        assert xview[0] <= 0.001 and xview[1] < 0.999
        assert view.search_entry.winfo_ismapped()
        view.query_var.set("诊断")
        root.update_idletasks()
        root.update()
        assert view.tree.selection() == ("diagnostics.center",)
        assert "diagnostics.center" in view._visible_feature_ids
        assert all(view.tree.exists(item) for item in view._visible_feature_ids)
        view.query_var.set("没有此功能")
        root.update_idletasks()
        root.update()
        assert not view.open_button.instate(["!disabled"])
        assert view.status_var.get() == "没有匹配的功能。"
        view.query_var.set("")
        root.update_idletasks()
        root.update()
        assert view.tree.selection()
        assert view.open_button.instate(["!disabled"])
    finally:
        if view is not None:
            view.close()


def test_list_and_empty_state_never_overlap_in_real_tk(tk_root):
    from super_brain.app import _show_list_or_empty

    root = tk_root
    root.deiconify()
    host = ttk.Frame(root)
    host.pack(fill="both", expand=True)
    listing = tk.Listbox(host)
    listing.insert(tk.END, "合成项目")
    vertical = ttk.Scrollbar(host, orient="vertical", command=listing.yview)
    listing.configure(yscrollcommand=vertical.set)
    empty = ttk.Label(host, text="合成空状态")
    options = ((vertical, {"side": "right", "fill": "y"}),)
    _show_list_or_empty(
        listing, empty, options, has_items=False,
        list_pack={"side": "left", "fill": "both", "expand": True},
    )
    root.update_idletasks()
    assert empty.winfo_ismapped()
    assert listing.winfo_manager() == ""
    assert vertical.winfo_manager() == ""
    _show_list_or_empty(
        listing, empty, options, has_items=True,
        list_pack={"side": "left", "fill": "both", "expand": True},
    )
    root.update_idletasks()
    assert listing.winfo_ismapped()
    assert not empty.winfo_ismapped()
    assert vertical.winfo_ismapped()
    host.destroy()



def test_settings_window_does_not_render_unconnected_placeholder_entries(tk_root):
    from super_brain.settings_gui import SettingsCenterWindow
    from super_brain.control_center import SETTINGS_CATEGORIES

    root = tk_root
    root.deiconify()
    settings = SettingsCenterWindow(
        root, on_navigate=lambda _route: None, status_provider=lambda: {},
    )

    def displayed_texts(widget):
        values = []
        try:
            values.append(str(widget.cget("text")))
        except tk.TclError:
            pass
        for child in widget.winfo_children():
            values.extend(displayed_texts(child))
        return values

    try:
        root.update_idletasks()
        root.update()
        for query in ("浮窗", "采样资源预算", "备份与回退"):
            settings.query_var.set(query)
            root.update_idletasks()
            root.update()
            text = "\n".join(displayed_texts(settings.window))
            assert "没有匹配的设置或功能。" in text
            assert "尚未接入" not in text
            assert "预算调整不在本批设置页中" not in text
            assert "自动恢复尚未接入" not in text
        settings.query_var.set("")
        settings.show_category(
            next(item for item in SETTINGS_CATEGORIES if item.category_id == "notifications")
        )
        root.update_idletasks()
        root.update()
        text = "\n".join(displayed_texts(settings.window))
        assert "勿扰模式" in text
        assert "卡片顺序与浮窗" not in text
    finally:
        settings.close()
