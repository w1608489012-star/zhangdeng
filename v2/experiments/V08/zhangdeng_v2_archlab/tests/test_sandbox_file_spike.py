"""Real POSIX filesystem effects, strictly in auto-created temporary directories."""
import os
import unittest
from pathlib import Path
from tools.sandbox_file_spike import DisposableFileSandbox, SandboxViolation, AuthorizationError

@unittest.skipUnless(os.name == "posix", "Linux/POSIX disposable-root experiment; Windows executor untested")
class SandboxFileSpike(unittest.TestCase):
    def test_real_rename_no_clobber_and_one_time_approval(self):
        with DisposableFileSandbox() as lab:
            lab.create_test_file('a.txt', b'untouched-synthetic-bytes')
            plan=lab.preview(['a.txt']); permit=lab.approve(plan)
            outcomes=lab.execute(plan,permit)
            self.assertEqual([x.status for x in outcomes],['succeeded'])
            self.assertFalse((lab.root/'a.txt').exists())
            self.assertEqual((lab.root/'ARCHIVE_a.txt').read_bytes(),b'untouched-synthetic-bytes')
            with self.assertRaises(AuthorizationError):lab.execute(plan,permit)
            self.assertEqual([x['event'] for x in lab.audit],['preview','approved','outcome'])

    def test_confirmation_is_required_and_preview_cannot_be_forged(self):
        with DisposableFileSandbox() as a, DisposableFileSandbox() as b:
            a.create_test_file('a.txt'); p=a.preview(['a.txt'])
            with self.assertRaises(AuthorizationError):a.execute(p,object())
            with self.assertRaises(AuthorizationError):b.approve(p)
            self.assertTrue((a.root/'a.txt').exists())

    def test_existing_target_never_overwritten(self):
        with DisposableFileSandbox() as lab:
            lab.create_test_file('a.txt',b'old')
            lab.create_test_file('ARCHIVE_a.txt',b'existing')
            with self.assertRaises(SandboxViolation):lab.preview(['a.txt'])
            self.assertEqual((lab.root/'ARCHIVE_a.txt').read_bytes(),b'existing')

    def test_conflict_introduced_after_preview(self):
        with DisposableFileSandbox() as lab:
            lab.create_test_file('a.txt',b'old')
            p=lab.preview(['a.txt']); permit=lab.approve(p)
            lab.create_test_file('ARCHIVE_a.txt',b'new-external-test-only')
            outcome=lab.execute(p,permit)
            self.assertEqual(outcome[0].status,'failed')
            self.assertEqual((lab.root/'a.txt').read_bytes(),b'old')
            self.assertEqual((lab.root/'ARCHIVE_a.txt').read_bytes(),b'new-external-test-only')

    def test_source_replaced_after_preview_rejected(self):
        with DisposableFileSandbox() as lab:
            lab.create_test_file('a.txt',b'before')
            p=lab.preview(['a.txt']); permit=lab.approve(p)
            (lab.root/'a.txt').unlink();lab.create_test_file('a.txt',b'different!!')
            self.assertEqual(lab.execute(p,permit)[0].status,'failed')
            self.assertFalse((lab.root/'ARCHIVE_a.txt').exists())

    def test_cancel_after_one_preserves_one_and_skips_rest(self):
        with DisposableFileSandbox() as lab:
            for n in ['a.txt','b.txt','c.txt']:lab.create_test_file(n)
            p=lab.preview(['a.txt','b.txt','c.txt']);permit=lab.approve(p)
            states=[x.status for x in lab.execute(p,permit,cancel_after=1)]
            self.assertEqual(states,['succeeded','not_attempted','not_attempted'])
            self.assertTrue((lab.root/'ARCHIVE_a.txt').exists())
            self.assertFalse((lab.root/'ARCHIVE_b.txt').exists())
            self.assertTrue((lab.root/'b.txt').exists())

    def test_injected_unknown_does_not_retry_next(self):
        with DisposableFileSandbox() as lab:
            for n in ['a.txt','b.txt']:lab.create_test_file(n)
            p=lab.preview(['a.txt','b.txt']);permit=lab.approve(p)
            outcomes=lab.execute(p,permit,fault_after_link_index=0)
            self.assertEqual([x.status for x in outcomes],['unknown','not_attempted'])
            self.assertTrue((lab.root/'a.txt').exists())
            self.assertTrue((lab.root/'ARCHIVE_a.txt').exists())
            self.assertTrue((lab.root/'b.txt').exists())
            with self.assertRaises(AuthorizationError):lab.execute(p,permit)

    def test_escape_names_and_symlinks_rejected(self):
        with DisposableFileSandbox() as lab:
            for bad in ['../outside.txt','x/y.txt','x\\y.txt','C:evil.txt','CON.txt','', 'file.','a\x00b.txt']:
                with self.subTest(bad=bad):
                    with self.assertRaises(SandboxViolation):lab.create_test_file(bad)
            lab.create_test_file('real.txt')
            (lab.root/'link.txt').symlink_to(lab.root/'real.txt')
            with self.assertRaises(SandboxViolation):lab.preview(['link.txt'])

    def test_case_insensitive_conflict_added_after_preview(self):
        with DisposableFileSandbox() as lab:
            lab.create_test_file('a.txt')
            p=lab.preview(['a.txt']); permit=lab.approve(p)
            lab.create_test_file('archive_A.txt', b'casefold-conflict')
            outcomes=lab.execute(p,permit)
            self.assertEqual([o.status for o in outcomes],['failed'])
            self.assertEqual((lab.root/'archive_A.txt').read_bytes(),b'casefold-conflict')
            self.assertTrue((lab.root/'a.txt').exists())

    def test_source_replaced_with_symlink_after_preview_rejected(self):
        with DisposableFileSandbox() as lab:
            lab.create_test_file('a.txt')
            p=lab.preview(['a.txt']); permit=lab.approve(p)
            (lab.root/'a.txt').unlink()
            # Link only to another file generated by the disposable sandbox.
            lab.create_test_file('safe.txt', b'content')
            (lab.root/'a.txt').symlink_to(lab.root/'safe.txt')
            outcome=lab.execute(p,permit)
            self.assertEqual(outcome[0].status,'failed')
            self.assertFalse((lab.root/'ARCHIVE_a.txt').exists())

    def test_cancel_before_first_write_and_cleanup(self):
        with DisposableFileSandbox() as lab:
            root = lab.root
            lab.create_test_file('a.txt')
            p=lab.preview(['a.txt']); permit=lab.approve(p)
            outcome=lab.execute(p,permit,cancel_after=0)
            self.assertEqual(outcome[0].status,'not_attempted')
            self.assertTrue((lab.root/'a.txt').exists())
            self.assertFalse((lab.root/'ARCHIVE_a.txt').exists())
        self.assertFalse(root.exists(), 'test-owned disposable root must be cleaned')

    def test_no_live_user_paths_accepted(self):
        with DisposableFileSandbox() as lab:
            # Interface accepts names ONLY, never absolute roots or user paths.
            for name in ['/home/user/document.txt','C:\\Users\\file.txt','..\\secret.txt']:
                with self.assertRaises(SandboxViolation):lab.preview([name])

if __name__=='__main__':unittest.main()
