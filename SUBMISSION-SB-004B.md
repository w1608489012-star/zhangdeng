# SB-004B 候审提交说明

基线包：`SB-004A-FIX-01`，SHA-256 `74e66941874e95cfdaeea8b82253178a34da402defcafa759fbc6fcd3da2d6c8`。数据库从 SQLite schema v7 迁移至 v8。

## 交付范围

本提交在 SB-004A-FIX-01 基线上添加本地持久化工作流引擎。范围限于结构化工作流、只读设备 / 工作空间检查、本地提醒与记录、人工审批，以及经授权工作空间启动；没有启动 SB-004C 或新增其他批次功能。

核心路径为：工作流预览 → 版本绑定确认 → SQLite 创建运行快照 → 原子领取步骤 → 执行已审核内置步骤 → 在工作空间启动前创建人工审批检查点 → 重启后恢复或标记结果未知 → 写入逐步骤审计。

## 新增和修改模块

- `src/super_brain/workflow.py`：严格定义验证、版本化配置、运行快照、跨进程步骤领取、审批一次性消费、恢复检查和逐步骤活动记录。
- `src/super_brain/workflow_gui.py`：中文定义 / 运行 / 审批界面。编辑用严格 JSON 字段白名单，查看完整计划，显示当前步骤、未知结果和本地提醒；GUI 每 5 秒轻量刷新，不等待工作线程。
- `src/super_brain/workflow_examples.py`：提供两个真实内置步骤组合的离线示例，以及一个按现有工作空间生成的审批示例。
- `src/super_brain/storage.py`：SQLite schema v8 事务迁移和工作流表定义；保留 v7 历史，并兼容原自动化动作列的既有 CHECK。
- `src/super_brain/skills.py`：登记离线技能 `workflow.engine`，权限声明为 `workflow.execute`；确定性命令仅用于查找该内置技能，不解析任意用户文本为命令。
- `src/super_brain/automation_rules.py`、`automation_rules_gui.py`：支持“启动指定工作流”的本地自动化动作。规则保存工作流版本，依赖原规则触发和授权关口，运行实例以规则运行 ID 去重。
- `src/super_brain/app.py`：启动时执行孤立运行恢复并重新提交已持久化队列；关闭窗口时停止接受新任务，保留 DB 连接直到已接受后台任务收尾；没有关闭期间同步等待 Future。
- `src/super_brain/__init__.py`、`pyproject.toml`：项目版本从 `0.4.0` 提升至 `0.4.1`，包说明更新为含持久化工作流的 SB-004B。
- `tests/test_workflow.py`：26 项新增工作流专项测试，覆盖迁移、并发、审批、撤权、恢复和 UI / 离线架构约束。
- 原有 `tests/test_v02.py`、`test_v03a.py`、`test_v03b.py`、`test_v03c.py` 和 `test_v04a.py` 保留测试用例，仅将现行 schema 断言升级为 v8；旧 schema 夹具明确继续构造旧版本布局。
- `README.md`、`WORKFLOW-FORMAT-SB-004B.md`、`TEST-RESULTS-SB-004B.md`：使用、定义、接口、风险和测试材料。

运行依赖继续仅为 Python 标准库（Python 3.10+，含 Tkinter 和 SQLite）；没有新增第三方依赖、网络服务、定时服务或大模型。`requirements-build.txt` 中的 PyInstaller 是既有可选构建期依赖，不参与运行。

## 执行所有权与审批

运行实例由唯一 `run_id` 标识；每个步骤显式保存 `workflow_version`、`run_id`、步骤 ID 与顺序、状态、owner identity / generation、执行者身份、开始 / 结束时间、尝试次数、结果、失败原因及验证状态。

SQLite `BEGIN IMMEDIATE` 事务领取运行和下一步骤。运行状态、执行者 ID 和 owner generation 在各个执行提交点复核；写成功状态必须同时满足数据库 owner、generation、步骤状态和执行者锁有效。不同进程不会因分别构造服务实例而重复领取同一步骤。`WorkerFileLock` 每个执行者使用 OS 文件锁，进程异常退出时由 OS 释放；恢复只处理能够证明 owner 已退出的记录。

等待人工审批时，运行记录转为 `awaiting_approval`，持久化审批目标、所需权限、定义 / 计划版本摘要、创建与到期时间，并释放当前执行锁和工作线程。批准、拒绝、取消和到期均有数据库状态；同一审批不可消费两次。批准后实际启动前，重新生成 WorkspaceService 预览并检查底层当前权限；目标或权限变化会废止旧审批并创建新待审批计划。

经授权启动仍通过已有 `WorkspaceService`、应用 / 目录 `PermissionService`、任务和一次性启动权限。工作流不替代或扩大底层授权。其它本地工作流步骤由受审内置 `workflow.engine` 调用，不是同进程安全沙箱。

## SQLite v7 → v8

在现有 v7 schema 上使用原连接和一个迁移事务追加工作流定义、配置事件、版本、运行、步骤、审批、运行事件和活动表及索引。v8 还向 `automation_rules`、`automation_runs` 增加 `action_type_v8` 并从旧 `action_type` 回填。v7 的旧动作列具有封闭 CHECK，直接扩展会要求重建 / 复制旧表；追加实际动作列既保持原列和所有旧记录，也能精确保留新 `start_workflow` 动作类型。

迁移失败时 SQLite 事务回滚，`user_version` 保持 v7；测试注入迁移失败并检查新增工作流表 / 列不存在、旧历史数据仍可读取。成功测试使用由既有 v1→v7 migration routines 创建的真实 v7 表结构，并在迁移前写入采样、健康问题、应用及权限、目录授权、工作空间 / 收藏、文件重命名计划和自动化规则 / 运行，迁移后逐项比对。该数据库来自隔离临时目录，不是用户的目标机器数据库。

## 演示步骤

1. Windows 运行说明：在项目根目录用 PowerShell 设置 `$env:PYTHONPATH = "$PWD\src"`，再运行 `py -3 -m super_brain`。本提交环境为 Linux，Windows GUI 没有实际运行。
2. 打开“持久化工作流中心”，选择“创建两个内置示例”。两个样例创建时均保持停用。
3. 选择“设备健康巡查”，检查按序的设备状态、诊断摘要、执行摘要步骤；启用并确认 v1，再点“预览并运行”，核对版本化计划后确认。查看逐步骤状态、本地活动和执行历史。
4. 选择“健康巡查并记录本地跟进”，观察本地事件正文在运行详情中显示，并能在 `workflow_activities` 通过 `run_id` 查到。正文由用户定义并留在本地；不要写入密码或令牌。
5. 如已配置现有工作空间，可从“新建”编辑器使用 `workspace_check`、`authorized_targets_check`、`approval`、紧邻的 `workspace_launch` 和 `execution_summary`。运行停在完整目标 / 权限审批页；演示执行前核对路径，批准后仍走原 WorkspaceService 关口。
6. 关闭并重新打开程序。等待审批的运行仍显示待审批；排队运行从数据库恢复；已完成运行不会重复执行。结果未知的工作空间启动要求人工复核。

可直接复制的完整定义见 [`WORKFLOW-FORMAT-SB-004B.md`](WORKFLOW-FORMAT-SB-004B.md)。

## 已知限制与风险

- **Windows 未验证**：当前环境为 Linux x86_64 / Python 3.12.14；没有 Windows 11 环境。Tkinter 可导入但没有图形显示设备，未完成 GUI 实机、Windows 进程启动、断网、NTFS 和性能测量。测试替身不能算作 Windows 实测。
- **外部动作语义**：SQLite 与外部程序启动不能原子提交。崩溃窗口内无法确定外部程序是否已启动时标记 `needs_review`，不会自动重启；用户需实际检查后人工处理。系统不宣称对外部动作提供严格 exactly-once。
- **无通用工作流代码**：只支持文档列出的固定内置步骤；不支持循环、条件分支、通用表达式、第三方技能、文件批量改名 / 搬移 / 删除或剪贴板访问。
- **不是安全沙箱**：内置 Python 步骤仍在同一应用进程运行。统一技能 / 工作流授权、SQLite 所有权和底层任务权限降低误调用风险，但不能隔离已受审内置代码的任意进程行为。
- **运行时限**：活动工作流最多 4 条，同一手动工作流只能有一个活动实例；只读恢复重试最多 2 次，避免无界并发和重试。
- **数据保留**：不自动删除工作流、审批和运行历史；长期运行会增长数据库。用户应按现有本地备份方式备份整个数据目录；本批未添加自动清理。
- **用户输入正文**：用户定义的提醒和本地事件内容会保存到工作流定义及本地活动表，且在 UI 显示。程序不会读取系统密码、令牌或剪贴板，但不能判定用户手工键入的任意内容是否为机密。

本提交仅供总控独立复验，不代表工程验收 PASS，不授权 SB-004C 或后续批次。
