# FINAL-BATCH03｜V0.15 现代生产力设计候选报告

**状态：设计候选已交付，未冻结。** 四个 MMLR 阶段的设计和离线样板成果已形成；真实可见 Windows GUI、系统 DPI 和最终用户视觉裁决仍未执行。

## 工程身份与范围

- 仓库：`w1608489012-star/zhangdeng`
- 分支：`v2-final-batch03`
- 工程父版：V0.14 交付源码 `e6f7ab54df85aa8ba003eeef6c698d2df2efda15`，Tree `1d1c679fecfc001ee34a6920f5e42a482feaca5c`
- V0.13 视觉父版：归档原型 Blob `b0399623419a71e4ab3047deb07c4a4b8382c549`
- 本轮只增加 `v2/design-research/` 研究文件、独立 HTML 原型、QML 样板及离线证据；没有修改正式应用、V1、业务服务、测试批准清单或 EE01。
- V0.14 的原始报告、41/41 HTML 记录、11/11 QML Spike 记录、43 项入口映射和整改账本均保留，未覆盖或改写。它们是既有证据，不计作本轮重新运行。

## MMLR 阶段交付

| 阶段 | 状态 | 主要产物 |
|---|---|---|
| Model | PASS | `v2/design-research/v015/MODEL_V0.15_INFORMATION_ARCHITECTURE.md`、`V015_WIREFRAMES.md`、`V015_BUSINESS_ENTRY_MAP.md`。恢复六大主导航：工作台、工作空间、文件、自动化、资料与技能、全部工具；设置独立直达，Ctrl+K 只搜索和定位。保留 26 个正式页面和 43 个稳定 UI ID。 |
| Material | PASS | `DESIGN_SYSTEM_V0.15.md`、`V015_REFERENCE_SYNTHESIS.md`、双主题/双密度 token、15 个 QML 模块（含 tokens、原创图形与可复用控件）及 `ICON_ASSET_LICENSES.md`。不依赖外部图标包/字体资源。 |
| Lighting | PARTIAL（离线程序检查通过） | `V015_LIGHTING_AND_INTERACTION.md`、可交互独立 HTML 原型，保留授权分层、取消、UNKNOWN、空/失败分离、键盘和焦点合同。逐项真实用户可读性与实机视觉验收仍未完成。 |
| Rendering | PARTIAL | 独立原生 QML 首页、工作空间双栏、命令面板、授权预览弹窗和组件展示；17/17 程序交互、离屏截图矩阵通过。真实可见 Windows 窗口及真实 DPI 未运行。 |

## 43 项与业务合同

最新映射见 `v2/design-research/v015/V015_BUSINESS_ENTRY_MAP.md`。43 个既有稳定 ID 逐项映射至页面、页签、弹窗或详情；多个 ID 合理共用页面，不机械新增 43 个页面。首页样板围绕继续工作、常用入口、四次元口袋、任务及设备状态组织。对象权限、执行结果和服务可用性仍以真实既有服务为准；原型合成状态不会成为业务回执。

视觉方向沿用蓝天/星夜、蓝白红金、原创灯火标和四向口袋。采用内容优先、少量工作域面板、低噪导航、稳定键盘焦点；拒绝 Qt 默认皮肤直接换色、过度模糊和持续动画。官方资料的吸收与原创转译见 `V015_REFERENCE_SYNTHESIS.md`，不是对单一产品视觉的复制。

## 测试与视觉证据

本轮在既有 Windows 环境运行 Python 3.12.4、PySide6/Qt 6.8.3：

- HTML 原型：10/10 交互检查，43 个稳定 ID，12/12 Edge headless 截图。覆盖导航、设置入口、中文 Ctrl+K 过滤、主题/密度状态和预览取消。
- 原生 QML：17/17 offscreen 程序交互检查，0 条 QML 警告；含 Return、数字键盘 Enter、Space、Esc、Ctrl+K、下拉键盘操作、Tab/Shift+Tab、开关/复选框及 10,000 行列表虚拟化（16 个可见 delegate）。
- 截图：HTML 12 张；QML 12 张基础主题/密度/尺寸矩阵、3 张组件/弹窗/列表附加图、2 张 Qt scale-factor 图。均标注为离线捕获或 offscreen，不是可见 Windows 截图。并排对照见 `evidence/comparisons/`，完整索引见 `evidence/INDEX.html`。
- 22/22 候选正文对比组合通过 4.5:1 门槛。此为 token 对比计算，不构成完整 WCAG 认证或实机状态验收。
- 样板首帧约 1.02–1.15 秒；1.0 scale 一次工作集观测为 92,016,640 bytes。仅为本轮样板测量，不外推完整产品或长期性能。
- 125%/150% 是 Qt scale-factor 模拟。真实可见窗口、真实 Windows DPI 100%/125%/150%、用户键鼠、弹窗实机定位：**NOT_RUN**。
- 因只修改设计研究/独立样板，没有变更正式源码或 EE01 哈希，本轮未重跑 29 个业务 approved 范围；此项不代表本轮重新验收业务回归。

## 文件与启动

- 完整交互原型：`v2/design-research/prototypes/zhangdeng-v2-four-dimensional-v15.html`
- QML 样板：`v2/design-research/v015/native-qml/Main.qml`
- 原生样板启动与版本检查：`v2/design-research/v015/native-qml/launch_visible.ps1`
- 说明：`v2/design-research/v015/README_V0.15.md`
- 截图索引：`v2/design-research/v015/evidence/INDEX.html`
- Rendering/可访问性结果：`v2/design-research/v015/V015_RENDERING_AND_ACCESSIBILITY.md`
- 离线图片和原型独立压缩包在本地交付目录提供；它们不包含用户数据或环境凭据。

## MMLR 总结与剩余门槛

- **Model：PASS**——页面、对象、返回上下文与 43 项责任映射清楚。
- **Material：PASS**——候选 token、语义组件和原创资源有集中定义。
- **Lighting：PARTIAL**——程序状态与文本对比候选达标；实机可读性、焦点状态和用户体验尚待可见验收。
- **Rendering：PARTIAL**——HTML/QML 离线样板可复核；真实窗口和 DPI 未验。

下一步由总控集中审核、Neon 独立验收及用户视觉裁决决定。不得据此宣告设计冻结或启动 Batch 04。

## 最终体验准备补充：N-03 样板交互修复

Neon 独审登记的 N-01 至 N-07 已逐项进入 [FINAL-BATCH04 施工责任账本](FINAL_BATCH04_RESPONSIBILITY_LEDGER.md)。其中 N-03 已在 V0.15 独立 QML 样板完成最小修复：Repeater delegate 显式声明 required index，原 app.navigate 路由不变。正式应用未修改。

定向 RED→GREEN 检查使用 Python 3.12.4、PySide6/Qt 6.8.3 和 offscreen 鼠标事件。修复前四个候选点击均记录 ReferenceError: index is not defined，路由没有改变；修复后四个候选分别导航到预期样板页，0 条 QML 警告，预览计数及弹窗状态不变。检查没有连接业务服务、数据库或执行接口。记录见 [RED](../design-research/v015/evidence/command-palette-click-fix01/red.json) 和 [GREEN](../design-research/v015/evidence/command-palette-click-fix01/green.json)。未重跑完整矩阵；这不是可见 Windows 桌面验收。

用户可按 README 中的命令，从已核验环境启动最新样板。以仓库根目录为当前目录时：

    python -B .\v2\design-research\v015\native-qml\run_v015_native.py --visible --width 1366 --height 768 --theme sky --density standard

启动方式可切换 900×650 / 1920×1080、sky / night、standard / compact。该程序只展示合成数据，不连接业务数据库或执行真实任务。本次未调用 Computer Use、未修改系统设置；可见桌面体验由用户自行进行。

## Git 交付身份

V0.15 按 Model → Material → Lighting → Rendering 分阶段提交；当前分支保留 V0.14 父版及既有本地历史。最终 Rendering 提交的 Commit、Tree、Parent、干净工作树和 Bundle 验证状态以本次交付回执为准。Git 提交无法在其自身文件内容中无循环地记录自己的 SHA；最终 SHA 会在随报告交付的回执和交付包说明中给出。

## 保持边界

V1/main 冻结；FILE-CORE03 `LOCKED`；V03B `UNRESOLVED`；REM-005 `MITIGATED`；五个 `static_only` 范围保持锁定。未调用 Computer Use，不修改系统设置，不推送、不合并、不发布，不启动 Batch 04。

## V0.15 Lighting / Rendering 收口补充

**本节记录本次视觉整改后的候选结果，不代表最终设计冻结。** 延续蓝天与星夜方向，背景和卡片以柔和表面色为主，品牌色集中用于主操作、语义状态和局部标记；没有把星夜整体调浅。V0.14 和此前 V0.15 的历史证据保持原样。

- 蓝天/星夜候选 token 对比检查：26/26 通过普通文本 4.5:1 门槛；次级正文 `mutedInk` 在四类主要表面均达到 7:1，最低值为蓝天画布上的 **7.182:1**。证据：`v2/design-research/v015/evidence/token-contrast-visual-fix01.json`。这是候选组合计算，不是完整 WCAG 认证。
- QML 双主题像素复核：每主题 10 项布局/渲染检查通过、16 张截图、0 条 QML 警告；截图记录 Python 3.12.4、PySide6 6.8.3、Qt 6.8.3。主按钮与危险按钮的正常、悬停、按下文字颜色均按捕获像素与其实际底色核对；最低实测对比度为蓝天主按钮悬停态 **5.029:1**、星夜危险按钮按下态 **6.211:1**。导航选中/悬停文字像素在双主题均通过，最低实测 **11.323:1**。悬停通过默认关闭的设计预览状态渲染；按下态由 QtTest 指针按压生成。证据 JSON：`v2/design-research/v015/evidence/native-qml-visual-fix01/visual-render-checks-sky.json`、`visual-render-checks-night.json`。
- 窄窗首页口袋中心与四个入口不相交；工作空间 900×650 改为单栏并可纵向滚动，1366×768 保持列表/详情双栏；两种尺寸的状态标签、列表留白及授权弹窗按钮底距检查通过。首页 1920×1080 内容限制最大宽度，避免横向拉伸。
- HTML 原型沿用同一柔和表面、文字与导航层级：10/10 交互检查、12/12 离屏捕获通过，截图存于 `v2/design-research/v015/evidence/prototype-visual-fix01/`。原有 17/17 QML 交互、10,000 行虚拟列表及历史截图没有重跑或覆盖。
- 本次没有运行正式业务回归，也没有启动可见 Windows 窗口。真实鼠标悬停、实机键盘焦点、DPI、可见 GUI：**NOT_RUN**；以上 QML/HTML 图片均为离屏渲染，不能替代实机体验。Lighting 与 Rendering 仍为 **PARTIAL**，等待用户和总控视觉裁决；不宣告设计冻结。

本次补充证据均位于 `v2/design-research/v015/evidence/`，旧证据保留。未修改正式应用业务代码、V1、EE01 白名单或批准测试节点。
