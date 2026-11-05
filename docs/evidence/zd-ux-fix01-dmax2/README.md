# ZD-UX-FIX01 Dmax 第二轮｜真实 Tk 截图与实现核验

**PR #35：** [Draft PR](https://github.com/w1608489012-star/zhangdeng/pull/35)  
**修订前源码：** `70ba10840df66d126d304e4b81c41403dc2b3e61`  
**截图对应产品源码：** `2ffb4f06c623080497dd6aea97b6880e229a23cf`（最终 HEAD 只在其上增加审查材料，不改产品源码）  
**设计基准：** 已批准《微光设计系统 V1.0》。本轮沿用既有 S1 令牌，不重选颜色、不改变产品定位。

## 本轮结论

真实 Tk 页面已集中改善首页与工作空间空态、设置页层级。页面入口、主要按钮回调和授权/工作空间执行流程保持原有实现。自动化回归与真实 Tk 渲染检查支持本轮改动；最终视觉裁定仍由产品负责人完成。

## 修改与视觉差异

- **首页：** 收紧品牌区与主体间距；将 Ctrl+K 快捷命令标为主要入口，其余运行窗口、工作空间、文件工具保留次级样式；CPU、频率、内存、电源各自显示含义明确的“等待有效样本/未知”，不写入伪造采样值。
- **工作空间：** 管理操作按两列分组；预览与启动作为主要操作；名称/说明、启动目标顺序和操作区形成清晰分组。空列表、无目标、无执行记录时显示真实说明并隐藏空白列表/表格；列表高度按实际工作空间条数收缩。创建、复制、启停、删除、预览、启动、收藏、保存及权限确认回调保持原样。
- **设置页：** 搜索区与标题/分类形成对齐层级；减少每行分隔线，微增内容间距；主题、搜索、分类、偏好及状态刷新逻辑保留。
- **共享视觉：** 沿用 S1 字体、浅深配色、焦点及控件令牌；本轮没有修改颜色令牌或偏好配置结构。

## 修订前后同条件截图

以下截图均为真实 Tk/ttk 程序画面，来自同一环境、1366×768 Tk 客户区尺寸。PNG 含窗口外框，实际图像为 1382×807。

| 页面 | 70ba108 修订前 | 本轮修订后 |
|---|---|---|
| 首页·浅色 | ![修订前首页浅色](before-home-light-1366x768.png) | ![修订后首页浅色](after-home-light-1366x768.png) |
| 工作空间·空态 | ![修订前工作空间](before-workspace-empty-1366x768.png) | ![修订后工作空间](after-workspace-empty-1366x768.png) |
| 设置与状态 | ![修订前设置](before-settings-appearance-1366x768.png) | ![修订后设置](after-settings-appearance-1366x768.png) |

## 主题、页面及弹窗实图

- 浅色首页：![浅色首页](after-home-light-1366x768.png)
- 深色首页：![深色首页](after-home-dark-1366x768.png)
- 深色设置页：![深色设置页](after-settings-dark-1366x768.png)
- 工作空间合成示例：![合成工作空间详情](after-workspace-synthetic-detail.png)  
  仅含名称“合成示例：工作空间”和零启动目标，不启动程序或目录。
- [功能导航窗口](after-feature-navigation-1366x768.png)
- [设备趋势空态](after-device-trends-empty.png)
- [应用与权限空态](after-apps-permissions-empty.png)
- [快速控制面板](after-quick-control.png)
- [Ctrl+K 快捷命令](after-quick-commands.png)
- [文件工具空态](after-file-tools-empty.png)
- [恢复默认设置确认框](after-reset-confirmation-cancelled.png)：选择“否”关闭，未更改偏好。
- [1920×1080 显示器、125% 缩放下的首页](after-home-1920-monitor-125pct.png)
- [1920×1080 显示器、125% 缩放下的功能导航](after-navigation-1920-monitor-125pct.png)

完整环境与窗口尺寸记录见 [capture-meta.json](capture-meta.json)，所有 PNG 的 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## Dmax 四层核验

| 层次 | 结果 | 证据 |
|---|---|---|
| 模型（布局、导航、返回） | PASS（本轮覆盖范围） | 实际 Tk 检查了工作空间选中/编辑/新建草稿返回、首页开关工作空间、功能导航关闭后焦点返回、导航重开、设置分类返回、Ctrl+K/Escape 返回与根窗口焦点、确认框取消；详见环境记录。 |
| 材质（字型、控件、颜色、间距） | PASS（修改页面） | 共用既有 S1 字体/主题令牌；真实 Tk 浅深截图；工作空间空态与按钮分组、设置搜索/内容行样式回归。 |
| 灯光（重点、主次、状态） | PASS（针对本轮问题） | 首页主入口与次入口区分，设备各指标语义清楚且未采样值保持未知；实际检查未写入硬编码设备数据。最终美感是否接受仍待产品负责人裁定。 |
| 渲染（实际窗口、尺寸、缩放） | PARTIAL | 实际程序渲染于记录的 Windows 桌面和 Tk 客户区尺寸。截图环境记录的 OS build 为 `26300.9818`，对应微软官方 Windows 11 26H2；注册表 `ProductName=Windows 10 Pro` 为原始读取值，不能据此判断操作系统是 Windows 10。用户专用标准账户 UAT、100%/150% 实际系统缩放与真实 1366×768 显示模式仍 UNKNOWN。 |

## 布局、DPI 与环境边界

- **真实桌面：** Windows 显示 API 返回 1920×1080、60 Hz，主屏缩放 125%；实际 Tk scaling 为 1.3346469。目标窗口截图由 Windows `PrintWindow` 仅抓取对应窗口，没有改桌面设置。
- **1366×768：** 属于程序 Tk 客户区几何，不是本机显示器物理分辨率；用此尺寸检查首页、工作空间、设置及主要二级页的窗口排版。
- **1920×1080：** 属于实测显示器模式；对应截图内应用客户区为 1520×800 Tk 单位，窗口图像 1536×839。
- **缩放模拟：** 真实 Tk 测试在 863×620 客户区分别设置 Tk scaling 1.0、1.25、1.5，检查顶部入口及监测入口可达。此项只是进程内 Tk scaling 模拟，不代表 Windows 系统 DPI 实测。
- **仍 UNKNOWN：** 用户目标 `Zhangdeng-UAT` Windows 11 标准账户的最终渲染、实际系统 100% 与 150% 缩放、物理 1366×768 显示模式，以及其他字体/显卡设备下的呈现。

## 测试证据

- 截图环境按 OS build `26300.9818` 识别为 Windows 11 26H2（[微软官方版本表](https://learn.microsoft.com/en-us/windows/release-health/windows11-release-information)）；注册表 `ProductName` 回报 `Windows 10 Pro`，此字段保留为原始证据，但不作为系统版本定论。Python 3.12.4、Tk 8.6.14。此环境不等于用户目标标准账户 UAT。
- 定向真实 Tk + 集成回归：**89 passed / 0 failed**，4.20 秒。
- 编译检查：`python -m compileall -q src tests`，通过。
- 真实截图使用新建临时目录与合成 SQLite；没有读取或写入正式数据库。设备卡显示等待样本状态；未保留主机硬件信息。临时数据目录在采集后删除。
- Windows Server 2022 全量 CI = **UNKNOWN**。PR 更新没有触发可用的全量工作流；可用的精确 SHA 工作流需手动派发，但本轮 GitHub 接口不提供 dispatch，浏览器操作又在当前 URL 安全校验处停止。本轮没有改 workflow 或 QA 分支绕过限制。父提交 d8fde73 的 736/6/0 不代表本轮。

测试原始摘要见 [test-results.txt](test-results.txt)。
本机全量套件尝试（非 CI）：**250 passed / 6 failed / 4 skipped**，22.23 秒。该目录是验证镜像而非完整 Git checkout：有构建脚本/requirements-build 缺失、历史 SQLite fixture 缺失，并混入来自另一个工作目录的测试文件；因此不能将这次结果当作 PR 源码的全量回归。六项失败 ID 和来源列在 test-results.txt。


## 文件清单、回退与状态

生产代码仅修改 `src/super_brain/app.py`、`src/super_brain/automation_gui.py`、`src/super_brain/settings_gui.py`；新增 `tests/test_zd_ux_fix01_visual_hierarchy.py` 与本审查证据目录。未修改权限服务、数据库结构、真实数据、任务执行、安全确认、AI 模块或 Windows 设置。

本轮代码提交可独立回退；不涉及迁移。PR #35 保持 Draft，不合并、不发布、不构建 EXE、不开展真机 Windows 11 UAT。此页面用于总控与产品负责人检查实际实现，最终视觉结论由产品负责人裁定。
