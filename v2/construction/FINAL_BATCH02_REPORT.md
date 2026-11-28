# FINAL-BATCH02 施工报告

> **云端施工续更（2026-11-28）**：本次从指定基线 Commit `aa1174e2e9bb03f9bdbcf00dabe73e7a0ce10d62` / Tree `597f30fb1f66322fd87cdf97dc1acb57121ae386` 逐项核对 14 项 REM。功能链已在基线源码中；本分支只对 REM-028 报告类型增加明确区分，并在原有获准测试节点中加入对应文案断言；没有改动 V1 或批准节点身份。逐项源码入口、既有证据和本次验证状态见下表。云端 EE01 预检因缺少锁定测试依赖而在收集前阻断，0 个测试执行；这不是 PASS 或 SKIP。29 范围最终回归及 Windows 原生验收按要求留给本机。

## 交付身份与结论

- 基线分支：`v2-final-batch02`（Commit `aa1174e2e9bb03f9bdbcf00dabe73e7a0ce10d62` / Tree `597f30fb1f66322fd87cdf97dc1acb57121ae386`）
- 独立云端施工分支：`cloud/final-batch02-rem-completion`，从以上精确基线创建；不移动 `v2-final-batch02`。
- 施工父提交（归档 HEAD）：`9e77fa693f8db57664074bdca56cc73c0a78b58c`
- 父 Tree：`aebf87d472da8427e669c53f24a6b1ed2e1fb3e2`
- 已验收产品源码锚点：`fb91248c17a4f4a0fb78cd482407b02d096b042e`，Tree `181960c9c517259b732ed0f6545e803bfdab325d`
- 本次报告提交的 Commit/Tree/Parent 与 Bundle SHA-256 在最终交付回执中记录。
- V1 `main`/`src` 未修改；未调用 Computer Use，未访问正式数据库、真实私人目录或系统剪贴板。

**云端源码施工：COMPLETE。Batch 02：仍待 Windows 验收与最终回归。** 本次确认 14 项 REM 对应功能和测试节点均已存在于指定源码基线；没有新产品代码缺口需要重施工。以前的回归只作为历史证据，不代替本次源码快照验证。程序回归 PASS 也不代表真实 Windows GUI 或全部产品要求 PASS。

## 14 项 REM 实现与验证状态

“既有结果”指交接资料记录的历史 Windows 定向运行，不计为本次云端运行。本次验证状态统一为 **NOT_RUN**：云端是 Linux / Python 3.12.14，EE01 `verify product_realuse13` 和 `verify product_realuse09` 均在预检阶段以 `dependency_missing` 退出、收集数 0（Run ID 分别为 `20261128T133907452983Z`、`20261128T135724042098Z`）。运行器锁定 pytest 7.4.4、PySide6 6.8.3，并要求 Windows 运行时变量。没有直接调用 pytest、没有把环境变量伪装成 Windows，也没有修改安全断言。原始 29 范围最终回归未执行。

| 责任 | 基线已有实现与定向覆盖 | 既有运行记录（历史） | 本次状态 / 保留边界 |
|---|---|---|---|
| REM-007 | `automation_rule_lab.py`、`workflow_center_lab.py`、`workflow_manual_run.py` 持久化来源与版本身份；审批拒绝/过期、撤权/改版、WorkerFileLock、CoordinationService 准入和显式只读恢复由 `test_product_realuse13.py` 覆盖。恢复候选不会自行启动。 | `product_realuse13` 22 PASS，Run `20261128T105217935825Z`（交接记录）。 | NOT_RUN。当前 runner 在依赖预检阶段阻断；UNKNOWN 仍只读核验，禁止自动重试。 |
| REM-014 | `scenario_insight_lab.py` / `scenario_insight_bridge.py` 与 `CoordinationPage.qml` 提供只读任务、事件、权限审计、审批统计、类型/状态筛选、P0/P1/P2 队列、并发上限/暂缓原因及设备告警确认/静默；`test_product_realuse14.py` 检查隔离 SQLite 与页面控件。 | `product_realuse14` 9 PASS，Run `20261128T120749555902Z`（交接记录）。 | NOT_RUN。当前快照未重跑；不触碰正式数据库。 |
| REM-015 | `application_catalog.py`、`application_direct_launch.py`、`application_launch_preview.py` 与 `AppsPage.qml` 分离登记、逐次授权、预览、执行和进程回读；测试覆盖取消、失败、快速退出和 UNKNOWN。 | `product_realuse02` 8 PASS，Run `20261128T033328042028Z`；`product_realuse02_fix01` 6 PASS，Run `20261128T033408095999Z`。 | NOT_RUN。仅使用合成目标；真实 Windows UI 和用户第三方应用保留本机验收。 |
| REM-016 | `workspace_core.py`、`workspace_execution_lab.py` 支持多工作空间及应用/获准目录混排、逐项身份/授权核验、顺序执行、未开始项取消和部分结果；混排 SQLite 事实由 `test_product_realuse04.py` 覆盖，多应用持久化由 `test_product_realuse03.py` 覆盖。 | `product_realuse03` 9 PASS，Run `20261128T033604703569Z`；`product_realuse04` 9 PASS，Run `20261128T033828135557Z`。 | NOT_RUN。目录入口不扩大搜索、写入或授权范围。 |
| REM-017 | `automation_persistent_schedule.py`、`automation_once_schedule.py`、`device_monitor.py` 接入 Daily/Weekly 去重、错过时间/时区失效及 V1 设备事件；待确认工作空间计划保持未授权。 | `product_realuse13` 22 PASS，Run `20261128T105217935825Z`；旧快照 `function_closure05` 15 PASS，Run `20261128T033249981333Z`。 | NOT_RUN。操作系统通知没有证据，不宣称接通；DST/重启实际回归留本机。 |
| REM-018 | `workflow_center_lab.py` 接入 V1 `notification` / `record_event` 本地活动和两套离线示例；工作流步骤仍由 V1 定义验证。`WorkflowCenterPage.qml` 明示本地提醒不发送系统通知。 | `product_realuse13` 22 PASS，Run `20261128T105217935825Z`；旧快照 `product_realuse12` 11 PASS，Run `20261128T034043009203Z`。 | NOT_RUN。任意脚本及未经完整权限/恢复合同验证的文件整理步骤保持不可用。 |
| REM-019 | `personal_knowledge_lab.py` / `PersonalKnowledgePage.qml` 要求独立目录搜索权、正文权、文件身份与每次打开确认；测试覆盖撤权、缓存清理、身份替换和原件打开。 | 旧快照 `product_realuse07` 15 PASS，Run `20261128T033935622447Z`。 | NOT_RUN。剪贴板只形成私有草稿；Windows 文件关联打开留本机验收。 |
| REM-020 | `personal_skill_lab.py` 基于 V1 `validate_definition()` 支持 2—8 步；生成 V1 配置默认停用、未授权。`test_product_realuse08.py`、`test_skill_core02.py` 覆盖持久化、版本冲突、排序与非法类型。 | 旧快照 `product_realuse08` 9 PASS，Run `20261128T033947945167Z`。 | NOT_RUN。技能生成本身不取得执行授权，不自动执行。 |
| REM-021 | `command_navigation.py`、`ui_feature_commands.py`、`CommandNavigationBridge` 提供 Ctrl+K、审核过的中文入口与确定性路由；`test_product_realuse10.py` 验证快速控制调用既有协调偏好服务且导航无执行副作用。 | `product_realuse10` 12 PASS，Run `20261128T121655760993Z`（交接记录）。 | NOT_RUN。Shift+数字输入法和真实桌面键盘验收留本机。 |
| REM-022 | `scenario_insight_bridge.py` 订阅工作流、自动化和设备业务事件，用单次计时器至少节流 5 秒、无轮询；洞察提供结论/依据/时效/限制/安全下一步及独立预览，`CoordinationPage.qml` 重新核验来源。 | `product_realuse14` 9 PASS，Run `20261128T120749555902Z`（交接记录）。 | NOT_RUN。事件过期、来源失效和真实交互验收留本机；洞察不授权、不自动执行。 |
| REM-023 | `file_search.py` / `FilesPage.qml` 提供大小、UTC 修改时间和扩展名建议；获准目录定位先核权限，`file_rename_preview.py` 只保存预览规则，不真实重命名。 | 旧快照 `product_realuse06` 8 PASS / 1 SKIP，Run `20261128T033928743822Z`。 | NOT_RUN。历史 symlink SKIP 保留；Explorer 路径及重解析点行为留 Windows，FILE-CORE03 继续 LOCKED。 |
| REM-026 | `favorites.py` 迁移 V1 应用/目录收藏并持续核验目标权限与身份；快捷键由 `settings_preferences.py` 的应用内 Qt 序列处理，`product_realuse10` 覆盖收藏和快捷入口。 | `product_realuse10` 12 PASS，Run `20261128T121655760993Z`（交接记录）。 | NOT_RUN。中文输入法及真实桌面键码留本机；过期收藏只标记/移除，不恢复授权。 |
| REM-027 | `settings_preferences.py`、`device_monitor_preferences.py`、`CoordinationPage.qml` 提供九类搜索、数据目录只读状态、设备间隔及暂停/勿扰服务同步和局部默认值。 | `product_realuse10` 12 PASS，Run `20261128T121655760993Z`（交接记录）。 | NOT_RUN。服务状态不明时保留 UNKNOWN；不重置业务数据。 |
| REM-028 | 本分支在 `DeviceSelfCheckPanel.qml` 中明确标记“本机完整健康报告”和“脱敏分享诊断包”。ZIP 由固定字段白名单生成；HTML 汇总完整可读范围内的趋势与健康状态（最多 5,000 条样本、10,000 条事件、500 条健康记录、5,000 条笔记），不导出原始笔记正文、型号、序列号、路径或日志。`device_core04.py` 支持用户选址、独占新建、内容回读和覆盖拒绝；在既有获准节点 `product_realuse09::test_user_selected_report_exports_are_exclusive_and_do_not_create_lab_output` 增加文案断言，不增加节点数。 | 旧快照 `product_realuse09` 9 PASS，Run `20261128T034028667922Z`（不含本次文案断言）。 | NOT_RUN。真实保存路径对话框及新增断言待 Windows 验收；不自动上传。 |

所有“旧快照”结果只保留作交接证据，不能替代本次未执行的批准范围运行。当前云端没有删除、改写或增加批准节点；五个 `static_only` 范围仍锁定。Windows 原生验收和 29 个 approved 范围最终完整回归集中留待本机执行。

两次预检的 JSON 与日志均外置于 `/workspace/scratch/final_batch02_ee01/`。`product_realuse13` summary SHA-256：`9c4397d2a57cb19fad708fe2d97602e79f5850c90486d4436efae7b3d2144240`；`product_realuse09` summary SHA-256：`2e0b339f19844e3f7b1f1bc0fe11fef11b2bcdfaef9c732799b1217e8bd5e67e`；两份 preflight log 的 SHA-256 均为 `173e3671fc84709c1bbf92eaa50f5900c8663f02ebb1f1237dfeef934ab7d49c`。这些文件记录的是预检阻断，不含 pytest 运行结果。

## 需求与整改责任映射

总控已恢复以上14项 REM 的完整施工要求。逐项实现状态、真实证据及云端后续责任见 [`FINAL_BATCH02_CLOUD_HANDOFF.md`](FINAL_BATCH02_CLOUD_HANDOFF.md)；不得再以旧快照中“缺少原始 REM 标题”为由省略逐项映射。

> 以下 A/B/C 说明是总控接受早期五项新增功能时的范围快照。较新进展和每项 REM 的后续缺口以云端接手说明为准；禁止把本段未更新的“未新增”表述当作当前源码状态。

### A｜应用、工作空间及全局协调：历史快照（PARTIAL）

- 应用登记/启动、目标身份、一次性授权和工作空间执行沿用 REALUSE01—05 的 V1 服务链与既有安全门。本批没有扩大目标类型或窗口权限；`product_realuse01`—`05` 回归通过，但没有启动真实用户应用或做 Windows 可见窗口验收。
- 多应用工作空间及持久恢复沿用 REALUSE03/04。剪贴板、收藏与工作空间的完整对象关联不是本批新增且尚未形成新的端到端证据；部分失败、UNKNOWN 和外部应用生命周期继续使用原有结果合同。
- **新增统一任务历史视图**：`ScenarioInsightLabAdapter`/`ScenarioInsightBridge` 从 V1 `TaskService`、SQLite 事件及权限审计读取有界历史；仅返回允许字段，不写入业务事实、不暴露路径和正文。矛盾状态降为需核查。`test_unified_task_history_is_read_only_redacted_and_flags_inconsistent_rows` 验证只读、脱敏及不一致记录。完整 43 个页面的统一历史覆盖及可见 GUI 未验。

### B｜自动化、工作流与跨模块执行：历史快照（PARTIAL）

- `FUNCTION-CLOSURE01—05`、`REALUSE11—13` 的已有配置、显式手动/一次性规则、来源校验、工作流执行与 UNKNOWN 恢复没有重建，本批最终回归通过相应范围。
- 本批没有新增周期调度、设备事件触发、通知、跨模块工作流动作或新的执行消费者。每日/每周规则、设备事件、通知等能力不得据本报告宣称已接入；自动化仍不绕过独立授权、审批或对应执行门。
- 技能调用继续使用已有注册、权限检查和业务服务；本批没有加入通用脚本执行或扩展 FILE-CORE03 权限。

### C｜文件、资料、快捷入口及情境能力：历史快照（部分完成）

| 子项 | 本批结果 | 边界 |
|---|---|---|
| C1 文件管理 | 新增最小/最大文件大小和修改时间 UTC 起止筛选，接入现有搜索 Bridge 与页面；输入校验、边界匹配、筛选及源文件不变由 `test_search_applies_size_and_utc_modified_time_filters_without_source_changes` 覆盖。 | 文件整理建议、持久化批量重命名规则和真实重命名没有在本批扩展；`FILE-CORE03` 继续 `LOCKED`。资源管理器/真实窗口定位不在本批可见验收内。 |
| C2 剪贴板与私人资料 | 新增显式“导入为闪记草稿”：只接收用户已经主动读取并展示的内存快照，写入前仍须经过闪记预览/确认；导入动作本身不保存笔记、不索引文件。隔离 SQLite/V1 服务测试确认正文在确认前只是私人草稿，实际保存后只进入私人数据库。 | 不监听剪贴板、不自动保存正文、不访问真实剪贴板；目录来源关联及撤权缓存联动未新增。 |
| C3 搜索与快速控制 | Ctrl+K 继续使用既有确定性导航；本批新增应用内 `Ctrl+Shift+Space` 打开快速控制，暂停/免打扰写入既有协调偏好服务，设置页面保留该键位供快速控制独占。 | 不注册全局热键，不启动系统级监听；搜索全部对象和 43 项中文入口的完整映射没有在本批扩展。 |
| C4 收藏与设置 | 继承 Batch 01 的持久收藏与偏好服务；本批只为快捷控制保留快捷键冲突边界。 | 本批没有新增设置分类搜索、目录收藏或完整迁移/状态整合。 |
| C5 情境与主动洞察 | 扩展固定 V1 条件字段的多条件编辑、去重、添加/移除、保存版本、重开回读及 dirty 草稿保护；不接受自由表达式。测试覆盖至少两个条件的保存与恢复。 | 仍是有限、确定性的 V1 条件；没有新增事件驱动引擎、去抖或高频轮询，也没有重做五段解释 UI。建议不自动执行。 |
| C6 诊断与报告 | 延续既有本地诊断事实/解释能力；本批新任务历史只读展示 V1 事实。 | 本批未实现用户选择导出位置的完整分享报告流程；不会自动上传。 |

## 真实业务证据与安全边界

本批新功能的关键测试通过现有服务和隔离 SQLite/合成数据验证：文件筛选不修改来源；剪贴板导入先形成私有草稿；快速控制调用既有偏好服务；任务历史从 V1 事实只读生成且脱敏；多条件情境卡由 V1 `ScenarioService` 持久化并回读。测试未使用正式用户数据库、用户目录、真实剪贴板或真实应用目标。

运行证据中的独立副本 `product-realuse01-launch-facts-batch02-run-20261128.json` 保留了 REALUSE01 合成目标真实进程及 SQLite 回读结果；`product-realuse09-performance-batch02-run-20261128.json` 保留单次只读采样记录。两者是回归过程中产生的合成/既有范围证据，不作为本批新增能力，也不作性能优化结论。原跟踪的 REALUSE01/09 测试产物已恢复为父提交字节。

## EE01 安全清单及回归

- 父批准清单 1,345 个节点逐项保留：程序比较为 0 删除、0 改写身份；仅增加以下 5 个精确节点。总库存 `1,345 → 1,350`，29 个批准范围仍为 29、批准节点 `343 → 348`，五个 `static_only` 范围仍锁定。最终执行时 348 个获准节点中 346 PASS、2 个历史 SKIP、0 FAIL、0 ERROR。
- 新增节点：
  - `product_realuse06::test_search_applies_size_and_utc_modified_time_filters_without_source_changes`
  - `product_realuse07::test_explicit_clipboard_import_becomes_private_note_draft_before_confirmed_save`
  - `product_realuse10::test_quick_control_shortcut_and_coordination_controls_use_existing_preference_service`
  - `product_realuse14::test_unified_task_history_is_read_only_redacted_and_flags_inconsistent_rows`
  - `product_realuse14::test_scenario_editor_saves_multiple_fixed_conditions_and_restores_them`
- 未执行 `v2_full`、`knowledge`、`app_security`、`v1_safe`、`v09_safe`。每个已执行范围均通过 EE01 命名入口收集、检查精确节点及源码摘要后执行；未使用任意 pytest 参数。
- 隔离环境：Python 3.12.4、pytest 7.4.4、PySide6 6.8.3，Qt offscreen。测试用独立短临时目录，未修改系统策略。
- 初次完整执行出现 4 个失败范围：GUI-01 是既有源码 digest 断言仍引用旧版 `App.qml`；FC03/04/05 在本机默认过长 TEMP 下出现 `FileNotFoundError`，并有 `WinError 32` 清理警告。源身份断言已更新为当前 App 源码摘要；使用短临时路径后，在不改业务断言、不跳过节点的情况下三项各自重跑通过，随后完成最终 29 范围运行。原始 RED 与恢复 GREEN 的日志和 JSON 摘要均保留。
- 两个既有 SKIP：Core01 的 Windows 账户无创建符号链接能力；REALUSE06 的目录重解析点测试同样因系统不允许创建符号链接而 SKIP。未变更策略、未删除断言。

最终运行的每个命名范围都有 collect 日志、run 原始日志和 JSON 摘要，位于 `v2/tools/evidence/`，Run ID 如下。全部 111 个运行文件及两个复制保留的合成事实/性能文件由同目录 `FINAL_BATCH02_SHA256SUMS.txt` 校验：

| 范围 | 最终结果 | Run ID |
|---|---:|---|
| `efficiency_smoke` | 15 PASS | `20261128T033122770882Z` |
| `skill_core01` | 19 PASS / 1 SKIP | `20261128T033125334309Z` |
| `skill_core02` | 21 PASS | `20261128T033137205180Z` |
| `skill_visible_fix01` | 6 PASS | `20261128T033146978758Z` |
| `gui_closure01` | 12 PASS | `20261128T033153760927Z` |
| `gui_closure02` | 15 PASS | `20261128T033157605821Z` |
| `gui_closure03` | 10 PASS | `20261128T033212857165Z` |
| `gui_closure04` | 13 PASS | `20261128T033216794647Z` |
| `function_closure01` | 12 PASS | `20261128T033222815570Z` |
| `function_closure02` | 17 PASS | `20261128T033227184037Z` |
| `function_closure03` | 20 PASS | `20261128T033234802893Z` |
| `function_closure04` | 18 PASS | `20261128T033244279630Z` |
| `function_closure05` | 15 PASS | `20261128T033249981333Z` |
| `product_realuse01` | 7 PASS | `20261128T033257859569Z` |
| `product_realuse02` | 8 PASS | `20261128T033328042028Z` |
| `product_realuse02_fix01` | 6 PASS | `20261128T033408095999Z` |
| `product_realuse03` | 9 PASS | `20261128T033604703569Z` |
| `product_realuse04` | 9 PASS | `20261128T033828135557Z` |
| `product_realuse05` | 7 PASS | `20261128T033922388833Z` |
| `product_realuse06` | 8 PASS / 1 SKIP | `20261128T033928743822Z` |
| `product_realuse07` | 15 PASS | `20261128T033935622447Z` |
| `product_realuse08` | 9 PASS | `20261128T033947945167Z` |
| `product_realuse09` | 9 PASS | `20261128T034028667922Z` |
| `product_realuse10` | 11 PASS | `20261128T034033299804Z` |
| `product_realuse11` | 17 PASS | `20261128T034037177249Z` |
| `product_realuse12` | 11 PASS | `20261128T034043009203Z` |
| `product_realuse13` | 8 PASS | `20261128T034103161192Z` |
| `product_realuse14` | 8 PASS | `20261128T034119434183Z` |
| `final_batch01` | 11 PASS | `20261128T034126778915Z` |

额外保留初次 RED 的 4 个运行及相同范围恢复后的 4 个 GREEN 运行的原始日志、收集日志与摘要。其余 472 个本日中间调试产物移出仓库至本地独立归档，不影响被保留的运行证据。

## 工程验证、文件与状态

最终 `compileall` 退出码 0；对源码、报告、清单及其他非日志文件执行的 `git diff --check` 退出码 0。原始 pytest `.log` 保持逐字保留，其中框架输出含行尾空格；未为通过空白检查而改写日志。Approved 范围的 29 个源码清单校验无普通来源 SHA 漂移；运行器按 EE01 约定规范化自身摘要，期望/实测均为 `17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534`。`approved_nodes.json` 与 `test_scopes.json` 的嵌入哈希均相符。稳定 UI 矩阵当前及父版本均为 43 项；本批未删除或重命名稳定 ID。改动仅涉及 `v2/app/`、`v2/tools/`、本报告及相应证据文件；没有修改 `src/`、V1 测试、正式数据库或 `main`。

EE01 清单 SHA-256（本分支）：`approved_nodes.json` `591b24d50351593ede640e88344a38d9f3dcf89df1e0e74e4216bd57b83e0d79`；`test_scopes.json` `392107defe23c71117c326488787cb16553eeea026596d78715161dc6c650dfe`；运行器范围清单规范摘要 `17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534`。本次只刷新 REM-028 已有批准范围的源码摘要；批准节点 ID、数量和 `static_only` 状态未改变。源码 SHA 与运行时摘要见各 EE01 JSON 摘要。

- MMLR Model：本批变更的 V1 服务和隔离数据库事实有定向程序测试；未覆盖的服务维持原能力状态。
- MMLR Material：沿用既有 QML 页面、Bridge 与偏好/服务结构，未做全站视觉改造。
- MMLR Lighting：结果可区分筛选、导入草稿与保存、偏好控制、历史不一致和 UNKNOWN；敏感正文未写入普通审计。
- MMLR Rendering：offscreen 程序性证据；真实 Windows GUI、双尺寸、DPI、鼠标/键盘验收 `NOT_RUN`。

## 遗留及回退

- **PARTIAL**：A/B/C 的未完成明细见本报告各组；未实现的跨模块动作、周期/设备事件调度、通用执行、文件真实重命名、分享报告、完整 43 项快捷搜索映射等不因回归通过而销账。
- FILE-CORE03 `LOCKED`，V03B `UNRESOLVED`，REM-005 `MITIGATED`；`v09_safe` 外部来源未验证事项继续保留。
- 没有真实 Windows GUI、正式用户数据或剪贴板实测；不宣称该批整体产品或日常生产使用 PASS。
- 回退锚点：父 Commit `9e77fa693f8db57664074bdca56cc73c0a78b58c` / Tree `aebf87d472da8427e669c53f24a6b1ed2e1fb3e2`。回退时恢复该提交，不改写历史。
- 最终源码 Commit/Tree/Parent、Bundle SHA-256 和本地交付位置在报告提交后的交付回执中给出；不会推送 GitHub。
