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

自动化检查：

```powershell
python -m unittest discover -s tests -v
```

Qt 冒烟检查在设置 `QT_QPA_PLATFORM=offscreen` 后装载 `QQuickWindow` 并检查页面组件及响应式布局、V1 工作空间列表、稳定 ID 选择及版本保存绑定。这只是离屏程序性检查，不代表真实可见窗口的人工验收。
