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

独立截图模式需要环境中已有 Pillow；普通运行不需要 Pillow：

```powershell
python prototypes/ui_v21_ttk_prototype.py --theme light --state normal --capture prototypes/screenshots/light-normal.png
```

布局命令行验证：

```powershell
python prototypes/ui_v21_ttk_prototype.py --width 960 --height 660 --tk-scale 1.5
```

运行自动化回归：

```powershell
python -m unittest prototypes.test_ui_v21_prototype -v
```

本次环境结果：Python 3.12.4、Tk 8.6、Pillow 10.3.0；`py_compile` 通过；4 项真实 Tk 集成测试通过。CIM 操作系统版本查询受限，Windows 版本号为 UNKNOWN。测试运行于 Codex 桌面环境，不能代替用户目标 Windows 11 的视觉验收。

## 入口映射

样机中的功能入口名称对应基线中现有功能；打开样机按钮本身只显示说明，不执行右侧映射的业务调用。

| 样机入口 | 基线中的现有入口 | 样机行为 |
|---|---|---|
| 快捷命令、快速查找、Ctrl+K | `SuperBrainApp.open_quick_command_center()`；`app.py:1465`，Ctrl+K 绑定 `app.py:385` | 显示快捷命令说明页 |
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

![浅色正常态](screenshots/light-normal.png)

深色：

![深色正常态](screenshots/dark-normal.png)

### 异常态

浅色：

![浅色异常态](screenshots/light-exception.png)

深色：

![深色异常态](screenshots/dark-exception.png)

### 空状态

浅色：

![浅色空状态](screenshots/light-empty.png)

深色：

![深色空状态](screenshots/dark-empty.png)

### 窄屏与高 Tk 缩放模拟

窄屏使用 960×660 的 Tk 几何尺寸，`--tk-scale 1.5` 仅放大 Tk 字体/度量。主区变为两列入口、一列状态卡片并可垂直滚动；侧栏滚动可到达权限和设置入口。

![窄屏高 Tk 缩放顶部](screenshots/narrow-high-scale.png)

![窄屏高 Tk 缩放侧栏底部](screenshots/narrow-high-scale-sidebar-bottom.png)

这不是 Windows 显示设置的 150% 实测。目标机物理 DPI、每显示器 DPI 行为、字体回退、窗口拖至不同 DPI 显示器的效果均为 UNKNOWN；这些需在目标 Windows 11 环境验收。

## 自动化测试覆盖

| 项目 | 结果 | 证据 |
|---|---|---|
| 浅深主题切换且保留既有控件 | PASS | `test_theme_toggle_keeps_existing_widgets` |
| 正常、异常、空三种合成显示态 | PASS | `test_normal_exception_and_empty_are_synthetic_states` |
| 权限与设置是独立路由 | PASS | `test_permissions_and_settings_are_distinct_preview_routes` |
| 960×660、Tk scale 1.5 下布局和侧栏滚动 | PASS | `test_narrow_high_scale_keeps_sidebar_settings_reachable` |
| Python 编译 | PASS | `python -m py_compile prototypes/ui_v21_ttk_prototype.py` |
| 目标 Windows 11 真机、真实 DPI、多显示器行为 | UNKNOWN | 本轮没有进行真机 UAT |

## 技术限制

- 本样机验证页面层级、真实 ttk 控件、主题令牌、导航区分和有限尺寸下的可达性；没有接入产品依赖，不验证数据库或业务流程。
- 当前首页状态、作业与异常全部为固定的合成数据，不代表任何实际设备状态。
- Canvas 只用作内容滚动视口，导航及表格仍由 ttk 控件绘制。不同 Tcl/Tk 版本、系统字体和 DPI 下的原生控件细节可能变化。
- 不包含正式候审构建、安装或 Windows 11 用户验收；不改变 AI 去除状态、数据库 schema、权限系统或用户数据。
