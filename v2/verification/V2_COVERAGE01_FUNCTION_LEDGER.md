# V2-COVERAGE01｜跨模块功能与安全链总台账
DEVICE-CORE04 更新：增加 V1 只读自检接入、异步取消、脱敏诊断包与有界设备健康报告预览/离线 HTML；前置历史读取关闭和健康笔记精确提交复核均在隔离测试中回归。真实窗口未获授权操作，保持 BLOCKED/NOT_RUN，不抵扣既有 UAT 未完成项。

原始盘点基线：v2-file-history01-fix02 @ 2ba056cf0fb28acd9453232a53b20ef39d1e5487；DEVICE-CORE01 施工基线：v2-device-core01 @ c41344a1b1b07a9156c205ff720867fea93f96c3
参考分支均独立盘点，未合并。源分支 HEAD 与文档 blob SHA 集中列于 V2_COVERAGE01_REPORT.md；本表出现的源文件路径均可在指定 commit 固定读取。

MMLR 代号承接 43 项矩阵：W=隔离工作空间链；N=快捷导航；F=合成文件实验；FH=文件历史；H=首页；D=设备监测/档案首切片；D2/D3=设备趋势与健康记录闭环；D4=本地自检与设备健康报告；S=独立设置分支；C=跨模块安全守卫；U=无对应 V2 实现。MMLR 每层意义与证据详见矩阵首节。程序性 PASS 不转换为可见 GUI PASS。

| 功能链 | 场景与设计状态 | V1 对应服务/位置 | V2 分支/提交与当前真实范围 | 状态 | MMLR 四层证据 | 测试与 GUI | 依赖、风险、优先级 |
|---|---|---|---|---|---|---|---|
| 应用外壳、首页、运行模式诚实展示 | 继承 V1 导航基线；A/B/C/R 视觉裁决未批准 | app.py、navigation_gui.py、docs/SB-005E-NAVIGATION.md | v2-ui-shell01 @ a8e5660edb315783170c17a90dc941b3c0ed1bab；v2-product-integration01 @ 786460fce1499fa642cadd6c1f8d17b8a7e50bc7；Fix01 @ e369297096d7e848a0e0e925e22d415b912a6117 | 部分实现 | H：Model=会话状态/测试；Material=HomePage/公共组件；Lighting=状态真实性/ID 测试但焦点未全验；Rendering=真实窗口首页/模式部分通过，尺寸项 NOT_RUN | 产品集成测试覆盖模式和摘要；UAT02 Home 截图/导航有部分真实证据；完整 43 入口与两个指定尺寸 NOT_RUN | 依赖各域安全摘要；占位链接可能造成能力错觉。P1 |
| 工作空间列表、编辑、保存、回读、版本冲突/草稿保护 | V1 已批准工作空间功能；要求保存与授权执行分开 | WorkspaceService、TaskService、LocalStore；WorkspaceCorePage 对应 V1 WorkspaceService | v2-workspace-core01 @ f5816ecf6b2529367888de64b94e49672754e3c8；后续命令导航版本修复 v2-core02-command-nav @ 6407e735b6af2d943ab98747d90084349a29046d | 已实现且验证（隔离 SQLite 配置范围） | W：Model=真实 V1 服务适配与事务/版本合同；Material=双栏 QML；Lighting=草稿/冲突/守卫自动测试；Rendering=真实窗口编辑保存子集 PASS，精确尺寸/全键盘 NOT_RUN | CORE01 及后续 V2 全量回归通过；UAT02 真实窗口选择、草稿拦截、保存回读；仅合成隔离空间 | 依赖稳定完整 ID 和写锁版本校验；不连接正式用户数据库。P1 |
| Ctrl+K 快捷命令与工作空间导航 | 保留 V1 命令目录/安全复核；跨入口一致性 | QuickCommandService、quick_commands_gui.py；docs/SB-005E-NAVIGATION.md | v2-core02-command-nav @ 6407e735b6af2d943ab98747d90084349a29046d；v2/app/domain/command_navigation.py、command_nav_bridge.py | 部分实现（只实现安全配置导航，不执行命令） | N：Model=稳定 ID/版本复核；Material=命令面板 QML；Lighting=查询上下文/返回状态测试；Rendering=真实 Ctrl+K 部分操作，焦点恢复 NOT_RUN | 22 项定向测试；V1 快捷命令回归 19/19；UAT02 实际搜索/选择/返回存在部分记录，键盘链不完整 | 依赖 WorkspaceEditor 与同一快照；其他命令/应用/技能无法启动。P1 |
| 工作空间启动前计划、逐项预检、取消 | V1 预览/取消服务真实适配；第15轮安全保留项 | WorkspaceService.prepare_launch()/cancel()、TaskService、LocalStore | v2-core03-plan-preview @ b37292e078c00be296c034ba7b0bac38c7a8b252；并由 integration/product 分支补状态关联 | 已实现且验证（隔离预览/取消范围） | W：Model=真实 V1 任务/计划/取消审计；Material=现有工作空间预览 UI；Lighting=ready/blocked/unknown/取消结果；Rendering=真实窗口计划/取消子集 PASS；真实 launch 未运行 | 自动测试真实临时 SQLite 任务副作用和审计核验；UAT02 预览/取消窗口子集 PASS | 非只读查询：预览/取消会写临时库。实际授权、程序启动均未开放。P1 |
| 工作空间任务历史与详情 | 只读审计和任务事实一致性 | LocalStore workspace_runs/task_events/permission_audit | v2-core04-task-history @ ff3c02aaa9d2bcbd4e6f6e42f0d0d398e5d60ec8；v2/app/domain/workspace_history.py、workspace_history_bridge.py | 已实现待验（只读业务适配已验证，完整可见详情未验） | W：Model=只读多表/权限审计合同；Material=WorkspaceCorePage 历史列表/详情；Lighting=待授权/受限/未尝试/未知/不一致状态；Rendering=列表自动出现有真实窗口记录，详情与跨空间全面复核不足 | CORE04 19 定向测试和 FIX01 permission 回归；UAT02 未完整打开详情核对 | 依赖 task-run-event-audit 交叉核验；历史详情残留/跨空间检查未全做。P1 |
| FILE-LAB 只读搜索 | 仅显式合成目录，不访问用户目录；继承 V1 授权模型 | prepare_file_search()、execute_file_search_and_audit()、TaskService、LocalStore | v2-file-core01-readonly-search @ b64d2d18c02a56e92a2454fc60a959880f6ea67c；适配器恢复提交 87b467708e1c9ee1d507fd1ad66fc0b68173258a；FilesPage | 已实现且验证（合成目录只读范围） | F：Model=V1 授权复核/任务事件；Material=搜索/结果/历史页；Lighting=受限、取消、异常/截断提示；Rendering=真实窗口搜索与结果显示 PASS，指定尺寸/焦点 NOT_RUN | FILE-CORE01/FIX01 全量证据、V2全量；UAT02 可见搜索 PASS；38 个合成文件事实前后无变化 | 任务写入临时 SQLite；不代表能安全扫描真实用户目录。P1 |
| 安全重命名预览和计划取消 | 只允许合成目标名预览；真实重命名仍禁用 | prepare_file_rename()、cancel_file_plan()、TaskService、LocalStore | v2-file-core02-rename-preview @ bcce4efd345c6da5f2679bf88eb43d7f9ee188bb；FileRenamePreviewAdapter、FilesPage | 已实现且验证（预览/取消核验，不包括执行） | F：Model=V1 预览/取消/audit 测试；Material=规则/选择/预览 UI；Lighting=冲突/UNKNOWN/状态交接保护；Rendering=真实窗口合成预览及取消 PASS，真实写入不存在 | FILE-CORE02-FIX01 与 FILE-HISTORY01-FIX02 回归通过；可见预览/取消子集通过 | V03B 八项 Windows 原生执行失败 UNRESOLVED；不开真实重命名，不可将预览通过视为执行通过。P1（执行仍阻塞） |
| 文件任务历史只读列表/详情/矛盾事件核验 | 不创建新任务、不改事实；隐藏路径、完整 ID、审计正文 | V1 LocalStore task/event/audit；V1 文件服务仅提供任务事实 | v2-file-history01-fix02 @ 2ba056cf0fb28acd9453232a53b20ef39d1e5487；file_task_history.py、file_task_history_bridge.py、FilesPage.qml | 已实现且验证（隔离只读核验范围） | FH：Model=有效归属、有界查询、事件序列状态机 RED/GREEN；Material=详情与列表；Lighting=矛盾降级 insufficient/inconsistent；Rendering=可见查看搜索与取消历史子集，改筛选后详情清空 NOT_RUN | 30/30 领域；QML 1/1；V2 209 项 208 PASS/1 SKIP；文件历史操作前后连接只读观察有限 PASS | 需要持续保持查询有界和归属/权限核验；旧查询扫描成本限制仍报告为风险。P1 |
| 权限、授权确认与安全执行门 | V1 授权事实继续由 V1 服务产生；仅显示和复核 | PermissionService/各 V1 prepare/approve/execute 接口；SB-005E-NAVIGATION.md | V2 workspace/file 域安全复核；APP-CORE01 通过 V1 TaskService 明确登记/目标授权/撤权，不提供通用批准/执行中心 | 部分实现 | W/F/APP：Model=隔离域内身份、授权事实及显式副作用；Material=各域分别提示；Lighting=查看≠授权、矛盾/未知阻断；Rendering=无本轮真实 GUI | V1 相关回归通过；V2 只在临时 SQLite；应用授权 GUI NOT_RUN | 仍是跨域风险最高的安全底座；不能把 QuickCommand enabled、登记 grant 或计划预览当真实执行资格。P0 安全前置 |
| 通用任务/权限审计中心 | 普通历史与安全审计的范围需治理 | skills-apps-tasks center、permission_audit、task events | V2 有 workspace/file 独立历史及 APP-CORE01 当前合成目标有限应用授权历史；无统一中心 | 部分实现 | FH/W/APP：局部 Model 与脱敏；Material 无统一历史页；Lighting 各域标注核验范围；通用 Render NOT_RUN | 域内测试通过；本批应用仅登记/重新授权/目标启停审计；统一视图未施工/未验 | 先定义范围、保留期、关联和隐私；不能汇总为“全部任务历史”。P1 |
| 设备监测与设备档案、档案刷新新鲜度 | V1 已批准本机只读观测与档案来源 | sampler.py、monitor.py、device_profile.py、storage.py | v2-device-core01 基线；v2-device-core02 @ e82a128a805131e39d22a5ad0f3f9f92af2bdd62 修复单次快照新鲜度 | 部分实现 | D1：隔离 LocalStore、V1 monitor/profile；Material=设备页与首页摘要；Lighting=本次成功/变化/未变化/历史未核验/不可用；Rendering=此前 900×650 首页和设备页可见子集；本轮没有重新操作 GUI | freshness RED→GREEN；本批 V2 254 PASS/1 SKIP；相关 V1 子集 144 PASS/1 SKIP；历史窗口样本及频率不可用情况仍只作先前证据 | 全链可见验收、1366×768、设备页当前视觉、完整焦点和关闭仍待补；健康闭环见下一项。P1 |
| 设备历史趋势 | CPU、内存、有效频率和供电随时间变化；继承 V1 趋势分析 | src/super_brain/trends.py、LocalStore samples/events | v2-device-core02 @ e82a128a805131e39d22a5ad0f3f9f92af2bdd62；DEVICE-CORE03 修正真实时间定位、空档/缺失断线及下采样断点 | 已实现待验 | D2/D3：V1 TrendAnalyzer 为统计源；UTC 时间轴、无效值/重复时间/真实空档断开；缺失跨下采样保留，显示≤1,000点；Material 使用共享趋势图；Lighting 标识缺失和采样中断；Rendering 离屏 QML 定位测试，真实窗口 BLOCKED | V2 全量 254 PASS/1 SKIP；本批历史/档案相关定向测试见报告；相关 V1 子集 144 PASS/1 SKIP；V09 50 PASS/30 SKIP。12,000 合成记录本次单次查询约 256.51 ms；该 CPU/RSS 读数覆盖整个数据生成和查询过程，不是渲染基准 | 实时图表、跨长时间范围、响应及长期增长仍未在真实窗口测量。P1 |
| 设备健康记录与问题确认闭环 | 人工持续记录观察/处理动作/结果/问题；确认单条问题；单独标记记录已解决 | LocalStore health_cases、health_notes、case_occurrences、add_health_note、resolve_health_note、resolve_health_case | v2-device-core02 @ e82a128a805131e39d22a5ad0f3f9f92af2bdd62；DEVICE-CORE03：V1 LocalStore 适配、DeviceMonitorSession 受控写入、DeviceHistoryBridge opaque token、DeviceHealthPanel | 已实现待验（隔离业务与程序检查完成；真窗口未验） | D3：精确绑定/复核对象、回读提交事实、父记录状态与问题确认分开；Material：延用微光记录列表/详情/继续记录与对话框；Lighting：取消不写、人工动作只记载、确认不等于修复、解决不替问题确认；Rendering：离屏 QML + 隔离 SQLite 测试通过，真实可见 GUI BLOCKED | V2 全量 254 PASS/1 SKIP；相关 V1 子集 144 PASS/1 SKIP；V09 50 PASS/30 SKIP。先前完整 V1 776 PASS/15 SKIP/13 FAIL 未在本批重跑；详见报告。真实窗口任务链 NOT_RUN | 仅 --dev-isolated-db --dev-device-lab；无自动诊断、硬件修复、外部启动或导出。需授权后的窗口验收。P1 |
| 应用登记与目标授权（实际启动未实现） | 隔离合成目标身份核验、登记副作用预览/确认、停用撤权及重新启用 | V1 ApplicationRegistry、TaskService、PermissionService、SkillRegistry、LocalStore；`v2/construction/APP_CORE01_TASK_20261119.md` | v2-app-core01 @ `d16c28f9b5a47c2b6fe8c1bfa71a83f78ec8d490`：`application_catalog.py`、Bridge 与 AppsPage；本批新增 `application_launch_preview.py`、对应 Bridge；复用 V1 服务，不新增业务表 | 已实现待验（隔离程序业务链通过） | APP：Model=固定合成目录、V1 目标/grant/任务/审计回读；Material=微光应用页/确认弹窗；Lighting=登记副作用、身份、权限和执行锁分开；Rendering=offscreen Qt 程序测试，真实 GUI NOT_RUN | APP01/02 定向 42 PASS/2 SKIP；V2 334 PASS/6 SKIP；指定 V1 245 PASS/5 SKIP；V09 50 PASS/30 SKIP | 仅 `--dev-isolated-db --dev-app-lab`；不扫描真实应用、不启动进程。P1 |
| 启动前预览、授权确认与隔离演练 | 对已登记合成目标执行身份/权限/资源复核，取消或确认隔离演练并读回任务历史 | V1 `TaskService.prepare_launch/approve_launch/cancel_task`、`PermissionService.check_application_launch`、LocalStore task/event/permission_audit | `v2-app-core02`；`v2/app/domain/application_launch_preview.py`、`application_launch_preview_bridge.py`、`AppsPage.qml`、`App.qml`；任务书 `v2/construction/APP_CORE02_TASK_20261119.md` | 已实现待验（隔离环境程序路径） | APP：Model=确认 token、版本/目标身份复核、真实 V1 预检与审计读回；确认演练要求无执行消费者、立即取消、execution_attempted 为空；Material=既有页面内预览卡/确认框；Lighting=过期/冲突/UNKNOWN/取消与未执行状态反馈；Rendering=offscreen Qt 事件测试，真实可见 Windows GUI NOT_RUN | 3 项基线 RED；旧对话框事件 6 RED→6 GREEN；APP01/02 42/2，V2 334/6、V1 245/5、V09 50/30 | 任务历史按完整 target ID 限定至20条；原始路径/完整 ID/audit JSON不进入QML；真实启动、消费者、许可消费未连接。P1 |
| 运行窗口与快速切换 | 运行窗口视图、搜索筛选、完整身份选择、预览、授权确认、一次性消费、模拟结果与审计核验；不等于 workspace 配置 | V1 `WindowSwitchService`、`WindowIdentity`、`WindowBackend`、`WorkspaceService`、`TaskService`、`PermissionService` | `v2-app-core04`：`v2/app/domain/window_switch_lab.py`、`window_switch_bridge.py`、`qml/pages/WindowSwitchPage.qml`；显式窗口实验固定替身，复用隔离 LocalStore | 已实现待验（隔离固定替身程序路径） | A4：Model=完整身份、版本、路径/目标/工作空间三方绑定、任务事件与权限审计回读；Material=应用页二级入口/微光运行窗口页；Lighting=重复同名窗口、过期/未知/拒绝/取消/部分枚举的精确反馈；Rendering=离屏 QML/按钮事件，逻辑尺寸属性检查也为 offscreen 程序测试，真实 Windows 窗口 NOT_RUN | APP04 领域/QML 36 PASS；APP01—03 59 PASS/2 SKIP（APP03 17/0）；V2 380 PASS/6 SKIP；指定 V1 245 PASS/5 SKIP；额外工作空间导航回归 3 PASS；V09 50 PASS/30 SKIP；模拟只触发固定 Python 替身 | 仅 `--dev-isolated-db --dev-window-lab`；从不构造 `WindowsWindowBackend`，不扫描/激活真实桌面，不启动/恢复窗口；真实 Win32、焦点、尺寸和 GUI 仍 NOT_RUN。P1 |
| 私人闪记子链（索引与技能仍未施工） | 用户本地闪记浏览、编辑与清除；本批只显式隔离实验 | PersonalKnowledgeService、PersonalKnowledgeWindow | v2-knowledge-core01：PersonalKnowledgeLabAdapter、窄 Bridge、QML 闪记页面；真实 V1 service 与独立临时 SQLite | 部分实现（闪记子链） | PK：真实隔离服务与确认/冲突状态；QML 页面接线；明确草稿及 UNKNOWN 反馈；Rendering 仅 offscreen，真实窗口 NOT_RUN | 定向 23 PASS/1 SKIP，V2 全量最终结果见报告；V1 私人资料安全回归 33 PASS/1 SKIP；未做可见 GUI | 未接索引、目录导入、剪贴板、个人技能、真实资料迁移；无跨进程 CAS。P1 闪记验证，其余责任继续 P2 |
| 个人技能卡：工作空间型创建/编辑/启停/预览配置 | 复用 V1 `PersonalSkillTemplateService`、`PersonalSkillTemplateStore`、`WorkspaceService` 与现有授权事实；只做隔离合成目标 | V1 `personal_skill_templates.py` / `personal_skill_templates_gui.py`；V2父提交 `cc1699654e8cdc91ddb8a9c808db8cbb1a32beef` | `v2-skill-core01`：`personal_skill_lab.py`、窄 `personal_skill_bridge.py`、`PersonalSkillsPage.qml`；新增 `--dev-skill-lab` | 已实现待验（隔离程序功能通过；无可见窗口验收） | SK01 Model/Material/Lighting：V1 SQLite/JSON事实、版本/权限复核、一次性预览及未知保护；Rendering：offscreen程序交互 PASS，真实窗口 NOT_RUN | EE01 `skill_core01`：20 nodes，19 PASS/1 Windows symlink SKIP；日志见 SKILL-CORE02 报告 | 不读真实模板、不执行工作流/目标、不扫描目录/启动目标；#34通用技能管理不冒领。P1
| 个人技能卡：设备信息整理及工作空间审批固定工作流模板 | V1 `example_workflow_template()`、`example_workspace_approval_template()`、`WorkflowService.create_workflow()`；复用 V1 模板校验与 workspace 身份/权限检查 | V1 `personal_skill_templates.py`、`workflow.py`、对应 V1 测试 | `v2-skill-core02`：`personal_skill_lab.py`、`personal_skill_bridge.py`、`PersonalSkillsPage.qml`、`test_skill_core02.py`；仅 `--dev-isolated-db --dev-skill-lab` | 已实现待验（仅两套固定模板与配置生成链；没有工作流执行） | Model：卡片/工作空间版本及权限身份重核、确认令牌、UNKNOWN只读恢复；Material：复用同页微光组件；Lighting：显式工作空间选择、取消/重放/未知与未执行语义；Rendering：QML offscreen交互通过，可见GUI NOT_RUN | EE01 `skill_core02`：21 nodes，21 PASS；效率冒烟 15/15 PASS；独立 SQLite workflow/version/created event 回读，workflow_runs/workspace_runs/tasks 无增长 | 新配置 version=1、enabled=False、authorized_version=None；无真实启动、工作流步骤、授权消费或文件操作。#34/#36/#37/#38不因配置生成而完成。P1
| 自动化规则、工作流与审批 | 继承规则/工作流状态和风险分级 | automation_rules_gui.py、workflow_gui.py | FIX02 基线无 V2 rule/workflow engine/editor/approval UI | 未施工 | U | NOT_RUN；CORE03 workspace plan 不是 workflow/rule plan | 需幂等、审批、停止/部分执行和恢复合同。P2；审批合同 P1 |
| 场景卡、情境建议、本地洞察、主动协调 | 只读解释或 allowlist 建议；不自动执行 | scenarios_gui.py、insights_gui.py、proactive_coordination_gui.py、SB-006A/B | FIX02 基线无 V2 scenario/insight/proactive model | 未施工 | U | NOT_RUN | 依赖来源新鲜度、规则 allowlist、隐私和解释；先读-only。P2 |
| 本地诊断 | 明确范围、只读检查、异步取消、查看结果与脱敏导出预览 | diagnostics_gui.py、src/super_brain/diagnostics.py | v2-device-core04 @ 139e3435af5bf773faeaf33b536c783e58003f72 基线之上新增 `DeviceCore04Adapter`、`DeviceCore04Bridge`、`DeviceSelfCheckPanel.qml`；复用 V1 `DiagnosticsService` 与白名单 package export | 已实现待验（仅设备隔离实验） | D4：Model=只读数据库/隔离配置/不导入探测源码；Material=设备工具页独立区；Lighting=正常/留意/未知/错误/取消和导出确认；Rendering=隔离自动化及离屏 QML，真实窗口 BLOCKED/NOT_RUN | 缺配置、缺失 schema、损坏库、锁竞争、取消、无写读取、敏感标记不进入 ZIP 有覆盖；V2/V1/V09全量结果见 DEVICE-CORE04_REPORT.md | 仅 `--dev-isolated-db --dev-device-lab`；不访问真实用户配置/日志/硬件，不上传。P2 |
| 设备健康报告预览与离线输出 | 查看历史范围、有效/缺测数量、空档、候选事件、事实来源时间及健康记录状态；用户确认后生成离线 HTML | V1 `TrendAnalyzer`、`device_profile` 标签与 `LocalStore` 既有表；原始 V1 report 会含非本批允许的私密字段，未直接调用 | DEVICE-CORE04 同分支/提交；有界只读适配器与独立离线模板，映射 43 UI #9 本地诊断、#14 故障与健康记录，无新增 UI ID | 已实现待验（临时隔离报告范围） | D4/D2/D3：Model=最多5,000样本/有界状态读取、快照前后指纹校验；Material=自检/健康报告独立区、临时输出提示；Lighting=缺测、空档、候选非诊断、记录来源和隐私说明；Rendering=隔离数据库和 HTML/ZIP 内容检查，真实窗口 BLOCKED/NOT_RUN | 自动测试包含预览零写、stale 预览拒绝、HTML 离线/无脚本/不泄漏人工文本/路径；输出校验与全量回归见本批报告 | 不含任意用户路径、原始笔记、设备型号值、序列号或日志；仅当前受控临时输出目录，不等价于完整 V1个人报告。P1 |
| 设置中心全貌 | 展示分类/状态，并按真实 mode bridge 区分能力 | settings_gui.py、ui_preferences.py | v2-settings-ui01 @ fd1aaf6472a1329288ad783c9f0da9fdd5ce149b，分支独立；SettingsPage.qml | 部分实现 | S：四层均有工程证据，但不是全部 V1 设置项与 43 UI 迁移 | SETTING-UI01 实际窗口分类、主题/密度、模式状态部分通过；施工后截图 BLOCKED | 不在 FIX02 基线；其它状态/快捷键/生命周期设置仍未覆盖。P1 |
| V2 主题/密度偏好持久化 | 仅三字段白名单，恢复默认只改偏好 | V1 ui_preferences.py 是旧实现参照；V2 不复用 V1 路径 | v2-settings-pref01 @ 09d07edc5750babc847a0b0cf7523176f565efbe；源码主体提交 90dc47c5ff36b6c516f2c735be915c412acb6d52；settings_preferences.py | 已实现且验证（独立分支/偏好范围） | S：PreferenceStore 安全白名单/原子写；公共令牌/UI；错误和恢复状态测试；真实三进程窗口观察 PASS，截图 BLOCKED | 216 项 215 PASS/1 SKIP；双进程跨模式窗口实测；未在 FIX02 branch 合并 | 范围仅 theme/density；真实用户数据和业务实验数据库隔离。P1 |
| 剪贴板、收藏与快捷入口定制 | 系统剪贴板敏感；常用入口/排序未获裁决 | automation_gui.py workspace-clipboard/favorites；quick_control_gui.py | FIX02 基线没有 V2 ClipboardService/Favorites；Home links/Ctrl+K 不等价 | 未施工 | U | NOT_RUN | 有重复入口建设风险；先裁决快速入口的唯一对象和跨模式偏好。P2/P3 |
| 多入口身份、版本与历史同步 | 首页、侧栏、Ctrl+K、计划、历史必须指向同一稳定对象 | SB-005E-NAVIGATION.md；V1 workspace/task/audit | v2-integration-fix01 @ 61fb3ac62e60a92e43bed8d870907274834dc052；v2-product-integration01-fix01 @ e369297096d7e848a0e0e925e22d415b912a6117 | 已实现且验证（隔离跨模块测试范围） | C/H/W/N：Model=完整 ID 和安全守卫；Material=既有入口；Lighting=陈旧计划阻止切换；Rendering=GUI只完成子集 | 跨模块自动回归；完整键盘焦点与所有页面入口关系未验 | 依赖所有列表/详情使用完整 ID；不能以前 8 位短 ID 判定。P0 安全与一致性 |
| 偏好/业务数据隔离与本地生命周期 | 临时 SQLite、合成目录必须隔离；非持久业务数据不混模式 | LocalStore/TemporaryDirectory/ V1 settings policy | Product integration branch; SETTINGS-PREF01 independent preference store | 部分实现 | Model=mode/DB tests；Material=模式状态文案；Lighting=当前/磁盘偏好提示；Rendering=跨模式窗口已有偏好证据，实验 DB 只做有限 UAT观察 | V2 mode tests; UAT02 文件不变/只读观察部分 PASS；应用连接全部表变更未插桩 | 崩溃清理/用户数据生命周期不是完整生产方案；路径保密。P0 |
| 安装、自动更新、后台驻留、备份/回退 | 生命周期决策与恢复闭环 | V1 manifest/packaging/update assets；第15轮 A01/A07 | FIX02 基线没有可交付 V2 installer/updater | 暂缓 | U；Rendering 未构建/未测试 | NOT_RUN | A01 后台驻留暂缓；A07 更新/回退未批准；必须另立可行性与回退证据任务。P3 |
| 旧版 246 个系统原生对话框调用点 | 原矩阵明确未逐一触发/截图；逐项兼容、键盘和返回焦点是残余范围 | Tk messagebox 236、simpledialog 6、filedialog 4，旧矩阵合计246 | 盘点基线 V2 尚无 246 个调用点的一对一映射；不能由 QML 通用 Dialog 自动推定等价 | 已实现待验（V1调用点存在；V2迁移未核实/未施工） | Model=旧矩阵只做静态调用点计数；Material/Lighting/Rendering 在 V2 逐点映射均 UNKNOWN/NOT_RUN | 旧 V1 原矩阵明确是 PARTIAL/NOT CAPTURED individually；V2 逐项 GUI NOT_RUN | 不能无说明丢失。待43 UI对照进一步对每个自定义窗口/原生对话框建立 parent mapping。P1/P2 依风险分级 |

## V2 分支状态边界

1. v2-file-history01-fix02 是唯一产品基线。其 209 项全量历史结果及 FIX02 仅代表该 tree 下的隔离自动化能力。
2. v2-settings-ui01 / v2-settings-pref01、v2-win11-visible-uat02、v2-v03b-diagnostic01 是只读参考支线。它们提供额外实现或证据，但没有并入 FIX02 commit tree；合并前不能称为这个基线的可用功能。
3. 需要再统计各分支 tree 差异才能建立一个组合候选树；本盘点没有创建该组合，也没有复制任何业务源码。
4. V03B 八项原生重命名失败继续 UNRESOLVED。UAT02 指定尺寸、完整键盘焦点、部分历史残留、设置截图等未完成项目各自维持原状态。
5. APP-CORE04 是从 `v2-app-core04` 指定基线独立施工的隔离模拟功能，不改变本盘点产品基线；其程序性状态见本文件新增条目，真实窗口能力仍未开放/未验。

## DEVICE-CORE-CLOSURE01 更新（2026-11-19）

`v2-device-core-closure01` @ `828f8f3aacb71221d0ab59bbf916dc866f942dec` 以 `v2-device-core04` @ `9e765025119fcabcd1437372d8d1f968ba4d0060` 为产品基线。

- 设备文件/健康报告导出使用 Windows 独占句柄身份与安全失败清理；健康报告在确认时重建有界摘要，过期内容拒绝导出。
- 人工健康记录追加/确认/解决异常恢复核对精确目标、新笔记身份、完整父记录及相关问题事实；未知时不重试、不虚报成功。
- App 路由承担设备页离开清理；旧异步详情及过期弹窗不重新绑定新对象。趋势截断提示使用样本摘要。CD-07 参数错误和重复 objectName 已修正。
- 程序性回归：V2 292 PASS / 4 SKIP；V1 指定相关 168 PASS / 1 SKIP；V09 50 PASS / 30 SKIP。真实 GUI 未授权，Rendering `BLOCKED / NOT_RUN`；不能把自动化通过当成可见验收。
- CD-02/03/04、CD-07：本批程序性关闭；CD-05、PR-01/02/03/04、DG-01 仍待治理。CD-06 只保留历史原文并承接 CORE04 报告的勘误：允许单独解决父记录，同时未确认问题继续待确认；解决不代表硬件修复。
- V03B 八项原生重命名失败 `UNRESOLVED`，FILE-CORE03 `LOCKED`；不合并独立设置分支，不冻结路线。

逐项证据、路径和责任见 `v2/construction/DEVICE_CORE_CLOSURE01_REPORT.md`。


## APP-CORE03 功能台账增量（2026-11-19）

| 功能链 | V2 对应 | 状态 | Model / Material / Lighting / Rendering | 风险与边界 |
|---|---|---|---|---|
| 应用启动前授权后的固定替身模拟及结果核验 | `v2-app-core03`：`application_execution_lab.py`、`application_task_facts.py`、Bridge、AppsPage | 已实现待人工验 | 程序性 PASS / 程序性 PARTIAL / 程序性 PARTIAL / NOT_RUN | 必须显式 `--dev-isolated-db --dev-app-lab --dev-app-execution-lab`；仅合成目标、临时 SQLite、固定进程内替身；不启动真实应用。V03B UNRESOLVED，FILE-CORE03 LOCKED。报告 `APP_CORE03_REPORT.md`；定向 59 PASS/2 SKIP，V2 351/6，相关 V1 246/4，V09 50/30。 |
| AP02-01/02/03 安全前置收口 | 同分支事件核验、恢复关闭保护、目标身份与提交因果核验 | 程序性已验证 | 隔离数据库回归 PASS / 复用微光组件 PARTIAL / 未见窗口 PARTIAL / NOT_RUN | 不把跨连接合成测试外推为正式 DB 或不受控外部竞争保证；外部 schema 修改、真实窗口和长期关窗恢复仍需后续审查。 |

## APP-CORE04 功能台账增量（2026-11-19）

| 功能链 | V2 对应 | 状态 | Model / Material / Lighting / Rendering | 风险与边界 |
|---|---|---|---|---|
| 隔离运行窗口与工作空间运行视图 | `v2-app-core04`：独立 `WindowSwitchLabAdapter` / 窄 Qt Bridge / `WindowSwitchPage.qml`；只在 `--dev-isolated-db --dev-window-lab` 创建固定窗口替身与合成工作空间 | 已实现待验（程序性隔离模拟链；不是实际窗口切换） | Model PASS（完整合成身份与 V1 TaskService/PermissionService/LocalStore 因果回读，并确认 current APP04 模块由本批源码树导入）；Material PARTIAL（QML/公共微光令牌程序测试通过，未人工看窗）；Lighting PARTIAL（异常、拒绝、取消、UNKNOWN 和未解决守卫程序覆盖）；Rendering NOT_RUN（无真实桌面访问/窗口截图；900×650 与 1366×768 仅离屏逻辑尺寸属性检查） | V2 全量 380 PASS/6 SKIP；APP04 领域/QML 36 PASS；APP01—03 59 PASS/2 SKIP、APP03 17/0；V1 13 模块 245 PASS/5 SKIP，另有 workspace/nav 3 PASS；V09 50 PASS/30 SKIP。路径匹配回归允许 V1 samefile 只比较预先白名单内合成路径，隔离损坏注册路径被阻断为 unknown。 | V1 `WindowSwitchService` 强制注入非空固定替身；前台/恢复仅由替身返回。V2 不能扫描真实窗口、激活/恢复真实窗口、启动进程或访问个人数据。真实 Win32 身份、焦点、两种尺寸及可见体验仍需另行明确授权。V03B 仍 UNRESOLVED，FILE-CORE03 仍 LOCKED。 |


## APP-CORE-CLOSURE01 收口增量（2026-11-20）

| 功能/责任 | 分支与变更 | 状态 | MMLR 与测试边界 | 风险/后续 |
|---|---|---|---|---|
| 应用登记、授权、模拟执行与运行窗口切换的安全一致性 | `v2-app-core-closure01`：`application_catalog.py`、`application_execution_lab.py`、`application_task_facts.py`、`window_switch_lab.py`、`window_switch_bridge.py`、`App.qml`、`AppsPage.qml`；新增 `test_app_core_closure01.py` 并更新 APP01/02 隔离路径测试 | 已实现且验证（仅隔离 SQLite、合成文件、固定替身程序性范围） | Model=V1 精确任务/事件/审计事实和第二连接路径保护；Material=既有应用页确认对话框修正；Lighting=拒绝/取消/UNKNOWN/恢复锁测试；Rendering=真实 GUI NOT_RUN | 不推断正式数据库、任意外部进程竞态、真实应用启动或桌面窗口行为。V03B UNRESOLVED，FILE-CORE03 LOCKED。 |
| 收口回归与 EVID-01 校正 | 同分支 `APP_CORE_CLOSURE01_REPORT.md`、脱敏 RED/GREEN 与 V2/V1/V09 日志、43 UI ID/来源校验记录 | 自动化 PASS，人工界面 NOT_RUN | RED 基线 14 FAIL/5 PASS（19 项原始闭环用例）；另有连续成功切换及首次门拒绝两条基线 RED；GREEN closure 21 PASS。APP01—04+closure 107 PASS/2 SKIP；V2 401 PASS/6 SKIP；V1 244 PASS/6 SKIP；V09 50 PASS/30 SKIP。 | 本次指定 V1 相关回归为 244 PASS/6 SKIP：2 项 Tk 导航测试因环境找不到可用 tk.tcl 跳过，另有 2 项时区适用性与 2 项延期 Windows 原生行为测试；未安装或修补 Tk。APP04 正确定向数为 36，不是 37；APP03/04 804 项未归因历史失败保留。真实 GUI/DPI/焦点 NOT_RUN。 |


## KNOWLEDGE-CORE01 更新（2026-11-20）

- 新增只限私人闪记子链：新建、列表/搜索、单条读取、编辑草稿、完整预览确认、单条删除与清空确认；使用 V1 PersonalKnowledgeService 和独立临时私人 SQLite。
- 仅显式 `--dev-isolated-db --dev-knowledge-lab` 开启，且与所有实验模式互斥；默认与其他模式不创建/读取私人库。私人正文/查询不写入主任务、权限审计、诊断或普通日志。
- Model/Material/Lighting 有隔离程序证据；Rendering 只通过 offscreen QML/自动化测试，真实可见窗口 `NOT_RUN`。
- #18 仍为部分实现；#19 资料索引、剪贴板导入、个人技能模板和资料迁移未施工。V03B 继续 `UNRESOLVED`，FILE-CORE03 继续 `LOCKED`，既有设备/应用/UI 验收责任保留。

## KNOWLEDGE-CORE02 更新（2026-11-20）

| 功能链 | V2 实现证据 | 状态 | MMLR / 测试 / 边界 |
|---|---|---|---|
| PK01-01 删除/清空提交后回读异常的恢复锁 | `v2/app/domain/personal_knowledge_lab.py`；`test_personal_knowledge_lab.py` 提交后异常 RED→GREEN 节点 | 已实现且验证（隔离 SQLite） | Model=准确意图与恢复锚点；Lighting=未知结果锁定后续写，真实 UI 未验；Rendering=NOT_RUN |
| PK01-02 私人库关闭与在途线程保护 | `personal_knowledge_lab.py`、`personal_knowledge_bridge.py`、`main.py`、`deferred_device_shutdown.py`、`App.qml` | 已实现待验 | 覆盖草稿/未决操作保护、单 worker 排空、延后资源关闭；真实异常退出及可见关闭流程未验 |
| PK01-03 最大规模清空性能 | `test_personal_knowledge_lab.py::test_pk01_03_maximum_note_clear_measures_size_and_owner_thread_delay` | 已实测，保留线程开销风险 | 合成 500 条 × 65,536 字节=32,768,000 字节；预览约 131.014 ms，确认提交约 19.301 ms，异步清空加读回约 439.837 ms；该数字仅为当前测试环境程序测量 |
| #19 固定合成资料正文索引与双层授权 | `personal_knowledge_lab.py`、`personal_knowledge_bridge.py`、`qml/pages/PersonalKnowledgePage.qml`；复用 V1 PersonalKnowledgeService | 已实现待验（合成目录范围） | 第一层目录搜索授权与第二层正文索引同意分离；覆盖 scope 收窄/恢复、撤权/缓存清理、路径替换、取消/部分结果与陈旧异步响应。真实资料、GUI、正式数据均 NOT_RUN |
| 白名单回归与 TK-INCIDENT-01 边界 | `v2/app/evidence/KNOWLEDGE_CORE02_FIX01_TEST_SAFETY_MANIFEST.md`、CLOSURE01 安全清单、`knowledge_core02_test_safety.py` 及回归日志 | 已执行明示范围 | CLOSURE01 V2 479 collected：472 PASS/7 SKIP；应用安全 102 PASS/2 SKIP；V1 正确白名单 277 collected：272 PASS/5 SKIP；V09 80 collected：50 PASS/30 SKIP。首次 284 节点 V1 尝试由 guard 阻断 7 个 Tk 用例，未创建窗口；其余 Tk 节点明确排除。真实可见 GUI NOT_RUN |

## KNOWLEDGE-CORE02-FIX01-CLOSURE01（2026-11-20）

| 收尾项 | 实现及证据 | 状态与边界 |
|---|---|---|
| C01 V1 目录范围与正文同意 | `personal_knowledge_lab.py::_index_facts`、`confirm_index_directory_authorization`；真实 V1 `register_file_directory`、`index_status`；嵌套缓存、递归收窄/扩展与重复登记测试 | 已实现且验证：合法保留正文同意不再误判未知；按 V1 实际有效范围核验 consent scope 与嵌套缓存。只限固定合成目录/隔离 SQLite |
| C02 授权周期与异步结果 | 短期只读 SQLite `data_version` 观察配合授权范围、first-layer audit 与数据库身份快照；工作线程返回后和发布前复核；token 确认同样受变化观察保护 | 已实现且验证：撤权、清缓存、重新同意后拒绝旧 worker 命中与旧 token；不持有持续事务，不新增 schema。不能宣称任意进程 CAS |
| C03 旧确认回调 | `_consume_index_intent` 对非当前 token/操作类型无副作用；只清除当前有效但已过期或过时的确认；QML bridge 实际 token 回调测试 | 已实现且验证：A 的迟到确认/取消不清除 B，B 可继续消费；QML 为 offscreen 程序性交互 |
| 未知状态恢复保护 | `test_red_pk02_04_unknown_index_operation_cannot_switch_target_or_be_cleared_by_other_target`、`test_red_pk02_04_completed_but_unverified_worker_blocks_close_and_temp_cleanup`、`test_pk02_04_blocked_access_allows_only_confirmed_cache_cleanup_retry` | 3 PASS；原对象未核验锁不会被无关状态或目标切换解除 |
| CLOSURE01 回归 | 7 项定向 RED→GREEN；知识域 62 collected（61 PASS/1 SKIP）；V2 479 collected（472 PASS/7 SKIP）；应用安全 102/2；V1 277 collected（272/5）；V09 80 collected（50/30） | 日志、失败尝试和跳过原因见本批 evidence 与 FIX01 原因日志；真实 GUI NOT_RUN |
| 三层验收状态 | Model：真实 V1 服务/隔离 SQLite/权限范围事实 PASS（限定范围）；Material：QML 既有对话框交互程序证据 PARTIAL；Lighting：旧令牌、授权周期和未知锁状态有隔离测试 PASS；Rendering：没有真实窗口/截图/DPI | 不更换界面路线，不改变 V1，不声称正式资料、多进程或可见 GUI 已验收 |

43 个稳定 UI ID 原样保留，本批只更新 #18/#19 的证据与测试计数；V03B 继续 `UNRESOLVED`，FILE-CORE03 继续 `LOCKED`。

- #18 继续为部分实现：闪记及固定合成索引子链已接入，不包含剪贴板、真实资料迁移或个人技能模板。#19 的 `已实现待验` 只表示固定合成资料功能，不代表生产资料索引。
- 本批 Rendering、真实 Windows 键鼠/DPI/截图均 `NOT_RUN`；V03B 继续 `UNRESOLVED`，FILE-CORE03 继续 `LOCKED`。既有设备、应用和 UI 遗留责任不销账。

## KNOWLEDGE-CORE02-FIX01 更新（2026-11-20）

| 整改项 | 本批证据与状态 | MMLR/剩余边界 |
|---|---|---|
| PK02-01 共享私库身份 | `personal_knowledge_lab.py`、真实 V1 服务与隔离 SQLite 顺序/交替及替换身份测试；RED→GREEN | Model=闪记、索引共享同一受控 owner；不扩展为跨进程原子 CAS |
| PK02-02 授权与异步结果 | worker 返回后、UI 发布前复核权限/同意/身份/代次；撤权或变化拒绝展示旧正文 | Model/Lighting 有程序性保护；真实窗口和任意外部进程持续监控未验 |
| PK02-03 确认机制 | 目录授权、正文同意、索引构建/更新、撤权与缓存清理均有准确操作 token/确认链和重放/过期阻断 | Material/Lighting 有 QML 合约和离页上下文测试；人工交互观感未验 |
| PK02-04 未知状态与恢复 | 未决操作保留准确对象；状态切换不能解除旧对象锁；worker/关闭及资源拒绝关闭保护回归 | 错误回读、异常进程终止及任意多进程边界仍有未验证风险 |
| 回归结果 | 知识模块 57 PASS/1 SKIP；V2 472 collected (465 PASS/7 SKIP)；应用安全 102 PASS/2 SKIP；V1 白名单 272 PASS/5 SKIP；V09 50 PASS/30 SKIP；compileall PASS | SKIP 原因、白名单及日志见 FIX01 报告；git-native diff/status 因导出目录无 `.git` 为 BLOCKED；可见 GUI NOT_RUN |

## SKILL-CORE01/02 更新（2026-11-21）

| 项目 | 本批状态 | 证据与限制 |
|---|---|---|
| #20 编辑器 / #22 技能卡页面 | 已实现待验 / 部分实现 | Core01覆盖工作空间型技能卡；Core02在同一页面增加两种固定工作流模板。通用工作流编辑器与 #34 通用技能管理仍未施工。
| #21 调用预览 | 已实现待验（受限子集） | 工作空间型仅生成隔离空间配置；Core02工作流型每次明确选择目标、确认只生成停用未授权配置并独立回读，不执行步骤。
| Core01 运行验收 | PASS，保留1项SKIP | EE01执行20节点：19 PASS、0 FAIL、0 ERROR、1 SKIP（当前 Windows 账户不能创建测试 symlink）；QML仅offscreen，真GUI NOT_RUN。
| Core02 运行验收 | PASS | EE01执行21节点：21 PASS、0 FAIL、0 ERROR、0 SKIP；包括QML offscreen交互、SQLite独立回读与 UNKNOWN恢复。`efficiency_smoke` 为15/15 PASS。
| MMLR | Model及Lighting在隔离测试范围有证据；Material沿用既有组件但视觉未验；Rendering为程序性offscreen PASS | 没有Windows可见GUI、DPI或人工鼠标键盘验收；没有离屏截图冒充可见验收。V03B `UNRESOLVED`、FILE-CORE03 `LOCKED`。

## PRODUCT-REALUSE09 更新（2026-11-25）

| 责任 | 状态 | 本批证据与限制 |
|---|---|---|
| #7 设备档案与监测 | 已实现待验 | V1 只读 sampler、monitor 与 LocalStore 接入 REALUSE04 持久会话；采样显式启动、单一定时器、暂停/恢复；间隔仅写入 V2 隔离偏好。未接入正式用户数据库。 |
| #8 历史趋势 | 已实现待验 | V1 TrendAnalyzer；样本查询 12,000 条、图表 1,000 点有界；候选事件与健康记录统计截断时显示最近窗口/下限。 |
| #9 本地诊断 | 已实现待验 | 复用 DEVICE-CORE04 DiagnosticsService 的隔离接线；当前批未进行可见窗口操作或重新跑原静态范围诊断测试。 |
| #13/#14 健康问题与记录 | 已实现待验 | 隔离库新增人工观察和笔记可在服务/新 Bridge 会话回读；清理 UNKNOWN 会阻止修改采样间隔，直至只读复核。 |
| 运行及资源观察 | 部分通过 | 一次 Windows 只读采样耗时 7.922 ms；12,005样本/10,005事件合成夹具历史查询 7.588 ms。单一采样后工作集为 74,940,416→76,148,736 字节，未回落；不能据此证明内存卸载。Bridge 的计时器/会话关闭断言通过，但持续运行资源趋势仍未验证。单机单次观察，不外推生产保证。 |
| 测试 | PASS | EE01 `product_realuse09` 9/9 PASS；`efficiency_smoke` 15/15 PASS。两者均通过命名入口。五个 `static_only` 范围未运行。 |
| 可见界面 | NOT_RUN | 本批未取得真实 Windows GUI 操作授权；offscreen QML/数据测试不抵扣窗口、尺寸、DPI、键鼠及视觉验收。 |
| 长期保留策略 | PARTIAL | 可对过期采样执行独立预览、取消或确认清理；没有自动清理。事件和健康记录仍需明确长期保留/归档策略。 |
