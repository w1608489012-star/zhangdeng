import sys
from pathlib import Path
import unittest

APP_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_ROOT))

from main import resolve_session_mode


class DeviceModeTests(unittest.TestCase):
    def test_default_and_existing_labs_are_unchanged(self):
        self.assertEqual(resolve_session_mode(isolated_db=False, plan_lab=False), "demo")
        self.assertEqual(resolve_session_mode(isolated_db=True, plan_lab=False), "isolated_workspace")
        self.assertEqual(resolve_session_mode(isolated_db=True, plan_lab=True), "isolated_planlab")
        self.assertEqual(resolve_session_mode(isolated_db=True, plan_lab=False, file_lab=True), "isolated_filelab")

    def test_explicit_device_lab_is_an_isolated_exclusive_mode(self):
        self.assertEqual(
            resolve_session_mode(
                isolated_db=True, plan_lab=False, file_lab=False, device_lab=True
            ),
            "isolated_devicelab",
        )

    def test_lab_requires_isolated_database_and_other_labs_are_mutually_exclusive(self):
        with self.assertRaises(ValueError):
            resolve_session_mode(isolated_db=False, plan_lab=False, device_lab=True)
        with self.assertRaises(ValueError):
            resolve_session_mode(isolated_db=True, plan_lab=True, device_lab=True)
        with self.assertRaises(ValueError):
            resolve_session_mode(isolated_db=True, plan_lab=False, file_lab=True, device_lab=True)
