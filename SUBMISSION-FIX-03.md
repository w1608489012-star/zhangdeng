# SB-003A-FIX-03 整改提交

## 变更范围

本轮仅修复已指定的权限复核、重复执行和历史证据降级问题，并补充相应回归测试；未启动 SB-003B、SB-003C 或 V0.4，未增加运行依赖、网络功能或系统修改。

- `tasking.py`：批准后的任务保持“待执行”，工作线程领取时才进入“运行中”。GUI 对技能状态、应用授权、应用登记与任务取消的变更使用同一个任务服务锁，与执行领取建立明确的先后顺序。
- `permissions.py`：工作线程使用独立 SQLite 连接和 `BEGIN IMMEDIATE`，再次校验任务状态、批准状态、技能启用与权限声明、应用目标和实际授权、路径及可执行文件指纹。通过后在同一事务中原子消费一次性启动标记并记录审计，之后才调用启动器。
- `storage.py`：SQLite schema 从 V0.3A 的版本 3 事务升级到版本 4，新增可空的 `tasks.execution_attempted_at_utc`。迁移失败会回滚新增列与版本号。异常退出恢复会取消尚未领取的已批准任务；已领取任务记为启动结果未知，不自动重试。
- `resource_policy.py`：异常证据在解析后仅使用已验证的数值；证据损坏、缺字段、类型错误或查询失败时返回“未知”。历史记录不删除、不改写，单条坏记录不会中止诊断或任务预览。
- `app.py`：GUI 状态变更统一走任务服务；后台完成轮询反映数据库实际状态，不把隐藏按钮作为权限控制。
- `tests/test_v03a.py`：增加执行前撤销/停用/目标变化/任务状态变化、双服务并发提交、损坏证据隔离、v3→v4 成功迁移与失败回滚测试。

## 技能权限与一次性授权接口

内置技能清单仅声明用途和所需权限，不构成运行授权。`PermissionService.issue_application_launch()` 在用户确认后生成本次请求；`TaskService.execute_launch_request()` 是生产执行入口；执行线程调用 `PermissionService.claim_application_launch()` 在数据库中重新核对并一次性领取。实际应用目标必须与预览时的授权、登记路径及文件身份一致。校验失败会拒绝启动并保存任务/权限审计；重复请求会记录 `duplicate_submission` 拒绝事件。

应用启动器仅在统一权限关口成功后调用。当前实现是受审核的内置技能及统一调用路径，不是安全沙箱，也不提供同一 Python 进程中技能的独立隔离。

## 自动化闭环演示

在开发环境运行 `PYTHONPATH=src python -m unittest tests.test_v03a.TaskExecutionTests.test_preview_requires_this_run_confirmation_and_records_process_distinction -v` 可查看预览、确认与记录的调用流程；该测试使用临时 `.exe` 文件和启动器替身，不会启动真实应用。

权限和一次性执行回归：

```text
test_permission_revoked_after_approval_stops_before_launcher
test_skill_disabled_after_approval_stops_before_launcher
test_executable_replaced_after_approval_stops_before_launcher
test_changed_task_state_after_approval_stops_before_launcher
test_concurrent_duplicate_submission_launches_at_most_once
test_restart_recovers_pending_confirmation_and_running_task_without_guessing
```

并发用例使用两个独立 `TaskService` 实例共享同一 SQLite 文件；第一个启动器被阻塞时提交第二个相同授权请求，数据库一次性标记拒绝第二次调用。恢复用例确认待领取任务不会启动、已领取的未知结果任务不会被重试。

## 验证环境与结果

- 环境：Linux x86_64，Python 3.12.14；非 Windows 11。
- 完整回归命令：`PYTHONPATH=src python -m unittest discover -s tests -q`。
- 最终结果：**59 项通过，0 失败，0 错误**。
- 编译检查：`python -m py_compile src/super_brain/*.py tests/*.py run_super_brain.py`，通过。
- 自动化输入和启动器为模拟数据/替身；无网络请求，也未启动真实 Windows 应用。
- 四项执行前状态变化复现分别由上述撤销、停用、目标文件变化和任务状态变化用例覆盖。施工令未附独立复现测试脚本，因此未声称运行了总控未提供的独立脚本。
- Windows 实机、断网 GUI、性能和真实应用启动：**未完成**。本轮不安排 Windows 实机测试。

SQLite 直接连接的测试均使用关闭上下文；`LocalStore` 测试实例由 `finally` 或测试清理关闭。迁移测试覆盖 v2→当前版本保留旧监测/健康历史、v3→v4 保留任务与历史、v3→v4 注入失败回滚。

## 已知限制

- 由于没有 Windows 环境，无法验证 Windows GUI 交互、系统 API、目标应用实际启动或 Windows 文件身份检查。
- 执行领取到调用系统启动 API 之间仍存在普通进程调度间隔。应用配置/授权变更通过同一 `TaskService` 锁线性化；SQLite 标记确保一次性调用。该结构不是抵御同用户恶意进程的安全隔离。
- 启动器返回的进程状态只按现有有界观察逻辑记录；启动请求已提交和程序确认运行仍是不同结果。
- 总控要求的独立四项复现说明未随本轮令文提供；提交中通过四项明确列出的等价回归覆盖。

## 归档

- 源码归档：`/workspace/super-brain-v0.3a-fix-03-source.zip`
- SHA-256：见同目录 `super-brain-v0.3a-fix-03-source.zip.sha256`
- 归档不包含 `.git`、Python 缓存、虚拟环境或构建产物。

本提交交总控复验。Cloud 不宣告验收通过；完成提交后停止 SB-003A 施工。
