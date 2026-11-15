# 《掌灯》V2 独立技术验证 V05｜最短指南

**这是实验室源码，不是可安装的V2软件。** 对技术架构的最终裁决依赖Windows 11实机实验。

## 本包里最重要的文件

- `WINDOWS_V05_RUNBOOK.md`：Windows 11逐步执行、环境说明与安全边界。
- `tools/windows_v05_validate.ps1`：默认只读预检；加参数后执行对应合成测试。
- `tools/windows_ntfs_probe_v05.py`：Windows NTFS合成临时文件行为探针，不接受真实目录参数。
- `VERIFICATION_REPORT_V05.md`：Linux实测结果和Windows尚未执行项目。
- `WINDOWS_UAT.md`：三套GUI真机任务对照清单。

## Windows 11 先做不写文件的环境清单

将ZIP解压到隔离目录，在解压后的`zhangdeng_v2_archlab`目录打开普通用户PowerShell：

```powershell
powershell -NoProfile -File .\tools\windows_v05_validate.ps1
```

注意：默认预检仅在本实验室目录创建证据日志，不读取V1数据或真实个人文件。如果脚本被系统安全策略阻止，不要擅自修改全局执行策略；可从`WINDOWS_V05_RUNBOOK.md`选择单条命令手动检查。

## 若本机已经有Python、Node、.NET 10 SDK

```powershell
powershell -NoProfile -File .\tools\windows_v05_validate.ps1 -RunContracts
```

## 可选：真实Windows NTFS临时文件实验（会创建并修改临时测试文件）

```powershell
powershell -NoProfile -File .\tools\windows_v05_validate.ps1 -RunNTFSProbe
```

该实验只会自动创建/清理随机临时目录，不支持用户传入目录。缺NTFS或权限则报告NOT_RUN；这不是生产级文件安全证明。

**请先读完整说明，再决定是否执行写入实验。** Windows返回的报告存放于`evidence/windows_v05_时间/`。分享日志前请自行检查是否包含私人本机路径。
