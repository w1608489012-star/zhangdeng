# SB-008B-G6A 上机准备包交付说明

状态：G6A 开发自检完成，提交总控审查。此交付不是 Windows 实机 PASS，也不授权 G6B/G7。

## 基线与数据兼容

- 唯一父版：`SuperBrain_SB008A_G5_Source.zip`
- 父 SHA-256：`d8ad71187b49c3954b9eb70135c4830fa440f123526c7ccf8a36e01be222b564`
- 父版 sidecar 验证通过；独立 G6 工程目录基于该 ZIP 创建，G5 ZIP 未修改。
- 主 SQLite v12、私人资料库 v3、技能模板 JSON v1 原样保留；没有 schema 迁移、真实数据读写或清空。
- 父版核验日志：[`test-results/SB-008B-G6A-parent-integrity.txt`](test-results/SB-008B-G6A-parent-integrity.txt)。

## 施工内容

本批变更按文件列于 [`CHANGELOG-SB-008B-G6A.md`](CHANGELOG-SB-008B-G6A.md)。

新增：

- `tools/windows_preflight.py`：只读、路径脱敏的 Windows/Python/Tk/项目入口检查；报告不打开数据库、不枚举正式 app-data，不做写测试。
- `tools/Run-G6A-IsolatedSmoke.ps1`：标准用户运行门、人工确认、TEMP 唯一数据根、进程级 `LOCALAPPDATA`/`PYTHONPATH` 覆盖和恢复；保留数据待检查，不自动删除。
- `tools/seed_g6a_test_data.py`：只允许 Windows 下运行；校验 TEMP、owner marker 和路径包含关系后，为隔离目录生成主库 v12、私人库 v3、模板 JSON v1 的合成数据。
- `tools/Cleanup-G6A-TestData.ps1`：只清理受标记的 TEMP G6A 目录；校验路径、名称、marker、重解析点和规模，并要求 `ShouldProcess` 确认。
- `tests/test_sb008b_g6a_prep.py`：17 项当前平台自动化专项检查。
- `README-SB-008B-G6A.md`、Windows 操作说明、兼容性核对、G6B 测试矩阵与可填写证据模板。
- `docs/SB-008B-G6A-LOG-COLLECTION.md`：测试日志收集和脱敏说明；不扫描用户私人资料。

修改：

- `build_windows.ps1`：拒绝非 Windows/提升管理员会话；检查 Python 3.10+；默认在安装 PyInstaller 前要求输入明确确认语；离线模式只接受现存且版本正确的 `.build-env`；遇到已有输出时拒绝覆盖；明确使用 `--onedir`。

## 数据隔离与构建路径

应用默认 `%LOCALAPPDATA%\SuperBrain`，主程序将一次计算的数据根传给主库、私人资料服务和技能模板仓。隔离烟测只覆写当前 PowerShell 及子进程的环境变量，关闭后恢复，不更改用户/系统环境。合成数据全部位于 TEMP 的新唯一目录；清理需人工再次确认。G6A 不提供扫描或哈希用户私人数据目录的工具。

构建仍使用可选 PyInstaller 6.16.0，不作为运行依赖。pip 可能访问网络，只在用户输入 `ALLOW PYINSTALLER BUILD INSTALL` 后执行。G6A 没有执行构建、安装依赖或联网；未生成 Windows 可执行包。

## 验证结果

- G5 原有 **541 项**全量回归，加 G6A **17 项**专项：合计 **558 passed**。
- G3 独立权限反例：1 passed。
- `compileall`、预检工具自检、源码 ZIP CRC 与 SHA-256 检查通过。
- 当前 Linux 实际运行预检，正确输出 `BLOCKED_PLATFORM`（退出码 2）。合成 Windows 条件测试只验证分类/路径逻辑，不代表 Windows API 行为。
- 完整日志见 [`TEST-RESULTS-SB-008B-G6A.md`](TEST-RESULTS-SB-008B-G6A.md) 与 `test-results/`。

## 实际环境和停止边界

当前环境为 Linux，Tk 无 DISPLAY，PowerShell 与 Windows 均不可用。真实 Windows 预检、PowerShell 执行、NTFS/junction、Windows GUI、Defender/SmartScreen、PyInstaller、签名、onedir 烟测、断网和目标机性能均 `NOT RUN`。没有取得目标机、供电适配器、CPU/GPU/RAM 性能数据，也没有安装/下载模型。

上机步骤见 [`docs/SB-008B-G6A-WINDOWS-PREPARATION.md`](docs/SB-008B-G6A-WINDOWS-PREPARATION.md)，逐项操作与证据栏见 [`docs/SB-008B-G6A-TEST-MATRIX.md`](docs/SB-008B-G6A-TEST-MATRIX.md) 和 [`docs/SB-008B-G6A-EVIDENCE-TEMPLATE.md`](docs/SB-008B-G6A-EVIDENCE-TEMPLATE.md)。Cloud 完成 G6A 后停止，等待总控裁定。
