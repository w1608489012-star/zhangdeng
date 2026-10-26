# SB-008B-G6A 兼容性核对

## 继承格式

| 数据 / 程序层 | G5 基线 | G6A 处理 |
|---|---:|---|
| 主 SQLite | v12 | 保持 v12，不迁移、不清空 |
| 私人资料库 SQLite | v3 | 保持 v3；烟测只在合成 TEMP 沙箱建一条合成闪记 |
| 个人技能模板 JSON | v1 | 保持 v1；烟测只创建空 synthetic cards 列表 |
| 运行依赖 | Python 标准库 | 无新增 |
| 构建期依赖 | PyInstaller 6.16.0（可选） | 保持固定版本；安装门槛见 `build_windows.ps1` |

运行程序首次打开的主数据位置由 `config.default_data_dir()` 决定：Windows 使用 `%LOCALAPPDATA%\SuperBrain`（若该变量缺失则使用 `%USERPROFILE%\AppData\Local\SuperBrain`）。`app.main()` 计算此目录后打开主库并传给所有模块；私人库和模板分别固定在同一 data_dir 下。G6A 没有改变任何持久化路径或 schema。

## 启动接口

源码启动入口为 `py -3 -m super_brain`，`run_super_brain.py` 是 PyInstaller 入口。运行依赖仅 Python 标准库及 Tk。程序入口在非 Windows 平台明确拒绝启动监测 GUI；Linux 的预检结果应为 `BLOCKED_PLATFORM`。

`windows_preflight.py` 是独立标准库工具，不会启动 Super Brain，也不会访问 SQLite。它将绝对路径、数据库正文、账户名、私人文件名和杀软配置排除在输出之外。Windows token 是否提升由只读 Win32 查询提供；账户是否属于管理员组不由脚本验证，须人工确认。

## 隔离烟测的路径兼容

`Run-G6A-IsolatedSmoke.ps1` 保存并临时覆写当前 PowerShell 进程的 `LOCALAPPDATA`、`PYTHONPATH` 和测试标记变量。退出后恢复环境变量。Python seed helper 要求 Windows、TEMP 内唯一 root、准确 ownership marker 和未创建的 LOCALAPPDATA 子路径才写入；它创建的是三种兼容版本的合成数据，路径检查通过后验证所有产物均在 TEMP root 内。

该 smoke 模式只验证新环境首启，不模拟旧 schema 迁移。任何未来升级/迁移都必须先将已关闭应用的数据复制到测试隔离目录，再只对该副本运行；正式数据目录不作为迁移输入。

## 构建兼容边界

G6A 的历史构建依赖记录为 PyInstaller 6.16.0。G6B-WIN01-FIX01 根据用户提供的 Windows 10 启动验证将当前固定版本更新为 6.22.3，以规避已观察到的 Tcl/Tk 9 嵌入资源兼容问题。该记录不表示本开发环境重新完成了 Windows 构建；见 [`G6B-WIN01-FIX01.md`](G6B-WIN01-FIX01.md)。

Windows onedir 构建使用项目 `.build-env` 和 `requirements-build.txt`，Python 3.10+。默认脚本在运行 `pip` 前要求用户输入明确短语；依赖下载可能需要网络。`-OfflineBuild` 只复用已存在并且版本精确为 6.22.3 的项目内构建环境。构建会因已有 `dist\SuperBrain`、`build\SuperBrain` 或 `SuperBrain.spec` 输出而停止，避免覆盖候审文件。

该脚本已静态核对，G6A 容器无 PowerShell/Windows，未实际执行 PyInstaller。没有可交付的 Windows exe/onedir，也没有 Authentic Code Signature。Windows Defender/SmartScreen 状态未查询。以上事项必须在 G6B 如实填报。
