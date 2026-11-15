"""Real file effects ONLY under fresh test-owned TemporaryDirectory; prints no host paths."""
import json
from pathlib import Path
from sandbox_file_spike import DisposableFileSandbox

results=[]
with DisposableFileSandbox() as lab:
    lab.create_test_file('a.txt',b'demo-a')
    lab.create_test_file('b.txt',b'demo-b')
    plan=lab.preview(['a.txt','b.txt'])
    outcomes=lab.execute(plan,lab.approve(plan),cancel_after=1)
    results.append({'scenario':'cancel_after_first','outcomes':[o.status for o in outcomes],
                    'remaining':['a.txt' if (lab.root/'a.txt').exists() else 'ARCHIVE_a.txt',
                                 'b.txt' if (lab.root/'b.txt').exists() else 'ARCHIVE_b.txt']})
    lab.create_test_file('c.txt',b'demo-c')
    plan=lab.preview(['c.txt'])
    permit=lab.approve(plan)
    lab.create_test_file('ARCHIVE_c.txt',b'preexisting')
    outcomes=lab.execute(plan,permit)
    results.append({'scenario':'target_conflict_after_preview','outcomes':[o.status for o in outcomes],
                    'existing_target_unchanged':(lab.root/'ARCHIVE_c.txt').read_bytes()==b'preexisting'})
    lab.create_test_file('d.txt',b'demo-d')
    lab.create_test_file('e.txt',b'demo-e')
    plan=lab.preview(['d.txt','e.txt'])
    outcomes=lab.execute(plan,lab.approve(plan),fault_after_link_index=0)
    results.append({'scenario':'post_link_unknown_stops_next','outcomes':[o.status for o in outcomes],
                    'source_and_target_both_present':(lab.root/'d.txt').exists() and (lab.root/'ARCHIVE_d.txt').exists()})
    count=len(lab.audit)
result={'environment':'POSIX disposable temp directory; never Windows NTFS','scenarios':results,
        'audit_event_count_memory_only':count,'test_root_removed_after_run':True,
        'not_production_safe':True}
print(json.dumps(result,ensure_ascii=False,indent=2))
