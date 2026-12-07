# 掌灯 V2 Windows 用户级安装包（DEF-14 候选）

该目录提供不需要管理员权限的 Windows 用户级安装包构建与安装脚本。安装位置固定为当前用户的 `%LOCALAPPDATA%\Programs\ZhangdengV2`，并在该目录内保留 V2 运行时需要的兼容 `src` 代码树；创建开始菜单和桌面快捷方式。卸载只移除该程序目录及目标仍指向掌灯程序的快捷方式，保留 `%LOCALAPPDATA%\ZhangdengV2\profile` 用户资料。安装与卸载脚本不接受任意目标路径，降低误覆盖或误删其他目录的风险。

## 构建

在 Windows 标准用户 PowerShell 中，准备一个已经安装项目锁定版本的隔离 Python 环境，然后明确指定其 `python.exe`：

```powershell
.\packaging\windows\v2\build_v2_package.ps1 -BuildPython 'D:\path\to\venv\Scripts\python.exe'
```

构建脚本要求 PyInstaller 6.22.3 与 PySide6 6.8.3 已在该环境中，复用 V2 QML、V1 模块和 Qt Quick 资源。脚本不安装依赖、不联网、不启动应用、不迁移资料、不签名或安装程序。输出路径已存在时拒绝覆盖。

构建成功后会生成 `ZhangdengV2-Setup.zip`。解压后运行 `Install-V2.ps1`。首次启动掌灯与迁移向导均为独立入口；迁移向导必须由用户选择来源、阅读只读预览、勾选同意、输入一次性短语并通过最后确认。它不会自动发现旧版资料。

## 安全与限制

- 安装器只复制应用文件和创建当前用户快捷方式；不创建服务、开机项或计划任务。
- 安装不会访问或创建产品资料库。
- 卸载要求输入完整确认短语，仅删除专用 `ZhangdengV2` 安装目录和本产品快捷方式，不触碰 V2 用户资料。
- 该候选未签名。安装包构建结果及 SHA-256 以随包 `SHA256SUMS.txt` 和 DEF-14 报告为准；仍需在隔离 Windows 用户档案中做安装、启动、迁移预览/取消、卸载保留资料及 Defender/SmartScreen 实机复验。
- 已生成安装包仅证明构建完成，不代表已经安装、启动或通过 Windows 原生验收。
