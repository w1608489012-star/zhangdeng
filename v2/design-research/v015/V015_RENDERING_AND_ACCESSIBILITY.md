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

状态颜色带有文本标签；基线状态的 token 组合检查不替代组件像素检查。Lighting 因此保留 PARTIAL。

## Batch 04 Rendering 合同

Batch 04 的实际 GUI 变更须遵守 [V0.15 经典设计原则补充合同](V015_CLASSICAL_DESIGN_SUPPLEMENT.md)。原生 QML 渲染才是正式组件外观和状态的检查对象：逐项确认实际前景/背景、图标、边界、焦点、滚动与弹窗，不以理论 Token 计算代替。

按受影响页面检查双主题、双密度和适用窗口尺寸。实际 Windows DPI 必须读取真实显示环境；Qt scale-factor 模拟仅作为逻辑缩放证据。HTML 用于原型，不抵扣原生 QML 检查；offscreen 图片不抵扣真实可见 GUI 验收。不能执行的条件分别记为 BLOCKED 或 NOT_RUN。

## V0.15 Rendering / Lighting 修正记录

本次用户要求纳入既有 Lighting、Rendering 收口；仅修改独立设计研究与 QML 样板，不改正式掌灯业务源码、V1、设计分支或 EE01 测试合同。本文前述“没有完成逐项视觉检查”描述的是修正前基线；以下记录是本次离屏候选检查结果，真实桌面验证仍未执行。

### 最小修改

- 将 QML 按钮文字 token 从可能被 QML 当作信号处理器的 `onPrimary` / `onDanger` 改为 `primaryText` / `dangerText`。原绑定实际返回无效 QColor，按钮标签渲染为黑色；现在图标和文字读取有效主题色。
- 蓝天 `mutedInk` / `subtleInk` 改为 `#3C5365`；新增浅色 `railSurface #F4F9FD` 与深色 `railSurface #14263A`，避免整块强饱和填色，同时保留星夜深色层次。
- 900×650 首页的欢迎区与四次元口袋改为上下布局；口袋中心不压入口。工作空间在窄窗改成单列并提供纵向滚动；宽窗保持列表/详情双栏，明确两列宽度，状态标签不越出详情面板。列表底部留出 10 px。授权弹窗 footer 增加 18 px 行底距，确认按钮不再贴边。
- HTML 原型采用同一侧栏色面、次级文字、导航图标、导航/标题字重和工作空间窄窗布局，减少 HTML/QML 差异；宽屏内容最大宽度与 QML 对齐为 1460 px。

### 本次新证据

| 验证 | 结果 | 范围 |
|---|---|---|
| WCAG 候选前景/背景计算 | PASS 26/26 | 蓝天/星夜，普通文字对比至少 4.5:1；所有 `mutedInk` 对画布/主表面/侧栏/raised surface 均达到 7:1。证据：`evidence/token-contrast-visual-fix01.json`。 |
| QML 实际像素颜色与状态 | PASS 10/10 每主题 | 正常、悬停、按下主/危险按钮文字像素与 QML 前景色一致；实际按钮底色抽样、文字对比均 ≥4.5:1；选中/悬停导航文字像素通过。证据：两份 `visual-render-checks-*.json` 和同目录 PNG。悬停使用样板状态预览 override，非真实鼠标悬停验收。 |
| 首页窄窗口袋几何 | PASS | 900×650，中心图形与四个入口没有矩形相交。 |
| 工作空间布局 | PASS | 900×650 / 1366×768，状态标签位于详情面板内；窄窗详情可垂直滚动；列表尾部有额外间距。 |
| 授权弹窗 footer | PASS | 900×650 / 1366×768，确认按钮与弹窗底边留白超过 12 px。 |
| HTML 原型 | PASS 10/10 交互、12/12 offscreen captures | 新图片单独位于 `evidence/prototype-visual-fix01/`，旧 `evidence/prototype/` 未覆盖。 |

所有新 PNG 均是 Qt offscreen/software 或 Edge headless 图；它们不是 Windows 可见桌面截图。真实 Windows 可见窗口、实体鼠标悬停/按下、键盘焦点及实机 DPI仍为 **NOT_RUN**。原 17/17 QML交互、10,000 行虚拟列表及既有截图保留，未重跑，也未改写其结论。

### 新截图索引

`evidence/native-qml-visual-fix01/` 含蓝天/星夜首页（900×650、1366×768、1920×1080）、工作空间（两种尺寸及900窄窗滚动）、授权弹窗（两种尺寸）、按钮正常/悬停/按下及导航选中/悬停状态。`evidence/prototype-visual-fix01/` 含最新 HTML 原型 12 种尺寸/主题/密度组合截图及交互摘要。
