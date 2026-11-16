# 掌灯 V2｜V08 验证记录（2026-11-16）

- GitHub 分支：`v2-upload-20261116`。
- 变更：Windows Runner 自动化 + 严格 NTFS JSON 验收门禁；V07 样机业务代码不改，历史目录保留。
- 本地执行环境：Linux，非 Windows。
- **本地 Python：77/77 PASS**（包含 8 项 V08 gate 单测及 1 项 SQLite 清理测试）。
- 本地 V07 的 TS 合同、专项及浏览器回归：保留已有通过记录；V08 不宣称增添新 native GUI 证据。
- **Windows GitHub Actions：在 workflow 真实运行并读回结果前标记 PENDING**。
- **Windows 11 GUI / Windows 11 本机人工验收：NOT_RUN**。
- **WinUI 3 UI、Qt Quick GUI、Tauri 桌面应用原生启动：NOT_RUN**。
- **V1 GitHub main：未经修改**。

本报告不预写云端测试结论。查看对应 Actions run 的 job/日志之后，才更新 Windows 证据状态。

## Windows 初轮证据（失败已保留）

- 43778205194：Windows 默认 cp1252 读取中文源文件，Python 测试失败；CI 已固定 UTF-8。
- 43778439629：Python 测试通过，但 npm 工作目录错误；已修复。
- 43778605018：Python、TypeScript、C# 的 19/19 合同一致；Windows NTFS 的 8 个案例本身均 PASS，但 SQLite 文件句柄未显式关闭造成临时目录清理失败。现已修复并加回归测试；**尚需 CI 复验才可标记整体 PASS**。
