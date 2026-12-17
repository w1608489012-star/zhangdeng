# 交付物 09｜下一轮 Codex 一次性集中整改施工范围及验收标准（建议稿）

为避免碎片化返工，建议总控向 Codex 签发 **单轮集中安全整改令（`EXECUTION01-CENTRAL-FIX01`）**，在不开放正式 UI 开关、不改 `main.py`/`FilesPage.qml`/冻结 V1/正式测试/Pin 的前提下，一次性清零本轮审计发现的全部 **4 项产品缺陷 + 2 项未实现设计责任**：

## 一、精确允许修改文件范围（严格限定在已有 6 个 V2 模块内）

1. `v2/app/domain/file_organization_executor.py`
2. `v2/app/domain/file_organization_windows.py`
3. `v2/app/domain/file_organization_plan.py`
4. `v2/app/domain/file_organization_store.py`
5. `v2/app/domain/file_organization_permissions.py`
6. `v2/app/domain/file_organization_bridge.py`

> **严禁修改**：冻结 V1 `src/`、V1 schema v12、`main.py`、`FilesPage.qml`、`FeatureCatalog.js`、正式测试、Pin、`test_runner.py`、安全插件与 approved nodes。

## 二、一次性整改任务清单与逐项硬验收标准

| 序号 | 整改责任 | 必须落实的具体实现 | 强制验收通过标准（缺一不可） |
|---|---|---|---|
| **1** | **`CA01-GAP-01`（恢复协议完整闭环）** | ① 在 `executor.py` 实现严格只读的 `inspect_incomplete_readonly()`（零写库、零文件修改），对每个未决计划（`running`/`cancel_requested`/`unknown`/`needs_manual`）逐项核查授权（失效返 `access_denied` 且 0 句柄打开），有效时经句柄核验源/目标/新建目录/临时文件身份与跨卷哈希并输出准确 8 类观察值与证据；② 在 `prepare_from_search()`、`prepare_final_ticket()`、`execute()` 增加 Profile 级阻断门禁（存在任一未决计划即拒绝新规划/执行）；③ 新增 `confirm_recovery_review(plan_id, decision, *, user_confirmed=True)` 写入 `actor_kind='recovery_reviewer'` 审计并收敛计划状态（0 文件修改、0 自动重试/回滚/删除）；④ 在 `bridge.py` 暴露只读恢复视图与人工确认槽位。 | 构造 `running`+已移动、`unknown`、跨卷残留 temp、授权撤销、目标身份漂移 5 类场景：① 扫描前后 DB `total_changes==0` 且文件树 0 变更；② 精准输出对应 `observed_*`/`access_denied`/`identity_changed`；③ 重启新执行器在未人工确认前 100% 阻断同一 profile 新计划；④ 仅显式 `confirm_recovery_review` 写入 `recovery_reviewer` 审计且 0 文件动作后解除阻断。 |
| **2** | **`CA01-DEF-01`（进程级统一锁存）** | `FileOrganizationExecutor._latch()` 同步触发进程级不可清除锁存（覆盖 `UNKNOWN` 终态、`StoreOutcomeUnknown`、阶段/进度落库失败与中断），禁止同进程新建执行器实例绕过；`bridge.prepareClose()` 感知并明确披露锁存态。 | 同进程触发 `_latch()` 后，原实例与新建 `FileOrganizationExecutor` 实例均 `enabled==False` 且拒绝 `execute()` 直至进程退出；重启新进程仍受 Profile 级未决计划门禁约束。 |
| **3** | **`CA01-DEF-02`（`source_root_id` 递归祖先核验）** | `_run_item()` 对所有项目（尤其 `len(source_parts) > 1`）先通过 `open_directory(source_path, source_root_id)` 核验授权源根句柄链身份，再由该已验证根链逐组件向下打开 `source_parent` 并核验 `source_parent_id`。 | 构造递归子目录移动测试：替换授权源根目录（同名不同 `FileId`）而保留子目录结构，执行前 100% 拒绝且 0 文件移动。 |
| **4** | **`CA01-GAP-02`（空间预检与 120s 硬超时）** | ① 在 `windows.py` 封装 `volume_free_bytes()`（调用 `GetDiskFreeSpaceExW`），在 `plan.py` 规划与 `preflight_plan()` 中对跨卷计划强制校验 `free_bytes >= cross_volume_bytes + max(64 MiB, int(cross_volume_bytes * 0.05))`；② 在 `executor.py` 与 `windows.py` 接入 `batch_deadline = monotonic() + 120.0`，每项启动前及跨卷复制每 1 MiB 块前检查超时并安全停止后续项。 | 注入/构造空间不足返拒且 0 写入；注入超 120s 截止时间后在下一块/下一项立即中止、未开始项置 `not_attempted` 且不自动拆分批次。 |
| **5** | **`CA01-DEF-03`（解除跨 I/O SQL 写锁 + 撤权回调）** | ① 拆分 `_chunk_guard()`：每次 I/O 前以短 `BEGIN IMMEDIATE` 事务完成授权/版本核验并提交释放锁，文件 I/O 期间**不持有任何 SQLite 事务**，I/O 完成后以独立短事务落账进度与审计（并消除块内重开第二连接重复验摘要的冗余）；② 在 `FileOrganizationExecutor` 增加 `notify_authorization_changed(plan_ids)` 置位活动 `cancel_event`，与 `FileOrganizationPermissions(change_callback=...)` 完整接线。 | 复演本轮 `proof3`（1.2s 慢 I/O + 并发线程 `revoke_grant()`）：`revoke_grant()` 必须在 `< 0.1s` 内提交成功（不等待 1.2s I/O），并立即触发 `cancel_event` 阻止下一块/下一项，0 `SQLITE_BUSY`。 |
| **6** | **`CA01-DEF-04`（4 处 P3 纵深收口）** | ① `executor.py:692` 移出 `"temp_cleanup_requested"`，仅允许 `{"none", "temp_cleanup_confirmed"}` 保持 `failed_no_effect`；② `store.py:492` 对 `log_frames < 0 or checkpointed_frames < 0` 抛 `StoreOutcomeUnknown`；③ `store.py:396` 启动校验升级为完整 `PRAGMA integrity_check`；④ `bridge.py:224-230` 完善锁存态关窗提示。 | 4 项单测/探针全覆盖通过，且不引入既有 9 项阶段 PASS 合同回归。 |

## 三、整改后的放行节奏（严格分门禁）

1. Codex 完成上述 6 项整改，在标准非 AppContainer Windows 11 进程提交全量隔离实测（或提交源码由 Google/Grok 在非沙箱真机验证）；
2. **Google Antigravity 独立复审 PASS**（验证 6 项清零 + 14/14 源码合同无阻断）；
3. 总控另行批复 **正式测试范围建设（补齐 `OBS-ORG-TEST-COVERAGE01`）** 与 **产品装配施工令（交付物 06）**；
4. **Grok Bot Windows 11 原生人工验收 PASS** + **产品负责人书面签认跨卷“复制并保留来源”语义** → 总控最后单独签发正式产品执行能力开放令。
