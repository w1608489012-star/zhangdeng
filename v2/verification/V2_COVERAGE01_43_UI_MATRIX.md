# V2-COVERAGE01｜43 项旧版 UI 对照矩阵

原始盘点基线：v2-file-history01-fix02 @ 2ba056cf0fb28acd9453232a53b20ef39d1e5487；DEVICE-CORE01 施工基线：v2-device-core01 @ c41344a1b1b07a9156c205ff720867fea93f96c3
旧矩阵 blob：7a6e9764d5b827d3d029e264d8379f910b034196；矩阵标注的 V1 产品源码 SHA：9b911466dc233193dcc819c020838a2a91021dfa。
此清单逐项沿用矩阵原顺序与稳定 ID。路由设计依据为第14轮研究原型；A/B/C/R 都仍待产品裁决。V1 文件/入口名来自原矩阵，没有从 UI 截图推断代码行为。

## MMLR、测试与 GUI 速读

每行都给出 MMLR 证据。下列代号仅压缩重复信息，不改变证据含义：

- U — V2 无对应功能：Model 无 V2 业务结构；Material 无 V2 页面；Lighting 无状态/交互证据；Rendering NOT_RUN。
- H — 首页：Model 为首页会话状态及集成测试；Material 为 QML HomePage；Lighting 有模式/摘要绑定与 ID 一致性测试，完整焦点链未证；Rendering 有 UAT02 真实窗口首页截图和有限导航，不代表四页全验。
- N — 导航/快捷命令：Model 为稳定 ID、版本复核及返回上下文自动测试；Material 为命令面板 QML；Lighting 有键盘动作与查询上下文测试；Rendering 曾实际打开 Ctrl+K、查询并选择工作空间，但完整焦点恢复仍 NOT_RUN。
- W — 工作空间：Model 为隔离 SQLite 列表/草稿/版本/保存/预览/取消/历史适配器测试；Material 为 WorkspaceCorePage/QML；Lighting 有未保存草稿保护、冲突、计划守卫和未知态测试；Rendering 在真实窗口完成工作空间选择、草稿保护、保存、启动前计划/取消的子集，键盘/精确尺寸及历史详情完整检查未全完成。
- F — 文件实验：Model 为真实 V1 适配器接入临时 SQLite/合成目录、授权和状态回读测试；Material 为 FilesPage/QML；Lighting 有授权边界、失败/未知/取消状态测试；Rendering UAT02 实测合成搜索、预览、取消和历史两类详情，独立文件事实检查通过，但指定尺寸和完整键盘链 NOT_RUN；真实文件写入未启用。
- D — 设备监测/设备档案首切片：Model 复用 V1 sampler、MonitorController、DeviceProfileService、LocalStore 并用隔离数据库；Material 为 DevicePage 和既有主题组件；Lighting 展示开始/暂停/恢复、来源/时间及不可用状态；Rendering 为真实 Windows 可见窗口截图，实际只在默认 1366×820 窗口完成，1366×768 与 900×650 未验证。
- FH — 文件历史：Model 为只读归属和矛盾事件 RED→GREEN；Material 为文件历史 QML 列表/详情；Lighting 有 UNKNOWN/INCONSISTENT 保守状态及脱敏测试；Rendering 只完成可见历史部分操作，修改搜索条件后的残留检查仍 NOT_RUN。
- S — 设置分支（未并入本基线）：Model 为偏好存储/模式隔离测试；Material 为主题/密度令牌与设置 QML；Lighting 有恢复默认确认、保存失败与状态提示测试；Rendering 在独立设置分支上有真实跨进程/跨模式切换证据，截图导出 BLOCKED，尺寸/完整键盘链 NOT_RUN。
- C — 工作空间协作安全守卫：Model 有跨模块安全守卫/同步测试；Material 未交付独立协调页面；Lighting 测试覆盖错误工作空间不得接管计划；Rendering NOT_RUN。

全量自动化历史证据以 2ba056cf0fb28acd9453232a53b20ef39d1e5487 下 FIX02 报告为准：当时 V2 209 项，208 PASS、1 Windows 符号链接策略 SKIP。DEVICE-CORE01 本轮 V2 全量为 222 PASS、1 SKIP，设备定向 10 PASS；该结果仍只覆盖已施工域，不覆盖所有 43 项。程序性测试不得抵扣真实可见 GUI 项。

| # | 旧 UI 名称（稳定 ID；类型） | 场景 / 设计依据 | V1 对应位置（旧矩阵原文） | V2 分支 / 提交 / 实际映射 | 状态 | MMLR 证据（模型 / 材质 / 灯光 / 渲染） | 测试 / GUI 状态 | 依赖、风险与建议优先级 |
|---:|---|---|---|---|---|---|---|---|
| 1 | 自动化规则编辑器（automation-rule-editor；编辑器） | 规则草稿、启停；继承 V1 基线，路线待裁决 | automation_rules_gui.py | 无对应 V2 editor；仅 FIX02 基线 2ba056cf0fb28acd9453232a53b20ef39d1e5487 的占位导航 | 未施工 | U | V2 测试无此功能；V2 GUI NOT_RUN | 依赖规则 schema、草稿/保存/启停授权；高风险。P2 |
| 2 | 自动化规则中心（automation-rules；页面） | 规则查看/管理；继承 V1 基线，路线待裁决 | automation_rules_gui.py | 无 V2 规则中心（基线 2ba056cf0fb28acd9453232a53b20ef39d1e5487） | 未施工 | U | NOT_RUN | 不得把任务计划预览当规则中心；规则运行需批准与审计。P2 |
| 3 | 自动化活动记录标签页（automation-rules-activity；标签） | 规则活动只读记录；继承 V1 基线 | automation_rules_gui.py Notebook | 无 V2 对应 tab（基线 2ba056cf0fb28acd9453232a53b20ef39d1e5487） | 未施工 | U | NOT_RUN | 先有规则事件模型和保留期；禁止造样例成功状态。P2 |
| 4 | 自动化运行记录标签页（automation-rules-runs；标签） | 规则运行状态；继承 V1 基线 | automation_rules_gui.py Notebook | 无 V2 对应 tab（基线 2ba056cf0fb28acd9453232a53b20ef39d1e5487） | 未施工 | U | NOT_RUN | 需先定义运行/取消/部分完成/未知一致性。P2 |
| 5 | 自动化工作空间计划（automation-workspace-plan；对话框/预览） | 查看规则触发的工作空间计划；继承 V1 基线 | automation_rules_gui.py | CORE03 workspace launch plan 是另一条用户主动计划链，不是规则自动计划；无等价 V2 功能 | 未施工 | U | CORE03 测试不能代替此项；对应 GUI NOT_RUN | 需规则条件、审批/授权边界；防止规则绕过人工确认。P2 |
| 6 | 任务协调（coordination；页面） | 多任务协作状态；继承 V1 基线 | coordination_gui.py | v2-integration-fix01 @ 61fb3ac62e60a92e43bed8d870907274834dc052，v2/app/domain/workspace_coordination.py 仅提供统一安全守卫，不是协调中心 | 部分实现 | C | 跨模块守卫有程序性回归；协调页面和真实 GUI NOT_RUN | 依赖统一 task/event/audit 视图；避免把守卫误当任务协调产品。P2 |
| 7 | 设备档案中心（device-profile；页面） | 设备信息/档案；继承 V1 基线 | app.py → device_profile；sampler.py、monitor.py、storage.py | v2-device-core01 @ c41344a1b1b07a9156c205ff720867fea93f96c3 任务基线；device_monitor.py、device_monitor_bridge.py、DevicePage.qml（本轮源码提交 SHA 见交付消息） | 部分实现（设备监测与自动档案首切片） | D | 10 项定向测试通过；真实窗口完成开始/暂停/恢复、7 条只读样本、6 项自动来源事实及主页状态联动；指定两种窗口尺寸 BLOCKED；CPU 频率保留为不可用。 | 依赖本机只读 API；健康记录、趋势与健康确认仍未施工，不得从采样推断诊断。P1 |
| 8 | 历史趋势分析（device-trends；页面） | 健康/设备历史趋势；继承 V1 基线 | app.py → device_trends | 无趋势数据模型或图表（基线 2ba056cf0fb28acd9453232a53b20ef39d1e5487） | 未施工 | U | NOT_RUN | 依赖可信采样、时间戳、缺测/异常处理；不合成真实趋势。P1 |
| 9 | 本地诊断（diagnostics；页面） | 本地只读诊断与结果；继承 V1 基线 | diagnostics_gui.py | 无诊断 adapter/UI（基线 2ba056cf0fb28acd9453232a53b20ef39d1e5487） | 未施工 | U | NOT_RUN | 需诊断范围/副作用分级和取消；高风险采集项应另审批。P2 |
| 10 | 文件重命名预览（file-rename-preview；对话框/预览） | 查看合成目标名和预检；继承 V1 授权边界，视觉路线待裁决 | file_gui.py | v2-file-core02-rename-preview @ bcce4efd345c6da5f2679bf88eb43d7f9ee188bb；v2/app/domain/file_rename_preview.py + FilesPage.qml；仅 FILE-LAB 生成/取消真实 V1 预览，无执行入口 | 部分实现 | F | 预览/取消域测试通过；真实窗口合成预览与取消 PASS；真实写入不允许；V03B 仍 UNRESOLVED | 依赖合成目录授权、文件身份、冲突检查和取消核验；不能开放实际重命名。P1 |
| 11 | 文件任务详情（file-task-details；对话框/详情） | 只读核对搜索/预览/取消记录；继承审计边界 | file_gui.py | v2-file-history01-fix02 @ 2ba056cf0fb28acd9453232a53b20ef39d1e5487；v2/app/domain/file_task_history.py、file_task_history_bridge.py、FilesPage.qml | 已实现且验证（隔离只读核验范围） | FH | 30/30 历史域、QML 1/1；真实可见窗口选中搜索和取消预览详情；修改搜索条件残留检查 NOT_RUN | 依赖任务/计划/事件/审计一致性；UNKNOWN 必须保留。完整详情 UAT 仍未完成。P1 |
| 12 | 文件工具（files；页面） | 合成目录只读搜索、筛选和安全状态；继承 V1 授权边界 | file_gui.py | v2-file-core01-readonly-search @ b64d2d18c02a56e92a2454fc60a959880f6ea67c；源码恢复提交 87b467708e1c9ee1d507fd1ad66fc0b68173258a；FilesPage.qml | 部分实现（仅显式合成 FILE-LAB） | F | 16 域 PASS、1 符号链接 SKIP，QML 10/10；真实窗口搜索/筛选有范围 PASS；38 个合成文件前后名称/长度/hash/mtime 差异为 0；真实用户目录未测/未接入 | 搜索依赖 V1 临时授权和目录身份；任何真实目录/写入均需单独授权。P1 |
| 13 | 健康问题确认弹窗（health-question-confirmation；对话框） | 用户确认健康问题/后续动作；继承安全确认模式 | app.py → health_records | 无 V2 health bridge/对话框（基线 2ba056cf0fb28acd9453232a53b20ef39d1e5487） | 未施工 | U | NOT_RUN | 依赖具体问题状态、确认幂等与副作用说明；健康确认不能从打开弹窗推断完成。P1 |
| 14 | 故障与健康记录（health-records；页面） | 只读查看与确认健康/故障记录；继承 V1 基线 | app.py → health_records | 无 V2 health records 模块（基线 2ba056cf0fb28acd9453232a53b20ef39d1e5487） | 未施工 | U | NOT_RUN | 依赖设备观测源、记录来源与确认链；高频基础能力。P1 |
| 15 | 主工作台（home；页面） | 概览、继续上次工作；继承 V1 基线，R 仍待裁决 | app.py / 内嵌首页 | v2-ui-shell01 @ a8e5660edb315783170c17a90dc941b3c0ed1bab；v2-product-integration01-fix01 @ e369297096d7e848a0e0e925e22d415b912a6117；DEVICE-CORE01 增量：HomePage.qml、shell_bridge.py | 部分实现 | H / D | 模式/摘要/完整 ID 关联自动测试保留；本轮真实窗口首页显示暂停状态、最近采样时间与指标并可进入设备页；首页全摘要、完整焦点链及指定窗口尺寸仍 NOT_RUN/BLOCKED | 依赖各模块可信状态摘要与安全的恢复入口；首页不应因占位入口暗示全功能。P1 |
| 16 | 本地洞察（insights；页面） | 基于本地状态给出可解释只读洞察；继承 V1 基线 | insights_gui.py | 无 V2 insight model/UI（基线 2ba056cf0fb28acd9453232a53b20ef39d1e5487） | 未施工 | U | NOT_RUN | 应先确定来源、陈旧、隐私和解释规则；不自动行动。P2 |
| 17 | 功能导航（navigation；页面） | 找到模块/入口；继承 V1 入口组织，V2 路线待裁决 | navigation_gui.py | v2-ui-shell01 @ a8e5660edb315783170c17a90dc941b3c0ed1bab；仅 Home/Workspace/Files/Settings 路由和占位入口 | 部分实现 | N | 路由状态有离屏 QML 测试；UAT02 部分可见导航通过；完整页面集/焦点与窄窗 NOT_RUN | 与 Ctrl+K、首页常用入口有重复导航风险；需统一稳定 ID 和来源返回。P1 |
| 18 | 私人资料库（personal-knowledge；页面） | 用户资料浏览/管理；继承 V1 基线 | personal_knowledge_gui.py | 无 V2 数据模型/UI（基线 2ba056cf0fb28acd9453232a53b20ef39d1e5487） | 未施工 | U | NOT_RUN | 真实个人资料被禁止接入；需本地隐私、数据最小化和迁移决策。P2 |
| 19 | 资料索引标签页（personal-knowledge-index；标签） | 索引与检索；继承 V1 基线 | personal_knowledge_gui.py Notebook | 无 V2 索引 tab（基线 2ba056cf0fb28acd9453232a53b20ef39d1e5487） | 未施工 | U | NOT_RUN | 依赖资料目录、索引更新/重建、清理和隐私期；不能与技能模板混同。P2 |
| 20 | 个人技能模板编辑器（personal-skill-editor；编辑器） | 编辑用户创建的技能模板；继承 V1 基线 | personal_skill_templates_gui.py | 无 V2 技能模板 model/editor（基线 2ba056cf0fb28acd9453232a53b20ef39d1e5487） | 未施工 | U | NOT_RUN | 依赖模板 schema、验证、版本和保存保护；不接入真实个人模板。P2 |
| 21 | 个人技能调用预览（personal-skill-invocation-preview；对话框/预览） | 调用前目标/参数/授权核对；继承 V1 安全门 | personal_skill_templates_gui.py | 无 V2 skill invocation preview；CORE03 只预览 workspace，不等价 | 未施工 | U | NOT_RUN | 依赖技能目录、参数校验、授权和真实执行禁区；高风险。P1（安全门先行） |
| 22 | 个人技能模板（personal-skills；页面） | 浏览、选择模板；继承 V1 基线 | personal_skill_templates_gui.py | 无 V2 模板列表/服务（基线 2ba056cf0fb28acd9453232a53b20ef39d1e5487） | 未施工 | U | NOT_RUN | 必须先有模板数据边界和执行授权，不可把 QuickCommand 列表冒充技能模板。P2 |
| 23 | 主动协调（proactive-coordination；页面） | 事件触发的建议或协调；继承 V1 只读/allowlist 约束 | proactive_coordination_gui.py | 无 V2 proactive event/model/UI（基线 2ba056cf0fb28acd9453232a53b20ef39d1e5487） | 未施工 | U | NOT_RUN | V1 SB-006B 是事件 allowlist 建议，不执行技能；不得增加自动触发副作用。P2 |
| 24 | 快捷命令（quick-commands；页面） | 搜索常用命令，选择目标；继承 V1 命令目录/权限复核 | quick_commands_gui.py | v2-core02-command-nav @ 6407e735b6af2d943ab98747d90084349a29046d；command_navigation.py + command_nav_bridge.py 目前仅安全导航至 workspace | 部分实现 | N | 22 项定向测试与命令回归；实际 Ctrl+K 搜索、选择、返回的部分窗口路径有证据；来源焦点恢复完整链 NOT_RUN | 匹配命令不等于可执行；其他技能/应用命令点击仍未接执行。P1 |
| 25 | 快速控制（quick-control；页面/面板） | 固定快捷入口与状态操作；继承 V1 六项入口约束 | quick_control_gui.py | 无 V2 quick control panel（基线 2ba056cf0fb28acd9453232a53b20ef39d1e5487） | 未施工 | U | NOT_RUN | 需验证与侧栏/Ctrl+K 是否重复；不能新增虚假监测开关。P2 |
| 26 | 运行窗口与快速切换（running-windows；页面） | 在真实运行窗口间切换；继承 V1 窗口生命周期复用/取消 | window_gui.py | 无 V2 WindowService/窗口切换 UI（基线 2ba056cf0fb28acd9453232a53b20ef39d1e5487） | 未施工 | U | NOT_RUN | 需 Win32 身份、窗口变化、取消和权限行为验证；不可由 workspace list 代替。P1 |
| 27 | 运行窗口／工作空间标签页（running-windows-workspaces；标签） | 运行窗口中按工作空间切换 | window_gui.py Notebook | 无 V2 对应 tab；WorkspaceCorePage 是配置列表，不是运行窗口页 | 未施工 | U | NOT_RUN | 依赖窗口与稳定 workspace ID 关联和并发保护。P1 |
| 28 | 情境卡编辑器（scenario-editor；编辑器） | 编辑本地情境条件卡；继承 V1 allowlist | scenarios_gui.py | 无 V2 scenario schema/editor（基线 2ba056cf0fb28acd9453232a53b20ef39d1e5487） | 未施工 | U | NOT_RUN | 需条件范围白名单、验证、草稿与审计；不支持任意代码/路径表达式。P2 |
| 29 | 情境建议（scenarios；页面） | 展示情境建议并由用户决定下一步；继承 V1 非执行约束 | scenarios_gui.py | 无 V2 scenarios model/UI（基线 2ba056cf0fb28acd9453232a53b20ef39d1e5487） | 未施工 | U | NOT_RUN | 建议必须与批准/执行分离；V1 stale data 应显示 unknown。P2 |
| 30 | 设置与状态（settings；页面） | 外观与功能状态；V1 偏好/状态分类继承，视觉路线待裁决 | settings_gui.py + ui_preferences.py | 仅独立 v2-settings-ui01 @ fd1aaf6472a1329288ad783c9f0da9fdd5ce149b 与 v2-settings-pref01 @ 09d07edc5750babc847a0b0cf7523176f565efbe；不在 2ba 基线 | 部分实现（独立分支） | S | 偏好存储与 UI 自动回归通过；独立分支真实 Windows 窗口跨进程/模式验证通过；截图 BLOCKED、精确尺寸和完整焦点链 NOT_RUN | 依赖偏好服务路径/白名单；目前主题/密度/默认值做成了，V1 全设置分类和其它候选未全部迁移。P1 |
| 31 | 快捷键编辑弹窗（settings-shortcut-editor；对话框/编辑器） | 配置快捷键；继承系统冲突/保存边界 | settings_gui.py | 无 V2 shortcut editor（基线和 settings-pref01 均无相应模块） | 未施工 | U | NOT_RUN | 全局热键还属可行性候选；优先保留局部 Ctrl+K，勿未经裁决新增全局注册。P2 |
| 32 | 技能、应用与任务（skills-apps-tasks；页面/中心） | 统一登记/查看技能、应用、任务 | app.py / 现有中心路由 | 无通用 skills/apps/tasks 中心；workspace/file 历史是不同场景的局部视图 | 未施工 | U | NOT_RUN | 依赖统一 identity / authorization / task lifecycle；不可把局部历史拼成通用中心。P1 |
| 33 | 应用登记标签页（skills-apps-tasks-apps；标签） | 登记与验证应用 | skills/apps/tasks 中心 Notebook | 无 V2 应用登记/service | 未施工 | U | NOT_RUN | 注册、启动授权、路径读取边界均需单独设计；真实启动未授权。P1 |
| 34 | 技能标签页（skills-apps-tasks-skills；标签） | 技能目录与状态 | skills/apps/tasks 中心 Notebook | 无 V2 技能目录管理 | 未施工 | U | NOT_RUN | 与 QuickCommand 只读导航分开；运行需权限链。P2 |
| 35 | 任务与权限记录标签页（skills-apps-tasks-tasks；标签） | 通用任务与权限审计 | skills/apps/tasks 中心 Notebook | V2 只有 workspace history（CORE04）和 file history（FILE-HISTORY01）分场景只读子集；无统一中心 | 部分实现 | FH / W | workspace/file 针对性测试通过；统一中心与全局权限详情 GUI NOT_RUN | 依赖统一事件/审计范围、脱敏、留存政策；不能把局部来源显示为所有任务。P1 |
| 36 | 工作流中心（workflow；页面） | 工作流编辑、预览、审批、运行 | workflow_gui.py | 无 V2 workflow engine/model/UI（基线 2ba056cf0fb28acd9453232a53b20ef39d1e5487） | 未施工 | U | NOT_RUN | 依赖 DAG/步骤状态、幂等、权限和恢复合同；P2 |
| 37 | 工作流审批预览（workflow-approval-preview；对话框/预览） | 审批前检查工作流差异 | workflow_gui.py | CORE03 workspace launch preview 不是 workflow approval；无等价 V2 功能 | 未施工 | U | NOT_RUN | 依赖 workflow 版本、权限和审核来源；高风险，先完善安全合同。P1 |
| 38 | 工作流编辑器（workflow-editor；编辑器） | 编辑流程步骤和顺序 | workflow_gui.py | 无 V2 workflow editor | 未施工 | U | NOT_RUN | 依赖 schema/version/草稿保护；与 workspace 目标排序不同。P2 |
| 39 | 工作空间与剪贴板（workspace-clipboard；页面/中心） | 工作空间配置与剪贴板工具 | automation_gui.py | 工作空间 CORE01 已实现；剪贴板子域没有 V2 bridge/service | 部分实现 | W | Workspace 模型/QML/安全状态测试存在；真实窗口保存/预览有子集；剪贴板功能 NOT_RUN | 页面边界需拆分，剪贴板读取/清除需要单独隐私决策。P1 工作空间，P2 剪贴板 |
| 40 | 剪贴板文本标签页（workspace-clipboard-text；标签） | 读取/管理文本剪贴板内容 | automation_gui.py Notebook | 无 V2 clipboard service/UI（基线 2ba056cf0fb28acd9453232a53b20ef39d1e5487） | 未施工 | U | NOT_RUN | 系统剪贴板含敏感资料；必须规定读取触发、清除、暂存和日志约束。P2 |
| 41 | 添加常用入口（workspace-favorite-add；对话框） | 将已有入口加入个人常用列表 | automation_gui.py | 无 V2 favorite store/add dialog | 未施工 | U | NOT_RUN | 先裁决个性化入口是否进入当前版本；不得造成授权变化。P3 |
| 42 | 常用入口标签页（workspace-favorites；标签） | 查看/排序常用入口 | automation_gui.py Notebook | 无 V2 favorites model/tab | 未施工 | U | NOT_RUN | 与 Home 快捷入口/Ctrl+K 重复；依赖用户偏好持久化裁决。P3 |
| 43 | 工作空间启动预览（workspace-launch-preview；对话框/预览） | 查看已保存工作空间的逐项预检并取消未执行计划 | automation_gui.py | v2-core03-plan-preview @ b37292e078c00be296c034ba7b0bac38c7a8b252；plan_preview.py + WorkspaceCorePage/bridge；用 V1 WorkspaceService.prepare_launch/cancel | 部分实现（隔离计划实验） | W | 自动测试覆盖真实隔离任务/计划/取消审计；UAT02 可见预览与取消子集 PASS；真实程序启动/授权未执行、任务详情复核不完整 | 依赖保存版本、V1 预检与取消核验、CORE04 历史；严格区分“预览”与“授权执行”。P1 |

## 直接可读的来源

- 43 项原矩阵：GitHub path docs/evidence/zd-ui-unify03-all-pages/COVERAGE-MATRIX.md，blob 7a6e9764d5b827d3d029e264d8379f910b034196。
- V2 核心源码版本：2ba056cf0fb28acd9453232a53b20ef39d1e5487 下的 v2/app/domain/、v2/app/qml/pages/、v2/app/tests/。
- UAT 可见证据：v2-win11-visible-uat02 @ 0c2ba2dc784bc69ab55f6d09e91690a59f045d97 的 v2/verification/V2_WIN11_VISIBLE_UAT02_REPORT.md（blob 7772b3bba12f94aa4b9744f3168b0d5ccc9bd9b9）。
- 设置信息只读参考：v2-settings-pref01 @ 09d07edc5750babc847a0b0cf7523176f565efbe 的 v2/construction/SETTINGS_PREF01_REPORT.md（blob 9125c7f7c56c03d4062c4141798f4f928ad49cdd）。
- MMLR 分层定义：v2-construction-mmlr-standard01 @ 6c77e96a104cd29ed2f2178cbd5e1c947adfde02，v2/construction/V2_MMLR_CONSTRUCTION_STANDARD.md（blob e4367b216ea7667cfedf1a53b1fe693333b93967）。

本表是覆盖审计，不是批准的最终导航/布局，不新增页面要求，也不宣布 V2 完成。
