"""SB-004A independent regression cases supplied with the review archive."""
from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path

from super_brain.storage import LocalStore
from super_brain.automation_rules import AutomationRuleService


def definition(policy):
    return {
        "trigger": {"type": "manual"},
        "action": {"type": "notification", "title": "独立复验", "message": "只写测试数据库"},
        "concurrency": {"policy": policy, "cooldown_seconds": 0},
    }


class SB004AIndependentRegressions(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        path = Path(self.dir.name) / "rules.sqlite3"
        self.store1 = LocalStore(path)
        self.store2 = LocalStore(path)
        self.service1 = AutomationRuleService(self.store1)
        self.service2 = AutomationRuleService(self.store2)

    def tearDown(self):
        self.service2.release_worker_after_shutdown()
        self.service1.release_worker_after_shutdown()
        self.store2.close()
        self.store1.close()
        self.dir.cleanup()

    def enabled_rule(self, policy="queue_one"):
        rid = self.service1.create_rule("并发检查", "", definition(policy))
        self.service1.set_rule_enabled(rid, True, 1, user_confirmed=True)
        return rid

    def test_queue_one_waits_until_prior_running_execution_finishes(self):
        """A later queued occurrence cannot be claimed while its predecessor runs."""
        rule = self.enabled_rule("queue_one")
        first = self.service1.request_manual_run(rule)
        self.assertEqual(self.service1.claim_next(), first)
        self.assertIsNotNone(self.service1.begin_action(first))
        second = self.service2.request_manual_run(rule)
        self.assertEqual(self.service2.run(second)["state"], "queued")
        self.assertIsNone(self.service2.claim_next())
        self.assertEqual(self.service2.run(second)["state"], "queued")
        self.service1._finish_action_with_activity(
            first, "completed", "notification", "测试完成", "本地模拟", {}
        )
        self.assertEqual(self.service2.claim_next(), second)

    def test_recovery_must_not_reclassify_other_live_worker_as_crashed(self):
        """A second live service must preserve the first worker's running task."""
        rule = self.enabled_rule("skip")
        run = self.service1.request_manual_run(rule)
        self.assertEqual(self.service1.claim_next(), run)
        self.assertIsNotNone(self.service1.begin_action(run))
        self.assertEqual(self.service1.run(run)["state"], "running")
        self.service2.recover_incomplete(time.time())
        self.assertEqual(self.service1.run(run)["state"], "running")
        self.service1._finish_action_with_activity(
            run, "completed", "notification", "正常完成", "本地模拟", {}
        )
        self.assertEqual(self.service2.run(run)["state"], "completed")
        self.assertEqual(len(self.service2.activities()), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
