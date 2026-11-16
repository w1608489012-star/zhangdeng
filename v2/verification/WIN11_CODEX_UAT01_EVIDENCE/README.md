# UAT01 证据索引

本目录保存本轮实际执行的脱敏日志。日志中的用户路径被替换；不含主机名、用户名、令牌或真实个人文件内容。

- environment.txt — Windows/API 版本、工具可用性、基线与隔离分支。
- python_unittest.log — Python 测试的首次运行；GBK 默认编码导致 7 项错误，30 项跳过。
- python_unittest_utf8_rerun.log — 设置进程级 UTF-8 后的复跑；80 项运行、50 通过、30 跳过、0 失败。
- qt_py_compile.log — QML 烟测入口脚本语法检查。
- qt_dependency_versions.log — 隔离 venv 中 PySide6、Qt、shiboken6 版本。
- qt_qml_offscreen_smoke.log — QML 离屏程序性对照，12/12；明确不代表可见窗口通过。
- qt_visible_interaction.log — 可见窗口和 T01–T09 的 NOT_RUN 原因。
- winui_build.log — WinUI 构建因 dotnet 缺失而 NOT_RUN。
- tauri_frontend_build.log — npm run build 因 npm 缺失而 NOT_RUN。
- tauri_native_build.log — cargo build 因 cargo 缺失而 NOT_RUN。
- screenshot_status.md — 截图 NOT_RUN 状态与原因。

本轮没有生成截图文件：桌面控制运行时在启动应用之前无法初始化。离屏 QML 结果没有被用作截图或真实交互证据。