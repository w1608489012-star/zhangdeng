# SB-005A-FIX-01 交付说明

## 修复范围

按总控定点整改令修复 Win32 ctypes API 注册问题，不升级 SQLite schema v9，不改变窗口枚举、身份复核、逐次授权、执行审计或标题隐私边界。

## 变更清单

- `src/super_brain/windowing.py`
  - `DwmGetWindowAttribute` 使用 `ctypes.c_int32` 表示有符号 32 位 HRESULT。
  - 将 `FILETIME` 两个字段明确声明为固定宽度 `ctypes.c_uint32`。
  - 明确使用指针宽度的 `ctypes.c_ssize_t` 作为 `GetWindowLongPtrW` / `GetWindowLongW` 返回类型，并在 32 位入口缺失时回退至 `GetWindowLongW`。
  - DWM DLL 或入口点不可用时禁用可选 cloaked-window 检查，继续使用其余窗口 API。
- `tests/test_v05a_fix01_win32_abi.py`
  - 新增 6 项模拟 DLL 的接口注册和 ABI 声明回归。
- `test-results/SB-005A-full-suite.txt`
  - 更新为本次 250 项全量运行记录。
- `TEST-RESULTS-SB-005A-FIX-01.md` 与专项测试输出
  - 记录复验、代码级接口检查和环境限制。

未改动数据库结构、运行时依赖或 Windows 系统设置；无联网、提权、进程控制或其他新运行行为。

## Win32 声明审查

已逐项核对本模块调用的 `user32`、`kernel32` 与可选 `dwmapi` 函数 `argtypes` / `restype`。指针和 `LONG_PTR` 返回值采用指针宽度类型；`FILETIME` / HRESULT 使用固定 32 位成员或结果类型。总控提供的复现脚本已通过，附加测试覆盖了全部注册签名以及 DWM 缺失降级。

这些结果来自 Linux 上的模拟 DLL 和代码级类型检查，不是 Windows ABI 的实机调用验证。Windows 11、Python 3.10+ 32 位和 64 位环境的真实 GUI / DWM 行为仍未验证。

## 测试结果

- 原有全量 244 项全部保留并通过。
- 新增 6 项回归通过，全量 **250 项通过，0 失败，0 错误**。
- 总控独立复现脚本：**2/2 通过**。
- Python `compileall`：通过。
- SQLite schema 仍为 v9；无迁移。
- 运行依赖仍为零第三方包；不需要联网。

可复现命令和环境详见 `TEST-RESULTS-SB-005A-FIX-01.md`。

## 交付归档

- 源码：`SB-005A-FIX-01-source.zip`
- SHA-256：见 `SB-005A-FIX-01-source.zip.sha256`
- Windows 11 实机测试未完成；不声明 Windows 打包或实机验收通过。

本批完成后停止施工，等待总控复验；不启动 SB-005B 或其他后续范围。
