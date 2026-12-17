"""User-facing wording and workflow-access guardrails for ZD-UI-COPY01.

These are static gate checks: runtime Tk smoke tests and the full Windows CI
remain required to prove behavior. We inspect Python string literals, not
private Python identifiers, comments, logs, or repository documentation.
"""

from __future__ import annotations

import ast
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1] / "src" / "super_brain"


def string_literals(name: str) -> tuple[str, ...]:
    tree = ast.parse((ROOT / name).read_text(encoding="utf-8-sig"))
    return tuple(
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    )


class UserFacingCopyTests(unittest.TestCase):
    def test_known_engineering_language_does_not_appear_in_ordinary_ui_strings(self) -> None:
        paths = ("app.py", "navigation.py", "navigation_gui.py",
                 "window_gui.py", "diagnostics_gui.py", "workflow_gui.py")
        combined = "\n".join("\n".join(string_literals(name)) for name in paths)
        for phrase in (
            "SQLite schema", "已接入原", "原业务服务", "后台工作线程不可用",
            "确定性命令 ID", "不实现窗口布局引擎",
            "在下面编辑严格 JSON", "模块依赖无法导入",
        ):
            with self.subTest(phrase=phrase):
                self.assertNotIn(phrase, combined)

    def test_app_launch_command_is_pinned_but_not_a_free_text_field(self) -> None:
        code = (ROOT / "app.py").read_text(encoding="utf-8-sig")
        self.assertIn('command_id = tk.StringVar(value="app.launch")', code)
        self.assertIn('self.task_service.prepare_launch(command_id.get()', code)
        self.assertNotIn('ttk.Entry(command_row, textvariable=command_id', code)

    def test_workflow_presets_keep_existing_custom_definition(self) -> None:
        code = (ROOT / "workflow_gui.py").read_text(encoding="utf-8-sig")
        self.assertIn('"保留当前步骤"', code)
        self.assertIn('return workflow["definition"]', code)
        self.assertIn('advanced_open = tk.BooleanVar(value=False)', code)
        self.assertIn('definition_frame.grid_remove()', code)
        self.assertIn('else current_definition()', code)



class WorkflowEntryTkTests(unittest.TestCase):
    @staticmethod
    def _all_widgets(root):
        for child in root.winfo_children():
            yield child
            yield from WorkflowEntryTkTests._all_widgets(child)

    def _run_dialog(self, original):
        import json
        import tkinter as tk
        from tkinter import ttk
        from super_brain.workflow_gui import WorkflowCenterWindow

        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk display is unavailable: {exc}")
        root.geometry('900x760+0+0')
        root.deiconify()
        root.update_idletasks()
        root.update()

        calls = []

        class FakeService:
            def create_workflow(self, name, description, definition):
                calls.append(("create", name, description, definition))

            def update_workflow(self, identity, version, name, description, definition):
                calls.append(("update", identity, version, name, description, definition))

        window = object.__new__(WorkflowCenterWindow)
        window.window = root
        window.service = FakeService()
        window.refresh = lambda: None
        try:
            window._definition_dialog(original)
            dialogs = [item for item in root.winfo_children() if isinstance(item, tk.Toplevel)]
            self.assertEqual(len(dialogs), 1)
            dialog = dialogs[0]
            root.update_idletasks()
            root.update()
            self.assertTrue(dialog.winfo_ismapped())
            widgets = list(self._all_widgets(dialog))
            editors = [item for item in widgets if isinstance(item, tk.Text)]
            self.assertEqual(len(editors), 1)
            definition_frame = editors[0].master
            self.assertFalse(definition_frame.winfo_ismapped())
            self.assertFalse(editors[0].winfo_ismapped())
            combos = [item for item in widgets if isinstance(item, ttk.Combobox)]
            self.assertEqual(len(combos), 1)
            self.assertEqual(str(combos[0].cget("state")), "readonly")
            self.assertEqual(combos[0].get(), "保留当前步骤" if original else "设备健康巡查")
            advanced = next(item for item in widgets if isinstance(item, ttk.Button)
                            and str(item.cget("text")) == "高级编辑步骤…")
            advanced.invoke()
            root.update_idletasks()
            root.update()
            self.assertTrue(definition_frame.winfo_ismapped())
            self.assertTrue(editors[0].winfo_ismapped())
            parsed = json.loads(editors[0].get("1.0", "end-1c"))
            if original:
                self.assertEqual(parsed, original["definition"])
            else:
                self.assertTrue(parsed.get("steps"))
            advanced.invoke()
            root.update_idletasks()
            root.update()
            self.assertFalse(definition_frame.winfo_ismapped())
            self.assertFalse(editors[0].winfo_ismapped())
            save = next(item for item in widgets if isinstance(item, ttk.Button)
                        and str(item.cget("text")).startswith("保存（"))
            save.invoke()
            self.assertFalse(dialog.winfo_exists())
            return calls
        finally:
            root.destroy()

    def test_new_workflow_uses_existing_approved_preset_without_json_input(self) -> None:
        from super_brain.workflow_examples import device_health_example

        calls = self._run_dialog(None)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0], "create")
        self.assertEqual(calls[0][1:], device_health_example())

    def test_editing_existing_workflow_preserves_custom_definition(self) -> None:
        original = {
            "workflow_id": "synthetic-custom-workflow",
            "version": 3,
            "name": "保留原配置",
            "description": "只更新说明时不得重置步骤",
            "definition": {
                "on_failure": "stop",
                "steps": [
                    {"id": "first", "type": "device_status"},
                    {"id": "second", "type": "execution_summary"},
                ],
            },
        }
        calls = self._run_dialog(original)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0], (
            "update", original["workflow_id"], original["version"],
            original["name"], original["description"], original["definition"],
        ))



if __name__ == "__main__":
    unittest.main()
