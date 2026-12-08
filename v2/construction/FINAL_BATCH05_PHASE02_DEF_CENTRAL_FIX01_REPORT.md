# FINAL-BATCH05-PHASE02-DEF-CENTRAL-FIX01 施工报告

日期：2026-12-08（Asia/Taipei）  
状态：**已实施，等待总控初审及 Google Antigravity 集中定向复审**。本报告不关闭任何 DEF，不调整 44 项业务成熟度，也不代表产品可发布或 Batch 05 通过。

## 1. 基线与身份

开工前核验：分支为 `v2-final-batch05-layout-redesign-implement01`；初始 HEAD 为独审证据提交 `1bab50fd90efa363e60cf8144b639e768f0d676d`，Tree `c7da718d5f91ba0b84d6300a86a8ca27f9d32b94`，Parent/产品提交 `6cffd037a26361293babe69db6530e4969c3015f`，App Tree `a327906ca06ff0e899db0aeeddd1e961ce31820e`。初始工作树洁净。

Google 独审归档位于交付包 `inputs/DEF_CENTRAL_REVIEW01/`，其中 SHA 清单列出的 18 项原始文件逐字节复制，另保留原始 `SHA256SUMS.txt`；归档清单自身 SHA-256 为 `efe91bb644dbcd911c47662d2318410804d7840b5dd7611f4838410cbabfaa00`。施工前核验其清单中的文件摘要全部匹配。

| 提交 | Commit | Tree | Parent | App Tree |
|---|---|---|---|---|
| 产品候选 | `645514e15f578be6ca5c7c156158759467f010cd` | `07409357b36d55126789a8de5e452483e68e0ed6` | `1bab50fd90efa363e60cf8144b639e768f0d676d` | `58597ca218b374bdc266362b4a25ebe407afc3a8` |

产品候选只修改本令批准的 8 个源码文件。测试、Pin、批准节点、runner、安全插件、数据库 schema、冻结 V1 均未修改。报告和验证证据另以证据提交保存。

## 2. 七项发现整改矩阵

| 发现 | 类型/级别 | 实施结果 | 定向证据与边界 | 当前状态 |
|---|---|---|---|---|
| DCR01-DEF14-01 | 产品安全缺陷 / P1 | V2 迁移在设置目标档案身份、迁移账本之前，于同一个 SQLite 事务中停用目录、目录授权、通用权限、应用目标、自动化规则及工作流授权；清空自动化授权范围/时间和工作流授权版本。采用更新，不删除记录；迁移来源库不变。 | 真实 `ProfileMigrationService`、V1 `LocalStore`、`PermissionService`、应用及工作流服务运行于可丢弃合成档案。旧基线 RED 仍留下 1 个活动目录、2 个活动目录授权、1 个活动应用、1 条通用权限、1 条自动化规则和 1 个工作流；GREEN 中全部活动授权为 0。业务及审计表行数一致、`quick_check=ok`、源库 SHA 不变。搜索、应用启动和工作流启动后端拒绝；工作流运行记录 0→0，自动化 runtime 不需要。触发器注入事务失败后目标不存在、标记/账本不存在、暂存授权事实回滚、阶段目录清理且源哈希不变；重复迁移被拒绝。 | 已实施；待独立复审 |
| DCR01-DEF09-01 | 产品缺陷 / P1 | `SettingsPreferenceService.shortcutStatusCode` 新增只读 Qt 属性，返回结构化服务状态并由 `shortcutsChanged` 通知；目录/加载/保存状态不从显示文案推断。 | 实际偏好服务对缺失、有效加载、保存、路径不可用、损坏及保存失败分别取值；QML 状态映射以服务观察值验证。Qt6 元对象及正式各模式装配未运行。 | 已实施；Qt6/正式装配待复验 |
| DCR01-DEF09-02 | 产品缺陷 / P2 | 设备历史 Bridge 增加结构化 `statusCode`，区分未加载、加载中、陈旧、读取失败、就绪、未连接；ShellBridge 转发并随实际 Bridge 变化通知。全部工具页按状态表达部分可用、失败、未连接或未知。页面未激活但未加载不再冒充服务故障。 | 实际 Bridge 生命周期覆盖健康冷启动、首次进入、离开后返回、成功空读、保留快照时刷新、真实错误回调、重试成功及关闭。QML 状态函数的 Qt5.15 隔离探针通过。正式 main.py 下真实服务装配与 Qt6 元对象待复验。 | 已实施；正式装配待复验 |
| DCR01-DEF09-EV01 | 证据问题 / P2 | 新比较探针采用真实隔离服务返回值，并将故障对照限制为单一变化事实；保存 JSON/CSV 对照、运行时 QML 结果和历史探针/结果哈希。未改写历史探针或历史原始结果。 | 五组对照：快捷键正常/损坏、缺失/已加载；设备历史未加载/读取失败、就绪/读取失败；文件历史已连接/未连接。QML 六项行为断言全 PASS。 | 新探针候选已修订；历史结论不覆盖 |
| DCR01-DEF10-01 | 产品缺陷 / P2 | 旧 `preview` 路由兼容映射到工作流列表，移除无实际业务作用且与真实模式矛盾的“审批/执行未开放”占位页。真实保存预览对话框、草稿预览职责、UNKNOWN/跨模块能力/待审批/运行守卫保留；执行及审批能力未开放。 | `selectSection()` 的 Qt5.15 提取函数探针验证旧路由及非法路由；源码合同矩阵确认保存预览及运行/审批守卫函数未改。未加载完整正式 Qt6 页面。 | 已实施；待独立复审 |
| DCR01-DEF14-02 | 体验缺陷 / P3 | 清除日期筛选时显式将时间输入恢复至 `initialTime`，同时清除日期、校验提示和已接受值。 | 真实 QML 函数提取至 Qt5.15 隔离 TestCase；探针把 `initialTime=23:59:59` 设为非默认哨兵，验证清除恢复到该绑定值，再选日期后输出与之相符的 ISO 筛选值，清除与重选各触发一次。正式组件默认 `initialTime=00:00:00`；完整组件及正式 Qt6 GUI 未验收。 | 已实施；待独立复审 |
| DCR01-DEF13-01 | 状态表达缺陷 / P3 | 设置页将 `deviceCore04.state=blocked` 显示为明确“当前被阻断，不能视为可用”的警示文案，并使用警告色；未知、失败继续保持警告。 | 真实 SettingsPage 函数提取的 Qt5.15 隔离探针验证 blocked/unknown/failed 文案和颜色分支。未加载完整正式 Qt6 页面。 | 已实施；待独立复审 |

## 3. 迁移授权边界验证

原合同取自 `v2/verification/def14/DEF14_SOURCE_CONTRACT.md` 与 DEF14 总控施工令：FUNC-41 迁移须保留业务/历史资料，不携带授权。迁移服务的目标复制、身份与账本流程未重写；新增授权归一化放在目标暂存库事务里，并先于正式档案身份标记。授权被停用而历史审计、工作流版本、事件与业务行保留。

合成来源同时包含活动和停用目录、混合目录权限、活动/停用应用目标、有效/无效通用权限、活动/停用自动化规则及工作流。GREEN 还通过真实权限服务拒绝文件搜索和应用启动，通过 `WorkflowService.start_run()` 拒绝工作流启动；拒绝前后工作流运行表均为 0，`AutomationRuleService.runtime_needed()` 为 false，没有启动外部程序、搜索或工作流执行器。仅在另一个可丢弃目标副本中重新启用目录主体，仍因具体搜索授权被禁用而拒绝。

故障注入在权限重置时中断数据库事务。独立读取暂存库确认此前有效授权状态仍在事务回滚前值，目标产品目录没有被接管，源数据库哈希不变。此项证明迁移失败没有留下半提交目标；不把夹具的最终临时文件清理描述成对用户档案的修复。

## 4. 验证记录

| 验证 | 结果 | 说明 |
|---|---|---|
| 迁移授权 RED/GREEN | PASS（合成隔离） | 旧代码 RED、候选 GREEN；包含业务/审计行数、源哈希、SQLite 完整性、真实授权拒绝、失败事务及重复迁移核验。 |
| 服务状态探针 | PASS（实际 Python 服务对象） | SettingsPreferenceService、DeviceHistoryBridge、FileTaskHistoryBridge 使用隔离存储；QtCore 为导入兼容 shim，不能证明 Qt 元对象。设备读取失败由受控 worker 完成回调注入。 |
| QML 行为探针 | 6/6 PASS（Qt 5.15.2 隔离 TestCase） | 测试从正式源码提取函数；Palette 色值对象依赖注入但状态分支不变。包括日期清除/重选、旧工作流路由、blocked 警示、快捷键状态、设备历史状态、文件历史连接状态。 |
| DEF09 EV01 对照 | 5 组比较、6 项 QML 行为 PASS | 保留原始历史探针及结果；新的正常/故障输入按单一服务事实构造。正式模式整体装配仍未验证。 |
| 源码合同与 Pin | PASS（只读） | 源码函数/基线对照及精确 Pin 复算；无 Pin 更新、无测试合同更新。 |
| 静态完整性 | PASS | 10 个 Python 文件 AST parse；`git diff --check` 通过。未运行 formal pytest、EE01、static_only。 |

## 5. 变更及工程影响

产品差异：

- `v2/app/domain/data_migration.py`
- `v2/app/domain/settings_preferences.py`
- `v2/app/device_history_bridge.py`
- `v2/app/shell_bridge.py`
- `v2/app/qml/pages/AllFeaturesPage.qml`
- `v2/app/qml/pages/WorkflowCenterPage.qml`
- `v2/app/qml/components/ZDDateTimeFilterField.qml`
- `v2/app/qml/pages/SettingsPage.qml`

无 Python 后端 V1 修改、schema 变化、业务授权新增、自动化/工作流执行开放、正式测试/Pin/runner/安全插件修改。独审指出的 23 条 `qmllint` 作用域风格警告不在本轮重构范围，未借机清理。

### 累计 Pin 只读复算

- 29 个 approved scope / 380 节点；5 个 static_only / 1,002 节点仍锁定且未执行。
- 基线已有 approved Pin 失配：25 范围 / 328 节点 / 53 文件 / 211 条引用。
- 候选复算：25 范围 / 328 节点 / 57 文件 / 230 条引用。
- 本轮新增失配：15 范围 / 212 去重节点 / 4 个文件 / 19 条引用；没有同步任何 Pin。
- 8 个源码改动中 7 个文件被清单直接引用，覆盖 17 范围 / 246 去重节点 / 29 条引用；日期控件未被 Pin 引用。直接影响只是静态 Pin 关系，不代表批准测试已运行或通过。
- static_only 清单的实际锁定规模仍为 5 范围 / 1,002 节点。既有失配扫描为 11 条引用/11 文件/1 范围/80 节点，与本轮前相同；任何 static_only 均未执行。

机读详情见 `v2/verification/def-central-fix01/raw/pin_impact_readonly.json`。批准清单、runner canonical SHA 及所有测试文件均未修改。

## 6. 责任继承、限制与停止点

- DEF-01～07 的既有关闭状态与本轮限定改动无关；DEF-11、DEF-12 独审核心通过成果未被主动重构。这里不是它们的复审或关闭声明。
- DEF-08 继续 PARTIAL；FILE-CORE03 LOCKED；V03B UNRESOLVED；REM-005 MITIGATED；D-UAT02-02 OPEN；N-05 PARTIAL；其余原有挂账责任不变。
- Qt/PySide6 6.8.3 在当前执行环境不可用。没有启动完整正式窗口、Qt6 元对象、蓝天/星夜真实页面、正式/演示/隔离 main.py 装配或 Windows 原生交互。因此有关完整 GUI/正式模式表现均列待独立复审及原生验收，不以 Qt5 离屏函数探针替代。
- 没有访问真实个人档案、真实剪贴板、真实文件或目标程序。没有实际进行迁移、审批、工作流执行或外部任务。
- 本轮仅授权施工和定向隔离探针；未跑正式 pytest、EE01 或 static_only。
- 未推送、合并、发布或启动 Batch 06。等待总控初审及 Google Antigravity 集中定向复审。

## 7. 交付索引

本目录 `v2/verification/def-central-fix01/` 包含独审原始输入归档、定向探针脚本、原始 JSON/CSV/XML、源码合同矩阵及 Pin 只读账本。交付 ZIP 与 Git Bundle 在本地 handoff 目录另行保存；身份和 SHA-256 见证据提交中的 `GIT_RECEIPT.md` 及根 `SHA256SUMS.txt`。
