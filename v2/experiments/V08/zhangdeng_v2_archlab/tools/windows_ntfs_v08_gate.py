"""Strict CI evaluation for V05's Windows-only disposable NTFS probe.

Do not confuse a JSON report with platform attestation: the caller must also
verify the GitHub Actions runner is Windows. Neither tool authorizes real user
file operations; the test probe is limited to disposable synthetic files.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REQUIRED_CASES = (
    'windows_no_replace_existing_target',
    'rename_preserves_identity',
    'source_changed_after_preview_rejected',
    'late_target_conflict_preserved',
    'cancel_preserves_done_and_skips_next',
    'unicode_filename',
    'sqlite_reopen_unknown_not_replayed',
)
OPTIONAL_CASE = 'file_symlink_reparse_rejected'


class GateFailure(ValueError):
    """The reported evidence does not satisfy the V08 NTFS entry gate."""


def evaluate_report(payload: object) -> dict[str, object]:
    if not isinstance(payload, dict):
        raise GateFailure('Expected JSON object')
    if payload.get('filesystem') != 'NTFS':
        raise GateFailure('NTFS was not verified')
    for key in ('v1_accessed', 'external_paths_accepted',
                'windows_gui_tested', 'safe_for_real_files'):
        if payload.get(key) is not False:
            raise GateFailure(f'{key} must be explicitly false')
    if not isinstance(payload.get('scope'), str) or 'synthetic' not in payload['scope'].lower():
        raise GateFailure('Missing synthetic-test scope')
    cases = payload.get('cases')
    if not isinstance(cases, list):
        raise GateFailure('Missing cases array')
    by_id: dict[str, str] = {}
    for entry in cases:
        if not isinstance(entry, dict) or not isinstance(entry.get('id'), str):
            raise GateFailure('Malformed case entry')
        case_id = entry['id']
        if case_id in by_id:
            raise GateFailure(f'Duplicate case {case_id}')
        by_id[case_id] = entry.get('status')
    if set(by_id) != {*REQUIRED_CASES, OPTIONAL_CASE}:
        raise GateFailure('Case list is incomplete or includes unexpected cases')
    for case_id in REQUIRED_CASES:
        if by_id[case_id] != 'PASS':
            raise GateFailure(f'Required NTFS case {case_id} did not pass')
    if by_id[OPTIONAL_CASE] not in ('PASS', 'NOT_RUN'):
        raise GateFailure(f'Optional NTFS case {OPTIONAL_CASE} failed')
    optional_skipped = by_id[OPTIONAL_CASE] == 'NOT_RUN'
    expected_status = 'PASS_WITH_GAP' if optional_skipped else 'PASS'
    if payload.get('status') != expected_status:
        raise GateFailure(f'Overall status must be {expected_status}')
    return {
        'gate': 'PASS_WITH_CAPABILITY_GAP' if optional_skipped else 'PASS',
        'platform': 'reported_Windows_NTFS_disposable_test',
        'required_cases_passed': len(REQUIRED_CASES),
        'optional_symlink_case': by_id[OPTIONAL_CASE],
        'windows_11_gui_verified': False,
        'production_file_safety_verified': False,
    }


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if len(args) != 1:
        print('Usage: python tools/windows_ntfs_v08_gate.py PROBE_REPORT.json', file=sys.stderr)
        return 2
    try:
        payload = json.loads(Path(args[0]).read_text(encoding='utf-8-sig'))
        result = evaluate_report(payload)
    except (ValueError, OSError, UnicodeError) as exc:
        print(f'V08 NTFS CI GATE FAIL: {exc}', file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
