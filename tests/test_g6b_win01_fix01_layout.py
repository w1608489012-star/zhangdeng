from __future__ import annotations

import inspect
from pathlib import Path
import unittest

import super_brain.app as app_module


PROJECT = Path(__file__).resolve().parents[1]


class MainWindowLayoutTests(unittest.TestCase):
    # V2.1 keeps the preferred launch size but permits a smaller scrollable
    # window; minimum dimensions are not the original non-scrollable baseline.
    def test_large_display_keeps_existing_preferred_window_size(self):
        geometry, minimum = app_module.responsive_main_window_geometry(1920, 1080)
        self.assertEqual(geometry, "1220x790+350+145")
        self.assertEqual(minimum, (640, 360))

    def test_common_small_display_fits_tk_screen_coordinates(self):
        geometry, minimum = app_module.responsive_main_window_geometry(1366, 768)
        self.assertEqual(geometry, "1220x672+73+48")
        width, height = (int(value) for value in geometry.split("+")[0].split("x"))
        self.assertLessEqual(width, 1366 - 48)
        self.assertLessEqual(height, 768 - 96)
        self.assertLessEqual(minimum[0], width)
        self.assertLessEqual(minimum[1], height)

    def test_high_dpi_small_logical_surface_gets_reduced_size(self):
        # Synthetic example of smaller dimensions reported by Tk after scaling.
        geometry, minimum = app_module.responsive_main_window_geometry(910, 512)
        self.assertEqual(geometry, "862x416+24+48")
        self.assertEqual(minimum, (640, 360))

    def test_geometry_is_applied_using_tk_screen_dimensions(self):
        class FakeRoot:
            def __init__(self):
                self.calls = []

            def winfo_screenwidth(self):
                return 910

            def winfo_screenheight(self):
                return 512

            def geometry(self, value):
                self.calls.append(("geometry", value))

            def minsize(self, width, height):
                self.calls.append(("minsize", width, height))

        root = FakeRoot()
        app_module.apply_responsive_main_window_geometry(root)
        self.assertEqual(
            root.calls,
            [("geometry", "862x416+24+48"), ("minsize", 640, 360)],
        )

    def test_core_monitor_controls_use_persistent_bottom_bar(self):
        created = []

        class FakeWidget:
            def __init__(self, parent, **kwargs):
                self.parent = parent
                self.kwargs = kwargs
                self.pack_options = None
                created.append(self)

            def pack(self, **kwargs):
                self.pack_options = kwargs

        original_frame = app_module.ttk.Frame
        original_button = app_module.ttk.Button
        app_module.ttk.Frame = FakeWidget
        app_module.ttk.Button = FakeWidget
        try:
            outer = object()
            toggle = lambda: None
            close = lambda: None
            monitor_button = app_module.build_main_monitor_controls(outer, toggle, close)
            bar = monitor_button.parent
            self.assertIs(bar.parent, outer)
            self.assertEqual(bar.pack_options, {"side": "bottom", "fill": "x", "pady": (8, 0)})
            self.assertEqual(monitor_button.kwargs["text"], "开始监测")
            self.assertEqual(monitor_button.kwargs["style"], "SB.Home.Monitor.TButton")
            self.assertEqual(monitor_button.kwargs["width"], 18)
            self.assertIs(monitor_button.kwargs["command"], toggle)
            self.assertEqual(monitor_button.pack_options, {"side": "left"})
            exit_button = created[2]
            self.assertIs(exit_button.parent, bar)
            self.assertEqual(exit_button.kwargs["text"], "退出")
            self.assertEqual(exit_button.kwargs["width"], 14)
            self.assertIs(exit_button.kwargs["command"], close)
            self.assertEqual(exit_button.pack_options, {"side": "right"})
            source = inspect.getsource(app_module.SuperBrainApp._build_widgets)
            self.assertIn("build_main_monitor_controls(\n            outer,", source)
            toggle_source = inspect.getsource(app_module.SuperBrainApp.toggle_monitoring)
            pause_source = inspect.getsource(app_module.SuperBrainApp.pause_monitoring)
            self.assertIn('self.toggle_button.configure(text="暂停监测")', toggle_source)
            self.assertIn('self.toggle_button.configure(text="开始监测")', pause_source)
        finally:
            app_module.ttk.Frame = original_frame
            app_module.ttk.Button = original_button

    def test_build_pin_and_offline_guard_use_pyinstaller_6223(self):
        requirements = (PROJECT / "requirements-build.txt").read_text(encoding="utf-8")
        script = (PROJECT / "build_windows.ps1").read_text(encoding="utf-8")
        self.assertIn("pyinstaller==6.22.3", requirements)
        self.assertIn('$requiredPyInstallerVersion = "6.22.3"', script)
        self.assertIn("requirements-build.txt 中固定的 PyInstaller $requiredPyInstallerVersion", script)
        self.assertIn("installedVersion.Trim() -ne $requiredPyInstallerVersion", script)
        self.assertNotIn("PyInstaller 6.16.0", script)

    def test_build_script_is_utf8_with_bom_for_windows_powershell_51(self):
        script_path = PROJECT / "build_windows.ps1"
        raw = script_path.read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        script = raw.decode("utf-8-sig")
        self.assertIn('$requiredPyInstallerVersion = "6.22.3"', script)


if __name__ == "__main__":
    unittest.main()
