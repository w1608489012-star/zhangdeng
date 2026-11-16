# 掌灯 V2｜CORE02-FIX01 版本一致性修复报告

- 日期：2026-11-16
- 分支：`v2-core02-command-nav`
- 修复前 HEAD：`b64af90a46d13eefa3651a61232322a6310a06ab`
- 状态：隔离测试修复；未接入真实用户数据库，不冻结 V2 架构。

## 缺陷复现

`WorkspaceEditor.select_workspace()` 在所选 ID 与请求 ID 相同的时候直接返回成功，没有重新读取 SQLite。若当前编辑器持有 v1、外部连接已保存 v2，命令目录可以返回 v2，而界面仍保留 v1。原导航代码还把这种版本差异描述成“已打开最新配置”。同 ID 的脏草稿也会因为这个短路而跳过外部版本冲突检查。

新增五条回归测试后、修复前实际执行结果为 **5 FAIL**：干净编辑器未读取 v2、脏草稿被错误放行、导航报告成功但仍持有 v1，以及确认到编辑器加载期间升版仍被报告成功。逐项原始断言见 [`core02_fix01_regression_before.log`](../app/evidence/core02_fix01_regression_before.log)。

## 最小修复

1. 对相同工作空间 ID 重新读取当前快照。无脏草稿时装载新快照并更新列表行；不会把旧 v1 状态标成 v2。
2. 同 ID 存在草稿时，先复核数据库快照。版本/目标状态不同则设置 stale、返回失败并明确报告冲突，保留原保存快照和本地草稿；快照未变时也不覆盖草稿。
3. 命令导航在编辑器选中后，再比较编辑器的稳定 ID 与版本是否等于本次确认快照。若数据库在确认和编辑器读取之间再次变化，则拒绝报告导航成功，并刷新结果但保留查询/所选命令上下文。
4. 稳定 ID、查询字符串与来源页保存/恢复逻辑不变；没有新增启动、文件操作或授权调用。
5. 完整测试顺序下，离屏 QML 鼠标测试偶发在 25ms 内尚未创建 ListView 委托。该测试现在轮询事件循环最多 1 秒再判失败；不涉及应用运行逻辑。

修复后五条回归测试为 **5 PASS**，见 [`core02_fix01_regression_after.log`](../app/evidence/core02_fix01_regression_after.log)。

## 回归结果

| 检查 | 结果 | 证据 |
|---|---:|---|
| V2 完整测试集（含 CORE02、CORE01、SHELL01） | **60/60 PASS** | [`core02_fix01_v2_all.log`](../app/evidence/core02_fix01_v2_all.log) |
| CORE02 服务与离屏 QML | **22/22 PASS** | [`core02_fix01_core02_full.log`](../app/evidence/core02_fix01_core02_full.log) |
| CORE01 回归 | **21/21 PASS** | [`core02_fix01_core01.log`](../app/evidence/core02_fix01_core01.log) |
| SHELL01 回归 | **17/17 PASS** | [`core02_fix01_shell01.log`](../app/evidence/core02_fix01_shell01.log) |
| V1 快捷命令回归 | **19/19 PASS** | [`core02_fix01_v1_quick_commands.log`](../app/evidence/core02_fix01_v1_quick_commands.log) |
| Python 语法检查、`git diff --check` | **PASS，退出码 0** | [`core02_fix01_static_checks.log`](../app/evidence/core02_fix01_static_checks.log) |

第一次全量运行曾有一个离屏 QML 结果委托时序失败；原始失败记录 [`core02_fix01_v2_all_initial_failure.log`](../app/evidence/core02_fix01_v2_all_initial_failure.log) 保留，测试等待修正后的全量结果为 60/60。V1 回归第一次调用时 `PYTHONPATH` 误指仓库根目录，出现导入错误；该调用记录在 [`core02_fix01_v1_invocation_setup_error.log`](../app/evidence/core02_fix01_v1_invocation_setup_error.log)，修正为 `src` 后最终结果为 19/19，不计第一次调用为产品测试结果。

环境为 Windows 11、Python 3.12.4、PySide6/Qt 6.8.3、SQLite 3.45.3。`PYTHONUTF8` 未设置；`PYTHONIOENCODING=utf-8` 用于保留可读日志。离屏 QML 自动化设置 `QT_QPA_PLATFORM=offscreen`，没有把它算作真实可见窗口验收。环境细节见 [`core02_fix01_test_environment.txt`](../app/evidence/core02_fix01_test_environment.txt)。

## 安全边界

- 所有 V2 验收数据位于临时隔离 SQLite；没有读取或写入真实用户数据库、个人文件。
- 没有调用真实启动、文件操作或授权执行流程。
- 没有修改 V1 `src/` / main，也未合并 `main`。
- 本批是离屏程序性测试；人工可见 GUI 验收未执行，本报告不将其记为 PASS。
