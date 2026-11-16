"""Run golden memory-only contract against Python model; emit full JSON snapshots."""
from pathlib import Path
import json, sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'qt_quick_pyside6'))
from model import DemoState,fixture
CASES=json.loads((ROOT/'common/contract_cases.json').read_text(encoding='utf-8'))['cases']

def apply(model, data, step):
    op=step['op']; value=step.get('value')
    if op=='edit': model.edit(value)
    elif op=='save': model.save()
    elif op=='preview_workspace': model.preview_workspace()
    elif op=='search': model.search(data,value)
    elif op=='preview_rename': model.preview_rename(value if value is not None else data['rename_prefix'], data)
    elif op=='confirm_rename': model.confirm_rename()
    elif op=='cancel': model.cancel_demo(data)
    elif op=='set_theme': model.set_theme(value)
    elif op=='set_density': model.set_density(value)
    elif op=='reset_settings': model.reset_settings(data)
    else: raise ValueError('unexpected step '+op)

def assert_expected(snapshot, expected, id):
    for key,value in expected.items():
        if key.endswith('_contains'):
            actual=snapshot[key[:-9]]
            assert value in actual, f'{id} {key}: {value!r} not in {actual!r}'
        elif key.endswith('_length'):
            actual=len(snapshot[key[:-7]])
            assert actual==value,f'{id} {key}: {actual!r}!={value!r}'
        else:
            assert snapshot[key]==value, f'{id} {key}: {snapshot[key]!r}!={value!r}'

def main():
    data=fixture();out=[]
    for case in CASES:
        model=DemoState.from_fixture(data)
        for step in case['steps']: apply(model,data,step)
        snap=model.snapshot()
        assert_expected(snap,case['expect'],case['id'])
        out.append({'id':case['id'],'snapshot':snap})
    print(json.dumps(out,ensure_ascii=False,indent=2))
    print(f'PYTHON CONTRACT: {len(out)}/{len(CASES)} PASS',file=sys.stderr)
if __name__=='__main__': main()
