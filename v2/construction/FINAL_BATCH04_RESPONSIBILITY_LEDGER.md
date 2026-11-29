# FINAL-BATCH04 施工责任账本｜V0.15 独审 N-01 至 N-07

状态：Batch 04 准备材料；**Batch 04 尚未启动**。本账本继承 Neon FINAL-BATCH03 独审报告所列七项非阻断责任，并记录本次 N-03 样板修复。它不表示设计冻结，也不代表正式应用已完成对应组件落地。

## 责任登记

| 编号 | 独审发现 | Batch 04 处理要求 | 状态 |
|---|---|---|---|
| N-01 | ZDStatusBanner 及权限提示中的 Unicode 勾号在指定系统字体下可能显示缺字方框。 | 正式组件使用项目矢量勾号图标；在双主题及相关状态下核验实渲染。 | OPEN；Batch 04 必须处理 |
| N-02 | 星夜主题输入框占位文字未显式使用次级文字 Token，实渲染对比不足。 | 正式输入框使用语义化占位文字 Token；核验双主题正常、焦点和禁用状态。 | OPEN；Batch 04 必须处理 |
| N-03 | Ctrl+K 候选项委托使用 index，但未将其声明为 required property；鼠标点击产生 ReferenceError，不能导航。 | 为 Repeater 委托声明 required index；维持现有 app.navigate 路由路径，确保候选点击只导航。 | FIXED：仅 V0.15 独立样板；正式应用 App.qml 未受影响 |
| N-04 | 星夜授权弹窗出现 Qt Basic 默认白色标题栏。 | 正式 Dialog 提供符合主题的自定义 header；检查键盘焦点、关闭和双主题可读性。 | OPEN；Batch 04 随行处理 |
| N-05 | 短标签按钮视觉偏心，四次元口袋四向按钮宽度不一致，另有卡片行高及目标序号间距问题。 | 复用公共按钮排版并统一口袋入口几何基准；只在实际影响识别或操作时调整行高、间距。 | OPEN；Batch 04 随行处理 |
| N-06 | design-system/tokens.json 的紧凑控件高度为 32 px，Tokens.qml 为 34 px。 | 正式 Token 单一来源对齐；更新依赖样板及对应校验，避免双值漂移。 | OPEN；Batch 04 随行处理 |
| N-07 | genericPage 对部分路由显示英文内部名称；历史 comparisons 目录仍保留 FIX01 前截图。 | 正式页面替代泛化样板并使用本地化路由标签；保留旧截图为历史记录，在索引中指向当前有效证据。 | OPEN；Batch 04 随行处理 |

## N-03 修复及证据

- 最小改动：在 Ctrl+K 候选 Repeater delegate 中增加 **required property int index**；候选仍调用现有 **app.navigate(...)**。
- RED：Qt 6.8.3 / PySide6 6.8.3 offscreen 鼠标事件使四个候选点击各触发一次 “ReferenceError: index is not defined”，路由保持原页面，命令弹窗未关闭。
- GREEN：同一受控程序检查四项候选，工作空间、文件、个人技能、自动化分别导航至预期样板页面；无 QML 警告，命令弹窗关闭，预览计数不变，预览对话框未打开。
- GREEN 所加载的 Main.qml SHA-256：0fe231fd685e69bfc416e19ea8ee7583a251b705cb3cd87b0df6f466741fc520；程序结果同时保存该哈希及逐项路由事实。
- 运行只使用独立 QML 样板和合成导航候选；未连接业务服务、数据库或执行接口。证据为 [RED](../design-research/v015/evidence/command-palette-click-fix01/red.json) 与 [GREEN](../design-research/v015/evidence/command-palette-click-fix01/green.json)。程序交互不是可见 Windows 桌面验收。
- N-03 完成范围仅限设计样板。正式应用 Ctrl+K 路径不在本次变更范围；不据此销账其余 N 项。

## 样板可见体验入口

在已核验的 Python 3.12.4 / PySide6 6.8.3 环境中，从仓库根目录启动独立样板：

    python -B .\v2\design-research\v015\native-qml\run_v015_native.py --visible --width 1366 --height 768 --theme sky --density standard

可将尺寸换为 900×650 或 1920×1080，主题换为 night，密度换为 compact。该样板只使用合成数据，不连接掌灯业务数据库，不执行真实任务。可见窗口由用户自行体验；本次未调用桌面控制，也未修改系统设置。

## 施工边界

- N-01 至 N-07 全部保留在 Batch 04 账本中；只有 N-03 的独立样板缺陷标记为 FIXED。
- N-01、N-02、N-04 至 N-07 均不因本次 N-03 修复而销项。
- 保留六大导航、43 个稳定 UI ID、26 个页面责任、V0.15 已认可视觉方向和现有样板成果。
- 本账本不启动 Batch 04、不宣布设计冻结、不修改正式应用业务代码。
