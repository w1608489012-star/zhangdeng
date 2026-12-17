import hashlib, importlib.util, json, subprocess, sys, uuid
from pathlib import Path

product = Path(r'D:\codex\zhangdeng-final-batch05-layout-redesign-implement01')
candidate = Path(r'D:\codex\handoff\FINAL_BATCH05_FILE_ORGANIZATION_TEST_GOVERNANCE01')
out = candidate / 'evidence' / 'microfix02_runner_scope_callchain_final' / 'red_original'
out.mkdir(parents=True, exist_ok=True)
base_commit = '789c217f37633ddc221b0cb9d2416687594cdcf6'
source = subprocess.check_output(['git', '-C', str(product), 'show', base_commit + ':v2/tools/test_runner.py'])
(out / 'baseline_test_runner.py').write_bytes(source)
module_name = 'legacy_test_runner_red_probe'
spec = importlib.util.spec_from_loader(module_name, loader=None)
legacy = importlib.util.module_from_spec(spec)
legacy.__file__ = str(product / 'v2' / 'tools' / 'test_runner.py')
sys.modules[module_name] = legacy
exec(compile(source, legacy.__file__, 'exec'), legacy.__dict__)
sys.path.insert(0, str(product / 'v2' / 'tools'))
import test_runner as current

catalog, inventory = current.load_manifests()
parent = product.parent / '.tg01-file-organization-runs' / ('red-preflight-synthetic-' + uuid.uuid4().hex) / '.tg01-native-cross-volume-root'
parent.mkdir(parents=True)
(parent / legacy.NATIVE_PARENT_MARKER).write_text(uuid.uuid4().hex, encoding='ascii')
legacy.load_manifests = lambda: (catalog, inventory)
legacy.verify_sources = current.verify_sources
legacy.observe_product_git_identity = lambda: {
    'branch': 'v2-final-batch05-layout-redesign-implement01',
    'HEAD': base_commit,
    'tree': 'bdb4a9ec34118349ebca4f347aeeb0c9babfbe1d',
    'parent': '14ca19548b28b5b58f52612eb0285b8309489737',
    'app_tree': '69d7c823be8909a4e3cfd93b95c0cbe89bc1c8a0',
    'app_worktree_clean': True,
}
legacy.validate_product_target = lambda identity, selected_scope: None
legacy._native_preflight = lambda identity, selected_scope: {
    'cross_parent': str(parent), 'injected_for_environment_only': True
}
legacy.EVIDENCE = out
exit_code, summary = legacy.run_action('run', 'file_organization_native_windows01')
preflight_path = next(iter(sorted(out.glob('ee01-*-preflight.log'))), None)
if preflight_path and preflight_path.exists():
    (out / 'preflight_observed.log').write_bytes(preflight_path.read_bytes())
log_text = (out / 'preflight_observed.log').read_text(encoding='utf-8', errors='replace') if (out / 'preflight_observed.log').exists() else ''
result = {
    'baseline_commit': base_commit,
    'baseline_runner_git_blob': subprocess.check_output(['git', '-C', str(product), 'rev-parse', base_commit + ':v2/tools/test_runner.py'], text=True).strip(),
    'baseline_runner_sha256': hashlib.sha256(source).hexdigest(),
    'scope': 'file_organization_native_windows01',
    'environment': 'synthetic profile and roots; native preflight replaced only to reach child environment validator; no pytest child launched and no native file-operation test executed',
    'exit_code': exit_code,
    'status': summary.get('status'),
    'execution_status': summary.get('execution_status'),
    'failure_reason': summary.get('failure_reason'),
    'collected_node_count': summary.get('collected_node_count'),
    'preflight_log': str(out / 'preflight_observed.log'),
}
(out / 'red_observed.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result, indent=2))
if summary.get('failure_reason', {}).get('type') != 'NameError' or 'scope' not in log_text:
    raise SystemExit('baseline RED did not reproduce the original undefined scope variable')
