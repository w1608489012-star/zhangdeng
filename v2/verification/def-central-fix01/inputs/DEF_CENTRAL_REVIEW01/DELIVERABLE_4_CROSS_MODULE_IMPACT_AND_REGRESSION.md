# 交付物 4：跨模块影响与回归分析（隔离实测）

本轮对最终候选 `6cffd037` 在严格隔离的临时 `%LOCALAPPDATA%` 与独立临时工作目录下开展了 7 大跨模块集成与负向实测（零触碰真实用户档案，零修改源码）。

## 1. 正式模式与实验/演示模式边界

- **实测证据**：`evidence/04_probe_a_real_formal_demo_cli.json`（真实 `v2/app/main.py` 6 组启动矩阵）。
- **结论**：**PASS**。
  - 无参 `[]` 与 `--dev-window-size 1366x768` 均进入 `sessionMode="product"`，按要求建档（`workspace.sqlite3`、`session.lock`、`app-data`、`scenario-insight`）并正确缩放窗口至 `1366×768`。
  - `--demo-shell` 与 `--demo-shell --dev-window-size 900x650` 均进入 `sessionMode="demo"`，**零创建用户档案目录**，35 项业务能力报告 `disconnected`，3 项会话/工作空间入口报告 `demo`。
  - `--dev-isolated-db --dev-window-size 900x650` 保持 `sessionMode="isolated_workspace"`，**零创建正式用户档案目录**。
  - `--demo-shell --dev-isolated-db` 触发参数冲突校验，退出码 `2` 拒绝启动且不建档。

## 2. 权限、撤权、审批、`UNKNOWN` 与安全锁边界

- **实测证据**：`evidence/05_probe_b_def14_installer_date_weekday.json`、`evidence/06_probe_c_dir_workflow_migration_lifecycle.json`、`evidence/07_probe_d_migration_grants_dynamic_qml.json`、`evidence/08_probe_e_def08_junction_def12_def13.json`。
- **结论**：**核心边界 PASS；存在 1 项跨模块迁移授权穿透缺陷（`DCR01-DEF14-01`）**。
  - **目录授权与撤权**：目录撤去 `filesystem.search` 后，即使未刷新 UI，`FileSearchAdapter.start_search()` 立即拒绝执行（`outofband_revoke_start_search_blocked=true`）；刷新后 `canSearch=false`。目录撤去 `filesystem.open_directory` 后，`WorkflowCenterLabAdapter._workspace_target_records()` 与 `available_workspaces` 立即阻断并报告不可用，重新授权后恢复核验；将授权目录替换为指向越权外部目录的真实 NTFS Junction 后立即被阻断。
  - **`UNKNOWN` 与安全锁**：`file-rename-preview` 持续锁定，`FILE-CORE03` 无执行入口；工作流含未知步骤类型时 `supported=false`；情境规则未知键/未知值/空值均明确标示“需核查/无法核实”；`AllFeaturesPage` 动态刷新实测 `fileSearch`（`authorization → available → authorization`）、`deviceCore04`（`partial → failed → partial`）及 `#22`（`partial / demo / disconnected / unknown`）均严格保真。
  - **负向检出**：`ProfileMigrationService` 将 V1 `file_directory_grants (enabled=1)` 原样带入 V2 主库（详见交付物 3 `DCR01-DEF14-01`）。

## 3. 任务历史与真实业务事实一致性

- **实测证据**：`evidence/04_probe_a_real_formal_demo_cli.json`、`evidence/06_probe_c_dir_workflow_migration_lifecycle.json`。
- **结论**：**PASS**。
  - 正式冷启动 `HomePage` 经 `Qt.callLater(refreshHomeHistory)` 主动绑定当前工作空间 ID（`workspaceHistory.workspaceId == workspaceCore.selectedId`），运行概览（`0 条运行记录`）与近期任务摘要（`暂无任务记录`）区分呈现；演示模式明确标注“演示示例”且不调用真实刷新。
  - 目录工作流全部只读快照/列表查询前后 `tasks` 表增量均为 `0`（`zero_tasks_created_by_reads=true`），未生成任何幽灵任务或待审批运行。

## 4. 工作空间、自动化与工作流跨模块合同

- **实测证据**：`evidence/04_probe_a_real_formal_demo_cli.json`、`evidence/05_probe_b_def14_installer_date_weekday.json`、`evidence/06_probe_c_dir_workflow_migration_lifecycle.json`、`evidence/07_probe_d_migration_grants_dynamic_qml.json`、`evidence/08_probe_e_def08_junction_def12_def13.json`。
- **结论**：**大部分 PASS；检出 1 项残余路由矛盾（`DCR01-DEF10-01`）**。
  - 工作空间关联 `favoriteOptions` 已排除全局 `route` 收藏，直写 `route` 关联被拒，合法 `workspace` 关联写入成功。
  - 自动化每周星期选择严格保持 `0..6` 逗号合同与最后一项保护，非法值安全过滤。
  - 工作流跨模块步骤摘要修复有效，目录型工作空间纳入工作流快照且受独立 `filesystem.open_directory` 约束。
  - **残余**：`WorkflowCenterPage.qml` 未对 `selectSection("preview")` 做重定向，仍可落入矛盾占位页（`DCR01-DEF10-01`）；另正式加载 `WorkflowCenterPage.qml` 存在 5 条既有 `undefined -> bool` 运行时警告。

## 5. 草稿保护与统一生命周期关闭门

- **实测证据**：`evidence/06_probe_c_dir_workflow_migration_lifecycle.json`。
- **结论**：**PASS**。
  - `main.py:875` 已将 `("scenario-insight", scenario_insight.prepareClose)` 注册于 `("automation", automation_rules.prepareClose)` 之前。
  - 实测 `scenarioInsight.draftDirty=true` 时：`SessionLifecycleCoordinator.prepare_close()` 与 `close()` 均精确停在 `scenario-insight`，**不调用后续 `automation` 检查（不提前停表）**、**执行 0 个资源 closer**、**保留草稿 `dirty=true`**；清脏后关闭链与 closer 全部正常完成。

## 6. 迁移、数据保护与失败恢复

- **实测证据**：`evidence/05_probe_b_def14_installer_date_weekday.json`、`evidence/06_probe_c_dir_workflow_migration_lifecycle.json`、`evidence/07_probe_d_migration_grants_dynamic_qml.json`。
- **结论**：**源保护/失败回滚/防重复覆盖 PASS；授权剥离合同 FAIL（`DCR01-DEF14-01`）**。
  - 源目录保护：无效/空来源、无工作空间来源、预览后取消、成功迁移、二次重复迁移全场景下，合成 V1 源库 SHA-256 100% 不变。
  - 目标一致性与防重复：预览取消后目标目录不存在；失败回滚不残留目标目录；成功迁移后 `PRAGMA quick_check == "ok"`；重复迁移触发 `MigrationError: V2 产品资料已存在` 且目标库 SHA-256 不变。
  - GUI 门槛：`MigrationDialog` 无自动发现、错误短语禁用确认、未勾选同意禁用确认、二者满足才解锁。
  - **严重缺口**：V1 源库中的 `enabled=1` 目录授权被原样带入目标 V2 库（`DCR01-DEF14-01`）。

## 7. 43 项稳定入口与正式页面回归

- **实测证据**：`evidence/04_probe_a_real_formal_demo_cli.json`。
- **结论**：**结构与路由 PASS；正式冷启状态存在 2 项真实映射缺陷（`DCR01-DEF09-01`、`DCR01-DEF09-02`）**。
  - 43 项稳定 ID 与 `40 detail / 3 navigation` 合同 100% 保留。
  - 真实正式模式冷启 43 项实测分布：`available=13`、`partial=21`、`locked=1`、`authorization=2`、`unverified=2`、**`unknown=4`**（其中 1 项为缺失 `preferences.shortcutStatusCode` 导致的永久缺陷 `#43`，3 项为 `deviceHistoryDataFresh=false` 导致的冷启误报）。
