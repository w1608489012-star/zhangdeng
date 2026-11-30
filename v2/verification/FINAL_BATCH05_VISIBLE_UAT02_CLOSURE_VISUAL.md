# FINAL-BATCH05 VISIBLE-UAT02 CLOSURE 视觉核验材料

时区：Asia/Shanghai (UTC+8)。

本材料把截图与 V0.15 / Batch04 设计标准对照后，交给总控或产品负责人判断。**执行器不自行宣布 N-01、N-02、N-04、N-05、N-06 通过。** N-03 为行为责任，已在本轮用真实键盘取证并滚动为 PASS，见正式报告。

设计标准来源：

- `v2/construction/FINAL_BATCH04_RESPONSIBILITY_LEDGER.md`
- `v2/design-research/v015/DESIGN_SYSTEM_V0.15.md`
- 正式 Token：`v2/app/qml/theme/Palette.qml`、`ZDTextField.qml`、`ZDDialog.qml`、`ZDIcon.qml`

## N-01 原创矢量图标

- 标准（Batch04）：正式状态条和权限提示使用 ZDIcon 原创矢量勾号/状态图形，替代 Unicode 符号依赖。
- 证据（可复用 RESUME，不必重采）：`v2/verification/final-batch05-visible-uat02-resume-evidence/group-A/n01-home-icons.png`、`01-home-baseline.png`、各 `nav-nav_*.png`；本轮 `closure-evidence/misc/00-session-start.png`。
- 请判断：侧栏、状态条、口袋图标是否为原创矢量而非依赖系统 Unicode；双主题下是否仍可读。

## N-02 星夜输入框占位色

- 标准：ZDTextField 使用 `Theme.Palette.textPlaceholder`（浅色 `#566E7D`，深色 `#A9BDCD`），主题切换沿单一 Palette 生效。
- 证据：RESUME `group-F/settings-light-standard.png`、`settings-dark.png`；本轮命令面板输入 `closure-evidence/n03/02-palette-query-results.png`。
- 请判断：浅色/深色（星夜）下占位文字对比是否符合语义色，而不是仅确认 Token 存在。

## N-03 候选导航无执行副作用（本轮已自动化 PASS）

- 标准：Ctrl+K 候选经方向键选择、Enter 确认后只导航一次，不执行目标业务。
- 证据：`closure-evidence/n03/01-palette-open.png`、`02-palette-query-results.png`（尚未选择）、`03-palette-after-down.png`（已选择：常用入口；仍在工作台）、`04-after-enter.png`（到达常用入口）。
- 不要求负责人重复操作；若抽查，只需确认截图与文案一致。

## N-04 自定义弹窗标题栏

- 标准：应用内确认弹窗使用 ZDDialog 自定义主题 Header；原生系统 FileDialog / FolderDialog 保留平台外观，不在本项范围。
- 证据：RESUME `group-F/n04-restore-settings-dialog.png`；本轮 `closure-evidence/remaining/gA-workspace-favorite-add.png`（添加常用入口，含取消/保存）。
- 请判断：对话框标题栏是否为应用自绘主题 Header，而不是原生窗口框。

## N-05 按钮、四次元口袋、卡片及目标列对齐

- 标准：四次元口袋四向入口等宽等高、居中布置；共享卡片及按钮采用一致内边距/文字对齐；工作空间目标行分为序号、名称/身份、状态及操作列。
- 证据：RESUME 主页与口袋截图；本轮 `pockets/01-home-tools-before-scroll.png`、`02-home-tools-after-scroll.png`、`03-home-tools-after-click.png`；`remaining/gA-workspace-launch-preview.png`（工作空间页）。
- 可达性事实（已实验）：900×650 下「设备与协同」需滚动后才能真实鼠标点到，滚动后可到达「全部工具」。
- 请判断：等宽等高、对齐与目标列在真实窗口中的观感。

## N-06 紧凑控件高度及统一设计 Token

- 标准：正式主题 Token 单一来源；紧凑主控件 32 px、导航项 34 px；标准高度 40 px（`Palette.controlHeight` / `navHeight`）。
- 证据：RESUME `settings-light-standard.png`、`settings-dark-compact.png`。
- 请判断：真实 125% DPI 窗口中紧凑/标准高度是否统一，而不是只确认源码数值。

## 双主题、双密度

复用 RESUME 设置页四张主题/密度截图。本轮未改显示设置，未重跑已通过的设置入口。
