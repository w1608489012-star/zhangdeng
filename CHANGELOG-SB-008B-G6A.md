# SB-008B-G6A 变更清单

## 修改

- `build_windows.ps1`：增加 Windows 与非提升会话门槛、Python 最低版本检查、PyInstaller 安装前明确确认、离线固定版本路径和拒绝覆盖既有构建成果。

## 新增

- `tools/windows_preflight.py`：只读、脱敏的上机前检查。
- `tools/Run-G6A-IsolatedSmoke.ps1`：标准用户和人工确认门、进程级 `LOCALAPPDATA` 隔离、合成数据 GUI 烟测。
- `tools/seed_g6a_test_data.py`：在新建 TEMP 沙箱中创建合成 schema v12/v3/v1 数据。
- `tools/Cleanup-G6A-TestData.ps1`：对有标记、位于 TEMP、非重解析点且规模受限的数据目录进行交互式清理。
- `tests/test_sb008b_g6a_prep.py`：17 项专项自动化测试；无真实用户数据访问。
- `README-SB-008B-G6A.md`、`docs/SB-008B-G6A-*.md`：操作说明、兼容性、日志收集与脱敏、G6B 测试矩阵及证据模板。
- `SUBMISSION-SB-008B-G6A.md`、`TEST-RESULTS-SB-008B-G6A.md`：候审交付与结果说明。

## 保持不变

- SQLite schema v12、私人资料库 schema v3、技能模板 JSON v1。
- SB-008A-G5 源码包与其 SHA-256；G6A 工程在独立副本中制作。
- 现有运行依赖、权限/执行逻辑、数据库内容及用户真实数据。

## 边界

- 未构建 Windows 可执行文件；未安装 PyInstaller 或运行依赖。
- 未运行 Windows、PowerShell、GUI、NTFS、Defender、断网或目标机器测试。
- 未添加网络功能、遥测、系统服务、自启动或模型。
