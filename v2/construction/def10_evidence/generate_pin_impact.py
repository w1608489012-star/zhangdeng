import csv, hashlib, json, pathlib, subprocess
root=pathlib.Path.cwd()
base='0ab61576abcff6be464f42321e61ec3a573eeb2f'
files=['v2/app/qml/pages/FeatureCatalog.js','v2/app/qml/pages/AutomationPage.qml']
scopes=json.loads((root/'v2/tools/test_scopes.json').read_text(encoding='utf-8'))['scopes']
out=root/'v2/construction/def10_evidence/pin_impact.csv'
rows=[]
for scope_name, scope in scopes.items():
    hashes=scope.get('source_sha256',{})
    for rel in files:
        if rel not in hashes: continue
        old=hashes[rel]
        baseline=subprocess.run(['git','show',f'{base}:{rel}'],cwd=root,check=True,capture_output=True).stdout
        actual=(root/rel).read_bytes()
        rows.append({'scope':scope_name,'execution':scope.get('execution',''),'nodes':scope.get('expected_node_count',''),'file':rel,'manifest_pin':old,'baseline_sha256':hashlib.sha256(baseline).hexdigest(),'candidate_sha256':hashlib.sha256(actual).hexdigest(),'pin_matches_baseline':str(old==hashlib.sha256(baseline).hexdigest()).lower(),'pin_matches_candidate':str(old==hashlib.sha256(actual).hexdigest()).lower()})
with out.open('w',newline='',encoding='utf-8') as f:
    w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
unique={r['scope'] for r in rows}
print(f'entries={len(rows)} unique_scopes={len(unique)} unique_scope_nodes={sum(int(scopes[s]["expected_node_count"]) for s in unique)}')
for r in rows: print(f'{r["scope"]}|{r["file"]}|expected={r["manifest_pin"]}|baseline={r["baseline_sha256"]}|candidate={r["candidate_sha256"]}|baseline_match={r["pin_matches_baseline"]}')
