# WinUI 3 + .NET 10：独立技术样机

Windows项目。包含首页、工作空间草稿/保存/预览、合成文件搜索/重命名预览/确认、停止部分完成反馈、设置；**全部在内存模拟，无真实文件操作**。

Windows 11：安装Visual Studio的WinUI开发组件、.NET 10 SDK，确保能使用 NuGet；进入此目录运行：

```powershell
dotnet restore .\ZhangdengArchLab.csproj
dotnet build .\ZhangdengArchLab.csproj -c Debug -p:Platform=x64
dotnet run --project .\ZhangdengArchLab.csproj -p:Platform=x64
```

当前工程声明Windows App SDK `2.6.5` Stable，版本依据微软2026-11-02发布记录。**本会话执行环境是Linux，未安装dotnet，故尚未成功编译或打开WinUI 3窗口。** 正式Windows构建时若产生项目模板差异，以官方WinUI 3空白模板为基准修正，不得将本源码当作已编译通过交付。

该项目只引用 `../common/fixture.json` 合成数据；不触碰 `%LOCALAPPDATA%/SuperBrain` 或真实用户目录。

## V02：纯C#业务模型合同（尚未运行）

`ContractRunner/`是与WinUI界面无关的.NET 10控制台测试入口，可读取`common/contract_cases.json`并输出13个合成场景的JSON快照，供`tools/compare_snapshots.py`与Python、TypeScript结果对照。

```powershell
dotnet restore .\ContractRunner\ContractRunner.csproj
dotnet run --project .\ContractRunner\ContractRunner.csproj
```

注意：以上命令是Windows开发机的后续验证步骤；当前Linux环境未安装.NET SDK，没有运行、编译或证明项目能正常启动。项目版本号仍为此前样机锁定的依赖声明，正式构建时需重新核实NuGet包及Windows App SDK兼容性。
