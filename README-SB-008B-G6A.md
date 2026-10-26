# SB-008B-G6A 上机准备包

本目录以唯一通过 hash 核验的 SB-008A-G5 源码包为父版。根交付目录中的 `SuperBrain_SB008A_G5_Source.zip` 是核验副本。G6A 准备 Windows 11 上机，不执行用户真机部署或最终验收。

## 文件入口

- [Windows 预检、隔离启动、备份与构建说明](docs/SB-008B-G6A-WINDOWS-PREPARATION.md)
- [G6B 测试矩阵](docs/SB-008B-G6A-TEST-MATRIX.md)
- [可填写证据模板](docs/SB-008B-G6A-EVIDENCE-TEMPLATE.md)
- [测试日志收集与脱敏说明](docs/SB-008B-G6A-LOG-COLLECTION.md)
- [施工与测试结果](SUBMISSION-SB-008B-G6A.md) / [测试报告](TEST-RESULTS-SB-008B-G6A.md)

## 快速检查

Linux 开发环境可运行不接触用户数据的检查：

```bash
PYTHONPATH=src python tools/windows_preflight.py --self-test
PYTHONPATH=src python -m pytest -q tests/test_sb008b_g6a_prep.py
```

Windows 11 标准用户会话的预检命令：

```powershell
py -3 .\tools\windows_preflight.py
```

该工具只读检查，不打开数据库、不列出正式 app-data 文件、不输出绝对路径。G6A 隔离 GUI 烟测会明确要求输入确认短语、在 TEMP 生成合成 v12/v3/v1 数据，并保留测试目录供检查：

```powershell
.\tools\Run-G6A-IsolatedSmoke.ps1
```

检查完后，使用 `Cleanup-G6A-TestData.ps1` 的人工确认流程删除脚本所创建的 TEMP 沙箱。不要在真实 `%LOCALAPPDATA%\SuperBrain` 上运行迁移或清理。

## 构建提示

Windows onedir 构建脚本会先核对标准用户 / Python，再在运行 pip 前要求 `ALLOW PYINSTALLER BUILD INSTALL`。PyInstaller 是可选构建期依赖，可能联网下载；不同意时脚本不会创建 venv 或调用 pip。G6A 开发容器没有 Windows/PowerShell，未构建或测试可执行包。

任何 Windows、NTFS、真实 GUI、断网、杀软、签名、硬件及目标性能结果，在证据模板实际填写前均保持 `NOT RUN`。源包 SHA-256 见随包 `.sha256` sidecar。
