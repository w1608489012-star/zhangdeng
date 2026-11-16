# UAT01-FIX01 证据索引

- python_encoding_diagnosis.log — Python 3.12.4 默认 cp936、utf8_mode=0，两个 UTF-8 环境变量均未设置。
- python_unittest_before_fix.log — 原始 7 项解码错误及 30 项平台跳过。
- python_unittest_no_utf8_env.log — 修复后测试；未设置 PYTHONUTF8/PYTHONIOENCODING，80 项运行、50 通过、30 跳过、0 失败。
- qt_visible_launch.log — 清除 Qt/Python 环境变量后的真实窗口启动命令、环境与日志；窗口进程在取样时仍打开，故没有退出码。
- qt_qml_offscreen_previous_uat01.log — 上轮离屏 12/12 程序性结果；不代表真实窗口测试。
- screenshots_status.md — 用户报告有首页和工作空间截图，但图像未附到本轮对话或工作区，故本分支未包含图片。

用户人工反馈：真实窗口可见；首页到工作空间切换成功。文件工具/设置中心、编辑保存、文件搜索、取消反馈、指定尺寸缩放和关闭行为均按用户反馈保留为 NOT_RUN。