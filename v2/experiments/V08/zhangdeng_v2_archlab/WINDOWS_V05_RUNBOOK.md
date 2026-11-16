# 《掌灯》V2 · V05 Windows 11 验收操作手册

**项目阶段：独立样机。不是V2发布版。** 该包不接入V1数据库、不访问用户选定目录、不调用云端API。用户电脑的实际系统仍需亲自验证。

## 一、先看清楚实际能力

- 当前交付的是三套样机源码（Qt Quick/PySide6、WinUI 3/C#、Tauri/Rust/TS）和一个Windows NTFS**临时文件**探针。三套GUI都没有连接真实文件执行器。
- V04 Linux/POSIX已做SQLite审计和子进程硬退出实验，但不能把它当作Windows NTFS安全验证。
- V05新增的NTFS探针只接受**零个参数**：它自己创建随机临时目录和合成测试文件，完成后清理。它不是安全文件管理器，不能拿来操作个人文件，也不做长期权限管理。
- 当前Linux环境尚无法真正运行Windows GUI/WinUI/NTFS探针；Windows上运行过并收到证据之前，全部标记为 `NOT_RUN`。

## 二、Windows 11上的最小检查步骤

1. 将ZIP完整解压到本地**独立测试目录**，不覆盖V1安装目录，不移动 `%LOCALAPPDATA%\SuperBrain`。
2. 用普通用户打开Windows PowerShell，进入解压后的 `zhangdeng_v2_archlab` 根目录。
3. 先运行默认的只读清单：

```powershell
powershell -NoProfile -File .\tools\windows_v05_validate.ps1
```

4. 如果已有Python、Node和.NET 10 SDK，可运行纯业务合同测试：

```powershell
powershell -NoProfile -File .\tools\windows_v05_validate.ps1 -RunContracts
```

它只会在实验目录内创建临时JSON日志及.NET无外部包的合同Runner构建产物；C# restore已固定为**空的本地NuGet源**，不会主动联网安装。缺SDK、缺参考程序集或合同失败均单独记录。

5. **只有在明确同意执行合成临时文件写入**时，再运行Windows文件系统探针：

```powershell
powershell -NoProfile -File .\tools\windows_v05_validate.ps1 -RunNTFSProbe
```

探针会在用户的系统临时目录创建新的随机目录、生成合成文件并执行实验重命名/SQLite写入，然后删除该临时目录。不接受自定义路径，不读取V1数据库；它确实会进行可逆、可清理的临时文件写入，不属于只读检查。若临时目录不是NTFS，返回 `NOT_RUN`，不得算通过。创建文件符号链接需要系统允许，缺权限会将该用例标为 `NOT_RUN`。

6. 如果事先已经准备好了Qt、WinUI和Tauri的全部依赖，并且愿意**只编译、不启动GUI**，运行：

```powershell
powershell -NoProfile -File .\tools\windows_v05_validate.ps1 -RunBuilds
```

编译开关不会安装依赖，也不做NuGet/npm/Cargo网络下载；WinUI缺已恢复的包资产时报告 `NOT_RUN`。Rust使用 `cargo build --offline`。本轮Linux环境不能验证这些PowerShell命令本身的Windows执行表现，异常须保留日志。

## 三、如何读结果，不得偷换概念

| 状态 | 实际含义 |
|---|---|
| `PASS` | 这个具体命令/测试在本机返回成功；**不代表整个架构通过** |
| `FAIL` | 代码或环境执行失败；应看同目录错误日志 |
| `NOT_RUN` | 没执行或条件不具备，不能算 PASS，也不证明架构失败 |
| `PASS_WITH_GAP` | NTFS必需用例通过，但可选链接用例未运行；安全覆盖不完整 |

每次运行都会新增 `evidence/windows_v05_日期_时间/`，包含 `summary.json` 和各项目的 `stdout/stderr`。请先检查日志是否含电脑路径、用户名或其他个人信息，再决定是否上传。脚本默认不收集主机名、个人文件内容、网络地址或V1数据库。

## 四、真正的Windows GUI验收仍需手动进行

可参考 `WINDOWS_UAT.md` 的T01—T09，使用相同的合成场景启动三个GUI窗口；必须保存：构建日志、窗口照片或截图、Windows系统版本、DPI设置、是否双屏、启动耗时、工作集内存等。先从**Qt真实QML能否加载、WinUI C#是否可编译启动、Tauri/Rust是否能生成并打开窗口**三个门槛开始；GUI未打开一律不能宣称“桌面体验通过”。

## 五、当前残留问题

- `windows_v05_validate.ps1` PowerShell语法与运行时在本Linux环境无法执行验证（未安装PowerShell）；Windows首次运行结果仍是 `NOT_RUN`。
- NTFS探针尚未在Windows运行；无法代替NTFS文件句柄身份、junction、ACL、并发替换竞态和崩溃恢复等生产级安全测试。
- Windows App SDK 2.6.5 已于2026年11月3日发布，但项目能否成功使用此版本构建仍待Windows验证。
- 仍未取得三套原生GUI的启动、内存、动画与真机DPI证据。
- V1实际发布EXE与当前源码分支关系、V1 schema v12真实数据副本迁移尚未核验。

**边界：任何与V1数据和真实文件有关的操作仍属NO-GO。**
