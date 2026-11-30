# FINAL-BATCH05 实机 GUI 验收报告与缺陷清单

## 结论

**总体状态：BLOCKED。** 本轮获得了正式的限定 Computer Use 授权，但隔离启动后没有出现可由桌面控制通道读取的掌灯窗口。没有操作其他窗口，没有取得掌灯截图，因此不能对真实视觉、页面、鼠标键盘、主题/密度或导航作 PASS 判断。未修改产品源码、未读取系统剪贴板、未执行外部任务、未调整 Windows 显示/安全设置，也未推送或发布。

这次结果是实机验收入口受阻，不能据此判定 Batch 04 已通过或失败；Batch 04 正式关闭仍由总控裁决。
## MMLR 实机核验

| 阶段 | 本轮结论 | 实际核验范围 |
|---|---|---|
| Model | PARTIAL | 只读核对既有26项页面责任表与V0.15业务入口映射，确认文档列出43个稳定入口。未能从运行中的应用验证结构、实际路由或对象返回关系。 |
| Material | NOT_RUN | 没有可见应用，未观察公共组件、双主题、双密度、图标或资源许可的实际产品渲染。 |
| Lighting | NOT_RUN | 未能观察对比、层级、对齐、留白、焦点与权限/任务状态提示。 |
| Rendering | BLOCKED | 启动进程未形成可由Computer Use读取的掌灯窗口；没有真实窗口截图或交互记录。 |

已有静态映射和程序性测试只作为历史材料，不抵扣本轮真实渲染验收。

## 验收身份与环境

- 验收分支：`v2-final-batch05`（本地准备分支，未推送）。
- 实际加载源码 Commit：`fd4b06fbe44efca8510d76f041b92df8b3d7fdc1`。
- 源码 Tree：`eeb67476a025470f4f6d6ccec43cbc6f97becc0a`。
- 工作区：启动前干净；本轮只新增验收报告与文本证据，没有产品源码差异。
- Python：隔离环境 Python 3.12.4；PySide6/Qt 6.8.3；pytest 7.4.4（本轮未运行 pytest）。
- 桌面：Windows NT 10.0.26300.0；显示器报告为 1536×864，工作区 1536×816。可容纳 900×650、1366×768；1920×1080 超出当前物理工作区。本轮没有实际打开 Qt 窗口，故不把这些尺寸当作应用窗口实测尺寸。
- DPI：NOT_RUN（本轮未读取实际 Qt 窗口 DPI；不改变缩放）。
- 启动安全：隔离 `LocalStore` 临时数据库；偏好写入专用临时 `LOCALAPPDATA`，TEMP/TMP 指向专用临时目录；仅清除本次子进程的 Qt offscreen/platform 插件变量。

## 启动尝试与证据

按相同隔离目标尝试三次，未使用任何实验执行许可：

1. `pythonw.exe -B v2/app/main.py --dev-isolated-db --dev-window-size 900x650`：进程 `28308` 在窗口出现前退出；无截图、无标准输出/错误记录。
2. `python.exe -B v2/app/main.py --dev-isolated-db --dev-window-size 900x650`（启动控制台隐藏、输出重定向）：进程 `20644` 初始仍存活，桌面窗口清单未列出掌灯；随后进程退出；标准输出与错误均为0字节。
3. 同命令以普通窗口启动并重定向日志：进程 `2808` 初始存活，系统进程信息只报告 Python 启动控制台句柄/标题 `python.exe`，Computer Use 的窗口清单仍只有 ChatGPT 与 Edge，没有掌灯；随后该进程退出。日志均为0字节。没有取得退出码或 QML 错误文本，根因未确认。

Computer Use 对目标窗口的结果：`listWindows()` 两次均只返回 ChatGPT（132782）和 Edge（67394）；最终刷新桌面应用清单也没有掌灯。依据工具限制，没有选择或操作这两个无关窗口。没有屏幕截图可交付。

缺少退出码和可见 Qt 窗口，当前只能确认“目标窗口没有被桌面控制通道观察到”；无法判断是启动器/窗口接入故障、应用启动问题还是 QML 初始化问题。本轮不再重试或擅自修复。

## 缺陷与阻断清单

| 编号 | 级别 | 现象 | 影响 | 状态 |
|---|---|---|---|---|
| B05-UAT-01 | 阻断实机验收 | 三次隔离启动均未在 Computer Use 窗口清单中出现掌灯；没有真实窗口截图，启动日志空且无退出码 | 26项页面责任、43项入口以及视觉/交互检查均无法开始 | BLOCKED；根因未确认，不记作产品缺陷已证实 |
| B05-UAT-02 | 未测 | 无可控掌灯窗口，无法观察键盘焦点、弹窗、主题/密度切换、导航返回与关闭行为 | 全部可见交互验收待后续获准窗口会话 | NOT_RUN |
| B05-UAT-03 | 未测 | 当前工作区高度816逻辑像素，1920×1080无法完整容纳 | 该尺寸若后续需要实测，当前物理工作区不满足；不更改显示设置 | BLOCKED（仅1920×1080） |
| B05-UAT-04 | 资源清理待查 | 进程退出后隔离 TEMP 下仍有两个 `zhangdeng-v2-workspace-core01-*` 目录，两个均含 `isolated-test.sqlite3` | 临时资源清理未能确认；保留原始目录与数据库，没有强制删除；是否由启动异常、关闭流程或临时目录提供者造成尚未确认 | BLOCKED |

## 26项正式页面责任实机状态

下表沿用 Batch 04 已核准映射；本表状态仅描述本轮真实窗口检查。因为掌灯窗口未出现，每项均为 `NOT_RUN`，不代表服务或程序回归结果。

| # | 正式页面责任 | 稳定 UI ID | 正式承载表面 | 本轮实机 |
|---:|---|---|---|---|
| 1 | 本机工作台 | #1 | `HomePage.qml`：继续工作、设备/任务摘要、四次元口袋、收藏 | NOT_RUN |
| 2 | 功能目录与统一导航 | #2 | `AllFeaturesPage.qml` + `Sidebar.qml` | NOT_RUN |
| 3 | 全局命令面板 | #3 | `App.qml` Ctrl+K；只搜索、导航和定位 | NOT_RUN |
| 4 | 快捷控制 | #4 | `QuickControlPage.qml` | NOT_RUN |
| 5 | 工作空间与关联对象 | #5、#9、#19 | `WorkspaceCorePage.qml`：详情、关联、启动计划、运行状态 | NOT_RUN |
| 6 | 剪贴板文本工具 | #6 | `ClipboardPage.qml`：用户明确操作 | NOT_RUN |
| 7 | 收藏与常用入口 | #7、#8 | `FavoritesPage.qml`、首页收藏与添加表面 | NOT_RUN |
| 8 | 文件工具与任务详情 | #10、#11、#12 | `FilesPage.qml`：搜索、筛选、任务、预览 | NOT_RUN |
| 9 | 设备档案与实时状态 | #13 | `DevicePage.qml`、`DeviceLivePanel.qml` | NOT_RUN |
| 10 | 设备历史趋势 | #14 | `DeviceTrendsPanel.qml` | NOT_RUN |
| 11 | 本地自检与报告 | #15 | `DeviceSelfCheckPanel.qml` | NOT_RUN |
| 12 | 健康记录与问题确认 | #16、#17 | `DeviceHealthPanel.qml` | NOT_RUN |
| 13 | 运行窗口管理 | #18 | `WindowSwitchPage.qml` | NOT_RUN |
| 14 | 应用登记与任务/权限记录入口 | #20、#21、#23 | `AppsPage.qml` 及原任务记录入口；操作仍由既有服务许可 | NOT_RUN |
| 15 | 通用技能目录 | #22 | `SkillsCatalogPage.qml` | NOT_RUN |
| 16 | 私人闪记与资料库 | #24 | `PersonalKnowledgePage.qml` | NOT_RUN |
| 17 | 私人资料索引 | #25 | `PersonalKnowledgePage.qml` 索引页签 | NOT_RUN |
| 18 | 个人技能、编辑和调用预览 | #26、#27、#28 | `PersonalSkillsPage.qml` 列表及既有弹窗 | NOT_RUN |
| 19 | 自动化规则、编辑、活动、运行及计划 | #29–#33 | `AutomationPage.qml` 页签和弹窗 | NOT_RUN |
| 20 | 工作流中心 | #34 | `WorkflowCenterPage.qml` | NOT_RUN |
| 21 | 工作流编辑与审批预览 | #35、#36 | `WorkflowCenterPage.qml` 编辑和审批表面 | NOT_RUN |
| 22 | 任务协调 | #37 | `CoordinationPage.qml` 任务表面 | NOT_RUN |
| 23 | 只读洞察 | #38 | `CoordinationPage.qml` 洞察表面 | NOT_RUN |
| 24 | 主动协调 | #39 | `CoordinationPage.qml` 主动协调表面 | NOT_RUN |
| 25 | 情境建议与规则编辑 | #40、#41 | `CoordinationPage.qml` 情境目录及编辑表面 | NOT_RUN |
| 26 | 设置与应用内快捷键 | #42、#43 | `SettingsPage.qml` 分类表面；设置独立导航 | NOT_RUN |
## 43项稳定入口实机状态

稳定 ID 与名称来自冻结的 V0.15 业务入口映射。入口存在性、实际中文标签、目标表面及返回路径在本轮都未能实机核对；状态统一为 `NOT_RUN`。

| ID | 稳定标识 | 功能 | 本轮实机 |
|---:|---|---|---|
| #1 | `home` | 本机工作台 | NOT_RUN |
| #2 | `navigation` | 导航与功能目录 | NOT_RUN |
| #3 | `quick-commands` | 快捷命令 | NOT_RUN |
| #4 | `quick-control` | 快捷控制 | NOT_RUN |
| #5 | `workspace-clipboard` | 工作空间与剪贴板 | NOT_RUN |
| #6 | `workspace-clipboard-text` | 剪贴板文本 | NOT_RUN |
| #7 | `workspace-favorite-add` | 添加常用入口 | NOT_RUN |
| #8 | `workspace-favorites` | 常用入口 | NOT_RUN |
| #9 | `workspace-launch-preview` | 工作空间启动前计划 | NOT_RUN |
| #10 | `file-rename-preview` | 重命名预览 | NOT_RUN |
| #11 | `file-task-details` | 文件任务详情 | NOT_RUN |
| #12 | `files` | 文件工具 | NOT_RUN |
| #13 | `device-profile` | 设备档案 | NOT_RUN |
| #14 | `device-trends` | 设备历史趋势 | NOT_RUN |
| #15 | `diagnostics` | 本地自检与报告 | NOT_RUN |
| #16 | `health-question-confirmation` | 健康问题确认 | NOT_RUN |
| #17 | `health-records` | 健康记录 | NOT_RUN |
| #18 | `running-windows` | 运行窗口 | NOT_RUN |
| #19 | `running-windows-workspaces` | 工作空间运行视图 | NOT_RUN |
| #20 | `skills-apps-tasks` | 技能、应用与任务中心 | NOT_RUN |
| #21 | `skills-apps-tasks-apps` | 应用登记 | NOT_RUN |
| #22 | `skills-apps-tasks-skills` | 通用技能目录 | NOT_RUN |
| #23 | `skills-apps-tasks-tasks` | 任务与权限记录中心 | NOT_RUN |
| #24 | `personal-knowledge` | 私人闪记与资料库 | NOT_RUN |
| #25 | `personal-knowledge-index` | 本地文本索引 | NOT_RUN |
| #26 | `personal-skill-editor` | 个人技能卡编辑器 | NOT_RUN |
| #27 | `personal-skill-invocation-preview` | 个人技能调用预览 | NOT_RUN |
| #28 | `personal-skills` | 个人技能卡 | NOT_RUN |
| #29 | `automation-rule-editor` | 自动化规则编辑器 | NOT_RUN |
| #30 | `automation-rules` | 自动化规则中心 | NOT_RUN |
| #31 | `automation-rules-activity` | 自动化活动记录 | NOT_RUN |
| #32 | `automation-rules-runs` | 自动化运行记录 | NOT_RUN |
| #33 | `automation-workspace-plan` | 规则触发的工作空间计划 | NOT_RUN |
| #34 | `workflow` | 工作流中心 | NOT_RUN |
| #35 | `workflow-approval-preview` | 工作流审批预览 | NOT_RUN |
| #36 | `workflow-editor` | 工作流编辑器 | NOT_RUN |
| #37 | `coordination` | 任务协调 | NOT_RUN |
| #38 | `insights` | 只读洞察 | NOT_RUN |
| #39 | `proactive-coordination` | 主动协调 | NOT_RUN |
| #40 | `scenario-editor` | 情境规则编辑器 | NOT_RUN |
| #41 | `scenarios` | 情境建议目录 | NOT_RUN |
| #42 | `settings` | 设置与状态 | NOT_RUN |
| #43 | `settings-shortcut-editor` | 快捷键编辑 | NOT_RUN |
## 用户要求的交互矩阵

| 检查项 | 状态 | 依据 |
|---|---|---|
| 真实窗口出现与实际逻辑尺寸 | BLOCKED | 未出现可由 Computer Use 读取的掌灯窗口 |
| 900×650 / 1366×768 | NOT_RUN | 仅作为启动参数请求过900×650；未读到真实窗口尺寸 |
| 1920×1080 | BLOCKED | 超出当前1536×816工作区；未调显示设置 |
| 蓝天/星夜主题，标准/紧凑密度 | NOT_RUN | 未进入掌灯设置界面 |
| 鼠标、Tab、Shift+Tab、Enter、Space、Esc、Ctrl+K | NOT_RUN | 未对掌灯窗口注入输入 |
| 弹窗打开、取消、关闭及焦点恢复 | NOT_RUN | 未出现掌灯窗口 |
| 26项页面责任及43项入口 | NOT_RUN | 未逐项打开或操作 |
| 合成数据代表性功能 | NOT_RUN | 未启动任何功能页；未运行任务或外部目标 |
| 正常关闭与资源释放 | BLOCKED | 启动进程最终已退出，但无法确认由窗口关闭协调器正常结束；隔离 TEMP 下仍残留两个临时目录，两个均含 SQLite 文件，均保留未删除 |
| DPI 100%/125%/150% | NOT_RUN | 未读取应用窗口的实际 DPI；未修改系统缩放 |
| 系统剪贴板/真实数据/外部任务 | 未操作 | 遵守本轮限制 |

## 处理建议

当前证据不足以进入页面验收，也不足以判断源码根因。后续如总控安排重开窗口验收，应先由常规启动路径确认可见 Qt 主窗口确实出现，并由获准的桌面通道返回其状态与真实截图；再继续本报告未执行的项目。不要把本轮静态映射、已有 offscreen 测试或本轮进程短暂存活当作可见验收证据。

## 本轮交付差异

仅新增本报告和 `final-batch05-visible-uat01-evidence/SESSION_EVIDENCE.md`。未运行产品测试，未改动应用代码、权限、测试许可或安全清单。未创建提交；本地准备分支保持可供总控审查。




