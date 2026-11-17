# INTEGRATION-FIX01 施工报告

日期：2026-11-17

分支：`v2-integration-fix01`

范围：修复集成审计 IA-01 与 IA-02；仅使用合成工作空间和隔离临时 SQLite。

## 实施结果

### IA-01：统一计划守卫

- 新增 `v2/app/domain/workspace_coordination.py`，由工作空间列表与 Ctrl+K 导航共用同一协调器。待授权、stale 和 UNKNOWN 状态均阻止切换；守卫不隐式取消计划，不改选中 ID，也不丢弃草稿或搜索上下文。
- `WorkspaceCoreBridge` 与 `CommandNavigation` 在隔离计划实验模式接入该守卫。导航仍执行原有稳定 ID 和版本复核；编辑器拒绝切换时，Ctrl+K 不报告导航成功，并保留查询与来源页。
- `PlanPreviewAdapter` 记录计划所属稳定 ID。取消经验证或明确失败且无残留记录后，切换成功才清除该工作空间的终态预览；已持久化的任务历史不删除。未知或待处理计划继续阻止切换。

### IA-02：计划变更后的历史同步

- 显式生成或取消经共享协调器执行。通过 SQLite `total_changes` 判断本次操作是否产生数据库写入；只有写入发生时，才立即对当前稳定 ID 调用只读历史刷新。无写入的重复生成不会额外读取历史。
- 部分写入或取消结果未知时仍触发历史读取，使 CORE04 显示持久化的 UNKNOWN / 待核查状态；刷新接口不执行授权、取消或其他写操作。
- 工作空间页每次进入都按当前稳定 ID 读取历史。页面内只在工作空间 ID 实际变化时更换历史范围，编辑器状态信号和按键不会触发多余刷新。变更 ID 时历史适配器直接切换范围后读取一次，避免嵌套刷新。

## RED / GREEN 证据

先添加服务层与离屏 Qt Quick 跨模块测试，再运行基线复现：

- [服务层 RED：5 项失败](../app/evidence/integration_fix01_red_service.log)：覆盖列表与 Ctrl+K 守卫、UNKNOWN 阻断、终态预览隔离及生成/取消后历史同步。
- [QML RED：3 项失败](../app/evidence/integration_fix01_red_qml.log)：实际离屏 `QQuickWindow` 测试证明列表、Ctrl+K 和历史自动同步缺陷。
- 初次 V2 全量也捕获了本次集成引入的命名遮蔽回归（5 errors、2 failures）；修复为独立导航布尔变量后重新运行全量通过：[修复前全量](../app/evidence/integration_fix01_v2_all.log)、[修复后全量](../app/evidence/integration_fix01_v2_all_final.log)。
- [服务层 GREEN：6 项通过](../app/evidence/integration_fix01_green_service_final.log)、[QML GREEN：4 项通过](../app/evidence/integration_fix01_green_qml_final.log)。新旧 Ctrl+K 路径另有 [22 项导航回归日志](../app/evidence/integration_fix01_command_nav_green.log)。

早期夹具清理错误和 Qt 鼠标事件试验记录没有作为最终 RED 证据；最终 RED 日志来自已清理夹具和可运行的 QML harness。日志中的本地路径和合成 UUID 已脱敏，测试断言与结果保留。

## 测试结果

运行环境与隔离说明见 [测试环境记录](../app/evidence/integration_fix01_test_environment.txt)。

| 范围 | 结果 | 证据 |
|---|---:|---|
| V2 全量 | 110 passed | [最终全量日志](../app/evidence/integration_fix01_v2_all_final.log) |
| CORE01 工作空间 | 21 passed | [日志](../app/evidence/integration_fix01_core01_final.log) |
| CORE02 Ctrl+K 导航 | 22 passed | [日志](../app/evidence/integration_fix01_core02_final.log) |
| CORE03 计划预览 | 21 passed | [日志](../app/evidence/integration_fix01_core03_final.log) |
| CORE04 历史 | 19 passed | [日志](../app/evidence/integration_fix01_core04_final.log) |
| INTEGRATION 跨模块服务与 QML | 10 passed | [日志](../app/evidence/integration_fix01_integration_final.log) |
| V1 快捷命令回归 | 19 passed | [日志](../app/evidence/integration_fix01_v1_quick_commands.log) |
| V1 V03C 回归 | 32 passed | [日志](../app/evidence/integration_fix01_v1_v03c.log) |
| V09 隔离实验回归 | 80 项运行，50 passed、30 skipped | [日志](../app/evidence/integration_fix01_v09.log) |

V09 的 30 项跳过是测试自身声明的 Windows / POSIX 平台限制；未计为通过。`compileall` 和 `git diff --check` 均通过。核心测试在 Windows Python 3.12.4、PySide6 / Qt 6.8.3、SQLite 3.45.3 下运行；自动化 QML 测试使用 `QT_QPA_PLATFORM=offscreen`，`PYTHONUTF8` 未设置。

## 安全边界与验收状态

- 没有修改 V1 源码或 V1 main；没有连接正式数据库、读取个人文件、触发真实启动或授权。计划预览的任务、运行、审计写入只发生在合成数据使用的临时隔离 SQLite；历史同步为只读。
- 自动化 QML 检查是离屏程序性测试，不等同于可见窗口人工验收。人工 GUI 验收：**NOT_RUN**。
- 未合并、未发布、未冻结 V2 技术架构。

## 提交

本报告与源码、测试和证据提交到 `v2-integration-fix01`；本轮提交 SHA 以完成消息和远端分支 HEAD 为准。
