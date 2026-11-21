# 掌灯 V2 应用外壳（SHELL01）

Windows 11 上用 Python 3.12 与 PySide6 6.8.3 运行：

```powershell
python .\main.py
```

默认模式仅读取 `data/shell_fixture.json` 中的合成数据；编辑、保存、预览和导航状态全部保存在进程内存中，不初始化 V1 服务或数据库。

WORKSPACE-CORE01 隔离开发模式可显式启用：

```powershell
python .\main.py --dev-isolated-db
```

该模式通过 V1 `WorkspaceService`、`TaskService` 与 `LocalStore`，在新建的 `TemporaryDirectory` 中创建 SQLite 测试库和两条不含目标项的合成工作空间。应用关闭时关闭数据库并删除临时目录。该页面只编辑工作空间名称和说明；目标只读显示，不调用启动、授权执行或文件操作接口。不得把真实用户数据库路径传给此模式。

CORE03 计划预览实验必须另外显式启用：

```powershell
python .\main.py --dev-isolated-db --dev-plan-lab
```

`--dev-plan-lab` 单独使用会被拒绝。此组合模式保留前两条空目标工作空间，并增加一个含两个临时占位 `.exe` 文件的合成空间（文件不是可运行程序；一个 V1 预检为 `ready`，另一个通过禁用合成登记目标得到 `blocked`）。目标登记及其测试授权只写入临时 SQLite。

只有用户点击“生成启动前计划”时，V2 才调用 V1 `WorkspaceService.prepare_launch(..., expected_version=...)`。这会写入隔离库 task、run、逐项预检结果和 permission audit，**不是只读查询**。页面只显示白名单状态，不显示原始目标路径、V1 错误文本或 task/run ID。重复点击复用当前未解决预览；“取消计划并核查”、离开工作空间页或正常退出会调用 V1 `WorkspaceService.cancel(run_id)`，并复读 task、run、逐项终态和 `workspace_cancel` 审计。任何核验失败会保留 `UNKNOWN / 需核查` 并封锁新计划，不授权、不执行，也不自动重试取消。

该实验只走配置预检与 V1 取消路径，没有可用的确认执行按钮，不创建 `WorkspaceLaunchRequest`，不调用授权令牌签发、执行请求、程序启动或文件打开。若进程异常崩溃，TemporaryDirectory 随进程退出回收，无法提供崩溃后的持久审计；请勿用于真实数据。

CORE04 在同一个显式隔离实验模式下增加只读“最近任务记录”：只列出当前工作空间最近 20 条；详情通过 V1 `LocalStore` 的 `workspace_run(s)`、`workspace_run_items`、`get_task`、`task_events` 读取。任务审计使用固定参数化 `SELECT ... WHERE task_id = ? ... LIMIT 21`，只读取最多 20 条并检测超限；不调用全局 `permission_audit(limit)` 后再过滤，不向界面暴露审计原因、JSON、路径或完整 task/run ID。V1 审计表没有 task_id 索引，精确过滤查询仍可能扫描审计表，已作为实验性能限制记录。历史刷新与选择不调用 prepare/cancel/approve/execute；task/run 状态、事件版本、逐项、时间与 task 关联审计不能互相佐证时显示“需核查”。

SKILL-CORE01 工作空间技能卡实验必须同时显式启用隔离数据库：

```powershell
python .\main.py --dev-isolated-db --dev-skill-lab
```

此模式只在本次临时目录及 SQLite 中使用固定的合成应用标记、合成目录和技能卡配置。可管理工作空间型技能模板，并在明确确认后仅生成隔离工作空间配置；不会启动目标、工作空间或工作流。退出时受控关闭并清理实验资源。不要传入真实数据库或个人文件；此模式没有经过本批真实可见窗口验收。

在隔离模式中，顶部搜索按钮或 `Ctrl+K` 打开 V1 `QuickCommandService` 的已审核本地目录。输入查询在内存快照中匹配；选择工作空间时先按当前目录和 CORE01 工作空间服务复核稳定 ID 与版本，再进入准确配置。Esc 关闭面板并恢复来源焦点；返回按钮保留本次会话的来源页、查询和所选 ID。搜索到的其它功能只显示目录状态，本批不路由或执行。默认合成模式的 Ctrl+K 面板会明确提示需要隔离模式，不会自行接入 V1 数据库。

自动化检查：

```powershell
python -m unittest discover -s tests -v
```

Qt 冒烟检查在设置 `QT_QPA_PLATFORM=offscreen` 后装载 `QQuickWindow` 并检查页面组件及响应式布局、V1 工作空间列表、稳定 ID 选择及版本保存绑定，以及 Ctrl+K、Esc、方向键、Enter 和返回搜索上下文。这只是离屏程序性检查，不代表真实可见窗口的人工验收。
