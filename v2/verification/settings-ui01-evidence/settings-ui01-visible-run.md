# SETTINGS-UI01 可见窗口运行记录

运行环境：Windows 11；Python 3.12.4；PySide6/Qt 6.8.3。
窗口模式：Qt Quick / PySide6 实际可见窗口；不是 offscreen。
屏幕分辨率及 DPI：本次未测量；未改变系统 DPI。

## 实际启动方式

沿用仓库现有隔离虚拟环境。启动前移除离屏变量：

    Remove-Item Env:QT_QPA_PLATFORM -ErrorAction SilentlyContinue
    Remove-Item Env:QT_QUICK_BACKEND -ErrorAction SilentlyContinue
    $py = '<现有 .venv-win11-uat>\Scripts\python.exe'
    & $py -B v2\app\main.py

文件实验模式使用参数 --dev-isolated-db --dev-file-lab；计划实验模式使用 --dev-isolated-db --dev-plan-lab。三种模式分别启动、分别观察，没有将互斥隔离会话描述成一个集成会话。

## 观察

- 默认演示：进入设置中心，确认状态标识为默认演示，未开放的服务显示未接入/当前模式不开放。
- 文件实验：进入“文件与记录”，可见临时文件实验状态、只读搜索及仅生成/核查预览的说明。本次设置页验收未触发搜索或预览。
- 计划实验：进入“工作空间”，可见当前启动前计划实验状态及临时 SQLite、不授权、不启动的说明。本次设置页验收未生成或取消计划。
- 默认演示模式窗口中点击深色和紧凑，当前窗口整体配色及公共布局尺寸发生变化。
- 恢复默认对话框明确仅影响本次界面偏好。Esc 取消后仍为深色/紧凑；再次打开并确认后恢复浅色/标准。
- 按 Tab 观察到可见焦点提示；未完成 Shift+Tab 顺序及 Enter 激活的可复核记录。
- 文件实验和计划实验窗口正常关闭，两个进程退出码均为 0。

实际启动过程的终端输出未保存为原始文件。真实窗口的施工前截图保存在 settings-before.png；施工后窗口截图在本轮无法导出到工作区，因此报告将其列为 BLOCKED，未用离屏渲染代替。

