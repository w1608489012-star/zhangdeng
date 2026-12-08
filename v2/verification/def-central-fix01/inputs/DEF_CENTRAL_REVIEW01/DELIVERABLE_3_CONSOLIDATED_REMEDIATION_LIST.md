# 交付物 3：汇总问题整改清单（严格分桶）

本清单严格区分五类性质：**A. 真实产品缺陷**、**B. 验收证据缺陷**、**C. 环境阻断项**、**D. 尚未验证项**、**E. 非阻断优化项**。所有条目均给出归属责任、精确源码/文件位置、实测证据、影响、严重度与最小修复建议。

## A. 真实产品缺陷（须由总控派单整改）

| 问题 ID | 归属 | 严重度 | 源码位置 | 实测证据与现象 | 业务/安全影响 | 最小修复建议 |
|---|---|---|---|---|---|---|
| **DCR01-DEF09-01** | DEF-09 | **P1（高）** | `v2/app/qml/pages/AllFeaturesPage.qml:405`；`v2/app/domain/settings_preferences.py:313-373` | `04_probe_a` 正式/演示/隔离会话实测：`preferences` 元对象缺失 `shortcutStatusCode` 属性（`exists=false`）；`#43 settings-shortcut-editor` 在全部真实会话下恒定返回 `unknown`（“状态待核验”）。 | 正式模式下健康可用的快捷键编辑入口被永久误报为不可核验状态，与 DEF-09“按真实服务事实展示状态”核心目标直接违背。 | 在 `SettingsPreferenceService` 新增只读 `@Property(str, notify=shortcutsChanged) def shortcutStatusCode(self) -> str: return self._shortcut_status_code`，并在真实 `main.py` 正式会话中回归验证 `#43` 返回 `available`。 |
| **DCR01-DEF14-01** | FUNC-41（既有） / DEF-14 迁移链路 | **P1（高·安全/合同）** | `v2/app/domain/data_migration.py:420-625`；`v2/tools/migrate_profile_gui.py` | `06_probe_c` 与 `07_probe_d` 实测：在合成 V1 `super-brain.sqlite3` 预置 1 个目录及 2 条激活态授权（`file.search/filesystem.search`、`filesystem.open_directory`）后执行真实 `ProfileMigrationService.confirm()`，迁移生成的 V2 `workspace.sqlite3` 仍保留 `file_directories (enabled=1)=1` 且 **`file_directory_grants (enabled=1)=2`**。 | 直接违背 `FUNC-41`、`DEF14_SOURCE_CONTRACT.md:24`“迁移不携带授权”安全承诺；若旧版 V1 库含有启用态目录/应用/通用权限（甚至历史 `file.rename` 行），将被原样带入 V2 主库。 | 在 `ProfileMigrationService._migrate_and_verify_main()` 暂存库事务中显式将 `file_directory_grants`、`permission_grants`、`file_directories`、`application_targets`、`automation_rules`、`workflows` 的 `enabled` 置 0 并清空 `authorized_version`（保留只读历史与配置结构），并在合成含激活授权的 V1 夹具上验证迁移后全表激活授权数为 0。 |
| **DCR01-DEF09-02** | DEF-09 | **P2（中）** | `v2/app/qml/pages/AllFeaturesPage.qml:241-251`；`v2/app/qml/App.qml:151` | `04_probe_a` 真实正式冷启实测：`shell.deviceHistoryEnabled=true`、`deviceHistoryLoading=false`、`deviceHistoryDataFresh=false`，导致 `device-trends`、`health-question-confirmation`、`health-records` 3 项入口冷启误报 `unknown`（“状态待核验”）。 | 正常产品首次启动打开全部工具页时，3 个健康的设备历史入口全部显示异常告警态“状态待核验”，误导用户认为服务损坏。 | 区分“服务已接入但尚未浏览设备页（惰性未加载，应为 `conditional/partial` 或 `ready`）”与“加载出错/状态未知（应检查明确的错误码或 `unresolved` 标志）”，避免把 `App.qml:151` 正常的惰性暂停当作 `unknown`。 |
| **DCR01-DEF10-01** | DEF-10 | **P2（中）** | `v2/app/qml/pages/WorkflowCenterPage.qml:119-124,1139-1154`；`v2/app/qml/pages/AutomationPage.qml:953-968` | `04_probe_a` 真实正式模式实测：`WorkflowCenterPage.selectSection("preview")` 返回 `true`，并展示 `workflowApprovalUnavailable` 文案“审批与执行未开放。保存仅生成停用、未经授权的工作流配置；不能启动或运行步骤。”，与正式模式 `crossModuleEnabled=true`、`manualRunEnabled=true` 矛盾。 | 任何经由历史路由或内部调用进入 `workflow-center/preview` 的路径仍落入误导性死占位页；`AutomationPage` 亦残留死 `plan` 块。 | 在 `WorkflowCenterPage.qml:selectSection()` 将 `"preview"` 规范映射至 `"workflows"`（与 `AutomationPage.qml:61-62` 对称）或在 `crossModuleEnabled` 成立时不再显示“审批与执行未开放”误导提示（注意与 `test_gui_closure04.py` 合同治理统筹）。 |
| **DCR01-DEF14-02** | DEF-14 | **P3（低）** | `v2/app/qml/components/ZDDateTimeFilterField.qml:620-625` | `05_probe_b` 实测：`value` 为空字符串时若 `timeText` 曾被改为非法值（如 `"99:99"`），调用 `clearValue()` 因 `value` 未变化不会触发 `onValueChanged -> syncFromValue()`，导致 `timeText` 残留 `"99:99"`，用户再次点选日期时触发报错且 `inputValid=false`。 | 特定操作序下“清除”按钮未能恢复默认合法时间，轻微影响易用性（无安全越权）。 | 在 `clearValue()` 内显式补充 `timeText = initialTime`。 |
| **DCR01-DEF13-01** | DEF-13 | **P3（低）** | `v2/app/qml/pages/SettingsPage.qml:157-180` | `08_probe_e` 实测：当 `deviceCore04.state === "blocked"` 时，`diagnosticsStatus()` 回落为“设备页自检与健康报告服务已接入。”且颜色为正常蓝色 `infoText`，与 `AllFeaturesPage.qml:258` 将 `"blocked"` 视为 `unknown` 告警态不一致。 | 极端 `blocked` 状态下设置页与全部工具页口径不一致。 | 在 `diagnosticsStatus()` 与 `diagnosticsStatusColor()` 中将 `state === "blocked"` 纳入警告/待核验分支。 |

## B. 验收证据与文档缺陷（非产品源码崩溃，但原报告结论不可直接采信）

| 问题 ID | 归属 | 严重度 | 位置 | 实测事实与影响 | 治理建议 |
|---|---|---|---|---|---|
| **DCR01-DEF09-EV01** | DEF-09 | **P2（证据失真）** | `v2/construction/def09_evidence/runtime_probe/run_status_probe.py:94-100`；`FINAL_BATCH05_PHASE02_DEF09_REPORT.md:46-57` | 原探针在“正常名义剖面”注入 4 项故障而在“服务失败剖面”将其清零，导致“当前可用”反常从 8 升至 12；且 `ProbeBridge` 伪造了不存在的 `shortcutStatusCode` 并遗漏了 `fileTaskHistory.status`，掩盖了 `DCR01-DEF09-01` 且从未覆盖 `#11` 可用态。 | 未来验收探针禁止使用手写假桥替代真实 `main.py` 装配校验；须对真实服务元数据做属性存在性断言。 |
| **DCR01-DEF14-EV01** | DEF-14 | **P1（证据失真）** | `v2/verification/def14/migration-service-synthetic-probe.json`；`FINAL_BATCH05_PHASE02_DEF14_REPORT.md:45` | 原迁移探针声明“权限 grant 0 行 / 目录授权 0 行”，但因合成 V1 源库未预置任何授权行，属于无负向激励的假阴性，掩盖了 `DCR01-DEF14-01`。 | 迁移专项验证必须采用“预置多类激活态授权的合成 V1 源库”作为必备负向夹具。 |
| **DCR01-DEF09-GOV01** | DEF-09 | **P3（过程留痕）** | `FINAL_BATCH05_PHASE02_DEF09_REPORT.md:19` | DEF-09 开工前工作树已存在 4 个未提交文件并直接合入 `0ab61576`，缺乏开工前未提交补丁的独立基线快照。经本轮审查确认最终 4 文件差异均在授权范围内，无越界代码。 | 后续施工令严格执行“脏工作树停工上报告警”纪律。 |
| **DCR01-DOC-01** | 索引文档 | **P3（文档口径）** | `v2/construction/DEF_SERIES_CENTRAL_REVIEW_INDEX.md:31` | 第 31 行仍将 `OBS-HANDLE-RELEASE01` 列入保留清单，而 `PHASE02-NATIVE01` `DELIVERABLE_7` 已明确记录总控在 `REVIEW03` 后正式关闭 `OBS-HANDLE-RELEASE01`。 | 由总控在下一份权威账本中统一口径。 |
| **DCR01-DEF08-EV01** | DEF-08 历史 | **已由 FIX01 纠偏** | `PHASE02_NATIVE01` vs `NATIVE01_REVIEW_FIX01` | `NATIVE01` 曾因探针规则漏检撤权态、未赋值 `Theme.Palette` 致 8 截图仅 3 哈希、混计 API 补位为 GUI 成功；上述证据缺陷已由 `REVIEW-FIX01` 完整揭露并降级（`A=PARTIAL / B=PASS校准 / C=PARTIAL`）。 | 继承 `REVIEW-FIX01` 校准后口径，不采信 `NATIVE01` 原始 GUI PASS 宣告。 |

## C. 环境阻断项（`ENV-BLOCKED` — 禁止升格为 PASS）

| 项 ID | 归属 | 当前状态 | 阻塞事实 |
|---|---|---|---|
| **ENV-01** | DEF-08 | `ENV-BLOCKED` | 真实 Windows 文件/目录符号链接 7 场景：非提权标准用户无 `SeCreateSymbolicLinkPrivilege`（`WinError 1314`）；禁止提权/改 ACL/开开发者模式。 |
| **ENV-02** | DEF-08 | `ENV-BLOCKED` | 本地移动存储（Removable）及 ReFS / FAT32 / exFAT 实机卷：当前宿主仅含 NTFS 固定盘；禁止格式化。 |
| **ENV-03** | FUNC-43 | `BLOCKED` | Windows 讲述人（Narrator）实机无障碍读屏验证。 |

## D. 尚未验证项（`UNVERIFIED` — 待专项原生/真机环境补验）

| 项 ID | 归属 | 说明 |
|---|---|---|
| **UNV-01** | DEF-08 | 旧版 Windows（如 Win10 1809/1903/22H2）实机 `NtCreateFile`、`OBJ_DONT_REPARSE`、`FILE_OPEN_REPARSE_POINT`、`OpenFileById(ExtendedFileIdType)` 兼容验证。 |
| **UNV-02** | DEF-08 | 正式模式文件页纯 GUI 点击（无 API 补位）完成多选与生成重命名预览（`REVIEW-FIX01` Task C 未证明）。 |
| **UNV-03** | DEF-10 | 真实持久化服务下出现真实待确认工作空间计划与真实待审批工作流，并在可见 Windows 窗口完成点击审批/拒绝闭环。 |
| **UNV-04** | DEF-14 | `ZhangdengV2-Setup.zip` 在干净隔离 Windows 用户档案下的实际解压安装（`Install-V2.ps1`）、快捷方式启动 `ZhangdengV2.exe` 与 `MigrationWizard.exe`、卸载（`Uninstall-V2.ps1`）保留 `profile`、升级/重复安装拒绝及 Defender/SmartScreen 实机表现（当前未签名）。 |
| **UNV-05** | DEF-14 | 目录型工作空间在实际触发运行与逐项审批时的端到端执行验证（含真实目录打开权限链路）。 |
| **UNV-06** | DEF-11/12/13 | 可见 Windows 桌面下独立 `--dev-window-size` 启动、情境脏草稿跨页关窗交互及物理键鼠验证。 |
| **UNV-07** | 历史 `PLAN-VAL-01~05` / `FUNC-23` / `FUNC-43` | 真实 `.exe` 登记启动、真实桌面窗口管理（`REALUSE05`）、多 DPI（100%/150%）、1920×1080、原生中文 IME、物理人类滚轮、`EE01`、`D-UAT02-02`。 |

## E. 非阻断观察与后续优化项（不阻断当前 DEF 收口）

| 项 ID | 归属 | 严重度 | 位置与说明 |
|---|---|---|---|
| **OBS-WF-QMLWARN01** | 既有（Workflow） | P3 | `WorkflowCenterPage.qml:548,556,564,656,663` 在正式模式加载时触发 5 条 `Unable to assign [undefined] to bool` 运行时警告（`selectedDetail` 为 `null` 时未套 `Boolean(...)`），功能未崩溃。 |
| **OBS-QMLLINT-23** | DEF-09 | P3 | `AllFeaturesPage.qml` 23 条 `qmllint` 警告全为 `[unqualified]` 作用域风格提示（3 条 `shell`、8 条 `root`、1 条 `group`、8 条 `feature`、3 条 `selectedUnavailableFeature`），0 语法错误、0 运行时警告。 |
| **OBS-SET-HIST01** | 既有 / DEF-13 | P3 | `SettingsPage.qml:158-164` `historyStatus()` 在 `fileTaskHistory.enabled` 为真时短路返回，未同时呈现 `workspaceHistory.enabled` 状态；`renameStatus()`（line 154）仍残留“仅合成目录可生成预览”旧文案（属后续全产品工程语言专项）。 |
| **OBS-DEF09-RENAME-DEMO** | DEF-09 | P3 | `AllFeaturesPage.qml:420` 优先返回 `review_pending -> locked`，致使演示/断连会话下 `file-rename-preview` 显示“安全复核中·保持锁定”而非“当前会话未连接”（fail-closed 安全但语义略压过断连态）。 |
| **OBS-INSTALL-ROLLBACK01** | DEF-14 | P3 | `packaging/windows/v2/Install-V2.ps1:48-85` 若复制后半段或快捷方式创建异常，未自动回滚已创建的 `Programs\ZhangdengV2` 目录（仅提示人工核查后重试，不触碰 `profile`）。 |
| **历史保留观察项** | 继承 | P2/P3 | 继承 `OBS-INIT-RECOVERY01`（P2）、`OBS-AUDIT-ORDER01`（P3）、`OBS-PRECHECK-STAT01`（P3）、`OBS-LATCH-UX01`（P3）以及全产品工程语言专项（24 QML/JS + 51 Python，本轮按令不开展全仓清洗）。 |
