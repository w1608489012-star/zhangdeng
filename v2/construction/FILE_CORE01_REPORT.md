# FILE-CORE01 施工与验收报告

日期：2026-11-17
分支：`v2-file-core01-readonly-search`
范围：V2 临时隔离实验；没有修改 V1 `main`、`src/` 或正式数据库。

## 交付完整性更正（FILE-CORE01-FIX01）

先前提交 `3b0e4af9bd098439855712d2c7aeac7d281ef60f` 中，`v2/app/domain/file_search.py` 实际只有一个换行符。该提交后的测试证据不足以证明远端提交包含适配器源码；本报告中的原始实现测试结果由干净远端检出重新验证，完整性修复与归因见 [`FILE_CORE01_FIX01_REPORT.md`](FILE_CORE01_FIX01_REPORT.md)。

## 已完成

- 增加显式 `--dev-file-lab` 入口。它必须与 `--dev-isolated-db` 一起使用，并与 `--dev-plan-lab` 互斥。默认合成模式、普通隔离数据库模式和计划实验模式不会启用文件扫描或导入文件搜索适配器。
- 在该模式自己的 `TemporaryDirectory` 中生成合成目录和虚构文件，并使用同一个 V1 `LocalStore`、`TaskService` 登记搜索授权。授权登记和样例创建只发生于显式实验初始化。
- 新增 Python 搜索适配层和窄 Qt bridge，复用 V1 `prepare_file_search()`、`execute_file_search_and_audit()`、V1 worker claim/终结及任务事件。仅显式点击搜索或翻页才创建临时任务与权限审计；输入条件、目录刷新、浏览结果和切页不会提交搜索。
- 界面可选择合成目录、输入关键词和扩展名、搜索、查看安全结果、分页及请求取消；显示授权状态、范围、命中/扫描数、链接跳过数、错误数、截断和任务状态。空结果只描述当前授权目录范围，不表示其它目录不存在匹配项。
- V1 在准备前检查授权，worker claim 再次核查授权、目录身份和请求状态；显示结果前复核目录 ID、授权、完成事件、请求与执行审计以及持久化结果。状态不一致时清除结果并报告需核查，不伪报成功。
- Qt DTO 只提供合成目录序号、文件名、根内相对路径、扩展名和元数据。绝对路径、完整任务 ID、授权对象、原始错误文本和审计 JSON 不进入 QML。搜索不读取文件正文，也没有打开、重命名或执行入口。
- 使用单一 worker、Qt 主线程定时轮询和取消事件。取消只有在 V1 持久化 `cancelled` 终态及对应事件可核验后才显示为已取消。V1 对排队文件搜索没有安全取消接口；`SchedulingWait` 会保持为 pending/需核查，不自动重试，也不重复使用授权。退出时先请求取消并等待 worker 结束，再关闭 SQLite 和临时目录。

## RED / GREEN 与自动化结果

| 检查 | 结果 | 证据 |
|---|---|---|
| 原占位页 UI 合同 RED | 按预期失败：原页面缺少显式搜索控件；预期退出码 1 | `v2/app/evidence/file_core01_red_ui_contract.log` |
| FILE-CORE01 定向测试 | 27 项，退出码 0，`OK (skipped=1)` | `v2/app/evidence/file_core01_targeted_command_run.log` |
| V2 全量 | 152 项，退出码 0，`OK (skipped=1)`；此前 128 项基线保留 | `v2/app/evidence/file_core01_v2_all_green.log` |
| V2 首轮全量 | 1 项既有 Ctrl+K QML 测试受测试引擎延迟销毁影响而失败；修正测试清理后全量复跑通过 | `v2/app/evidence/file_core01_v2_all_initial_failure.log` |
| V1 快捷命令 | 19 项通过，退出码 0 | `v2/app/evidence/file_core01_v1_quick_commands.log` |
| V1 V03C | 32 项通过（含 V1 文件搜索 worker 回归），退出码 0 | `v2/app/evidence/file_core01_v1_v03c.log` |
| V1 V04C | 31 项通过（含排队等待回归），退出码 0 | `v2/app/evidence/file_core01_v1_v04c_file_scheduling.log` |
| V1 文件搜索定向回归 | 6 项，5 项通过、1 项因隔离策略不允许创建符号链接而跳过；退出码 0 | `v2/app/evidence/file_core01_v1_file_search.log` |
| V1 较宽 V03B 回归 | 38 项中 8 项失败、5 项跳过，退出码 1。失败集中在该套件的 V1 重命名用例，出现结果数量和目标存在性断言失败；其中一项记录了无效句柄。共同根因未确认。跳过项为隔离卷不允许的大小写属性、符号链接或硬链接操作。未修改 V1 代码 | `v2/app/evidence/file_core01_v1_v03b_broader_regression_sanitized.log` |
| V09 回归 | 80 项，50 项通过、30 项按 Windows 平台条件跳过；退出码 0 | `v2/app/evidence/file_core01_v09_regression.log` |
| `compileall` / `git diff --check` | 均退出码 0 | `v2/app/evidence/file_core01_static_checks.log` |

完整执行命令与测试环境见 `v2/app/evidence/file_core01_test_commands.txt`、`v2/app/evidence/file_core01_test_environment.txt`。测试未设置 `PYTHONUTF8=1`。V2 Qt 测试使用 `QT_QPA_PLATFORM=offscreen` 和 `QT_QUICK_BACKEND=software`，属于程序性检查，不是可见窗口验收。

## 数据影响与边界

本轮合成文件由程序创建在专属临时目录内。显式搜索只读取授权范围中的文件名和元数据，不修改被搜索目标；它会在同一隔离临时 SQLite 写入任务状态和权限审计，因此不能称作“无数据库副作用的查询”。V1 正式数据库、真实用户目录和真实文件均未接入。

## 未完成与限制

- 正式桌面可见窗口、人工 GUI、真实目录、DPI 和完整 43 项界面验收均为 **NOT_RUN**。QML 鼠标、键盘、取消和 900×650 / 1366×768 滚动检查只在 offscreen 自动化中执行。
- 文件内容读取、打开、重命名、移动、执行、正式数据库接入和任意目录选择均未实现。
- V1 排队搜索没有安全取消接口；任务仍处于 pending 时，本页面保留待核查状态并禁止自动重试。符号链接定向用例因 Windows 隔离策略跳过。
- 较宽 V03B 的重命名回归未通过，失败结果保留且共同根因未确认；测试属于本轮禁用的重命名范围，未修改 V1 业务代码。该结果不影响文件搜索定向用例与 V2 全量结果，但仍是本批 V1 回归的已知失败。

本次只实现临时文件搜索纵切，不构成正式文件工具接入、发布许可或 V2 技术架构冻结。
