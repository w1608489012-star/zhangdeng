import tempfile
import unittest
from pathlib import Path

from domain.workspace_state import WorkspaceSnapshot, WorkspaceState, load_fixture


class WorkspaceStateTests(unittest.TestCase):
    def setUp(self):
        self.state = WorkspaceState.from_fixture(load_fixture())

    def test_fixture_is_utf8_and_contains_synthetic_data(self):
        fixture = load_fixture()
        self.assertIn("演示", fixture["workspaces"][0]["name"])
        self.assertEqual(len(fixture["workspaces"][0]["targets"]), 2)

    def test_fixture_reader_uses_explicit_utf8(self):
        payload = '{"fixture_version":"SHELL01-1","name":"灯"}'
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.json"
            path.write_bytes(payload.encode("utf-8"))
            loaded = load_fixture(path)
        self.assertEqual(loaded["name"], "灯")

    def test_edit_marks_dirty_and_save_advances_revision_once(self):
        initial = self.state.revision
        self.state.edit_name("演示｜新的合成名称")
        self.assertTrue(self.state.dirty)
        self.assertTrue(self.state.save())
        self.assertFalse(self.state.dirty)
        self.assertEqual(self.state.revision, initial + 1)
        self.assertTrue(self.state.save())
        self.assertEqual(self.state.revision, initial + 1)

    def test_empty_required_field_is_rejected_without_mutating_saved_version(self):
        saved = self.state.saved
        revision = self.state.revision
        self.state.edit_name("  ")
        self.assertFalse(self.state.save())
        self.assertEqual(self.state.saved, saved)
        self.assertEqual(self.state.revision, revision)
        self.assertTrue(self.state.dirty)

    def test_whitespace_only_name_change_does_not_create_new_revision(self):
        original_name = self.state.saved.name
        revision = self.state.revision
        self.state.edit_name(f"  {original_name}  ")
        self.assertTrue(self.state.dirty)
        self.assertTrue(self.state.save())
        self.assertEqual(self.state.saved.name, original_name)
        self.assertEqual(self.state.revision, revision)
        self.assertFalse(self.state.dirty)

    def test_empty_target_is_rejected_without_mutating_saved_version(self):
        saved = self.state.saved
        revision = self.state.revision
        self.state.edit_target(1, "  ")
        self.assertFalse(self.state.save())
        self.assertEqual(self.state.saved, saved)
        self.assertEqual(self.state.revision, revision)

    def test_preview_reads_saved_snapshot_and_warns_about_draft(self):
        saved = self.state.saved
        revision = self.state.revision
        self.state.edit_name("尚未保存的合成草稿")
        preview = self.state.preview_saved()
        self.assertEqual(preview, saved)
        self.assertEqual(self.state.preview_revision, revision)
        self.assertTrue(self.state.preview_has_dirty_warning)

    def test_preview_after_save_reads_new_saved_snapshot(self):
        self.state.edit_description("新的合成说明")
        self.state.save()
        preview = self.state.preview_saved()
        self.assertEqual(preview.description, "新的合成说明")
        self.assertFalse(self.state.preview_has_dirty_warning)

    def test_target_order_is_editable_and_saved(self):
        original = self.state.saved.targets
        self.state.move_target(0, 1)
        self.assertEqual(tuple(self.state.draft_targets), original[::-1])
        self.assertTrue(self.state.dirty)
        self.state.save()
        self.assertEqual(self.state.saved.targets, original[::-1])

    def test_navigation_does_not_discard_draft(self):
        draft = "保留中的合成草稿"
        self.state.edit_name(draft)
        self.assertEqual(self.state.draft_name, draft)
        self.assertTrue(self.state.dirty)


if __name__ == "__main__":
    unittest.main()
