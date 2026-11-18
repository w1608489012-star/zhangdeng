# 掌灯 V2｜FILE-HISTORY01-FIX02 交付报告

日期：2026-11-18
分支：`v2-file-history01-fix02`
任务书提交：`9e56905d570284368c9235d053a01a3beaef3e9c`
源基线：`v2-file-history01-readonly-audit` @ `685235acb210ed1155a7a34757a10959d26f17ef`

## 结果概述

本批只修复文件任务历史对矛盾事件序列的只读核验，不扩展文件功能。对于一条任务同时出现互斥终态、非终态任务提前出现终态事件、或重命名预览出现互斥后续事件的情形，历史状态改为 `inconsistent` 或有依据的 `insufficient`，不再错误标为 `verified`。合法的 V1 失败门拒绝及已确认的取消序列仍按其真实事件契约核验。

实现使用完整 `task_events` 历史，不根据界面摘要判断。保留 FIX01 的有界 SQL 归属过滤与最近 20 条/`has_more` 逻辑。未改 UI 布局、服务写路径、权限、数据库结构或用户可执行操作。

## 基线与改动范围

任务分支起始 HEAD：`9e56905d570284368c9235d053a01a3beaef3e9c`。其 tree：`9bea97d5e4aa333935f8f477c22f91847480f8a5`。指定源基线 tree：`43b91c16f2508ed5806b3dbb1d3ba12a0d0248d0`。任务分支在该基线之上仅增加任务书；施工隔离工作树从与指定源基线 tree 完全相同的 tree 建立。

允许的源码改动仅为：

- `v2/app/domain/file_task_history.py`
- `v2/app/tests/test_file_task_history.py`

另新增本批报告和脱敏证据日志。V1 `src/`、`tests/`、V2 UI、桥接、数据库结构及其它功能源码均未改。

施工前基线 blob：历史适配器 `df2e06cf15d1dda30b2e678f76251c891fffe1be`；历史测试 `3832f69a2db39db2470b3404ece7813b102419d8`；V1 事件契约源码 `tasking.py` `90cfd8ab2158d5683dde5030ac4d72e812446816`、`file_operations.py` `ede31e80300b7c4e62bc92016a5c2e67aee431c0`。快捷命令、V03C、V04C 的 V1 回归测试基线 blob 记录在 `file_history01_fix02_scope.log`。

## RED → GREEN

修改核验逻辑前，新增的合同测试运行 **26 项，21 通过、5 失败**。失败真实复现了完成搜索记录混入取消/失败/执行门拒绝事件后仍显示 `verified`，以及取消/待确认重命名记录混入不可能后续事件后仍可能被认可。原始失败输出保存在 `v2/app/evidence/file_history01_fix02_red.log`。更早的增量复现记录（24 项、4 个失败）也一并保存在 `file_history01_fix02_red_initial.log`；交付以覆盖完整矛盾合同的 26 项 RED 为主证据。

最小修复后，历史领域定向测试 **28/28 通过**，历史 QML 回归 **1/1 通过**。另一次中间验证只有一条过宽的测试文案断言失败：界面说明中虽含“成功核验范围”字样，但状态本身是保守的 `insufficient`；随后仅收窄断言到明确范围提示并重跑通过。中间记录保存在 `file_history01_fix02_green_assertion_iteration.log`，未隐藏为代码回归。

新增覆盖包括：完成/取消/失败/拒绝终态互斥、重复终态、pending/running 提前终态、合法完成/取消/失败序列、重命名预览后续事件矛盾、V1 用户拒绝确认路径的保守状态、V1 执行门拒绝合法记录、读取时重核冲突，以及不写库、不泄露路径/完整 ID/敏感事件详情。

## 全量回归与静态检查

| 检查 | 实际结果 |
|---|---:|
| V2 全量 | 207 项：206 PASS，1 SKIP，0 FAIL |
| 历史领域定向 | 28/28 PASS |
| 历史 QML | 1/1 PASS |
| 文件搜索相关 | 17 项：16 PASS，1 Windows 符号链接策略 SKIP，0 FAIL |
| 文件搜索 QML | 10/10 PASS |
| V1 快捷命令回归 | 19/19 PASS |
| V1 V03C | 32/32 PASS |
| V1 V04C | 31/31 PASS |
| V09 | 80 项：50 PASS，30 SKIP，0 FAIL |
| `compileall -q v2/app` | PASS |
| `git diff --check` | PASS |
| 日志隐私与改动范围扫描 | PASS；未发现真实用户路径或超出授权源码路径的改动 |

完整命令输出按对应文件名保存在 `v2/app/evidence/file_history01_fix02_*.log`，最终静态检查另记于 `file_history01_fix02_final_checks.log`。跳过项保持原状态，不折算为通过。任务书给定 V2 基线为 195 项；本次新增合同测试后实际运行 207 项，未减少原基线。

## 远端核验与工作树

Git 原生远端 fetch 已实际尝试，但环境 DNS 无法解析 `github.com`，退出码 128；因此：**`NATIVE_REMOTE_CHECKOUT_NOT_RUN / BLOCKED`**。原始错误保存在 `file_history01_fix02_native_fetch.log`。不得将等效核对称作原生远端干净检出。

施工前通过 GitHub API 读回指定分支 HEAD、commit、tree 与基线 blob，确认任务分支在指定源 tree 上仅增加任务书。实现提交推送后，重新读取了远端 ref、commit 与完整 tree；compare 显示相对任务 HEAD 共 18 个路径变更（本批两个源码/测试文件、报告和 15 份日志），没有其它文件改动。远端源码、测试和报告 blob SHA 与 tree 项一致，且源码与测试读回内容匹配本地。此类 API 对象核验仅证明远端提交内容，不替代原生 clone/fetch。

本批源码、测试及证据的实现提交：`097409da5ea6eb56e7c88b64af1891e224038202`。该提交父 SHA：`9e56905d570284368c9235d053a01a3beaef3e9c`；tree SHA：`83ff33707d53f890b6f32abc32f1dc792fef0b52`。远端分支回读确认在该阶段 HEAD 指向此实现提交。

GitHub tree/blob 回读与提交内容核对：

- `v2/app/domain/file_task_history.py` blob：`c88208a29f81814245bd1385956ba52140b8065f`，tree 项匹配，远端读取文本与本地内容匹配。
- `v2/app/tests/test_file_task_history.py` blob：`b0f0d10ae905c4ecff1776bc6b415874084dd155`，tree 项匹配，远端读取文本与本地内容匹配。
- 实现 tree API 返回完整、未截断；报告和证据日志均包含在该 tree 中。之后的报告修订为仅报告元数据的后续提交；最终分支 HEAD 与报告提交 SHA 由本次交付回读及最终答复列明。

本地隔离工作树并非原生远端 clone；因 DNS 阻断，它保持在与源 tree 相同的本地合成基线。最后一次 git status --porcelain=v1 已写入 final_checks 日志，显示仅两个允许的源码/测试文件为修改状态、报告为未跟踪文件；证据日志被本地 ignore 规则忽略，但均已作为 blob 纳入远端提交。故本地工作树不宣称 clean；远端内容以已读取的 GitHub commit/tree/blob 为准。

## 安全边界与未完成项

- 测试只使用隔离 SQLite 与合成 FILE-LAB 夹具；不访问正式数据库或真实个人文件，不执行真实重命名。预览/取消相关验证只作用于合成样本。
- V1 `main`、`src/` 与原有测试未修改。
- V03B 八项 Windows 原生重命名失败仍为 `UNRESOLVED`；本批未修复 V1 `RootDirectory`，未启动 FILE-CORE03。
- Windows 11 人工可见 GUI / DPI 验收为 `NOT_RUN`；离屏 QML 测试不作为可见界面证据。
- 原生 Git 远端干净检出为 `BLOCKED`，原因是当前执行环境 DNS 故障；API tree/blob 内容核对不能替代该检查。

交付后由总控进行独立审查。本批未合并、发布或冻结 V2 架构。

## 收口补验（2026-11-18）

### 基线与本轮范围

- 本轮任务书来自分支 `v2-file-history01-fix02` 当前 HEAD `ef666b3c83ea730d94f27df805ee4ad3b6ddd3d4`，父 SHA 为上轮报告 HEAD `772f71711d884cf72a4926f7c49f982f7d7669d0`。两提交 compare 只有任务书文件新增；本轮开工前报告、领域源码和测试 blob 已从 GitHub 读回，并与隔离工作区内容匹配。
- 当前 HEAD tree：`34067e302b5415a18343a468b32e3912a87f229e`，完整未截断。开工源码 blob `c88208a29f81814245bd1385956ba52140b8065f`，测试 blob `b0f0d10ae905c4ecff1776bc6b415874084dd155`，原报告 blob `92fc4ed28d87af8082e80356570529c55288bcba`。
- 只改 `v2/app/domain/file_task_history.py`、`v2/app/tests/test_file_task_history.py`，另更新本报告及本批日志。未改 V1 `main/src/tests`、QML、桥、服务写路径、权限或数据库结构。推送后 GitHub compare 从开工 HEAD 到实现提交实际显示 16 个路径：领域源码、历史测试、报告及 13 份本轮日志；没有其它路径改动。
- 环境：Windows 11 build 10.0.26300，既有 `.venv-win11-uat`，Python 3.12.4，PySide6 6.8.3。没有安装依赖或系统工具。

### 核验修复与 RED → GREEN

V1 源码核对结果：`LocalStore.create_task()` 会为每个任务写入 `task_created`；`FileOperationService.prepare_rename()` 随后写 `file_rename_preview_created`。所以等待确认的合法基础序列是这两个事件。V1 未在预览等待确认阶段写逐项结果事件。V1 的安全取消序列写每项 `file_item_cancelled`（状态 `not_attempted`）、`file_plan_cancelled_before_execution` 及用户取消审计；执行阶段另有 `file_item_outcome_uncertain`、`file_item_permission_rejected`、`file_item_cancelled_before_attempt`、`file_item_not_attempted` 等结果事件。来源为本地基线中的 `src/super_brain/storage.py`、`tasking.py` 与 `file_operations.py`；这些 V1 文件未修改。

本轮先加入两项独立合同测试，并在修改领域源码前真实运行：**2 项均失败**，两种矛盾组合原先都被显示为 `verified`。RED 输出在 `file_history01_fix02_closure_red.log`。首轮白名单修复过窄，合法 V1 `task_created` 使两条正常基线预览变为 `inconsistent`；该失败实现迭代保留在 `file_history01_fix02_closure_first_green_attempt.log`。核对事件生产者后将 `task_created` 作为有源码依据的非结果事件加入白名单，随后两项均通过，见 `file_history01_fix02_closure_green.log`。

最小改动为：

1. 等待确认状态只允许 `task_created` 与 `file_rename_preview_created`；额外逐项结果或未识别任务事件返回 `inconsistent`。
2. 安全取消状态只允许 `task_created`、预览创建、恰好 N 项 `file_item_cancelled` 和单个 `file_plan_cancelled_before_execution`。沿用既有计划/任务/条目/权限审计核验，并拒绝额外的逐项执行结果和未识别事件。
3. `file_plan_declined` 仍为 `insufficient`；已批准、执行中、失败或未知路径不被提升为“已安全取消”。不根据单条事件替代任务状态机，也不将未知事件解释为执行成功。

两项新测试均使用 V1 真实合成预览/取消流程及临时 SQLite。注入事件后，刷新和打开详情均重新核验；断言只读查询的 `total_changes`、任务数、事件数保持不变，合成文件名、字节内容、哈希及 mtime 不变；DTO 不泄露路径、完整任务/计划 ID 或错误正文。

### 本轮回归结果

| 本轮实际执行项 | 结果 |
|---|---:|
| 两项新增合同测试 RED | 2/2 失败，真实复现旧状态错误 |
| 两项新增合同测试 GREEN | 2/2 PASS |
| 文件历史领域 | 30/30 PASS |
| 文件搜索领域 | 17 项：16 PASS，1 SKIP |
| 文件历史 QML 离屏 | 1/1 PASS |
| 文件搜索 QML 离屏 | 10/10 PASS |
| V2 全量 | 209 项：208 PASS，1 SKIP，0 FAIL |
| V1 快捷命令 | 19/19 PASS |
| V1 V03C | 32/32 PASS |
| V1 V04C | 31/31 PASS |
| `python -B -m compileall -q v2/app` | PASS，退出码 0 |
| `git diff --check` | PASS，退出码 0 |
| 本轮日志隐私扫描 | 13 份日志，0 个绝对用户/仓库路径或合成敏感详情命中 |

唯一跳过项为 `test_symlink_entry_is_never_returned`：当前 Windows 策略不允许在测试夹具中创建合成符号链接（`OSError`）。逐项命令、环境和退出码保存在 `v2/app/evidence/file_history01_fix02_closure_*.log`。这些是本轮实际重跑结果，不以旧日志替代。

### MMLR 四层影响

| 层次 | 本批状态 | 依据 |
|---|---|---|
| Model / 模型 | PASS（限本次核验合同） | 只读事件白名单与两项 RED→GREEN；完整 V2、指定 V1 回归通过。 |
| Material / 材质 | N/A | 未改页面、布局、主题令牌、组件或样式。 |
| Lighting / 灯光 | N/A | 未改用户流程或视觉层级；矛盾记录只在既有核验状态中保守拒绝。 |
| Rendering / 渲染 | 程序性 PASS；真实界面 NOT_RUN | QML 测试明确使用 `QT_QPA_PLATFORM=offscreen`；本轮没有启动 Windows 可见窗口、DPI/尺寸验收或截图，不把离屏结果冒充真机 GUI 验收。 |

阅读了远端 `v2-construction-mmlr-standard01` 的 `V2_MMLR_CONSTRUCTION_STANDARD.md` 作为报告参考，没有合并该分支或扩大本批任务。43 UI 覆盖台账没有在本批开展，四页面样机也不作为全产品完成证据。

### 远端交付、限制与结项判断

本轮确实尝试了原生 Git fetch：`git fetch --no-tags origin refs/heads/v2-file-history01-fix02:refs/remotes/origin/v2-file-history01-fix02`，退出码 128，因无法解析 `github.com` 而 **BLOCKED**；证据在 `file_history01_fix02_closure_native_fetch.log`。不能声称原生远端干净检出通过。源码与测试通过 GitHub API 的 blob/tree 回读核验，报告会补记本轮实现提交及最终分支 HEAD。API 核验不替代原生 clone/fetch。

V03B 八项原生重命名失败仍为 `UNRESOLVED`；Windows 人工可见 GUI/DPI 为 `NOT_RUN`；FILE-CORE03 真实执行继续 `LOCKED`。未访问正式数据库或个人文件，未执行真实重命名，未合并或发布。

截至本轮，FIX02 代码层的两个已授权矛盾事件缺口均有真实 RED→GREEN 与指定回归证据，且未发现本轮新增代码阻断；**FIX02 代码层可以结项，交由总控审查**。本批到此停止，不开始 V2-COVERAGE01 或任何新的文件功能施工。

本轮实现提交（代码与本轮证据）：`f2651a5ef12d4d7e7077a10741bcb49074e64873`；父 SHA：`ef666b3c83ea730d94f27df805ee4ad3b6ddd3d4`；tree SHA：`99d8409ee38b33241190c45a47cc813f5bf90603`。源码 blob：`0033ee6b8e8e6f250c6ba89fdfb33f19f91c738e`；测试 blob：`067d9de3e8ebb3a3ae45a38c933e20f03940040e`。远端 ref 与 commit 回读一致，tree 未截断，16 个变更路径的 blob SHA 均与 tree 匹配；源码、测试和报告 blob SHA 与远端 tree 项匹配，并与本地 `git hash-object --no-filters` 对相应文件字节计算的 SHA 一致。此实现提交为本轮代码最终 SHA。最终报告元数据随后另作报告提交；该报告提交的最终远端完整 HEAD 在最终交付答复中列明。