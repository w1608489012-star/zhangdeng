# FINAL-BATCH04 报告｜正式 GUI 集中施工

## 交付身份

- 分支：`v2-final-batch04`
- 父 Commit：`32262a78110d8b2d8f0a87014bce59519f1178d9`
- 父 Tree：`4a62f4ab655b070aa3e7b95c72f6a39dbcbb72e3`
- 父的 Parent：`ab5709e031e8cb48aa0aa0a739a76c9af61f0699`
- 产品源码实施 Commit：`f21a0a6332a0c1c686ce0f0d30b127be2f4d7311`
- 产品源码 Tree：`4ccb7be89ab7d8b24acfdc5c63ecfb37c2cdbb02`
- 回退锚点：指定父 Commit；所有本批改动位于该父提交之上的独立分支

## 结论摘要

本批将 V0.15 主题和公共组件接入正式 QML 外壳，并重整现有页面的排版、导航、状态提示和交互呈现。正式产品继续调用现有 Bridge 与业务服务；本批没有增加业务执行权限或改写 V1。43 个稳定 UI ID 均保留，按页面、页签、编辑器和对话框共同承载26项正式页面责任。

程序性 GUI 回归：29/29 approved 范围已核验；最终串行运行覆盖380节点，378 PASS、2个既有 SKIP、0 FAIL、0 ERROR。真实 Windows 可见窗口、DPI 和实机截图未执行，结论为 `NOT_RUN`；offscreen 结果不等同于实机验收。本报告不宣布设计冻结或整个 GUI 的可见验收 PASS。

## MMLR 施工记录

### Model｜建模

沿用六大主导航“工作台、工作空间、文件、自动化、资料与技能、全部工具”，保留独立设置入口和 Ctrl+K 全局定位。正式路由覆盖工作台、工作空间（正常核心页/显式演示页）、文件、设置、设备、应用、运行窗口、私人资料、个人技能、自动化、工作流、协调、快捷控制、通用技能、剪贴板、收藏和功能目录。多个稳定 ID 复用一个页面中的页签、对象详情或弹窗；入口可达不代表底层服务已启用，状态继续由真实 Bridge 提供。

26项责任分组表与43项稳定 ID 表见下文。对话框功能以现有页面弹窗、详情表面和页签承载，没有机械创建246个 V1 历史对话框。

### Material｜材质

正式 `Theme.Palette` 集中提供蓝天/星夜、标准/紧凑的语义色彩、字体、字号、间距、圆角、控件高度、边框和状态令牌；偏好仍由现有 `SettingsPreferenceService` 保存。新增15个 `ZD*` 可复用控件组件，并将既有 `SectionCard`、`Sidebar`、`StatusNotice`、`TopBar` 正式用于应用外壳及业务页。按钮、输入、下拉、确认弹窗、状态、图标和滚动条由自绘 QML 组件呈现，同时保留 Qt Quick Controls 键盘和可访问语义，不以默认控件简单换色交付。

### Lighting｜灯光

标题层级、状态提示、按钮变体、选中/悬停/按下/禁用与键盘焦点状态复用语义 Token；工作台四次元口袋以三列对称网格布置，四个入口宽高一致且文字居中。卡片和工作空间目标行使用一致内边距；工作空间目标显示独立序号、名称/身份、状态和操作列。页面仍以功能关系决定整体布局，不强制全部页面对称。

GUI-04 的 offscreen Qt 测试读取实际创建的 QML 控件颜色并检查蓝天/星夜、标准/紧凑的按钮各状态：普通文字至少4.5:1、焦点边界至少3:1、禁用文字至少4.5:1。悬停使用与正式颜色绑定相同的只读预览钩子，因为 offscreen 后端不产生可靠真实指针悬停事件。该证据是 Qt offscreen 渲染，不代表真实 Windows 显示器色彩、DPI 或物理像素验收。

### Rendering｜渲染

正式页面连接现有桥接对象，页面状态不以样板数据冒充业务成功。批准的 Qt offscreen 页面合同检查覆盖900×650和1366×768页面加载、滚动容器和代表性交互；按钮颜色测试覆盖双主题/双密度。未提供真实可见 Windows 截图，也未测试真实100%/125%/150% DPI、1920×1080桌面或中文输入法；这些均留给 Batch 05。

## 26项正式页面责任映射

下表按页面、页签、编辑器和弹窗的责任表面计数，不代表26个独立路由文件。所有行均保留各自既有 Bridge、安全守卫和真实状态来源；43项稳定 ID 的逐项主入口与 QML 表面见下一表。

| # | 正式页面责任 | 稳定 ID | 正式承载表面 |
|---:|---|---|---|
| 1 | 本机工作台 | #1 | `HomePage.qml`：继续工作、设备/任务摘要、四次元口袋、收藏 |
| 2 | 功能目录与统一导航 | #2 | `AllFeaturesPage.qml` + `Sidebar.qml` |
| 3 | 全局命令面板 | #3 | `App.qml` Ctrl+K；只搜索、导航和定位 |
| 4 | 快捷控制 | #4 | `QuickControlPage.qml` |
| 5 | 工作空间与关联对象 | #5、#9、#19 | `WorkspaceCorePage.qml`：详情、关联、启动计划、运行状态 |
| 6 | 剪贴板文本工具 | #6 | `ClipboardPage.qml`：用户明确操作 |
| 7 | 收藏与常用入口 | #7、#8 | `FavoritesPage.qml`、首页收藏与添加表面 |
| 8 | 文件工具与任务详情 | #10、#11、#12 | `FilesPage.qml`：搜索、筛选、任务、预览 |
| 9 | 设备档案与实时状态 | #13 | `DevicePage.qml`、`DeviceLivePanel.qml` |
| 10 | 设备历史趋势 | #14 | `DeviceTrendsPanel.qml` |
| 11 | 本地自检与报告 | #15 | `DeviceSelfCheckPanel.qml` |
| 12 | 健康记录与问题确认 | #16、#17 | `DeviceHealthPanel.qml` |
| 13 | 运行窗口管理 | #18 | `WindowSwitchPage.qml` |
| 14 | 应用登记与任务/权限记录入口 | #20、#21、#23 | `AppsPage.qml` 及原任务记录入口；操作仍由既有服务许可 |
| 15 | 通用技能目录 | #22 | `SkillsCatalogPage.qml` |
| 16 | 私人闪记与资料库 | #24 | `PersonalKnowledgePage.qml` |
| 17 | 私人资料索引 | #25 | `PersonalKnowledgePage.qml` 索引页签 |
| 18 | 个人技能、编辑和调用预览 | #26、#27、#28 | `PersonalSkillsPage.qml` 列表及既有弹窗 |
| 19 | 自动化规则、编辑、活动、运行及计划 | #29–#33 | `AutomationPage.qml` 页签和弹窗 |
| 20 | 工作流中心 | #34 | `WorkflowCenterPage.qml` |
| 21 | 工作流编辑与审批预览 | #35、#36 | `WorkflowCenterPage.qml` 编辑和审批表面 |
| 22 | 任务协调 | #37 | `CoordinationPage.qml` 任务表面 |
| 23 | 只读洞察 | #38 | `CoordinationPage.qml` 洞察表面 |
| 24 | 主动协调 | #39 | `CoordinationPage.qml` 主动协调表面 |
| 25 | 情境建议与规则编辑 | #40、#41 | `CoordinationPage.qml` 情境目录及编辑表面 |
| 26 | 设置与应用内快捷键 | #42、#43 | `SettingsPage.qml` 分类表面；设置独立导航 |

## 43项稳定 UI ID 与正式 QML 入口

该表从冻结的 `V015_BUSINESS_ENTRY_MAP.md` 读取稳定 ID 和入口合同，并将其对应到正式 QML 页面/页签/弹窗。功能状态仍以真实 Bridge/服务为准；目录入口不等于执行能力。完整 Bridge 合同详见原映射文件。

| ID | 稳定 ID | 责任 | 冻结入口 | 正式 QML 表面 |
|---:|---|---|---|---|
| 1 | `home` | 本机工作台 | 工作台 → 本机工作台 | HomePage.qml |
| 2 | `navigation` | 导航与功能目录 | 全部工具 → 目录与分类浏览 | AllFeaturesPage.qml |
| 3 | `quick-commands` | 快捷命令 | 全局入口 → Ctrl+K 全局命令面板 | App.qml / Ctrl+K 命令面板 |
| 4 | `quick-control` | 快捷控制 | 全部工具 → 快捷控制 | QuickControlPage.qml |
| 5 | `workspace-clipboard` | 工作空间与剪贴板 | 工作空间 → 空间列表与对象详情 | WorkspaceCorePage.qml |
| 6 | `workspace-clipboard-text` | 剪贴板文本 | 全部工具 → 剪贴板文本 | ClipboardPage.qml |
| 7 | `workspace-favorite-add` | 添加常用入口 | 工作台 / 收藏 → 添加常用入口弹窗 | FavoritesPage.qml / 添加弹窗 |
| 8 | `workspace-favorites` | 常用入口 | 工作台 / 收藏 → 收藏列表 | FavoritesPage.qml |
| 9 | `workspace-launch-preview` | 工作空间启动前计划 | 工作空间 → 启动计划确认弹窗 | WorkspaceCorePage.qml / 计划确认弹窗 |
| 10 | `file-rename-preview` | 重命名预览 | 文件 → 重命名预览弹窗（写入锁定） | FilesPage.qml / 预览表面 |
| 11 | `file-task-details` | 文件任务详情 | 文件 → 任务详情抽屉 | FilesPage.qml / 任务详情 |
| 12 | `files` | 文件工具 | 文件 → 目录授权、搜索与结果 | FilesPage.qml |
| 13 | `device-profile` | 设备档案 | 全部工具 / 设备 → 设备概览 | DevicePage.qml + DeviceLivePanel.qml |
| 14 | `device-trends` | 设备历史趋势 | 全部工具 / 设备 → 趋势页签 | DeviceTrendsPanel.qml |
| 15 | `diagnostics` | 本地自检与报告 | 全部工具 / 设备 → 自检与报告 | DeviceSelfCheckPanel.qml |
| 16 | `health-question-confirmation` | 健康问题确认 | 全部工具 / 设备 → 健康问题确认弹窗 | DeviceHealthPanel.qml / 确认表面 |
| 17 | `health-records` | 健康记录 | 全部工具 / 设备 → 健康记录页签 | DeviceHealthPanel.qml |
| 18 | `running-windows` | 运行窗口 | 全部工具 / 应用与窗口 → 运行窗口列表 | WindowSwitchPage.qml |
| 19 | `running-windows-workspaces` | 工作空间运行视图 | 工作空间 → 空间内应用运行状态 | WorkspaceCorePage.qml / 运行区 |
| 20 | `skills-apps-tasks` | 技能、应用与任务中心 | 全部工具 / 应用与窗口 → 应用、技能与任务中心 | AppsPage.qml / 应用与任务区 |
| 21 | `skills-apps-tasks-apps` | 应用登记 | 全部工具 / 应用与窗口 → 应用登记页签 | AppsPage.qml |
| 22 | `skills-apps-tasks-skills` | 通用技能目录 | 资料与技能 → 通用技能目录 | SkillsCatalogPage.qml |
| 23 | `skills-apps-tasks-tasks` | 任务与权限记录中心 | 全部工具 / 协调 → 任务与权限记录 | AppsPage.qml / 任务记录入口 |
| 24 | `personal-knowledge` | 私人闪记与资料库 | 资料与技能 → 闪记与资料库 | PersonalKnowledgePage.qml |
| 25 | `personal-knowledge-index` | 本地文本索引 | 资料与技能 → 本地文本索引页签 | PersonalKnowledgePage.qml / 索引页签 |
| 26 | `personal-skill-editor` | 个人技能卡编辑器 | 资料与技能 → 个人技能编辑器 | PersonalSkillsPage.qml / 编辑对话框 |
| 27 | `personal-skill-invocation-preview` | 个人技能调用预览 | 资料与技能 → 调用预览弹窗 | PersonalSkillsPage.qml / 调用预览对话框 |
| 28 | `personal-skills` | 个人技能卡 | 资料与技能 → 个人技能列表 | PersonalSkillsPage.qml |
| 29 | `automation-rule-editor` | 自动化规则编辑器 | 自动化 → 规则编辑器 | AutomationPage.qml / 规则编辑 |
| 30 | `automation-rules` | 自动化规则中心 | 自动化 → 规则页签 | AutomationPage.qml / 规则页签 |
| 31 | `automation-rules-activity` | 自动化活动记录 | 自动化 → 活动页签 | AutomationPage.qml / 活动页签 |
| 32 | `automation-rules-runs` | 自动化运行记录 | 自动化 → 运行历史页签 | AutomationPage.qml / 运行页签 |
| 33 | `automation-workspace-plan` | 规则触发的工作空间计划 | 自动化 → 工作空间待确认计划 | AutomationPage.qml / 工作空间计划 |
| 34 | `workflow` | 工作流中心 | 自动化 → 工作流页签 | WorkflowCenterPage.qml |
| 35 | `workflow-approval-preview` | 工作流审批预览 | 自动化 → 审批预览弹窗 | WorkflowCenterPage.qml / 审批预览 |
| 36 | `workflow-editor` | 工作流编辑器 | 自动化 → 工作流编辑器 | WorkflowCenterPage.qml / 编辑表面 |
| 37 | `coordination` | 任务协调 | 全部工具 / 协调 → 任务协调 | CoordinationPage.qml / 任务页签 |
| 38 | `insights` | 只读洞察 | 全部工具 / 协调 → 只读洞察 | CoordinationPage.qml / 洞察页签 |
| 39 | `proactive-coordination` | 主动协调 | 全部工具 / 协调 → 主动协调 | CoordinationPage.qml / 主动协调页签 |
| 40 | `scenario-editor` | 情境规则编辑器 | 全部工具 / 协调 → 情境规则编辑器 | CoordinationPage.qml / 情境编辑表面 |
| 41 | `scenarios` | 情境建议目录 | 全部工具 / 协调 → 情境建议目录 | CoordinationPage.qml / 情境建议表面 |
| 42 | `settings` | 设置与状态 | 设置（独立入口） → 外观与应用状态 | SettingsPage.qml |
| 43 | `settings-shortcut-editor` | 快捷键编辑 | 设置（独立入口） → 快捷键分类 | SettingsPage.qml / 快捷键分类 |

## A–F施工结果

- **A｜全局外壳与公共组件：** App 正式外壳使用六大主导航、独立设置、顶栏和全局命令入口；现有导航守卫、选中路由、草稿/UNKNOWN/关闭责任保留。共享组件通过 `components/qmldir` 注册；双主题/双密度由统一 `Theme.Palette` 驱动。
- **B｜工作台与工作空间：** 首页呈现真实会话、继续工作、四向入口、有限摘要和收藏可用状态；工作空间目标列已结构化对齐。原有工作空间关联、应用/目录目标、执行预览、授权、取消未开始目标及任务历史继续走现有服务。
- **C｜文件、应用与窗口、设备：** 统一组件、状态和间距接入相关现有页。文件搜索/定位与重命名授权仍分开；真实重命名未解锁。应用身份核验、窗口身份合同、设备采样和诊断服务未被本批改写。
- **D｜资料与技能：** 私人资料、双层授权、撤权/缓存状态与技能启停/版本/确认路径沿用原 Bridge。技能模板生成与执行资格继续分离。
- **E｜自动化、工作流与协调：** 规则、活动/运行、工作流、协调和情境页面统一主题/组件；授权、审批、UNKNOWN 只读恢复、事件节流和服务状态仍由原服务负责。
- **F｜功能目录、设置与收尾：** 43项目录仍保留稳定 ID 和中文入口；设置保持独立入口；快捷键继续限定掌灯应用内。正式路由不再使用泛化英文占位页。`PlaceholderPage.qml` 若仍存在于仓库，是未被正式路由加载的历史文件，不是用户可见正式页面。

## N-01 至 N-07 遗留责任

详细处理与证据边界见 `FINAL_BATCH04_RESPONSIBILITY_LEDGER.md`。正式候选状态：N-01 矢量状态图形、N-02 语义占位 Token、N-03 Ctrl+K 一次导航/no-write、N-04 自绘应用弹窗 Header、N-05 口袋及目标行结构对齐、N-06 紧凑尺寸单一来源、N-07 中文正式路由与目录映射，均为程序性 FIXED。N-05 的目标列像素对齐仍需真实窗口复核；Windows 实机视角不因程序性状态而销账。

## EE01、测试与证据

- 测试入口：隔离 Python 3.12.4、pytest 7.4.4、PySide6 6.8.3；统一从 `v2/tools/test_runner.py` 的精确命名范围进入，所有 QML 证据均为 Qt offscreen。
- 最终全范围核验：29/29 approved 范围均为 `VERIFIED`；5个 `static_only` 范围保持锁定且未运行。按范围计的总库存为1,382（基线1,374），approved 节点为380（基线372），static-only 范围预期节点合计1,002，范围数量维持29 approved / 5 static-only。
- 批准节点继承：对父基线和当前范围节点身份逐项比较，0项删除，新增8项，全部属于 GUI-04 的精确布局/交互测试。GUI-04 从20项增为21项；其余 approved 范围原有节点身份不变。五个 static-only 范围及执行许可未修改。
- 最终串行运行：Python 3.12.4、pytest 7.4.4、PySide6 6.8.3；进程级 `TEMP/TMP=D:\codex\tmp\zd-b04`，EE01 子进程使用 Qt offscreen。29个范围覆盖380节点：378 PASS、2既有 SKIP、0 FAIL、0 ERROR。`skill_core01` 的符号链接用例因当前 Windows 账户无法创建符号链接而 SKIP；`product_realuse06` 的符号链接用例因需改变系统策略而 SKIP。未增加 SKIP。
- 首轮整批运行未计入最终结果：父进程继承的 Codex 长临时路径下，工作流范围出现 WorkerFileLock 临时目录 `FileNotFoundError` / 清理 WinError 32；另有一次 Qt 弹层候选未在测试树中找到。原始失败摘要与日志保留。设置进程级短 `TEMP/TMP` 后，受影响的 `function_closure03/04/05`、`product_realuse13`、`gui_closure04` 定向重跑全部通过；没有修改业务源码掩盖这些失败。随后以同一短路径完整重跑29个范围并获得上述最终结果。
- EE01 索引与原始证据外置保存于 `D:\codex\handoff\FINAL_BATCH04\ee01-evidence`：`final-29-scope-verify-index.json`、`final-29-scope-run-index.json`、`final-29-scope-run-totals.json`、runner 控制台日志及本次 EE01 summary/collect/run 日志；目录含 `SHA256SUMS.txt`。外部归档共770个文件含 SHA-256 记录，首次失败证据也保留。
- 真实 Windows 可见窗口截图、全屏截图、Windows DPI、屏幕工作区与中文输入法：`NOT_RUN`。没有使用 offscreen 图像冒充可见 GUI 证据，也未调用 Computer Use 或启动正式产品窗口。

## 业务与安全边界

本批是正式 GUI 接入与一致性施工，没有修改 V1/main，没有给现有模块增加权限或放开功能开关。目录、首页、按钮与设置只反映当前 Bridge/服务状态。保留：FILE-CORE03 `LOCKED`；V03B `UNRESOLVED`；REM-005 `MITIGATED`；五个 `static_only` 只做既定核验、不运行。剪贴板仍须用户显式读取；私人资料与主业务数据库边界不变；收藏和导航不授予权限；自动化/工作流不因可见入口而自动执行。真实业务操作仍由原任务、授权、审批和 UNKNOWN 守卫控制。

## 修改文件

产品源码以 Git 提交差异为准。主要涉及：`App.qml`、`Palette.qml`、15个新增 `ZD*` 公共组件、26个责任页面/面板与 `FeatureCatalog.js`；验证变更限于 GUI01/GUI04/个人技能相关测试、EE01 节点目录/范围来源哈希和 runner catalogue pin；施工报告和 N 责任账本独立记录。最终提交会保留完整逐文件差异；提交后另行核对文件 Blob SHA 与 Git Tree。

## 遗留责任与风险

- 真实可见 GUI 和实际 Windows 字体/显示状态没有本轮证据；不能从 offscreen 结果推断。
- 真实100%、125%、150% DPI、1920×1080、中文输入法、窗口缩放时弹层锚定和系统文件选择器外观留 Batch 05。
- N-05 目标行结构已有自动合同，目标列和长文在真实窗口中的观感仍未验证。
- 文件真实重命名仍由 FILE-CORE03 锁定；其页面预览不代表执行可用。
- 各业务模块是否能执行仍取决于原服务和用户授权，本批不将入口完整等同底层产品能力完整。

## 启动方式与截图状态

- 隔离预览入口（不加载正式用户数据库）：`D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe -B v2/app/main.py --dev-isolated-db --dev-window-size 1366x768`。这是可复现的启动命令，本批未实际打开可见窗口。
- 正常产品模式入口为 `python -B v2/app/main.py`，会使用当前配置的数据目录；本批没有运行该模式。
- 本交付没有真实窗口截图。Qt offscreen 仅用于程序测试；真实可见双主题截图、实际 Windows DPI、完整窗口矩阵和中文输入法验收留待 Batch 05。

## 版本、回退与交付包

- 产品源码 Commit：`f21a0a6332a0c1c686ce0f0d30b127be2f4d7311`。
- 产品源码 Tree：`4ccb7be89ab7d8b24acfdc5c63ecfb37c2cdbb02`。
- Parent：指定归档提交 `32262a78110d8b2d8f0a87014bce59519f1178d9`；报告身份的后续本地提交及 Bundle 校验值列于外置交付回执。
- Parent：`32262a78110d8b2d8f0a87014bce59519f1178d9`。
- 回退：回到指定父提交即可撤销本批；不影响父提交或其他分支。
- 可恢复 Bundle：已在 `D:\codex\handoff\FINAL_BATCH04\v2-final-batch04.bundle` 创建并通过 `git bundle verify`；当前最终报告提交后的 Bundle SHA-256 见外置交付回执。
- 本分支只作本地提交；没有推送、合并或发布。
