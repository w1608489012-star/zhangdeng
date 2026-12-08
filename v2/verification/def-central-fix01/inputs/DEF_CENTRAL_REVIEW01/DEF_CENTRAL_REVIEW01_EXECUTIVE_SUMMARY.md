# FINAL-BATCH05-PHASE02-DEF-CENTRAL-REVIEW01 执行摘要

- **执行方**：Google Antigravity（集中独立只读审查 + 隔离专项验证）
- **审查日期**：2026-12-07（UTC+8）
- **精确受审候选**：Branch `v2-final-batch05-layout-redesign-implement01` / Product Commit `6cffd037a26361293babe69db6530e4969c3015f` / Evidence HEAD `1bab50fd90efa363e60cf8144b639e768f0d676d` / App Tree `a327906ca06ff0e899db0aeeddd1e961ce31820e`
- **总体建议裁决**：**`HOLD / CONDITIONAL REMEDIATION REQUIRED`（建议继续维持 `INTEGRATION BLOCK / NOT RELEASE READY`，先收口 2 项 P1 真实产品缺陷与 2 项 P2 产品残余，再由总控统筹关闭与原生验收）**

> [!IMPORTANT]
> 本报告为独立审查建议，不自行关闭任何 DEF 编号、不调整 44 项业务完整性成熟度评级、不解锁 `FILE-CORE03`、不修改产品源码或正式测试/Pin。最终关闭权与发布准入权完全归属总控。

## 一、核心结论一览

1. **候选身份、交付包与安装包构建一致性（PASS）**：Git 祖先链（`4ee3dee9` → `6cffd037` → `1bab50fd`，14 笔提交）、`FINAL_BATCH05_PHASE02_DEF14.zip`（SHA-256 `dc54e52d...`，37/37 + 31/31 内部校验）、Git Bundle（`git bundle verify` 通过）与洁净工作树 100% 核验通过；`ZhangdengV2-Setup.zip`（SHA-256 `20701e3f...`，4,106 条目，`payload/src` 零 `.pyc`）内 13/13 抽检源码/QML/PS1/V1 文件与 `6cffd037` 逐字节一致（仅证明包完整性，**不等同于安装/启动/卸载/SmartScreen UAT**）。
2. **DEF-01～07 防回归（PASS / 建议维持已关闭）**：`4ee3dee9..6cffd037` 区间零 V1 `src/` 修改、零正式测试/Pin/runner/安全插件修改、零数据库 schema 修改，7 项已关闭合同未检出回归。
3. **DEF-08 安全边界（维持 `PARTIAL / NOT CLOSED`）**：`6cffd037` 实测句柄安全搜索跳过真实 NTFS Junction（`hits=["doc_a.txt"]`、`skipped_links=1`、`secret_leaked=false`）且越权/撤权后 `start_search` 阻断；`NATIVE01`、`REVIEW-FIX01`、`REVIEW-FIX01-GO` 三份历史官方 ZIP 摘要全匹配。真实文件/目录符号链接仍 `ENV-BLOCKED`，旧版 Windows / 非 NTFS 卷仍 `UNVERIFIED/ENV-BLOCKED`，纯 GUI 多选与生成预览仍 `UNVERIFIED`，`FILE-CORE03` 维持 `LOCKED`。
4. **DEF-09～14 真实正式模式实测检出 2 项 P1 + 2 项 P2 实质产品缺陷（含 1 项继承 P1 安全/合同缺陷）与 2 项验收证据失真**：
   - **`DCR01-DEF09-01`（P1 产品缺陷 / DEF-09）**：`AllFeaturesPage.qml:405` 读取 `preferences.shortcutStatusCode`，但 `SettingsPreferenceService`（`v2/app/domain/settings_preferences.py:313-373`）**根本未暴露该 Qt 属性**，导致 `#43 settings-shortcut-editor` 在真实正式、演示、隔离会话中**永久卡死为“状态待核验”（`unknown`）**（DEF-09 合成探针自行伪造了该属性而漏检）。
   - **`DCR01-DEF14-01`（P1 继承安全/合同缺陷 + DEF-14 证据失真 / `FUNC-41` & DEF-14）**：`ProfileMigrationService._migrate_and_verify_main()`（`v2/app/domain/data_migration.py:420-625`）通过 `src.backup()` 复制 V1 库后**从未清除或禁用 V1 `file_directory_grants` / `file_directories` / `permission_grants`**。隔离实测在合成 V1 库预置 2 条 `enabled=1` 目录授权后，迁移后的 V2 `workspace.sqlite3` 仍原样携带 `file_directory_grants (enabled=1) = 2`！直接违背 `DEF14_SOURCE_CONTRACT.md:24`“迁移不携带授权”与 `DEF14_REPORT.md:45`“权限 grant 0 行/目录授权 0 行”（原探针因合成 V1 夹具本身 0 授权而产生假阴性）。
   - **`DCR01-DEF09-02`（P2 产品缺陷 / DEF-09）**：正式冷启动时 `App.qml:151` 将设备历史页置为非激活，`shell.deviceHistoryDataFresh` 为 `false`，而 `AllFeaturesPage.qml:248` 将 `!fresh` 判为 `unknown`，导致健康冷启动下 `device-trends`、`health-question-confirmation`、`health-records` 3 项入口误报“状态待核验”。
   - **`DCR01-DEF10-01`（P2 产品残余 / DEF-10）**：DEF-10 未修改 `WorkflowCenterPage.qml`；在真实正式模式（`crossModuleEnabled=true`、`manualRunEnabled=true`）下调用 `selectSection("preview")` 仍打开占位视图并显示自相矛盾的提示“审批与执行未开放。保存仅生成停用、未经授权的工作流配置；不能启动或运行步骤。”；另 `WorkflowCenterPage.qml:548,556,564,656,663` 在正式模式加载时产生 5 条 `Unable to assign [undefined] to bool` QML 运行时警告（既有）。
   - **`DCR01-DEF09-EV01`（P2 验收证据缺陷 / DEF-09）**：精确查明“服务失败剖面可用数从 8 升至 12”系 `run_status_probe.py:94-100` 在“正常名义剖面”主动注入了更多故障（`favoritesStore=corrupt`、`shortcutStatusCode=corrupt`、`automationRules.unresolved=True`、`scenarioInsight.lastError="read failed"`），反而在“服务失败剖面”将其清零，净差 `+2 +2 -1 +1 = +4`（`8 → 12`）。
   - 另发现 2 项 P3 边界体验项：`DCR01-DEF14-02`（`ZDDateTimeFilterField.qml:620-625` `clearValue()` 未重置 `timeText`，空值下非法时间残留）与 `DCR01-DEF13-01`（`SettingsPage.qml:163-180` 对 `deviceCore04.state==="blocked"` 回落为正常蓝色“已接入”）。
5. **DEF-11 / DEF-12 / DEF-13 核心修复实测通过**：DEF-11 CLI 窗口参数与模式隔离（含冲突拒绝）、DEF-12 四项整改（跨模块步骤摘要、过滤 `route` 收藏、`scenario-insight` 置于 `automation` 之前的关闭门、中文条件摘要）及 DEF-13 四次元口袋跳 `device`、首页双摘要区分与冷启刷新、`#22` 四态矩阵均在真实运行环境下验证通过。
6. **累计 Pin 与测试合同复算（100% 一致）**：`29 approved scopes / 380 nodes` 中 **`25 scopes / 328 nodes / 53 唯一源码文件 / 211 条失配 Pin`**（较 `4ee3dee9` 的 `51 文件 / 207 条` 净增 `+2 文件 / +4 条`，全部来自 DEF-09 `favorites.py` ×2 与 DEF-12 `workspace_associations.py` ×2）；`5 static_only / 1,002 nodes` 保持锁定；`11` 条 `@v09` 与 `test_v03b.py` `6` 处调用及 4 项完整性锚点全部核验无漂移。

## 二、8 项集中审查交付物导航

| 交付物 | 文件 | 核心内容 |
|---|---|---|
| 交付物 1 | `DELIVERABLE_1_OVERALL_CONCLUSION_AND_EXACT_IDENTITY.md` | 总体建议裁决、精确候选身份、14 笔提交链、交付 ZIP 与 Bundle 核验 |
| 交付物 2 | `DELIVERABLE_2_DEF01_TO_DEF14_REVIEW_MATRIX.md` | DEF-01～14 逐项独立审查矩阵与关闭建议 |
| 交付物 3 | `DELIVERABLE_3_CONSOLIDATED_REMEDIATION_LIST.md` | 汇总问题整改清单（严格区分产品缺陷 / 证据缺陷 / 环境阻断 / 未验证 / 非阻断优化） |
| 交付物 4 | `DELIVERABLE_4_CROSS_MODULE_IMPACT_AND_REGRESSION.md` | 跨模块影响与负向隔离实测结果（7 大跨模块检查域） |
| 交付物 5 | `DELIVERABLE_5_DEF08_RESIDUAL_SECURITY_AND_ENV_BLOCKERS.md` | DEF-08 剩余安全责任、`NATIVE01`/`REVIEW-FIX01` 复核、`FILE-CORE03` 与环境阻断 |
| 交付物 6 | `DELIVERABLE_6_CUMULATIVE_PIN_AND_TEST_CONTRACT_CONFLICTS.md` | 累计 Pin 只读复算、5 类测试合同冲突分类与集中治理方案 |
| 交付物 7 | `DELIVERABLE_7_WINDOWS_NATIVE_ACCEPTANCE_BACKLOG.md` | Windows 原生验收 / Grok Bot 待办清单 |
| 交付物 8 | `DELIVERABLE_8_RAW_PROBES_LOGS_AND_SHA256SUMS.md` | 脱敏原始探针日志索引与 `SHA256SUMS.txt` 清单说明 |
