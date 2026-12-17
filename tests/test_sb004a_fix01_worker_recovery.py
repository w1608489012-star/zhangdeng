from __future__ import annotations

import multiprocessing
import os
import tempfile
import time
import unittest
from pathlib import Path

from super_brain.automation import WorkspaceService
from super_brain.automation_rules import AutomationRuleService
from super_brain.storage import LocalStore


def _notification_definition(policy: str = "queue_one"):
    return {
        "trigger": {"type": "manual"},
        "action": {"type": "notification", "title": "并发检查", "message": "本地测试"},
        "concurrency": {"policy": policy, "cooldown_seconds": 0},
    }


def _claim_in_child(database_path: str, barrier, results) -> None:
    store = LocalStore(Path(database_path))
    service = AutomationRuleService(store)
    barrier.wait(timeout=8)
    results.put(service.claim_next())
    store.close()


def _run_and_wait_in_child(database_path: str, ready, finish) -> None:
    """Claim and begin a task, then exit abruptly after the parent releases it."""
    store = LocalStore(Path(database_path))
    service = AutomationRuleService(store)
    run_id = service.claim_next()
    started = service.begin_action(run_id) if run_id else None
    ready.send((run_id, bool(started)))
    finish.wait(15)
    # Deliberately bypass Python cleanup to exercise OS lock release on exit.
    os._exit(17)


class SB004AFix01WorkerRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.database = Path(self.temporary.name) / "automation.sqlite3"
        self.store = LocalStore(self.database)
        self.service = AutomationRuleService(self.store)

    def tearDown(self):
        self.service.release_worker_after_shutdown()
        self.store.close()
        self.temporary.cleanup()

    def enabled_rule(self, definition=None):
        rule_id = self.service.create_rule("并发规则", "测试", definition or _notification_definition())
        self.service.set_rule_enabled(rule_id, True, 1, user_confirmed=True)
        return rule_id

    def test_cross_process_competing_claims_only_claim_one_run(self):
        rule_id = self.enabled_rule()
        run_id = self.service.request_manual_run(rule_id)
        context = multiprocessing.get_context("spawn")
        barrier = context.Barrier(2)
        results = context.Queue()
        processes = [
            context.Process(target=_claim_in_child, args=(str(self.database), barrier, results))
            for _ in range(2)
        ]
        for process in processes:
            process.start()
        outcomes = [results.get(timeout=12) for _ in processes]
        for process in processes:
            process.join(timeout=12)
            self.assertEqual(process.exitcode, 0)
        self.assertEqual(outcomes.count(run_id), 1)
        self.assertEqual(outcomes.count(None), 1)
        self.assertEqual(self.service.run(run_id)["state"], "claimed")

    def test_abrupt_process_exit_recovery_never_replays_uncertain_action(self):
        rule_id = self.enabled_rule(_notification_definition("skip"))
        run_id = self.service.request_manual_run(rule_id)
        context = multiprocessing.get_context("spawn")
        parent_pipe, child_pipe = context.Pipe(duplex=False)
        finish = context.Event()
        process = context.Process(
            target=_run_and_wait_in_child,
            args=(str(self.database), child_pipe, finish),
        )
        process.start()
        child_pipe.close()
        second_store = None
        try:
            self.assertTrue(parent_pipe.poll(12), "worker did not report its started run")
            child_run, started = parent_pipe.recv()
            self.assertEqual(child_run, run_id)
            self.assertTrue(started)
            self.assertEqual(self.service.run(run_id)["state"], "running")

            # A second service sharing this DB observes the live OS lock and leaves
            # the active run alone.
            second_store = LocalStore(self.database)
            second_service = AutomationRuleService(second_store)
            second_service.recover_incomplete(time.time())
            self.assertEqual(self.service.run(run_id)["state"], "running")

            finish.set()
            process.join(timeout=12)
            self.assertEqual(process.exitcode, 17)
            second_service.recover_incomplete(time.time())
            self.assertEqual(self.service.run(run_id)["state"], "unknown")
            self.assertEqual(second_service.activities(), [])
        finally:
            finish.set()
            if process.is_alive():
                process.terminate()
            process.join(timeout=3)
            if second_store is not None:
                second_store.close()
            parent_pipe.close()

    def test_awaiting_confirmation_blocks_queue_one_successor(self):
        workspace_id = WorkspaceService(self.service.tasks).create_workspace("空工作空间", "", [])
        definition = {
            "trigger": {"type": "manual"},
            "action": {"type": "workspace_confirmation", "workspace_id": workspace_id},
            "concurrency": {"policy": "queue_one", "cooldown_seconds": 0},
        }
        rule_id = self.enabled_rule(definition)
        first = self.service.request_manual_run(rule_id)
        self.assertEqual(self.service.claim_next(), first)
        self.service.execute_action(first)
        self.assertEqual(self.service.run(first)["state"], "awaiting_confirmation")
        second = self.service.request_manual_run(rule_id)
        self.assertEqual(self.service.run(second)["state"], "queued")
        self.assertIsNone(self.service.claim_next())
        self.service.resolve_workspace_request(first, accepted=False)
        self.assertEqual(self.service.claim_next(), second)

    def test_workspace_confirmation_keeps_run_owned_until_durable_resolution(self):
        workspace_id = WorkspaceService(self.service.tasks).create_workspace("空工作空间", "", [])
        definition = {
            "trigger": {"type": "manual"},
            "action": {"type": "workspace_confirmation", "workspace_id": workspace_id},
            "concurrency": {"policy": "skip", "cooldown_seconds": 0},
        }
        rule_id = self.enabled_rule(definition)
        run_id = self.service.request_manual_run(rule_id)
        self.assertEqual(self.service.claim_next(), run_id)
        self.service.execute_action(run_id)
        self.assertEqual(self.service.run(run_id)["state"], "awaiting_confirmation")

        self.assertIsNotNone(self.service.authorize_workspace_confirmation(run_id))
        self.assertEqual(self.service.run(run_id)["state"], "running")
        second_store = LocalStore(self.database)
        try:
            second_service = AutomationRuleService(second_store)
            second_service.recover_incomplete(time.time())
            self.assertEqual(self.service.run(run_id)["state"], "running")
            self.service.resolve_workspace_request(
                run_id, accepted=True, workspace_run_id="local-test-workspace-run",
            )
            self.assertEqual(second_service.run(run_id)["state"], "completed")
        finally:
            second_store.close()

    def test_rule_revocation_after_claim_prevents_action_start(self):
        rule_id = self.enabled_rule(_notification_definition("skip"))
        run_id = self.service.request_manual_run(rule_id)
        self.assertEqual(self.service.claim_next(), run_id)
        self.service.set_rule_enabled(rule_id, False, 1, user_confirmed=True)
        self.assertIsNone(self.service.begin_action(run_id))
        self.assertEqual(self.service.run(run_id)["state"], "skipped")
        self.assertEqual(self.service.activities(), [])

    def test_legacy_run_without_worker_identity_is_deferred_safely(self):
        rule_id = self.enabled_rule(_notification_definition("skip"))
        run_id = self.service.request_manual_run(rule_id)
        self.assertEqual(self.service.claim_next(), run_id)
        with self.store.connection:
            self.store.connection.execute(
                "UPDATE automation_run_events SET details_json = '{}' "
                "WHERE run_id = ? AND event_name = 'run_claimed'",
                (run_id,),
            )
        self.service._worker_lock.release()
        self.service.recover_incomplete(time.time())
        self.assertEqual(self.service.run(run_id)["state"], "claimed")
        self.assertEqual(
            self.service.run_events(run_id)[-1]["event_name"], "recovery_deferred_safety_check"
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
