# GUI-CLOSURE05｜全局整合与 Windows 可见验收准备报告

## 结论

**全局程序准备：PARTIAL。Windows 可见验收：NOT_RUN。GUI-CLOSURE05 不判定为 PASS。**

本批完成了43项 UI 责任与当前功能目录的 ID/路由对照、GUI-01 至 GUI-04 的程序性回归、EE01 远端清单完整性核验和源文件身份核对。没有启动掌灯窗口、控制桌面或取得屏幕截图，因为本轮没有新的明确桌面操作授权。所有真实窗口、物理键鼠、显示器/DPI、窗口关闭与现场资源释放项目保持 NOT_RUN；没有用 offscreen 截图替代。

本批没有修改产品源码、V1 或测试许可。仅交付本报告及本轮 EE01 脱敏日志和摘要。

## 1. 基线与源码身份

- 仓库：`w1608489012-star/zhangdeng`
- 分支：`v2-gui-closure05`
- 父 Commit：`a54abe5e8dd0ba65982bfcfeb64e93c59345a2f3`
- 父 Tree：`68195a9dda8043fdeed51347f874c6628082a42c`
- 开始施工时 GitHub 比较结果：新分支与父 Commit `identical`，ahead 0、behind 0、文件差异 0。
- 回退锚点：上述父 Commit/Tree。本批不触碰其他分支、V1 或正式数据。

测试使用既有 Windows Python 3.12.4、pytest 7.4.4、PySide6 6.8.3 隔离虚拟环境。环境配置为不继承系统 site-packages；测试由 EE01 的受限子进程以 Qt offscreen 环境执行。

本地测试源是 GitHub 导出目录，没有 `.git`。EE01 摘要中的 `native_git_checkout` 为 BLOCKED；因此不声称完成原生远端 clone、原生工作树状态或 `git diff --check`。为校验运行源码，本批把 42 个获准可执行范围引用的仓库内 Python 源文件逐个按原始文件字节计算 Git blob SHA-1，并与本分支 GitHub 文件 Blob 比对，42/42 一致。首轮批量读取有一项未返回 Blob 元数据，单独重读后匹配。比较时排除了本机全局 `core.autocrlf=true` 产生的过滤型哈希，使用未过滤的原始字节身份。

关键远端文件身份：

| 文件 | GitHub Blob SHA |
|---|---|
| `v2/verification/V2_COVERAGE01_43_UI_MATRIX.md` | `1a4bdbaebd0725feab2c69dc76fb296bdaf10b23` |
| `v2/app/qml/pages/FeatureCatalog.js` | `88e65b93045b981dd8ed0098282e0a1d8d9be382` |
| `v2/app/qml/App.qml` | `f33db41e99772ec32d0cc9abba378be13a56cc4d` |
| `v2/app/qml/theme/Palette.qml` | `52291a50fb07894b416876a399aab91b3f9209b7` |
| `v2/app/qml/pages/SettingsPage.qml` | `f123c0b3bf5904c29935f32656638cb90849730a` |
| `v2/tools/test_runner.py` | `88bdc6aea499ac0bcba857ae581e3088b4f20b8b` |
| `v2/tools/test_scopes.json` | `351208fdf9592a3dcb1a52da87b2f01d51548095` |
| `v2/tools/approved_nodes.json` | `23fb8a0f88e965213710b813ebf278b68bb6dd94` |
| `v2/app/evidence/knowledge_core02_test_safety.py` | `4c14c5b9149ebe92fd843c7f649c593d70f344dc` |
| `v2/construction/GUI_CLOSURE04_REPORT.md` | `f82dac3cf6752d04ad993c76e89a6a5f42ffc052` |

## 2. 43 项稳定 UI 责任与当前归属

稳定 ID 从原矩阵逐项抽取，并与远端 `FeatureCatalog.js` 中的 ID 集合比较：43 行、43 个唯一 ID，两边集合完全一致。类型区分页面、标签、编辑器、对话框/预览。以下“状态”表示功能交付范围，不代表本轮 GUI 验收结果；本轮每项可见 GUI 均为 NOT_RUN。

| # | 稳定 ID · UI 类型 | 当前路由/分类 | 当前实际能力与限制 | 交付状态 | 本轮可见 GUI |
|---:|---|---|---|---|---|
| 1 | `automation-rule-editor` · 编辑器 | `automation/editor` | 提供本地草稿与校验；规则保存、授权、启停和触发服务未接入。 | 部分实现 | NOT_RUN |
| 2 | `automation-rules` · 页面 | `automation/rules` | 规则目录显示服务未连接；可进入规则草稿，不会假报持久化记录。 | 部分实现 | NOT_RUN |
| 3 | `automation-rules-activity` · 标签 | `automation/activity` | 活动来源服务未接入；当前显示不可读取状态，不代表没有活动。 | 部分实现 | NOT_RUN |
| 4 | `automation-rules-runs` · 标签 | `automation/runs` | 运行历史服务未接入；不生成模拟运行记录。 | 部分实现 | NOT_RUN |
| 5 | `automation-workspace-plan` · 对话框/预览 | `automation/plan` | 规则触发链未接入；独立于用户主动生成的工作空间计划。 | 部分实现 | NOT_RUN |
| 6 | `coordination` · 页面 | `coordination/tasks` | 显示任务事实服务未接入状态；不把无数据描述为没有任务。 | 部分实现 | NOT_RUN |
| 7 | `device-profile` · 页面 | `device` | 设备档案与监测能力按隔离实验状态开放。 | 部分实现 | NOT_RUN |
| 8 | `device-trends` · 页面 | `device` | 历史趋势来自本地已记录的采样；缺测与空档单独显示。 | 已实现待验 | NOT_RUN |
| 9 | `diagnostics` · 页面 | `device` | 只读自检与报告限设备隔离实验，不进行修复或外部启动。 | 已实现待验 | NOT_RUN |
| 10 | `file-rename-preview` · 对话框/预览 | `files` | 仅合成文件预览与安全取消，真实重命名未开放。 | 部分实现 | NOT_RUN |
| 11 | `file-task-details` · 对话框/详情 | `files` | 只读展示当前隔离文件会话中已核验的任务事实。 | 已实现且验证 | NOT_RUN |
| 12 | `files` · 页面 | `files` | 只读搜索、合成文件预览与历史；不操作个人目录。 | 部分实现 | NOT_RUN |
| 13 | `health-question-confirmation` · 对话框 | `device` | 确认问题不等于诊断或修复设备。 | 已实现待验 | NOT_RUN |
| 14 | `health-records` · 页面 | `device` | 人工观察与候选事件分开记录。 | 已实现待验 | NOT_RUN |
| 15 | `home` · 页面 | `home` | 查看当前会话状态与继续工作入口。 | 部分实现 | NOT_RUN |
| 16 | `insights` · 页面 | `coordination/insights` | 当前没有连接可核验的洞察来源；不制造诊断或推测事实。 | 部分实现 | NOT_RUN |
| 17 | `navigation` · 页面 | `all` | 按稳定功能编号查看归属和当前接入状态。 | 部分实现 | NOT_RUN |
| 18 | `personal-knowledge` · 页面 | `personal-knowledge` | 仅使用本次隔离私人资料库，不读取真实个人资料。 | 部分实现 | NOT_RUN |
| 19 | `personal-knowledge-index` · 标签 | `personal-knowledge` | 目录与正文读取须分别授权，并限定合成来源。 | 已实现待验 | NOT_RUN |
| 20 | `personal-skill-editor` · 编辑器 | `personal-skills` | 个人技能卡使用固定受控模板；不运行工作流。 | 部分实现 | NOT_RUN |
| 21 | `personal-skill-invocation-preview` · 对话框/预览 | `personal-skills` | 只生成隔离配置；不启动工作空间或应用。 | 已实现待验 | NOT_RUN |
| 22 | `personal-skills` · 页面 | `personal-skills` | 仅在技能卡隔离实验中加载合成技能卡。 | 部分实现 | NOT_RUN |
| 23 | `proactive-coordination` · 页面 | `coordination/proactive` | 建议与确认/执行许可分离；主动协调服务尚未接入。 | 部分实现 | NOT_RUN |
| 24 | `quick-commands` · 页面 | `commands` | 使用现有 Ctrl+K 命令面板进行本地搜索与导航；本批真实键盘未验。 | 部分实现 | NOT_RUN |
| 25 | `quick-control` · 页面/面板 | `quick-control` | 复用现有页面导航与 Ctrl+K 命令面板；不增加命令解析器或执行权限。 | 部分实现 | NOT_RUN |
| 26 | `running-windows` · 页面 | `running-windows` | 仅固定窗口替身与隔离运行视图，不枚举真实桌面。 | 已实现待验 | NOT_RUN |
| 27 | `running-windows-workspaces` · 标签 | `running-windows` | 显示固定替身运行状态，不启动未运行应用。 | 已实现待验 | NOT_RUN |
| 28 | `scenario-editor` · 编辑器 | `coordination/scenario-editor` | 支持可取消的本地情境草稿与校验；保存和触发服务未接入。 | 部分实现 | NOT_RUN |
| 29 | `scenarios` · 页面 | `coordination/scenarios` | 目录数据未接入；草稿不会被显示为正式规则。 | 部分实现 | NOT_RUN |
| 30 | `settings` · 页面 | `settings` | V2 独立偏好服务跨进程保存主题与密度；快捷键仍为未持久化草稿。 | 部分实现 | NOT_RUN |
| 31 | `settings-shortcut-editor` · 对话框/编辑器 | `settings/shortcuts` | 打开设置中心的快捷键分类；支持格式与冲突校验，草稿不注册系统热键、不持久化。 | 部分实现 | NOT_RUN |
| 32 | `skills-apps-tasks` · 页面/中心 | `apps` | 目前只有受限的隔离应用登记与相关记录子集。 | 部分实现 | NOT_RUN |
| 33 | `skills-apps-tasks-apps` · 标签 | `apps` | 仅使用不可运行的合成应用文件与隔离数据库。 | 已实现待验 | NOT_RUN |
| 34 | `skills-apps-tasks-skills` · 标签 | `skills-catalog` | 只读展示随应用审核的内置技能声明；启用状态未知、执行资格未核验，不能从目录启动技能。 | 部分实现 | NOT_RUN |
| 35 | `skills-apps-tasks-tasks` · 标签 | `apps` | 只覆盖部分隔离应用/窗口事实；不是全局任务或权限中心。 | 部分实现 | NOT_RUN |
| 36 | `workflow` · 页面 | `workflow-center/workflows` | 提供工作流草稿与只读状态说明；持久化、审批与运行服务未接入。 | 部分实现 | NOT_RUN |
| 37 | `workflow-approval-preview` · 对话框/预览 | `workflow-center/preview` | 仅预览当前本地草稿步骤；不是批准、授权或运行。 | 部分实现 | NOT_RUN |
| 38 | `workflow-editor` · 编辑器 | `workflow-center/editor` | 支持固定本地草稿步骤编辑与排序；不能保存或执行工作流。 | 部分实现 | NOT_RUN |
| 39 | `workspace-clipboard` · 页面/中心 | `workspace` | 工作空间配置页面已接入；剪贴板功能未接入。 | 部分实现 | NOT_RUN |
| 40 | `workspace-clipboard-text` · 标签 | `clipboard` | 仅在用户明确点击后读取一次纯文本；不监听、不写入或记录正文。 | 部分实现 | NOT_RUN |
| 41 | `workspace-favorite-add` · 对话框 | `favorites/add` | 可添加当前会话常用入口；尚未持久化，不改变目标权限。 | 部分实现 | NOT_RUN |
| 42 | `workspace-favorites` · 标签 | `favorites/list` | 支持本次会话内添加、排序、移除和导航；关闭后不保留。 | 部分实现 | NOT_RUN |
| 43 | `workspace-launch-preview` · 对话框/预览 | `workspace` | 只在显式计划实验中生成隔离预览；不会启动目标。 | 部分实现 | NOT_RUN |

## 3. 模式、授权与实际能力

- **默认演示模式：** 不因进入页面自动开启实验采集、计划生成、文件搜索或任务写入。页面状态根据现有 Bridge/运行模式呈现；没有来源的数据不应被描述为“无记录”。
- **明确隔离实验：** `--dev-isolated-db` 搭配单一显式实验模式；计划、文件、设备、应用、窗口、私人资料和个人技能实验互斥。用户可用子集及限制已反映在上表及功能目录中。
  - 工作空间计划：仅生成隔离预览与计划事实，不启动目标。
  - 文件实验：固定合成目录搜索、重命名预览和安全取消；真实重命名未开放。
  - 设备实验：显式操作的本地只读指标、历史、自检及受控报告能力；候选异常不是确诊。
  - 应用/窗口实验：合成应用与固定窗口替身；不扫描真实桌面、不启动真实应用。
  - 私人资料/技能实验：隔离库和合成资料；技能调用只生成隔离配置，不运行技能/工作流。
- **明确禁用或未接入：** 自动化规则持久化/触发/运行；通用工作流持久化/审批/执行；真实文件重命名；真实应用启动；真实窗口激活；真实工作流运行；全局快捷键注册；剪贴板监听；通用技能执行；常用入口跨进程持久化。目录上的入口、草稿和状态说明不构成这些能力已接入。
- **设置：** 主题浅/深和标准/紧凑密度使用 V2 独立偏好服务，可跨进程恢复，不复用 V1 配置；快捷键编辑仍为草稿格式/冲突校验，不保存系统热键。偏好在不同实验模式间共享，但各业务实验数据相互隔离。

## 4. GUI-01 至 GUI-04 的跨模块一致性与风险

### 导航、返回与状态

- 43 项目录入口经现有功能目录和 App 路由表指向页面/分类；新入口复用现有 Shell `requestNavigate` 守卫，不新增第二套导航栈。快捷控制复用已有路由和 Ctrl+K 命令面板。
- GUI-04 运行/活动/洞察等没有数据服务的区域保留“未接入/不可读取”状态，不展示伪造的空记录或模拟成功。
- 工作空间草稿、未决计划、文件预览、技能 UNKNOWN 等保护由既有领域层/Bridge 维持；自动化与工作流草稿为本地临时状态，不能误称持久化。
- Core01/Core02、GUI-01 至 GUI-04 的程序回归均在本批复跑并通过（唯一既有 SKIP 见测试表）。全局跨页面焦点恢复和每个业务状态在真实窗口中的返回表现仍需现场验证。

### 主题、密度与公共样式

- `Palette.qml` 提供浅/深色语义颜色与间距令牌，包含页面/侧栏/卡片间距、侧栏项高度、顶部栏高度等标准/紧凑差异；设置页通过共享令牌应用主题与密度。
- GUI-03/04 程序测试覆盖设置持久化、偏好加载顺序，以及新页面在 900×650、1366×768 两个逻辑尺寸的可达/纵向滚动合同。
- 这不证明全部43项在四种主题/密度组合下视觉统一；本轮没有可见窗口截图、对比度现场测量或每页完整检查。硬件 DPI 100%、125%、150%均 NOT_RUN。设置功能目录描述仍可进一步明确“下次启动可恢复”，当前页面的值与保存状态测试通过。

### 尺寸、焦点、弹窗与关闭

- 900×650/1366×768 的证据来自程序化 QML 测试而非 Windows 可见窗口。已获准的前几批对工作空间、文件、技能、设置、新 GUI-04 页分别有特定程序尺寸测试；不覆盖每一条真实用户操作链。
- Tab、Shift+Tab、Enter、Space、Esc 的本轮物理键盘操作全部 NOT_RUN；离屏代码测试中有特定按钮键事件、预览/取消和局部焦点状态断言。
- 滚动条、长文本裁切、弹窗锚定、关闭后的进程退出/SQLite 释放只有选择性程序覆盖；目标设备工作区适配、真实鼠标/键盘、窗口关闭与资源回收现场检查均 NOT_RUN。
- 本批未启动应用，因此没有实际截图、显示器工作区/DPI记录或窗口状态观察。

## 5. EE01 测试与远端清单

### 远端清单完整性

- 从本分支直接读取完整 `approved_nodes.json`，UTF-8 解码与 JSON 解析成功。Blob：`23fb8a0f88e965213710b813ebf278b68bb6dd94`。本地原始文件 SHA-256 为 `1e37dc5f296fb0b84782902ebfaea66933626aa114ec37706283992dea858cfd`，与清单 `test_scopes.json` 内的 inventory pin 一致。
- `test_scopes.json` Blob `351208fdf9592a3dcb1a52da87b2f01d51548095`；13个范围、总计1,114个范围节点。按 GUI-04 报告记录为原1,101项加 GUI-04新增13项；本批没有修改清单或执行权限。
- 八个获准执行范围共112个节点；五个 `static_only` 范围共1,002个节点，只有静态核验，**均未运行测试**。
- 清单规定的4个禁用 V1 Tk 函数签名与7个参数化实例拒绝约束仍保持；EE01 精确节点集合、插件哈希、锁定 pytest 配置、环境与隔离临时目录检查通过。

### 实际执行结果

环境：隔离 Python 3.12.4 / pytest 7.4.4 / PySide6 6.8.3；安全插件启用，pytest 插件自动加载关闭；EE01 的子进程被设置为 offscreen/software。每一项先 `verify` 再 `run`，无任意 pytest 参数透传。所有退出码为0。

| 执行范围 | 精确节点 | 结果 | 执行耗时秒 | Run ID |
|---|---:|---|---:|---|
| `efficiency_smoke` | 15 | 15 PASS | 0.953 | `20261122T081201326320Z` |
| `skill_core01` | 20 | 19 PASS / 1 SKIP | 12.297 | `20261122T081203708199Z` |
| `skill_core02` | 21 | 21 PASS | 9.969 | `20261122T081217752704Z` |
| `skill_visible_fix01` | 6 | 6 PASS | 5.813 | `20261122T081229348518Z` |
| `gui_closure01` | 12 | 12 PASS | 2.610 | `20261122T081236759339Z` |
| `gui_closure02` | 15 | 15 PASS | 13.860 | `20261122T081240755138Z` |
| `gui_closure03` | 10 | 10 PASS | 2.125 | `20261122T081256492436Z` |
| `gui_closure04` | 13 | 13 PASS | 2.781 | `20261122T081300108503Z` |

合计112个执行节点：**111 PASS、1项既有 SKIP、0 FAIL、0 ERROR**。SKIP 为 `skill_core01` 中 Windows 当前账户无法创建测试符号链接的既有单项；相关拒绝与路径安全断言仍运行。各范围 collection、run 原始脱敏日志和 JSON 摘要随本报告提交，索引位于 `v2/verification/gui-closure05-evidence/GUI_CLOSURE05_EVIDENCE_INDEX.json`。全部45个本轮日志/摘要共119,379字节；按 Windows 绝对路径模式扫描命中0项。

### 仅静态核验范围

| 范围 | 节点数 | 结果 |
|---|---:|---|
| `v2_full` | 479 | STATIC_VERIFIED / NOT_RUN |
| `knowledge` | 62 | STATIC_VERIFIED / NOT_RUN |
| `app_security` | 104 | STATIC_VERIFIED / NOT_RUN |
| `v1_safe` | 277 | STATIC_VERIFIED / NOT_RUN |
| `v09_safe` | 80 | STATIC_VERIFIED / NOT_RUN |

这些范围未被本批解锁或执行。V1 全量业务回归与 V09 专项没有在本批实际运行。

### 附加检查

- `python -m compileall -q v2/app`：PASS，退出码0。
- `git diff --check`：BLOCKED/不可用：测试导出目录没有 `.git`。没有把替代空白检查称为 Git 检查。
- 运行源码哈希：EE01 对范围内 Python 源码与插件哈希验证通过；42个源码 Git Blob 与远端一致。
- 本批无源码/测试改动；没有新缺陷被程序证据确认，也没有为获得绿色结果改写断言或门禁。

## 6. MMLR 结论

- **Model：PARTIAL。** 已有隔离业务链与 Bridge 按运行模式提供真实来源；自动化、通用工作流、洞察、主动协调等数据服务仍未接入。入口不冒充能力。
- **Material：PARTIAL。** 微光公共 Palette、SectionCard、StatusNotice、Sidebar、TopBar 被复用；程序检查不证明所有页面的真实视觉统一。
- **Lighting：PARTIAL。** 未接入、隔离限制、草稿、只读、取消、未知/失败状态有对应程序交互合同；完整现场提示层级和对比度仍未验。
- **Rendering：NOT_RUN。** 没有获得本批新的桌面操作授权，因此未启动可见窗口、未做物理键鼠、无截图/显示器/DPI/关闭证据。offscreen 测试仅为程序证据。

## 7. 未完成事项与边界

- GUI-05 真实可见验收尚未开始：900×650、1366×768、实际显示器工作区；DPI 100/125/150%；四种主题/密度组合；全局导航和焦点恢复；物理 Tab/Shift+Tab/Enter/Space/Esc；真实弹窗、长文本、裁切、滚动、正常退出与资源释放均 NOT_RUN。
- GUI-01 至 GUI-04 已有的真实窗口证据仅作为历史背景，本轮没有复验；不把旧截图/人工反馈抵扣当前验收。
- 底层缺口继续保留：规则及运行服务、通用工作流存储/审批/执行、任务协调与洞察来源、主动协调/情境服务、系统热键保存、常用入口持久化、真实剪贴板现场验证、全局任务/权限记录视图。
- V03B：UNRESOLVED。FILE-CORE03：LOCKED。V1 冻结。不合并、不发布、不触发 Antigravity 正式总审计。
- 用户可在获得桌面授权后按前述模式分别启动隔离模式逐项验收；本报告不提供 PASS 结论或截图。

## 8. 本批提交与回退

本批仅在指定独立分支增加本报告、EE01 原始脱敏日志/摘要和证据索引，不修改产品源码/测试/安全清单。新增提交的父对象为 `a54abe5e8dd0ba65982bfcfeb64e93c59345a2f3`，因此回退锚点为父 Commit `a54abe5e8dd0ba65982bfcfeb64e93c59345a2f3` / Tree `68195a9dda8043fdeed51347f874c6628082a42c`。首个完整报告/证据提交为 Commit `95df9ab7949785e1af38e2fc06e97073cbec03dd` / Tree `9bac5f185d0b4ee942df12b32de847619b4f4404`；随后仅作本报告排版勘误。最终分支 HEAD 与 Tree 以交付时 GitHub 核验结果为准；本报告所在分支为 `v2-gui-closure05`。

