"""Isolated tests for V2-only interface preference persistence."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

APP_ROOT = Path(__file__).resolve().parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from domain.settings_preferences import PreferenceStore, SettingsPreferenceService


class SettingsPreferencePersistenceTests(unittest.TestCase):
    def test_default_location_is_v2_specific_and_requires_local_app_data(self):
        store = PreferenceStore(env={"LOCALAPPDATA": "C:/synthetic/local"})
        self.assertEqual(
            store.path,
            Path("C:/synthetic/local") / "ZhangdengV2-Lab" / "preferences.json",
        )
        unavailable = SettingsPreferenceService(PreferenceStore(env={}))
        self.assertEqual(unavailable.statusCode, "path_unavailable")
        self.assertEqual((unavailable.theme, unavailable.density), ("light", "standard"))
    def test_first_start_uses_defaults_without_creating_a_file(self):
        with tempfile.TemporaryDirectory() as directory:
            store = PreferenceStore(root_dir=Path(directory) / "lab")
            service = SettingsPreferenceService(store)
            self.assertEqual((service.theme, service.density), ("light", "standard"))
            self.assertEqual(service.statusCode, "missing")
            self.assertFalse(store.path.exists())

    def test_user_choices_are_allowlisted_and_load_in_a_new_service(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "lab"
            first_process = SettingsPreferenceService(PreferenceStore(root_dir=root))
            first_process.setTheme("dark")
            first_process.setDensity("compact")
            saved = json.loads((root / "preferences.json").read_text(encoding="utf-8"))
            self.assertEqual(saved, {"schema_version": 1, "theme": "dark", "density": "compact"})
            self.assertEqual(set(saved), {"schema_version", "theme", "density"})
            new_process = SettingsPreferenceService(PreferenceStore(root_dir=root))
            self.assertEqual((new_process.theme, new_process.density), ("dark", "compact"))
            self.assertEqual(new_process.statusCode, "loaded")

    def test_same_v2_store_is_shared_across_isolated_business_modes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "lab"
            SettingsPreferenceService(PreferenceStore(root_dir=root)).setTheme("dark")
            observed = [
                (SettingsPreferenceService(PreferenceStore(root_dir=root)).theme,
                 SettingsPreferenceService(PreferenceStore(root_dir=root)).density)
                for _mode in ("demo", "filelab", "planlab")
            ]
            self.assertEqual(observed, [("dark", "standard")] * 3)

    def test_invalid_documents_fall_back_with_specific_status(self):
        cases = (
            ("{broken", "corrupt"),
            (json.dumps({"schema_version": 2, "theme": "dark", "density": "compact"}), "unsupported_version"),
            (json.dumps({"schema_version": 1, "theme": "sepia", "density": "compact"}), "invalid_fields"),
            (json.dumps({"schema_version": 1, "theme": {"bad": 1}, "density": "compact"}), "invalid_fields"),
            (json.dumps({"schema_version": 1, "theme": "dark", "density": "compact", "path": "secret"}), "invalid_fields"),
            ('{"schema_version":1,"schema_version":1,"theme":"dark","density":"compact"}', "corrupt"),
        )
        for content, expected_status in cases:
            with self.subTest(expected_status=expected_status, content=content[:20]):
                with tempfile.TemporaryDirectory() as directory:
                    store = PreferenceStore(root_dir=Path(directory) / "lab")
                    store.path.parent.mkdir(parents=True)
                    store.path.write_text(content, encoding="utf-8")
                    loaded = SettingsPreferenceService(store)
                    self.assertEqual((loaded.theme, loaded.density), ("light", "standard"))
                    self.assertEqual(loaded.statusCode, expected_status)

    def test_oversized_document_is_bounded_and_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            store = PreferenceStore(root_dir=Path(directory) / "lab")
            store.path.parent.mkdir(parents=True)
            store.path.write_bytes(b" " * (store.MAX_BYTES + 1))
            loaded = SettingsPreferenceService(store)
            self.assertEqual((loaded.theme, loaded.density), ("light", "standard"))
            self.assertEqual(loaded.statusCode, "too_large")

    def test_unreadable_location_falls_back_without_crashing(self):
        with tempfile.TemporaryDirectory() as directory:
            store = PreferenceStore(root_dir=Path(directory) / "lab")
            store.path.parent.mkdir(parents=True)
            store.path.mkdir()
            loaded = SettingsPreferenceService(store)
            self.assertEqual((loaded.theme, loaded.density), ("light", "standard"))
            self.assertEqual(loaded.statusCode, "unreadable")

    def test_write_failure_keeps_session_value_and_reports_non_persistence(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "not-a-directory"
            root.write_text("occupied", encoding="utf-8")
            service = SettingsPreferenceService(PreferenceStore(root_dir=root))
            service.setTheme("dark")
            self.assertEqual(service.theme, "dark")
            self.assertEqual(service.statusCode, "save_failed")
            self.assertIn("本次已生效，未能保存到下次启动", service.nextLaunchStatus)

    def test_interrupted_atomic_replace_preserves_last_good_file_and_cleans_temp(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "lab"
            initial_store = PreferenceStore(root_dir=root)
            self.assertTrue(initial_store.save("dark", "standard").success)
            original = initial_store.path.read_bytes()

            def interrupted_replace(_source, _destination):
                raise OSError("simulated interruption")

            store = PreferenceStore(root_dir=root, replace_func=interrupted_replace)
            service = SettingsPreferenceService(store)
            service.setDensity("compact")
            self.assertEqual((service.theme, service.density), ("dark", "compact"))
            self.assertEqual(service.statusCode, "save_failed")
            self.assertEqual(initial_store.path.read_bytes(), original)
            self.assertEqual([item.name for item in root.iterdir()], ["preferences.json"])

    def test_unchanged_values_do_not_write_and_restore_defaults_does_write(self):
        with tempfile.TemporaryDirectory() as directory:
            store = PreferenceStore(root_dir=Path(directory) / "lab")
            service = SettingsPreferenceService(store)
            service.setTheme("light")
            service.setDensity("standard")
            self.assertFalse(store.path.exists())
            service.restoreDefaults()
            saved = json.loads(store.path.read_text(encoding="utf-8"))
            self.assertEqual(saved, {"schema_version": 1, "theme": "light", "density": "standard"})


if __name__ == "__main__":
    unittest.main()



