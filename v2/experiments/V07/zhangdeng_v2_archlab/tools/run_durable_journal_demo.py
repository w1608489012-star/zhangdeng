"""V04 reproducible crash/evidence demonstration. POSIX disposable roots only.

Writes only to test-owned TemporaryDirectory roots with random marker tokens;
never accepts user paths or imports V1 program/data. Results are sanitized.
"""
from __future__ import annotations
import json
import os
from pathlib import Path
import subprocess
import sys

from tools.durable_journal_spike import DurableLabJournal, owned_test_root

if os.name != 'posix':
    raise SystemExit('NOT RUN: POSIX-only crash/audit demonstration')

worker = '''import os,sys
from pathlib import Path
from tools.durable_journal_spike import DurableLabJournal
root=Path(sys.argv[1]); secret=sys.argv[2]; pid=sys.argv[3]; mode=sys.argv[4]
with DurableLabJournal(root,secret) as j:
    j.start_run(pid)
    j.start_item(pid,0)
    if mode=='before_link':os._exit(71)
    os.link(root/'alpha.txt',root/'ARCHIVE_alpha.txt')
    if mode=='post_link':os._exit(72)
    os.unlink(root/'alpha.txt')
    j.finish_item(pid,0,'succeeded')
    os._exit(73)
'''

def case(mode: str) -> dict:
    with owned_test_root() as (root, secret):
        (root/'alpha.txt').write_bytes(b'v04-synthetic-payload')
        (root/'beta.txt').write_bytes(b'v04-synthetic-payload-2')
        with DurableLabJournal(root,secret) as j:
            plan=j.create_plan([('alpha.txt','ARCHIVE_alpha.txt'),('beta.txt','ARCHIVE_beta.txt')]);j.approve(plan)
        proc=subprocess.run([sys.executable,'-c',worker,str(root),secret,plan.plan_id,mode],
                            cwd=str(Path(__file__).resolve().parents[1]),text=True,capture_output=True,timeout=10)
        if proc.returncode not in (71,72,73):
            raise RuntimeError(f'Subprocess failed unexpectedly: {proc.returncode}; {proc.stderr}')
        with DurableLabJournal(root,secret) as j:
            integrity=j.integrity_check()
            phase=j.reconcile_interrupted(plan.plan_id)
            snap=j.snapshot(plan.plan_id)
            return {'case':mode,'child_exit':proc.returncode,'sqlite_integrity':integrity,
                    'file_observation':{'source_exists':(root/'alpha.txt').exists(),
                                        'target_exists':(root/'ARCHIVE_alpha.txt').exists(),
                                        'next_source_untouched':(root/'beta.txt').read_bytes()==b'v04-synthetic-payload-2',
                                        'next_target_absent':not (root/'ARCHIVE_beta.txt').exists()},
                    'recovered_plan_phase':phase,
                    'item_statuses':[x['status'] for x in snap['items']],
                    'event_sequence':[e['event'] for e in snap['events']],
                    'automatic_file_retry':'PROHIBITED'}

results=[case(mode) for mode in ('before_link','post_link','after_result')]
print(json.dumps({'purpose':'V04 POSIX disposable-root durable audit only','results':results,
                  'windows_ntfs_tested':False,'v1_accessed':False,'native_gui_tested':False},
                 indent=2,ensure_ascii=False))
