# 《掌灯 V2》｜FILE-HISTORY01-FIX02 最终收口指令

日期：2026-11-18  
状态：**待 Codex 执行；仅授权此单线定向收口，不代表已通过或已发布**  
施工分支：`v2-file-history01-fix02`  
开工时指定远端 HEAD：`772f71711d884cf72a4926f7c49f982f7d7669d0`。开工前重新 read-back；若分支已有其他提交，先确认用途，不覆盖、不强推。先阅读现有 `FILE_HISTORY01_FIX02_REPORT.md`、`v2/app/domain/file_task_history.py`、测试和 V1 事件契约。

## 0. 目标：彻底收掉一个真实风险，别扩大成无尽测试工程

FIX02 已有 RED→GREEN 与 206 PASS/1 SKIP 的 V2 日志，本轮不推翻既有结论。独立复核找到一个**新增、尚未实测的静态核验遗漏**：预览等待确认的核验只拦截计划级后续事件、审计和条目状态，没有拒绝**条目级 task_events**；已取消核验要求 N 个合法 `file_item_cancelled`，却没有全面拒绝多余的其他 `file_item_*` 结果事件。恶意/损坏的数据库事件组合可能仍被错误标为 `verified`。这不说明正常 V1 会生成矛盾数据。

本轮只补这两个合同，**不新增 FIX03、不重构、不增加业务功能**。业务事实以 V1 的真实事件生产者为准：
- `src/super_brain/tasking.py` 的待确认取消：`file_item_cancelled`（每项）+ `file_plan_cancelled_before_execution`，计划及任务转为 cancelled；
- `src/super_brain/file_operations.py` 的执行路径存在 `file_item_cancelled_before_attempt`、`file_item_outcome_uncertain`、`file_item_permission_rejected`、`file_item_not_attempted` 等结果事件；不要把这些当作等待确认阶段的正常事件。

## 1. 先 RED 再 GREEN

A. **待确认预览夹入逐项取消事件**：
1. 用现有合成 FILE-LAB 真实 `generate_preview` 建立 `awaiting_authorization` 任务/计划、pending 条目、`file_rename_preview_created`，无审批或取消；
2. 只在一次性 SQLite 测试库里附加一条 `file_item_cancelled`（`item_index=0, item_state=not_attempted`，其余 task/plan/items 数据不变）；
3. 修改领域代码前实际运行并保存 `verified` 的 RED 证据；修后必须 `inconsistent`，不得仍 `verified`。

B. **已取消预览夹入执行阶段逐项结果**：
1. 用现有真实 V1 合成取消流程获得合法 `cancelled` task/plan、N 个 `file_item_cancelled`、`file_plan_cancelled_before_execution`、取消审计；基线应 `verified`；
2. 仅注入一条不属于“执行前取消”的 `file_item_outcome_uncertain` 或 `file_item_permission_rejected`，保留原有合法事件/条目状态；
3. RED 必须暴露原来的错误 `verified`，GREEN 必须保守地 `inconsistent` 或等效明确的非 `verified`；若原始状态契约不同，先在报告中给源码理由，再选择有依据的事件。

C. 不损伤合法路径：真实 V1 预览待确认与取消前未尝试 N 项，仍 `verified`；`file_plan_declined` 继续保守 `insufficient`；已经批准、执行或未知的结果**不提升**为“安全取消”。异常时不泄露 path、完整 task/plan ID、错误正文。刷新、点击详情时必须重核事件；只读查看不得修改 SQLite `total_changes`，测试前后合成文件名/内容/mtime 保持。

## 2. 修改与技术边界

仅允许修改 `v2/app/domain/file_task_history.py` 与 `v2/app/tests/test_file_task_history.py`，加本批 RED/GREEN/相关回归日志及简短报告增补。修复优先使用**白名单约束**：合法“等待确认”只允许预览创建事件及 V1 证实允许的其他非结果事件；合法“取消前”只允许预览创建、恰好 N 个 `file_item_cancelled`、一个取消终态及已核验审计。对含未识别事件的处理应**保守拒绝核验**，而不是臆断它们意味着已经执行；但也不要无来源地扩展全系统事件规则。

不得修改 V1 `main/src/tests`、服务执行链、SQLite schema、桥/QML 布局/主题、权限、正式用户数据或真实文件，不得恢复 FILE-CORE03、修 V03B、做真实重命名、合并、构建或发布。FIX01 的 SQL 授权归属预过滤、20+1 行显示限制、只读与脱敏均保持。

## 3. 本轮最小验收

- 新增两项独立合同测试，先保留真实 RED 日志，再 GREEN；不得修改旧测试以蒙混过关。
- 重跑完整 V2 测试（此前 207 项、206 PASS/1 SKIP）、相关文件搜索/历史 QML 和 V1 快捷命令19、V03C32、V04C31；记录本次实际总数、跳过原因、环境、命令、退出码，不将旧日志当本轮重跑。
- `compileall`、`git diff --check`、测试夹具隔离、隐私字段扫描、相对开工 HEAD 的全部改动路径和远端 commit/blob/tree 回读；Git 原生 clone/fetch 若继续 DNS 受阻，必须写 `BLOCKED`。
- 报告以 **Model / Material / Lighting / Rendering** 四层说明本批影响：本轮 Model=只读核验逻辑；Material/Lighting=无 UI 改动，N/A（须说明）；Rendering=offscreen 自动化与真实 Windows GUI 分开，真实 GUI 未运行则 NOT_RUN。四阶段规范参考远端分支 `v2-construction-mmlr-standard01` 的 `v2/construction/V2_MMLR_CONSTRUCTION_STANDARD.md`；该文件当前不在本分支，**明确阅读参考即可，不要擅自合并分支**。
- 最后更新 `FILE_HISTORY01_FIX02_REPORT.md` 的“收口补验”段，留下最终 SHA；提交并推送当前单线分支。

### 本任务的停止条件

若两项 RED→GREEN、相关回归和只读/脱敏边界均通过且没有**本轮直接证实**的新阻断，就请明确报告 **FIX02 代码层可以结项**，不要自行开启更多缺陷轮次。Windows 11 人工 GUI/DPI、V03B 原生改名八项故障与 FILE-CORE03 执行授权仍各自保留 NOT_RUN/UNRESOLVED/LOCKED。

## 4. 产品总控的下一站（不是本次施工授权）

《掌灯》要做**“灵活的胖子”**：完整丰富的能力、轻巧流畅的操作、可靠的安全内核。完成 FIX02 后应转向**全功能覆盖与可见产品验收**，不可再只围绕文件核验循环。

下一项另行确认的工作应是 `V2-COVERAGE01` **只读完整功能台账**：以已有旧版 **43 UI** 覆盖矩阵（`docs/evidence/zd-ui-unify03-all-pages/COVERAGE-MATRIX.md`）、V1 功能导航/服务清单、第 12–15 轮设计源、各 V2 已提交分支为来源，逐项标“已批准继承 / 已实现 / 部分实现 / 待验证 / 候选待裁决 / 暂缓 / 已退役”，映射到 MMLR 四层验收证据。**43 UI 是覆盖基线，不是 43 个全新业务功能；第 14 轮四页面原型不能替代全部范围**。优先给出用户高频任务、依赖和纵向交付顺序，不批量造占位按钮、虚假性能数据或新视觉方案。方案、材质与最终视觉仍由产品负责人裁决；本节不是允许 Codex 同时开工。
