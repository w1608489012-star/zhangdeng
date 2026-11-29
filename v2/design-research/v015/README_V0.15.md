# V0.15 设计候选使用说明

**四次元 · 现代生产力**是一份交互式设计候选，不是已冻结的产品视觉规范，也不连接正式业务服务。

## 打开 HTML 原型

在文件管理器中打开：

`v2/design-research/prototypes/zhangdeng-v2-four-dimensional-v15.html`

浏览器原型支持六个主导航、设置独立入口、43 个稳定 UI ID、中文 Ctrl+K 搜索、蓝天/星夜主题、标准/紧凑密度及无副作用的预览弹窗。样例内容为合成数据。

图片总览：`v2/design-research/v015/evidence/INDEX.html`。总览中的 HTML 图片来自 Edge 无头原型捕获；QML 图片来自 Qt Quick 离屏软件渲染，均不是可见桌面截图。

## 启动原生 QML 样板

先激活已经核验的 Python 3.12.4、PySide6 6.8.3 隔离环境，再在 PowerShell 中运行：

```powershell
& .\v2\design-research\v015\native-qml\launch_visible.ps1 `
  -Python python -WindowSize 1366x768 -Theme sky -Density standard
```

支持 `900x650`、`1366x768` 和 `1920x1080`，主题可选 `sky` 或 `night`，密度可选 `standard` 或 `compact`。启动器只核对所选解释器的 Python 与 PySide6 版本，然后打开此独立样板。可绕过 PowerShell 启动器直接调用：

```powershell
python -B .\v2\design-research\v015\native-qml\run_v015_native.py `
  --visible --width 1366 --height 768 --theme sky --density standard
```

蓝天主题是默认值。脚本会清除 offscreen 平台变量并创建独立 Qt 窗口。它不启动《掌灯》业务应用、不访问真实数据库、不执行应用或工作流。实际可见窗口验收仍需在用户允许的桌面会话中手动进行。

## Batch 04 设计合同

Batch 04 正式 GUI 施工复用本目录的 V0.15 设计系统和组件规范，并遵守 [V0.15 经典设计原则补充合同](V015_CLASSICAL_DESIGN_SUPPLEMENT.md)。该补充保留现有视觉方向和已通过样板，不启动 Batch 04，也不把离屏或 HTML 证据升级为 Windows 可见验收。

## 证据边界

- `evidence/prototype/`：离线 HTML 原型交互与截图证据。
- `evidence/native-qml/`：原生 QML 样板程序测试、离屏截图及 Qt 缩放模拟证据。
- `evidence/comparisons/`：同尺寸 HTML 与 QML 截图并排对照。
- Qt 125%/150% 结果是 `QT_SCALE_FACTOR` 模拟，不代表真实 Windows 显示缩放验收。
- 真实 Windows 可见窗口及 DPI 100%/125%/150%：当前均为 `NOT_RUN`。
