# 交付物 05｜尚未实现的 V2.1 设计责任清单

与“已实现但有 Bug 的缺陷（交付物 04）”严格区分，下表登记 **V2.1 已批准设计中明确要求、但当前 `cc6a42ac` 尚未实现的原设计责任**：

| 责任编号 | 优先级 | 对应 V2.1 条款与合同 | 归并历史编号 | 精确未实现内容 |
|---|---|---|---|---|
| **`CA01-GAP-01`** | **P1（阻断）** | V2.1 §7.1–7.3；合同 #13, #14 | **`FC01-DEF-01` + `FC01-DEF-02` + `OBS-ORG-RECOVERY-CONTRACT01`**（同一功能链归并） | ① 完整只读恢复观察器 `inspect_incomplete_readonly()`（零写库、授权失效先拒返回 `access_denied`、授权有效时经句柄核验源/目标/目录/临时文件与跨卷哈希并输出 8 类 `observed_*` / `identity_changed` / `access_denied` / `unreadable` / `ambiguous` 分类与证据）；② Profile 级未决计划执行阻断门禁（存在任一 `running`/`cancel_requested`/`unknown`/`needs_manual` 计划时，`prepare_from_search` / `prepare_final_ticket` / `execute` 一律拒绝启动新整理计划）；③ 显式人工恢复确认接口与 `actor_kind='recovery_reviewer'` 审计记录（零文件动作、零自动重试/回滚/删除）；④ `FileOrganizationBridge` 只读恢复视图与人工确认槽位。 |
| **`CA01-GAP-02`** | **P1（阻断）** | V2.1 §4.1、§4.5；合同 #7, #12 | Google 独立审计新发现 | ① 目标卷剩余空间预检（调用 `kernel32.GetDiskFreeSpaceExW`，要求可用字节数 `>= cross_volume_bytes + max(64 MiB, 5% of planned bytes)`，仅作前置拒绝不充当写入保证）；② 整批 120 秒硬超时上限（执行器记录 `batch_deadline = monotonic() + 120.0`，在每项开始前及跨卷复制每 1 MiB 块之前检查超时并安全停止后续项，不自动拆分批次）。 |
| **`CA01-GAP-03`** | **分阶段门禁** | V2.1 §8、§12 | 既有授权边界（非本次遗漏） | 正式产品 `main.py` 服务装配、`FilesPage.qml` 授权/双确认/恢复界面及正式执行开关（按 EXECUTION01 令文要求刻意未接入，留待安全缺陷清零并通过独立复审后按总控逐文件授权接入）。 |
