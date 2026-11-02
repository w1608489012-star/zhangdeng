# ZD-CLOSEOUT-01｜最终候审隔离启动工具适配

## 目标与边界

本工具分支从 PR #18 的隔离启动工具派生，仅适配最终候审构建身份并更新对应说明。它不修改掌灯产品代码，不重新打包，也不执行候审 EXE。最终源码 SHA 为 `77a680eed69b3e6d721217fcd787029da783aee7`。**默认预检不会运行 EXE，但并非只读操作**：经授权在目标环境运行时，校验通过后会在 TEMP 下新建唯一目录，暂存并解压候审包，写入本地 `UAT-RECORD.txt`，供人工检查；不会自动清理。本轮仅运行合成测试，不运行真实候审包或安排真机 UAT。

候审包对应源码提交 `77a680eed69b3e6d721217fcd787029da783aee7`。预期内部候审 ZIP 为 `SuperBrain-windows-2022-77a680eed69b3e6d721217fcd787029da783aee7.zip`，SHA-256：

```text
f87350413d48913471ea94ed7af542037e1f2ffe4a958353376679ae5e646bfc
```

该构建来自 [Windows 候审工作流运行 41407446780](https://github.com/w1608489012-star/zhangdeng/actions/runs/41407446780)，Artifact 名称为 `SuperBrain-windows-2022-77a680eed69b3e6d721217fcd787029da783aee7`，Artifact ID `13124296091`，到期时间为 2026-11-09 07:37:51 UTC。总控提供的外层 Artifact SHA-256 为 `9ae3a46312b02cf3ffe8f04f4d20beb2c4cbb742d89c3e14effbc0b6cf25f579`；内部候审 ZIP SHA-256 是上方锁定值，两者不能互换。根据总控交接记录，真实归档外层/内层哈希、ZIP 路径安全、构建元数据、SHA256SUMS 的 1006 项、EXE、图标及 Tcl/Tk 资源均已通过独立字节级核验；本工具分支不重复下载 Artifact。脚本不调用 GitHub API；后续获批操作时，操作者须从上述工作流下载并人工核对 Artifact 名称和来源，脚本再以固定内部 ZIP 摘要及逐文件清单验证内容。

## 校验规则

GitHub Actions 页面下载的 Artifact 是**外层下载包**，其中包含内部候审 ZIP 和 `.sha256` 侧车文件。内部 ZIP 才是脚本固定校验的对象。外层 Artifact 摘要 `9ae3a463…` 不能拿来替代内部 ZIP SHA。

辅助脚本支持两种明确标注的输入：

- `-GitHubArtifactZip`：GitHub Actions 下载的外层 ZIP。脚本要求其恰含内部候审 ZIP 和对应侧车文件，核对侧车、计算内部 ZIP 摘要，再把内部 ZIP 暂存到新建测试目录。
- `-CandidateZip`：内部候审 ZIP 本身。脚本直接核对其固定 SHA-256。

解压后还会核验 `BUILD-METADATA.txt` 的源码 SHA、Python、PyInstaller 和 runner；逐文件重算 `SHA256SUMS.txt`，要求文件集合与清单一致；复核 EXE、品牌图标和 Tcl/Tk 资源目录；拒绝数据库、日志、凭据类文件、ZIP 路径穿越、重名路径、符号链接条目及解压路径中的重解析点。它不会安装依赖、联网或自动清理测试目录。

## 数据目录审计与隔离能力（继承 PR #18 审计）

PR #18 原始审计曾对 PR #17 对应源码的 62 个 Python 文件做只读扫描：应用默认数据根来自 `default_data_dir()`，Windows 下使用 `LOCALAPPDATA\SuperBrain`，并由启动入口在配置和主数据库初始化前传入相关服务。本工具适配没有改动产品代码或数据目录逻辑，但本轮没有重新扫描最终产品源码 SHA 的全部 Python 路径来源；该项作为继承证据，不冒称为对最终源码的新审计结论。

在任何动态编译、测试目录创建或记录写入前，脚本先用已加载的 .NET 路径 API 检查 `TEMP`、`TMP` 和 `.NET` 的 `Path.GetTempPath()` 实际结果。临时路径必须存在、是本地绝对盘符路径、没有重解析点或疑似 8.3 短路径段，且与 `%LOCALAPPDATA%\SuperBrain` 位于同一盘符并不重叠；常见安装目录的同盘重叠也会拒绝。任何路径缺失或无法可靠判定时立即停止。PowerShell 的 [`Add-Type`](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.utility/add-type?view=powershell-5.1) 会编译传入的源代码；通过这道门后，脚本才首次调用它。随后用 Windows `GetLongPathNameW` 复核 8.3/完整路径并检查所有保护目录，检查通过后才新建 TEMP 测试目录。解压前及校验后会再次复核隔离边界。候审程序和隔离数据路径都位于新建测试目录内，不接受用户指定或复用测试目录。唯一的子进程环境覆盖通过 `ProcessStartInfo.EnvironmentVariables['LOCALAPPDATA']` 传递；PowerShell 父进程环境和系统环境变量不变。掌灯再将该值解析为 `LOCALAPPDATA\SuperBrain`。测试目录、测试记录和候审数据均保留供人工检查。

此方式隔离掌灯应用自身的数据目录，**不是 Windows 安全沙箱**。候审进程仍具有当前用户的正常 Windows 权限。首次验收只做启动、观察窗口和正常关闭；不要打开文件工具、工作空间、自动化、私人资料或其他可能访问用户选定路径的功能。脚本也会保留掌灯现有的 `Local\SuperBrain.V01.SingleInstance` 单实例锁：检测到 SuperBrain 进程即停止；若检查后出现竞争进程，程序本身仍会依靠原锁拒绝第二实例，不会绕过或终止旧进程。

## 脚本模式

默认只运行预检，永远不会自动启动 EXE：

```powershell
.\candidate\Start-Candidate-Isolated.ps1 -GitHubArtifactZip 'C:\path with spaces\downloaded-artifact.zip'
```

只有总控批准首次真机 UAT 后，才显式附加 `-RunCandidate`。脚本会在最后一步要求输入精确确认语句 `启动隔离候审版`；其他输入视为取消。输入取消会将结果写入测试记录并保留测试目录。

若当前执行策略阻止脚本，停止操作；不要改执行策略、解除下载文件标记、修改注册表或尝试管理员运行。请把阻断信息交总控处理。

### 管理员检查的能力范围

脚本检查当前 PowerShell 进程 token：调用 `WindowsPrincipal.IsInRole(Administrator)`，并检查 `WindowsIdentity.Groups` 返回的 SID 是否包含内置 Administrators SID `S-1-5-32-544`。它检查的是当前进程 token，不是完整账户/域策略审计，也不能据“PowerShell 未提升”推断账户一定是严格标准用户。验收应使用单独的普通标准用户账户；不要在属于管理员组的账户中仅以非提升窗口运行。参考：[WindowsIdentity.Groups](https://learn.microsoft.com/en-us/dotnet/api/system.security.principal.windowsidentity.groups?view=netframework-4.8.1)、[Windows token group SID](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-token_groups)。

## 静态与模拟验证

验证脚本：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File tests\uat_prep01_smoketest.ps1
```

Windows PowerShell 5.1.26100.9818 本机合成测试结果：**29 passed, 0 failed**。测试使用全新 `powershell.exe` 启动；首次使用路径解析测试也使用全新 Windows PowerShell 5.1 子进程，不复用预加载的 `ZDUatPrepPathApi` 类型。覆盖最终源码 SHA、内部 ZIP SHA 和派生文件名锁定，临时目录与合成正式数据重叠时的零写入拒绝、首次动态编译、路径空格、8.3/完整路径规范化、哈希与 Artifact 外/内层区分、重解析点、管理员 SID、已有实例、取消、缺失 EXE、ZIP 穿越、元数据/清单、`Etc/GMT+1`、子进程 LOCALAPPDATA 隔离及日志编码/异常保留。所有测试均使用合成数据，不运行候审 EXE。本轮未重新下载或预检真实 Artifact；该归档检查 PASS 依据上方总控交接记录。Windows 11 真机 UAT 仍为 UNKNOWN。

这些模拟不能替代目标机上的脚本预检或 Windows 11 真机启动；本批不运行候审 EXE。最终 Artifact 完整性检查是继承的总控证据，本工具分支没有独立重复；目标机脚本预检和 UAT 仍为 UNKNOWN。预检对非本地盘符、路径别名或重解析场景采取停止策略；它也不防御同一用户下的恶意并发路径替换。

## Windows 11 首次启动 UAT 卡

仅在总控核验脚本并另行批准后执行：

1. 仅在另行批准真机 UAT 后，从 [最终候审构建运行 41407446780](https://github.com/w1608489012-star/zhangdeng/actions/runs/41407446780) 下载 Artifact ID `13124296091`，名称为 `SuperBrain-windows-2022-77a680eed69b3e6d721217fcd787029da783aee7` 的外层 ZIP；确认运行提交 SHA 为 `77a680eed69b3e6d721217fcd787029da783aee7`。内部候审 ZIP SHA-256 必须为 `f87350413d48913471ea94ed7af542037e1f2ffe4a958353376679ae5e646bfc`，不要把外层 Artifact 摘要当作内部 ZIP 摘要。
2. 以专用 Windows 标准用户账户打开 Windows PowerShell 5.1，不要以管理员身份运行。确认没有现有掌灯实例；如有，通过原窗口正常关闭，否则停止本次 UAT。
3. 在脚本所在目录执行默认预检命令。默认预检不会启动 EXE，但会在 TEMP 新建目录、暂存及解压候审文件，并写入 `UAT-RECORD.txt`。确认它报告 Artifact 类型、固定内部 ZIP SHA、源码 SHA，以及新的 TEMP 测试目录；检查 `BUILD-METADATA.txt`、`SHA256SUMS.txt`、EXE、品牌图标、Tcl/Tk 资源全部校验通过。
4. 只有获得独立真机启动批准后，才执行同一命令并附加 `-RunCandidate`；仅在确认测试目录与隔离数据路径正确时输入 `启动隔离候审版`。本轮不运行该模式。
5. 只确认候审窗口启动，随后通过应用窗口正常关闭。不要执行任何文件、窗口、自动化或私人资料操作。
6. 检查测试记录和 TEMP 测试目录：候审配置/数据库必须只出现在 `isolated-local-appdata\SuperBrain` 下。确认当前用户正式目录 `%LOCALAPPDATA%\SuperBrain` 没有被本次候审进程使用或更改。

## 停止与回退

任何哈希、元数据、清单、路径、重解析点、目录占用、权限、实例或启动错误都应停止，不重试、不改策略、不绕锁、不改正式数据，也不删除现场记录。先保留脚本输出、测试目录和记录供总控核查。

若启动失败但程序已退出：保持原正式 EXE 和正式数据目录不动；记录测试目录内隔离数据库、配置和进程结果。经人工确认候审进程已退出后，可由用户手动删除本次脚本输出的那个唯一 TEMP 测试目录及独立解压文件。脚本本身绝不自动清理。不得删除或覆盖 `%LOCALAPPDATA%\SuperBrain`。

## 独立遗留项：工作空间窗口路径别名

Windows 失败用例 `test_workspace_service_links_real_registered_target_without_launching` 出现 `not_found` 假阴性：工作空间完整路径和枚举到的进程路径分别采用 8.3 短路径（例如 `RUNNER~1`）与完整路径（例如 `runneradmin`）。当前 `match_workspace_windows()` 仅使用 `ntpath.normcase/normpath` 做字符串比较，无法把短、长路径别名化为同一文件对象。

建议另开最小修复：对两侧完整可执行路径调用 Windows 长路径解析，并通过打开文件句柄取得卷序列号和文件 ID；只有规范化完整路径及文件身份核对成功才显示 `present`。任一侧不存在、无法读取身份或遇到不支持文件系统时返回 `unknown`，不退化为 basename 比较。保留现有完整路径证据、窗口身份复核、单次任务授权及用户确认；切换前仍须重新枚举并确认所选 HWND/PID/进程创建时间/映像身份与本次授权绑定一致。

建议测试：相同文件的短/长路径可匹配；同名不同目录文件不匹配；目标路径被替换后不匹配或返回 unknown；重解析点不把不同文件误认为目标；窗口句柄或 PID 被复用时授权拒绝；用户取消时不发生切换。此问题不在本批修复，不改变窗口行为。
