"""ZD-UI-COPY02 plain-language and diagnostic-detail regressions."""

from __future__ import annotations

import ast
from pathlib import Path
from types import SimpleNamespace
import tkinter as tk
from tkinter import ttk
import unittest


ROOT = Path(__file__).resolve().parents[1] / "src" / "super_brain"


class UserFacingErrorCopyTests(unittest.TestCase):
    def test_error_messages_hide_raw_paths_and_uncertain_result_blocks_retry(self) -> None:
        from super_brain.ui_copy import safe_error_message

        raw = PermissionError(r"C:\Users\private\SuperBrain\data.sqlite3: UPDATE failed")
        ordinary = safe_error_message("授权", raw)
        self.assertIn("授权未完成", ordinary)
        self.assertNotIn("C:\\Users", ordinary)
        self.assertNotIn("UPDATE", ordinary)

        uncertain = safe_error_message("任务取消", raw, uncertain=True)
        self.assertIn("结果尚未确认", uncertain)
        self.assertIn("请勿重复提交", uncertain)
        self.assertNotIn("data.sqlite3", uncertain)

    def test_unknown_state_and_reason_are_never_echoed_as_internal_codes(self) -> None:
        from super_brain.ui_copy import reason_label, skill_label, task_state_label
        from super_brain.personal_knowledge_gui import _index_state_label
        from super_brain.personal_skill_templates_gui import _unique_workspace_label
        from super_brain.quick_commands_gui import _availability_reason, _module_label

        self.assertEqual(task_state_label("brand_new_internal_state"), "需要核对")
        self.assertEqual(
            reason_label("private_sqlite_failure_code"),
            "原因需在详细记录中核对",
        )
        self.assertEqual(reason_label("设备状态无法确认"), "设备状态无法确认")
        self.assertEqual(reason_label("授权目录异常：C:\\Users\\private\\data"), "原因需在详细记录中核对")
        self.assertEqual(reason_label("读取失败：SQLITE_BUSY"), "原因需在详细记录中核对")
        self.assertEqual(skill_label("filesystem.search"), "搜索已授权目录")
        self.assertEqual(_availability_reason("技能已停用：app.launch"), "此功能当前已停用。")
        self.assertEqual(_module_label("unknown.module"), "本地功能")
        self.assertEqual(_index_state_label("new_internal_state"), "需要核实")
        seen = {}
        first = _unique_workspace_label("合成工作空间", 2, seen)
        second = _unique_workspace_label("合成工作空间", 2, seen)
        self.assertEqual(first, "合成工作空间｜版本 2")
        self.assertEqual(second, "合成工作空间｜版本 2（同名项 2）")
        self.assertNotIn("workspace-id", first + second)

    def test_ui_error_surfaces_do_not_interpolate_exception_text(self) -> None:
        paths = (
            "app.py", "automation_gui.py", "automation_rules_gui.py",
            "coordination_gui.py", "file_gui.py", "personal_knowledge_gui.py",
            "personal_skill_templates_gui.py", "quick_commands_gui.py",
            "scenarios_gui.py", "workflow_gui.py",
        )
        for name in paths:
            tree = ast.parse((ROOT / name).read_text(encoding="utf-8-sig"), filename=name)
            for call in ast.walk(tree):
                if not isinstance(call, ast.Call):
                    continue
                func = call.func
                attr = func.attr if isinstance(func, ast.Attribute) else ""
                if attr not in {
                    "showerror", "showwarning", "showinfo", "set",
                    "_set_detail", "_set_text",
                }:
                    continue
                rendered = ast.unparse(call)
                if "exc" in rendered:
                    with self.subTest(file=name, call=rendered):
                        self.assertTrue(
                            any(helper in rendered for helper in ("safe_error_message(", "reason_label(")),
                            "UI output that refers to an exception must use a safe, translated message.",
                        )

    def test_task_history_keeps_raw_audit_fields_behind_explicit_toggle(self) -> None:
        code = (ROOT / "app.py").read_text(encoding="utf-8-sig")
        self.assertIn("task_details_advanced = tk.BooleanVar(value=False)", code)
        self.assertIn('text="显示详细记录（高级）"', code)
        self.assertIn("if task_details_advanced.get():", code)
        self.assertIn("event['details_json']", code)
        self.assertIn("item['reason']", code)


class TkDiagnosticDetailTests(unittest.TestCase):
    def _root(self):
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk is unavailable: {exc}")
        root.withdraw()
        self.addCleanup(root.destroy)
        return root

    def test_quick_command_details_hide_internal_skill_and_unknown_module_codes(self) -> None:
        from super_brain.quick_commands import QuickCommand
        from super_brain.quick_commands_gui import QuickCommandCenter

        root = self._root()
        item = QuickCommand(
            command_id="skill.file.search",
            name="本地文件搜索",
            purpose="进入已授权目录搜索。",
            module="internal.module.key",
            aliases=(),
            action="files",
            required_skill="filesystem.search",
        )
        tree = ttk.Treeview(root, columns=("name",), show="headings")
        tree.insert("", "end", iid=item.command_id, values=(item.name,))
        tree.selection_set(item.command_id)
        window = object.__new__(QuickCommandCenter)
        window.tree = tree
        window._row_by_id = {item.command_id: item}
        window.detail_var = tk.StringVar(root)
        window.render_details()
        rendered = window.detail_var.get()
        self.assertIn("所属功能：本地功能", rendered)
        self.assertIn("关联功能：搜索已授权目录", rendered)
        self.assertNotIn("skill.file.search", rendered)
        self.assertNotIn("filesystem.search", rendered)
        self.assertNotIn("internal.module.key", rendered)

    def test_personal_skill_binding_hides_missing_workspace_id(self) -> None:
        from super_brain.personal_skill_templates_gui import PersonalSkillEditorDialog

        root = self._root()
        window = object.__new__(PersonalSkillEditorDialog)
        window.binding_list = tk.Listbox(root)
        window.workspace_binding_ids = ["private-workspace-id"]
        window.workspace_choices = []
        window._render_bindings()
        rendered = window.binding_list.get(0)
        self.assertIn("工作空间已删除或无法读取", rendered)
        self.assertNotIn("private-workspace-id", rendered)

    def test_file_task_failure_and_event_json_are_visible_only_in_advanced_detail(self) -> None:
        from super_brain.file_gui import FileWorkspaceWindow

        root = self._root()
        raw = r"C:\Users\private\folder\data.sqlite3: access denied"
        task = {
            "task_id": "file-private-task-id",
            "status": "unknown",
            "skill_id": "filesystem.search",
            "authorization_decision": "unknown",
            "created_at_utc": "2026-11-02T12:00:00Z",
            "failure_reason": raw,
        }
        events = [{
            "occurred_at_utc": "2026-11-02T12:00:01Z",
            "event_name": "file_search_failed",
            "status": "unknown",
            "details_json": '{"private":"file_event"}',
        }]

        class Store:
            def get_task(self, task_id):
                return task

            def task_events(self, task_id):
                return events

        window = object.__new__(FileWorkspaceWindow)
        window.store = Store()
        window.window = root
        window._selected_plan_id = lambda: "file-private-task-id"
        window.show_selected_plan_details()
        root.update_idletasks()
        dialog = root.winfo_children()[0]
        self.assertIn("高级", dialog.title())
        body = dialog.winfo_children()[0]
        view = next(child for child in body.winfo_children() if isinstance(child, tk.Text))
        detail = view.get("1.0", "end-1c")
        self.assertIn(raw, detail)
        self.assertIn("file-private-task-id", detail)
        self.assertIn("file_event", detail)
        self.assertIn("结果未知", detail)

    def test_workflow_run_hides_raw_failure_by_default_and_retains_advanced_record(self) -> None:
        from super_brain.workflow_gui import WorkflowCenterWindow

        root = self._root()
        raw = r"C:\Users\private\SuperBrain\data.sqlite3: worker_exit_result_unknown"
        run = {
            "run_id": "run-private-id",
            "workflow_name": "合成工作流",
            "workflow_version": 7,
            "state": "unknown",
            "failure_reason": raw,
            "steps": [{
                "step_order": 0,
                "step_type": "workspace_launch",
                "state": "unknown",
                "attempt_count": 1,
                "result": {"internal": "private_result"},
                "failure_reason": raw,
            }],
        }

        class Service:
            def run(self, run_id):
                return run

            def activities_for_run(self, run_id):
                return []

        window = object.__new__(WorkflowCenterWindow)
        window.service = Service()
        window.window = root
        window.run_detail = tk.Text(root)
        window._advanced_details = tk.BooleanVar(root, value=False)
        window._selected_run_id = lambda: "run-private-id"
        window._render_run()
        ordinary = window.run_detail.get("1.0", "end-1c")
        self.assertIn("结果未知", ordinary)
        self.assertIn("本次未能完成", ordinary)
        self.assertNotIn(raw, ordinary)
        self.assertNotIn("private_result", ordinary)
        self.assertNotIn("run-private-id", ordinary)

        window._advanced_details.set(True)
        window._render_run()
        advanced = window.run_detail.get("1.0", "end-1c")
        self.assertIn(raw, advanced)
        self.assertIn("private_result", advanced)

    def test_rule_history_hides_raw_evidence_by_default_and_retains_advanced_record(self) -> None:
        from super_brain.automation_rules_gui import AutomationRulesWindow

        root = self._root()
        raw = r"C:\Users\private\audit.sqlite3: action_outcome_unknown"
        run = {
            "run_id": "run-private-id",
            "rule_name": "合成规则",
            "rule_version": 3,
            "triggered_at_utc": "2026-11-02T12:00:00Z",
            "trigger_kind": "device_event",
            "state": "unknown",
            "action_type": "notification",
            "scheduled_for_utc": None,
            "trigger_evidence": {"raw": "private_evidence"},
            "failure_reason": raw,
        }
        events = [{
            "occurred_at_utc": "2026-11-02T12:00:01Z",
            "event_name": "action_outcome_unknown",
            "state": "unknown",
            "details_json": '{"private":"event_detail"}',
        }]

        class Rules:
            def run(self, run_id):
                return run

            def run_events(self, run_id):
                return events

        tree = ttk.Treeview(root, columns=("run",), show="headings")
        tree.insert("", "end", iid="run-private-id", values=("合成规则",))
        tree.selection_set("run-private-id")
        window = object.__new__(AutomationRulesWindow)
        window.rules = Rules()
        window.run_tree = tree
        window._run_ids = ["run-private-id"]
        window.run_detail = tk.Text(root)
        window._advanced_details = tk.BooleanVar(root, value=False)
        window._show_run_detail()
        ordinary = window.run_detail.get("1.0", "end-1c")
        self.assertIn("设备状态变化", ordinary)
        self.assertIn("结果未知", ordinary)
        self.assertIn("本次操作未完成", ordinary)
        self.assertNotIn(raw, ordinary)
        self.assertNotIn("private_evidence", ordinary)
        self.assertNotIn("run-private-id", ordinary)

        window._advanced_details.set(True)
        window._show_run_detail()
        advanced = window.run_detail.get("1.0", "end-1c")
        self.assertIn(raw, advanced)
        self.assertIn("private_evidence", advanced)
        self.assertIn("event_detail", advanced)

    def test_workflow_preview_and_approval_use_plain_labels_but_keep_exact_target(self) -> None:
        from super_brain.workflow_gui import _approval_text, _workflow_step_summary

        class Store:
            def workspace(self, workspace_id):
                self.last_id = workspace_id
                return {"name": "合成工作空间"}

        class Service:
            store = Store()

        service = Service()
        summary = _workflow_step_summary(
            service, 1, {"id": "private-step-id", "type": "workspace_launch",
                         "workspace_id": "private-workspace-id"},
        )
        self.assertIn("合成工作空间", summary)
        self.assertNotIn("private-step-id", summary)
        self.assertNotIn("private-workspace-id", summary)
        self.assertNotIn("{", summary)

        approval = {
            "workflow_name": "合成流程",
            "expires_at_utc": "2026-11-02T12:10:00Z",
            "required_permissions": ["application.launch"],
            "target": {
                "operation": "application.launch",
                "workspace_name": "合成工作空间",
                "device_state": "unknown",
                "items": [{
                    "item_index": 0,
                    "target_type": "application",
                    "display_name": "合成应用",
                    "target_path": r"C:\Test\safe-app.exe",
                    "state": "ready",
                }],
            },
            "run_id": "private-run-id",
            "step_id": "private-step-id",
            "plan_version": "private-plan-version",
        }
        rendered = _approval_text(approval)
        self.assertIn("启动已登记应用", rendered)
        self.assertIn(r"C:\Test\safe-app.exe", rendered)
        self.assertIn("可执行", rendered)
        self.assertNotIn("private-run-id", rendered)
        self.assertNotIn("private-step-id", rendered)
        self.assertNotIn("private-plan-version", rendered)



class FinalPlainLanguageCopyTests(unittest.TestCase):
    def test_skill_center_normal_copy_hides_manifest_details_and_advanced_copy_retains_them(self) -> None:
        from super_brain.app import _SKILL_PERMISSION_LABELS, _skill_detail_text, _skill_list_label, _skill_user_copy
        from super_brain.skills import BUILTIN_SKILLS

        self.assertEqual(len(_SKILL_PERMISSION_LABELS), 9)
        for manifest in BUILTIN_SKILLS:
            with self.subTest(skill=manifest.name):
                normal_list = _skill_list_label(manifest, True)
                stopped_list = _skill_list_label(manifest, False)
                normal_detail = _skill_detail_text(manifest, True)
                stopped_detail = _skill_detail_text(manifest, False)
                advanced = _skill_detail_text(manifest, True, advanced=True)
                display_name, display_purpose = _skill_user_copy(manifest)

                self.assertEqual(normal_list, f"{display_name}｜已启用")
                self.assertEqual(stopped_list, f"{display_name}｜已停用")
                self.assertIn(display_name, normal_detail)
                self.assertIn(display_purpose, normal_detail)
                self.assertNotIn(manifest.name, normal_list)
                self.assertNotIn(f"功能：{manifest.name}", normal_detail)
                self.assertNotIn(f"用途：{manifest.purpose}", normal_detail)
                self.assertIn(f"原始功能名称：{manifest.name}", advanced)
                self.assertIn(f"原始用途说明：{manifest.purpose}", advanced)
                self.assertIn("当前状态：已启用", normal_detail)
                self.assertIn("当前状态：已停用", stopped_detail)
                self.assertIn("权限范围：", normal_detail)
                self.assertIn("不会通过此功能连接网络", normal_detail)
                self.assertNotIn(manifest.skill_id, normal_list + normal_detail)
                self.assertNotIn(manifest.version, normal_list + normal_detail)
                for permission in manifest.permissions:
                    self.assertIn(permission, advanced)
                    self.assertNotIn(permission, normal_list + normal_detail)
                    self.assertIn(permission, _SKILL_PERMISSION_LABELS)
                    self.assertIn(_SKILL_PERMISSION_LABELS[permission], normal_detail)
                self.assertIn(manifest.skill_id, advanced)
                self.assertIn(manifest.version, advanced)

        rename = next(item for item in BUILTIN_SKILLS if item.skill_id == "file.rename")
        rename_copy = _skill_detail_text(rename, True)
        self.assertIn("已确认的计划", rename_copy)
        self.assertIn("已授权目录", rename_copy)

    def test_skill_center_widgets_use_the_plain_and_advanced_presentations(self) -> None:
        code = (ROOT / "app.py").read_text(encoding="utf-8-sig")
        self.assertIn("_skill_list_label(item.manifest, item.enabled)", code)
        self.assertIn("_skill_detail_text(", code)
        self.assertIn("advanced=bool(skill_details_advanced.get())", code)
        self.assertIn('text="显示技术记录（高级）"', code)
        self.assertIn("不具备联网权限", code)
        self.assertIn("由你逐次确认", code)

    def test_settings_status_hides_preference_path_and_does_not_claim_unknown_feature_ready(self) -> None:
        from super_brain.app import SuperBrainApp

        status = SimpleNamespace(
            proactive="已暂停",
            do_not_disturb="关闭",
            approvals=0,
            sample_freshness="最新样本",
            cpu="正常",
            frequency="正常",
            memory="正常",
            power="接通电源",
        )
        app = SimpleNamespace(
            ui_preferences=SimpleNamespace(theme="dark", density="standard"),
            ui_preferences_path=Path("C:/private/LocalAppData/SuperBrain/ui-preferences.json"),
            _ui_status_snapshot={
                "schema_version": 12,
                "skills": {"app.launch": None},
            },
            _refresh_control_status=lambda: status,
        )
        projection = SuperBrainApp._settings_status_projection(app)

        theme = projection["appearance.theme"]
        self.assertIn("当前界面使用深色主题", theme)
        self.assertIn("仅影响掌灯界面", theme)
        self.assertNotIn("ui-preferences.json", theme)
        self.assertNotIn("本地偏好文件", theme)
        self.assertNotIn("已保存", theme)
        self.assertIn("可查看、暂停或调整已有情境建议", projection["proactive.manage"])
        self.assertNotIn("原服务", projection["proactive.manage"])
        self.assertNotIn("配置状态由原服务读取", projection["proactive.manage"])
        self.assertIn("暂时无法确认", projection["skills.center"])
        self.assertNotIn("该功能已开启", projection["skills.center"])
        self.assertNotIn("本机偏好文件", projection["appearance.shortcuts"])

    def test_device_home_reports_the_source_in_plain_language(self) -> None:
        from super_brain.app import SuperBrainApp

        class Var:
            def __init__(self):
                self.value = None

            def set(self, value):
                self.value = value

        app = SimpleNamespace(
            cpu_var=Var(),
            freq_var=Var(),
            memory_var=Var(),
            power_var=Var(),
            computer_var=Var(),
            sample_time_var=Var(),
            reason_var=Var(),
        )
        sample = SimpleNamespace(
            cpu_percent=18.0,
            cpu_frequency_ghz=3.2,
            memory_total_bytes=16 * 1024**3,
            memory_percent=0.5,
            power_state="plugged_in",
            cpu_name="Synthetic CPU",
            timestamp_utc="2026-11-02T12:00:00+00:00",
            unavailable_reasons={},
        )
        SuperBrainApp._render_sample(app, sample)

        self.assertEqual(app.reason_var.value, "数据来自 Windows 设备状态；仅查看，不修改系统设置。")
        self.assertNotIn("只读系统 API", app.reason_var.value)
        self.assertNotIn("internal", app.reason_var.value)


if __name__ == "__main__":
    unittest.main()
