# 掌灯 V2｜Windows 11 UAT01-FIX01 阶段报告

日期：2026-11-16（Asia/Taipei）  
分支：v2-win11-codex-uat01  
本轮起始提交：e66694c0ccc086fc7e0b64aacaf34f0bb6813dd9  
基线：v2-upload-20261116 / f241be8140e6c90a4b7ec7af332c0e5a23b33093

## 阶段状态

本轮完成了 UTF-8 兼容性修复、无 UTF-8 模式环境变量的全量 Python 测试，并直接启动了 Qt Quick 可见窗口。按用户要求暂停后续验收。

真实窗口已由用户确认可见。用户只确认了首页到工作空间的切换；其余功能按反馈保留为 NOT_RUN。没有据此认定整个 Qt 验收通过，也没有冻结 V2 技术架构。

## 任务 A：UTF-8 根因与修复

首次测试的 7 项 UnicodeDecodeError 来自测试代码的 Path.read_text() 默认编码，而不是 Qt、样机业务逻辑或测试 fixture 内容损坏。

本机隔离 venv 的 Python 3.12.4 默认文本编码为 cp936，utf8_mode=0。首次失败日志中，Python 将 UTF-8 的源码、XAML、Tauri JSON 配置和 common/fixture.json 按 GBK 解码，产生 UnicodeDecodeError。运行诊断时 PYTHONUTF8 与 PYTHONIOENCODING 均未设置。

已在以下 V09 测试文件中，对所有无编码参数的仓库文本读取指定 encoding=utf-8，共修复 12 处：

- tests/test_contracts.py
- tests/test_preview_guard_v06.py
- tests/test_source_structure.py

未修改 V1、样机业务逻辑或系统编码设置。

### 修复后测试

命令：python -m unittest discover -s tests -q  
工作目录：V09 隔离实验工程  
Python：仓库内 .venv-win11-uat  
PYTHONUTF8：unset  
PYTHONIOENCODING：unset  
默认编码：cp936；utf8_mode=0  
临时目录：TEMP/TMP 重定向到实验工程内的 .uat-tmp，仅供合成测试使用

结果：**PASS**，80 项运行、50 项通过、30 项平台专属跳过、0 项失败。原始失败记录和修复后记录均保留在 FIX01 证据目录。

## 任务 B：Qt Quick 可见窗口

启动前在当前 PowerShell 进程中移除了 QT_QPA_PLATFORM、QT_QUICK_BACKEND、PYTHONUTF8、PYTHONIOENCODING。记录的启动环境中 Qt 两个变量均为 unset。

启动命令：在 V09 隔离实验工程目录运行 ..\..\..\..\.venv-win11-uat\Scripts\python.exe .\qt_quick_pyside6\main.py。完整脱敏启动日志见 qt_visible_launch.log。

- **真实窗口可见：PASS（用户确认）**。用户确认首页和工作空间页面正常显示；没有报告明确启动错误。
- **首页 → 工作空间：PASS（用户确认）**。
- **文件工具、设置中心页面：NOT_RUN**。
- **编辑并保存：NOT_RUN**。输入框和保存/预览按钮已显示，尚未执行操作。
- **搜索“报告”：NOT_RUN**。
- **取消反馈：NOT_RUN**。
- **窗口尺寸/缩放：NOT_RUN**，没有测试指定尺寸。
- **关闭后退出：NOT_RUN**。取样时窗口进程仍运行，因此没有退出码；关闭操作未执行。
- 用户观察到左侧“首页”和“工作空间”两个导航按钮同时呈蓝色。记录为待核查观察，不据此判定缺陷。
- 用户报告已截取首页和工作空间截图，但本轮对话及工作区未收到图像文件，因此图片没有随本报告提交。

本轮人工观察状态由用户提供；没有使用桌面自动化接口，也没有将离屏运行结果当作可见窗口证据。

## 离屏 QML 程序性测试（单独列示）

上一轮 UAT01 的 QML 离屏烟测结果为 **PASS（12/12）**，运行时使用 QT_QPA_PLATFORM=offscreen 和 QT_QUICK_BACKEND=software。其日志显示 interactive_windows11_uat=NOT_RUN。该结果只证明程序性 QML 检查通过，不等同于本轮用户确认的真实窗口可见，也不能替代未执行的交互项目。

## 边界与后续状态

- 本轮仅改动 V09 实验工程的 3 个 Python 测试文件，并新增 FIX01 报告/证据。
- 没有安装 .NET SDK、Rust、npm 或系统级工具。
- 未访问 V1 main、真实个人文件或正式数据库。
- 后续页面交互、指定尺寸缩放、关闭行为及截图文件归档暂缓；本报告如实保留 NOT_RUN。
- 本轮结果不构成架构选择或正式 V2 发布结论。
