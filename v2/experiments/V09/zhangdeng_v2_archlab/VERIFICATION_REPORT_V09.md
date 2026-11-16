# 掌灯 V2｜V09 可验证证据报告

- 日期：2026-11-16
- 版本：V09 隔离技术样机（在 V08 上增量）
- 目标：将「纸面原生框架候选」向「真正启动 Qt Quick 引擎」推进，不把 headless 加载等同于 Windows 11 桌面用户体验验收。

| 检查 | 当前证据 |
|---|---|
| Linux Python 跨平台测试 | **80/80 PASS**（含新增 3 项静态测试） |
| 新增 Qt 烟测 Python 语法 | **PASS** |
| Linux Qt QML 引擎启动 | **NOT_RUN**（本地缺 PySide6） |
| GitHub Windows Server Qt offscreen QQuickWindow | **PASS：12/12，0 失败**；已下载原始 JSON 并核对 |
| Windows Tauri TS/Vite 前端构建 | **PASS**：`dist/index.html`、JS/CSS 成果已在 Actions artifact 中核对；**不包含 Rust/WebView2 原生应用** |
| Windows Server Python 套件 | **80项已发现：50通过、30跳过、0失败**（30项为 POSIX 专属） |
| WinUI 3 原生 GUI | **NOT_RUN** |
| Tauri Rust/WebView2 原生 GUI | **NOT_RUN** |
| Windows 11 可交互 GUI/UAT/DPI | **NOT_RUN** |

**安全限制：** 所有窗口交互仅操作内存和合成 `fixture.json`；不安装、启动、读取或更改现有 V1、个人文件或本地应用数据库。Windows Server GitHub runner 不是 Windows 11。

只可在 GitHub CI 的确产生 `qt_qml_engine_v09.json` 且所有断言通过后，将 Qt 一栏改写为 PASS；不允许根据工作流已创建就判定通过。

## Windows CI 原始证据

- [GitHub Actions 成功运行 #43780607604](https://github.com/w1608489012-star/zhangdeng/actions/runs/43780607604)，工作流提交 `cdd24e9ce5d6b4470407426dba79e12ae03989a5`。
- Qt artifact `14188466320`：`qt_qml_engine_v09.json` 的 `window=QQuickWindow`、`platform=win32`、`passed=12`、`failed=0`、`interactive_windows11_uat=NOT_RUN`；另附 `python_unit_windows_v09.log`。
- Tauri frontend artifact `14187817542`：包含 `index.html`、CSS、JavaScript 和 `BUILD_STATUS.txt`，注明仅为 Windows Server 前端构建。
- **执行环境是 GitHub 托管 Windows Server 2025，非 Windows 11，Qt 使用 offscreen+software；无屏幕截图或鼠标键盘 UAT 证据。**

