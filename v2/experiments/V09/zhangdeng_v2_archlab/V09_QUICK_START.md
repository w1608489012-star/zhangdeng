# 掌灯 V2｜V09 Qt Quick 原生引擎验证

**身份：隔离技术样机，不是掌灯 V2 正式软件。** 继承 V08 的源代码和测试；保留 V06–V08 在 GitHub 原目录。V1 `main` 不动。

## 本轮改变

1. `qt_quick_pyside6/Main.qml`：为四个页面、窗口与关键状态反馈增加稳定 `objectName`，不更改现有视觉样式。
2. `qt_quick_pyside6/gui_smoke_v09.py`：真正用 PySide6/Qt Quick 的 QML 引擎实例化 `QQuickWindow`，检查窗口尺寸、四页面显示状态、工作空间编辑/保存/预览、合成文件搜索/预览/模拟确认、主题和密度切换、停止状态反馈，并把可核验的 JSON 输出到标准输出。通过 `offscreen + software` 平台运行，不需可交互桌面。
3. `tests/test_v09_qml_smoke_static.py`：本地源代码结构测试，只验证烟测入口和标识齐全；**不代表 Qt 窗口运行。**
4. `.github/workflows/v2-native-smoke-v09.yml`：Windows Server 2025 CI 安装 PySide6，启动 Qt Quick QML 引擎；独立构建 Tauri 候选的 TypeScript/Vite 前端。严格区分前端编译与原生 Tauri 应用运行。

## 本地 Linux 已执行

```
python -m unittest discover -s tests -q
# 80/80 PASS
python -m py_compile qt_quick_pyside6/gui_smoke_v09.py
# PASS
```

本地未安装 PySide6，QML 引擎未在本地实际启动。请以 GitHub Actions 产生的原始 JSON、CI 结论为准。

## 在已经安装 PySide6 的 Windows 上运行

进入 `zhangdeng_v2_archlab`：

```powershell
$env:QT_QPA_PLATFORM='offscreen'
$env:QT_QUICK_BACKEND='software'
python qt_quick_pyside6/gui_smoke_v09.py
```

`passed` 与 `failed` 是本次真实执行结果字段；只要 QML 加载、绑定或断言失败，进程退出代码为非零。不会向 V1 或用户私人路径写入数据。

## 尚未完成的关口

- Windows 11 真实屏幕、DPI、键盘焦点、滚动条、鼠标点击、安装与用户 UAT。
- WinUI 3 的 XAML GUI 编译/启动（此前 C# 合同编译不等同）。
- Tauri/Rust 原生 app 编译与 WebView2 运行（前端 Vite 编译不等同）。
- 真实用户文件操作和操作执行前的文件身份防竞争校验。
