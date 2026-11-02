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
        self.assertIn('definition_text.grid_remove()', code)
        self.assertIn('else current_definition()', code)


if __name__ == "__main__":
    unittest.main()
