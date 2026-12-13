# TG01 文件整理执行层测试治理候选包

状态：候选实现及隔离自测已完成，待独立审查；不属于正式批准测试，也未开放产品执行能力。

- 总报告：`TG01_FINAL_REPORT.md`
- 六模块测试覆盖缺口：`module_coverage_matrix.csv`
- 14项安全合同：`security_contract_coverage.csv`
- 11项故障与恢复：`fault_recovery_coverage.csv`
- 8项恢复观察：`recovery_observations_coverage.csv`
- 新范围提案及精确候选节点：`candidate/contracts/proposed_formal_scopes.json`
- Windows原生SOP：`windows_native_execution_sop.md`
- Pin后续治理计划：`pin_governance_plan.md`
- 只读Pin差集：`evidence/pin-ledger-readonly.json`
- 最新自测原始记录：`evidence/runs/20261213T070710Z-1d1378f4/`

候选自测结果为49/49通过；其中仅32个合同/恢复候选节点、17个测试工程自检节点。真实Windows文件操作未执行。完整限制、失败历史、身份及结果边界见总报告。