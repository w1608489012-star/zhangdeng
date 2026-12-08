# 掌灯 Windows 安装说明

本说明介绍掌灯的 Windows 用户级安装包。安装不需要管理员权限，位置固定为当前用户的 `%LOCALAPPDATA%\Programs\ZhangdengV2`，并创建开始菜单和桌面快捷方式。卸载只移除专用程序目录及仍指向掌灯程序的快捷方式，保留 `%LOCALAPPDATA%\ZhangdengV2\profile` 中的本地个人资料。安装与卸载位置固定，以降低误覆盖或误删其他目录的风险。

## 构建

在 Windows 标准用户 PowerShell 中，准备符合项目构建要求的独立 Python 环境，并指定其中的 `python.exe`：

```powershell
.\packaging\windows\v2\build_v2_package.ps1 -BuildPython 'D:\path\to\venv\Scripts\python.exe'
```

构建脚本要求 PyInstaller 6.22.3 与 PySide6 6.8.3 已在该环境中，并打包应用运行所需资源。脚本不安装依赖、不联网、不启动应用、不迁移资料、不签名或安装程序。输出路径已存在时拒绝覆盖。

构建成功后会生成 `ZhangdengV2-Setup.zip`。解压后运行 `Install-V2.ps1`。首次启动掌灯与资料迁移向导为独立入口；迁移向导要求用户选择来源、查看预览、明确同意、输入一次性短语并完成最后确认，不会自动查找旧版资料。

## 安全与限制

- 安装器只复制程序文件和创建当前用户快捷方式；不创建服务、开机项或计划任务。
- 安装不会访问或创建产品资料库。
- 卸载要求输入完整确认短语，仅删除专用 `ZhangdengV2` 安装目录和本产品快捷方式，不触碰本地个人资料。
- 安装包未签名。构建结果及 SHA-256 以随包 `SHA256SUMS.txt` 和对应构建记录为准；安装、启动、迁移预览与取消、卸载后资料保留情况及 Windows 安全提示仍需在隔离用户档案中实机验证。
- 已生成安装包仅表示构建完成，不代表已经安装、启动或通过 Windows 实机验收。
