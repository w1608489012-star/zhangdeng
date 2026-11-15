"""V04 laboratory-only persistent audit and hard-crash recovery tests.

All writes stay inside auto-created POSIX TemporaryDirectory roots. Never uses
user-selected paths or V1 data. The helper subprocess can be terminated with
os._exit to model a hard crash after a synthetic filesystem side effect.
"""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import unittest

from tools.durable_journal_spike import (
    DurableLabJournal, JournalViolation, PlanIdentity, owned_test_root,
)


@unittest.skipUnless(os.name == 'posix','V04 file and crash experiments are POSIX only')
class DurableJournalSpikeTests(unittest.TestCase):

    def test_persistence_after_close_and_reopen(self):
        with owned_test_root() as (root,secret):
            with DurableLabJournal(root,secret) as j:
                p=j.create_plan([('alpha.txt','ARCHIVE_alpha.txt')])
                j.approve(p)
                j.start_run(p.plan_id)
                j.start_item(p.plan_id,0)
                j.finish_item(p.plan_id,0,'succeeded')
                self.assertEqual(j.finalize(p.plan_id),'completed')
                self.assertEqual(j.integrity_check(),'ok')
            with DurableLabJournal(root,secret) as j:
                snap=j.snapshot(p.plan_id)
                self.assertEqual(snap['phase'],'completed')
                self.assertEqual(snap['items'][0]['status'],'succeeded')
                self.assertEqual(j.reconcile_interrupted(p.plan_id),'completed')

    def test_one_time_approval_cannot_replay(self):
        with owned_test_root() as (root,secret), DurableLabJournal(root,secret) as j:
            p=j.create_plan([('a.txt','ARCHIVE_a.txt')]);j.approve(p);j.start_run(p.plan_id)
            with self.assertRaises(JournalViolation):j.start_run(p.plan_id)
            with self.assertRaises(JournalViolation):j.approve(p)

    def test_forged_approval_digest_rejected(self):
        with owned_test_root() as (root,secret), DurableLabJournal(root,secret) as j:
            p=j.create_plan([('a.txt','ARCHIVE_a.txt')])
            with self.assertRaises(JournalViolation):j.approve(PlanIdentity(p.plan_id,'0'*64))
            self.assertEqual(j.snapshot(p.plan_id)['phase'],'previewed')

    def test_duplicate_item_outcome_does_not_corrupt_audit(self):
        with owned_test_root() as (root,secret), DurableLabJournal(root,secret) as j:
            p=j.create_plan([('a.txt','ARCHIVE_a.txt')]);j.approve(p);j.start_run(p.plan_id)
            j.start_item(p.plan_id,0);j.finish_item(p.plan_id,0,'succeeded')
            with self.assertRaises(JournalViolation):j.finish_item(p.plan_id,0,'failed')
            self.assertEqual(j.snapshot(p.plan_id)['items'][0]['status'],'succeeded')

    def test_no_second_item_before_first_resolves(self):
        with owned_test_root() as (root,secret), DurableLabJournal(root,secret) as j:
            p=j.create_plan([('a.txt','A_a.txt'),('b.txt','A_b.txt')]);j.approve(p);j.start_run(p.plan_id)
            with self.assertRaises(JournalViolation):j.start_item(p.plan_id,1)
            j.start_item(p.plan_id,0)
            with self.assertRaises(JournalViolation):j.start_item(p.plan_id,1)
            j.finish_item(p.plan_id,0,'succeeded');j.start_item(p.plan_id,1)

    def test_cancellation_keeps_completed_and_marks_pending_not_attempted(self):
        with owned_test_root() as (root,secret), DurableLabJournal(root,secret) as j:
            p=j.create_plan([('a.txt','A_a.txt'),('b.txt','A_b.txt')]);j.approve(p);j.start_run(p.plan_id)
            j.start_item(p.plan_id,0);j.finish_item(p.plan_id,0,'succeeded')
            j.request_cancel(p.plan_id)
            with self.assertRaises(JournalViolation):j.start_item(p.plan_id,1)
            self.assertEqual(j.finalize(p.plan_id),'cancelled')
            self.assertEqual([x['status'] for x in j.snapshot(p.plan_id)['items']],['succeeded','not_attempted'])

    def test_no_completion_when_item_is_unresolved(self):
        with owned_test_root() as (root,secret), DurableLabJournal(root,secret) as j:
            p=j.create_plan([('a.txt','A_a.txt')]);j.approve(p);j.start_run(p.plan_id);j.start_item(p.plan_id,0)
            with self.assertRaises(JournalViolation):j.finalize(p.plan_id)
            self.assertEqual(j.snapshot(p.plan_id)['phase'],'running')

    def test_started_without_result_becomes_unknown_even_if_no_effect(self):
        with owned_test_root() as (root,secret):
            with DurableLabJournal(root,secret) as j:
                p=j.create_plan([('a.txt','A_a.txt'),('b.txt','A_b.txt')]);j.approve(p);j.start_run(p.plan_id);j.start_item(p.plan_id,0)
            with DurableLabJournal(root,secret) as j:
                self.assertEqual(j.reconcile_interrupted(p.plan_id),'needs_manual_intervention')
                self.assertEqual([x['status'] for x in j.snapshot(p.plan_id)['items']],['unknown','not_attempted'])
                with self.assertRaises(JournalViolation):j.start_run(p.plan_id)
                event_count=len(j.snapshot(p.plan_id)['events'])
                self.assertEqual(j.reconcile_interrupted(p.plan_id),'needs_manual_intervention')
                self.assertEqual(len(j.snapshot(p.plan_id)['events']),event_count)

    def test_preapproved_but_never_started_must_not_autorun(self):
        with owned_test_root() as (root,secret):
            with DurableLabJournal(root,secret) as j:
                p=j.create_plan([('a.txt','A_a.txt')]);j.approve(p)
            with DurableLabJournal(root,secret) as j:
                self.assertEqual(j.reconcile_interrupted(p.plan_id),'interrupted')
                self.assertEqual(j.snapshot(p.plan_id)['items'][0]['status'],'not_attempted')
                with self.assertRaises(JournalViolation):j.start_run(p.plan_id)

    def test_failed_terminal_state_and_no_auto_retry(self):
        with owned_test_root() as (root,secret):
            with DurableLabJournal(root,secret) as j:
                p=j.create_plan([('a.txt','A_a.txt')]);j.approve(p);j.start_run(p.plan_id);j.start_item(p.plan_id,0)
                j.finish_item(p.plan_id,0,'failed')
                self.assertEqual(j.finalize(p.plan_id),'partial_failure')
            with DurableLabJournal(root,secret) as j:
                self.assertEqual(j.reconcile_interrupted(p.plan_id),'partial_failure')
                with self.assertRaises(JournalViolation):j.start_run(p.plan_id)

    def test_unauthorized_names_rejected(self):
        with owned_test_root() as (root,secret), DurableLabJournal(root,secret) as j:
            for src in ('../outside','C:\\Users\\user.txt','folder/x','CON.txt','bad:thing'):
                with self.subTest(src=src),self.assertRaises(ValueError):
                    j.create_plan([(src,'ARCHIVE_a.txt')])
            with self.assertRaises(JournalViolation):j.create_plan([('a.txt','A_a.txt'),('b.txt','a.txt')])

    def test_marker_rejection(self):
        with owned_test_root() as (root,secret):
            with self.assertRaises(JournalViolation):DurableLabJournal(root,'0'*48)
            with DurableLabJournal(root,secret) as j:
                self.assertEqual(j.integrity_check(),'ok')

    def test_real_post_link_abrupt_process_exit_is_unknown(self):
        self._crash_scenario('post_link',expected=['unknown','not_attempted'],target_exists=True)

    def test_real_post_result_abrupt_process_exit_preserves_success(self):
        self._crash_scenario('after_result',expected=['succeeded','not_attempted'],target_exists=True)

    def test_crash_before_side_effect_conservatively_unknown(self):
        self._crash_scenario('before_link',expected=['unknown','not_attempted'],target_exists=False)

    def _crash_scenario(self,mode,expected,target_exists):
        with owned_test_root() as (root,secret):
            (root/'alpha.txt').write_bytes(b'v04-test-only')
            (root/'beta.txt').write_bytes(b'v04-other-test-only')
            with DurableLabJournal(root,secret) as j:
                p=j.create_plan([('alpha.txt','ARCHIVE_alpha.txt'),('beta.txt','ARCHIVE_beta.txt')]);j.approve(p)
            # Worker receives ONLY our new test-owned root and its random marker.
            # os._exit bypasses a graceful close, modelling abrupt worker termination.
            worker = '''import os,sys
from pathlib import Path
from tools.durable_journal_spike import DurableLabJournal
root=Path(sys.argv[1]); secret=sys.argv[2]; pid=sys.argv[3]; mode=sys.argv[4]
with DurableLabJournal(root,secret) as j:
    j.start_run(pid); j.start_item(pid,0)
    if mode=='before_link': os._exit(71)
    os.link(root/'alpha.txt',root/'ARCHIVE_alpha.txt')
    if mode=='post_link': os._exit(72)
    os.unlink(root/'alpha.txt')
    j.finish_item(pid,0,'succeeded')
    if mode=='after_result': os._exit(73)
'''
            project_root=Path(__file__).resolve().parents[1]
            p2=subprocess.run([sys.executable,'-c',worker,str(root),secret,p.plan_id,mode],
                              cwd=project_root,capture_output=True,text=True,timeout=10)
            self.assertIn(p2.returncode,{71,72,73},p2.stderr)
            self.assertEqual((root/'ARCHIVE_alpha.txt').exists(),target_exists)
            self.assertTrue((root/'beta.txt').exists())
            with DurableLabJournal(root,secret) as j:
                self.assertEqual(j.integrity_check(),'ok')
                phase=j.reconcile_interrupted(p.plan_id)
                snap=j.snapshot(p.plan_id)
                self.assertEqual([x['status'] for x in snap['items']],expected)
                self.assertEqual(phase,'needs_manual_intervention' if 'unknown' in expected else 'interrupted')
                self.assertEqual([x['event'] for x in snap['events'] if x['event']=='item_started'],['item_started'])
                self.assertEqual(snap['events'][-1]['event'],'recovered_without_replay')
                with self.assertRaises(JournalViolation):j.start_run(p.plan_id)


if __name__=='__main__':
    unittest.main()

# Keep these regression tests inside the executable suite even when classes are
# refactored: unknown results must freeze a run before next item begins.
@unittest.skipUnless(os.name == 'posix', 'POSIX-only lab')
class DurableJournalUnknownAndConcurrency(unittest.TestCase):
    def test_unknown_freezes_next_item_and_terminalizes_pending(self):
        with owned_test_root() as (root, secret), DurableLabJournal(root, secret) as j:
            p = j.create_plan([('a.txt','X_a.txt'),('b.txt','X_b.txt')])
            j.approve(p);j.start_run(p.plan_id)
            j.start_item(p.plan_id,0)
            j.finish_item(p.plan_id,0,'unknown')
            self.assertEqual(j.snapshot(p.plan_id)['phase'],'stopping_unknown')
            with self.assertRaises(JournalViolation):j.start_item(p.plan_id,1)
            self.assertEqual(j.finalize(p.plan_id),'needs_manual_intervention')
            self.assertEqual([x['status'] for x in j.snapshot(p.plan_id)['items']],
                             ['unknown','not_attempted'])

    def test_two_connections_cannot_both_start_same_approved_plan(self):
        with owned_test_root() as (root, secret):
            with DurableLabJournal(root, secret) as j1, DurableLabJournal(root, secret) as j2:
                p=j1.create_plan([('a.txt','X_a.txt')]);j1.approve(p)
                j1.start_run(p.plan_id)
                with self.assertRaises(JournalViolation):j2.start_run(p.plan_id)
                self.assertEqual(j2.snapshot(p.plan_id)['phase'],'running')
