# G6B-WIN01-FIX01 变更清单

- `src/super_brain/app.py`：新增按 Tk 屏幕坐标适配的居中初始尺寸与收缩后的最小窗口尺寸；把监测切换和退出按钮移入主窗口底栏，避免右侧状态卡片将按钮挤出可见区域。
- `requirements-build.txt`：构建期 PyInstaller 从 6.16.0 固定升级到 6.22.3。
- `build_windows.ps1`：离线版本校验和安装提示统一使用 6.22.3；保留 Windows、标准用户、`--onedir` 和拒绝覆盖既有构建成果的保护。
- 总控补充修订：`build_windows.ps1` 保存为 UTF-8 BOM，兼容 Windows PowerShell 5.1；专项测试加入 BOM 与 UTF-8 解码断言。
- `README.md`、G6A Windows 构建说明：更新当前构建版本并记录版本变更来源，保留历史验收记录的原始事实。
- `docs/G6B-WIN01-FIX01.md`：记录用户提供的 Windows 10 证据、代码变更和未验证边界。
- `tests/test_g6b_win01_fix01_layout.py`：新增 6 项标准库自动化测试。

没有改动监测规则、SQLite schema、权限系统、用户数据路径或已有 EXE。
