# GUI-CLOSURE01｜全局界面结构与导航收口报告

## 结论

**程序性施工：PARTIAL PASS。真实 GUI 验收：PARTIAL。** 本批在指定父提交上完成 43 项功能目录与导航状态联动、加入 12 项 EE01 定向测试并取得 12/12 PASS。独立技能回归保留了失败；本报告不宣布整个 GUI-CLOSURE01 通过。

- 仓库：`w1608489012-star/zhangdeng`
- 分支：`v2-gui-closure01`
- 指定父 Commit：`c29284688efc7d686dcc5b12792383552cc2161d`
- 指定父 Tree：`df42f1bf67c68670a71839fbf0004f55461618cb`
- 该父提交由 GitHub 远端回读核实；开始交付前分支仍指向该父提交。
- 本报告所引用的源矩阵：`v2/verification/V2_COVERAGE01_43_UI_MATRIX.md`，原始 43 项矩阵 Blob `7a6e9764d5b827d3d029e264d8379f910b034196`。
- 本次远端 Commit 与 Tree SHA 以最终 GitHub ref 回读为准，见交付回执及报告链接所对应的分支提交。

## 本批改动

1. `v2/app/qml/pages/FeatureCatalog.js` 建立以原矩阵 43 个稳定 UI ID 为键的九类任务目录：工作台、工作空间、文件、设备、应用与窗口、资料与技能、自动化与工作流、协调与建议、设置与管理。ID 数量、唯一性及来源顺序均由定向测试核对；没有删除或重编号责任。
2. `AllFeaturesPage.qml` 将全部功能页改为可浏览目录。已有页面走现有路由；快捷命令打开原 Ctrl+K 面板；无独立功能页的项目展示明确状态说明，不伪造成功回执。
3. 各实验能力状态由当前会话模式及实际 Bridge 启用状态推导；标为部分实现/未接入的项目保留限制说明。
4. `App.qml` 将目录导航交回既有 `window.requestNavigate(route)`，保留草稿、未决任务与 UNKNOWN 守卫；命令面板使用已有信号入口。
5. `HomePage.qml` 的提示依据会话/Bridge 状态描述演示、隔离实验和未接入功能，不把默认演示描述成后台采集或真实能力。
6. EE01 新增仅 `gui_closure01` 的命名测试范围，明确节点白名单与来源哈希；`v2_full`、`knowledge`、`app_security`、`v1_safe`、`v09_safe` 仍为 `static_only`，V1 被禁用 Tk 节点排除规则未放宽。

本批不改 V1 `main`、`src/`、V1 测试、业务服务或执行权限。未展开全站视觉重设计，也未将目录中“部分实现”或“未施工”状态改成完成。

## 43 项责任与导航映射

状态沿用源矩阵记录的真实业务实现状态；“当前入口”只说明目录可导航到哪里或展示何种状态，不代表目标模块已通过本批验收。V1 源码定位逐项抄录源矩阵；V2 历史分支与提交证据仍由该矩阵保留。

| # | 稳定 ID | 原 UI 责任 / 类型 | V1 来源 | 本批目录组 | 当前 V2 入口 | 当前实现状态 | 能力范围说明 |
|---:|---|---|---|---|---|---|---|
| 1 | `automation-rule-editor` | 自动化规则编辑器（automation-rule-editor；编辑器） | automation_rules_gui.py | 自动化与工作流 | 未设业务路由；打开状态说明 | 未施工 | 规则编辑、草稿保护与保存未接入。 |
| 2 | `automation-rules` | 自动化规则中心（automation-rules；页面） | automation_rules_gui.py | 自动化与工作流 | 未设业务路由；打开状态说明 | 未施工 | 自动化规则管理未接入。 |
| 3 | `automation-rules-activity` | 自动化活动记录标签页（automation-rules-activity；标签） | automation_rules_gui.py Notebook | 自动化与工作流 | 未设业务路由；打开状态说明 | 未施工 | 规则活动记录页未接入。 |
| 4 | `automation-rules-runs` | 自动化运行记录标签页（automation-rules-runs；标签） | automation_rules_gui.py Notebook | 自动化与工作流 | 未设业务路由；打开状态说明 | 未施工 | 规则运行历史未接入。 |
| 5 | `automation-workspace-plan` | 自动化工作空间计划（automation-workspace-plan；对话框/预览） | automation_rules_gui.py | 自动化与工作流 | 未设业务路由；打开状态说明 | 未施工 | 规则触发计划尚未接入；不能以用户主动生成的计划代替。 |
| 6 | `coordination` | 任务协调（coordination；页面） | coordination_gui.py | 协调与建议 | 未设业务路由；打开状态说明 | 部分实现 | 已存在跨模块导航安全守卫；独立协调中心未接入。 |
| 7 | `device-profile` | 设备档案中心（device-profile；页面） | app.py → device_profile；sampler.py、monitor.py、storage.py | 设备 | 设备 → DevicePage.qml | 部分实现 | 设备档案与监测能力按隔离实验状态开放。 |
| 8 | `device-trends` | 历史趋势分析（device-trends；页面） | app.py → device_trends；src/super_brain/trends.py、storage.py | 设备 | 设备 → DevicePage.qml | 已实现待验（统计/时间轴/缺测和空档程序验证通过；真实可见趋势尚未验） | 历史趋势来自本地已记录的采样；缺测与空档单独显示。 |
| 9 | `diagnostics` | 本地诊断（diagnostics；页面） | diagnostics_gui.py、src/super_brain/diagnostics.py | 设备 | 设备 → DevicePage.qml | 已实现待验（隔离模式显式运行、异步取消、受控结果与脱敏导出已接线；真实窗口待验） | 只读自检与报告限设备隔离实验，不进行修复或外部启动。 |
| 10 | `file-rename-preview` | 文件重命名预览（file-rename-preview；对话框/预览） | file_gui.py | 文件 | 文件工具 → FilesPage.qml | 部分实现 | 仅合成文件预览与安全取消，真实重命名未开放。 |
| 11 | `file-task-details` | 文件任务详情（file-task-details；对话框/详情） | file_gui.py | 文件 | 文件工具 → FilesPage.qml | 已实现且验证（隔离只读核验范围） | 只读展示当前隔离文件会话中已核验的任务事实。 |
| 12 | `files` | 文件工具（files；页面） | file_gui.py | 文件 | 文件工具 → FilesPage.qml | 部分实现（仅显式合成 FILE-LAB） | 只读搜索、合成文件预览与历史；不操作个人目录。 |
| 13 | `health-question-confirmation` | 健康问题确认弹窗（health-question-confirmation；对话框） | app.py → health_records / confirm_question | 设备 | 设备 → DevicePage.qml | 已实现待验（仅隔离设备实验；实际可见验收未完成） | 确认问题不等于诊断或修复设备。 |
| 14 | `health-records` | 故障与健康记录（health-records；页面） | app.py → health_records；LocalStore health_cases/case_occurrences/health_notes、add_health_note、resolve_health_note、resolve_health_case | 设备 | 设备 → DevicePage.qml | 已实现待验（隔离设备实验业务路径与报告程序性验证通过；真实窗口待验） | 人工观察与候选事件分开记录。 |
| 15 | `home` | 主工作台（home；页面） | app.py / 内嵌首页 | 工作台 | 首页 → HomePage.qml | 部分实现 | 查看当前会话状态与继续工作入口。 |
| 16 | `insights` | 本地洞察（insights；页面） | insights_gui.py | 协调与建议 | 未设业务路由；打开状态说明 | 未施工 | 情境建议页面与真实建议来源未接入。 |
| 17 | `navigation` | 功能导航（navigation；页面） | navigation_gui.py | 工作台 | 全部功能 → AllFeaturesPage.qml | 部分实现 | 按稳定功能编号查看归属和当前接入状态。 |
| 18 | `personal-knowledge` | 私人资料库（personal-knowledge；页面） | PersonalKnowledgeService / personal_knowledge_gui.py | 资料与技能 | 私人资料库 → PersonalKnowledgePage.qml | 部分实现（闪记与合成资料索引已接入；其余资料接入仍未施工） | 仅使用本次隔离私人资料库，不读取真实个人资料。 |
| 19 | `personal-knowledge-index` | 资料索引标签页（personal-knowledge-index；标签） | personal_knowledge_gui.py Notebook | 资料与技能 | 私人资料库 → PersonalKnowledgePage.qml | 已实现待验（只覆盖固定合成资料） | 目录与正文读取须分别授权，并限定合成来源。 |
| 20 | `personal-skill-editor` | 个人技能模板编辑器（personal-skill-editor；编辑器） | `personal_skill_templates_gui.py`；`PersonalSkillTemplateService` | 资料与技能 | 个人技能 → PersonalSkillsPage.qml | 部分实现（工作空间型及两类固定工作流模板有隔离 CRUD；通用工作流编辑器未施工） | 个人技能卡使用固定受控模板；不运行工作流。 |
| 21 | `personal-skill-invocation-preview` | 个人技能调用预览（personal-skill-invocation-preview；对话框/预览） | `personal_skill_templates_gui.py`；V1 `prepare_invocation/materialize` | 资料与技能 | 个人技能 → PersonalSkillsPage.qml | 已实现待验（两类受限模板均有预览/确认/独立回读的程序证据；执行能力未开放） | 只生成隔离配置；不启动工作空间或应用。 |
| 22 | `personal-skills` | 个人技能模板（personal-skills；页面） | `personal_skill_templates_gui.py` | 资料与技能 | 个人技能 → PersonalSkillsPage.qml | 部分实现（仅隔离受限子集已接入；通用技能管理仍未完成） | 仅在技能卡隔离实验中加载合成技能卡。 |
| 23 | `proactive-coordination` | 主动协调（proactive-coordination；页面） | proactive_coordination_gui.py | 协调与建议 | 未设业务路由；打开状态说明 | 未施工 | 主动协调策略与页面未接入。 |
| 24 | `quick-commands` | 快捷命令（quick-commands；页面） | quick_commands_gui.py | 工作台 | 现有 Ctrl+K 命令面板 | 部分实现 | 打开现有 Ctrl+K 本地命令面板。 |
| 25 | `quick-control` | 快速控制（quick-control；页面/面板） | quick_control_gui.py | 工作台 | 未设业务路由；打开状态说明 | 未施工 | 独立快捷控制面板尚未接入。 |
| 26 | `running-windows` | 运行窗口与快速切换（running-windows；页面） | window_gui.py | 应用与窗口 | 运行窗口 → WindowSwitchPage.qml | 已实现待验（仅隔离模拟范围） | 仅固定窗口替身与隔离运行视图，不枚举真实桌面。 |
| 27 | `running-windows-workspaces` | 运行窗口／工作空间标签页（running-windows-workspaces；标签） | window_gui.py Notebook | 应用与窗口 | 运行窗口 → WindowSwitchPage.qml | 已实现待验（功能视图接入；旧版标签排布未作视觉裁决） | 显示固定替身运行状态，不启动未运行应用。 |
| 28 | `scenario-editor` | 情境卡编辑器（scenario-editor；编辑器） | scenarios_gui.py | 协调与建议 | 未设业务路由；打开状态说明 | 未施工 | 情境规则编辑未接入。 |
| 29 | `scenarios` | 情境建议（scenarios；页面） | scenarios_gui.py | 协调与建议 | 未设业务路由；打开状态说明 | 未施工 | 情境库与建议页面未接入。 |
| 30 | `settings` | 设置与状态（settings；页面） | settings_gui.py + ui_preferences.py | 设置与管理 | 设置 → SettingsPage.qml | 部分实现（独立分支） | 当前为状态说明页；设置偏好与持久化不属于本分支基线。 |
| 31 | `settings-shortcut-editor` | 快捷键编辑弹窗（settings-shortcut-editor；对话框/编辑器） | settings_gui.py | 设置与管理 | 未设业务路由；打开状态说明 | 未施工 | 快捷键编辑器未接入；保留现有 Ctrl+K 入口。 |
| 32 | `skills-apps-tasks` | 技能、应用与任务（skills-apps-tasks；页面/中心） | app.py / 现有中心路由 | 应用与窗口 | 应用与任务 → AppsPage.qml | 部分实现 | 目前只有受限的隔离应用登记与相关记录子集。 |
| 33 | `skills-apps-tasks-apps` | 应用登记标签页（skills-apps-tasks-apps；标签） | skills/apps/tasks 中心 Notebook | 应用与窗口 | 应用与任务 → AppsPage.qml | 已实现待验（隔离业务链程序性通过） | 仅使用不可运行的合成应用文件与隔离数据库。 |
| 34 | `skills-apps-tasks-skills` | 技能标签页（skills-apps-tasks-skills；标签） | skills/apps/tasks 中心 Notebook | 应用与窗口 | 未设业务路由；打开状态说明 | 未施工 | 通用技能目录未接入；个人技能卡由资料与技能模块管理。 |
| 35 | `skills-apps-tasks-tasks` | 任务与权限记录标签页（skills-apps-tasks-tasks；标签） | skills/apps/tasks 中心 Notebook | 应用与窗口 | 应用与任务 → AppsPage.qml | 部分实现 | 只覆盖部分隔离应用/窗口事实；不是全局任务或权限中心。 |
| 36 | `workflow` | 工作流中心（workflow；页面） | workflow_gui.py | 自动化与工作流 | 未设业务路由；打开状态说明 | 未施工 | 工作流管理、编辑和执行中心未接入。 |
| 37 | `workflow-approval-preview` | 工作流审批预览（workflow-approval-preview；对话框/预览） | workflow_gui.py | 自动化与工作流 | 未设业务路由；打开状态说明 | 未施工 | 审批预览未接入；固定技能模板不代表通用工作流中心。 |
| 38 | `workflow-editor` | 工作流编辑器（workflow-editor；编辑器） | workflow_gui.py | 自动化与工作流 | 未设业务路由；打开状态说明 | 未施工 | 通用工作流编辑器未接入。 |
| 39 | `workspace-clipboard` | 工作空间与剪贴板（workspace-clipboard；页面/中心） | automation_gui.py | 工作空间 | 工作空间 → WorkspaceCorePage.qml | 部分实现 | 工作空间配置页面已接入；剪贴板功能未接入。 |
| 40 | `workspace-clipboard-text` | 剪贴板文本标签页（workspace-clipboard-text；标签） | automation_gui.py Notebook | 工作空间 | 未设业务路由；打开状态说明 | 未施工 | 系统剪贴板读取与管理未接入。 |
| 41 | `workspace-favorite-add` | 添加常用入口（workspace-favorite-add；对话框） | automation_gui.py | 工作空间 | 未设业务路由；打开状态说明 | 未施工 | 常用入口保存与添加对话框未接入。 |
| 42 | `workspace-favorites` | 常用入口标签页（workspace-favorites；标签） | automation_gui.py Notebook | 工作空间 | 未设业务路由；打开状态说明 | 未施工 | 个人常用入口列表未接入。 |
| 43 | `workspace-launch-preview` | 工作空间启动预览（workspace-launch-preview；对话框/预览） | automation_gui.py | 工作空间 | 工作空间 → WorkspaceCorePage.qml | 部分实现（隔离计划实验） | 只在显式计划实验中生成隔离预览；不会启动目标。 |

## 程序回归与证据

已复用 EE01 命名入口和隔离 Python 3.12.4 / pytest 7.4.4 / PySide6 6.8.3 环境，Qt 使用 offscreen 仅作程序性测试。原始输出和 JSON 摘要在 `v2/tools/evidence/`，报告引用的路径均为仓库相对路径；日志中的本机路径使用占位符脱敏。

| 范围 | 实际核验与执行 | 结果 |
|---|---|---|
| `gui_closure01` | 清单收集 12 节点；执行 12 项 | PASS，12 passed / 0 failed / 0 skipped，退出码 0；执行约 2.985 秒。运行摘要 `ee01-20261122T015418584294Z-summary.json`，原始日志 `ee01-20261122T015418584294Z-run.log`。 |
| `skill_core01` | 清单收集 20 节点；执行 20 项 | FAIL：18 passed / 1 failed / 1 skipped，退出码 1。QML 交互测试组件创建失败：临时测试 QML 对 `PersonalSkillsPage` 设置不存在的 `onOpenSkills` 属性。Symlink 用例按现有合同 SKIP（当前账户不能创建测试 symlink）。测试结束还出现临时目录 `WinError 32` 清理警告。未修改技能页面或测试来掩盖失败。 |
| `skill_core02` | 清单收集 21 节点；执行 21 项 | FAIL：19 passed / 2 failed / 0 skipped，退出码 1。两项 QML 交互测试在创建组件时同样遇到 `onOpenSkills` 不存在；退出清理有 `WinError 32` 临时目录占用警告。未修改技能业务。 |
| `skill_visible_fix01` | 清单收集并执行 6 项 | PASS，6 passed，退出码 0。 |
| `efficiency_smoke` | 清单收集并执行 15 项 | PASS，15 passed，退出码 0。 |
| 五个 `static_only` 范围 | 通过 `verify` 校验清单/来源哈希/执行策略：`v2_full`（目录声明 479 项）、`knowledge`（62）、`app_security`（104）、`v1_safe`（277）、`v09_safe`（80） | `STATIC_VERIFIED`；没有执行 pytest 节点（`execution_status=NOT_RUN`）。不得写作全量回归通过。V2 全量和 V1/V09 测试运行门禁未开放，实际执行为 BLOCKED。 |

Core01 的首次清单核验发现本次扩展时把既有精确节点名替换了；已恢复原节点名、更新受影响的 EE01 来源哈希，并重新验证 20 节点。首次失败原始证据保留，不覆盖。Core01/Core02 QML 与临时清理失败属于继承回归异常，本批范围不包含修复，提交给总控裁决。

RED/GREEN 定向证据：

| 阶段 | UTC 前缀 | 证据 | 结果 |
|---|---|---|---|
| 初始清单 RED | `ee01-20261121T123714886716Z` | `-collect.log`, `-summary.json` | 收集节点签名不匹配；未执行测试。 |
| 初始定向 RED | `ee01-20261121T123751513584Z` | `-collect.log`, `-run.log`, `-summary.json` | 7 项失败。 |
| 中间 RED | `ee01-20261121T124206076519Z` | `-collect.log`, `-run.log`, `-summary.json` | 5 fail / 3 pass。 |
| 激活回调 RED | `ee01-20261121T124546390861Z` | `-collect.log`, `-run.log`, `-summary.json` | 目录激活行为尚未通过。 |
| 初步 GREEN | `ee01-20261121T124618136841Z` | `-collect.log`, `-run.log`, `-summary.json` | 9 项通过。 |
| 最终定向 GREEN | `ee01-20261121T125022729220Z` | `-collect.log`, `-summary.json` | 清单验证 12 项。 |
| 最终定向 GREEN | `ee01-20261121T125024120142Z` | `-collect.log`, `-run.log`, `-summary.json` | 12 项通过。 |

本次复跑的完整 EE01 原始收集日志、运行日志和 JSON 摘要均保留于 `v2/tools/evidence/`：

| 范围 | 验证前缀 | 运行前缀 | 运行结论 |
|---|---|---|---|
| `gui_closure01` | `ee01-20261122T015416392530Z` | `ee01-20261122T015418584294Z` | 12 PASS。 |
| `skill_core01` | `ee01-20261122T015423460945Z` | `ee01-20261122T015425273172Z` | 18 PASS / 1 FAIL / 1 SKIP。 |
| `skill_core02` | `ee01-20261122T015437467344Z` | `ee01-20261122T015439127186Z` | 19 PASS / 2 FAIL。 |
| `skill_visible_fix01` | `ee01-20261122T015451632386Z` | `ee01-20261122T015453206878Z` | 6 PASS。 |
| `efficiency_smoke` | `ee01-20261122T015500791446Z` | `ee01-20261122T015502454666Z` | 15 PASS。 |
| `v2_full`（仅静态） | `ee01-20261122T015606051935Z` | 不适用 | `STATIC_VERIFIED / NOT_RUN`。 |
| `knowledge`（仅静态） | `ee01-20261122T015607185323Z` | 不适用 | `STATIC_VERIFIED / NOT_RUN`。 |
| `app_security`（仅静态） | `ee01-20261122T015607580463Z` | 不适用 | `STATIC_VERIFIED / NOT_RUN`。 |
| `v1_safe`（仅静态） | `ee01-20261122T015608020034Z` | 不适用 | `STATIC_VERIFIED / NOT_RUN`。 |
| `v09_safe`（仅静态） | `ee01-20261122T015608695489Z` | 不适用 | `STATIC_VERIFIED / NOT_RUN`。 |

同批的 `gui-closure01-postfix-regression-index.json` 和 `gui-closure01-static-verification-index.json` 是便于检索的范围索引；它们不替代各次原始日志和摘要。所有失败摘要均保留，没有覆盖或改写为通过。

代码源文件 SHA-256（用于复核当前本地测试内容；最终 Git Blob 可由远端提交核验）：

- `v2/app/qml/App.qml` — `2e61edfe571b4faa639bda5ce5618db3d76816d4428711f6e038cf2f829ccd23`
- `v2/app/qml/pages/AllFeaturesPage.qml` — `9dac3db5aa6b122a3cb720b57871e7de5d633634f578d77c826877f1283c40d7`
- `v2/app/qml/pages/FeatureCatalog.js` — `105c770e76abfd7aeb274e6c4f8e7f5b239ededf3daab74c4ed784680bcef183`
- `v2/app/qml/pages/HomePage.qml` — `88440444f39ea1510ea8b3c4d4e214673b9d39d8e4b73028586c4edc6ad392d5`
- `v2/app/tests/test_gui_closure01.py` — `9de340895583026bdc5f3b0712facb81d370f1752184cdc9143569b12c0d0ee8`
- `v2/tools/test_runner.py` — `10e1216a305f32cb4db078716a9a775da48fcc61d058eb5066090a27a894cb57`
- `v2/tools/tests/test_test_runner.py` — `523072d40c581c329f18ac150ebbe33534a1b490061c5bd88578f89d8d1da764`
- `v2/tools/test_scopes.json` — `216001ba94e2a84e8a2a31e86e9d8cf26510e272933596716d6e6d91a4318355`
- `v2/tools/approved_nodes.json` — `1a5b4e9a42ed695fd3dc036947ff4f9b405169d3044a00a2e02c05f6f59dc6f4`

所有本批变更 Python 文件通过 AST 语法解析；改动文本文件尾随空白核验为无。Git 原生 `git diff --check` 为 BLOCKED：工作目录是 GitHub 导出的源码树，没有 `.git` 元数据；没有冒称原生 Git 检查通过。EE01 摘要也明确记录 `native_git_checkout=BLOCKED`。

## Windows 可见 GUI 证据与未完成项

- **PASS（范围有限）：** 真实 Windows 桌面启动过掌灯窗口，显示约定的 `900×650` 请求尺寸，并通过 Computer Use 读取到“全部功能”目录视图；保存的唯一截图为 `v2/verification/gui-closure01-evidence/900x650-all-top.jpg`。该截图是实际窗口捕获，不是 offscreen 渲染。
- **NOT_RUN：** 1366×768。未在该尺寸启动/验收；当前可用画面约 902×682，未调整屏幕分辨率或 DPI。
- **NOT_RUN：** 完整页面逐项打开与交互、键盘 Tab/Shift+Tab/Enter/Esc、快捷命令完整搜索返回、草稿/UNKNOWN 保护的真实窗口验证、全目录滚动与窄宽按钮可达性、窗口关闭与进程退出核验、显示 DPI 读取。
- 本报告不把离屏 QML 12 项通过推定为以上任何可见验收通过；不以此前其他分支/旧版本窗口证据抵扣本批验收。

没有保存或提交错误窗口截图；证据目录只包含合成内容的掌灯目录页面截图，SHA-256：`770733e5a6763b2fd2802394461212c5aef71f6919800cb52ad2016072048a39`。桌面控制后来由用户物理 Escape 停止，之后没有继续调用桌面控制。

## 修改范围、MMLR 与边界

**允许范围内的文件：** `App.qml`、`HomePage.qml`、`AllFeaturesPage.qml`、新增 `FeatureCatalog.js`、新增 `test_gui_closure01.py`、EE01 入口与白名单/节点清单测试、脱敏证据以及本报告。未接触 V1 `main`、`src/`、V1 测试、正式数据、真实文件操作或执行器。未运行 V1/V09 节点。

- **Model — PARTIAL PASS：** 43 个完整稳定 ID 保持一致；模式与实际 Bridge 状态决定目录提示，路由交回现有守卫。业务模块完整性由既有源矩阵负责，本批不据此升级状态。
- **Material — PARTIAL：** 复用原主题令牌、SectionCard 和公共组件，形成九组目录；全站视觉/排版未作设计裁决。真实窗口只有目录顶部截图。
- **Lighting — PARTIAL PASS：** 有路由项、部分项、隔离专用项和未接入项分别反馈；未接入项显示说明，不返回虚构成功。
- **Rendering — PARTIAL / BLOCKED：** 真实 900×650 请求窗口的目录视图有截图证据；1366×768、全页交互、键盘与焦点、DPI、关闭资源完整性均 NOT_RUN/BLOCKED。

长期状态保留：V03B 八项原生重命名执行失败仍 `UNRESOLVED`；FILE-CORE03 仍 `LOCKED`。本批不合并、不发布、不启动 GUI-CLOSURE02。
