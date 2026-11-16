import unittest, sys, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from run_python_contract import CASES, apply, assert_expected
sys.path.insert(0,str(ROOT/'qt_quick_pyside6'))
from model import DemoState, fixture

class GoldenContractTests(unittest.TestCase):
    def test_all_golden_cases(self):
        data=fixture()
        for case in CASES:
            with self.subTest(case_id=case['id']):
                model=DemoState.from_fixture(data)
                for step in case['steps']:
                    apply(model,data,step)
                assert_expected(model.snapshot(),case['expect'],case['id'])

    def test_fixture_paths_are_synthetic(self):
        data=fixture()
        for f in data['files']:
            self.assertFalse(Path(f['folder']).is_absolute())
            self.assertNotIn('..',Path(f['folder']).parts)

    def test_snapshots_contain_no_filesystem_paths(self):
        model=DemoState.from_fixture(fixture())
        self.assertNotIn('filesystem',json.dumps(model.snapshot()).lower())

if __name__ == '__main__':unittest.main()
