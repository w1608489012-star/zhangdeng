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

修改核验逻辑前，新增的合同测试运行 **26 项，21 通过、5 失败**。失败真实复现了完成搜索记录混入取消/失败/执行门拒绝事件后仍显示 `verified`，以及取消/待确认重命名记录混入不可能后续事件后仍可能被认可。原始失败输出保存在 `v2/app/evidence/file_history01_fix02_red.log`。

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

完整命令输出按对应文件名保存在 `v2/app/evidence/file_history01_fix02_*.log`。跳过项保持原状态，不折算为通过。任务书给定 V2 基线为 195 项；本次新增合同测试后实际运行 207 项，未减少原基线。

## 远端核验与工作树

Git 原生远端 fetch 已实际尝试，但环境 DNS 无法解析 `github.com`，退出码 128；因此：**`NATIVE_REMOTE_CHECKOUT_NOT_RUN / BLOCKED`**。原始错误保存在 `file_history01_fix02_native_fetch.log`。不得将等效核对称作原生远端干净检出。

此前通过 GitHub API 读回指定分支 HEAD、commit、tree 与基线 blob，确认施工开始前任务分支在指定源 tree 上仅增加任务书。推送后将再次从 GitHub 读取本批 commit、tree、源码/测试/报告及日志 blob；这些 API 对象核验仅证明远端提交内容，不替代原生 clone/fetch。

交付前代码提交 SHA、父 SHA、tree SHA、源码 blob SHA、测试 blob SHA 和最终分支 HEAD 将在推送后填入本报告（如需报告更新，将以报告提交记录最终交付 HEAD）。

## 安全边界与未完成项

- 测试只使用隔离 SQLite 与合成 FILE-LAB 夹具；不访问正式数据库或真实个人文件，不执行真实重命名。预览/取消相关验证只作用于合成样本。
- V1 `main`、`src/` 与原有测试未修改。
- V03B 八项 Windows 原生重命名失败仍为 `UNRESOLVED`；本批未修复 V1 `RootDirectory`，未启动 FILE-CORE03。
- Windows 11 人工可见 GUI / DPI 验收为 `NOT_RUN`；离屏 QML 测试不作为可见界面证据。
- 原生 Git 远端干净检出为 `BLOCKED`，原因是当前执行环境 DNS 故障；API tree/blob 内容核对不能替代该检查。

交付后由总控进行独立审查。本批未合并、发布或冻结 V2 架构。
