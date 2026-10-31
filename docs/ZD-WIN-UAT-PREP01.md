# ZD-WIN-UAT-PREP01｜掌灯隔离启动验收准备

## 目标与边界

本分支只增加隔离启动辅助脚本、脚本模拟测试和验收说明。它基于 PR #17 候审构建，不修改掌灯运行代码，不重新打包，也不执行候审 EXE。独立 Draft PR 以 `zd-noai-candidate01` 为目标分支，避免重写 PR #17。

候审包对应源码提交 `c55790e914362d89966de2eec4c458ac1ca5d475`。预期内部候审 ZIP 为 `SuperBrain-windows-2022-c55790e914362d89966de2eec4c458ac1ca5d475.zip`，SHA-256：

```text
d4a5f3317a70933d48021a4deadee202f7f1f703cfb1f03e0f27f0ed92ef59f3
```

该构建来自 [PR #17 Windows 候审工作流运行 41061022080](https://github.com/w1608489012-star/zhangdeng/actions/runs/41061022080)，Artifact 名称为 `SuperBrain-windows-2022-c55790e914362d89966de2eec4c458ac1ca5d475`，Artifact ID `12979780411`，计划于 2026-11-06 到期。GitHub Artifact API 摘要为 `sha256:1e0c1348aee3cf86369f8e66cc74ab136d2d66f37ceabf70dc8cd4b8f70b95c2`，这是外层 Artifact 的摘要，不是内部候审 ZIP 摘要。脚本不调用 GitHub API；操作者应从上述工作流下载并人工核对 Artifact 名称和来源，脚本再以固定内部 ZIP 摘要及逐文件清单验证内容。

## 校验规则

GitHub Actions 页面下载的 Artifact 是**外层下载包**，其中包含内部候审 ZIP 和 `.sha256` 侧车文件。内部 ZIP 才是上述固定 SHA-256 的对象。GitHub Artifact API 显示的 `sha256:1e0c1348…` 是 Artifact 自身摘要，不能拿来替代内部 ZIP SHA。

辅助脚本支持两种明确标注的输入：

- `-GitHubArtifactZip`：GitHub Actions 下载的外层 ZIP。脚本要求其恰含内部候审 ZIP 和对应侧车文件，核对侧车、计算内部 ZIP 摘要，再把内部 ZIP 暂存到新建测试目录。
- `-CandidateZip`：内部候审 ZIP 本身。脚本直接核对其固定 SHA-256。

解压后还会核验 `BUILD-METADATA.txt` 的源码 SHA、Python、PyInstaller 和 runner；逐文件重算 `SHA256SUMS.txt`，要求文件集合与清单一致；复核 EXE、品牌图标和 Tcl/Tk 资源目录；拒绝数据库、日志、凭据类文件、ZIP 路径穿越、重名路径、符号链接条目及解压路径中的重解析点。它不会安装依赖、联网或自动清理测试目录。

## 数据目录审计与隔离能力

对候审源码的 62 个 Python 文件进行只读扫描。应用自身默认数据根来自 `default_data_dir()`：Windows 下使用 `LOCALAPPDATA\SuperBrain`；仅当 `LOCALAPPDATA` 缺失时才退回 `Path.home()\AppData\Local\SuperBrain`。启动入口在打开配置和主数据库前取得该目录；配置、`super-brain.sqlite3`、私人资料库、界面偏好及依赖该目录的服务沿用同一个 `data_dir`。未发现另一个用于这些应用自身数据的 `APPDATA`、`USERPROFILE` 或 home 目录路径来源。

脚本先在不创建文件的情况下检查 TEMP 下的拟用路径是否与 `%LOCALAPPDATA%\SuperBrain` 或常见正式安装目录重叠；只有预检通过后才以不覆盖方式创建唯一 GUID 目录。创建后、解压前及校验后会再次复核隔离边界。目录重叠比较通过 Windows `GetLongPathNameW` 统一 8.3 短路径和完整路径；同时拒绝经过重解析点的路径，并在解压前拒绝过长路径。候审程序和隔离数据路径都位于新建测试目录内，不接受用户指定或复用测试目录。唯一的子进程环境覆盖通过 `ProcessStartInfo.EnvironmentVariables['LOCALAPPDATA']` 传递；PowerShell 父进程环境和系统环境变量不变。掌灯再将该值解析为 `LOCALAPPDATA\SuperBrain`。测试目录、测试记录和候审数据均保留供人工检查。

此方式隔离掌灯应用自身的数据目录，**不是 Windows 安全沙箱**。候审进程仍具有当前标准用户的正常文件权限。首次验收只做启动、观察窗口和正常关闭；不要打开文件工具、工作空间、自动化、私人资料或其他可能访问用户选定路径的功能。脚本也会保留掌灯现有的 `Local\SuperBrain.V01.SingleInstance` 单实例锁：检测到 SuperBrain 进程即停止；若检查后出现竞争进程，程序本身仍会依靠原锁拒绝第二实例，不会绕过或终止旧进程。

## 脚本模式

默认只运行预检，永远不会自动启动 EXE：

```powershell
.\candidate\Start-Candidate-Isolated.ps1 -GitHubArtifactZip 'C:\path with spaces\downloaded-artifact.zip'
```

只有总控批准首次真机 UAT 后，才显式附加 `-RunCandidate`。脚本会在最后一步要求输入精确确认语句 `启动隔离候审版`；其他输入视为取消。输入取消会将结果写入测试记录并保留测试目录。

若当前执行策略阻止脚本，停止操作；不要改执行策略、解除下载文件标记、修改注册表或尝试管理员运行。请把阻断信息交总控处理。

## 静态与模拟验证

验证脚本：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File tests\uat_prep01_smoketest.ps1
```

Windows PowerShell 5.1 本机结果：**19 passed, 0 failed**。该命令只用于隔离开发/CI 测试环境；`ExecutionPolicy Bypass` 是该测试子进程参数，不写入任何执行策略存储，也不属于目标机验收步骤。模拟测试使用合成 ZIP 和虚构 EXE 字节，不执行候审程序。覆盖路径含空格、8.3/完整路径规范化、保守长路径门禁、正式数据目录重叠（包括 TEMP 指向正式数据目录时在建目录/记录前拒绝）、内部 ZIP 哈希错误、Artifact 外层与内部 ZIP 区分、侧车摘要、重复目录、模拟重解析点、管理员令牌、已有实例、取消启动、EXE 缺失、清单正确性及子进程 `LOCALAPPDATA` 隔离。

这些模拟不能替代真实 Artifact 预检或 Windows 11 真机启动；本批不运行候审 EXE。

## Windows 11 首次启动 UAT 卡

仅在总控核验脚本并另行批准后执行：

1. 从 [PR #17 候审构建运行 41061022080](https://github.com/w1608489012-star/zhangdeng/actions/runs/41061022080) 下载名称为 `SuperBrain-windows-2022-c55790e914362d89966de2eec4c458ac1ca5d475` 的 Artifact 外层 ZIP；确认运行提交 SHA 为 `c55790e914362d89966de2eec4c458ac1ca5d475`。不要把外层 Artifact 摘要当内部 ZIP 摘要。
2. 以普通标准用户打开 PowerShell，不要选择“以管理员身份运行”。确认没有现有掌灯实例；如有，通过原窗口正常关闭，否则停止本次 UAT。
3. 在脚本所在目录执行默认预检命令。确认它报告 Artifact 类型、固定内部 ZIP SHA、源码 SHA，以及新的 TEMP 测试目录；检查 `BUILD-METADATA.txt`、`SHA256SUMS.txt`、EXE、品牌图标、Tcl/Tk 资源全部校验通过。默认预检不会启动 EXE。
4. 总控批准后，再执行同一命令并附加 `-RunCandidate`；仅在确认测试目录与隔离数据路径正确时输入 `启动隔离候审版`。
5. 只确认候审窗口启动，随后通过应用窗口正常关闭。不要执行任何文件、窗口、自动化或私人资料操作。
6. 检查测试记录和 TEMP 测试目录：候审配置/数据库必须只出现在 `isolated-local-appdata\SuperBrain` 下。确认当前用户正式目录 `%LOCALAPPDATA%\SuperBrain` 没有被本次候审进程使用或更改。

## 停止与回退

任何哈希、元数据、清单、路径、重解析点、目录占用、权限、实例或启动错误都应停止，不重试、不改策略、不绕锁、不改正式数据，也不删除现场记录。先保留脚本输出、测试目录和记录供总控核查。

若启动失败但程序已退出：保持原正式 EXE 和正式数据目录不动；记录测试目录内隔离数据库、配置和进程结果。经人工确认候审进程已退出后，可由用户手动删除本次脚本输出的那个唯一 TEMP 测试目录及独立解压文件。脚本本身绝不自动清理。不得删除或覆盖 `%LOCALAPPDATA%\SuperBrain`。

## 独立遗留项：工作空间窗口路径别名

Windows 失败用例 `test_workspace_service_links_real_registered_target_without_launching` 出现 `not_found` 假阴性：工作空间完整路径和枚举到的进程路径分别采用 8.3 短路径（例如 `RUNNER~1`）与完整路径（例如 `runneradmin`）。当前 `match_workspace_windows()` 仅使用 `ntpath.normcase/normpath` 做字符串比较，无法把短、长路径别名化为同一文件对象。

建议另开最小修复：对两侧完整可执行路径调用 Windows 长路径解析，并通过打开文件句柄取得卷序列号和文件 ID；只有规范化完整路径及文件身份核对成功才显示 `present`。任一侧不存在、无法读取身份或遇到不支持文件系统时返回 `unknown`，不退化为 basename 比较。保留现有完整路径证据、窗口身份复核、单次任务授权及用户确认；切换前仍须重新枚举并确认所选 HWND/PID/进程创建时间/映像身份与本次授权绑定一致。

建议测试：相同文件的短/长路径可匹配；同名不同目录文件不匹配；目标路径被替换后不匹配或返回 unknown；重解析点不把不同文件误认为目标；窗口句柄或 PID 被复用时授权拒绝；用户取消时不发生切换。此问题不在本批修复，不改变窗口行为。
