# 掌灯 V2｜V08 验证记录（2026-11-16）

- GitHub 分支：`v2-upload-20261116`。
- 变更：Windows Runner 自动化 + 严格 NTFS JSON 验收门禁；V07 样机业务代码不改，历史目录保留。
- 本地执行环境：Linux，非 Windows。
- **本地 Python：76/76 PASS**（包含 8 项 V08 gate 单测）。
- 本地 V07 的 TS 合同、专项及浏览器回归：保留已有通过记录；V08 不宣称增添新 native GUI 证据。
- **Windows GitHub Actions：在 workflow 真实运行并读回结果前标记 PENDING**。
- **Windows 11 GUI / Windows 11 本机人工验收：NOT_RUN**。
- **WinUI 3 UI、Qt Quick GUI、Tauri 桌面应用原生启动：NOT_RUN**。
- **V1 GitHub main：未经修改**。

本报告不预写云端测试结论。查看对应 Actions run 的 job/日志之后，才更新 Windows 证据状态。
