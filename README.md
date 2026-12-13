# TG01 文件整理执行层测试治理候选包

**状态：测试候选及隔离自测已完成，待独立审查；未获正式测试准入。**

本包不改变产品代码、正式测试范围、批准节点、Pin、runner、安全插件或数据库结构；不接入正式应用执行入口，也不开放文件整理执行能力。产品仍为 `INTEGRATION BLOCK / NOT RELEASE READY`，`FUNC-15 PARTIAL`。

## 核心结果

- 便携候选：**76/76 PASS**，最终运行 `20261213T092933Z-630a3ff6`。
- 其中产品合同与隔离恢复候选55个，评分器/追溯表自检21个。
- Windows 原生用例：收集到16个精确节点，**COLLECTED_NOT_RUN**。启用前环境门结果为 **ENV-BLOCKED**：当前进程是 AppContainer；未创建原生测试目录，未启动文件操作。
- 正式批准范围、EE01、static_only：均未运行。正式 Pins 与批准清单未改。

## 交付索引

- [总报告](TG01_FINAL_REPORT.md)
- [六模块覆盖缺口矩阵](module_coverage_matrix.csv)
- [14项安全合同矩阵](security_contract_coverage.csv)
- [11项故障与恢复矩阵](fault_recovery_coverage.csv)
- [8项恢复观察矩阵](recovery_observations_coverage.csv)
- [新增正式范围提案及精确节点](candidate/contracts/proposed_formal_scopes.json)
- [Windows 原生执行 SOP](windows_native_execution_sop.md)
- [后续 Pin 治理计划](pin_governance_plan.md)
- [安全插件子进程白名单申请草案](candidate/contracts/security_plugin_helper_whitelist_proposal.json)
- [本轮规范化 Pin 只读差集](evidence/pin-ledger-readonly-final.json)
- [最终候选源哈希复算](evidence/final_source_hash_verification.json)
- [最终便携运行原始证据](evidence/runs/20261213T092933Z-630a3ff6/)
- [原生收集证据](evidence/native_collection/20261213T092444Z-7edb94e4/)
- [原生环境门禁证据](evidence/native_preflight/20261213T092446Z-d72fa2be.json)

所有候选节点均未纳入 EE01；外部包中的节点 ID 不能直接移入产品仓库复用。完整身份、限制、历史失败记录及待办见总报告。
