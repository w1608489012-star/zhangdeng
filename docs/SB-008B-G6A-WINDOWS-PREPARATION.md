# SB-008B-G6A Windows 上机准备说明

## 本批边界与基线

本材料对应 G6A，不代表 Windows 或 HP 目标电脑已经验收。根交付目录中的唯一父源码包为 `SuperBrain_SB008A_G5_Source.zip`，SHA-256 为 `d8ad71187b49c3954b9eb70135c4830fa440f123526c7ccf8a36e01be222b564`。主 SQLite v12、私人资料库 v3、技能模板 JSON v1 均保持原格式。

G6A 只准备预检、隔离运行、构建指引、验收矩阵和证据模板。它不在用户电脑安装程序，不改注册表/服务/开机项，不调整 CPU/GPU，不运行压力测试或私人资料扫描，不下载模型或运行依赖。

## 上机前只读预检

在 Windows 11 **非提升的 PowerShell** 中进入源码根目录，运行：

```powershell
py -3 .\tools\windows_preflight.py
```

预检以 JSON 显示 Windows 版本/build、当前 Python 版本/位数、Python Launcher `py` 是否在 PATH、CPU 架构、Tk 根窗口创建结果、必需入口文件存在情况和 app-data 目录状态。它不会输出绝对路径，不打开数据库，不枚举 app-data 内容，不写测试文件。对目录的可写性仅调用 `os.access` 作提示，不能代替真实 ACL 写入验证。遇到阻断返回码 2，状态未知返回码 3。

脚本会识别当前进程是否已提升；显示“未提升”也不能证明账户本身不是管理员组成员，因此还需人工核实账户类型。脚本不会查询或改变 Defender/杀毒设置。若系统提示未知发布者或杀软告警，不要关闭防护；记录提示类别、文件名与哈希后停止并交总控审查。当前源码和候审包没有代码签名。

在本 Linux 开发环境，可运行非破坏性的脚本自检：

```bash
PYTHONPATH=src python tools/windows_preflight.py --self-test
```

它只创建操作系统临时目录并验证路径脱敏、版本门和入口检查，不接触本机 app-data、SQLite 或网络。`--self-test` 的 PASS 只验证预检工具逻辑，不是 Windows 预检通过。

## 源码启动与隔离 GUI 烟测

目标为 Python 3.10+ 与系统 Tk。无需先执行全局 `pip install`；运行时仅依赖 Python 标准库。PowerShell 源码启动命令：

```powershell
$env:PYTHONPATH = "$PWD\src"
py -3 -m super_brain
```

正常首次启动使用 `%LOCALAPPDATA%\SuperBrain`。代码在 `app.main()` 中计算一次数据目录，然后把同一个路径传给主数据库、`PersonalKnowledgeService` 和 `PersonalSkillTemplateService`。数据文件为 `super-brain.sqlite3`、`personal-knowledge.sqlite3`、`personal-skill-templates.json`；私人库和模板文件首次使用时才创建。

要进行新环境启动测试，使用标准用户 PowerShell 执行：

```powershell
.\tools\Run-G6A-IsolatedSmoke.ps1
```

需要键入 `RUN ISOLATED G6A`。脚本会：

1. 在 `%TEMP%\SuperBrain-G6A-<随机编号>` 新建有标记的测试根目录，不复用已有目录。
2. 只在当前 PowerShell 进程及其 Python 子进程设置 `LOCALAPPDATA` 和 `PYTHONPATH`；退出后恢复本进程原值，不改用户/系统环境变量。
3. `seed_g6a_test_data.py` 仅在标记的 TEMP 沙箱创建合成主库 schema v12、合成私人闪记库 v3、空模板 JSON v1。路径未通过沙箱验证时会拒绝写入。
4. 启动现有 GUI。请只用合成数据、不连接本机 AI，并正常关闭应用。
5. 保留 TEMP 沙箱供人工检查，不自动删除。检查完成后才运行下面的清理命令。

```powershell
.\tools\Cleanup-G6A-TestData.ps1 -TestRoot "<运行脚本打印的 TEMP 测试根目录>"
```

清理脚本要求目标位于 TEMP、目录名与 G6A 随机命名格式相符、所有权标记完全匹配、目录树无重解析点，并通过 `ShouldProcess` 再次确认后才删除。它不会删除 `%LOCALAPPDATA%\SuperBrain`。如果脚本失败，TEMP 沙箱仍会保留，检查后再明确清理。

`LOCALAPPDATA` 隔离烟测是空白兼容性启动；不会测试真实数据库迁移。迁移测试只能使用用户在应用完全关闭后另行复制到 TEMP 的备份副本，并确认 SQLite `-wal` / `-shm` 侧车已一并复制。绝不把正式数据目录直接作为迁移输入。

## 停机备份与回退原则

G6A 不备份或迁移任何真实用户资料。以后若总控安排数据库兼容测试，应让用户先正常关闭所有最强大脑窗口，等待该实例退出并确认无活跃写入，再把整个 `%LOCALAPPDATA%\SuperBrain` 复制到用户选择的安全位置，包含主库、私人库、JSON 模板以及存在的 `-wal` / `-shm` 文件。不要只复制正在使用的 SQLite 主文件。

G6A 不提供遍历或哈希用户资料目录的工具，也不要求扫描用户私人资料。上机验收只使用合成 TEMP 沙箱和用户另行批准的测试副本；检查证据仅记录合成库 schema、测试状态与聚合结果。交付源码 ZIP 的完整性另以 ZIP CRC 和 SHA-256 sidecar 验证，不能把这类源码校验描述成用户数据备份验证。

若后续测试迁移失败：先正常退出应用；把失败后的测试目录另行保留；确认回退目标仍是 TEMP 测试副本后，将原备份副本恢复到隔离路径再重测。任何正式 `%LOCALAPPDATA%\SuperBrain` 的覆盖/恢复都不由 G6A 脚本执行；需先由用户确认备份和目标路径，再按新的总控授权操作。不得用“初始化修复”或删除数据库解决问题。

## Windows onedir 构建复核

G6A 当时的 `build_windows.ps1` 使用 PyInstaller 6.16.0 并明确 `--onedir`，同时拒绝非 Windows 和已提升的管理员会话。当前构建依赖已在 G6B-WIN01-FIX01 固定升级到 6.22.3，原因及适用证据见 [`G6B-WIN01-FIX01.md`](G6B-WIN01-FIX01.md)。

默认构建需要安装构建期依赖，脚本在 `pip install` 前要求精确输入 `ALLOW PYINSTALLER BUILD INSTALL`。安装可能访问网络下载 PyInstaller。不同意时不会创建虚拟环境或运行 pip。若项目 `.build-env` 中已经离线准备好准确的 PyInstaller 6.22.3，可用 `-OfflineBuild` 跳过安装步骤。无需全局 pip、管理员权限、服务或开机自启动。

目标机执行构建后仅产生 `dist\SuperBrain` onedir 候审目录；应先使用 preflight 与独立 TEMP 数据运行烟测。源码和 onedir 当前都没有签名，本包没有 Windows 构建记录。Linux 不做 PyInstaller cross-build，也不以 Linux 文件作为 Windows 候审包。

便携包退出后可删除程序目录；用户数据单独保留在 `%LOCALAPPDATA%\SuperBrain`。卸载/回退步骤不默认删除此目录。

## 本批状态

Windows PowerShell、Tk GUI、Windows build 和目标机器均不可用；所有真实 Windows / NTFS / 杀软 / 性能条目见 [`SB-008B-G6A-TEST-MATRIX.md`](SB-008B-G6A-TEST-MATRIX.md)，均为 NOT RUN。后续人工记录模板见 [`SB-008B-G6A-EVIDENCE-TEMPLATE.md`](SB-008B-G6A-EVIDENCE-TEMPLATE.md)。
