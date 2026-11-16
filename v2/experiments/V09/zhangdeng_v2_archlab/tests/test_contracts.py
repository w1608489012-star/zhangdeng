import json, pathlib, sys, unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'qt_quick_pyside6'))
from model import DemoState, fixture

class ContractTests(unittest.TestCase):
    def setUp(self):
        self.data=fixture()
        self.m=DemoState.from_fixture(self.data)
    def test_fixture_shared(self):
        self.assertEqual(self.data['workspace']['name'],'演示｜研究与资料整理')
        self.assertEqual(len(self.data['files']),4)
    def test_workspace_draft_distinct(self):
        self.m.edit('演示｜资料归档')
        self.assertTrue(self.m.dirty)
        self.assertIn('未保存修改不在',self.m.preview_workspace())
        self.assertIn('研究与资料整理',self.m.preview_workspace())
        self.assertTrue(self.m.save())
        self.assertFalse(self.m.dirty)
        self.assertIn('资料归档',self.m.preview_workspace())
    def test_workspace_empty_draft_rejected(self):
        self.m.edit(' ')
        self.assertFalse(self.m.save())
    def test_search_and_rename_preview_only(self):
        self.assertEqual(self.m.search(self.data,'报告'),('季度报告.pdf',))
        self.assertEqual(self.m.preview_rename('归档_'),(('季度报告.pdf','归档_季度报告.pdf'),))
        self.assertTrue(self.m.confirm_rename())
        self.assertFalse(self.m.confirm_rename())
    def test_no_result_blocks_plan(self):
        self.assertFalse(self.m.search(self.data,'不存在'))
        self.assertFalse(self.m.preview_rename('归档_'))
        self.assertFalse(self.m.confirm_rename())
    def test_cancel_unknown_not_retried(self):
        result=self.m.cancel_demo(self.data)
        self.assertIn('3 成功',result)
        self.assertIn('1 未知',result)
        self.assertIn('6 未执行',result)
        self.assertIn('禁止自动重试',result)
    def test_reset_preferences_only(self):
        self.m.theme='dark';self.m.density='compact';self.m.edit('abc')
        self.m.reset_settings(self.data)
        self.assertEqual(self.m.theme,'light')
        self.assertEqual(self.m.density,'standard')
        self.assertTrue(self.m.dirty)
    def test_isolation_no_disk_operations(self):
        for path in [ROOT/'qt_quick_pyside6'/'model.py',ROOT/'qt_quick_pyside6'/'main.py']:
            text=path.read_text(encoding='utf-8')
            self.assertNotIn('os.rename(',text)
            self.assertNotIn('os.remove(',text)
            self.assertNotIn('subprocess.run(',text)
if __name__=='__main__':unittest.main()
