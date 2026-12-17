import json, os, subprocess, sys, uuid
from pathlib import Path
product = Path(r'D:\codex\zhangdeng-final-batch05-layout-redesign-implement01')
candidate = Path(r'D:\codex\handoff\FINAL_BATCH05_FILE_ORGANIZATION_TEST_GOVERNANCE01')
evidence = candidate / 'evidence' / 'microfix02_runner_scope_callchain_final'
run_id = 'scope-callchain-final-' + uuid.uuid4().hex
sys.path.insert(0, str(product / 'v2' / 'tools'))
import test_runner
synthetic = test_runner._file_organization_test_environment(run_id)
env = os.environ.copy()
env.update(synthetic)
env['PYTEST_DISABLE_PLUGIN_AUTOLOAD'] = '1'
env['PYTEST_ADDOPTS'] = ''
env['PYTEST_PLUGINS'] = ''
env['PYTHONPATH'] = os.pathsep.join((str(product / 'v2' / 'app'), str(candidate), str(candidate / 'candidate' / 'support')))
basetemp = Path(r'D:\codex\handoff') / ('tg01-final-selftest-' + uuid.uuid4().hex)
basetemp.mkdir()
command = [sys.executable, '-m', 'pytest', '-p', 'no:cacheprovider', '--basetemp', str(basetemp), '-q', str(candidate / 'candidate' / 'tests' / 'test_formal_runner_admission_selftest.py')]
completed = subprocess.run(command, cwd=product, env=env, capture_output=True, text=False, timeout=180, shell=False)
(evidence / 'stdout.raw').write_bytes(completed.stdout)
(evidence / 'stderr.raw').write_bytes(completed.stderr)
(evidence / 'stdout.txt').write_text(completed.stdout.decode('utf-8', 'replace'), encoding='utf-8')
(evidence / 'stderr.txt').write_text(completed.stderr.decode('utf-8', 'replace'), encoding='utf-8')
summary = {'run_id': run_id, 'command': command, 'cwd': str(product), 'python': sys.executable,
           'exit_code': completed.returncode, 'test_root': synthetic['ZD_FO_TEST_ROOT'],
           'evidence_root': synthetic['ZD_FO_EVIDENCE_ROOT'], 'helper_root': synthetic['ZD_TG01_HELPER_ROOT'],
           'pytest_basetemp': str(basetemp), 'official_safety_plugin_loaded': False,
           'result_summary': completed.stdout.decode('utf-8', 'replace').splitlines()[-1] if completed.stdout else ''}
(evidence / 'run.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
print(json.dumps({k: summary[k] for k in ('run_id','exit_code','result_summary','test_root','pytest_basetemp','official_safety_plugin_loaded')}, indent=2))
print(completed.stdout.decode('utf-8','replace').encode('ascii','backslashreplace').decode('ascii'))
raise SystemExit(completed.returncode)
