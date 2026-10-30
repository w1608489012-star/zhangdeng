from __future__ import annotations

import builtins
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

CANDIDATE_SOURCE = Path(__file__).resolve().parents[1] / "candidate"
sys.path.insert(0, str(CANDIDATE_SOURCE))
import guarded_entry


class CandidateIsolationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_root = Path(tempfile.mkdtemp(prefix="candidate-isolation-test-"))
        self.package = self.temp_root / "bundle"
        (self.package / "SuperBrain").mkdir(parents=True)
        self.exe = self.package / "SuperBrain" / "SuperBrain.exe"
        self.exe.write_bytes(b"candidate test executable")
        self.candidate_root = self.package / "candidate-data"
        self.local = self.candidate_root / "Local"
        self.roaming = self.candidate_root / "Roaming"
        self.temp = self.candidate_root / "Temp"
        for path in (self.local, self.roaming, self.temp):
            path.mkdir(parents=True, exist_ok=True)
        self.original_local = self.temp_root / "original-local"
        self.original_local.mkdir()
        self.default_data = self.original_local / "SuperBrain"

    def tearDown(self) -> None:
        import shutil
        shutil.rmtree(self.temp_root, ignore_errors=True)

    def environment(self) -> dict[str, str]:
        return {
            guarded_entry.LAUNCH_MODE_ENV: guarded_entry.LAUNCH_MODE_VALUE,
            guarded_entry.PACKAGE_ROOT_ENV: str(self.package),
            guarded_entry.ORIGINAL_LOCALAPPDATA_ENV: str(self.original_local),
            "LOCALAPPDATA": str(self.local),
            "APPDATA": str(self.roaming),
            "TEMP": str(self.temp),
            "TMP": str(self.temp),
        }

    def test_missing_launcher_marker_rejects_before_path_checks(self) -> None:
        with mock.patch.object(
            guarded_entry, "_has_reparse_component",
            side_effect=AssertionError("path probing must not run before marker check"),
        ) as path_check:
            with self.assertRaises(guarded_entry.CandidateIsolationError):
                guarded_entry.validate_candidate_environment(self.exe, {})
        path_check.assert_not_called()
        self.assertFalse(self.default_data.exists())

    def test_valid_launcher_environment_resolves_only_package_local_paths(self) -> None:
        paths = guarded_entry.validate_candidate_environment(self.exe, self.environment())
        self.assertEqual(paths.package_root, self.package.resolve())
        self.assertEqual(paths.app_data_directory, (self.local / "SuperBrain").resolve())
        self.assertTrue(guarded_entry._contains(paths.package_root, paths.candidate_data_root))
        self.assertFalse(self.default_data.exists())

    def test_default_personal_data_overlap_is_rejected(self) -> None:
        env = self.environment()
        env[guarded_entry.ORIGINAL_LOCALAPPDATA_ENV] = str(self.local)
        with self.assertRaises(guarded_entry.CandidateIsolationError):
            guarded_entry.validate_candidate_environment(self.exe, env)
        self.assertFalse(self.default_data.exists())

    def test_reparse_path_is_rejected(self) -> None:
        with mock.patch.object(
            guarded_entry, "_has_reparse_component",
            side_effect=lambda path: Path(path).name.casefold() == 'candidate-data',
        ):
            with self.assertRaises(guarded_entry.CandidateIsolationError):
                guarded_entry.validate_candidate_environment(self.exe, self.environment())

    def test_main_refuses_before_importing_production_app(self) -> None:
        imported: list[str] = []
        original_import = builtins.__import__

        def tracked_import(name, *args, **kwargs):
            if name == "super_brain.app":
                imported.append(name)
            return original_import(name, *args, **kwargs)

        with mock.patch.object(guarded_entry.sys, "frozen", False, create=True):
            with mock.patch("builtins.__import__", side_effect=tracked_import):
                with self.assertRaises(SystemExit) as raised:
                    guarded_entry.main()
        self.assertEqual(raised.exception.code, guarded_entry.EXIT_ISOLATION_REJECTED)
        self.assertEqual(imported, [])
        self.assertFalse(self.default_data.exists())


if __name__ == "__main__":
    unittest.main()
