# 交付物 03｜恢复协议缺口专项结论（`FC01-DEF-01` / `FC01-DEF-02` / `OBS-ORG-RECOVERY-CONTRACT01` 归并）

对照 V2.1 §7.1、§7.2、§7.3 全部 10 项强制核查点，对 `executor.py`、`store.py`、`permissions.py`、`windows.py`、`plan.py`、`bridge.py` 逐项审计结论如下：

## 一、V2.1 §7.1–7.3 恢复协议 10 项核查矩阵

| # | 令文第三节核查要点 | 当前源码实现事实 | 结论 |
|---|---|---|---|
| 1 | 八类恢复观察结果是否真实实现（`observed_no_effect` / `observed_source_and_target` / `observed_target_only` / `observed_temp_only` / `identity_changed` / `access_denied` / `unreadable` / `ambiguous`） | `executor.py:201-210` (`incomplete_readonly`) 仅查 `organize_plans` 4 列并返回固定字典；全 6 模块内 **0/8 项恢复观察结果真实实现**（`identity_changed` 仅作为规划失配原因词出现于 `plan.py:503`，非恢复观察）。 | **未实现（P1）** |
| 2 | 启动时 sidecar 完整性检查 | `store.py:393-402` 启动执行 `_schema_signature` 对比 + `PRAGMA quick_check(1)` + `PRAGMA foreign_key_check`，但未按 V2.1 §7.2 第 533 行执行完整 `PRAGMA integrity_check`（仅在 `checkpoint_and_close` 执行），且启动不会自动触发恢复扫描。 | **部分实现（P3）** |
| 3 | 授权失效后的禁止访问 | 因 `incomplete_readonly()` 根本不访问文件系统，尚未实现“恢复检查器在校验前必须先核查当前有效 grant、失效时返回 `access_denied`/‘无法核实’且禁止临时重授权”的逻辑。 | **未实现（P1）** |
| 4 | 文件及目录稳定身份核验 | `incomplete_readonly()` 未读取 `organize_plan_items` 的 128 位源/目标/父目录/新建目录/临时文件身份列，未做句柄只读核对。 | **未实现（P1）** |
| 5 | 实际文件副作用识别 | 恢复路径未检查 `side_effect_code`、`temp_leaf_name`、`created_directory_identity_json` 与磁盘源/目标/临时对象存在性及跨卷 SHA-256。 | **未实现（P1）** |
| 6 | SQLite 提交结果不确定时的安全状态 | `store.py:465-470` 在 `COMMIT` 异常时置 `self._fault` 并抛 `StoreOutcomeUnknown`，当前 `store` 实例立即闭锁；但若重启新进程打开库时原计划停留在 `running`（无 `StoreOutcomeUnknown` 记忆），缺少只读恢复核查与 profile 级执行阻断。 | **部分实现（P1 缺重启阻断）** |
| 7 | `UNKNOWN` 及 `needs_manual` 的真实表达 | `bridge.py:30-31, 42-43` 已定义文案映射，但 `FileOrganizationBridge` 未暴露任何恢复列表/观察详情/人工核验只读视图接口。 | **未接入（P2）** |
| 8 | 未完成计划对当前 profile 整理能力的阻断 | **关键实证缺口（`proof1`）**：`prepare_from_search()`、`prepare_final_ticket()`、`execute()` **均未查询是否存在未决 `running`/`cancel_requested`/`unknown`/`needs_manual` 计划**！`proof1` 证实：库中存在 `state='unknown'` 计划时，新 `FileOrganizationExecutor` 仍直接将 `file_b.txt` 规划并移动成功（`new_plan_receipt_state="succeeded"`, `file_b_actually_moved=True`），直接违反 V2.1 §7.2 第 535 行！ | **严重缺失（P1）** |
| 9 | 人工确认及 `recovery_reviewer` 审计事件 | `store.py:156` DDL 允许 `actor_kind='recovery_reviewer'`，但全 6 个 Python 模块中**零代码写入 `recovery_reviewer` 审计或提供人工恢复确认方法**。 | **未实现（P1）** |
| 10 | 禁止自动重试、续跑、删除、回滚或补偿 | 现有 `incomplete_readonly()` 确实做到 0 写库、0 文件修改、0 自动续跑（符合只读底线）。 | **PASS（底线守住）** |

---

## 二、关于 `FC01-DEF-01`、`FC01-DEF-02` 与 `OBS-ORG-RECOVERY-CONTRACT01` 的归并裁决

1. **三者属于同一功能链，正式归并为唯一整改责任 `CA01-GAP-01`（避免重复立项）**：
   - `FC01-DEF-01` 指向 §7.2 八类只读恢复观察器与 `recovery_reviewer` 缺失；
   - `FC01-DEF-02` 指向文件已移动但账本仍停在 `running` 时重启恢复未将其纳入明确不确定/阻断态；
   - `OBS-ORG-RECOVERY-CONTRACT01` 是该设计责任的观察总项。
2. **严正纠正整改方向（防错改）**：
   - **绝不允许**通过让启动扫描直接 `UPDATE organize_plans SET state='unknown' WHERE state='running'` 来“应付” `FC01-DEF-02`！这直接违背 V2.1 §7.2 第 533 行（*"恢复扫描本身不得写计划、清理文件、提交任务或自动更改实际文件"*）。
   - **唯一符合 V2.1 的正确闭环方案**：
     1. 启动只读扫描 `inspect_incomplete_readonly()` 保持 **100% 零写库、零文件改动**：逐项读取 `running`/`cancel_requested`/`unknown`/`needs_manual` 计划及其 `organize_plan_items`，先核查当前 profile 对源/目标目录是否仍有有效授权（无授权直接记 `access_denied`、绝不打开目录），有授权时通过 `WindowsFileSystem` 句柄只读核对源/目标/新建目录/临时文件身份与跨卷哈希，输出精确八类观察结果之一（如 `running` + 源缺失 + 目标同 ID → `observed_target_only`，状态判定为需人工核验 `needs_manual_review_required=True`）；
     2. **Profile 级执行阻断门禁**：在 `planner.prepare_final_ticket()` 与 `executor.execute()`（及 `planner.prepare_from_search()`）入口强制查询当前 profile 是否存在任一 `state IN ('running','cancel_requested','unknown','needs_manual')` 计划——只要存在即直接拒绝新执行并引导只读恢复核验（无论重启多少次，绝不绕过！）；
     3. **显式人工确认接口 `confirm_recovery_review(plan_id, decision, *, user_confirmed=True)`**：仅在用户明确人工核验后，在一个短事务中追加 `actor_kind='recovery_reviewer'` 审计并将计划状态收敛为经审计的终态（或保持 `needs_manual`），全程零文件动作、零自动重试/回滚/删除。
