# FINAL-BATCH05-VISIBLE-UAT02 实机验收报告

## 总结

**总体状态：BLOCKED；实机页面验收未开始。** 本轮先发生过一次未按归档规程设置临时目录及清理变量的预备启动；该次明确排除在验收证据之外，相关残留未清理。读取启动诊断归档后，按其规程执行了一次有效验收启动，等待4秒。Computer Use 窗口清单没有「掌灯」；后续只读 Windows 进程快照中，启动器及其后代均已不存在；按标题匹配的顶层窗口也不存在。因此没有掌灯截图、Qt 主窗句柄或可操作窗口，不能继续页面和键鼠验收。有效启动失败后没有再次启动，没有修改源码，没有操作无关应用。

## 身份和来源核对

- 施工分支：`v2-final-batch05`。
- 指定产品源码 Commit：`fd4b06fbe44efca8510d76f041b92df8b3d7fdc1`。
- 指定产品源码 Tree：`eeb67476a025470f4f6d6ccec43cbc6f97becc0a`。
- 本轮开始时本地 HEAD 已为诊断文档归档 Commit `a9a1e7d394b45ad4f0285b8473e304282d0c639b`，Parent 为指定源码 Commit `fd4b06fbe44efca8510d76f041b92df8b3d7fdc1`，Tree 为 `f248d5b29866586182ffb2363641d4c2211c56ef`。
- `a9a1e7d` 只新增启动诊断报告及证据文件；`git diff HEAD^ HEAD -- v2/app src` 为空。对照 `main.py` 与 `App.qml` 的父/子 Blob，分别为 `f5b2d834f109d28149ff3b69578fce0cee77ba06`、`c192bc31892be55fbb08456403471aca62af2c6c`，产品源码未漂移。
- 本轮有效验收运行命令：`python.exe -u -B v2/app/main.py --dev-isolated-db --dev-window-size 900x650`。此前的预备启动不计入结果：它发生在读取诊断报告之前，TEMP 位于 `D:\codex`，且清理了超出归档规程的 Qt 环境变量；不以它作任何验收结论。预备运行时间约为 09:04（本地），正式按规程的有效运行约为 09:10（本地）。
- Python 环境：3.12.4；PySide6/Qt 6.8.3。TEMP/TMP 与 LOCALAPPDATA 使用本轮专用隔离目录；仅子进程的 Qt offscreen/platform 插件变量被清除。
- 按诊断规程使用专用目录 `C:\Users\16084\agent-tools\batch05-uat02-runtime`，只清除子进程的 `QT_QPA_PLATFORM`、`QT_QUICK_BACKEND`、`PYTHONUTF8`，其他环境变量保留。启动后等待4秒。启动器 PID `17148` 初次观察时仍运行，`MainWindowHandle=0xB09DA`、标题为 Python 可执行程序路径，不能单独当作掌灯窗口。

## 第一关：真实窗口发现

- Computer Use `listWindows()` 未返回标题「掌灯」的窗口；返回的其他应用窗口均未选择或操作。
- 首次进程快照脚本因其 PowerShell 会话未定义 `ZDNativeSnapshot` 类型而未执行有效查询；随后在单次脚本内定义查询并通过只读 Toolhelp 快照，未找到启动器 PID `17148` 或仍存活的子 Python 进程。该查询脚本问题没有触发应用交互，也没有再次启动应用。
- 只读 `EnumWindows` 按启动器后代所有权或精确标题「掌灯」筛选，未返回任何顶层窗口；因此没有可核实的 `Qt683QWindowIcon` 掌灯窗口。
- 有效启动的标准输出和标准错误各为0字节；启动器退出码未捕获。CIM 查询被执行环境拒绝，但以只读 Toolhelp 进程快照完成了进程树核验。
- 这不是“系统找到窗口而 Computer Use 漏识别”的工具阻断证据；系统侧也未发现目标窗口。启动/退出根因仍未确认。本轮遵守停止条件，没有第二次启动。
- 归档中此前诊断到的窗口身份和 `0xC0000005` 是历史诊断证据，不代表本轮启动状态。本轮 `HomePage.qml:68` 关闭期 TypeError：NOT_RUN；没有掌灯窗口或错误日志，不能判断是否出现。启动器初始存活状态和后续消失状态已分别记录，但无法把消失等同于 Qt 应用正常退出；本轮进程退出码未知。

## MMLR 四阶段

| 阶段 | 状态 | 本轮实际范围 |
|---|---|---|
| Model | PARTIAL | 只读核对冻结的26项责任表和43项入口映射，并将逐项实机状态列入下表。未在运行应用验证导航、详情、返回和能力状态。 |
| Material | NOT_RUN | 未观察正式产品双主题、双密度、公共控件、图标、字体或弹窗。 |
| Lighting | NOT_RUN | 未观察实际层级、对齐、留白、对比、焦点或安全状态提示。 |
| Rendering | BLOCKED | 没有运行中的可见掌灯窗口，无法截图或操作。 |

## 26项页面责任验收矩阵

所有项目均为 `NOT_RUN`：页面未打开；下表只引用正式责任账本映射，不冒称实机核验。

| # | 页面责任 | 稳定 ID | 责任账本中的承载面 | 本轮实机 |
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
## 43项稳定 UI ID 验收矩阵

所有项目均为 `NOT_RUN`：入口存在性、中文标签、路由、目标状态和返回路径均未能在窗口中验证。

| UI ID | 稳定 ID | 功能 | 本轮实机 |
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
## 按组验收状态

| 组 | 覆盖范围 | 状态 | 原因 |
|---|---|---|---|
| A | 工作台、导航、命令面板、快捷控制 | BLOCKED | 无可见窗口 |
| B | 工作空间、收藏、剪贴板、文件工具 | NOT_RUN | 无可见窗口；未读系统剪贴板、未执行文件操作 |
| C | 设备、应用、运行窗口、诊断 | NOT_RUN | 无可见窗口；未启动外部任务或设备采集 |
| D | 私人资料、索引、通用技能、个人技能 | NOT_RUN | 无可见窗口；未访问真实资料 |
| E | 自动化、工作流、审批 | NOT_RUN | 无可见窗口；未触发规则或工作流 |
| F | 任务协调、洞察、情境、设置 | NOT_RUN | 无可见窗口；未改偏好设置 |

## N-01 至 N-07

| 项目 | 核验责任 | 本轮状态 | 备注 |
|---|---|---|---|
| N-01 | 原创矢量图标替换勾号 | NOT_RUN | 未观察正式界面 |
| N-02 | 星夜输入框占位语义颜色 | NOT_RUN | 未观察星夜主题 |
| N-03 | 正式 Ctrl+K 候选点击导航且无执行副作用 | NOT_RUN | 没有命令面板；独立样板历史修复不抵扣正式应用验收 |
| N-04 | 自定义弹窗标题栏 | NOT_RUN | 未打开正式弹窗 |
| N-05 | 按钮、四次元口袋、卡片和目标列对齐 | NOT_RUN | 未观察正式布局 |
| N-06 | 紧凑控件高度统一 | NOT_RUN | 未切换紧凑密度 |
| N-07 | 正式中文路由标签及页面接入 | NOT_RUN | 未读取运行中路由 |

## 缺陷与资源状态

| 编号 | 严重度 | 现象 | 判定 |
|---|---|---|---|
| B05-UAT02-01 | 验收阻断 / P1候选，根因未证实 | 一次指定启动在最初观察时仍存活但未呈现可定位的掌灯窗口；后续进程快照没有启动器/子进程，系统窗口枚举没有标题匹配窗口 | BLOCKED；不能仅据此归因为产品或桌面控制工具 |
| B05-UAT02-02 | 生命周期风险待核 | 本轮启动器最终不在进程快照中，但没有退出码或 Qt 关闭事件证据 | BLOCKED；不能认定正常关闭，也不能确认 HomePage.qml:68 TypeError |

按规程运行的隔离 TEMP 下保留了 `zhangdeng-v2-workspace-core01-eej1us_l\isolated-test.sqlite3`（606,208 字节；只检查文件元数据，未读取数据库内容）；未删除本轮或既有诊断残留。该次专用 LOCALAPPDATA 下没有偏好文件。预备启动的 `D:\codex\handoff\final-batch05-visible-uat02-runtime` 中保留 `zhangdeng-v2-workspace-core01-2b_v88jn\isolated-test.sqlite3`（606,208 字节）及空 stdout/stderr；这些残留未清理，也不作为验收证据。进程消失不等于数据库资源已安全清理，资源释放结论为 `BLOCKED`。

## 限制和未运行项

- 因没有目标窗口，900×650 为启动参数而非实际读回尺寸；1366×768、页面滚动、输入、主题/密度切换、弹窗、正常退出均 NOT_RUN。
- 当前显示器观测为1536×864、工作区1536×816；1920×1080及真实 DPI 100%/125%/150%仍 BLOCKED/NOT_RUN，未更改系统显示设置。
- 本轮没有截图。Computer Use 清单出现的其他应用均未选择或操作。
- 未运行 pytest或批准测试范围；未重复378项既有回归。
- 未修改产品源码、安全权限、测试清单或系统设置；未读取剪贴板、正式数据库或真实个人文件；未执行外部任务。

## 最小整改建议

先用能取得确切 Python 退出码和 Qt 标准输出/错误的获准启动观察方式确认程序为何在初始存活后退出；同时从 `main.py` 返回码/Qt `rootObjects()`/`lastWindowClosed` 生命周期证据区分 Python 启动器、Qt 应用与窗口发现状态。需要新授权时再继续实机验收；本报告不提出产品代码修复结论。

## 交付差异与回退

本报告、`final-batch05-visible-uat02-evidence/SESSION_EVIDENCE.md` 与 `final-batch05-visible-uat02-evidence/SHA256SUMS.txt` 为本轮新增文档/证据；未能取得真实窗口截图，产品源码无变更。哈希清单覆盖报告和会话证据。验收提交将以诊断归档 `a9a1e7d394b45ad4f0285b8473e304282d0c639b` 为父提交，保留其父链和所有既有报告；可回退到该父提交，不重置或改写历史。
