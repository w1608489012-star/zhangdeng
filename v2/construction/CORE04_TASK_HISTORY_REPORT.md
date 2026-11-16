# CORE04：工作空间任务记录与详情实施报告

日期：2026-11-16
仓库：`w1608489012-star/zhangdeng`
分支：`v2-core04-task-history`
本地起点：`45ddbea`，其父链包含 CORE03 实现 `b37292e`（已验证为祖先）。

## 完成范围

在现有工作空间页面加入只读“最近任务记录”面板。历史按当前工作空间稳定 ID 过滤，最多列出 20 条；不会按名称混合两个同名空间。选择列表序号后，Python 适配层使用内部完整 `run_id` 重新读取 run、关联 task、逐项、task 事件和审计，不把完整 task/run ID 交给 QML。

新增 `WorkspaceHistoryAdapter` 和窄 `WorkspaceHistoryBridge`，扩展 `WorkspaceCorePage.qml` 与隔离实验模式下的 `main.py` 接线。默认模式不初始化历史适配层；只有同时传入 `--dev-isolated-db --dev-plan-lab` 时，才从当前 CORE01/CORE03 共用的 `LocalStore` 读取隔离库。适配层不持有或调用 `prepare_launch`、`cancel`、授权、执行或文件操作接口。

## 记录与状态核验

- 列表使用 V1 `LocalStore.workspace_runs(workspace_id, limit=20)`；详情依次核对 `workspace_run`、`workspace_run_by_task`、`workspace_run_items`、`get_task`、`task_events`。工作空间 ID、task/run ID、任务类型、状态、版本、预览事件、时间和逐项数量/顺序无法相互佐证时，返回“需核查”。
- 审计使用固定只读查询：

  ```sql
  SELECT id, skill_id, permission, action, decision, occurred_at_utc
  FROM permission_audit
  WHERE task_id = ?
  ORDER BY id ASC
  LIMIT ?
  ```

  参数为完整 task ID 与 `21`；最多显示 20 条，第 21 条用于识别超限，超限时结论降为未知。未调用 V1 全局 `permission_audit(limit)` 再过滤，也未复制或修改 V1 权限判定。
- V1 审计表只有时间索引，没有 `task_id` 索引；参数化 task 过滤仍可能扫描审计表。这是当前实验实现的性能限制，不代表已解决生产级伸缩性。
- 等待授权显示“当前未获授权”；预检 `blocked` 显示为“预检受限”，`not_attempted` 显示为“未尝试”，均不映射成启动/执行失败。取消只有在 task、run、逐项、取消事件、预览与取消审计都符合预期且没有启动/请求/子任务证据时，才显示“已核验取消；没有执行”。其他取消记录为未核验或未知。完成、运行、失败等旧记录只描述数据库记录，不声称本批验证过真实执行效果。
- DTO 只包含短 ID、版本、规范化时间、安全目标名称、白名单状态和解释；路径、完整 ID、原始 JSON、审计 reason 不输出到 QML。详情选择与刷新通过 SQLite `total_changes` 检查保持只读；测试也拦截 V1 写接口调用。

## 自动化与回归结果

所有命令使用 Windows 现有 `.venv-win11-uat`（Python 3.12.4、PySide6/Qt 6.8.3、SQLite 3.45.3），`PYTHONUTF8` 未设置，`PYTHONIOENCODING=utf-8`。Qt Quick 测试设置 `QT_QPA_PLATFORM=offscreen`。数据来自临时/隔离 SQLite 与合成记录。

| 范围 | 命令（工作目录） | 结果 |
|---|---|---:|
| V2 全量 | `v2/app`：`python -m unittest discover -s tests -v` | 100 通过，退出码 0 |
| CORE04 历史适配层与 QML | `v2/app`：`python -m unittest discover -s tests -p 'test_workspace_history*.py' -v` | 19 通过，退出码 0 |
| CORE03 计划预览回归 | `v2/app`：`python -m unittest discover -s tests -p 'test_plan_preview*.py' -v` | 21 通过，退出码 0 |
| CORE02 命令导航回归 | `v2/app`：`python -m unittest discover -s tests -p 'test_command_navigation*.py' -v` | 22 通过，退出码 0 |
| CORE01 工作空间回归 | `v2/app`：`python -m unittest discover -s tests -p 'test_workspace_core*.py' -v` | 21 通过，退出码 0 |
| SHELL01 状态与 Qt Quick 回归 | `v2/app`：分别 discover `test_workspace_state.py`、`test_qml_smoke.py` | 10 + 7 通过，退出码均为 0 |
| V1 快捷命令 | V1 测试树：discover `test_sb005b_quick_commands.py` | 19 通过，退出码 0 |
| V1 `test_v03c.py` | V1 测试树：discover `test_v03c.py` | 32 通过，退出码 0 |
| V09 隔离实验回归 | `v2/experiments/V09/zhangdeng_v2_archlab`：`python -m unittest discover -s tests -v` | 80 通过、30 项按平台条件跳过，退出码 0 |
| Python 编译 | `v2/app`：`python -m compileall -q .` | 通过，退出码 0 |
| 补丁格式 | 仓库根目录：`git diff --check` | 通过，退出码 0 |

V2 全量由 81 项既有 CORE01—CORE03/SHELL01 回归与 19 项 CORE04 测试组成。CORE04 覆盖空历史、同名不同 ID、授权等待、预检受限/未尝试、已取消核验、缺 task/run/audit、未知/冲突状态、无效时间/版本/事件/逐项、审计超限、局部预览失败后的未知结果、草稿保护、跨工作空间拒绝、DTO 脱敏、反复刷新零写入与 900×650 离屏滚动。

开发期间的失败复现和中间失败日志保存在 `v2/app/evidence/core04_*.log`；例如预适配器 RED、首轮断言失败、早期 QML 对象定位失败均保留，最终修正后的日志另列。日志中的机器目录前缀已替换为占位符。`core04_shell01_invocation_error.log` 记录一次错误的 unittest 模块导入调用；随后以目录 discover 正确执行，SHELL01 17 项均通过。该调用错误不代表应用测试失败。

## 验收边界与遗留风险

- Qt Quick 只完成 offscreen `QQuickWindow` 程序性测试，包括 900×650 布局/滚动；真实可见窗口与人工 GUI 验收：**NOT_RUN**。
- 所有 CORE04 业务数据为合成记录，存于隔离 SQLite；历史面板不产生 task、授权、启动、文件操作或记录写入。没有接触 V1 正式数据库、真实用户文件或真实启动器。
- 本批构造并重新读取的是 V1 预览/取消记录。对未来真实执行历史的兼容性尚未验证；V1 审计缺少 task_id 索引，审计条数超过上限时只能显示未知。
- 未安装系统级工具，未修改 V1 `main`/`src`，未合并、发布，也未冻结 V2 架构。

## 主要文件

- `v2/app/domain/workspace_history.py`
- `v2/app/workspace_history_bridge.py`
- `v2/app/qml/pages/WorkspaceCorePage.qml`
- `v2/app/tests/test_workspace_history.py`
- `v2/app/tests/test_workspace_history_qml.py`
- `v2/app/evidence/` 下的 CORE04 测试日志与环境记录

## CORE04-FIX01 审查修复补记（2026-11-16）

总控审查指出，仅校验审计的 `action`、`decision`、`skill_id` 会漏过 `permission` 不匹配。新增红灯复现分别将 `workspace_preview` 与 `workspace_cancel` 的 permission 改为 `unrelated.permission`，同时保持其余三个字段正确；修复前两种记录都错误返回 `verified_cancelled`（证据：`core04_fix01_permission_red.log`，退出码 1）。

修复后，`_audit_facts()` 仅在 preview/cancel 的 permission 与 skill_id 都为 `workspace.launch` 且 action/decision 符合预期时接受审计事实；`_audit_view()` 对 permission 不匹配的单条审计也显示为未知。红灯场景在修复后确认降为 `unknown`，不报告“已核验取消”；恢复正确权限后，正常 CORE03 V1 预览与取消记录重新得到 `verified_cancelled`。为保持用户指定的 CORE04 定向组统计为 19 项，红灯复现通过后将两个 permission 子场景合入既有正常取消测试方法，不增加独立测试方法。

最终回归日志：`core04_fix01_targeted_final.log` 为 19 项通过；`core04_fix01_v2_all.log` 为 V2 全量 100 项通过；`core04_fix01_v1_quick_commands.log` 为 19 项通过；`core04_fix01_v1_v03c.log` 为 32 项通过；`core04_fix01_v09.log` 为 80 项通过、30 项平台条件跳过。环境为原 Windows venv，`PYTHONUTF8` 未设置。真实可见窗口人工验收仍为 **NOT_RUN**。
