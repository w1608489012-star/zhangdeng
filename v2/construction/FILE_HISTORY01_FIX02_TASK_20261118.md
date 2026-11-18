# 掌灯 V2｜FILE-HISTORY01-FIX02：只读历史矛盾事件核验修复

日期：2026-11-18  
状态：**单线定向施工任务，待 Codex 执行；不是已完成报告**  
仓库：`w1608489012-star/zhangdeng`  
施工分支：`v2-file-history01-fix02`  
唯一基线：`v2-file-history01-readonly-audit` @ `685235acb210ed1155a7a34757a10959d26f17ef`。施工前必须从 GitHub 读回目标分支 HEAD、基线源码 blob 和本任务书；发现不一致先停止并报告，不静默改基线。

## 1. 发现与目标

独立静态审查发现 `v2/app/domain/file_task_history.py` 的历史事实核验在存在“符合当前任务终态的事件”时，可能忽略同一任务中**额外、互相矛盾的终态事件**，从而错误显示 `verified`。

例如：`_check_search` 在 `status=completed` 且已有合法 `file_search_completed` 时，未全面拒绝同时出现的 `file_search_cancelled` / `file_search_failed` / `file_execution_gate_rejected`。目前只在*找不到预期事件*时检查其他已知终态。`_check_rename` 待确认与已取消的核验分支也没有对其允许的事件序列做足够的终态互斥核验。本任务的目标是修复**“相互矛盾却判为已核对”**，不扩展 V2 文件能力。

请先以真实 V1 当前源码核对正常事件契约（`src/super_brain/tasking.py`、`src/super_brain/file_operations.py` 及现有测试），再写定向 RED 测试。不要未经核对把所有未知事件直接当作错误，以免误拒绝 V1 正常记录。

## 2. 允许修改

- `v2/app/domain/file_task_history.py` 中搜索与重命名预览的历史事件核验；
- `v2/app/tests/test_file_task_history.py` 中本缺口的针对性合同测试；
- 如确有必要，历史页面相关的最小 V2 测试调整；原则上**不改 UI 布局和任何用户可执行操作**；
- `v2/app/evidence/file_history01_fix02_*.log` 与 `v2/construction/FILE_HISTORY01_FIX02_REPORT.md`。

不重写适配器，不做架构重构、不迁移数据库、不增加索引、不引入依赖。

## 3. 必须保持的禁区

1. **V1 `main`、`src/`、`tests/` 一字不改**；既有 V2 搜索/预览/取消执行服务也不改。不得修改旧测试断言来“绿灯”。
2. 仅 `--dev-isolated-db --dev-file-lab` 的合成根及临时 SQLite；默认/隔离工作空间/planlab 模式不能启用这段历史读取。
3. 历史读取严格 `SELECT`、不新建任务或审计、不触发搜索/预览/取消/授权/执行；`total_changes` 不增，目标文件名、内容、mtime 不变。
4. 不输出绝对路径、原始 JSON、错误正文、完整 task/plan ID；历史状态与当前权限必须保持区分。
5. V03B 八项真实改名失败继续 `UNRESOLVED`；**不修 V1 的 `RootDirectory`，不运行 FILE-CORE03、不执行真实重命名、不提权、不更改安全策略**。
6. FIX01 已有的 SQL 归属预过滤和 20+1 条有界列表逻辑必须保持，不能重新出现无关任务淹没有效历史。
7. 人工可见 Win11 GUI / DPI 目前 `NOT_RUN`，不得把 offscreen 测试写成真实 GUI 验收。

## 4. RED → GREEN 合同测试（至少）

**搜索：**
- 建立真实合成搜索任务，确认正常完成时是 `verified`；向该任务**仅在测试临时库中**注入一条与完成互斥的 `file_search_cancelled` 终态事件。修复前必须实测为错误 `verified`（RED），修复后应为 `inconsistent` 或有证据支持的保守非 `verified`。
- 类似覆盖完成+失败/执行门拒绝、取消+完成、重复终态；任务是 `pending` / `running` 但数据库里提前有终态事件的情况不能判为已核对。检测必须考虑 `task_events` 完整历史而非 UI 文本。
- 正常 `completed`、`cancelled`、`failed`（有可核验记录）、`pending`、`running` 的合法序列不应被误报为矛盾；缺少必要事实仍保守显示 `insufficient` / `unknown`。

**重命名预览：**
- 正常 `awaiting_authorization` 有 `file_rename_preview_created` 且条目 pending、无授权执行，仍 `verified`；向同任务注入 `file_plan_cancelled_before_execution` 或其他不可能同时出现的终态事件时，不能再 `verified`。
- 正常取消后任务/计划 `cancelled`、全部 `not_attempted`、取消审计和逐项事件完整时仍 `verified`；叠加矛盾的终态/重复关键事件，不能 `verified`。
- 如遇 V1 其他真实合法取消路径（如用户拒绝确认产生的 `file_plan_declined`），必须先核实既有产品范围；不能自行伪称这类路径已被本批核验，也不能把它错误归为本批成功执行。

**安全与交互回归：**
- 合成坏数据中包含“绝对路径样式、敏感文本、完整任务 ID”的事件详情或错误时，QML DTO 仍不得出现这些字符串。
- 浏览、刷新、选择、清除选择不写 SQLite；注入冲突后再选详情应重新核验，不沿用旧 `verified`。对照完整 ID 关联，不靠短前缀。
- FIX01 四项归属/20条/has_more 回归继续通过；FILE-HISTORY01 既有 16 项 domain/bridge 测试、QML 离屏交互及文件页相关回归保持。
- 必须在**修改业务代码前**保存真实 RED 日志，之后提交 GREEN 日志；不以预写文本冒充运行输出。

## 5. 验收与交付

1. 从起始 HEAD 复核基线，记录 V1 文件与既有测试 blob；变更后对比 `src/`、`tests/` 和 V2 不相关路径零变化。
2. 跑 V2 全量回归：基线为 195 项（194 PASS / 1 SKIP），新增测试后实际数量以日志为准，不能少跑现有测试。V1 快捷命令19、V03C32、V04C31、文件搜索5 PASS/1 SKIP、V09 50 PASS/30 SKIP 按既有命令记录；平台跳过逐项保留。
3. `python -B -m compileall -q v2/app`、`git diff --check`、`git status --porcelain`；本批文件的脱敏与变更范围审查必须留下日志。
4. 提交并推送至 `v2-file-history01-fix02`；报告写出远端 HEAD、父 SHA、源码 tree / blob 读回结果。
5. 尽可能从**真正的远端干净检出**复测导入、FILE-LAB 初始化、关键测试；若仍受 Git 凭据助手阻塞，只能使用远端 tree 与本地 clean tree 相同 SHA 的等效复核，并在报告显著写 `NATIVE_REMOTE_CHECKOUT_NOT_RUN / BLOCKED`，不虚报。
6. `FILE_HISTORY01_FIX02_REPORT.md` 区分：已经运行的测试、未执行项、仍存在的 V03B 故障、可见 GUI `NOT_RUN`。交付后由总控独立审查，再决定 FILE-HISTORY01 结项和可见 GUI UAT。

本任务仅授权这一处历史核验定向修复；**不授权开始 FILE-CORE03 或开启另一条并行施工线。**
