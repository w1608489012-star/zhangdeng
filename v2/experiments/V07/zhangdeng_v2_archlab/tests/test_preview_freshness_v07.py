"""V07: snapshot-bound, one-time synthetic preview confirmation.

This verifies in-memory models only; no real filesystem changes or Windows GUI.
"""
from __future__ import annotations
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'qt_quick_pyside6'))
from model import DemoState, fixture


class PreviewFreshnessV07(unittest.TestCase):
    def setUp(self):
        self.data = fixture()
        self.model = DemoState.from_fixture(self.data)
        self.model.search(self.data, '季度报告.pdf')
        self.assertTrue(self.model.preview_rename('归档_', self.data))

    def test_unchanged_preview_can_be_confirmed_once(self):
        self.assertTrue(self.model.confirm_rename())
        self.assertFalse(self.model.confirm_rename())

    def test_new_destination_collision_revokes_preview(self):
        self.data['files'].append({'name': '归档_季度报告.pdf', 'folder': '演示', 'size': '1 KB'})
        self.assertFalse(self.model.confirm_rename())
        self.assertEqual(self.model.plan, ())
        self.assertIn('预览已失效', self.model.status)

    def test_source_deleted_after_preview_revokes(self):
        self.data['files'] = [f for f in self.data['files'] if f['name'] != '季度报告.pdf']
        self.assertFalse(self.model.confirm_rename())
        self.assertEqual(self.model.plan, ())

    def test_unrelated_fixture_mutation_revokes_conservatively(self):
        self.data['files'].append({'name': 'other.txt', 'folder': '演示', 'size': '1 KB'})
        self.assertFalse(self.model.confirm_rename())
        self.assertIn('重新预览', self.model.status)

    def test_tampered_plan_revokes(self):
        self.model.plan = (('季度报告.pdf', 'X-evil.pdf'),)
        self.assertFalse(self.model.confirm_rename())
        self.assertEqual(self.model.result, '')

    def test_tampered_results_revokes(self):
        self.model.results = ('different.pdf',)
        self.assertFalse(self.model.confirm_rename())
        self.assertFalse(self.model.confirmed)

    def test_fresh_preview_after_stale_rejection_succeeds(self):
        self.data['files'].append({'name': 'other.txt', 'folder': '演示', 'size': '1 KB'})
        self.assertFalse(self.model.confirm_rename())
        self.assertTrue(self.model.preview_rename('归档_', self.data))
        self.assertTrue(self.model.confirm_rename())

    def test_search_always_revokes_prior_preview(self):
        self.model.search(self.data, '季度报告.pdf')
        self.assertEqual(self.model.plan, ())
        self.assertFalse(self.model.confirm_rename())

    def test_csharp_and_ts_have_equivalent_revalidation(self):
        cs = (ROOT / 'winui3_net10/DemoState.cs').read_text(encoding='utf-8')
        ts = (ROOT / 'tauri_rust_ts/src/state.ts').read_text(encoding='utf-8')
        self.assertIn('CurrentPreviewBinding()', cs)
        self.assertIn('ValidPreview(_previewPrefix)', cs)
        self.assertIn('JSON.stringify(b.occupied)', ts)
        self.assertIn('validPreview(b.prefix', ts)


if __name__ == '__main__':
    unittest.main()
