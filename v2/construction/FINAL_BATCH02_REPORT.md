# FINAL-BATCH02 施工报告

## 交付身份与结论

- 分支：`v2-final-batch02`
- 施工父提交（归档 HEAD）：`9e77fa693f8db57664074bdca56cc73c0a78b58c`
- 父 Tree：`aebf87d472da8427e669c53f24a6b1ed2e1fb3e2`
- 已验收产品源码锚点：`fb91248c17a4f4a0fb78cd482407b02d096b042e`，Tree `181960c9c517259b732ed0f6545e803bfdab325d`
- 最终报告所随提交的 Commit/Tree/Parent：以本报告提交后的交付回执为准；不推送远端。
- V1 `main`/`src` 未修改；未调用 Computer Use，未访问正式数据库、真实私人目录或系统剪贴板。

**批次结论：PARTIAL。** 批次新增的五条可验证功能链及获准的 29 个回归范围通过；A/B/C 中其余未在本批改动的产品责任仍按下表登记，不以继承测试或页面存在冒领完成。程序回归 PASS 不代表真实 Windows GUI 或全部产品要求 PASS。

## 需求与整改责任映射

本地归档基线包含 43 项 UI 矩阵和既有各模块报告，但没有本批列出的 PRODUCT-AUDIT01 的 14 个 REM 编号与原始逐项标题/验收条件对照表。因此不猜测每个编号所代表的具体缺陷；14 个 ID 均纳入本批责任清点，以下按施工令明确给出的 A/B/C 工作包报告实际覆盖。若总控持有 REM 原矩阵，应以其标题补充逐 ID 归属。

| 整改 ID | 本批处置 | 可核实的对应关系 |
|---|---|---|
| REM-007 | PARTIAL（未单独销项） | 纳入本批 A/B/C 总体范围；原始逐项标题未随本地基线提供，见下方三组按功能范围的交付状态。 |
| REM-014 | PARTIAL（未单独销项） | 同上；不猜测其与某一具体子项的一对一关系。 |
| REM-015 | PARTIAL（未单独销项） | 同上。 |
| REM-016 | PARTIAL（未单独销项） | 同上。 |
| REM-017 | PARTIAL（未单独销项） | 同上。 |
| REM-018 | PARTIAL（未单独销项） | 同上。 |
| REM-019 | PARTIAL（未单独销项） | 同上。 |
| REM-020 | PARTIAL（未单独销项） | 同上。 |
| REM-021 | PARTIAL（未单独销项） | 同上。 |
| REM-022 | PARTIAL（未单独销项） | 同上。 |
| REM-023 | PARTIAL（未单独销项） | 同上。 |
| REM-026 | PARTIAL（未单独销项） | 同上。 |
| REM-027 | PARTIAL（未单独销项） | 同上。 |
| REM-028 | PARTIAL（未单独销项） | 同上。 |

### A｜应用、工作空间及全局协调：PARTIAL

- 应用登记/启动、目标身份、一次性授权和工作空间执行沿用 REALUSE01—05 的 V1 服务链与既有安全门。本批没有扩大目标类型或窗口权限；`product_realuse01`—`05` 回归通过，但没有启动真实用户应用或做 Windows 可见窗口验收。
- 多应用工作空间及持久恢复沿用 REALUSE03/04。剪贴板、收藏与工作空间的完整对象关联不是本批新增且尚未形成新的端到端证据；部分失败、UNKNOWN 和外部应用生命周期继续使用原有结果合同。
- **新增统一任务历史视图**：`ScenarioInsightLabAdapter`/`ScenarioInsightBridge` 从 V1 `TaskService`、SQLite 事件及权限审计读取有界历史；仅返回允许字段，不写入业务事实、不暴露路径和正文。矛盾状态降为需核查。`test_unified_task_history_is_read_only_redacted_and_flags_inconsistent_rows` 验证只读、脱敏及不一致记录。完整 43 个页面的统一历史覆盖及可见 GUI 未验。

### B｜自动化、工作流与跨模块执行：PARTIAL

- `FUNCTION-CLOSURE01—05`、`REALUSE11—13` 的已有配置、显式手动/一次性规则、来源校验、工作流执行与 UNKNOWN 恢复没有重建，本批最终回归通过相应范围。
- 本批没有新增周期调度、设备事件触发、通知、跨模块工作流动作或新的执行消费者。每日/每周规则、设备事件、通知等能力不得据本报告宣称已接入；自动化仍不绕过独立授权、审批或对应执行门。
- 技能调用继续使用已有注册、权限检查和业务服务；本批没有加入通用脚本执行或扩展 FILE-CORE03 权限。

### C｜文件、资料、快捷入口及情境能力：部分完成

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

EE01 清单 SHA-256：`approved_nodes.json` `db5780c3be05f1604ba2865ef4cad170b99c54957cce05c655a9c1378053516b`；`test_scopes.json` `a8162f72abba9d0c9b31c651e727c8ae44759a8385931b11f6d1712bcf880882`；运行器范围清单规范摘要 `17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534`。源码 SHA 与运行时摘要见各 EE01 JSON 摘要。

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