# CORE03 施工报告：启动前计划预览与可信状态

日期：2026-11-16
仓库：`w1608489012-star/zhangdeng`
分支：`v2-core03-plan-preview`
基线：`8501ad762a8baebfe98cd97814ba78060b6eea7b`（CORE02 分支远端同步后的 HEAD）

## 完成范围

- 新增 `PlanPreviewAdapter` 和窄 Qt bridge，复用 V1 `WorkspaceService.prepare_launch()`、同一 `TaskService`、`LocalStore`、CORE01 repository/editor；没有复制 SQL、授权规则或目标检查逻辑。
- 在现有工作空间页加入“启动前计划预览”区。只在显式点击“生成启动前计划”时生成计划，按 V1 返回顺序显示各项 `ready` / `blocked` 及安全原因类别；不添加第五页或可用的授权/执行按钮。
- 计划仅在明确的 `--dev-isolated-db --dev-plan-lab` 模式出现。保留原有两条空目标合成工作空间，额外建立一个包含两个临时文本占位 `.exe` 的合成计划空间；一个通过 V1 预检为 `ready`，另一个登记目标已禁用，V1 实际返回 `blocked`。占位文件不是可运行程序，只在 `TemporaryDirectory` 内创建。
- 工作空间草稿不自动保存；预览只针对 CORE01 当前已保存快照和版本，界面明确提示“未保存草稿不在计划中”。稳定 ID、来源页、Ctrl+K 查询和编辑草稿由 CORE01/02 原流程保持。
- 跟踪配置版本、启用状态、目标项和目标授权变化；发现过期状态时标记 `stale` 并要求复核。未解决预览阻止重复创建任务。
- 取消、离开工作空间页和正常退出均调用选定的 V1 `WorkspaceService.cancel(run_id)`。取消后复读 task、run、逐项状态以及 `workspace_cancel` 拒绝审计；无法核实时保持 `UNKNOWN / 需核查`、封锁新计划且不自动重试。V1 生成若发生部分写入后报错，会检查残留，必要时经 V1 取消并验证，或保留未知状态及副作用计数。
- DTO 只含短工作空间 ID、名称、版本、项目顺序/类型/安全显示名、白名单状态和通用原因；不把 `target_path`、原始错误详情、授权对象、完整计划 repr 或 task/run ID 交给 QML。

## 隔离数据库中的实际副作用

本轮在自动化测试使用的独立 `TemporaryDirectory` SQLite 中真实调用 V1 `prepare_launch()`。成功预览会写入：

1. `workspace.launch` task，初始状态 `awaiting_authorization`；
2. `workspace_run`，含工作空间 ID/版本；
3. 按目标顺序写入逐项预检记录（本次合成数据为一个 `ready`、一个 `blocked`）；
4. `workspace_preview` permission audit，决策 `awaiting_user_confirmation`。

合成计划夹具初始化另在该临时库中登记两个测试 application、对应的隔离授权/登记审计，并创建测试工作空间。V1 禁用目标接口同时撤销其隔离授权，因此 V1 对该项实际报告的是授权/权限预检失败；UI 显示安全映射，不伪称为另一种 V1 结果。

取消会真实调用 V1 `cancel(run_id)`，由 V1 写入 `workspace_cancel` denied 审计；随后验证 task 和 run 都是 `cancelled`，结束时间和取消标志有效，逐项是允许的终态且无子任务/请求/运行确认。ready 项转为 `not_attempted`，blocked 项维持 blocked。重复取消只做状态反馈，不重用旧 ID 或再次调用接口。

## 安全边界

- **未调用** `approve_launch(..., user_confirmed=True)`、授权令牌签发、`execute_launch_request()` 或任何应用 launcher。
- **未创建**有效的执行请求对象；未启动占位程序，未打开/修改真实文件、用户目录、真实数据库、剪贴板或窗口。
- 自动化测试将授权执行、执行请求及启动器入口设为失败断言，确认本轮流程不会触达这些入口。
- 仅 `TemporaryDirectory` 中创建/读取合成占位文件和隔离 SQLite；退出时正常清理临时目录。
- 隔离实验数据库是临时库。进程若异常崩溃，不能依赖退出回调形成持久崩溃后审计；重启后临时目录回收，因此无法在事后恢复本轮 task/run 证据。此模式不得用于用户正式数据。
- 默认应用模式不加载 V1 服务/数据库；只有两个显式开发开关同时使用时才加载 CORE03 实验。

## 自动化与回归结果

运行环境：Windows 11 `10.0.26300`，Python 3.12.4，PySide6/Qt 6.8.3，SQLite 3.45.3；使用既有 `.venv-win11-uat`；未设置 `PYTHONUTF8`。Qt Quick 测试使用 `QT_QPA_PLATFORM=offscreen`，所以是离屏程序性检查，不是可见桌面验收。

| 范围 | 结果 | 证据 |
|---|---:|---|
| V2 全量（CORE03 + CORE02 + CORE01 + SHELL01） | PASS，81 项 | `v2/app/evidence/core03_v2_all.log` |
| CORE03 定向适配层与 Qt QML | PASS，21 项 | `core03_tests_final.log` |
| CORE02 回归 | PASS，22 项 | `core02_regression.log` |
| CORE01 回归 | PASS，21 项 | `core01_regression.log` |
| SHELL01 回归 | PASS，17 项 | `shell01_regression.log` |
| V1 快捷命令回归 | PASS，19 项 | `core03_v1_quick_commands.log` |
| V1 `tests/test_v03c.py` 回归 | PASS，32 项 | `core03_v1_v03c_regression.log` |
| V09 隔离实验回归 | PASS，80 项；30 项按 Windows 平台条件跳过 | `core03_v09_regression.log` |
| 默认入口导入隔离探针 | PASS；导入 `main` 未载入 V1 模块 | `core03_default_import_probe.txt` |
| 手工可见窗口/完整 GUI 验收 | **NOT_RUN** | 后续人工验收范围 |

失败复现日志被一并保留：`core03_initial_plan_preview.log`、`core03_plan_preview_qml_round1.log`、`core03_plan_preview_tests_initial_assertion_failure.log`。早期 CORE03 测试揭示取消核验状态反馈断言与未知部分写入摘要不足；实现/断言按持久记录核验及保留副作用计数修正。首次 QML 测试是中文文案包含关系断言与实际文案不一致，修正断言。另一次合并测试期望禁用目标显示“目标已停用”，但 V1 真正返回授权/权限预检失败（禁用接口同时撤销测试授权）；测试已改为验证实际 V1 结果，没有伪造状态。

最终日志统一追加 `EXIT_CODE=0`；V09 的 30 项 skip 原因是该实验的 POSIX-only 文件/crash 检查不适用于 Windows。完整的早期失败日志与各范围最终日志都保存在 `v2/app/evidence/`。

## 未完成/待验收

- 真实可见窗口的人工 GUI 验收仍为 **NOT_RUN**；目前没有报告四页人工切换、鼠标键盘、窗口缩放或视觉显示通过。
- 本轮没有实现真实授权、启动和文件操作；这些功能明确不在 CORE03 范围内。
- 未连接真实用户数据库或真实目标；不存在对正式数据的验收结果。
- 此实现与实验数据库仅用于 CORE03 验证，不构成 V2 技术架构冻结。
