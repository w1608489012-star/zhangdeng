"""Emit the V0.14 business map, design contract, remediation ledger, and report."""
from __future__ import annotations

import json
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "v2/design-research"
builder = runpy.run_path(str(OUT / "tools/build_v014.py"))
groups = builder["catalog_data"]()

# Each row names the current user-facing surface and real service boundary.
MAP = {
    "home": ("HomePage.qml", "Home / DeviceCore04Bridge / ScenarioInsightBridge", "本机会话状态摘要；不启动监控、不推断缺失事实。"),
    "navigation": ("AllFeaturesPage.qml + FeatureCatalog.js", "ShellBridge.requestNavigate / App.qml 路由", "43 项入口目录；目录可达不代表业务已完成。"),
    "quick-commands": ("App.qml 命令面板", "QuickCommandService / CommandNavigationBridge / NavigationService", "搜索与定位；不隐式启动应用、打开文件或执行工作流。"),
    "quick-control": ("QuickControlPage.qml", "ScenarioInsightBridge / SettingsPreferenceService", "暂停建议和免打扰作用于应用内协调偏好，不暂停底层任务。"),
    "workspace-clipboard": ("WorkspaceCorePage.qml", "WorkspaceAssociationBridge / WorkspaceService / FavoritesStore / ClipboardReadBridge", "可持久关联收藏、剪贴板安全转换预设、快捷入口；关联本身不授权。"),
    "workspace-clipboard-text": ("ClipboardPage.qml", "ClipboardReadBridge / V1 TaskService / PermissionService", "用户显式读取；快照核验、预览、复制或清空均按各自确认合同。"),
    "workspace-favorite-add": ("FavoritesPage.qml 添加入口对话框", "FavoritesBridge / FavoritesStore", "稳定对象身份入藏；收藏不复制权限。"),
    "workspace-favorites": ("FavoritesPage.qml", "FavoritesBridge / FavoritesStore / NavigationService", "持久化排序、对象有效性回核、失效清理和来源上下文返回。"),
    "workspace-launch-preview": ("WorkspaceCorePage.qml 计划预览", "PlanPreviewBridge / WorkspaceExecutionBridge / WorkspaceService / PermissionService", "逐目标身份和权限检查；取消只阻止尚未开始的入口。"),
    "file-rename-preview": ("FilesPage.qml 预览对话框", "FileRenamePreviewBridge / V1 FileOperationService", "预览规则可保存；真实重命名保持 FILE-CORE03 LOCKED。"),
    "file-task-details": ("FilesPage.qml 任务详情", "FileTaskHistoryBridge / TaskService", "只读真实任务事实；未知不显示为空或成功。"),
    "files": ("FilesPage.qml", "FileSearchBridge / FileSearchAdapter / PersistentFileDirectoryRegistry / TaskService", "名称、类型、大小、时间筛选；来源目录身份和权限复核。"),
    "device-profile": ("DevicePage.qml / DeviceLivePanel.qml", "DeviceMonitorBridge / DeviceCore04Bridge / V1 sampling", "按可用指标显示来源与时间；不可用不补造数据。"),
    "device-trends": ("DeviceTrendsPanel.qml", "DeviceHistoryBridge / V1 trend analysis", "只基于持久采样；缺测和采样空档保持显式。"),
    "diagnostics": ("DeviceSelfCheckPanel.qml", "DeviceCore04Bridge / V1 read-only diagnostics", "本地只读诊断与报告；不修复系统、不上传。"),
    "health-question-confirmation": ("DeviceHealthPanel.qml 确认对话框", "DeviceCore04Bridge / health record service", "用户确认只记录确认，不等同于故障确诊或已修复。"),
    "health-records": ("DeviceHealthPanel.qml", "DeviceCore04Bridge / health record service", "观察、处理和解决分别记录；用户输入不覆盖设备事实。"),
    "running-windows": ("WindowSwitchPage.qml", "WindowSwitchLabBridge / V1 WindowsWindowBackend", "主动刷新与选择；按 HWND、PID、创建身份和已登记应用核验。"),
    "running-windows-workspaces": ("WorkspaceCorePage.qml / WindowSwitchPage.qml", "WorkspaceExecutionBridge / WindowSwitchLabBridge", "工作空间目标与实际窗口独立匹配；发现不代表获准切换。"),
    "skills-apps-tasks": ("AppsPage.qml 多标签", "ApplicationCatalogBridge / SkillCatalogBridge / ApplicationExecutionLabBridge / TaskService", "应用登记、技能资格、任务事实分层显示。"),
    "skills-apps-tasks-apps": ("AppsPage.qml 应用标签", "ApplicationCatalogBridge / UserApplicationWorkspaceBridge / ApplicationDirectLaunchBridge", "应用登记和执行许可分离；启动仍须单次身份核验与授权。"),
    "skills-apps-tasks-skills": ("SkillsCatalogPage.qml", "SkillCatalogBridge / V1 SkillRegistry / unified skill call route", "内置与个人技能来源、启停和执行资格分别展示。"),
    "skills-apps-tasks-tasks": ("AppsPage.qml 任务/历史标签", "ApplicationExecutionLabBridge / TaskService / permission audit", "只读任务、事件与授权事实；未知不得重试。"),
    "personal-knowledge": ("PersonalKnowledgePage.qml", "PersonalKnowledgeBridge / PersonalKnowledgeLabAdapter / V1 PersonalKnowledgeService", "本地闪记和私人索引使用既有独立私人库。"),
    "personal-knowledge-index": ("PersonalKnowledgePage.qml 资料索引标签", "PersonalKnowledgeService / PersistentFileDirectoryRegistry", "目录搜索权和正文读取权双层授权；缓存清理与权限回读分开。"),
    "personal-skill-editor": ("PersonalSkillsPage.qml 编辑器", "PersonalSkillBridge / PersonalSkillTemplateService / WorkflowService.validate_definition", "合法 2–8 步模板编辑；生成工作流默认停用、未授权。"),
    "personal-skill-invocation-preview": ("PersonalSkillsPage.qml 预览确认", "PersonalSkillBridge / prepare_invocation / materialize / WorkspaceExecutionBridge", "一次性预览绑定对象身份和版本；依赖目标仍走独立业务门禁。"),
    "personal-skills": ("PersonalSkillsPage.qml", "PersonalSkillTemplateService / PersonalSkillTemplateStore", "技能配置跨会话恢复；启用不等于执行授权。"),
    "automation-rule-editor": ("AutomationPage.qml 编辑器", "AutomationRuleBridge / PersistentScheduleAutomationService / AutomationRuleService", "V1 定义校验和版本控制；动作来源逐条限制。"),
    "automation-rules": ("AutomationPage.qml 规则列表", "AutomationRuleService / CoordinationService / WorkerFileLock", "手动、已支持日程及设备事件受授权和准入约束；不运行任意脚本。"),
    "automation-rules-activity": ("AutomationPage.qml 活动标签", "AutomationRuleService.activities / run_events", "通知动作是应用内持久活动，不是 Windows 系统通知。"),
    "automation-rules-runs": ("AutomationPage.qml 运行历史标签", "AutomationRuleService.list_runs / run_events", "等待、运行、失败、跳过、取消、UNKNOWN 保持独立。"),
    "automation-workspace-plan": ("AutomationPage.qml 工作空间计划对话框", "start_from_automation / WorkspaceExecutionBridge", "自动化来源不能替代人工审批或目标执行授权。"),
    "workflow": ("WorkflowCenterPage.qml", "WorkflowCenterBridge / WorkflowCenterLabAdapter / V1 WorkflowService / WorkflowRunner", "保存、授权、审批和运行分开；自动化来源保持来源门禁。"),
    "workflow-approval-preview": ("WorkflowCenterPage.qml 审批预览", "WorkflowService / CoordinationService / workflow approval bridge", "审批只作用于绑定版本与步骤；拒绝、等待、取消不冒称完成。"),
    "workflow-editor": ("WorkflowCenterPage.qml 编辑器", "WorkflowService.validate_definition / update_workflow", "合法步骤按序和版本管理；不开放文件写入或任意脚本。"),
    "coordination": ("CoordinationPage.qml", "ScenarioInsightBridge / ProactiveCoordinationService / CoordinationService", "事项来源、优先级、时效、处理状态取自持久事实。"),
    "insights": ("CoordinationPage.qml 洞察面板", "LocalInsightService", "摘要来源可追溯；事实、推断、建议、未知分开。"),
    "proactive-coordination": ("CoordinationPage.qml 主动协调面板", "ProactiveCoordinationService / event callbacks", "事件节流至少 5 秒；无高频轮询；忽略不等于解决。"),
    "scenario-editor": ("CoordinationPage.qml 情境编辑器", "ScenarioInsightBridge / ScenarioService / CoordinationPreferenceStore", "多条件草稿与脏状态受离页、关闭守卫保护。"),
    "scenarios": ("CoordinationPage.qml 情境目录", "ScenarioAdviceService / ScenarioService / LocalInsightService", "本地证据缺失或过期时给出未知/不可用，不推定正常。"),
    "settings": ("SettingsPage.qml", "SettingsPreferenceService / PreferenceStore", "偏好按 V2 数据边界持久化；恢复外观默认不删业务数据。"),
    "settings-shortcut-editor": ("SettingsPage.qml 快捷键分类", "SettingsPreferenceService / App.qml Shortcut", "仅掌灯应用内快捷键；冲突校验，不注册系统全局热键。"),
}


def write(path: str, content: str) -> None:
    target = OUT / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content.rstrip() + "\n", encoding="utf-8", newline="\n")


def business_map() -> str:
    rows = [
        "# V0.14 设计入口与真实业务映射",
        "",
        "以 `FeatureCatalog.js` 的43个稳定 UI ID 为唯一目录来源。页面/弹窗归属与服务名从当前 V2 `main.py` 装配、Bridge 和 Batch 02 最终报告核对。`partial` 是目录自述，不代表测试通过；运行状态必须继续由真实服务、会话能力及权限回读。",
        "",
        "| # | 稳定 UI ID | 目录名称 | 路由 / 表面 | 真实服务与状态合同 |",
        "|---:|---|---|---|---|",
    ]
    index = 0
    for group in groups:
        for item in group["items"]:
            index += 1
            surface, service, note = MAP[item["id"]]
            route = item["route"]
            partial = "目录标记部分/受限" if item.get("partial") else "目录未标 partial；仍动态核验"
            route_desc = f"`{route}` → {surface}"
            rows.append(f"| {index} | `{item['id']}` | {item['label']} | {route_desc} | **{partial}**。{service}。{note} |")
    rows.extend([
        "",
        "## 施工解释",
        "",
        "- 不新增 UI ID，不删除或改写产品 `FeatureCatalog.js`。原型仅从该目录生成目录名、类别、路由、能力声明和状态说明，并对过期描述套用 V0.14 设计侧覆盖文案。",
        "- V0.14 原型是离线体验样机，不连接真实服务；其空态、状态和值均为合成展示。只有表中 V2 Bridge/V1 服务负责真实业务事实。",
        "- 文件重命名执行继续 `FILE-CORE03 LOCKED`；系统通知、后台自动调度及 GUI 可见验收状态不因原型出现而改变。",
        "- 最新 REM 状态以 `/v2/construction/FINAL_BATCH02_REPORT.md` 的最终补充表为准。早期历史章节保留为历史记录，不用于当前映射结论。",
    ])
    return "\n".join(rows)


def contract() -> str:
    return """# V0.14 GUI 设计与施工合同（冻结候选）

状态：**候选，未冻结**。视觉方向沿用已认可的“四次元·蓝天与星夜”；V0.14 只收口交互合同和统一规范。最终冻结须由总控和用户裁决。

## 1. 设计原则

- 一个统一导航、一个服务状态来源、同一套微光视觉 token；目录、建议、权限、配置和执行结果不能互相冒领。
- 决策不等于授权，授权不等于执行，执行不等于成功。真实服务事实优先于静态文案。
- 26个页面复用共享组件；不同业务仅提供页面内容和明确的状态合同。
- 首要操作可在900×650纵向滚动到达；不依赖水平滚动。1366×768不能因窄窗适配而退化。

## 2. 色彩与可读性

以下现有正式 token 来自 `v2/app/qml/theme/Palette.qml`；V0.14 浅色次级文字修正为**候选值**，尚未改动正式 Palette.qml。

| 角色 | 蓝天/浅色 | 星夜/深色 | 使用规则 |
|---|---|---|---|
| window | `#F6F8FB` | `#202631` | 页面底色 |
| surface | `#FFFFFF` | `#2A3341` | 表单、弹窗、内容卡 |
| surfaceSoft | `#F7F9FC` | `#313B4A` | 次级卡片、空态 |
| textPrimary | `#253247` | `#F0F3F8` | 标题和正文 |
| textSecondary | `#56657A` | `#CCD5E1` | 次级正文 |
| textMuted（候选修正） | `#526575` | `#ABB7C7` | 普通说明、次级状态 |
| accent | `#4D68C8` | `#637CD8` | 主要行动和选中态 |
| focus | `#7990E2` | `#A5B5FF` | 键盘焦点轮廓，不代替选中背景 |
| border | `#E0E6EF` | `#485465` | 控件和卡片边界 |

对比度按 WCAG sRGB 相对亮度公式计算：浅色现有 `textMuted #728096` 在 `#F6F8FB` 为 **3.764:1**、白色卡片为 **4.005:1**；候选 `#526575` 在蓝天原型底色 `#D8EFFD` 为 **5.086:1**、白色为 **6.039:1**。普通文字目标至少 4.5:1；大字至少 3:1。测试应读取最终渲染色，不只对比设计稿色值。焦点边框与选中背景需保持可辨差异。

## 3. 字体、尺寸和间距

- Windows 优先系统 `Microsoft YaHei`，由系统授权和字体回退提供；不随应用重新分发字体文件。离线 QML Spike 只在进程内加载现有 Windows 字体文件以保证渲染，不写系统设置。
- Spike 灯形标记由本项目 QML 原生矩形/圆形组合绘制；不依赖第三方图标包或外部图片，不新增图标授权/再分发风险。
- 普通正文基准14 px；标题24–26 px，章节18 px，辅助说明12–13 px。重要操作和高频状态不得低于12 px。
- 间距使用现有 Palette：标准页边距22、卡间距13、内容间距12、顶栏72；紧凑模式对应14、9、8、60。紧凑模式仅压缩间距，不缩小可读字号。
- 圆角采用卡片12、控件8–9、提示框8 px；卡片/输入/按钮边框均来自同一语义边界 token。

## 4. 导航和焦点

- Shell 是唯一页面路由权威；首页、侧栏、功能目录、Ctrl+K 和快捷控制都进入统一 `requestNavigate` / 离页守卫。
- 返回保留真实来源页面和对象身份；对象删除、撤权、版本失效后清除失效上下文，回退到有效页面。
- 标题可被程序焦点定位；只有 `:focus-visible` 时显示局部2 px语义焦点线，不画全宽黑框。
- Tab/Shift+Tab 顺序按视觉与任务顺序；Enter/Return 激活焦点上的非危险主操作；Space 遵循控件默认语义；Esc 关闭普通弹窗。脏草稿、待确认和 UNKNOWN 时，Esc、遮罩点击、Ctrl+K、返回和窗口关闭统一走保护提示。
- Enter 不可隐式确认删除、授予权限或启动目标。单次事件只能调用一个安全业务入口。

## 5. 共享组件合同

| 组件 | 设计与行为 |
|---|---|
| PageHeading | 标题、说明、可定位焦点、可选来源返回；窄窗换行，不占整行黑框。 |
| SectionCard | 统一标题层级、边距、边框、选择态和空态；不在每页重复造视觉主题。 |
| StatusNotice | 必须包含真实状态、来源/时效、原因和下一步；区分不可用、拒绝、冲突、失败、部分完成、UNKNOWN。 |
| ActionButton | 主、次、安静、危险四类；同级控件边框规则一致，危险操作色彩和动作距离明显。 |
| FormField | 可见标签、说明、字段级错误、aria-invalid、焦点；错误与草稿输入同时保留。 |
| ObjectList / DataList | 当前选择、目标身份和版本可见；空列表、读取失败、无匹配、截断结果分别呈现。大列表必须虚拟化和有界。 |
| ConfirmDialog | 说明准确业务副作用、目标、授权、版本和取消结果；普通点击外部区域不得静默确认/放弃。 |
| UNKNOWNNotice | 只读复核入口；明确禁止重复操作，不显示猜测性成功。 |

## 6. 业务状态及权限

- 私人资料分别展示目录搜索授权、正文读取授权和缓存行数/清理结果。撤权即时失效旧命中；缓存结果必须独立回读。删除缓存不删除原件。
- 自动化字段错误就地展示；草稿变脏后切页、返回、Ctrl+K、遮罩和退出均由同一守卫处理。用户明确继续编辑、保存或放弃后才继续。
- 工作空间执行显示逐目标顺序、权限和版本。取消只取消尚未开始的目标；已提交的外部操作不能表示已回滚。
- 收藏/快速入口在同页切换对象时清除旧来源；删除或失效对象后不能回到旧目标。
- 文件重命名规则预览可编辑/保存；真实执行继续 FILE-CORE03 锁定。
- 自动化通知合同为掌灯应用内持久活动，不增加 Windows 系统通知。

## 7. 响应式布局

- 900×650：主栏维持可读最小宽度；表单与动作区按纵向分组/换行；正文和步骤列表各自纵向滚动，底部按钮可通过正常滚动到达，不出现横向滚动依赖。
- 1366×768：使用双列或内容栅格，不放大字号造成空洞；弹窗宽度受内容上限约束并留出屏幕边缘安全区。
- 长文件名、审批说明、自动化错误、目标名使用换行或省略并提供完整可访问文本；不得将主要动作挤出可达区域。
- 100/125/150% 系统 DPI 应由真实 Windows 窗口验收；Qt offscreen `QT_SCALE_FACTOR` 仅作程序缩放模拟。

## 8. 43项入口映射

见 `V014_BUSINESS_ENTRY_MAP.md`。其 `FeatureCatalog.js` 稳定 ID、当前页面/标签/弹窗、Bridge 和 V1 服务合同是 Batch 04 扩建唯一入口索引。页面可合并，但责任不可删除；未接入功能必须标注实际状态。
"""


def ledger() -> str:
    return """# V0.14 整改账本

说明：本批只修改 design-research 原型、生成工具、Spike、测试及文档；没有修改正式 QML 页面、V1、业务服务或 EE01。以下 PASS 指离线原型/程序证据，不代表实时产品 GUI 或设计冻结通过。

## P1

| 项 | 基线问题 | V0.14 处理 | 证据/状态 |
|---|---|---|---|
| 页面标题焦点 | 旧原型的标题聚焦表现为生硬宽框。 | 标题保持可程序定位，使用局部 `:focus-visible` 2 px 轮廓；主要按钮有明确焦点线。 | 离线兼容用例06；原生 Button 焦点与 Return/Enter/Space 交互通过。正式页面 QML 未改，产品级视觉仍待后续。 |
| 私人资料撤权/缓存 | 旧流程把权限撤销和缓存结果混为一谈。 | 原型分别显示目录权、正文权、缓存数和独立回读；确认前提供取消；确认后先显示撤权/缓存等待，再更新缓存回读。按 V1 服务真实合同展示，原件不删。 | 原型测试：取消零合成状态变化、两种回读分别可见、撤权先于缓存读回、缓存独立回读；真实私人数据未访问。 |
| 收藏对象上下文 | 同页切换、删除及跨页返回可能带回过期来源。 | 以稳定对象键和来源页/ID维护 returnContext；同页选择、删除引用对象时清除旧上下文；有效对象可返回来源。 | 3项定向反例通过：同页切换、删除失效、跨页返回；真实服务 GUI 未验。 |
| 自动化字段和离页保护 | 字段错误不够明确，脏草稿/遮罩误触可能绕过提示。 | 每字段错误关联输入并标记 `aria-invalid`；脏草稿阻止路由；Esc 和遮罩点击进入显式选择，不静默丢弃。 | 4项原型反例通过：字段显示、离页、Esc、遮罩；确认/放弃只改变离线合成状态。 |

## P2

| 项 | V0.14 处理 | 证据/状态 |
|---|---|---|
| 浅色次级文字对比 | 原型 `--muted #526575`；正式 Palette.qml 现有 `textMuted #728096` 未改，规范列出候选修正。 | 公式复核：现有 3.764:1 / 4.005:1；候选 5.086:1 / 6.039:1。原型实算≥4.5。正式全站 token 移植留待 Batch04。 |
| 按钮边框/步骤裁切 | 四类按钮采用1 px一致边界；工作流步骤使用独立有界滚动容器。 | 浏览器 computed style、滚动容器回归通过；QML 10,000项虚拟列表可滚动。 |
| 版本标识 | 单一 `VERSION="V0.14"` 驱动页眉、版本角标和预览文案。 | 单源断言通过。 |
| Shift+数字键码 | 以物理 `DigitN` 识别组合，不依赖输入法产出的符号字符。 | `Digit1` 与 `!` 组合定向断言通过；真实中文输入法仍未验证。 |
| 原型死代码/重复渲染 | 重建为单一可生成文件；目录由正式 FeatureCatalog 生成。页面路由一次调用只 render 一次；生成器重复运行可校准数据而不堆叠 patch。 | 43项路由逐项可到达；单次 route render 断言通过；生成器两次执行结果可重复。 |
| 截图动画半帧 | 捕获等待双 `requestAnimationFrame`，300 ms fallback 防无渲染帧环境卡住；重复 finalize 有幂等保护。 | `captureReady` 用例通过；Edge 8状态截图和Qt矩阵均完整。截图均非真实可见窗口证据。 |

## 回归来源

- 设计归档只提供 V0.13 prototype 和“22组离线回归通过”的历史说明，未找到可复用的22条原始用例定义。本批保留22项兼容回归的数量和范围，并重建成可重复的22个具名检查；不能声称逐条重跑了归档中的原测试脚本。
- 当前 22 项兼容检查 + 19 项针对性反例/质量检查，共 **41/41 PASS**。原始 V0.13 Blob：`b0399623419a71e4ab3047deb07c4a4b8382c549`。
- 原正式业务源码未变，因此未改 EE01 pin、未执行29范围 verify/run；五个 static_only 未开放。Batch02最终报告中的历史回归保持其原提交归属，不被本批重标。
"""


def report() -> str:
    return """# FINAL-BATCH03｜V0.14 设计收口与原生技术验证报告

## 结论

**状态：PARTIAL（设计冻结候选）。** 离线原型和 Windows offscreen 原生 QML Spike 达到本批程序性验收目标；真实可见 Windows GUI、实机 DPI、用户最终体验裁决和正式设计冻结尚未执行。不得把程序证据称为真实 GUI 验收。

## 工程身份

- 仓库：`w1608489012-star/zhangdeng`
- 分支：`v2-final-batch03`
- 父提交：本机完整历史 `bc4428b410a4f6a18bb34f5a543b5b71e0fa6c57`
- 父 Tree：`d857a6ed504693d01edd32e6bab971ff9e81e422`
- 远端归档参照：`8f08b1071736f84e8e106b5af55e44ddc29015cf`，Tree 与本机父 Tree 一致；两者历史链不同。本批保留本机完整父历史。
- 设计父版：`v2-ui-design-archive`，V0.13 原型 Blob `b0399623419a71e4ab3047deb07c4a4b8382c549`；同时阅读 README、CURRENT_DECISION、V13 addendum 和 ZD-UI-AUDIT02。
- 最终 Commit/Tree：由提交后 `git rev-parse HEAD` 与 `git rev-parse HEAD^{tree}` 确认；见交付回执。报告无法在同一提交中自引用自身 Commit SHA。

## 完成交付

| 交付 | 位置 | 状态 |
|---|---|---|
| V0.14 完整交互原型 | `v2/design-research/prototypes/zhangdeng-v2-four-dimensional-v14.html` | 以 V0.13 方向为父版、从 FeatureCatalog 生成43项入口；交互为离线合成，不连接真实服务。 |
| 可重复构建工具 | `v2/design-research/tools/build_v014.py` | 读取9组/43 IDs，校验唯一性并可重复更新目录文案。 |
| 原型验证工具 | `v2/design-research/tools/verify_v014.py` | Edge headless 检查、41项回归、8张原型状态截图与散列。 |
| 原生 Qt Quick Spike | `v2/design-research/native-spike/Main.qml`、`run_spike.py` | Qt Quick Controls Basic、Palette、Microsoft YaHei、焦点/输入/弹窗、ListView。 |
| 43项入口/服务映射 | `v2/design-research/V014_BUSINESS_ENTRY_MAP.md` | 稳定 UI ID → 页面/标签/弹窗 → V2 Bridge/V1 服务与限制。 |
| 正式 GUI 合同候选 | `v2/design-research/GUI_DESIGN_CONTRACT_V0.14.md` | Tokens、组件、状态、键盘、响应布局和43项映射。 |
| 整改账本 | `v2/design-research/V014_REMEDIATION_LEDGER.md` | P1×4、P2×6逐项记录结果和限制。 |
| 使用说明 | `v2/design-research/README_V0.14.md` | 原型打开方式、可控主题/密度参数和可复跑验证入口。 |
| 测试与截图证据 | `v2/design-research/evidence/` | 41/41原型回归 JSON、8张浏览器原型图、11张 Qt offscreen 图及摘要 JSON。 |

## 整改结果

- P1：标题焦点可见而不画全宽框；私人资料授权与缓存清理分别展示并回读；收藏跨页来源上下文按身份管理；自动化字段错误、脏草稿离页守卫和弹窗误触保护均有离线反例。
- P2：原型浅色次级说明达标；按钮边界统一、步骤区域有界滚动；版本单一来源；Shift+数字使用物理键码；生成器/页面避免重复渲染；捕获等待稳定帧。
- 视觉方向沿用 V0.13 决策。没有以本批声明设计冻结。

## 程序证据

- 环境：Windows 11 执行宿主；Python 3.12.4、pytest 7.4.4、PySide6 6.8.3；使用已存在的 Windows `msyh.ttc` 作为进程内字体，仅读取、不安装、不修改系统。
- 离线 Prototype：Edge headless 本地文件校验 **41/41 PASS**；22项兼容检查 + 19项定向/质量反例。历史归档记录22/22，但归档没有原始22条用例源码；本批重建具名用例，不冒称复跑原脚本。
- Native Spike：**11/11 PASS**：900×650及1366×768各自覆盖蓝天/星夜与标准/紧凑8组合；另有 100/125/150% Qt `QT_SCALE_FACTOR` 模拟3组合。实际 ComboBox 键盘切换两种主题与密度、主题 Palette 即时变化、文本输入、Return/数字键盘 Enter/Space各仅触发一次预览、Esc取消、Microsoft YaHei加载、10,000行虚拟列表及 offscreen PNG 保存均有脚本断言。峰值委托数约23–27；首次绘制约1.408–1.447秒；各配置 Peak Working Set 约82.5–96.7 MiB；最终11次运行均无 QML 警告。数据含 QML、PySide、软件渲染及字体加载，仅是样板启动观测，不代表完整掌灯或生产基准。
- 原型8张 Edge headless PNG 和 QML 11张 offscreen PNG，尺寸/主题/密度/缩放标记齐全，摘要记录各图 SHA-256。它们不是 Windows 可见桌面截图。
- 真实可见 Qt 窗口、系统 DPI、用户键鼠、弹窗屏幕定位和产品程序启动：**NOT_RUN**（本批未获得 Computer Use 授权，也未用其他工具伪装）。

## 正式源码与 EE01

- 本批修改仅限 `v2/design-research/`，没有改产品源码、V1、测试清单或 EE01。
- 因正式源码哈希和批准节点未变化，没有重跑29个 approved 范围 verify/run；不是将其判为通过或重新核验。五个 static_only 仍锁定。
- 设计服务映射来自本地父 Tree 中当前 `main.py` 装配、Bridge、页面和 Batch02最终报告；详细逐项映射见单独文档。

## MMLR / 后续门槛

- Model：PASS（服务/Bridge/授权事实映射，不把原型状态当业务事实）。
- Material：PASS（沿用已认可微光/四次元主题和 Qt Quick Controls Basic；本批未授权正式页视觉大改）。
- Lighting：PARTIAL（关键状态和限制在原型中呈现；真实用户对焦点/弹窗/权限文案的可读性仍待可见验收）。
- Rendering：PARTIAL（Edge/Qt offscreen 8+11截图与程序验证 PASS；真实 Windows 窗口、真实系统 DPI 100/125/150 NOT_RUN）。

下一步正式 GUI 实施合同见 `GUI_DESIGN_CONTRACT_V0.14.md`。视觉偏好最终仍由总控和用户审核。Batch 03完成后停止；不推送、不合并、不发布，不启动 Batch 04。V1/main冻结；FILE-CORE03 LOCKED；V03B UNRESOLVED；REM-005 MITIGATED；五个 static_only 保持锁定。
"""


def main() -> None:
    ids = {item["id"] for group in groups for item in group["items"]}
    if ids != set(MAP):
        missing, extra = ids - set(MAP), set(MAP) - ids
        raise SystemExit(f"UI mapping mismatch: missing={sorted(missing)} extra={sorted(extra)}")
    if sum(len(group["items"]) for group in groups) != 43:
        raise SystemExit("catalog entry count changed")
    write("V014_BUSINESS_ENTRY_MAP.md", business_map())
    write("GUI_DESIGN_CONTRACT_V0.14.md", contract())
    write("V014_REMEDIATION_LEDGER.md", ledger())
    write("FINAL_BATCH03_REPORT.md", report())
    print("wrote mapping=43, design contract, remediation ledger, final report")


if __name__ == "__main__":
    main()
