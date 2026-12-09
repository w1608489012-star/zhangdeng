"""PRODUCT-INTEGRATION01 session-mode contract tests."""

import io
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
V1_SOURCE = REPOSITORY_ROOT / "src"
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))
if str(V1_SOURCE) not in sys.path:
    sys.path.insert(0, str(V1_SOURCE))

import main  # noqa: E402
from shell_bridge import ShellBridge  # noqa: E402


class ProductIntegrationModeTests(unittest.TestCase):
    def test_command_line_flags_resolve_only_the_actual_session_mode(self):
        resolver = getattr(main, "resolve_session_mode", None)
        self.assertTrue(callable(resolver), "main must map actual flags to a typed session mode")
        self.assertEqual(
            resolver(isolated_db=False, plan_lab=False), "demo",
        )
        self.assertEqual(
            resolver(isolated_db=True, plan_lab=False), "isolated_workspace",
        )
        self.assertEqual(
            resolver(isolated_db=True, plan_lab=True), "isolated_planlab",
        )
        self.assertEqual(
            resolver(isolated_db=True, plan_lab=False, file_lab=True), "isolated_filelab",
        )
        with self.assertRaises(ValueError):
            resolver(isolated_db=False, plan_lab=True)
        with self.assertRaises(ValueError):
            resolver(isolated_db=False, plan_lab=False, file_lab=True)
        with self.assertRaises(ValueError):
            resolver(isolated_db=True, plan_lab=True, file_lab=True)

    def test_cli_rejects_file_lab_without_database_and_with_plan_lab(self):
        with patch.object(sys, "argv", ["v2-app", "--dev-file-lab"]), patch("sys.stderr", io.StringIO()):
            with self.assertRaises(SystemExit) as missing_db:
                main.main()
        self.assertEqual(missing_db.exception.code, 2)
        with patch.object(
            sys, "argv", ["v2-app", "--dev-isolated-db", "--dev-file-lab", "--dev-plan-lab"],
        ), patch("sys.stderr", io.StringIO()):
            with self.assertRaises(SystemExit) as incompatible:
                main.main()
        self.assertEqual(incompatible.exception.code, 2)

    def test_explicit_file_lab_initializes_the_search_and_rename_adapters(self):
        script = f'''\
import sys
sys.path.insert(0, {str(APP_ROOT)!r})
sys.path.insert(0, {str(V1_SOURCE)!r})
import main
from PySide6.QtGui import QGuiApplication
from unittest.mock import patch
from domain.file_search import FileSearchAdapter
from domain.file_rename_preview import FileRenamePreviewAdapter
with (
    patch.object(sys, "argv", ["main.py", "--dev-isolated-db", "--dev-file-lab"]),
    patch.object(QGuiApplication, "exec", return_value=0),
    patch("domain.file_search.FileSearchAdapter", wraps=FileSearchAdapter) as search_factory,
    patch("domain.file_rename_preview.FileRenamePreviewAdapter", wraps=FileRenamePreviewAdapter) as rename_factory,
):
    result = main.main()
    assert result == 0, result
    search_factory.assert_called_once()
    rename_factory.assert_called_once()
print("isolated_file_lab_initialization=PASS")
'''
        environment = os.environ.copy()
        environment["QT_QPA_PLATFORM"] = "offscreen"
        result = subprocess.run(
            [sys.executable, "-c", script],
            cwd=REPOSITORY_ROOT,
            env=environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("isolated_file_lab_initialization=PASS", result.stdout)

    def test_shell_bridge_discloses_mode_database_effects_and_execution_boundary(self):
        cases = (
            (
                "demo", "演示数据", "仅保存在内存", "不连接正式用户数据库",
                "不连接正式用户数据库", "不授权",
            ),
            (
                "isolated_workspace", "临时测试数据", "临时测试数据库",
                "保存会写入本次会话", "未连接正式用户数据库", "不授权",
            ),
            (
                "isolated_planlab", "启动前计划实验", "临时测试数据库",
                "显式生成或取消计划会写入任务、计划和审计记录",
                "未连接正式用户数据库", "不授权",
            ),
            (
                "isolated_filelab", "临时文件搜索实验", "专属临时数据库与合成目录",
                "显式搜索才会扫描文件名和元数据",
                "正式用户目录与正式数据库未接入", "修改文件",
            ),
        )
        for mode, label, home_phrase, effect_phrase, privacy_phrase, safety_phrase in cases:
            with self.subTest(mode=mode):
                try:
                    shell = ShellBridge(session_mode=mode)
                except TypeError as exc:
                    self.fail(f"ShellBridge does not yet accept actual session mode: {exc}")
                self.assertEqual(shell.sessionMode, mode)
                self.assertEqual(shell.modeLabel, label)
                self.assertIn(home_phrase, shell.modeNotice)
                self.assertIn(effect_phrase, shell.modeNotice)
                self.assertIn(privacy_phrase, shell.modeNotice)
                self.assertIn(safety_phrase, shell.modeNotice)
                self.assertNotIn("不会写入数据库", shell.modeNotice)
                if mode != "demo":
                    self.assertIn("正常退出后清理", shell.modeNotice)
                    self.assertIn("崩溃时不保证清理", shell.modeNotice)

    def test_unknown_session_mode_is_rejected_instead_of_mislabelled(self):
        try:
            ShellBridge(session_mode="production")
        except ValueError:
            return
        except TypeError as exc:
            self.fail(f"ShellBridge has no session-mode validation yet: {exc}")
        self.fail("unknown session mode was accepted")


if __name__ == "__main__":
    unittest.main()
