# V0.15 Rendering 与可访问性程序证据

本文件记录原生 QML 独立设计样板的程序验证；它不代表《掌灯》正式应用的 GUI 验收。

## 样板范围

- `native-qml/Main.qml`：合成首页、工作空间列表/详情、组件展示和 10,000 行虚拟列表。
- `native-qml/controls/`：公共 token、按钮、输入框、下拉框、复选框、开关、导航项、标签、状态提示、权限卡、空态、卡片、滚动条和原创图形。
- `native-qml/run_v015_native.py`：默认离屏验证；只有用户主动带 `--visible` 才创建可见 Qt 窗口。
- `native-qml/launch_visible.ps1`：用户自行启动的版本校验入口。它不会启动掌灯业务程序。
- 所有内容只使用合成记录；没有连接 V1/V2 业务服务或数据库。

Qt Quick Controls Basic 仅提供键盘与辅助语义基础；按钮、输入、下拉弹层、导航、状态和图形使用项目 QML 组件重绘。系统字体仅在进程中载入，没有分发或安装字体。

## 运行环境与结果

本次使用 Windows 11 执行宿主、Python 3.12.4、PySide6 6.8.3 / Qt 6.8.3、Qt Quick Controls Basic。宿主探针返回系统 DPI 96、屏幕 DPR 1.0；图片由 offscreen/software 后端生成。

| 验证项 | 结果 | 证据与边界 |
|---|---|---|
| 原生 QML 交互 | PASS 17/17 | `evidence/native-qml/native-validation-scale-1_0.json`；0 条 QML 警告。涵盖五个路由、键盘导航、Return/数字键盘 Enter/Space 各打开一次预览、Esc 取消、Ctrl+K、下拉键盘选择、Tab/Shift+Tab 焦点、复选框、减少动画开关。 |
| 主题/密度/窗口矩阵 | PASS 12/12 捕获 | 蓝天/星夜 × 标准/紧凑 × 900×650、1366×768、1920×1080；DPR 1.0 的 Qt 离屏图。 |
| 代表性附加画面 | PASS 3/3 | 组件页、授权预览弹窗、虚拟列表；均为 offscreen。 |
| 列表虚拟化 | PASS | 模型 10,000 行，当前可见 delegate 16 个；不是一次创建 10,000 个控件。 |
| Qt 缩放模拟 | PASS 1.25、1.5 | 1366×768 逻辑画布分别输出 1708×960 和 2049×1152；只证明 Qt scale-factor 模拟可运行，不能代表 Windows 实机 DPI。 |
| 系统字体 | PASS | 当前进程通过系统现有 `msyh.ttc` 解析到 Microsoft YaHei UI；未安装、复制或修改系统字体。 |
| 对比度候选检查 | PASS 22/22 | `evidence/token-contrast.json` 中蓝天/星夜普通文字候选组合达到至少 4.5:1。只检查已列出的 token 对，不是完整 WCAG 一致性认证，也没有替代实机控件边界检查。 |
| 首帧时间 | 约 1.02–1.15 秒 | 三次隔离离屏启动的一次观测；不是正式应用启动 SLA 或长期性能结论。 |
| 进程工作集 | 92,016,640 bytes（约 87.8 MiB） | 在 1.0 scale 这次样板运行采集；仅为单次样板观测。 |
| 可见 Windows 窗口 / 实机 DPI | NOT_RUN | 本轮没有调用 Computer Use，也没有打开可见窗口；100%/125%/150% 的真实显示设置均未验收。 |

## 辅助操作合同

样板保持 Qt Controls 的按钮、输入、下拉、复选框、开关、标签页与对话框类型。程序事件确认 Return、数字键盘 Enter 和 Space 统一打开同一预览入口且不双触发，Esc 可取消；Ctrl+K 仅打开应用内搜索面板，不注册全局热键。减少动态效果开关连接到 token 状态。该样板不含确认执行按钮，也不执行真实业务。

状态颜色带有文本标签；本轮有普通文字的候选对比计算，但没有完成所有悬停/按下/禁用/焦点/错误组件在真实桌面上的逐项视觉检查。Lighting 因此保留 PARTIAL。
