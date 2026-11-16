"""Platform-neutral source/contract tests; they do not claim NTFS validation."""
import os
import subprocess
import sys
import unittest
from pathlib import Path
from tools.windows_ntfs_probe_v05 import LabViolation, safe_name


class WindowsV05NonWindowsChecks(unittest.TestCase):
    def test_safe_single_component_names(self):
        for name in ['hello.txt','季度报告.pdf','a_b-c.txt','归档_季度报告.pdf']:
            self.assertEqual(safe_name(name), name)

    def test_forbidden_names_and_paths(self):
        for bad in ['','..','.', '../escape', r'C:\Users\someone\x.txt', 'NUL.txt', 'con', 'bad.', 'file ', 'file:bad', 'folder/name', 'a\0b']:
            with self.subTest(bad=bad), self.assertRaises(LabViolation):
                safe_name(bad)

    @unittest.skipIf(os.name == 'nt', 'This negative-run check is only for non-Windows environments')
    def test_windows_probe_not_claimed_on_linux(self):
        lab = Path(__file__).resolve().parents[1]
        run = subprocess.run([sys.executable, str(lab/'tools/windows_ntfs_probe_v05.py')],
                             capture_output=True, text=True, timeout=15)
        self.assertEqual(run.returncode, 3, run.stderr)
        self.assertIn('NOT_RUN', run.stdout)

    def test_windows_probe_contains_no_user_path_cli(self):
        src=(Path(__file__).resolve().parents[1]/'tools/windows_ntfs_probe_v05.py').read_text(encoding='utf-8')
        self.assertIn('TemporaryDirectory(prefix=PREFIX)',src)
        self.assertIn('if len(sys.argv) != 1:',src)
        self.assertNotIn('argparse',src)
        self.assertNotIn('os.replace(',src)


if __name__ == '__main__':
    unittest.main()
