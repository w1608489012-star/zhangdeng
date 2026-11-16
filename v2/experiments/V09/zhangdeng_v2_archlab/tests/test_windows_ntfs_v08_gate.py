"""Fixture-only tests of strict NTFS result classification (no live Windows claim)."""
from __future__ import annotations
import copy
import unittest
from tools.windows_ntfs_v08_gate import REQUIRED_CASES, OPTIONAL_CASE, GateFailure, evaluate_report


def passing_report(optional='PASS'):
    return {
        'status': 'PASS' if optional == 'PASS' else 'PASS_WITH_GAP',
        'scope': 'synthetic NTFS temp only; not production-grade safety',
        'filesystem': 'NTFS',
        'cases': ([{'id': x, 'status': 'PASS'} for x in REQUIRED_CASES] +
                  [{'id': OPTIONAL_CASE, 'status': optional}]),
        'v1_accessed': False,
        'external_paths_accepted': False,
        'windows_gui_tested': False,
        'safe_for_real_files': False,
    }


class NtfsGateV08Tests(unittest.TestCase):
    def test_all_pass(self):
        self.assertEqual(evaluate_report(passing_report())['gate'], 'PASS')

    def test_only_approved_optional_gap(self):
        r = evaluate_report(passing_report('NOT_RUN'))
        self.assertEqual(r['gate'], 'PASS_WITH_CAPABILITY_GAP')
        self.assertFalse(r['windows_11_gui_verified'])

    def test_missing_required_case_rejected(self):
        r = passing_report(); r['cases'].pop(0)
        with self.assertRaises(GateFailure): evaluate_report(r)

    def test_duplicate_case_rejected(self):
        r = passing_report(); r['cases'].append(copy.deepcopy(r['cases'][0]))
        with self.assertRaises(GateFailure): evaluate_report(r)

    def test_hidden_failure_rejected_even_when_summary_pass(self):
        r = passing_report(); r['cases'][2]['status'] = 'NOT_RUN'
        with self.assertRaises(GateFailure): evaluate_report(r)

    def test_missing_scope_flags_rejected(self):
        for key in ('v1_accessed', 'external_paths_accepted',
                    'windows_gui_tested', 'safe_for_real_files'):
            with self.subTest(key=key):
                r = passing_report(); del r[key]
                with self.assertRaises(GateFailure): evaluate_report(r)

    def test_fake_non_ntfs_report_rejected(self):
        r = passing_report(); r['filesystem'] = 'ReFS'
        with self.assertRaises(GateFailure): evaluate_report(r)

    def test_mismatched_summary_rejected(self):
        r = passing_report('NOT_RUN'); r['status'] = 'PASS'
        with self.assertRaises(GateFailure): evaluate_report(r)


if __name__ == '__main__':
    unittest.main()
