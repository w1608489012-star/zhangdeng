"""Static guardrails only. Native Qt runtime is checked separately on Windows CI."""
from pathlib import Path
import ast
import unittest

ROOT = Path(__file__).resolve().parents[1]

class V09QtSmokeStatic(unittest.TestCase):
    def test_qml_declares_distinct_pages_and_feedback_bindings(self):
        content = (ROOT/'qt_quick_pyside6/Main.qml').read_text(encoding='utf-8')
        for key in ['v09_window', 'v09_page_home', 'v09_page_workspace', 'v09_page_files', 'v09_page_settings', 'v09_dirty', 'v09_status', 'v09_result']:
            self.assertEqual(content.count('objectName: "'+key+'"'), 1, key)

    def test_real_qml_engine_is_used_in_smoke(self):
        path = ROOT/'qt_quick_pyside6/gui_smoke_v09.py'
        content = path.read_text(encoding='utf-8')
        ast.parse(content, filename=str(path))
        for required in ['QQmlApplicationEngine', 'engine.load(', 'QQuickWindow', 'findChild(QObject', 'no_qml_engine_warnings']:
            self.assertIn(required, content)
        self.assertIn('interactive_windows11_uat', content)

    def test_no_native_result_is_fabricated(self):
        content = (ROOT/'qt_quick_pyside6/gui_smoke_v09.py').read_text(encoding='utf-8')
        self.assertIn('"NOT_RUN"', content)
        self.assertIn('"real_file_operations": False', content)

if __name__=='__main__': unittest.main()
