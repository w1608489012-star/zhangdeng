"""V06 preview safety regression tests: synthetic memory-only fixtures."""
from __future__ import annotations
import copy
import sys
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'qt_quick_pyside6'))
from model import DemoState,fixture


class PreviewGuardV06(unittest.TestCase):
    def setUp(self):
        self.data=fixture()
        self.m=DemoState.from_fixture(self.data)
        self.m.search(self.data,'报告')

    def test_invalid_prefixes_fail_closed_and_cannot_confirm(self):
        for prefix in ('', ' ', '../', '..\\', 'x|', 'x\x00', 'x\n', 'A'*41):
            with self.subTest(prefix=repr(prefix)):
                self.m.preview_rename(prefix,self.data)
                self.assertEqual(self.m.plan,())
                self.assertFalse(self.m.confirmed)
                self.assertEqual(self.m.result,'')
                self.assertIn('预览已拒绝',self.m.status)
                self.assertFalse(self.m.confirm_rename())

    def test_collision_with_already_existing_target_rejected(self):
        data=copy.deepcopy(self.data)
        data['files'].append({'name':'归档_季度报告.pdf','folder':'演示/资料','size':'1 KB'})
        model=DemoState.from_fixture(data)
        model.search(data,'季度报告.pdf')
        self.assertFalse(model.preview_rename('归档_',data))
        self.assertEqual(model.plan,())
        self.assertFalse(model.confirm_rename())

    def test_duplicate_simulated_sources_rejected(self):
        data=copy.deepcopy(self.data)
        data['files'].append(copy.deepcopy(data['files'][0]))
        model=DemoState.from_fixture(data)
        model.search(data,'报告')
        self.assertFalse(model.preview_rename('归档_',data))

    def test_unsafe_sources_and_targets_rejected(self):
        for name in ('CON.txt','NUL.md','a?.txt','尾部空格 ','尾部点.','bad/next.txt','a'*201):
            with self.subTest(name=name):
                data=copy.deepcopy(self.data)
                data['files'].append({'name':name,'folder':'演示/资料','size':'1 KB'})
                model=DemoState.from_fixture(data)
                model.search(data,name)
                self.assertFalse(model.preview_rename('归档_',data))
                self.assertFalse(model.confirm_rename())

    def test_valid_chinese_name_keeps_earlier_behavior(self):
        self.assertEqual(self.m.preview_rename('归档_',self.data),
                         (('季度报告.pdf','归档_季度报告.pdf'),))
        self.assertTrue(self.m.confirm_rename())
        self.assertFalse(self.m.confirm_rename())

    def test_new_invalid_preview_revokes_old_previously_valid_plan(self):
        self.m.preview_rename('归档_',self.data)
        self.assertTrue(self.m.plan)
        self.m.preview_rename('../',self.data)
        self.assertEqual(self.m.plan,())
        self.assertFalse(self.m.confirm_rename())

    def test_supplementary_unicode_limit_measured_in_utf16_units(self):
        # A supplementary character occupies two UTF-16 units, matching
        # JavaScript/.NET string length; no OS path access is attempted.
        prefix='😀'*21
        self.assertFalse(self.m.preview_rename(prefix,self.data))
        self.assertFalse(self.m.confirm_rename())

    def test_three_implementations_have_lab_preview_guards(self):
        py=(ROOT/'qt_quick_pyside6/model.py').read_text(encoding='utf-8')
        ts=(ROOT/'tauri_rust_ts/src/state.ts').read_text(encoding='utf-8')
        cs=(ROOT/'winui3_net10/DemoState.cs').read_text(encoding='utf-8')
        self.assertIn('def _valid_preview(',py)
        self.assertIn('function validPreview(',ts)
        self.assertIn('bool ValidPreview(',cs)
        for s in (py,ts,cs):
            self.assertIn('重命名预览已拒绝',s)
            self.assertIn('目标冲突',s)


if __name__=='__main__':unittest.main()
