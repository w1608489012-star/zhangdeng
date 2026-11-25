# V2-COVERAGE01｜43 项旧版 UI 对照矩阵
KNOWLEDGE-CORE02-FIX01-CLOSURE01 更新：#18 仍为部分实现，#19 仍仅限固定合成目录且为“已实现待验”；C01–C03 在真实 V1 服务与隔离 SQLite 中完成授权范围、异步结果周期和旧确认隔离核验。知识模块 61 PASS/1 SKIP，V2 全量 472 PASS/7 SKIP；offscreen QML 为程序性证据，真实可见 GUI `NOT_RUN`。43 个稳定 ID 保持完整且唯一；覆盖统计不代表完整产品完成。
APP-CORE04 更新：运行窗口列表、搜索筛选、隔离工作空间运行视图、切换前预览、明确确认、一次性授权消费、固定替身结果及任务/审计回读已接入。实际 Windows 桌面未获明确授权，真实窗口切换与可见 GUI 保持 NOT_RUN。43 个稳定 UI ID 全部保留且唯一；自动化状态不抵扣 GUI 验收。详见 `v2/construction/APP_CORE04_REPORT.md`。
APP-CORE-CLOSURE01 更新：APP01—04 隔离链有限收口；V2 全量 401 PASS/6 SKIP，应用/窗口定向及收口测试 107 PASS/2 SKIP（含 21 项 closure），指定 V1 回归 244 PASS/6 SKIP，V09 50 PASS/30 SKIP。Rendering/真实 GUI 未获授权，仍 NOT_RUN。APP04 定向报告 37 vs 实际日志 36 的差异已勘误；APP03/04 非门禁 804 项（22 FAIL/767 PASS/15 SKIP）继续作为未归因历史风险保留。

原始盘点基线：v2-file-history01-fix02 @ 2ba056cf0fb28acd9453232a53b20ef39d1e5487；DEVICE-CORE01 施工基线：v2-device-core01 @ c41344a1b1b07a9156c205ff720867fea93f96c3
旧矩阵 blob：7a6e9764d5b827d3d029e264d8379f910b034196；矩阵标注的 V1 产品源码 SHA：9b911466dc233193dcc819c020838a2a91021dfa。
此清单逐项沿用矩阵原顺序与稳定 ID。路由设计依据为第14轮研究原型；A/B/C/R 都仍待产品裁决。V1 文件/入口名来自原矩阵，没有从 UI 截图推断代码行为。

## MMLR、测试与 GUI 速读

每行都给出 MMLR 证据。下列代号仅压缩重复信息，不改变证据含义：

- U — V2 无对应功能：Model 无 V2 业务结构；Material 无 V2 页面；Lighting 无状态/交互证据；Rendering NOT_RUN。
- PK — 私人资料库：Model 为同一隔离私库 owner 上的 V1 PersonalKnowledgeService 闪记与目录/正文双层授权索引；Material 为 PersonalKnowledgePage 的闪记/索引切换；Lighting 有草稿、冲突、未知、取消、权限范围、缓存撤销和结果状态；Rendering 仅离屏程序测试，真实可见窗口 NOT_RUN。
- H — 首页：Model 为首页会话状态及集成测试；Material 为 QML HomePage；Lighting 有模式/摘要绑定与 ID 一致性测试，完整焦点链未证；Rendering 有 UAT02 真实窗口首页截图和有限导航，不代表四页全验。
- N — 导航/快捷命令：Model 为稳定 ID、版本复核及返回上下文自动测试；Material 为命令面板 QML；Lighting 有键盘动作与查询上下文测试；Rendering 曾实际打开 Ctrl+K、查询并选择工作空间，但完整焦点恢复仍 NOT_RUN。
- W — 工作空间：Model 为隔离 SQLite 列表/草稿/版本/保存/预览/取消/历史适配器测试；Material 为 WorkspaceCorePage/QML；Lighting 有未保存草稿保护、冲突、计划守卫和未知态测试；Rendering 在真实窗口完成工作空间选择、草稿保护、保存、启动前计划/取消的子集，键盘/精确尺寸及历史详情完整检查未全完成。
- F — 文件实验：Model 为真实 V1 适配器接入临时 SQLite/合成目录、授权和状态回读测试；Material 为 FilesPage/QML；Lighting 有授权边界、失败/未知/取消状态测试；Rendering UAT02 实测合成搜索、预览、取消和历史两类详情，独立文件事实检查通过，但指定尺寸和完整键盘链 NOT_RUN；真实文件写入未启用。
- D1 — 设备监测/档案首切片：V1 sampler、MonitorController、DeviceProfileService、LocalStore 与隔离 DB；本批修复档案刷新新鲜度。Material=DeviceLivePanel/Home 摘要；Lighting=本次新/变/未变、仅历史值/不可用、来源与记录时间；Rendering=本轮真实可见窗口仅 900×650 首页和设备页子集，趋势/健康记录可见链未验。
- D2 — 设备历史趋势与健康记录：Model=V1 TrendAnalyzer/LocalStore、只读历史连接、隔离人工观察与笔记；Material=设备页趋势/健康记录标签与图表；Lighting=缺失/空档/候选异常/人工记录/保存失败；Rendering=本轮真实趋势/记录页面 BLOCKED，程序性 QML 不等价于可见验收。
- D4 — 本地自检与设备健康报告：Model=隔离模式 V1 DiagnosticsService、只读 LocalStore/TrendAnalyzer、受控输出；Material=设备页自检与独立报告区；Lighting=检查范围、未知/取消/失败、候选非确诊及隐私确认；Rendering=本轮未启动可见窗口，BLOCKED/NOT_RUN。
- FH — 文件历史：Model 为只读归属和矛盾事件 RED→GREEN；Material 为文件历史 QML 列表/详情；Lighting 有 UNKNOWN/INCONSISTENT 保守状态及脱敏测试；Rendering 只完成可见历史部分操作，修改搜索条件后的残留检查仍 NOT_RUN。
- S — 设置分支（未并入本基线）：Model 为偏好存储/模式隔离测试；Material 为主题/密度令牌与设置 QML；Lighting 有恢复默认确认、保存失败与状态提示测试；Rendering 在独立设置分支上有真实跨进程/跨模式切换证据，截图导出 BLOCKED，尺寸/完整键盘链 NOT_RUN。
- C — 工作空间协作安全守卫：Model 有跨模块安全守卫/同步测试；Material 未交付独立协调页面；Lighting 测试覆盖错误工作空间不得接管计划；Rendering NOT_RUN。
- A4 — 运行窗口隔离实验：Model 复用 V1 WindowSwitchService/WorkspaceService/TaskService/PermissionService 与临时 SQLite，严格注入固定 Python 替身；Material 是应用页二级入口和运行窗口 QML 页；Lighting 以完整身份令牌、过期确认、UNKNOWN、拒绝/取消及部分枚举反馈程序验证；Rendering 仅离屏 QML 与替身交互，真实窗口、桌面扫描和激活 NOT_RUN。

自动化历史基线：FIX02 基线曾为 V2 209 项（208 PASS/1 SKIP）；DEVICE-CORE01 为 V2 222 PASS/1 SKIP；DEVICE-CORE02 源码提交 e82a128a805131e39d22a5ad0f3f9f92af2bdd62 为 V2 238 PASS/1 SKIP。DEVICE-CORE03/04、APP-CORE04 的本轮结果分别见其施工报告。历史 APP01—03 定向为 59 PASS/2 SKIP（APP03 单项 17/0）；本次 APP-CORE-CLOSURE01 最终 V2 全量 401 PASS/6 SKIP，APP01—04+收口定向 107 PASS/2 SKIP，V1 指定回归 244 PASS/6 SKIP，V09 50 PASS/30 SKIP。Windows 可见窗口验收未获授权，保持 NOT_RUN。历次其它模块真实可见证据不能抵扣本批 Rendering。程序性测试不得抵扣真实可见 GUI 项。

| # | 旧 UI 名称（稳定 ID；类型） | 场景 / 设计依据 | V1 对应位置（旧矩阵原文） | V2 分支 / 提交 / 实际映射 | 状态 | MMLR 证据（模型 / 材质 / 灯光 / 渲染） | 测试 / GUI 状态 | 依赖、风险与建议优先级 |
|---:|---|---|---|---|---|---|---|---|
| 1 | 自动化规则编辑器（automation-rule-editor；编辑器） | 规则草稿、启停；继承 V1 基线，路线待裁决 | automation_rules_gui.py | 无对应 V2 editor；仅 FIX02 基线 2ba056cf0fb28acd9453232a53b20ef39d1e5487 的占位导航 | 未施工 | U | V2 测试无此功能；V2 GUI NOT_RUN | 依赖规则 schema、草稿/保存/启停授权；高风险。P2 |
| 2 | 自动化规则中心（automation-rules；页面） | 规则查看/管理；继承 V1 基线，路线待裁决 | automation_rules_gui.py | 无 V2 规则中心（基线 2ba056cf0fb28acd9453232a53b20ef39d1e5487） | 未施工 | U | NOT_RUN | 不得把任务计划预览当规则中心；规则运行需批准与审计。P2 |
| 3 | 自动化活动记录标签页（automation-rules-activity；标签） | 规则活动只读记录；继承 V1 基线 | automation_rules_gui.py Notebook | 无 V2 对应 tab（基线 2ba056cf0fb28acd9453232a53b20ef39d1e5487） | 未施工 | U | NOT_RUN | 先有规则事件模型和保留期；禁止造样例成功状态。P2 |
| 4 | 自动化运行记录标签页（automation-rules-runs；标签） | 规则运行状态；继承 V1 基线 | automation_rules_gui.py Notebook | 无 V2 对应 tab（基线 2ba056cf0fb28acd9453232a53b20ef39d1e5487） | 未施工 | U | NOT_RUN | 需先定义运行/取消/部分完成/未知一致性。P2 |
| 5 | 自动化工作空间计划（automation-workspace-plan；对话框/预览） | 查看规则触发的工作空间计划；继承 V1 基线 | automation_rules_gui.py | CORE03 workspace launch plan 是另一条用户主动计划链，不是规则自动计划；无等价 V2 功能 | 未施工 | U | CORE03 测试不能代替此项；对应 GUI NOT_RUN | 需规则条件、审批/授权边界；防止规则绕过人工确认。P2 |
| 6 | 任务协调（coordination；页面） | 多任务协作状态；继承 V1 基线 | coordination_gui.py | v2-integration-fix01 @ 61fb3ac62e60a92e43bed8d870907274834dc052，v2/app/domain/workspace_coordination.py 仅提供统一安全守卫，不是协调中心 | 部分实现 | C | 跨模块守卫有程序性回归；协调页面和真实 GUI NOT_RUN | 依赖统一 task/event/audit 视图；避免把守卫误当任务协调产品。P2 |
| 7 | 设备档案中心（device-profile；页面） | 设备信息/档案；继承 V1 基线 | app.py → device_profile；sampler.py、monitor.py、storage.py | v2-device-core01 @ c41344a1b1b07a9156c205ff720867fea93f96c3；v2-device-core02 @ e82a128a805131e39d22a5ad0f3f9f92af2bdd62；device_monitor.py、device_monitor_bridge.py、DeviceLivePanel.qml | 部分实现 | D1 | 档案新鲜度 RED→GREEN；本批 V2 全量 254 PASS/1 SKIP、相关 V1 子集 144 PASS/1 SKIP；本轮未操作可见设备页，既有旧版窗口证据不抵扣本轮 | CPU 频率保留真实不可用原因 0xC0000BC8；健康确认不推断诊断。P1 |
| 8 | 历史趋势分析（device-trends；页面） | 设备 CPU/内存/频率/供电历史；继承 V1 基线 | app.py → device_trends；src/super_brain/trends.py、storage.py | v2-device-core02 @ e82a128a805131e39d22a5ad0f3f9f92af2bdd62；DEVICE-CORE03 增加真实 UTC 时间轴与保守断点；domain/device_history.py、TrendLineChart.qml | 已实现待验（统计/时间轴/缺测和空档程序验证通过；真实可见趋势尚未验） | D2/D3：V1 TrendAnalyzer 仍为统计源；横轴 epoch UTC，原始流检测采样空档/缺失/无效值并跨下采样传断点，绘制≤1,000点 | DEVICE-CORE03 定向 14 项与 V2 全量 254 PASS/1 SKIP；新增 QML 轴定位检查属离屏程序测试。可见 GUI BLOCKED/NOT_RUN | 本轮 12,000 条合成样本快照耗时约 256.51 ms（见本批日志，程序性单次观察）；长期增长、实时界面响应和真实窗口趋势仍待验。P1 |
| 9 | 本地诊断（diagnostics；页面） | 本地只读诊断与结果；继承 V1 基线 | diagnostics_gui.py、src/super_brain/diagnostics.py | v2-device-core04 @ 139e3435af5bf773faeaf33b536c783e58003f72 基线之上新增 `domain/device_core04.py`、`device_core04_bridge.py`、`DeviceSelfCheckPanel.qml`；复用 V1 DiagnosticsService | 已实现待验（隔离模式显式运行、异步取消、受控结果与脱敏导出已接线；真实窗口待验） | Model：V1 只读服务、隔离 DB/配置目录/配置文件重解析校验，来源探测不导入模块；Material：设备页自检标签与独立报告面板；Lighting：范围、正常/留意/未知/错误、取消及导出确认均有安全文案；Rendering：离屏 QML/隔离 DB 测试，真窗口 BLOCKED/NOT_RUN | DEVICE-CORE04 定向和 V2/V1/V09 结果见本批报告；缺配置/残缺 schema/读取错误/锁竞争/SQLite超时/取消与导出脱敏均有自动覆盖；可见 GUI 未验 | 仅 `--dev-isolated-db --dev-device-lab`；输出仅当前临时实验目录，不能据此推断硬件诊断或正式用户配置状态。P2 |
| 10 | 文件重命名预览（file-rename-preview；对话框/预览） | 查看合成目标名和预检；继承 V1 授权边界，视觉路线待裁决 | file_gui.py | v2-file-core02-rename-preview @ bcce4efd345c6da5f2679bf88eb43d7f9ee188bb；v2/app/domain/file_rename_preview.py + FilesPage.qml；仅 FILE-LAB 生成/取消真实 V1 预览，无执行入口 | 部分实现 | F | 预览/取消域测试通过；真实窗口合成预览与取消 PASS；真实写入不允许；V03B 仍 UNRESOLVED | 依赖合成目录授权、文件身份、冲突检查和取消核验；不能开放实际重命名。P1 |
| 11 | 文件任务详情（file-task-details；对话框/详情） | 只读核对搜索/预览/取消记录；继承审计边界 | file_gui.py | v2-file-history01-fix02 @ 2ba056cf0fb28acd9453232a53b20ef39d1e5487；v2/app/domain/file_task_history.py、file_task_history_bridge.py、FilesPage.qml | 已实现且验证（隔离只读核验范围） | FH | 30/30 历史域、QML 1/1；真实可见窗口选中搜索和取消预览详情；修改搜索条件残留检查 NOT_RUN | 依赖任务/计划/事件/审计一致性；UNKNOWN 必须保留。完整详情 UAT 仍未完成。P1 |
| 12 | 文件工具（files；页面） | 合成目录只读搜索、筛选和安全状态；继承 V1 授权边界 | file_gui.py | v2-file-core01-readonly-search @ b64d2d18c02a56e92a2454fc60a959880f6ea67c；源码恢复提交 87b467708e1c9ee1d507fd1ad66fc0b68173258a；FilesPage.qml | 部分实现（仅显式合成 FILE-LAB） | F | 16 域 PASS、1 符号链接 SKIP，QML 10/10；真实窗口搜索/筛选有范围 PASS；38 个合成文件前后名称/长度/hash/mtime 差异为 0；真实用户目录未测/未接入 | 搜索依赖 V1 临时授权和目录身份；任何真实目录/写入均需单独授权。P1 |
| 13 | 健康问题确认弹窗（health-question-confirmation；对话框） | 用户确认某条待确认问题；确认不等于诊断、修复或解决父记录 | app.py → health_records / confirm_question | v2-device-core03 本批实现；DeviceHistoryBridge opaque token、ShellBridge 写入复核、DeviceHealthPanel 对话框 | 已实现待验（仅隔离设备实验；实际可见验收未完成） | D3：确认前复核 case/note 完整身份、归属、类型和待确认状态；Material：沿用微光对话框；Lighting：取消无写入，确认只改变问题状态；Rendering：离屏 QML/数据库验证，真实 GUI BLOCKED | 自动测试覆盖目标/错误关联、过期 token、取消零写、确认后父记录仍 open、重读状态；V2 254 PASS/1 SKIP；GUI NOT_RUN | 仅临时 SQLite，非设备实验模式拒绝；不触发诊断或系统动作。P1 |
| 14 | 故障与健康记录（health-records；页面） | 继续记录观察、人工处理动作/结果/待确认问题，查看来源时间并明确解决记录；继承 V1 基线 | app.py → health_records；LocalStore health_cases/case_occurrences/health_notes、add_health_note、resolve_health_note、resolve_health_case | v2-device-core02 @ e82a128a805131e39d22a5ad0f3f9f92af2bdd62；DEVICE-CORE03 加入人工记录/问题确认/独立解决；DEVICE-CORE04 追加脱敏健康报告预览与离线 HTML | 已实现待验（隔离设备实验业务路径与报告程序性验证通过；真实窗口待验） | D3：复用 V1 LocalStore/TrendAnalyzer；报告读取有界样本与状态、缺测/空档及事实来源时间，不导出笔记正文/设备事实值/路径；候选异常不作确诊；Material：设备页现有记录标签和独立报告标签；Lighting：待确认/已确认/记录解决继续区分，报告明确范围与隐私；Rendering：离屏 QML、隔离 SQLite、脱敏 HTML/ZIP 核验，真窗口 BLOCKED/NOT_RUN | DEVICE-CORE04 全量与定向结果见报告；历史样本范围、缺失、空档、事实来源、人工/候选记录汇总和过期预览均有程序测试；实际窗口 NOT_RUN | 输出仅隔离实验根，确认生成临时 HTML 不代表完整个人健康报告或硬件诊断；不修改 V1。P1 |
| 15 | 主工作台（home；页面） | 概览、继续上次工作；继承 V1 基线，R 仍待裁决 | app.py / 内嵌首页 | v2-ui-shell01 @ a8e5660edb315783170c17a90dc941b3c0ed1bab；v2-product-integration01-fix01 @ e369297096d7e848a0e0e925e22d415b912a6117；DEVICE-CORE01 监测摘要与 DEVICE-CORE02 档案状态接线 | 部分实现 | H / D1 | 本轮真实窗口打开首页并进入设备页；设备显示采样状态和 6 条本机样本；首页全摘要与历史入口完整联动未逐项验收 | 继续依赖各模块可信状态摘要与安全入口；不代表全部首页任务通过。P1 |
| 16 | 本地洞察（insights；页面） | 基于本地状态给出可解释只读洞察；继承 V1 基线 | insights_gui.py | 无 V2 insight model/UI（基线 2ba056cf0fb28acd9453232a53b20ef39d1e5487） | 未施工 | U | NOT_RUN | 应先确定来源、陈旧、隐私和解释规则；不自动行动。P2 |
| 17 | 功能导航（navigation；页面） | 找到模块/入口；继承 V1 入口组织，V2 路线待裁决 | navigation_gui.py | v2-ui-shell01 @ a8e5660edb315783170c17a90dc941b3c0ed1bab；仅 Home/Workspace/Files/Settings 路由和占位入口 | 部分实现 | N | 路由状态有离屏 QML 测试；UAT02 部分可见导航通过；完整页面集/焦点与窄窗 NOT_RUN | 与 Ctrl+K、首页常用入口有重复导航风险；需统一稳定 ID 和来源返回。P1 |
| 18 | 私人资料库（personal-knowledge；页面） | 本地闪记新建、浏览、编辑、搜索、预览确认与删除；继承 V1 基线 | PersonalKnowledgeService / personal_knowledge_gui.py | `v2-knowledge-core01` 闪记子链；`v2-knowledge-core02` 在同一私人库 owner 中接入固定合成目录与正文索引、双层授权及缓存撤销；`v2-knowledge-core02-fix01` 收口共享数据库身份、发布前权限、确认令牌与未决恢复 | 部分实现（闪记与合成资料索引已接入；其余资料接入仍未施工） | PK/C01–C03：真实 V1 服务和隔离 SQLite 验证同意范围、发布前授权周期与旧令牌隔离；正式资料边界未验 | 私人知识模块 61 PASS/1 SKIP；V2 全量 472 PASS/7 SKIP；程序性 offscreen QML；真实可见窗口 NOT_RUN | 仅 `--dev-isolated-db --dev-knowledge-lab` 的固定合成目录；不包括剪贴板、个人技能模板、真实私人资料导入/迁移、多进程 CAS。保留用户可见窗口验收责任。P1 |
| 19 | 资料索引标签页（personal-knowledge-index；标签） | 索引与检索；继承 V1 基线 | personal_knowledge_gui.py Notebook | `v2-knowledge-core02`：`v2/app/domain/personal_knowledge_lab.py`、`v2/app/personal_knowledge_bridge.py`、`PersonalKnowledgePage.qml`；FIX01-CLOSURE01 对齐 V1 范围回读、SQLite 授权周期、一次性确认回调 | 已实现待验（只覆盖固定合成资料） | C01–C03 在隔离 SQLite 与真实 V1 服务通过；QML 使用 offscreen 程序操作；真实可见 GUI NOT_RUN | 本批知识模块 61 PASS/1 SKIP；V2 全量 472 PASS/7 SKIP；真实可见窗口 NOT_RUN | 不代表真实资料库上线、目录导入或技能模板；不读取其他路径，不修改来源文件。任意多进程和正式用户数据、GUI 仍未验证。P2 |
| 20 | 个人技能模板编辑器（personal-skill-editor；编辑器） | 创建、编辑、排序、复制、启停与确认删除工作空间型技能卡；另提供两种固定工作流模板的受限编辑；沿用 V1 schema/版本 | `personal_skill_templates_gui.py`；`PersonalSkillTemplateService` | `v2-skill-core01` 工作空间型编辑；`v2-skill-core02` 在同一页面增加设备信息整理、工作空间审批两种固定模板；仅 `--dev-isolated-db --dev-skill-lab` | 部分实现（工作空间型及两类固定工作流模板有隔离 CRUD；通用工作流编辑器未施工） | Model：V1服务、JSON版本、目标绑定与隔离 SQLite；Material：同一微光页面与组件；Lighting：不可用/冲突/未知状态和权限说明；Rendering：Core01/Core02 offscreen 程序交互通过，真实 GUI NOT_RUN | Core01：20节点，19 PASS/1 Windows symlink SKIP；Core02：21节点，21 PASS。测试通过只证明隔离程序行为 | 只支持两种固定定义，步骤不开放编辑；普通模式不读正式配置。P1
| 21 | 个人技能调用预览（personal-skill-invocation-preview；对话框/预览） | 调用前核对卡片版本、绑定工作空间完整身份及 V1 权限；继承 V1 一次性预览门 | `personal_skill_templates_gui.py`；V1 `prepare_invocation/materialize` | `v2-skill-core01`：只生成隔离工作空间配置；`v2-skill-core02`：每次显式选择工作空间，确认只生成停用、未授权的 V1 工作流配置 | 已实现待验（两类受限模板均有预览/确认/独立回读的程序证据；执行能力未开放） | Model：稳定卡片 ID/版本、目标 revision、权限和工作空间版本复核；Material：沿用微光确认框；Lighting：取消/重放/过期/未知与“生成不等于运行”分开；Rendering：offscreen QML 交互 PASS，真实 GUI NOT_RUN | Core01取消/撤权/回读场景 19 PASS/1 SKIP；Core02取消/重放、SQLite工作流行/版本/created事件回读及运行数不变 21 PASS | 工作流保持 version=1、enabled=False、authorized_version=None；没有启动、运行、授权消费、任务或文件副作用。P1
| 22 | 个人技能模板（personal-skills；页面） | 浏览与选择个人技能模板；继承 V1 基线 | `personal_skill_templates_gui.py` | `v2-skill-core01`：All 功能目录入口与 `personal-skills` 路由；`v2-skill-core02`：同页区分工作空间型与两种固定工作流卡 | 部分实现（仅隔离受限子集已接入；通用技能管理仍未完成） | Model：稳定 ID/版本/权限/目标状态；Material：沿用现有导航与微光页；Lighting：启停、目标不可用、确认/取消/未知及工作流“不执行”提示；Rendering：Core01/Core02 offscreen 程序交互通过，真实 GUI NOT_RUN | Core01 20节点 19 PASS/1 SKIP；Core02 21节点 21 PASS；无可见窗口验收 | 不等于 #34 通用技能管理、#36 工作流中心、#37 审批预览或 #38 通用编辑器已完成；不读取正式模板、不运行步骤。P1
| 23 | 主动协调（proactive-coordination；页面） | 事件触发的建议或协调；继承 V1 只读/allowlist 约束 | proactive_coordination_gui.py | 无 V2 proactive event/model/UI（基线 2ba056cf0fb28acd9453232a53b20ef39d1e5487） | 未施工 | U | NOT_RUN | V1 SB-006B 是事件 allowlist 建议，不执行技能；不得增加自动触发副作用。P2 |
| 24 | 快捷命令（quick-commands；页面） | 搜索常用命令，选择目标；继承 V1 命令目录/权限复核 | quick_commands_gui.py | v2-core02-command-nav @ 6407e735b6af2d943ab98747d90084349a29046d；command_navigation.py + command_nav_bridge.py 目前仅安全导航至 workspace | 部分实现 | N | 22 项定向测试与命令回归；实际 Ctrl+K 搜索、选择、返回的部分窗口路径有证据；来源焦点恢复完整链 NOT_RUN | 匹配命令不等于可执行；其他技能/应用命令点击仍未接执行。P1 |
| 25 | 快速控制（quick-control；页面/面板） | 固定快捷入口与状态操作；继承 V1 六项入口约束 | quick_control_gui.py | 无 V2 quick control panel（基线 2ba056cf0fb28acd9453232a53b20ef39d1e5487） | 未施工 | U | NOT_RUN | 需验证与侧栏/Ctrl+K 是否重复；不能新增虚假监测开关。P2 |
| 26 | 运行窗口与快速切换（running-windows；页面） | 在运行窗口中按身份筛选、预览和切换；继承 V1 窗口生命周期/取消/权限链，保持设计路线待裁决 | window_gui.py | `v2-app-core04`：`v2/app/domain/window_switch_lab.py`、`window_switch_bridge.py`、`qml/pages/WindowSwitchPage.qml`；只显式窗口实验接入固定替身和 V1 服务 | 已实现待验（仅隔离模拟范围） | A4 | 领域/Bridge/QML 离屏回归通过；真实 Windows 窗口、桌面接口和可见 GUI NOT_RUN | 不得由隔离模拟推断真实 HWND/前台/恢复行为；WindowsWindowBackend 不构造。任务与权限仅写临时 SQLite。P1 |
| 27 | 运行窗口／工作空间标签页（running-windows-workspaces；标签） | 在运行窗口视图内按工作空间稳定身份关联当前运行窗口；设计依据同上 | window_gui.py Notebook | `v2-app-core04`：运行窗口页的工作空间运行视图（不是 WorkspaceCore 配置页）；通过白名单工作空间 ID、目标 ID 与路径三方绑定及 V1 `match_workspace_windows()` 关联 | 已实现待验（功能视图接入；旧版标签排布未作视觉裁决） | A4 | 同名合成窗口、工作空间路径匹配/错绑未知、停用目标阻断和同名多实例均由自动化覆盖；实际 GUI NOT_RUN | 不自动启动未运行应用；并发/真实窗口生命周期仍需独立获准的真实设备验收。P1 |
| 28 | 情境卡编辑器（scenario-editor；编辑器） | 编辑本地情境条件卡；继承 V1 allowlist | scenarios_gui.py | 无 V2 scenario schema/editor（基线 2ba056cf0fb28acd9453232a53b20ef39d1e5487） | 未施工 | U | NOT_RUN | 需条件范围白名单、验证、草稿与审计；不支持任意代码/路径表达式。P2 |
| 29 | 情境建议（scenarios；页面） | 展示情境建议并由用户决定下一步；继承 V1 非执行约束 | scenarios_gui.py | 无 V2 scenarios model/UI（基线 2ba056cf0fb28acd9453232a53b20ef39d1e5487） | 未施工 | U | NOT_RUN | 建议必须与批准/执行分离；V1 stale data 应显示 unknown。P2 |
| 30 | 设置与状态（settings；页面） | 外观与功能状态；V1 偏好/状态分类继承，视觉路线待裁决 | settings_gui.py + ui_preferences.py | 仅独立 v2-settings-ui01 @ fd1aaf6472a1329288ad783c9f0da9fdd5ce149b 与 v2-settings-pref01 @ 09d07edc5750babc847a0b0cf7523176f565efbe；不在 2ba 基线 | 部分实现（独立分支） | S | 偏好存储与 UI 自动回归通过；独立分支真实 Windows 窗口跨进程/模式验证通过；截图 BLOCKED、精确尺寸和完整焦点链 NOT_RUN | 依赖偏好服务路径/白名单；目前主题/密度/默认值做成了，V1 全设置分类和其它候选未全部迁移。P1 |
| 31 | 快捷键编辑弹窗（settings-shortcut-editor；对话框/编辑器） | 配置快捷键；继承系统冲突/保存边界 | settings_gui.py | 无 V2 shortcut editor（基线和 settings-pref01 均无相应模块） | 未施工 | U | NOT_RUN | 全局热键还属可行性候选；优先保留局部 Ctrl+K，勿未经裁决新增全局注册。P2 |
| 32 | 技能、应用与任务（skills-apps-tasks；页面/中心） | 统一登记/查看技能、应用、任务 | app.py / 现有中心路由 | APP-CORE01—04 已建立隔离应用登记/授权、启动前预览、固定应用/窗口替身、有限运行窗口任务和审计回读；APP-CORE-CLOSURE01 修复拒绝/未知、连续操作、孤儿任务及目标路径竞态；仍没有通用技能/应用/任务中心 | 部分实现 | APP：Model=隔离 V1 服务、精确任务/事件/审计及目标身份；Material=AppsPage 与运行窗口页；Lighting=拒绝/取消/未知和恢复锁分开；Rendering=offscreen 自动化，真实 GUI NOT_RUN | V2 401 PASS/6 SKIP；APP01—04+收口 107 PASS/2 SKIP；V1 244 PASS/6 SKIP；V09 50 PASS/30 SKIP；通用技能管理与统一任务中心未施工 | 仅隔离 SQLite、合成目标与固定替身；真实程序/桌面操作未开放。PERF-01 与 RISK-01 保留；P1 |
| 33 | 应用登记标签页（skills-apps-tasks-apps；标签） | 登记与验证应用；启动前核对及授权演练 | skills/apps/tasks 中心 Notebook | APP-CORE01—03 隔离登记、目标权限、启动前预览和固定应用替身；APP-CORE-CLOSURE01 校准门拒绝/UNKNOWN/孤儿任务，强化普通与执行实验双连接目标路径防护；只允许合成目标 | 已实现待验（隔离业务链程序性通过） | APP：Model=V1 准入/任务/审计回读和第二连接路径守卫；Material=AppsPage/确认弹窗；Lighting=权限拒绝、未知锁、未尝试取消各自区分；Rendering=offscreen Qt 测试，真实 GUI NOT_RUN | closure 21 PASS；APP01—04+closure 107 PASS/2 SKIP；V2 401 PASS/6 SKIP；V1 244 PASS/6 SKIP；V09 50 PASS/30 SKIP | 仅 `--dev-isolated-db --dev-app-lab` 及明确隔离替身模式；无真实启动器、消费者、Win32 或正式数据。P1 |
| 34 | 技能标签页（skills-apps-tasks-skills；标签） | 技能目录与状态 | skills/apps/tasks 中心 Notebook | 无 V2 技能目录管理 | 未施工 | U | NOT_RUN | 与 QuickCommand 只读导航分开；运行需权限链。P2 |
| 35 | 任务与权限记录标签页（skills-apps-tasks-tasks；标签） | 通用任务与权限审计 | skills/apps/tasks 中心 Notebook | V2 有 workspace/file 历史及 APP-CORE01—04 各自受限的登记、预览、取消、替身操作事实回读；APP-CORE-CLOSURE01 加强应用/窗口任务事实、事件顺序、审计一致性和异常恢复锁。仍无统一任务/权限中心 | 部分实现 | FH / W / APP：领域内以完整 ID 和隔离 DB 快照核验；Material 无统一历史页；Lighting 将已取消/待授权/门拒绝/未知分开；Rendering 真实 GUI NOT_RUN | 本批只在隔离测试中核验，浏览只读边界仍按各模块测试；通用任务、其他权限和技能审计未实现 | 依赖统一事件/审计范围、脱敏、留存政策；不得宣传“全部任务与权限历史”。P1 |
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

## DEVICE-CORE-CLOSURE01 更新（2026-11-19）

源：`v2-device-core-closure01` @ `828f8f3aacb71221d0ab59bbf916dc866f942dec`；产品基线 `v2-device-core04` @ `9e765025119fcabcd1437372d8d1f968ba4d0060`。本批仅收口已有设备功能。

- 设备历史/健康、自检与报告的 Model 程序性安全复核已运行；隔离测试覆盖输出所有权、实际报告摘要指纹、健康记录完整对象提交核验和页面生命周期。
- Material 沿用现有微光页面，未重新设计。Lighting 对过期预览、未知写入结果、离页旧确认及趋势采样截断均有真实程序状态反馈。
- Rendering：未获可见桌面授权，本批无真实窗口、截图、尺寸/DPI或键盘验收；离屏 QML 仅作为程序性验证。设备页面人工渲染维持 `BLOCKED / NOT_RUN`。
- 本批 V2 全量 292 PASS / 4 SKIP；相关 V1 168 PASS / 1 SKIP；V09 50 PASS / 30 SKIP。跳过原因和具体路径见 `v2/construction/DEVICE_CORE_CLOSURE01_REPORT.md` 及 evidence。43 个 UI 稳定 ID 不变。
- CD-02/03/04 与 CD-07 已按隔离程序证据关闭；CD-05、PR-01/02/03/04、DG-01 仍保留治理责任。V03B 继续 `UNRESOLVED`，FILE-CORE03 继续 `LOCKED`。

本批报告：`v2/construction/DEVICE_CORE_CLOSURE01_REPORT.md`。旧 43 行矩阵及原设计来源保留。

## APP-CORE01 更新（2026-11-19）

施工任务书：`v2/construction/APP_CORE01_TASK_20261119.md` @ `8240e7a5c8f96bafd5b2ea35fd73c3f34748ab15`；产品基线 `fbbda61f404092098375270feca1ce9abe6ec092`；源码/测试提交 `v2-app-core01` @ `d16c28f9b5a47c2b6fe8c1bfa71a83f78ec8d490`。只更新稳定 UI ID 32/33 的应用子集及 ID 35 的应用授权审计子集，不重编号、不删除其余 40 项责任。

- 使用独立 AppCatalog domain/Bridge 和应用页面；固定不可运行合成目标写入本次临时 SQLite，实际调用 V1 ApplicationRegistry/TaskService/PermissionService/SkillRegistry/LocalStore。目标登记会同时建立 V1 目标授权，预览/取消零业务写入；停用/启用需显式确认并从库回读，不创建任务、不批准、不执行。
- ID 33 为“已实现待验”：隔离业务/离屏装配程序测试通过，未获桌面操作许可，真实窗口、键鼠及截图 `NOT_RUN`。ID 32 与 35 仍为部分实现，通用中心、技能管理、通用任务/权限历史未施工。
- V03B 继续 `UNRESOLVED`，FILE-CORE03 继续 `LOCKED`；设备收口及 AUDIT-01/02 长期责任、UAT03/04 未完成项继续保留。完整回归和最终远端 SHA 见 `v2/construction/APP_CORE01_REPORT.md`。

## APP-CORE02 更新（2026-11-19）

任务书：`v2/construction/APP_CORE02_TASK_20261119.md` @ `86d85115f38455bff47fb25b00a0a1c50981409d`；产品基线 `v2-app-core01` @ `ede225d510abb208f1d7978d776e40d8c6727da9`。APP-CORE02 仅扩展稳定 UI ID 33 的应用启动前预览/隔离授权演练，并在 ID 32/35 注明局部任务历史；43 个稳定 ID 保持不变。

- 新增 V1 任务服务启动前计划、权限/目标/技能/资源复核、单次确认 token 和精确任务/事件/授权审计回读。仅当没有执行消费者时允许隔离确认演练；确认后任务被安全取消，验证 `execution_attempted_at_utc` 仍为空。取消/历史浏览不产生新任务或 DB 写入。
- 前置安全 RED→GREEN：基线复现 3 项（合成哨兵不应被路径读取、确认预览必须含 token、未登记目标仍记录全局审计水位）；原确认对话框事件误关新预览的 6 项 RED→6 项 GREEN。另补足批准回写后异常恢复及文件身份替换拒绝确认。
- V2 334 PASS/6 SKIP，APP01/02 定向 42 PASS/2 SKIP，相关 V1 13 模块 245 PASS/5 SKIP，V09 50 PASS/30 SKIP。程序性 Qt/offscreen 不代表可见窗口；本批真实 GUI `NOT_RUN`。
- 真实应用启动、窗口激活、许可消费、真实用户数据仍未接入；通用技能/应用/任务中心和权限审计中心仍部分实现。V03B 仍 `UNRESOLVED`，FILE-CORE03 仍 `LOCKED`。

详见 `v2/construction/APP_CORE02_REPORT.md`；最终远端完整 SHA 由完成交付时的 GitHub ref 回读提供。


## APP-CORE03 补记（2026-11-19；独立分支，不合并其他支线）

本次仅更新稳定 ID 32、33、35 的应用任务链状态；原 43 项编号、顺序与未施工责任保留。

| 稳定 ID | APP-CORE03 实际增量 | 状态 / MMLR / 验收边界 |
|---:|---|---|
| 32 应用与任务总览 | `v2-app-core03` 新增显式隔离模拟执行模式、场景结果及有界任务事实回读 | 部分实现；Model 程序性 PASS，Material/Lighting PARTIAL，Rendering NOT_RUN；不是通用任务中心或真实运行面板 |
| 33 应用登记 | 延续 APP01/02 登记、身份、预览与授权模式；APP03 加入固定替身一次性消费测试链 | 部分实现；自动化覆盖不等于人工可见验收；真实扫描/启动未施工 |
| 35 任务与权限历史 | 新增本批任务事件、执行门、模拟回执和审计一致性核验 | 部分实现；仅所选合成目标与隔离任务，未建设全局任务/权限中心；窗口与长期恢复 GUI NOT_RUN |

实现映射：`application_task_facts.py`、`application_execution_lab.py`、窄 Bridge、`AppsPage.qml`；测试与脱敏日志见 `v2/verification/evidence/APP_CORE03_*`。完整施工报告为 `v2/construction/APP_CORE03_REPORT.md`。本批不改变其他 40 项责任、候选裁决或视觉路线。

## APP-CORE-CLOSURE01 增量（2026-11-20）

- 源分支 `v2-app-core-closure01` 从任务书提交 `d7cece711980e1c08ad717b8f2d90d59bbe75af0` 开始；产品基线为 `568e50c72fa58965fe0060734eeb5d605a1fc04e`。
- BUG-01/02/03a/03b/05、BUG-04/06/07、UI-01、HYG-01 的隔离实现及程序测试结果见 `v2/construction/APP_CORE_CLOSURE01_REPORT.md`；不开放真实应用、窗口或用户数据。
- 本批 V2 全量 401 PASS/6 SKIP；APP01—04+收口 107 PASS/2 SKIP；指定 V1 相关 244 PASS/6 SKIP（本次运行多出的一个 Tk 相关 skip 因当前环境缺少 `ttk/button.tcl`）；V09 50 PASS/30 SKIP。
- APP04 定向测试实际为 36 项；原报告的第 37 项是全量日志中的 runtime-import 测试，报告计数已在本台账勘误。APP03/04 非门禁语料 804 项（22 FAIL/767 PASS/15 SKIP）保持未归因，不归咎本批，也不销账。
- 43 个稳定 UI ID 与基线完全相同且唯一。真实 Windows 可见 GUI、DPI、人工焦点和窗口交互均 NOT_RUN；offscreen 结果不抵扣该验收。

## PRODUCT-REALUSE09 增量（2026-11-25）

- 稳定 ID #7、#8、#9、#13、#14 责任编号保持原样；本批没有新增或删减 UI 身份。
- #7 设备档案/实时监测：在 REALUSE04 持久工作空间会话中接入 V1 sampler、monitor 与 LocalStore；间隔偏好限于当前 V2 隔离目录；启动不自动采样；刷新未取得的旧事实继续标为历史未核实。
- #8 趋势：V1 TrendAnalyzer 仍为分析源；查询最多读取最近 12,000 个样本、图表最多 1,000 点，并保留缺测/空档信息。大样本测试有界。
- #9 本地诊断：沿用 DEVICE-CORE04 的 V1 DiagnosticsService 接线，使用当前隔离会话数据库和隔离输出目录；本批没有运行可见诊断 GUI。
- #13/#14 健康问题与记录：复用现有隔离 SQLite 记录流程；本批验证人工观察、笔记、重新读取及 UNKNOWN 清理守卫。问题确认、记录解决仍按既有状态合同，不代表硬件故障已修复。
- 本批 Model/数据与限额有程序测试；Material 沿用设备页组件，未重做视觉；Lighting 对历史下限、候选事件窗口和清理 UNKNOWN 给出准确区分；Rendering 为 offscreen 程序验证，Windows 可见验收 NOT_RUN。
- EE01：继承 1,273 个父节点（27 个范围的有序列表逐范围与远端父清单比对），增加 9 个本批节点，总数 1,282；五个 `static_only` 范围未开放。`product_realuse09` 9/9 PASS，`efficiency_smoke` 15/15 PASS。
- 性能观察只代表一次受控 Windows 只读采样（7.922 ms）及一次隔离 12,005 样本/10,005 事件夹具查询（7.588 ms）；不作为长期生产性能保证。采样后工作集未回落到起始值，不能据此宣称内存已释放。长期数据库仅有样本记录的显式预览/确认清理，事件与健康记录尚无自动保留策略。
