# 掌灯 V2｜V08 Windows 自动化证据入口

**项目身份：** V08 是基于 V07 的隔离技术实验，不是正式 V2 产品。

## 新增的实际工程内容

- 将三架构公共实验的 **Python/TypeScript/C# 合成业务合同** 和现有 **Windows/NTFS 临时目录文件操作检查** 串入 GitHub Actions 的 Windows 执行环境。
- 新增 `tools/windows_ntfs_v08_gate.py`：以**实际每个测试案例**判定 Windows 报告；7 个必需案例必须全过，符号链接权限项允许且必须明确标记 `NOT_RUN`。拒绝报告缺项、重复项、虚假的“全部通过”、文件系统不是 NTFS、缺少安全边界标记等。
- 新增 `tests/test_windows_ntfs_v08_gate.py`：8 项判定器单元测试。
- Windows CI 第三次实跑确认三个语言 19/19 合同一致、8 个 NTFS 操作案例均 PASS，但临时数据库连接未释放导致目录清理失败；已修复 SQLite 显式关闭并新增 1 项回归。最终 CI 结论仍待重新验证。
- CI 仅在 `v2-upload-20261116` 分支触发；**不合并、不发布、不改 V1**。

## 本地已执行

Linux 环境，`python -m unittest discover -s tests -q`：**77/77 PASS**（V07 68 + V08 8 项结果门禁测试 + 1 项 SQLite 句柄清理回归）。Linux 不能运行 Windows NTFS 检查，亦不等价于 Win11 原生验收。

## GitHub 上的 Windows 验证

查看仓库的 **Actions → Zhangdeng V2 V08 Windows NTFS and contracts**。

- Runner 预定 `windows-2025`：这是 **GitHub 托管 Windows Server 2025**，**不是 Windows 11**。
- 需要成功安装/启用 Python 3.12、Node.js 22、.NET 10、TypeScript 依赖。
- 运行 76 项跨平台 Python 测试（Windows 上会跳过仅适用于 POSIX 的项目）、TypeScript 专项和公共合同、C# 独立合同执行与三语言快照对照、Windows NTFS 临时文件检查。
- 机器自建 `TemporaryDirectory` 中写入/重命名合成文件；不接受用户路径，不触碰 V1 安装目录/个人数据。
- 将日志和验证 JSON 保存为 Actions artifact；CI 报绿才可记为 GitHub Windows Server 证据。单独脚本在本地通过不等于云端通过。

**边界：** 这轮即使 CI 全绿，也只意味着独立业务合同和 NTFS 临时数据测试通过。C# 合同编译不等于 WinUI 3 GUI 编译；不包含 Qt 原生窗口、Tauri 应用、屏幕/DPI/键盘、安装包、Windows 11 用户验收。下一关仍须真实 GUI/UAT。
