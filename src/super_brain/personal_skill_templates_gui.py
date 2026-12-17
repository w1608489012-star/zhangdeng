"""Tk interface for editing data-only personal skill templates."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, simpledialog, ttk
from typing import Any, Callable

from .ui_copy import reason_label, safe_error_message

from .personal_skill_templates import (
    PersonalSkillInvocationPreview,
    PersonalSkillTemplateError,
    PersonalSkillTemplateService,
    WorkspaceTargetOption,
    WorkspaceTargetChoice,
    WORKSPACE_TARGET_PARAMETER,
    example_workflow_template,
    example_workspace_approval_template,
)
from .ui_preferences import create_scrolled_treeview

def _unique_workspace_label(name: str, version: int, seen: dict[str, int]) -> str:
    base = f"{name}｜版本 {version}"
    seen[base] = seen.get(base, 0) + 1
    return base if seen[base] == 1 else f"{base}（同名项 {seen[base]}）"


_WORKFLOW_STEP_LABELS = {
    "device_status": "读取现有设备状态",
    "diagnostic_summary": "生成只读健康摘要",
    "execution_summary": "生成执行摘要",
    "workspace_check": "检查工作空间配置",
    "authorized_targets_check": "检查工作空间授权目标",
    "notification": "显示本地提醒",
    "record_event": "保存本地事件",
    "approval_launch": "等待审批后请求启动工作空间",
}


class PersonalSkillCenterWindow:
    def __init__(
        self,
        master: tk.Misc,
        service: PersonalSkillTemplateService,
        *,
        on_workspace_created: Callable[[str, int], None],
        on_workflow_created: Callable[[str], None],
        on_close: Callable[[], None] | None = None,
    ):
        self.service = service
        self.on_workspace_created = on_workspace_created
        self.on_workflow_created = on_workflow_created
        self.on_close = on_close
        self.window = tk.Toplevel(master)
        self.window.title("个人技能模板")
        self.window.geometry("1040x700")
        self.window.minsize(820, 560)
        self.window.transient(master.winfo_toplevel())
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self._cards: list[dict[str, Any]] = []
        self._selected: dict[str, Any] | None = None
        self._build()
        self.refresh()

    def _build(self) -> None:
        frame = ttk.Frame(self.window, padding=12, style="SB.TFrame")
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="个人技能模板", style="SB.PageTitle.TLabel").pack(anchor="w")
        ttk.Label(
            frame,
            text=("个人技能卡只保存经过校验的工作空间/工作流模板，不是脚本或权限。"
                  "调用后只生成现有配置；启动仍须进入原页面预览、授权与审批。"),
            wraplength=980, style="SB.Subtitle.TLabel",
        ).pack(anchor="w", pady=(0, 10))
        body = ttk.Frame(frame, style="SB.TFrame")
        body.pack(fill="both", expand=True)
        left = ttk.LabelFrame(body, text="个人技能卡", padding=7, width=320, style="SB.Card.TLabelframe")
        left.pack(side="left", fill="y", padx=(0, 10))
        left.pack_propagate(False)
        list_frame = ttk.Frame(left, style="SB.CardInner.TFrame")
        list_frame.pack(fill="both", expand=True)
        self.card_list_frame = list_frame
        self.card_list = tk.Listbox(list_frame, activestyle="none", exportselection=False)
        self.card_list.pack(side="left", fill="both", expand=True)
        self.card_list_vscroll = ttk.Scrollbar(list_frame, orient="vertical", command=self.card_list.yview)
        self.card_list.configure(yscrollcommand=self.card_list_vscroll.set)
        self.card_list_vscroll.pack(side="right", fill="y")
        self.card_list.bind("<<ListboxSelect>>", self._render_selected)
        actions = ttk.Frame(left, style="SB.TFrame")
        actions.pack(fill="x", pady=(8, 0))
        self.card_actions = actions
        ttk.Button(actions, text="新建", command=self.create_card).grid(row=0, column=0, sticky="ew", padx=2, pady=2)
        ttk.Button(actions, text="查看 / 编辑", command=self.edit_card).grid(row=0, column=1, sticky="ew", padx=2, pady=2)
        ttk.Button(actions, text="复制", command=self.copy_card).grid(row=1, column=0, sticky="ew", padx=2, pady=2)
        ttk.Button(actions, text="启用 / 停用", command=self.toggle_card).grid(row=1, column=1, sticky="ew", padx=2, pady=2)
        ttk.Button(actions, text="调用 / 生成配置", command=self.invoke_card).grid(row=2, column=0, sticky="ew", padx=2, pady=2)
        ttk.Button(actions, text="删除卡片", command=self.delete_card).grid(row=2, column=1, sticky="ew", padx=2, pady=2)
        for column in range(2):
            actions.columnconfigure(column, weight=1)

        right = ttk.LabelFrame(body, text="技能卡说明与目标状态", padding=8, style="SB.Card.TLabelframe")
        right.pack(side="left", fill="both", expand=True)
        detail_frame = ttk.Frame(right, style="SB.CardInner.TFrame")
        detail_frame.pack(fill="both", expand=True)
        self.detail = tk.Text(detail_frame, wrap="word", height=20, state="disabled")
        self.detail_vscroll = ttk.Scrollbar(detail_frame, orient="vertical", command=self.detail.yview)
        self.detail.configure(yscrollcommand=self.detail_vscroll.set)
        self.detail_vscroll.pack(side="right", fill="y")
        self.detail.pack(side="left", fill="both", expand=True)
        ttk.Label(
            frame,
            text="删除只移除技能卡；已经生成的工作空间、工作流配置及运行历史各自保留。",
            wraplength=980, style="SB.Subtitle.TLabel",
        ).pack(anchor="w", pady=(9, 0))

    def refresh(self, select_id: str | None = None) -> None:
        try:
            self._cards = self.service.list_cards()
        except Exception as exc:
            self._cards = []
            self.card_list.delete(0, tk.END)
            self.card_list.insert(tk.END, "配置不可读；原文件未修改")
            self._set_detail(
                "个人技能卡当前无法读取。原有配置未修改；请刷新后再次核对。"
            )
            return
        self.card_list.delete(0, tk.END)
        self._selected = None
        selected_index = None
        for index, card in enumerate(self._cards):
            enabled = "启用" if card["enabled"] else "停用"
            kind = "工作空间" if card["kind"] == "workspace" else "工作流"
            self.card_list.insert(
                tk.END, f"{card['name']}｜{kind}｜v{card['version']}｜{enabled}｜选择后复核目标",
            )
            if select_id == card["card_id"]:
                selected_index = index
        if not self._cards:
            self.card_list.insert(tk.END, "暂无个人技能卡")
        if selected_index is not None:
            self.card_list.selection_set(selected_index)
        elif self._cards:
            self.card_list.selection_set(0)
        self._render_selected()

    def _selected_card(self) -> dict[str, Any] | None:
        selected = self.card_list.curselection()
        if not selected or selected[0] >= len(self._cards):
            return None
        return self._cards[selected[0]]

    def _render_selected(self, _event: object = None) -> None:
        card = self._selected_card()
        self._selected = card
        if card is None:
            if self._cards:
                self._set_detail("选择一张卡片查看目标、步骤和确认要求。")
            else:
                self._set_detail(
                    "暂无个人技能卡。新建或调用只会生成现有配置；后续启动仍须在原页面预览、授权与审批，不会自动执行。"
                )
            return
        try:
            status = self.service.card_status(card)
        except Exception as exc:
            status = {"available": False, "reason": "当前目标状态暂时无法核实。", "targets": [], "dependencies": []}
        kind = "工作空间组合" if card["kind"] == "workspace" else "工作流步骤"
        lines = [
            f"名称：{card['name']}", f"类型：{kind}", f"说明：{card['description'] or '（无）'}",
            f"卡片版本：{card['version']}｜模板版本：{card['template_version']}",
            f"状态：{'启用' if card['enabled'] else '停用'}",
            f"当前目标：{'可用' if status['available'] else reason_label(status['reason'], '目标状态需要核对')}",
            "", "目标 / 步骤：",
        ]
        if card["kind"] == "workspace":
            for index, item in enumerate(card["template"]["items"], 1):
                label = status["targets"][index - 1] if index <= len(status["targets"]) else "目标状态待复核"
                lines.append(f"{index}. {label}")
        else:
            for index, step in enumerate(card["template"]["definition"]["steps"], 1):
                label = self.service._workflow_step_label(step)
                lines.append(f"{index}. {label}")
            if card["bindings"]:
                lines.append("绑定的可替换工作空间目标：")
                for binding in card["bindings"]:
                    row = self.service.store.workspace(binding["workspace_id"])
                    label = str(row["name"]) if row else "工作空间已删除"
                    lines.append(f"• {label}｜版本 {binding['version']}")
        lines.extend(["", "需要的能力与确认："])
        lines.extend(f"• {dependency}" for dependency in status["dependencies"])
        lines.extend([
            "", "调用此卡片只会在用户确认后创建一个独立配置。",
            "技能卡不启动应用、不打开目录、不创建工作流运行，也不授予权限。",
        ])
        self._set_detail("\n".join(lines))

    def _set_detail(self, value: str) -> None:
        self.detail.configure(state="normal")
        self.detail.delete("1.0", tk.END)
        self.detail.insert("1.0", value)
        self.detail.configure(state="disabled")

    def create_card(self) -> None:
        PersonalSkillEditorDialog(self.window, self.service, None, on_saved=self._saved)

    def edit_card(self) -> None:
        card = self._selected_card()
        if card is None:
            return
        PersonalSkillEditorDialog(self.window, self.service, card, on_saved=self._saved)

    def _saved(self, card_id: str) -> None:
        self.refresh(card_id)

    def copy_card(self) -> None:
        card = self._selected_card()
        if card is None:
            return
        name = simpledialog.askstring(
            "复制技能卡", "为副本设置名称：", initialvalue=f"{card['name']}（副本）",
            parent=self.window,
        )
        if name is None:
            return
        try:
            copied = self.service.copy_card(card["card_id"], name)
            self.refresh(copied["card_id"])
        except Exception as exc:
            messagebox.showerror("复制失败", safe_error_message("当前操作", exc), parent=self.window)

    def toggle_card(self) -> None:
        card = self._selected_card()
        if card is None:
            return
        enabling = not bool(card["enabled"])
        action = "启用" if enabling else "停用"
        if not messagebox.askyesno(
            f"{action}个人技能卡",
            f"{action}“{card['name']}”模板？\n\n这不会启动程序或工作流，也不会授予新的操作权限。",
            parent=self.window,
        ):
            return
        try:
            updated = self.service.set_card_enabled(
                card["card_id"], int(card["version"]), enabling,
            )
            self.refresh(updated["card_id"])
        except Exception as exc:
            messagebox.showerror(f"{action}失败", safe_error_message("当前操作", exc), parent=self.window)
            self.refresh(card["card_id"])

    def invoke_card(self) -> None:
        card = self._selected_card()
        if card is None:
            return
        if not bool(card["enabled"]):
            messagebox.showwarning("技能卡已停用", "请先明确启用该卡片。", parent=self.window)
            return
        PersonalSkillInvocationDialog(
            self.window, self.service, card,
            on_materialized=self._materialized,
        )

    def _materialized(self, result) -> None:
        self.refresh()
        if result.kind == "workspace":
            self.on_workspace_created(result.target_id, result.target_version)
        else:
            self.on_workflow_created(result.target_id)

    def delete_card(self) -> None:
        card = self._selected_card()
        if card is None:
            return
        if not messagebox.askyesno(
            "删除个人技能卡",
            f"删除卡片“{card['name']}”？\n\n只删除模板卡片。已生成的工作空间、工作流配置和运行历史不会被删除。",
            parent=self.window,
        ):
            return
        try:
            self.service.delete_card(card["card_id"], int(card["version"]), user_confirmed=True)
            self.refresh()
        except Exception as exc:
            messagebox.showerror("删除失败", safe_error_message("当前操作", exc), parent=self.window)

    def close(self) -> None:
        if self.on_close is not None:
            self.on_close()
        try:
            self.window.destroy()
        except tk.TclError:
            pass


class PersonalSkillEditorDialog:
    def __init__(self, parent, service: PersonalSkillTemplateService,
                 original: dict[str, Any] | None, *, on_saved: Callable[[str], None]):
        self.service = service
        self.original = original
        self.on_saved = on_saved
        self.kind = str(original["kind"]) if original else "workspace"
        self.workspace_items: list[tuple[str, int]] = []
        self.workflow_steps: list[dict[str, Any]] = []
        self.workspace_binding_ids: list[str] = []
        self.workspace_options: list[WorkspaceTargetOption] = []
        self.workspace_choices: list[WorkspaceTargetChoice] = []
        self._workspace_truncated = False
        self._choices_truncated = False

        self.window = tk.Toplevel(parent)
        self.window.title("编辑个人技能卡" if original else "新建个人技能卡")
        self.window.geometry("900x680")
        self.window.minsize(760, 560)
        self.window.transient(parent)
        self.window.grab_set()
        self.window.protocol("WM_DELETE_WINDOW", self.window.destroy)
        self._load_catalogues()
        self._build()
        if original:
            self._load_original(original)
        elif self.kind == "workflow":
            self._set_example()

    def _load_catalogues(self) -> None:
        self.workspace_options, self._workspace_truncated = self.service.workspace_target_options()
        self.workspace_choices, self._choices_truncated = self.service.workspace_choices()

    def _build(self) -> None:
        frame = ttk.Frame(self.window, padding=12)
        frame.pack(fill="both", expand=True)
        top = ttk.Frame(frame)
        top.pack(fill="x")
        ttk.Label(top, text="卡片类型").grid(row=0, column=0, sticky="w", padx=(0, 6), pady=3)
        if self.original:
            self.kind_label = ttk.Label(top, text="工作空间组合" if self.kind == "workspace" else "工作流步骤")
            self.kind_label.grid(row=0, column=1, sticky="w", pady=3)
        else:
            self.kind_var = tk.StringVar(value=self.kind)
            self.kind_choice = ttk.Combobox(
                top, textvariable=self.kind_var, state="readonly", width=24,
                values=("workspace", "workflow"),
            )
            self.kind_choice.grid(row=0, column=1, sticky="w", pady=3)
            self.kind_choice.bind("<<ComboboxSelected>>", self._change_kind)
        ttk.Label(top, text="名称").grid(row=1, column=0, sticky="w", padx=(0, 6), pady=3)
        self.name_var = tk.StringVar(value=str(self.original["name"]) if self.original else "")
        ttk.Entry(top, textvariable=self.name_var, width=64).grid(row=1, column=1, sticky="ew", pady=3)
        ttk.Label(top, text="说明").grid(row=2, column=0, sticky="w", padx=(0, 6), pady=3)
        self.description_var = tk.StringVar(value=str(self.original["description"]) if self.original else "")
        ttk.Entry(top, textvariable=self.description_var, width=64).grid(row=2, column=1, sticky="ew", pady=3)
        top.columnconfigure(1, weight=1)

        self.content = ttk.Frame(frame)
        self.content.pack(fill="both", expand=True, pady=(10, 6))
        self._render_editor_kind()

        self.status_var = tk.StringVar(value="新卡片保存后默认停用；不会自动启动或授予权限。")
        ttk.Label(frame, textvariable=self.status_var, wraplength=850).pack(fill="x", pady=(0, 6))
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x")
        ttk.Button(buttons, text="保存并升版本", command=self.save).pack(side="right", padx=(6, 0))
        ttk.Button(buttons, text="取消", command=self.window.destroy).pack(side="right")

    def _change_kind(self, _event=None) -> None:
        if self.original:
            return
        value = self.kind_var.get()
        if value not in {"workspace", "workflow"}:
            return
        self.kind = value
        self.workspace_items = []
        self.workflow_steps = []
        self.workspace_binding_ids = []
        self._render_editor_kind()
        if self.kind == "workflow":
            self._set_example()

    def _render_editor_kind(self) -> None:
        for child in self.content.winfo_children():
            child.destroy()
        if self.kind == "workspace":
            self._build_workspace_editor()
        else:
            self._build_workflow_editor()

    def _build_workspace_editor(self) -> None:
        ttk.Label(
            self.content,
            text="选择已经登记且当前可用的应用或授权目录。保存的是目标引用与摘要，不保存完整路径；顺序可调整。",
            wraplength=840,
        ).pack(anchor="w", pady=(0, 7))
        if self._workspace_truncated:
            ttk.Label(self.content, text="目标列表已按上限截取；如未找到，请检查已有登记项目。").pack(anchor="w")
        columns = ttk.Frame(self.content)
        columns.pack(fill="both", expand=True)
        left = ttk.LabelFrame(columns, text="已登记目标", padding=6)
        left.pack(side="left", fill="both", expand=True, padx=(0, 6))
        self.target_list = tk.Listbox(left, selectmode="extended", exportselection=False)
        self.target_list.pack(fill="both", expand=True)
        self._target_display_options: list[WorkspaceTargetOption] = []
        for option in self.workspace_options:
            state = "可选" if option.available else f"不可用：{reason_label(option.reason)}"
            kind = "应用" if option.target_type == "application" else "目录"
            self.target_list.insert(tk.END, f"{kind}｜{option.label}｜{state}")
            self._target_display_options.append(option)

        controls = ttk.Frame(columns)
        controls.pack(side="left", fill="y", padx=4)
        ttk.Button(controls, text="添加 →", command=self._add_workspace_targets).pack(fill="x", pady=3)
        ttk.Button(controls, text="← 移除", command=self._remove_workspace_target).pack(fill="x", pady=3)
        ttk.Button(controls, text="上移", command=lambda: self._move_workspace_target(-1)).pack(fill="x", pady=3)
        ttk.Button(controls, text="下移", command=lambda: self._move_workspace_target(1)).pack(fill="x", pady=3)

        right = ttk.LabelFrame(columns, text="工作空间顺序", padding=6)
        right.pack(side="left", fill="both", expand=True, padx=(6, 0))
        self.workspace_list = tk.Listbox(right, exportselection=False)
        self.workspace_list.pack(fill="both", expand=True)
        self._render_workspace_items()

    def _target_option(self, target_type: str, target_id: int) -> WorkspaceTargetOption | None:
        return next((item for item in self.workspace_options
                     if item.target_type == target_type and item.target_id == target_id), None)

    def _workspace_item_label(self, target_type: str, target_id: int) -> str:
        option = self._target_option(target_type, target_id)
        if option is None:
            return f"{target_type} ID {target_id}｜登记项不存在或超出显示上限"
        suffix = "可用" if option.available else f"不可用：{option.reason}"
        return f"{option.label}｜{target_type} ID {target_id}｜{suffix}"

    def _render_workspace_items(self, select: int | None = None) -> None:
        self.workspace_list.delete(0, tk.END)
        for target_type, target_id in self.workspace_items:
            self.workspace_list.insert(tk.END, self._workspace_item_label(target_type, target_id))
        if select is not None and 0 <= select < len(self.workspace_items):
            self.workspace_list.selection_set(select)

    def _add_workspace_targets(self) -> None:
        for index in self.target_list.curselection():
            if index >= len(self._target_display_options):
                continue
            option = self._target_display_options[index]
            if not option.available:
                continue
            key = (option.target_type, option.target_id)
            if key not in self.workspace_items:
                if len(self.workspace_items) >= 30:
                    messagebox.showwarning("项目数量已满", "一个工作空间最多包含 30 项。", parent=self.window)
                    break
                self.workspace_items.append(key)
        self._render_workspace_items()

    def _remove_workspace_target(self) -> None:
        selected = tuple(self.workspace_list.curselection())
        for index in reversed(selected):
            del self.workspace_items[index]
        self._render_workspace_items()

    def _move_workspace_target(self, delta: int) -> None:
        selected = self.workspace_list.curselection()
        if not selected:
            return
        index = selected[0]
        destination = index + delta
        if not 0 <= destination < len(self.workspace_items):
            return
        self.workspace_items[index], self.workspace_items[destination] = (
            self.workspace_items[destination], self.workspace_items[index],
        )
        self._render_workspace_items(destination)

    def _build_workflow_editor(self) -> None:
        ttk.Label(
            self.content,
            text="从封闭的内置步骤清单组合 2–8 步。审批与启动会成对插入；失败固定停止。",
            wraplength=840,
        ).pack(anchor="w", pady=(0, 7))
        preset_row = ttk.Frame(self.content)
        preset_row.pack(fill="x", pady=(0, 6))
        ttk.Button(
            preset_row, text="载入示例：设备状态 + 健康摘要", command=self._set_example,
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            preset_row, text="载入示例：检查并审批工作空间启动", command=self._set_workspace_example,
        ).pack(side="left")

        target_frame = ttk.LabelFrame(self.content, text="可替换的工作空间目标", padding=6)
        target_frame.pack(fill="x", pady=(0, 7))
        self.workspace_choice_var = tk.StringVar()
        self.workspace_choice = ttk.Combobox(
            target_frame, textvariable=self.workspace_choice_var, state="readonly", width=54,
        )
        self.workspace_choice.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self._workspace_choice_by_label: dict[str, WorkspaceTargetChoice] = {}
        self._render_workspace_choices()
        ttk.Button(target_frame, text="添加绑定", command=self._add_workspace_binding).pack(side="left", padx=2)
        ttk.Button(target_frame, text="移除绑定", command=self._remove_workspace_binding).pack(side="left", padx=2)
        self.binding_list = tk.Listbox(target_frame, height=3, exportselection=False)
        self.binding_list.pack(side="left", fill="x", expand=True, padx=(8, 0))
        self._render_bindings()
        if self._choices_truncated:
            ttk.Label(self.content, text="已绑定工作空间显示上限为 30；请先整理现有工作空间列表。").pack(anchor="w")

        controls = ttk.LabelFrame(self.content, text="添加一个受审核步骤", padding=6)
        controls.pack(fill="x", pady=(0, 7))
        self.step_type_var = tk.StringVar(value=_WORKFLOW_STEP_LABELS["device_status"])
        self.step_type = ttk.Combobox(
            controls, textvariable=self.step_type_var, state="readonly", width=36,
            values=tuple(_WORKFLOW_STEP_LABELS.values()),
        )
        self.step_type.pack(side="left", padx=(0, 5))
        self.step_type.bind("<<ComboboxSelected>>", self._update_step_help)
        self.step_title_var = tk.StringVar()
        ttk.Entry(controls, textvariable=self.step_title_var, width=18).pack(side="left", padx=3)
        self.step_text_var = tk.StringVar()
        ttk.Entry(controls, textvariable=self.step_text_var, width=30).pack(side="left", padx=3)
        ttk.Button(controls, text="添加步骤", command=self._add_workflow_step).pack(side="left", padx=3)
        self.step_help_var = tk.StringVar(value="只读步骤不需要文字参数；工作空间步骤需先添加绑定。")
        ttk.Label(self.content, textvariable=self.step_help_var, wraplength=840).pack(anchor="w", pady=(0, 6))

        steps_frame = ttk.LabelFrame(self.content, text="工作流步骤顺序", padding=6)
        steps_frame.pack(fill="both", expand=True)
        self.step_list = tk.Listbox(steps_frame, exportselection=False)
        self.step_list.pack(side="left", fill="both", expand=True)
        step_buttons = ttk.Frame(steps_frame)
        step_buttons.pack(side="left", fill="y", padx=(7, 0))
        ttk.Button(step_buttons, text="上移", command=lambda: self._move_step(-1)).pack(fill="x", pady=3)
        ttk.Button(step_buttons, text="下移", command=lambda: self._move_step(1)).pack(fill="x", pady=3)
        ttk.Button(step_buttons, text="移除", command=self._remove_step).pack(fill="x", pady=3)
        self._render_steps()

    def _render_workspace_choices(self) -> None:
        self._workspace_choice_by_label = {}
        labels = []
        seen_labels: dict[str, int] = {}
        for item in self.workspace_choices:
            state = "可用" if item.available else f"不可用：{reason_label(item.reason)}"
            label = f"{_unique_workspace_label(item.name, item.version, seen_labels)}｜{state}"
            labels.append(label)
            self._workspace_choice_by_label[label] = item
        self.workspace_choice["values"] = tuple(labels)

    def _render_bindings(self) -> None:
        self.binding_list.delete(0, tk.END)
        for workspace_id in self.workspace_binding_ids:
            choice = next((item for item in self.workspace_choices if item.workspace_id == workspace_id), None)
            if choice is None:
                self.binding_list.insert(tk.END, "工作空间已删除或无法读取；原模板绑定记录仍保留。")
            else:
                state = "可用" if choice.available else f"需核对：{reason_label(choice.reason)}"
                self.binding_list.insert(tk.END, f"{choice.name}｜v{choice.version}｜{state}")

    def _add_workspace_binding(self) -> None:
        choice = self._workspace_choice_by_label.get(self.workspace_choice_var.get())
        if choice is None or not choice.available:
            messagebox.showwarning("不能绑定", "请选择一个当前有效的工作空间。", parent=self.window)
            return
        if choice.workspace_id not in self.workspace_binding_ids:
            if len(self.workspace_binding_ids) >= 30:
                messagebox.showwarning("绑定数量已满", "一个模板最多绑定 30 个工作空间。", parent=self.window)
                return
            self.workspace_binding_ids.append(choice.workspace_id)
            self._render_bindings()

    def _remove_workspace_binding(self) -> None:
        selected = tuple(self.binding_list.curselection())
        for index in reversed(selected):
            del self.workspace_binding_ids[index]
        self._render_bindings()

    def _update_step_help(self, _event=None) -> None:
        kind = next((key for key, value in _WORKFLOW_STEP_LABELS.items()
                     if value == self.step_type_var.get()), "")
        if kind in {"workspace_check", "authorized_targets_check"}:
            self.step_help_var.set("需要先绑定工作空间；调用时用户需明确选择一个目标。")
        elif kind == "approval_launch":
            self.step_help_var.set("会原子添加相邻的审批与启动步骤；实际启动仍由原工作流审批处理。")
        elif kind in {"notification", "record_event"}:
            self.step_help_var.set("标题和文字参数仅保存在模板/工作流中，限制为白名单字段；不能作为代码执行。")
        else:
            self.step_help_var.set("此步骤复用已有只读本地能力，无自定义代码参数。")

    def _selected_workspace_binding(self) -> str:
        choice = self._workspace_choice_by_label.get(self.workspace_choice_var.get())
        if choice is None or not choice.available:
            raise PersonalSkillTemplateError("请选择一个当前有效的工作空间目标。")
        if choice.workspace_id not in self.workspace_binding_ids:
            self.workspace_binding_ids.append(choice.workspace_id)
            self._render_bindings()
        return choice.workspace_id

    def _add_workflow_step(self) -> None:
        kind = next((key for key, value in _WORKFLOW_STEP_LABELS.items()
                     if value == self.step_type_var.get()), "")
        step_id = self._next_step_id()
        previous_steps = [dict(item) for item in self.workflow_steps]
        previous_bindings = list(self.workspace_binding_ids)
        try:
            if kind in {"device_status", "diagnostic_summary", "execution_summary"}:
                self.workflow_steps.append({"id": step_id, "type": kind})
            elif kind in {"workspace_check", "authorized_targets_check"}:
                self._selected_workspace_binding()
                self.workflow_steps.append({
                    "id": step_id, "type": kind, "workspace_id": WORKSPACE_TARGET_PARAMETER,
                })
            elif kind == "approval_launch":
                workspace_id = self._selected_workspace_binding()
                prompt = self.step_text_var.get().strip() or "请检查启动计划并决定是否继续。"
                self.workflow_steps.extend([
                    {"id": step_id + "_approval", "type": "approval",
                     "workspace_id": WORKSPACE_TARGET_PARAMETER, "prompt": prompt},
                    {"id": step_id + "_launch", "type": "workspace_launch",
                     "workspace_id": WORKSPACE_TARGET_PARAMETER},
                ])
                if workspace_id not in self.workspace_binding_ids:
                    self.workspace_binding_ids.append(workspace_id)
            elif kind in {"notification", "record_event"}:
                content = self.step_text_var.get().strip()
                title = self.step_title_var.get().strip()
                if not title or not content:
                    raise PersonalSkillTemplateError("请填写标题和文字参数。")
                content_key = "message" if kind == "notification" else "note"
                self.workflow_steps.append({
                    "id": step_id, "type": kind, "title": title, content_key: content,
                })
            else:
                raise PersonalSkillTemplateError("步骤不在内置白名单中。")
            if len(self.workflow_steps) > 8:
                raise PersonalSkillTemplateError("工作流最多包含 8 个步骤。")
            self._render_bindings()
            self._render_steps()
        except Exception as exc:
            self.workflow_steps = previous_steps
            self.workspace_binding_ids = previous_bindings
            self._render_bindings()
            self._render_steps()
            messagebox.showwarning("不能添加步骤", safe_error_message("当前操作", exc), parent=self.window)

    def _next_step_id(self) -> str:
        index = 1
        used = {str(step.get("id")) for step in self.workflow_steps}
        while f"step_{index}" in used:
            index += 1
        return f"step_{index}"

    def _render_steps(self, select: int | None = None) -> None:
        if not hasattr(self, "step_list"):
            return
        self.step_list.delete(0, tk.END)
        for index, step in enumerate(self.workflow_steps, 1):
            label = self.service._workflow_step_label(step)
            self.step_list.insert(tk.END, f"{index}. {label}")
        if select is not None and 0 <= select < len(self.workflow_steps):
            self.step_list.selection_set(select)

    def _move_step(self, delta: int) -> None:
        selected = self.step_list.curselection()
        if not selected:
            return
        index = selected[0]
        destination = index + delta
        if not 0 <= destination < len(self.workflow_steps):
            return
        self.workflow_steps[index], self.workflow_steps[destination] = (
            self.workflow_steps[destination], self.workflow_steps[index],
        )
        self._render_steps(destination)

    def _remove_step(self) -> None:
        selected = tuple(self.step_list.curselection())
        for index in reversed(selected):
            del self.workflow_steps[index]
        self._render_steps()

    def _set_example(self) -> None:
        self.workflow_steps = example_workflow_template()["steps"]
        self.workspace_binding_ids = []
        if hasattr(self, "name_var"):
            self.name_var.set("设备状态与健康摘要")
            self.description_var.set("读取现有设备状态并生成只读健康诊断摘要。")
        self._render_bindings()
        self._render_steps()

    def _set_workspace_example(self) -> None:
        try:
            workspace_id = self._selected_workspace_binding()
            self.workflow_steps = example_workspace_approval_template()["steps"]
            self.workspace_binding_ids = [workspace_id]
            self.name_var.set("检查并审批工作空间启动")
            self.description_var.set("检查当前工作空间，展示计划并等待用户逐次审批。")
            self._render_bindings()
            self._render_steps()
        except Exception as exc:
            messagebox.showwarning("需要工作空间目标", safe_error_message("当前操作", exc), parent=self.window)

    def _load_original(self, card: dict[str, Any]) -> None:
        if card["kind"] == "workspace":
            self.workspace_items = [
                (str(item["target_type"]), int(item["target_id"]))
                for item in card["template"]["items"]
            ]
            self._render_workspace_items()
        else:
            self.workflow_steps = [dict(step) for step in card["template"]["definition"]["steps"]]
            self.workspace_binding_ids = [str(item["workspace_id"]) for item in card["bindings"]]
            self._render_bindings()
            self._render_steps()

    def save(self) -> None:
        name = self.name_var.get()
        description = self.description_var.get()
        try:
            if self.kind == "workspace":
                if not self.workspace_items:
                    raise PersonalSkillTemplateError("请至少添加一个有效目标。")
                if self.original:
                    card = self.service.update_card(
                        self.original["card_id"], int(self.original["version"]), name, description,
                        {"items": [{"target_type": kind, "target_id": target_id}
                                   for kind, target_id in self.workspace_items]},
                        [],
                    )
                else:
                    card = self.service.create_workspace_card(
                        name, description, list(self.workspace_items),
                    )
            else:
                definition = {"on_failure": "stop", "steps": self.workflow_steps}
                if self.original:
                    card = self.service.update_card(
                        self.original["card_id"], int(self.original["version"]), name, description,
                        {"definition": definition},
                        [{"workspace_id": item} for item in self.workspace_binding_ids],
                    )
                else:
                    card = self.service.create_workflow_card(
                        name, description, definition, list(self.workspace_binding_ids),
                    )
            self.on_saved(card["card_id"])
            self.window.destroy()
        except Exception as exc:
            self.status_var.set(safe_error_message("技能卡保存", exc))
            messagebox.showerror("技能卡未保存", safe_error_message("技能卡保存", exc), parent=self.window)


class PersonalSkillInvocationDialog:
    def __init__(self, parent, service: PersonalSkillTemplateService,
                 card: dict[str, Any], *, on_materialized: Callable[[Any], None]):
        self.service = service
        self.card = card
        self.on_materialized = on_materialized
        self.preview: PersonalSkillInvocationPreview | None = None
        self.workspace_choices: list[WorkspaceTargetChoice] = []
        self.choice_by_label: dict[str, WorkspaceTargetChoice] = {}
        self.window = tk.Toplevel(parent)
        self.window.title("预览个人技能卡调用")
        self.window.geometry("760x520")
        self.window.minsize(640, 480)
        self.window.transient(parent)
        self.window.grab_set()
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self._build()
        self._load_choices()
        self._update_preview()

    def _build(self) -> None:
        frame = ttk.Frame(self.window, padding=12)
        frame.pack(fill="both", expand=True)
        ttk.Label(
            frame,
            text=(f"卡片：{self.card['name']}｜版本 {self.card['version']}。"
                  "此处仅预览和生成配置；不会启动应用、打开目录或运行工作流。"),
            wraplength=700,
        ).pack(anchor="w", pady=(0, 8))
        name_row = ttk.Frame(frame)
        name_row.pack(fill="x", pady=(0, 6))
        ttk.Label(name_row, text="新配置名称").pack(side="left", padx=(0, 6))
        self.output_name_var = tk.StringVar(value=f"{self.card['name']}（新配置）")
        self.output_name_entry = ttk.Entry(name_row, textvariable=self.output_name_var)
        self.output_name_entry.pack(side="left", fill="x", expand=True)
        self.output_name_var.trace_add("write", lambda *_: self._update_preview())

        self.workspace_row = ttk.Frame(frame)
        ttk.Label(self.workspace_row, text="本次工作空间目标").pack(side="left", padx=(0, 6))
        self.workspace_var = tk.StringVar()
        self.workspace_combo = ttk.Combobox(
            self.workspace_row, textvariable=self.workspace_var, state="readonly",
        )
        self.workspace_combo.pack(side="left", fill="x", expand=True)
        self.workspace_combo.bind("<<ComboboxSelected>>", lambda _event: self._update_preview())

        preview_frame = ttk.LabelFrame(frame, text="最终目标、步骤与权限依赖", padding=6)
        preview_frame.pack(fill="both", expand=True, pady=(8, 6))
        preview_body = ttk.Frame(preview_frame)
        preview_body.pack(fill="both", expand=True)
        self.preview_text = tk.Text(preview_body, wrap="word", state="disabled", height=6)
        self.preview_vscroll = ttk.Scrollbar(
            preview_body, orient="vertical", command=self.preview_text.yview,
        )
        self.preview_vscroll.pack(side="right", fill="y")
        self.preview_text.pack(side="left", fill="both", expand=True)
        self.preview_text.configure(yscrollcommand=self.preview_vscroll.set)
        self.status_var = tk.StringVar(value="")
        ttk.Label(frame, textvariable=self.status_var, wraplength=700).pack(fill="x", pady=(0, 6))
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x")
        ttk.Button(buttons, text="确认生成配置", command=self.confirm).pack(side="right", padx=(6, 0))
        ttk.Button(buttons, text="取消", command=self.close).pack(side="right")
        self.confirm_button = buttons.winfo_children()[0]

    def _load_choices(self) -> None:
        if self.card["kind"] != "workflow":
            return
        needs_workspace = any(
            "workspace_id" in step for step in self.card["template"]["definition"]["steps"]
        )
        if not needs_workspace:
            return
        self.workspace_row.pack(fill="x", pady=(0, 4))
        all_choices, _truncated = self.service.workspace_choices()
        bound = {item["workspace_id"] for item in self.card["bindings"]}
        self.workspace_choices = [item for item in all_choices if item.workspace_id in bound]
        labels = []
        seen_labels: dict[str, int] = {}
        for item in self.workspace_choices:
            state = "可选" if item.available else f"不可用：{reason_label(item.reason)}"
            label = f"{_unique_workspace_label(item.name, item.version, seen_labels)}｜{state}"
            labels.append(label)
            self.choice_by_label[label] = item
        self.workspace_combo["values"] = tuple(labels)
        if len([item for item in self.workspace_choices if item.available]) == 1:
            only = next(item for item in self.workspace_choices if item.available)
            label = next(key for key, value in self.choice_by_label.items() if value == only)
            self.workspace_var.set(label)

    def _selected_workspace_id(self) -> str | None:
        choice = self.choice_by_label.get(self.workspace_var.get())
        return choice.workspace_id if choice is not None and choice.available else None

    def _update_preview(self) -> None:
        if self.preview is not None:
            self.service.discard_preview(self.preview)
            self.preview = None
        try:
            self.preview = self.service.prepare_invocation(
                self.card["card_id"], int(self.card["version"]),
                output_name=self.output_name_var.get(),
                selected_workspace_id=self._selected_workspace_id(),
            )
            lines = [f"将创建：{'工作空间配置' if self.preview.kind == 'workspace' else '默认停用的工作流'}",
                     f"名称：{self.preview.output_name}", "", "最终目标 / 步骤："]
            lines.extend(f"• {line}" for line in self.preview.plan_lines)
            lines.extend(["", "需要的现有能力与后续确认："])
            lines.extend(f"• {dependency}" for dependency in self.preview.dependencies)
            lines.extend([
                "", "确认只创建配置，不执行任何应用、目录或工作流动作。",
                "关闭此预览或选择取消，不会生成配置或工作流运行。",
            ])
            self._set_preview_text("\n".join(lines))
            self.status_var.set("目标与卡片版本已复核；确认后仍会在写入前再次复核。")
            self.confirm_button.configure(state="normal")
        except Exception as exc:
            message = safe_error_message("预览", exc)
            self._set_preview_text("当前无法安全生成预览。\n\n" + message)
            self.status_var.set(message)
            self.confirm_button.configure(state="disabled")

    def _set_preview_text(self, value: str) -> None:
        self.preview_text.configure(state="normal")
        self.preview_text.delete("1.0", tk.END)
        self.preview_text.insert("1.0", value)
        self.preview_text.configure(state="disabled")

    def confirm(self) -> None:
        if self.preview is None:
            return
        if not messagebox.askyesno(
            "确认生成配置",
            "确认只创建该工作空间/工作流配置并打开原有管理界面？\n\n"
            "不会启动应用、打开目录或创建工作流运行。",
            parent=self.window,
        ):
            return
        preview, self.preview = self.preview, None
        try:
            result = self.service.materialize(preview, user_confirmed=True)
        except Exception as exc:
            message = safe_error_message("确认", exc, uncertain=True)
            self.status_var.set(message)
            self._set_preview_text(
                "预览已失效或目标发生变化。没有发起应用/目录启动，也没有创建工作流运行。\n\n"
                + message
            )
            self.confirm_button.configure(state="disabled")
            return
        self.window.destroy()
        self.on_materialized(result)

    def close(self) -> None:
        if self.preview is not None:
            self.service.discard_preview(self.preview)
            self.preview = None
        try:
            self.window.destroy()
        except tk.TclError:
            pass
