# 掌灯 V2｜PRODUCT-INTEGRATION01-FIX01：首页身份关联必须使用完整稳定 ID

日期：2026-11-17
状态：**隔离修复施工任务**，非产品发布、非真实用户数据库接入、非 Qt 技术栈冻结。

## 0. 施工基线与边界

- 仓库：`w1608489012-star/zhangdeng`
- **唯一施工分支**：`v2-product-integration01-fix01`；从产品整合阶段提交 `786460fce1499fa642cadd6c1f8d17b8a7e50bc7` 创建。
- 保留已通过的 PRODUCT-INTEGRATION01：三种会话模式、首页接续、工作空间草稿/版本保护、CORE01—CORE04 和 INTEGRATION-FIX01。
- 只在临时隔离 SQLite、合成工作空间与非可执行占位目标内开展测试；禁止真实数据、真实启动/授权、正式用户文件、修改 V1 `src/` 或 `main`、合并、发布、force push。
- 保留本地未提交改动，不执行 `git reset --hard`。自动化可离屏；完整人工可见 GUI 继续 `NOT_RUN`。
- **先写 RED 复现，再修复并跑 GREEN**。不要用只修改测试断言的办法回避缺陷。

## 1. 已证实的源码风险（不是已发生的真实数据事故）

`v2/app/qml/pages/HomePage.qml` 的 `taskSummary()` 目前以：
```qml
workspaceHistory.detailRunIdShort === latest.run_id_short
```
判断“当前详情属于最新一条任务”。CORE04 `HistoryRunView.run_id_short` 与 `HistoryDetailView.run_id_short` 都截取 `run_id[:8]`。两条不同完整 ID 共享前八位时，已核验的旧取消详情可能被错误用于最新一条 cancelled 记录，首页因此错误显示“最近一条已核验取消”。

**同页还有第二个同类风险**：`planPreview.workspaceIdShort === workspaceCore.selectedId.slice(0, 8)` 被用于把当前计划 UNKNOWN 状态关联到已选工作空间；这里只应由 Python 内部完整 workspace ID 进行归属比较。虽然现有安全守卫限制了部分切换场景，仍不得把短码作为身份依据。

## 2. 最小修复要求

A. 在 `WorkspaceHistoryAdapter` 内引入只读布尔判断：当前已加载详情的**内部完整** `run_id` 是否严格等于当前工作空间最近一条记录的完整 `run_id`，同时确保详情与选中工作空间对应。以窄 `WorkspaceHistoryBridge` `Property(bool, notify=changed)` 暴露，如 `detailIsLatestForCurrentWorkspace`。选择、刷新、切换工作空间和加载失败后可正确变更；没有详情、列表空、冲突/未知归属时必须 false。不把完整 run/task ID 传给 QML。

B. 针对计划归属，在 `PlanPreviewAdapter` 以其内部完整 `_owner_workspace_id` 对照当前 `WorkspaceEditor.selected_workspace_id`，暴露窄只读 bool（如 `belongsToSelectedWorkspace`）给 `PlanPreviewBridge`，仅用于展示关联；不得泄露完整 workspace ID。无预览/无 owner/不一致时 false。或采用同等安全的已存在 Python 身份判断，不能拿 8 位短码判等。

C. `HomePage.qml` `taskSummary()` 改为调用上述**Python 真值**，不再依赖两个展示短码的字符串相等。保留 UX 文案和既有规则：最近取消记录必须与已核验详情的完整 ID 相同且 `detailConsistency=verified_cancelled` 才能显示“已核验取消”；否则仅“记录显示已取消；详情尚未核对”或“需核查”。UNKNOWN 计划只有在完整空间归属一致时才在当前空间显示；严禁把 UNKNOWN 反向虚报为安全。无需重写 CORE04 的审计核验规则。

D. 所有展示用短码仍可保留，**只供辨识**，不可成为唯一身份键。不得加入 QML 对原始 ID 的查询接口、泄露路径、任务审计详情或 PII。刷新与首页导航应保持只读，不能生成任务、取消、授权或执行。

## 3. 必测边界（服务层 + offscreen QML）

1. **先 RED**：构造同一空间最近的 run-A 与历史详情 run-B，它们的完整 ID 不同但前 8 字符相同；run-A 被标 cancelled 却没有详情核验，run-B 的详情已 `verified_cancelled`。旧逻辑会把 B 的证据套给 A，必须看到 RED；新逻辑禁止首页显示“最近一条已核验取消”。
2. **GREEN 正例**：详情完整 ID == 最近 run 完整 ID，且审计证据一致，才显示“已核验取消”；显示的语义仍只是记录核验，不是撤销所有真实影响。
3. 最近记录变化后旧选中详情不再匹配、切换空间（包括同名不同完整 ID）、选中详情清除、选择失败或历史读取异常时，匹配布尔值应回到 false；不留旧 true 缓存。
4. 两个完整 workspace ID 前八位相同，但 plan owner 属于 A、editor 当前 B 时，不能凭短码误把 A 的 UNKNOWN 归给 B。注意依照现有协调器守卫设计合成场景，**不要为了构造碰撞而拆掉安全守卫**。
5. QML DTO 不包含完整 run/task/workspace ID；普通日志不输出原始路径。通过 `total_changes` 或等效测试证明首页显示、刷新、选择历史详情不产生额外 DB 写入。
6. 保留 CORE02 Ctrl+K 原查询与来源、CORE03 计划保护、CORE04-FIX01 审计 `permission == workspace.launch` 的回归。
7. 原先 PRODUCT-INTEGRATION01 的 13 项与 V2 **123 项**基线全部保留；新增测试使 V2 全量数增加。V1 快捷命令 19、V03C 32、V09 总计 80（Windows 50 PASS/30 SKIP）如实回归。Windows Python/Qt/SQLite 环境与实际命令、退出码记录清楚。人工 GUI、DPI、正式数据库仍 `NOT_RUN`。

## 4. 交付

- 实际修复源码、服务/Qt 自动测试与 RED/GREEN 日志提交 `v2-product-integration01-fix01`。
- 报告 `v2/construction/PRODUCT_INTEGRATION01_FIX01_REPORT.md` 明确两种短码关联风险、真实修复方式、测试数量、无需改 V1 的证据、未完成人工 UAT。
- 复核 `python -m compileall -q v2/app` 和 `git diff --check` 退出码；GitHub push 后远端回读真实 commit SHA。
- 绝不把“测试能模拟前缀碰撞”写成“用户已遇到事故”；此处仅为**身份一致性防御**。
