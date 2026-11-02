"""Tk integration checks for the isolated V2.1 prototype."""

from __future__ import annotations

import tkinter as tk
import unittest

from prototypes import ui_v21_ttk_prototype as prototype


class PrototypeTkTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = tk.Tk()
        self.root.tk.call("tk", "scaling", 1.0)
        prototype._configure_style(self.root)

    def tearDown(self) -> None:
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def make_app(self, *, state: str = "normal", width: int = 1200, height: int = 760):
        app = prototype.WorkbenchPrototype(
            self.root, theme="light", state=state, width=width, height=height,
        )
        self.root.update_idletasks()
        self.root.update()
        app._layout_dashboard()
        return app

    def test_theme_toggle_keeps_existing_widgets(self) -> None:
        app = self.make_app()
        tree = app.job_tree
        tree_id = str(tree)
        app.toggle_theme()
        self.root.update_idletasks()
        self.assertEqual(app.theme, "dark")
        self.assertEqual(str(app.job_tree), tree_id)
        self.assertEqual(len(tree.get_children()), 3)

    def test_normal_exception_and_empty_are_synthetic_states(self) -> None:
        normal = self.make_app(state="normal")
        self.assertEqual(len(normal.job_tree.get_children()), 3)
        self.assertIn("示例", normal.device_lines[0].cget("text"))
        normal.root.destroy()

        self.root = tk.Tk()
        self.root.tk.call("tk", "scaling", 1.0)
        prototype._configure_style(self.root)
        exception = self.make_app(state="exception")
        self.assertEqual(len(exception.job_tree.get_children()), 3)
        self.assertIn("模拟", exception.device_lines[0].cget("text"))
        exception.root.destroy()

        self.root = tk.Tk()
        self.root.tk.call("tk", "scaling", 1.0)
        prototype._configure_style(self.root)
        empty = self.make_app(state="empty")
        self.assertEqual(len(empty.job_tree.get_children()), 0)
        self.assertIn("尚未采集", empty.device_lines[0].cget("text"))

    def test_permissions_and_settings_are_distinct_preview_routes(self) -> None:
        app = self.make_app()
        self.assertIsNot(app._nav_buttons["permissions"], app._nav_buttons["settings"])
        app._nav_buttons["permissions"].invoke()
        self.assertEqual(app.preview_title.cget("text"), "权限管理")
        app._nav_buttons["settings"].invoke()
        self.assertEqual(app.preview_title.cget("text"), "设置")
        app._nav_buttons["windows"].invoke()
        self.assertEqual(app.preview_title.cget("text"), "运行窗口")
        app._nav_buttons["workspace"].invoke()
        self.assertEqual(app.preview_title.cget("text"), "工作空间")
        app.show_dashboard()
        app._on_control_k()
        self.root.update()
        self.assertEqual(app.preview_title.cget("text"), "快捷命令")
        self.assertIn("不会读取、授予或撤销", prototype.ROUTES["permissions"][1])
        self.assertIn("不会读取或写入", prototype.ROUTES["settings"][1])

    def test_narrow_high_scale_keeps_sidebar_settings_reachable(self) -> None:
        self.root.tk.call("tk", "scaling", 1.5)
        app = self.make_app(width=960, height=660)
        self.assertEqual(app._last_columns, (2, 1, 1))
        self.assertTrue(app.sidebar_scrollbar.winfo_ismapped())
        app.sidebar_canvas.yview_moveto(1.0)
        self.root.update_idletasks()
        self.root.update()
        button = app._nav_buttons["settings"]
        viewport_top = app.sidebar_canvas.winfo_rooty()
        viewport_bottom = viewport_top + app.sidebar_canvas.winfo_height()
        self.assertGreaterEqual(button.winfo_rooty(), viewport_top)
        self.assertLessEqual(button.winfo_rooty() + button.winfo_height(), viewport_bottom)


if __name__ == "__main__":
    unittest.main()

