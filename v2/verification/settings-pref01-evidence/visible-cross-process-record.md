# SETTINGS-PREF01 Windows 可见双进程记录

日期：2026-11-18（Asia/Taipei）  
环境：Windows 11；Python 3.12.4；PySide6 6.8.3；Qt 6.8.3。  
窗口由图形桌面前台启动。启动前清除了 `QT_QPA_PLATFORM` 与 `QT_QUICK_BACKEND`，未使用 offscreen 模式。

为避免读取或改写真实用户偏好，三次启动均把 `LOCALAPPDATA` 临时指向本目录下的 `win-localappdata`。实际偏好文件位于该替身目录的 `ZhangdengV2-Lab/preferences.json`。以下为启动方式：

```powershell
Remove-Item Env:QT_QPA_PLATFORM,Env:QT_QUICK_BACKEND -ErrorAction SilentlyContinue
$env:LOCALAPPDATA = (Join-Path (Get-Location) 'v2\verification\settings-pref01-evidence\win-localappdata')
$python = 'D:\codex\zhangdeng-v2-win11-uat01\.venv-win11-uat\Scripts\python.exe'

# 进程 1：默认演示模式
& $python -B v2/app/main.py

# 关闭进程 1 后，新进程 2：工作空间计划实验
& $python -B v2/app/main.py --dev-isolated-db --dev-plan-lab

# 关闭进程 2 后，新进程 3：重新启动默认演示模式
& $python -B v2/app/main.py
```

| 进程 | 实际可见操作与观察 | 关闭结果 |
|---|---|---|
| 1，默认演示 | 首次设置页显示浅色/标准。鼠标切换深色、紧凑后，当前窗口颜色与公共布局即时变化；隔离偏好文件内容为 `{"schema_version":1,"theme":"dark","density":"compact"}`。 | Alt+F4，退出码 0。 |
| 2，启动前计划实验 | 这是全新进程，打开后已读取深色/紧凑。确认恢复默认对话框后执行恢复；窗口显示浅色/标准。该模式只使用本次临时 SQLite，不授权、不启动程序。 | Alt+F4，退出码 0。 |
| 3，默认演示 | 再次以全新进程打开设置页，显示浅色/标准；磁盘状态显示已从 V2 专属偏好文件读取。 | Alt+F4，退出码 0。 |

关闭后未发现仍运行的样机 Python 进程。替身 `LOCALAPPDATA` 下只有 `ZhangdengV2-Lab/preferences.json` 一个文件；最终内容为：

```json
{"schema_version":1,"theme":"light","density":"standard"}
```

本地会话中真实显示过三个窗口画面，但当前桌面接口无法将窗口截图可靠导出为仓库文件，故截图文件交付状态为 **BLOCKED**。没有使用离屏渲染或合成截图替代。一次进入默认演示的文件工具页面时，控制台另有 `FilesPage.qml:613:25: Unable to assign [undefined] to QString` 警告；该页面未执行搜索或文件操作。该警告不影响本次偏好读写观察，但仍是独立待核查项。

