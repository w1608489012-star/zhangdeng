# TEST-GOVERNANCE-FIX02 归档勘误

本文件只补正新交付中的记录，不覆盖或改写历史报告、原始日志及旧校验清单。

| 项目 | 历史表述/问题 | 本次准确记录 | 处理方式 |
|---|---|---|---|
| 报告标题 | TEST-GOVERNANCE-FIX01 报告标题缺少 FIX01 标识 | 当前集中交付标识为 `FINAL-BATCH05-FILE-ORGANIZATION-TEST-GOVERNANCE-FIX02`；历史候选仍可追溯为 FIX01 起点 | 新报告标明 FIX02；历史报告原件保留 |
| 测试模块数量 | `TG01_FINAL_REPORT.md` 将 76 个便携节点描述为四个测试模块 | 76 个便携节点分布于 5 个模块：3 个产品合同/恢复模块共 55 节点、2 个测试工程自检模块共 21 节点；另有 1 个原生候选模块、16 节点。全候选共 6 个测试模块 | 以 `candidate/contracts/proposed_formal_scopes.json`、正式路径重新收集清单及本报告为准；旧报告不改写 |
| 旧 SHA256SUMS | 历史 `SHA256SUMS.txt` 容易与本次候选/交付身份混用 | 它只对其原生成时的文件快照有效，不能证明 FIX02 最终提交、Bundle 或 ZIP | 历史文件保留；FIX02 另提供提交后生成的内部 `SHA256SUMS.txt` 与外部 `DELIVERY_SHA256SUMS.txt` |
| FR-10 文本 | 旧 `fault_recovery_coverage.csv` 的 FR-10.injection 描述不精确 | 已改为明确的第二个本地 NTFS 卷、合成 2,800,000 字节源文件、首次 `temp_data_written` 回调触发取消，并明确该节点尚未在合规非 AppContainer 环境运行；批次后续项目不启动的合同仍未覆盖 | CSV 与 `candidate/contracts/fault_recovery_11.json` 同步修正；不覆盖历史交付包 |

## 证据边界

- 六个原生崩溃节点的 `ModuleNotFoundError` 原始运行记录逐字节副本位于 `evidence/historical_review02/EVIDENCE_02_NATIVE_16_UNMODIFIED_RUN.json`，来源、哈希与边界见同目录 `PROVENANCE.md`；原 REVIEW02 归档未改动。
- 其他原有候选失败日志及环境记录保留在 `evidence/`；没有伪装或删除历史失败。
- 最终便携候选结果为 76 节点 PASS；原生候选 16 节点仅收集，未运行。
- 本次没有修改产品源码、官方安全插件、正式 catalog、approved nodes 或 Pin。
- 新校验清单按 FIX02 最终内容生成；不能用于替代此前任何历史哈希。
