# 掌灯 V2｜WORKSPACE-CORE01 施工与验证报告

- 日期：2026-11-16
- 分支：`v2-workspace-core01`
- 基线：远端任务书提交 `b0230f0f3a624af6abc48912cb3d8f2e843c8431`
- 范围：V1 工作空间服务的 V2 适配层、隔离 SQLite 配置保存和程序性 Qt 验证。
- 架构状态：本任务不冻结正式 V2 技术架构。

## 交付内容

1. 新增 `v2/app/domain/workspace_core.py`：把 V1 工作空间 DTO 映射为不含路径的只读快照；提供列表、选择、编辑草稿、版本校验、保存、回读和显式丢弃后重读。
2. 新增 `v2/app/workspace_core_bridge.py`：向 QML 暴露受限的工作空间配置属性和方法，并限制 `LocalStore` 只能在创建它的线程中访问。
3. 新增 `v2/app/qml/pages/WorkspaceCorePage.qml`：隔离数据库工作空间列表、名称/说明编辑、版本与草稿状态、只读目标状态、保存并回读、刷新及有确认的丢弃草稿后重读。
4. `main.py` 增加显式 `--dev-isolated-db` 模式。它通过现有 V1 `LocalStore`、`TaskService`、`WorkspaceService` 在 `TemporaryDirectory` 创建两条无目标项的合成工作空间；应用正常退出或 QML 加载失败时关闭数据库并清理临时目录。默认启动仍使用 SHELL01 合成内存状态，不初始化 V1 服务或数据库。
5. 把 SHELL01 使用的 `v2/app/data/shell_fixture.json` 纳入版本控制。该合成 fixture 不含真实路径；此前它受仓库通用 `data/` 忽略规则影响，干净工作树无法执行既有 shell 测试。

本批只保存工作空间名称和说明；稳定目标 ID、类型和安全显示名只读传递，目标路径不进入 V2 DTO、界面状态或测试日志。代码没有调用 V1 启动、授权执行、搜索文件、重命名或打开目录接口，也没有修改 V1 源码。

## 版本并发保护

V1 `WorkspaceService.update_workspace` 没有 `expected_version` 参数。适配层在变更保存前检查 `LocalStore` 连接没有遗留事务，再对同一连接执行 `BEGIN IMMEDIATE`；在写锁内重新读取指定稳定 ID，比较版本、启用状态和目标快照，然后调用 V1 `WorkspaceService.update_workspace`。V1 `LocalStore` 的事务上下文提交后，适配层再通过 V1 服务重新读取并确认版本只增加一次且名称/说明与提交值一致。

自动测试观察到调用 V1 更新服务时该连接仍处于事务中；第二个连接在此期间执行 `BEGIN IMMEDIATE` 被 SQLite 拒绝。由此确认当前 V1 服务会在同一连接上提交适配层持有的事务，且版本检查到写入之间没有第二个 SQLite 写者插入。适配层不提前持有 V1 非重入文件授权互斥锁，避免与 V1 服务自身锁定发生死锁。

如果服务事务行为、数据库模式或 SQLite 写入方式发生改变，必须重新运行此事务合同测试；无法确认原子性时应关闭写入，只保留只读列表和草稿展示。

## 自动化结果

运行环境记录见 [`workspace_core_test_environment.txt`](../app/evidence/workspace_core_test_environment.txt)：Windows 11、Python 3.12.4、PySide6 6.8.3、Qt 6.8.3、SQLite 3.45.3。测试进程未设置 `PYTHONUTF8`；`PYTHONIOENCODING=utf-8` 仅用于保存可读测试输出。Qt 程序性测试单独使用 `QT_QPA_PLATFORM=offscreen`。

| 检查 | 结果 | 证据 |
|---|---:|---|
| V2 全部单元与 QML 测试（含原 SHELL01 16 项） | **35/35 PASS，0 FAIL，0 SKIP** | [`workspace_core_app_tests_final.log`](../app/evidence/workspace_core_app_tests_final.log) |
| V1 `test_sb005b_quick_commands.py` 回归 | **19/19 PASS，0 FAIL** | [`workspace_core_v1_quick_command_regression.log`](../app/evidence/workspace_core_v1_quick_command_regression.log) |
| 原 V09 Python 回归 | **80 项：50 PASS、30 SKIP、0 FAIL** | [`workspace_core_v09_regression.log`](../app/evidence/workspace_core_v09_regression.log) |
| Python 语法编译 | **PASS** | 与本报告同一分支的 `py_compile` 实际退出码为 0 |
| `git diff --check` | **PASS** | 提交前实际退出码为 0 |

### V2 测试覆盖

- 空列表、同名不同 ID 的工作空间、不同名称工作空间、按稳定 ID 选择及重新选择。
- 名称/说明草稿、成功保存与重新读取、关闭后重开隔离库、重复/无变化保存不增加版本、空名称拒绝。
- 记录被删除、停用或被另一连接更新后的旧版本冲突；冲突与保存错误时保留本地草稿。
- SQLite 写入失败、V1 已提交后回报异常时的保守状态；后者要求显式重新读取，避免将未知状态报告为成功。
- V1 目标路径不进入快照；显示名、稳定目标 ID、启用/缺失状态从 V1 服务 DTO 映射。
- `LocalStore` 跨线程访问拒绝；隔离模式工厂只创建位于 `TemporaryDirectory` 的测试数据库和两条空目标合成记录。
- Qt 离屏 `QQuickWindow` 的列表、稳定 ID 选择、名称编辑、保存后版本绑定和 QML 警告检查。

V1 回归用例在临时目录运行；其迁移用例只复制仓库内的合成 V9 SQLite fixture。V09 回归中的 30 项是原测试按 POSIX/Linux 或非 Windows 条件跳过，本轮未将其伪报为通过。

## 界面验收状态

- Qt Quick 程序性离屏检查：**PASS**，验证真实 QML 引擎创建的 `QQuickWindow`、绑定和状态变化。
- Windows 桌面可见窗口、鼠标键盘、窗口缩放及人工业务流程：**NOT_RUN**。本批没有启动可见应用窗口，也没有生成人工验收截图；不能将离屏检查等同于人工 GUI 验收。

## 安全边界与未覆盖范围

- 所有新增持久化测试只使用 Python `TemporaryDirectory` 中的 SQLite 测试库和合成记录；没有打开或迁移 V1 用户库、个人文件或正式数据库。
- 默认 SHELL01 模式未改变；隔离模式需用户显式传 `--dev-isolated-db`，数据库关闭时会清理。
- 未执行程序启动、授权执行、真实目录访问/搜索/重命名、系统级安装或管理员操作。
- 生产 V1 用户数据接入、真实目标编辑/排序、人工 GUI 验收和发布流程都不在本批范围内，仍需后续任务单独施工与验证。
