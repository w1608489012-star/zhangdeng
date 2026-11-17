"""PRODUCT-INTEGRATION01 session-mode contract tests."""

from pathlib import Path
import sys
import unittest

APP_ROOT = Path(__file__).resolve().parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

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
        with self.assertRaises(ValueError):
            resolver(isolated_db=False, plan_lab=True)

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
