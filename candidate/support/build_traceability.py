from __future__ import annotations
import csv, hashlib, json
from pathlib import Path
root=Path(r"D:\codex\handoff\FINAL_BATCH05_FILE_ORGANIZATION_TEST_GOVERNANCE01")
repo=Path(r"D:\codex\zhangdeng-final-batch05-layout-redesign-implement01")
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def writecsv(path, headers, rows):
    with path.open("w",newline="",encoding="utf-8-sig") as f:
        w=csv.DictWriter(f,fieldnames=headers); w.writeheader(); w.writerows(rows)
modules=[
("v2/app/domain/file_organization_bridge.py","桥接与服务边界；默认关闭、隔离前置、取消/恢复入口","SEC-10, SEC-12, SEC-14","test_executor_and_bridge_remain_closed_by_default; test_execution_enablement_requires_isolation_before_native_calls; test_request_cancel_requires_confirmation_and_signals_active_worker","无正式批准节点；test_scopes与approved_nodes均无对该模块的显式测试引用/Pin","候选有服务默认关闭、隔离和取消守卫；无正式路由/Qt/EE01覆盖","建议contract01，31个便携节点候选；原生桥接另行审查","合成profile；不连接FilesPage/main.py，不调用Windows文件操作","批准Python 3.12.4环境；原生/Qt验收需独立准入"),
("v2/app/domain/file_organization_executor.py","执行状态、逐项副作用、未知结果、进程锁存与取消编排","SEC-05, SEC-06, SEC-07, SEC-08, SEC-10, SEC-11, SEC-12, SEC-14","test_unknown_operation_result_is_not_downgraded_to_no_effect; test_safety_latch_is_monotonic_without_reset_api; test_process_subprocess_latch_survives_executor_reconstruction","无正式批准节点；显式pin消费0","候选覆盖未知结果和锁存合同；未执行本机副作用协议","建议contract01；native FR-02..11待独立范围","仅对象double/合成SQLite；无文件move/copy/delete","真实句柄及故障边界只能在获准标准Windows环境验证"),
("v2/app/domain/file_organization_permissions.py","整理技能、源/目标授权、递归范围版本及撤权","SEC-01, SEC-02, SEC-09, SEC-14","test_source_and_destination_grants_are_independent; test_search_authority_does_not_create_organize_grant; test_permission_changes_require_confirmation_and_valid_proof; test_recursive_scope_is_grant_scoped_and_revisioned; test_revoke_commits_invalidation_before_listener; test_revoke_of_running_plan_requests_cancel_and_notifies","无正式批准节点；显式pin消费0","合成数据库合同节点通过；非两进程真实并发，不证明线性化","建议contract01；真实并发撤权独立native node待审","只用合成VerifiedDirectory单元令牌；从不交给原生文件系统","跨进程/线程同步探针及原生边界需独立准入"),
("v2/app/domain/file_organization_plan.py","计划预检、路径组件、容量、身份摘要、授权快照与TTL","SEC-03, SEC-09, SEC-10","test_identity_mapping_preserves_full_128_bit_file_id; test_relative_components_reject_traversal_and_separators; test_persisted_time_requires_explicit_timezone; test_plan_digest_binds_grant_identity_revision_scope_and_ttl; test_recovery_gate_prevents_ticket_preparation","无正式批准节点；显式pin消费0","便携身份格式/计划绑定候选节点通过；真实Windows FILE_ID_INFO链未测","建议contract01，NTFS身份node另行审查","仅合成身份/相对组件与SQLite，无真实源/目标根打开","Windows ID/reparse点场景需原生验收"),
("v2/app/domain/file_organization_store.py","隔离侧车、WAL/FULL/外键、事务、状态约束与profile未决门","SEC-11, SEC-13, SEC-14","test_store_enforces_wal_full_sync_and_foreign_keys; test_transaction_exception_rolls_back_database_facts; test_schema_rejects_invalid_state_phase_and_side_effect; test_os_exit_rolls_back_uncommitted_sidecar_transaction; test_profile_recovery_gate_blocks_every_unresolved_state","无正式批准节点；显式pin消费0","合成SQLite合同与实际子进程os._exit探针通过；非文件副作用崩溃恢复","建议contract01；数据库迁移/损坏恢复需补齐获准节点","数据库只在本包owned synthetic-root创建","Qt无关；跨进程边界已在合成SQLite测试"),
("v2/app/domain/file_organization_windows.py","可信目录句柄、稳定身份、组件拒绝、重解析点与原生文件原语","SEC-03, SEC-04, SEC-05, SEC-06, SEC-07, SEC-08, SEC-12","test_identity_mapping_preserves_full_128_bit_file_id; test_relative_components_reject_traversal_and_separators; test_safety_latch_is_monotonic_without_reset_api; _NoNativeFilesystem double拒绝所有open/verify调用","无正式批准节点；显式pin消费0","只测便携格式/拒绝/锁存；原生API未调用，不能支持Windows安全PASS","建议contract01；独立native01需后续定义和准入","无原生目录/文件句柄，无junction/symlink、移动、复制、发布","标准非提权Windows、NTFS及适用句柄能力实测"),
]
writecsv(root/"module_coverage_matrix.csv",["product_module","responsibility","v2_1_contracts","candidate_nodes","formal_approved_coverage","candidate_evidence_and_gap","proposed_scope","safety_boundary","required_environment"],[dict(zip(["product_module","responsibility","v2_1_contracts","candidate_nodes","formal_approved_coverage","candidate_evidence_and_gap","proposed_scope","safety_boundary","required_environment"],r)) for r in modules])
contracts=json.loads((root/"candidate/contracts/security_contracts_14.json").read_text(encoding="utf-8"))["contracts"]
rows=[]
for c in contracts:
    portable=c["portable_nodes"]
    native=c["native_nodes"]
    if not portable: status="NATIVE-REQUIRED / NOT-RUN"
    elif c["status"]=="native_required_env_blocked": status="PARTIAL CANDIDATE; NATIVE-REQUIRED / ENV-BLOCKED"
    else: status="PORTABLE CANDIDATE TESTED; CONTRACT OVERALL PARTIAL"
    rows.append({"contract_id":c["id"],"requirement":c["requirement"],"candidate_portable_nodes":"; ".join(portable) or "none","native_required_nodes":"; ".join(native),"candidate_status":status,"formal_approved_nodes":"0 for these six modules","evidence_boundary":"Candidate unit/subprocess evidence only; no native file-operation proof"})
writecsv(root/"security_contract_coverage.csv",list(rows[0]),rows)
faults=json.loads((root/"candidate/contracts/fault_recovery_11.json").read_text(encoding="utf-8"))["cases"]
rows=[]
for f in faults:
    cand=f["candidate_nodes"]
    native_required=(f["evidence_kind"]!="real subprocess termination; synthetic SQLite only" and "SQLite injection and/or real subprocess, clearly separated" not in f["evidence_kind"])
    if f["id"]=="FR-01": status="CANDIDATE PASS: actual child os._exit on synthetic SQLite; no file effect"
    elif f["id"]=="FR-08": status="PARTIAL CANDIDATE: subprocess sidecar state only; terminal failure injection not complete"
    elif cand and all(x.startswith("NATIVE_") for x in cand): status="NOT-RUN: native candidate node specification only"
    else: status="PARTIAL / NOT-RUN: candidate contract only; actual fault boundary not demonstrated"
    rows.append({"fault_id":f["id"],"boundary":f["boundary"],"injection":f["injection"],"required_observation":f["required_observation"],"evidence_kind":f["evidence_kind"],"candidate_node_ids":"; ".join(cand),"actual_status":status,"safety_rule":"No auto retry/resume/rollback/cleanup; preserve UNKNOWN"})
writecsv(root/"fault_recovery_coverage.csv",list(rows[0]),rows)
obs=json.loads((root/"candidate/contracts/recovery_observations_8.json").read_text(encoding="utf-8"))["observations"]
rows=[]
for o in obs:
    nodes={
      "RO-01":"No dedicated positive no-effect proof; proposal only",
      "RO-02":"Not tested natively; proposal only",
      "RO-03":"Same-volume identity outcome not run",
      "RO-04":"Temp object observation not run natively",
      "RO-05":"Partial synthetic identity-mismatch guard; native gate remains open",
      "RO-06":"Partial synthetic revoke/refusal guard; no unauthorized-root native open attempted",
      "RO-07":"No explicit native read/handle/sidecar failure panel; proposal only",
      "RO-08":"Candidate UNKNOWN preservation and unresolved gate checks; not full recovery evidence",
    }[o["id"]]
    rows.append({"observation_id":o["id"],"outcome":o["outcome"],"must_prove":o["must_prove"],"writes_allowed":o["writes_allowed"],"automatic_action":o["automatic_action"],"candidate_coverage":nodes,"release_status":"NOT CLOSED; manual review only; no automatic action"})
writecsv(root/"recovery_observations_coverage.csv",list(rows[0]),rows)
run= json.loads((root/"evidence/runs/20261213T070710Z-1d1378f4/run.json").read_text(encoding="utf-8"))
nodes=(root/"evidence/runs/20261213T070710Z-1d1378f4/collected_nodes.txt").read_text(encoding="utf-8").splitlines()
functional=[x for x in nodes if "test_file_organization_contracts_candidate.py::" in x or "test_file_organization_process_recovery_candidate.py::" in x]
harness=[x for x in nodes if x not in functional]
source_paths=["v2/app/domain/file_organization_bridge.py","v2/app/domain/file_organization_executor.py","v2/app/domain/file_organization_permissions.py","v2/app/domain/file_organization_plan.py","v2/app/domain/file_organization_store.py","v2/app/domain/file_organization_windows.py"]
source_hashes={p:sha(repo/Path(*p.split("/"))) for p in source_paths}
candidate_hashes={p.relative_to(root).as_posix():sha(p) for p in sorted((root/"candidate").rglob("*.py"))}
proposal={"proposal_only":True,"formal_approval_status":"NOT_APPROVED","product_identity":run["product_identity"],"current_candidate_nodes":49,"proposed_scopes":[{"name":"file_organization_contract01","purpose":"Portable product-contract and synthetic sidecar recovery candidates","candidate_node_count":len(functional),"current_external_candidate_node_ids":functional,"candidate_file_paths":["candidate/tests/test_file_organization_contracts_candidate.py","candidate/tests/test_file_organization_process_recovery_candidate.py"],"additional_pinned_dependencies":["candidate/tests/conftest.py"],"product_source_dependencies_sha256":source_hashes,"promotion_note":"Node IDs are package-local. If promoted into the product repo, move/review under an approved tests path, recollect and freeze new exact IDs before approval."},{"name":"file_organization_test_harness01","purpose":"Scorer negative tests and traceability matrix integrity checks; distinct from product behavior","candidate_node_count":len(harness),"current_external_candidate_node_ids":harness,"candidate_file_paths":["candidate/tests/test_candidate_scorer_guard.py","candidate/tests/test_candidate_traceability_matrices.py"],"additional_pinned_dependencies":["candidate/tests/conftest.py","candidate/support/scorer.py","candidate/contracts/security_contracts_14.json","candidate/contracts/fault_recovery_11.json","candidate/contracts/recovery_observations_8.json"],"product_source_dependencies_sha256":{},"promotion_note":"A reviewer may prefer keeping this package self-test outside EE01 rather than authorizing it as a product scope."},{"name":"file_organization_native_windows01","purpose":"Native Windows handle and file-operation acceptance","candidate_node_count":None,"candidate_node_ids":[],"status":"NOT BUILT / NOT RUN / NOT APPROVED","required_gate":"Independent review, exact harness and environment approval, standard non-elevated Windows local NTFS; second local NTFS volume for cross-volume cases."}],"source_hashes_sha256":candidate_hashes,"approved_catalog_changed":False,"approved_nodes_changed":False,"runner_changed":False,"official_pins_changed":False}
(root/"candidate/contracts/proposed_formal_scopes.json").write_text(json.dumps(proposal,ensure_ascii=False,indent=2,sort_keys=True)+"\n",encoding="utf-8")
print(json.dumps({"functional_nodes":len(functional),"harness_nodes":len(harness),"source_modules":source_hashes,"candidate_python_hashes":candidate_hashes},ensure_ascii=False,indent=2))
