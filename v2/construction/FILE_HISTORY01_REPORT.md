# 掌灯 V2｜FILE-HISTORY01 / FIX01 只读文件历史交付报告

日期：2026-11-17
仓库：`w1608489012-star/zhangdeng`
施工分支：`v2-file-history01-readonly-audit`
FIX01 开始时 GitHub 远端 HEAD：`de1fe76d916fac7a84914492f223d0e30233d620`，tree：`9375ba2304c8dd347d6d0c54ef60a2e31ca97a43`。

## 本轮修复

审核确认历史列表曾先按 `file.search` / `file.rename` 取最近 21 个任务，再在 Python 中排除不属于本次合成目录的任务。因此无关文件任务可占满窗口，且 `has_more` 使用过滤前计数。

`v2/app/domain/file_task_history.py` 的刷新查询现先将任务与 `file_directories` 按 `target_path = canonical_path` 关联，再以**已登记合成目录的 ID 与规范路径成对参数**筛选，之后按最新时间取最多 21 条。目录数由现有文件搜索适配器限制为最多 20 条；查询值全部通过绑定参数传递。SQLite 查询计划使用现有任务时间索引和目录规范路径唯一索引，结果集有明确 LIMIT，没有把任务表无界物化到 Python。

每条候选仍经原有 Python 归属复核：检查隔离根、完整目录 ID/规范路径、重解析点和 V1 task/plan/event/item/audit 事实。若查询和 Python 复核之间目录归属发生变化，本次列表会清空并提示重试。最多复核 21 条有效归属记录；`has_more` 由经过归属复核的第 21 条有效记录决定，恰好 20 条时为 false。原有事实核验状态机未改动；DTO 未增加路径、完整 ID 或审计正文。

查询计划使用 `idx_tasks_time` 和目录规范路径唯一索引，SQL 参数化且返回候选数固定为 21，不会把任务表无界物化到 Python，也没有执行无索引的表扫描。V1 schema 未为 `tasks.target_path` 建索引，因此极稀疏匹配时 SQLite 可能沿任务时间索引检查较多条目后才找到 21 条归属记录；这是扫描成本上限未由现有 V1 索引保证的性能限制。本批未改 V1 schema 或业务代码，也未在只读刷新中创建索引。

## RED / GREEN 证据

新增四项边界回归。修复前实际结果为 4 项中 2 项失败：25 条较新的未登记目录任务使较早有效记录消失；无有效记录时错误显示 `has_more=true`。有效记录超过 20 条、恰好 20 条的基准用例通过。完整输出见 [`file_history01_fix01_red.log`](../app/evidence/file_history01_fix01_red.log)。修复后四项全部通过，见 [`file_history01_fix01_boundary_green.log`](../app/evidence/file_history01_fix01_boundary_green.log)。

## 测试结果

环境为 Windows 11 build 26300、Python 3.12.4、PySide6 6.8.3；`PYTHONUTF8=0`，QML 程序性检查使用 offscreen/software backend。

| 范围 | 结果 |
|---|---:|
| V2 全量 `python -B -m unittest discover -s v2/app/tests -v` | 195 项：194 通过、1 跳过，退出码 0 |
| FILE-HISTORY01 domain/bridge 定向测试 | 16 项通过 |
| 历史 QML 交互测试 | 1 项通过（offscreen，不是可见 GUI） |
| 既有文件页 QML 回归 | 10 项通过 |
| 产品模式集成回归 | 5 项通过 |
| V1 快捷命令 | 19 项通过 |
| V1 V03C | 32 项通过 |
| V1 V04C | 31 项通过 |
| V1 文件搜索定向 | 6 项：5 通过、1 项因平台不能创建测试符号链接而跳过 |
| V09 | 80 项：50 通过、30 项平台跳过，退出码 0 |
| `python -B -m compileall -q v2/app` / `git diff --check` | 通过，退出码 0 |

完整日志见 `file_history01_fix01_v2_all.log`、`file_history01_fix01_v1_*.log`、`file_history01_fix01_v09.log`；环境、查询计划和静态边界检查见同前缀证据文件。

## 远端树与干净 worktree 验证

GitHub 远端源码提交为 `f7f3912a86b5f505e095d89010c2ba77d070b3f9`，父提交为本轮基线 `de1fe76d916fac7a84914492f223d0e30233d620`，tree SHA 为 `8e2b76e96efd8bdec1f5e4c54724ececbc630d55`。远端递归 tree 读回 1,657 条且 `truncated=false`；本批 22 个变更文件的 blob SHA 全部与本地提交一致。

原生 Git fetch/clone 受当前 Git 凭据助手启动边界阻挡，故无法生成真正由 Git 原生远端 fetch/clone 得到的 checkout。为做等效源码验证，在新目录建立 detached clean worktree：本地提交 `b4b46228975f956cd830d67c2d53ed3f742afa9a` 的 tree SHA 与上述 GitHub 远端提交 tree 完全相同；验证前后工作树均 clean。此结果证明验证的是与远端相同的源码树，**不代表 Git 原生远端检出通过**。

| 干净等效源码树验证 | 结果 | 日志 |
|---|---:|---|
| 导入 `FileTaskHistoryAdapter`、`FileSearchAdapter` | 通过，退出码 0 | `file_history01_fix01_clean_import.log` |
| `--dev-isolated-db --dev-file-lab` 启动初始化与 QML 加载 | 通过，退出码 0；使用临时 SQLite，替换 Qt 事件循环为立即返回，不是可见 GUI 验收 | `file_history01_fix01_clean_filelab_init.log` |
| V2 全量 | 195 项：194 通过、1 跳过，退出码 0 | `file_history01_fix01_clean_v2_all_final.log` |
| V1 快捷命令 / V03C / V04C | 19 / 32 / 31 项通过，退出码均为 0 | `file_history01_fix01_clean_v1_*.log` |
| V1 文件搜索定向 | 6 项：5 通过、1 项因 Windows 符号链接策略跳过，退出码 0 | `file_history01_fix01_clean_v1_file_search.log` |
| V09 回归 | 80 项：50 通过、30 平台跳过，退出码 0 | `file_history01_fix01_clean_v09.log` |
| `compileall` / 提交差异 `git diff HEAD^ HEAD --check` | 均通过，退出码 0 | `file_history01_fix01_clean_compileall.log`、`file_history01_fix01_clean_diff_check.log` |

上述离屏 FILE-LAB 初始化和自动化/QML 测试不是人工可见 Qt GUI 测试；人工可见 GUI 验收仍为 **NOT_RUN**。

## Git 原生远端检出限制

本轮先执行 Git 原生 `fetch`。网络权限获准前第一次因 DNS 无法解析 `github.com` 退出 128；获准本轮网络权限后再次执行，仍因打包 Git 的 `sh.exe` 无法启动 Git Credential Manager（`NtCreateDirectoryObject ... 0xC0000022`），随后终端提示被禁用而退出 128。现有配置 helper 为 `manager`，当前 PATH 没有独立 GCM 或 GitHub CLI。完整脱敏输出与命令见 [`file_history01_fix01_git_native_failure.txt`](../app/evidence/file_history01_fix01_git_native_failure.txt) 及 `file_history01_fix01_git_fetch_attempt.log`。未打印或写出任何凭据，未安装工具，也未提权。

因此本批**不声称 Git 原生远端 fetch/clone 或其干净检出通过**。源码提交通过已连接的 GitHub 仓库接口写入指定分支，并完成上述完整 tree、blob 与 clean worktree 的等效源码核验；原生 Git 凭据助手限制仍是本批未消除的环境限制。完整错误输出见 `file_history01_fix01_git_fetch_attempt.log`，脱敏摘要见 `file_history01_fix01_git_native_failure.txt`。

## 边界与风险

- V1 `main`、`src/` 与原有测试均未修改；只修改 V2 历史适配器、回归测试、证据和本报告。
- 查询和历史浏览只读隔离 SQLite。测试中 V1 搜索、预览、取消仍会在合成库中生成必要任务/审计事实；没有对合成文件执行重命名。
- V03B 八项 Windows 原生重命名执行失败仍为 **UNRESOLVED**，本轮未重跑且未写为通过。人工可见 Qt GUI 验收仍为 **NOT_RUN**。
- 未访问正式数据库、个人文件或目录；未安装系统级工具、未提权；未合并、未发布，未冻结 V2 架构。

## 推送记录

源码与首批 RED/GREEN 证据已推送到指定分支。远端源码提交 SHA：`f7f3912a86b5f505e095d89010c2ba77d070b3f9`；等效源码 tree SHA：`8e2b76e96efd8bdec1f5e4c54724ececbc630d55`。本报告及远端干净验证日志作为后续证据提交；最终分支 HEAD 在完成该证据提交后读回并在交付回复中报告。未获授权做任何合并或发布。
