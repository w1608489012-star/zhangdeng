# FINAL-BATCH05-VISIBLE-UAT02-LAB01 视觉证据包

时区：Asia/Shanghai (UTC+8)  
用途：供总控审查 N-01、N-02、N-04、N-05、N-06。  
**本包不自行宣布这五项 PASS。** 矩阵中它们保持 NOT_RUN。  
不重复 N-03、N-07 与口袋滚动可达性验收。优先复用 RESUME/CLOSURE 已有 PNG。

## 共用源码与窗口身份

- 产品源码锚点：`15106f881a3452e6116258b9f405c562fa689402`（tree `6feeeb0f1bfbbcd10ad03c748747f14652155190`）。本轮未改 `v2/app`。
- 正式窗口：`--dev-window-size 900x650`。本轮实测外接矩形 **1143×860** 物理像素（含标题栏/边框），对应约 **125%** DPI（900×1.25=1125，加非客户区后约 1143；650×1.25=812.5，加标题栏后约 860）。
- 截图方法：进程内 `SetProcessDpiAwareness(2)` 后 `PrintWindow(PW_RENDERFULLCONTENT)`。
- 设计条款来源：`v2/design-research/v015/DESIGN_SYSTEM_V0.15.md`、`v2/construction/FINAL_BATCH04_RESPONSIBILITY_LEDGER.md`、`v2/app/qml/theme/Palette.qml`。

## 目录

独立副本在 `v2/verification/final-batch05-visible-uat02-lab01-evidence/visual/`：

| 文件 | 对应责任 | 来源 |
|---|---|---|
| `n01-home-icons.png` | N-01 原创矢量图标 | RESUME `group-A/n01-home-icons.png`（并参照 `01-home-baseline.png`、侧栏导航截图） |
| `n02-settings-dark.png` | N-02 星夜输入框占位色 | RESUME `group-F/settings-dark.png`（浅色对照 `settings-light-standard.png`） |
| `n04-restore-settings-dialog.png` | N-04 自定义弹窗标题栏 | RESUME `group-F/n04-restore-settings-dialog.png` |
| `n05-home-baseline.png` | N-05 按钮/口袋/卡片/目标列对齐 | RESUME `group-A/01-home-baseline.png`（口袋等参照 RESUME/CLOSURE 口袋截图，不重做滚动验收） |
| `n06-settings-dark-compact.png` | N-06 紧凑控件高度 | RESUME `group-F/settings-dark-compact.png`（对照 `settings-light-standard.png`） |

## 冻结设计条款与 Token / 图标源码

### N-01 原创矢量图标

- 条款：V0.15 / Batch04「ZDIcon 原创矢量、替代 Unicode」。
- 源码：`v2/app/qml/components` 下 ZDIcon / 矢量 path（随产品锚点 `15106f88…`）。
- 截图：主页/侧栏图标，官方 900×650 窗口。
- 待总控判断：图标是否达到「原创矢量、非 Unicode 替代」的观感标准。

### N-02 星夜输入框占位色

- 条款：占位色使用主题 Token，而非硬编码灰。
- Token：`Theme.Palette.textPlaceholder` —— 浅色 `#566E7D`，深色（星夜）`#A9BDCD`。
- 源码：`v2/app/qml/theme/Palette.qml`；`ZDTextField.placeholderTextColor` 绑定该 Token。
- 截图：浅色标准设置页与深色设置页。本包不对像素是否精确等于 Token 自行裁决。

### N-04 自定义弹窗标题栏

- 条款：Batch04「应用内确认弹窗使用 ZDDialog 自定义主题 Header」。
- 源码：`ZDDialog` 组件及设置「恢复默认界面设置」对话框、添加常用入口对话框。
- 截图：`n04-restore-settings-dialog.png`。系统 FileDialog 不在范围内。

### N-05 按钮/口袋/卡片/目标列对齐

- 条款：「口袋等宽等高、卡片/按钮内边距、目标行列结构」。
- 截图：工作台基线；口袋图复用既有证据，不重做滚动可达性。
- 可测：官方窗口 1143×860；具体控件矩形需结合各 PNG 与当时 UIA rect。像素对齐不自动 PASS。

### N-06 紧凑控件高度

- Token：`controlHeight` 紧凑 32 / 标准 40；`navHeight` 紧凑 34 / 标准 40。
- 源码：主题尺寸 Token（Palette / Theme 尺寸定义，随 `15106f88…`）。
- 截图：标准密度与深色紧凑密度设置页。像素级统一性不自动 PASS。

## 本轮补充（非 N 项判定，仅提供同窗口身份对照）

LAB01 各 lab 截图见 `final-batch05-visible-uat02-lab01-evidence/` 下 device / file / window / app / knowledge / skill 子目录，同一官方窗口尺寸与 DPI。不用于把 N-01/02/04/05/06 标为 PASS。
