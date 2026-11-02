# 掌灯 V2.1 原生 Tk/ttk 界面样机

## 范围与来源

- 产品代码基线：`77a680eed69b3e6d721217fcd787029da783aee7`（PR #30 候选）。
- 本目录提供独立样机，不是正式应用入口，也不替换任何产品窗口。
- 样机只使用合成文字和数值。入口按钮只切换本地说明页，不调用《掌灯》的任务、文件、数据库、权限、窗口或设置服务。
- 配色和基础字号从 `src/super_brain/s1_ui_theme.py` 的 `tokens_for_theme()`、`apply_s1_styles()`、`font_family_for()` 读取。没有新增或修改正式配色令牌，也没有读写 `ui-preferences.json`。
- 可见界面由 Python `tkinter`、`ttk` 和原生 Windows 标题栏绘制。Tk Canvas 仅承载可滚动内容区；无自绘标题栏、Mica、动画或阴影。

## 运行与验证

在仓库根目录使用已有 Python 环境：

```powershell
python prototypes/ui_v21_ttk_prototype.py
```

切换合成状态或主题：

```powershell
python prototypes/ui_v21_ttk_prototype.py --theme dark --state exception
python prototypes/ui_v21_ttk_prototype.py --state empty
```

样机 CLI 自带的截图功能需要环境中已有 Pillow，并且只应在隔离开发桌面使用。必须显式确认整屏读取：

```powershell
python prototypes/ui_v21_ttk_prototype.py --theme light --state normal --width 1360 --height 680 --capture prototypes/screenshots/light-normal.png --allow-desktop-capture
```

Pillow 10.3 在裁剪 Tk 窗口前会把主显示器整屏像素读入进程内存。样机先要求窗口已经自然处于前景、可见，再以窗口外框与 Tk 宽度估算坐标换算比例，保守核对工作区后才读取桌面；这只是截图坐标校验，不是 DPI 测量。只保存 Tk 窗口裁剪图，不保存其余像素。截图模式不会强制置顶、抢焦点、移动鼠标或读取副显示器。桌面坐标或工作区无法安全判定时会停止。本次仓库图片改用窗口级 Windows.Graphics.Capture 截取，避免 Pillow 整屏读取；为取得截图，开发环境中只将样机窗口切至前景，没有点击或移动鼠标。捕获图中可见鼠标指针是当时的静止位置。

布局命令行验证：

```powershell
python prototypes/ui_v21_ttk_prototype.py --width 863 --height 416 --tk-scale 1.5
```

测试将 1366×768 @150% 近似为 911×512 Tk 逻辑像素的**几何模拟**，再为标题栏和任务栏预留边距，并检查可滚动内容与侧栏末端入口可达。`--tk-scale` 只改变本次 Tk 进程字体和度量，不能设置或模拟真实 Windows 显示 DPI。

运行自动化回归：

```powershell
python -m unittest prototypes.test_ui_v21_prototype -v
```

本次环境结果：Python 3.12.4、Tk 8.6、Pillow 10.3.0；`py_compile` 通过；7 项真实 Tk 集成测试通过。Codex 环境 Windows 版本查询受限，精确版本 UNKNOWN。测试运行于 Codex 桌面环境，不能代替目标 Windows 11 的视觉验收。

## 入口映射

样机中的功能入口名称对应基线中现有功能；打开样机按钮本身只显示说明，不执行右侧映射的业务调用。

| 样机入口 | 基线中的现有入口 | 样机行为 |
|---|---|---|
| 首页快捷命令搜索、Ctrl+K | `SuperBrainApp.open_quick_command_center()`；`app.py:1465`，Ctrl+K 绑定 `app.py:385` | 首页顶部是唯一快捷命令入口；打开命令中心并显示说明页 |
| 运行窗口 | `SuperBrainApp.open_window_center()`；`app.py:618` | 显示运行窗口说明页；不枚举或切换窗口 |
| 工作空间 | `SuperBrainApp.open_automation_center(tab="workspace")`；`app.py:2308` | 显示工作空间说明页；与运行窗口使用不同卡片和路由 |
| 文件工具 | `SuperBrainApp.open_file_workspace()`；`app.py:2295` | 显示文件工具说明页；不搜索或改名 |
| 自动化规则 | `SuperBrainApp.open_automation_rules()`；`app.py:2360` | 显示自动化规则说明页 |
| 本地工作流 | `SuperBrainApp.open_workflow_center()`；`app.py:563` | 显示工作流说明页 |
| 权限管理 | 应用登记/权限页面 `SuperBrainApp.open_skills_center(tab="apps")`；路由位于 `app.py:1412` | 独立于设置的说明入口；不读取或更改授权 |
| 设置 | `SuperBrainApp.open_settings_center()`；`app.py:697` | 独立于权限管理的说明入口；不读写偏好 |

## 真实 Tk 渲染图

以下均为本次真实 Tk 窗口截图；所有状态和内容是合成示例。

### 正常态

浅色：

![浅色正常态](screenshots/light-normal.jpg)

深色：

![深色正常态](screenshots/dark-normal.jpg)

### 异常态

浅色：

![浅色异常态](screenshots/light-exception.jpg)

深色：

![深色异常态](screenshots/dark-exception.jpg)

### 空状态

浅色：

![浅色空状态](screenshots/light-empty.jpg)

深色：

![深色空状态](screenshots/dark-empty.jpg)

### 窄屏与高 Tk 缩放模拟

窄屏用 911×512 Tk 逻辑视口建模（1366×768 @150% 的近似值），扣除安全边距后窗口几何为 863×416。`--tk-scale 1.5` 仅放大 Tk 字体/度量。主区变为两列入口、一列状态卡片并可垂直滚动；侧栏滚动可到达权限和设置入口。首页顶部保留唯一快捷命令入口；侧栏收敛为工作台、任务管理、权限和设置，常用入口卡片聚焦运行窗口、工作空间和文件工具。

![窄屏高 Tk 缩放顶部](screenshots/narrow-high-scale.jpg)

![窄屏高 Tk 缩放侧栏底部](screenshots/narrow-high-scale-sidebar-bottom.jpg)

这不是 Windows 显示设置的 150% 实测。当前几何与 Tk scale 是两个独立模拟输入。目标机物理 DPI、每显示器 DPI 行为、字体回退、窗口拖至不同 DPI 显示器的效果均为 UNKNOWN；这些需在目标 Windows 11 环境验收。

## 自动化测试覆盖

| 项目 | 结果 | 证据 |
|---|---|---|
| 浅深主题切换且保留既有控件 | PASS | `test_theme_toggle_keeps_existing_widgets` |
| 正常、异常、空三种合成显示态 | PASS | `test_normal_exception_and_empty_are_synthetic_states` |
| 权限与设置是独立路由 | PASS | `test_permissions_and_settings_are_distinct_preview_routes` |
| 911×512 逻辑视口模拟、Tk scale 1.5 下安全窗口几何和滚动可达 | PASS | `test_narrow_high_scale_keeps_sidebar_settings_reachable` |
| 截图坐标不确定/越过工作区时拒绝桌面读取 | PASS | `test_capture_guard_rejects_taskbar_or_uncertain_coordinate_bounds` |
| Python 编译 | PASS | `python -m py_compile prototypes/ui_v21_ttk_prototype.py` |
| 目标 Windows 11 真机、真实 DPI、多显示器行为 | UNKNOWN | 本轮没有进行真机 UAT；Tk scaling 几何模拟不是 DPI 实测 |

## 技术限制

- 本样机验证页面层级、真实 ttk 控件、主题令牌、导航区分和有限尺寸下的可达性；没有接入产品依赖，不验证数据库或业务流程。
- 当前首页状态、作业与异常全部为固定的合成数据，不代表任何实际设备状态。
- 截图 opt-in 仍会在内存中读取整台主显示器，然后仅落盘 Tk 窗口裁剪图；它不是独立桌面或安全隔离机制。若需避免整屏像素读取，关闭截图模式即可，样机本身正常运行不需要 Pillow。
- Canvas 只用作内容滚动视口，导航及表格仍由 ttk 控件绘制。不同 Tcl/Tk 版本、系统字体和 DPI 下的原生控件细节可能变化。
- 不包含正式候审构建、安装或 Windows 11 用户验收；不改变 AI 去除状态、数据库 schema、权限系统或用户数据。
