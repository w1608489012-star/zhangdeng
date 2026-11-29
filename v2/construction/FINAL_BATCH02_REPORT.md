# FINAL-BATCH02｜本机集中收尾报告

> 本报告保留 FIX01 前完整回归快照，并追加本轮 FIX01 的权威增量结果。FIX01 前完整 29 范围回归针对源码 commit `57fd4cee516ddea4333c436f31ee0bc01a4634fd`；本轮只对受影响范围定向运行，未把历史全量结果冒称为 FIX01 后回归。原始报告、RED/GREEN 和失败记录均保留。

## FIX01 前本机收尾快照（历史）

**历史全量回归：PASS；FIX01 后定向回归：PASS；产品责任收口：PARTIAL。** FIX01 前源码 `57fd4cee…` 的完整 29 范围结果为 366 PASS、2 个既有 Windows 符号链接 SKIP、0 FAIL、0 ERROR。本轮最终候选仅运行5个受影响范围：67 PASS、0 FAIL、0 SKIP、0 ERROR；没有重跑完整29范围。因此全量结果仍是历史基线证据，不能视为 FIX01 后完整回归。产品责任状态以本报告末尾的 FIX01 增量表为准。

- 分支：v2-final-batch02。
- FIX01 前最近一次完整回归源码：commit 57fd4cee516ddea4333c436f31ee0bc01a4634fd，tree 87982ffddab2b9e67cc41dfb327e1954717fdeb5，parent 311b4236e5a0038f739513eb21672176f2861a03。FIX01 增量的当前源码与报告身份见本报告末尾及交付回执。
- 报告提交是上述已测源码提交的文档子提交；准确 Commit、Tree、Parent 在本次交付回执中提供。
- Batch 02 归档基线：commit 9e77fa693f8db57664074bdca56cc73c0a78b58c，tree aebf87d472da8427e669c53f24a6b1ed2e1fb3e2。
- 云端交付身份：cloud/final-batch02-rem-completion，commit 715b1f8943444944d4032b449a9b837162d510a5，tree d58036a57827908230f222cc01a32f88da621cee。其源码增量通过本地独立提交接入；本报告不把该云端 SHA 冒称为当前最终本地 SHA。
- 本次未推送、未合并、未发布；未启动 Batch 03。

## 云端成果、本机修复及源码核验

云端交付报告与交接清单已逐项核读。接入时将关键文件与云端远端 Blob 身份比对；本地接入提交为 7bf5d6ed0b017fcab1d00601aa9c0d47af8d1666（parent cc513415065d214fbdb23d83e09822b4b2d0cbc2）。后续本机修复均在该成果之上增量提交，没有重建工程或改写历史。

本机实际发现并处理的回归：

1. 个人技能工作流模板编辑路径缺少 copy 导入，触发 NameError。补齐导入并保留 V1 校验与编辑路径。
2. WorkspaceExecutionLabAdapter 对已确认退出的隔离进程仍返回“状态未知”，阻断合法关闭。改为以进程退出码确认已退出；竞态读回不确定时仍保持 fail-closed。
3. GUI-01、技能页面和若干相关范围的固定源码 pin 已落后于云端实际源码。逐项将精确 pin 更新到核验后的源码身份；没有改写或删除测试断言。
4. 最终首轮全量执行暴露 final_batch01 的安全插件把主程序信任哈希固定在旧值。探针命令、参数、cwd、环境差异、超时、无 Shell 约束及受信任路径均保持原样；只把主程序 SHA 更新为当前已核验文件 SHA，并同步清单与 Runner 固定清单 SHA。探针只导入主程序、输出固定文字并在创建 Qt 应用前返回，不启动功能、窗口或任务。
5. 测试清单与执行器身份更新后，批准节点数组没有变更，未扩大任何范围。

最终身份摘要：

- main.py SHA-256：c7b3eed622a29b347ee88518bd3e80336d914e904cafd6b0e2ac3cca75d50444。
- 安全插件 SHA-256：0c6d45298c685cef8581523fb03aa5804fcc40281c7e5856e854d40adfe70b0a。
- EE01 test_scopes.json SHA-256：0bc1eed3410ce56b0ca10b1121d1fec72266a5cc93321816bba9f1c4cbab42b3。
- approved_nodes.json SHA-256：591b24d50351593ede640e88344a38d9f3dcf89df1e0e74e4216bd57b83e0d79。
- test_runner.py 原始 SHA-256：a2f7ed892ca980574788144e8c56836c177d4af84f150080549d7e9ec4ac68a0；清单记录的规范化 Runner SHA 保持 17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534。
- V1、main、src/ 和原有 V1 测试未修改。

## FIX01 前 EE01 全量执行快照（历史）

当时清单有34个范围（29 approved、5 static_only），稳定节点身份共1,370个，29个 approved 范围共368个节点。这是 FIX01 前快照，不是当前清单数量。新增25项的来源按 Git 历史核正为：`03fb12c` 新增5项，`34f6911` 新增20项，云端施工提交新增0项。5个 static_only 范围本次均未运行。该次完整29范围通过 Runner 的源码、清单、依赖、插件及节点收集检查；其结果仅绑定上述 FIX01 前源码。

执行环境为隔离 Python 3.12.4、pytest 7.4.4、PySide6 6.8.3；Qt 自动测试使用 offscreen，插件自动加载关闭。短 TEMP/TMP 仅在本次测试进程内设置。没有调用 Computer Use，也没有进行真实 Windows 可见 GUI、DPI、系统剪贴板或真实资源管理器验收。

最终 29 范围运行如下：

| 范围 | 节点 | 结果 | 耗时 | EE01 Run ID |
|---|---:|---|---:|---|
| efficiency_smoke | 15 | 15 PASS / 0 FAIL / 0 SKIP / 0 ERROR | 2.293 s | 20261128T233632000764Z |
| final_batch01 | 11 | 11 PASS / 0 FAIL / 0 SKIP / 0 ERROR | 7.805 s | 20261128T233634382904Z |
| function_closure01 | 12 | 12 PASS / 0 FAIL / 0 SKIP / 0 ERROR | 4.26 s | 20261128T233642255912Z |
| function_closure02 | 17 | 17 PASS / 0 FAIL / 0 SKIP / 0 ERROR | 7.967 s | 20261128T233646567783Z |
| function_closure03 | 20 | 20 PASS / 0 FAIL / 0 SKIP / 0 ERROR | 9.647 s | 20261128T233654566943Z |
| function_closure04 | 18 | 18 PASS / 0 FAIL / 0 SKIP / 0 ERROR | 5.872 s | 20261128T233704291897Z |
| function_closure05 | 15 | 15 PASS / 0 FAIL / 0 SKIP / 0 ERROR | 7.773 s | 20261128T233710187097Z |
| gui_closure01 | 12 | 12 PASS / 0 FAIL / 0 SKIP / 0 ERROR | 3.909 s | 20261128T233717999127Z |
| gui_closure02 | 15 | 15 PASS / 0 FAIL / 0 SKIP / 0 ERROR | 14.237 s | 20261128T233721924933Z |
| gui_closure03 | 10 | 10 PASS / 0 FAIL / 0 SKIP / 0 ERROR | 3.46 s | 20261128T233736173725Z |
| gui_closure04 | 13 | 13 PASS / 0 FAIL / 0 SKIP / 0 ERROR | 5.418 s | 20261128T233739665148Z |
| product_realuse01 | 7 | 7 PASS / 0 FAIL / 0 SKIP / 0 ERROR | 29.91 s | 20261128T233745114525Z |
| product_realuse02 | 8 | 8 PASS / 0 FAIL / 0 SKIP / 0 ERROR | 63.761 s | 20261128T233815055426Z |
| product_realuse02_fix01 | 6 | 6 PASS / 0 FAIL / 0 SKIP / 0 ERROR | 115.613 s | 20261128T233918873538Z |
| product_realuse03 | 9 | 9 PASS / 0 FAIL / 0 SKIP / 0 ERROR | 151.17 s | 20261128T234114479743Z |
| product_realuse04 | 9 | 9 PASS / 0 FAIL / 0 SKIP / 0 ERROR | 119.271 s | 20261128T234345675723Z |
| product_realuse05 | 7 | 7 PASS / 0 FAIL / 0 SKIP / 0 ERROR | 6.175 s | 20261128T234544999796Z |
| product_realuse06 | 9 | 8 PASS / 0 FAIL / 1 SKIP / 0 ERROR | 6.873 s | 20261128T234551204207Z |
| product_realuse07 | 17 | 17 PASS / 0 FAIL / 0 SKIP / 0 ERROR | 16.205 s | 20261128T234558116224Z |
| product_realuse08 | 10 | 10 PASS / 0 FAIL / 0 SKIP / 0 ERROR | 41.518 s | 20261128T234614353762Z |
| product_realuse09 | 10 | 10 PASS / 0 FAIL / 0 SKIP / 0 ERROR | 4.669 s | 20261128T234655909817Z |
| product_realuse10 | 12 | 12 PASS / 0 FAIL / 0 SKIP / 0 ERROR | 4.655 s | 20261128T234700634293Z |
| product_realuse11 | 17 | 17 PASS / 0 FAIL / 0 SKIP / 0 ERROR | 5.979 s | 20261128T234705322738Z |
| product_realuse12 | 11 | 11 PASS / 0 FAIL / 0 SKIP / 0 ERROR | 21.342 s | 20261128T234711317300Z |
| product_realuse13 | 22 | 22 PASS / 0 FAIL / 0 SKIP / 0 ERROR | 24.186 s | 20261128T234732697473Z |
| product_realuse14 | 9 | 9 PASS / 0 FAIL / 0 SKIP / 0 ERROR | 8.305 s | 20261128T234756926158Z |
| skill_core01 | 20 | 19 PASS / 0 FAIL / 1 SKIP / 0 ERROR | 10.629 s | 20261128T234805241524Z |
| skill_core02 | 21 | 21 PASS / 0 FAIL / 0 SKIP / 0 ERROR | 9.215 s | 20261128T234815908343Z |
| skill_visible_fix01 | 6 | 6 PASS / 0 FAIL / 0 SKIP / 0 ERROR | 6.387 s | 20261128T234825167332Z |

合计范围计时 718.5 秒。两项 SKIP 均为原有 symlink 权限限制，未调整系统策略：
- skill_core01：当前 Windows 账户无法创建测试符号链接。
- product_realuse06：当前 Windows 账户无法创建目录符号链接。
没有新增 SKIP。

RED→GREEN 证据：修正安全插件精确主程序 SHA 前，第一次最终回归中 final_batch01 为 10 PASS / 1 FAIL，失败点是插件拒绝该受审探针，进程尚未创建。修正后，EE01 verify final_batch01 返回 VERIFIED、11 节点；run final_batch01 为 11 PASS。随后对最终源码 commit 57fd4cee516ddea4333c436f31ee0bc01a4634fd 再运行完整 29 范围，结果为 29/29 PASS、366 PASS、2 SKIP、0 FAIL、0 ERROR。原 RED、修复前日志、定向 GREEN 和最终日志分别保留，未覆盖原始记录。

对 9e77fa6..57fd4ce 的非证据源码差异执行 git diff --check 通过；隔离 Python 执行 compileall -q v2/app 通过。历史证据目录中既有空白字符不规范的原始日志没有改写，whitespace 检查按要求排除运行证据路径。

完整最终证据在外置归档中：每个范围均有原始收集日志、原始执行日志、Runner JSON 摘要和控制台摘要，共 117 个文件；另有结构化 29 范围结果 JSON。每个证据集配有 SHA-256 清单，校验结果为 0 缺失、0 哈希不符。首轮 RED 和 pin 修复前后证据也单独保存。原有 608 项归档未变更；其既有清单 SHA-256 为 13b4bfb9b400c79f30aadaaf9d3f167eb8e24ab9c74f39497d983810b66c248e。

## FIX01 前 14 项 REM 合同状态快照（历史）

下表记录 FIX01 前的合同快照。“程序测试通过”不等于“产品合同完成”。本轮状态以文末“FIX01 最终状态”表为准。

| REM | 本次状态 | 已有实现与证据 | 未闭合责任 |
|---|---|---|---|
| REM-007 跨来源故障与恢复 | 程序 PASS | REALUSE13 的 22 节点检查覆盖拒绝、超时、审批等待期间版本/权限变化、锁竞争、协调器拒绝、重启只读恢复及 occurrence 去重；同时 FC03/04/05 回归分别 20/18/15 节点通过。 | 将六类恢复分别关联到归档的 SQLite/事件摘要供总控抽样；UNKNOWN 仍只读核验且不自动重试。 |
| REM-014 统一任务与权限审计、全局协调 | PARTIAL | REALUSE14 的 9 节点通过；有脱敏只读任务历史、协调优先级与设备告警操作。 | 任务、事件、权限、审批的完整跨源聚合与类型/状态筛选；并发上限和严重异常暂缓原因的端到端事实核验。 |
| REM-015 应用登记与独立启动 | 程序 PASS | REALUSE01/02/02-FIX01/03/04/05 共 46 个获准节点通过；只在合成目标上验证 V1 启动事实、权限及进程结果，不触及用户安装应用。 | 本次不做真实用户应用启动及可见 GUI；不据此宣称真实应用日常验收完成。 |
| REM-016 多工作空间 | PARTIAL | REALUSE03 与 REALUSE04 共 18 节点通过，覆盖工作空间持久化、目标顺序及重启读取。 | 应用/授权目录混排、取消尚未开始的后续入口及逐项部分结果仍需合同级验收。未发现工作空间自身持久化剪贴板对象关联；当前只是导航可达。 |
| REM-017 周期调度与事件联动 | PARTIAL | REALUSE13 的 22 节点覆盖 recurring occurrence 去重、V1 device_event 开始/解除、供电变化及待确认工作空间计划。 | DST、时区变化、错过日程与跨重启组合未完整实证。V1 notification 的真实合同是持久化应用内活动，不是 Windows 系统通知；没有新增系统通知。 |
| REM-018 工作流步骤 | PARTIAL | V1 workflow notification / record_event 本地活动在隔离服务与 SQLite 中核验，合法定义使用 V1 校验；自动化通知不会绕过工作空间审批。 | 文件及信息整理类步骤仍未接入；不同失败/取消组合及内置离线示例的 QML 全链交互没有完整端到端验收。 |
| REM-019 私人资料联动 | PARTIAL | REALUSE07 的 17 节点专项通过，其中 `test_explicit_clipboard_import_becomes_private_note_draft_before_confirmed_save` 验证显式读取后导入为闪记草稿、确认保存前无笔记写入，REALUSE07 的授权与来源身份检查也有程序证据。 | 在真实 Windows 文件关联/资源管理器上打开获准 TXT/MD/CSV 原件未执行；自动测试没有真实用户文件。 |
| REM-020 个人技能模板 | 程序 PASS | REALUSE08 的 10 节点及 Core01/Core02 回归通过；可变 2–8 步模板复用 V1 validate_definition，生成工作流保持默认停用且未授权。 | Windows 可见编辑器验收未执行；生成配置仍须遵守独立工作流授权，不等于运行。 |
| REM-021 快捷命令与快速控制 | PARTIAL | REALUSE10 12 节点通过；Ctrl+K 导航不隐式执行，应用内快捷控制偏好可保存，移位数字快捷键定向修复通过。 | V1 QuickCommand 全对象详情匹配和所有已登记对象/中文短语组合未完成完整矩阵；中文输入法桌面验收未运行。 |
| REM-022 情境与主动洞察 | PARTIAL | REALUSE14 的 9 节点通过，多条件情境卡、来源证据、只读洞察及安全导航有隔离数据库事实。 | 自动化/工作流/设备事件回调、至少 5 秒事件节流、五段解释字段的全路径交互尚未完整验证。 |
| REM-023 文件管理 | PARTIAL | REALUSE06 9 节点通过，名称/类型/大小/时间筛选、权限复核和重命名预览责任有程序测试；来源文件未被修改。 | 实际 Windows Explorer 定位未操作；重命名执行保持 FILE-CORE03 LOCKED；目录重解析点创建受权限限制的原有 SKIP 保留。 |
| REM-026 收藏与快捷键 | PARTIAL | REALUSE10 测试覆盖收藏持久化、排序/改名、工作空间/技能/应用/目录目标候选与偏好保存；V1 导入转换有适配器证据。 | 本次没有对真实 V1 迁移数据库做独立多会话回读；工作空间可被收藏，但没有证据证明收藏或剪贴板对象被持久绑定到某个工作空间。 |
| REM-027 设置中心 | PARTIAL | REALUSE10 的 12 节点覆盖九类设置搜索及真实偏好服务接线。 | 数据目录只读状态、采样间隔、协调暂停/勿扰与局部恢复默认对各模块状态的持续同步仍需逐项端到端验证。 |
| REM-028 诊断报告 | 程序 PASS | REALUSE09 的 10 节点验证本机完整 HTML 与脱敏 ZIP 分开、用户选择路径适配器、独占新建且拒绝覆盖；页面提示不上传。 | 真实 Windows 文件选择对话框和人工检查导出内容尚未执行；自动化使用合成诊断事实。 |

## FIX01 前重点合同裁定（历史快照）

- **工作空间与收藏/剪贴板：** FavoritesBridge 能将工作空间作为可收藏对象，Favorite 页面能够保存目标身份；但工作空间页没有持久化的剪贴板对象绑定，也没有证据显示剪贴板内容随工作空间恢复。因此“工作空间关联剪贴板/收藏对象”不宣称完成。
- **本地提醒与系统通知：** V1 automation 的 notification 生成持久化应用内活动；设备事件可合并成一条本地活动，且测试明确断言不发送桌面/系统通知。没有为了追求“通知”字样擅自引入 OS toast。
- **建议、授权、执行：** 自动化/情境触发、工作流排队、工作空间待确认和真实启动授权继续分离。未知结果不自动重试。
- **文件能力：** 搜索/定位/整理建议与重命名写入分离；本次不解除 FILE-CORE03。

## FIX01 前边界与剩余验收（历史快照）

- Windows 可见 GUI、真实屏幕尺寸/DPI、Windows 文件关联与资源管理器操作、中文输入法、正式用户应用、真实剪贴板与正式个人数据库均为 NOT_RUN。
- 真实生产档案迁移、长期性能和规模化运行不在本次自动化测试证明范围。
- V03B 保持 UNRESOLVED；FILE-CORE03 保持 LOCKED；REM-005 保持 MITIGATED。
- v09_safe 外部来源未验证；两项历史符号链接 SKIP 保留；五个 static_only 范围继续锁定。
- 43 个稳定 UI ID 清单未修改；未进行视觉重设计。
- 没有合并、发布、推送或启动 Batch 03。

## FIX01 前完整回归证据索引（历史快照）

本机外置归档路径：
D:\codex\handoff\final-batch02-local-closeout-20261129\evidence\

- 最终全回归：final-full-rerun/final-full-results.json，SHA256 清单：final-full-rerun/SHA256SUMS.json。
- 修复前 RED：final-full/final-full-results.json，SHA256 清单：final-full/SHA256SUMS.json。
- final_batch01 定向 RED/GREEN：guard-pin-redgreen/。
- 上一版报告完整副本：history/FINAL_BATCH02_REPORT_pre-local-closeout.md。
- 原有 608 项交接归档仍位于此前云端交接归档目录，未改动。
## FINAL-BATCH02-FIX01｜增量收口与最终状态

### 基线、范围与清单

- 分支：`v2-final-batch02`。本轮从文档子提交 `8a4e506972579b83eb5eadcca4cd406745c0edd2` 继续；其父为 FIX01 前产品源码提交 `57fd4cee516ddea4333c436f31ee0bc01a4634fd`。没有重建工程、覆盖历史或更改 V1/main。
- 已审 FIX01 前源码 Tree：`87982ffddab2b9e67cc41dfb327e1954717fdeb5`。
- 当前 EE01 清单有34个范围：29 approved、5 static_only。与本轮开始时 HEAD 的批准节点数组逐项比较，1,370 个旧身份全部保留，新增4项（`product_realuse03` +2、`product_realuse10` +1、`product_realuse13` +1），没有删除或改写节点身份；当前库存1,374项，approved节点372项。`test_scopes.json` 当前 SHA-256：`38d403d907aa461ea0d0f790963db25ea141d68beeecea47f8eb5c23e03faa61`。五个 static_only（`v2_full`、`knowledge`、`app_security`、`v1_safe`、`v09_safe`）未开放、未执行。
- 25项既有新增节点来源已更正：`03fb12c` 新增5项，`34f6911` 新增20项，云端施工新增0项。本轮另外新增4项，归属如上。
- 本轮未执行完整29范围回归。FIX01 前完整回归保持历史状态：366 PASS、2个既有 SKIP、0 FAIL、0 ERROR，源码为 `57fd4cee…`。当前候选只报告下列定向结果。

### A 类修复

| 项目 | 结果与证据 |
|---|---|
| A-01 工作流技能启停 | 移除 `workflow_center_lab.py` 初始化期间静默启用 `workflow.engine` 的行为，V1 `LocalStore.upsert_builtin_skill` 在重装配时保留用户的 disabled 状态。`product_realuse12` 验证新建初始注册、显式停用、适配器重新装配后仍停用，V1 `start_run` 拒绝且 `workflow_runs` 数量不变；`product_realuse13` 再验证自动化派发被停用技能状态阻断，没有运行/活动成功事实。独立重新启用工作流权限仍是单独操作；启用技能不自动授予工作流执行授权。 |
| A-02 运行中取消后续工作空间目标 | 接入 V1 `WorkspaceService.cancel(run_id)`，界面仅取消未开始的后续入口。`product_realuse03` 的合成双应用测试先核验首项目 `completed/process_confirmed_running=1`，再取消；第二项目为 `not_attempted`、无子任务。独立 SQLite 中 workspace run 和 task 均为 `cancelled`，包含 `workspace_run_cancelled` 事件及取消摘要。已提交的第一项外部进程没有被终止或标记为撤销。 |
| A-03 工作空间对象关联 | 新增 V2 关联存储并接入 Bridge/QML；保存收藏对象稳定身份、剪贴板转换类型/预设及快捷命令身份，支持重开、复制、解除、删除及对象失效。测试核实关联落入 `v2_workspace_associations`，工作空间复制时带关联，原收藏被撤销后标为不可用且可解除；没有改动冻结的 V1 `workspace_items`。剪贴板正文未保存，读取替身调用次数为0；关联不授予目标权限，也不触发启动、复制、清空或转换。 |
| A-04 动态快捷命令导航 | 复用 `NavigationService`、`QuickCommandService` 与 `CommandNavigationBridge`，对已登记应用、目录、收藏及工作空间对象按当前身份重新核验后定位。`product_realuse10` 精确测试验证目录撤权后拒绝选择、对象身份变化/失效的拒绝与清理；守卫维持离页草稿保护。命令搜索和导航不启动应用、不打开文件、不运行工作流，也不产生业务执行副作用。 |

### B 类定向补证

| 项目 | 定向证据与边界 |
|---|---|
| B-01 六类跨来源恢复 SQLite/事件索引 | 见下方逐项事实索引。相关原始用例均在 `product_realuse13`，Run `20261129T033111625295Z`，23/23 PASS。恢复以持久化身份、版本、审批、工作区子计划及事件为依据；未知状态不重试。 |
| B-02 跨模块任务聚合、并发和 P2 严重异常 | `product_realuse14` Run `20261129T032855454336Z`，9/9 PASS。任务历史按类型/状态筛选并保持只读、脱敏；独立 SQLite 中 `max_active=1` 时第二任务以 `active_limit_reached` 留在 queued 且无第二个 running；有真实合成采样和异常事件支撑时，P2 高资源后台任务以 `confirmed_severe_device_state` 持久化为 deferred，界面显示“严重设备异常，任务已暂缓”。offscreen 程序证据，不是可见 GUI 验收。 |
| B-03 周期、DST/时区、错过日程与重启 | `product_realuse13` Run `20261129T033111625295Z` 验证 daily/weekly 工作流来源绑定、occurrence 去重与幂等；旧全量证据 `product_realuse11` Run `20261128T234705322738Z` 覆盖迟到错过、不补跑及时区签名变化撤销当前许可；`function_closure05` Run `20261128T233710187097Z` 覆盖夏令时不存在的本地时间不移位、重开需重新同意时区且不重放。**跨 OS 进程的日程/审批重启组合未通过本轮验证**：尝试用未审核的子进程探针时 EE01 安全插件明确拦截（Run `20261129T032939459204Z`，原始日志保留）；没有更改守卫或以伪造结果替代。最终通过的重启证据是同一隔离 SQLite 上重新装配服务/Bridge 的持久事实恢复，并不等同独立进程测试。 |
| B-04 离线示例、失败/取消、事件节流与解释 | `product_realuse12` Run `20261129T033451323912Z` 中 offscreen QML 检查两个离线示例只进入草稿、取消不写入、明确保存后配置默认停用且未授权；`product_realuse13` 的审批拒绝/超时/版本变化用例验证子计划和审批状态；`product_realuse14` 的情境 QML 测试核验 workflow/automation/device 三个 changed 源、单次至少5秒节流、shutdown 断开订阅，以及结论、依据、时效、限制、安全下一步五字段非空。仅为 offscreen 程序验收。 |
| B-05 收藏迁移、失效清理、设置同步和局部默认恢复 | `product_realuse10` Run `20261129T033401299570Z`，13/13 PASS。使用合成 V1 `LocalStore` SQLite 导入应用/目录收藏，核验源行未改、再次打开未重复导入；应用、目录、工作空间目标失效时不可用并可清理；偏好重开后保留设置，恢复默认只恢复应用偏好，合成业务收藏行及权限审计计数不变。真实用户数据迁移未执行。 |

#### B-01 SQLite 与事件事实索引

| 异常类型 | 测试节点 | 可核事实 |
|---|---|---|
| 用户拒绝审批 | `test_automation_workspace_approval_rejection_cancels_only_its_preview` | `workflow_approvals.status=rejected/decision_reason=user_rejected`；父 workflow run、对应 child workspace run 与 task 均 cancelled；没有启动合成进程。 |
| 审批超时 | `test_automation_workspace_approval_expiry_cancels_unstarted_child_plan` | 审批为 expired/approval_expired；父 run 为 needs_review；仅对应 child run/task cancelled；事件表恰有一个 `approval_expired`；无进程启动。 |
| 等待审批时撤权或版本变化 | `test_restart_rehydrates_pending_automation_approval_and_revocation_blocks_decision`；`test_automation_workspace_approval_workflow_version_change_invalidates_old_decision` | 待审批身份从 SQLite 重新读回；规则撤权后拒绝审批且审批/子计划取消；改版后旧决定被拒，审批 superseded、workflow run skipped，失败原因 `workflow_version_changed`。 |
| WorkerFileLock 冲突 | `test_automation_workflow_worker_lock_contention_stays_queued_until_explicit_recovery` | 真实锁持有期间 workflow run queued、步骤 pending、仅 `run_created` 事件、activity=0；释放锁不会自动重试；显式受控恢复后唯一活动记录=1。 |
| 协调器拒绝准入 | `test_automation_workflow_coordination_refusal_is_durable_and_not_success` | 高优先级占用时仍 queued，决策码 `higher_priority_waiting`，无步骤执行、无成功活动；解除阻塞后由显式 V1 runner 处理并生成一条实际活动。 |
| queued/awaiting_authorization 恢复 | `test_restart_requires_durable_readonly_verification_before_automation_workflow_resume` | 重新装配后只读候选恰有一个、worker 未启动，旧 callback 不能派发；显式恢复后仅一个 workflow run 和一条活动，候选清空。此测试复原服务/Bridge，不启动独立 OS 子进程。 |

### FIX01 定向测试、RED/GREEN 与工具检查

运行环境：既有 Python 3.12.4、pytest 7.4.4、PySide6 6.8.3；隔离 Qt offscreen，短 TEMP/TMP 只用于获准测试进程。所有 `run` 和 `verify` 均通过 EE01 命名入口，安全插件没有放宽。

| 范围 | 最终 `verify` Run | 最终 `run` Run | 节点结果 |
|---|---|---|---|
| `product_realuse03` | `20261129T033521597641Z` | `20261129T025026149260Z` | 11/11 PASS |
| `product_realuse10` | `20261129T033527926682Z` | `20261129T033401299570Z` | 13/13 PASS |
| `product_realuse12` | `20261129T033445173154Z` | `20261129T033451323912Z` | 11/11 PASS |
| `product_realuse13` | `20261129T033535245765Z` | `20261129T033111625295Z` | 23/23 PASS |
| `product_realuse14` | `20261129T033541766556Z` | `20261129T032855454336Z` | 9/9 PASS |
| **合计** | 5 个范围均已通过源码/节点前置核验 | 只运行上述定向范围 | **67 PASS / 0 FAIL / 0 SKIP / 0 ERROR** |

历史 RED 与处理过程均保留：

- `20261129T032717147685Z`：P2 补证的合成 coordinator 写入后未提交测试事务，导致嵌套事务失败；修正测试夹具提交。
- `20261129T032757937648Z`：断言选中了不相关的 claimed 行；改为按状态/优先级确定目标后最终通过。
- `20261129T032939459204Z`：试图启动未经审核子进程验证重启，EE01 插件在执行阶段拦截。没有绕过插件；移除该未获审核的子进程探针后，保留现有服务/Bridge 重装配的只读 SQLite 恢复测试。独立进程组合为 NOT_RUN。
- `20261129T033419953171Z`：`product_realuse12` verify 因 `automation_rule_lab.py` 精确源码 pin 已变而被前置守卫阻断；按实际源码更新该文件 pin 后，verify 与 run 均通过，节点集合及执行许可未改。

另有隔离 Python `compileall -q v2/app` 与所选产品/测试/清单文件 `git diff --check` 均通过。未重跑完整29范围。未进行真实 Windows 可见 GUI、真实剪贴板、用户应用、真实个人资料、DPI 或真实文件关联验收。

本轮 EE01 执行/校验摘要、原始 collect/run/preflight 日志与 RED 记录均位于本机外置归档：`D:\codex\handoff\final-batch02-fix01-20261129\evidence\`。目录含 SHA-256 清单；复制时36个摘要/日志文件均通过显著本机用户路径与凭据格式扫描（0匹配）。仓库内原始 EE01 证据保留，不提交进产品源码。

### FIX01 后 14 项 REM 最终状态

| REM | 当前结论 | 本轮收口与仍保留的边界 |
|---|---|---|
| REM-007 跨来源故障与恢复 | **PARTIAL** | 六类审批/撤权/锁/协调拒绝/持久恢复已以 SQLite 与事件事实补证。跨独立 OS 进程的重启组合被安全插件阻断，尚未实测；UNKNOWN 不重试。 |
| REM-014 统一任务、权限审计与协调 | **程序合同 PASS；可见 UI NOT_RUN** | 任务历史筛选/只读脱敏、并发上限、P2 严重异常暂缓已定向补证；真实可见 GUI 未验。 |
| REM-015 应用登记与独立启动 | **程序合同 PASS；真实用户应用 NOT_RUN** | 继承已核实合成执行链。本轮未启动用户安装应用或进行可见验收。 |
| REM-016 多工作空间 | **PARTIAL** | 运行中仅取消未启动目标已闭环，剪贴板/收藏/快捷入口引用可持久关联；应用与授权目录混排等完整组合仍属遗留。 |
| REM-017 周期调度与事件联动 | **PARTIAL** | daily/weekly workflow occurrence 与幂等本轮通过；DST/时区及错过语义引用既有获准回归；跨 OS 进程组合 NOT_RUN。V1 notification 仍是本地持久活动，不是系统通知。 |
| REM-018 工作流步骤 | **PARTIAL** | 内置离线示例、失败/审批取消及合法本地步骤有测试；文件/信息整理步骤仍未接入可靠安全合同。 |
| REM-019 私人资料联动 | **PARTIAL** | 继承显式剪贴板导入闪记草稿证据；Windows 文件关联打开原件、真实个人资料双层授权 GUI 未运行。 |
| REM-020 个人技能模板 | **程序合同 PASS；可见 GUI NOT_RUN** | 继承可变 V1 合法步骤模板证据；默认停用/未授权边界保留。 |
| REM-021 快捷命令与快速控制 | **PARTIAL** | 应用、目录、收藏等动态对象身份复核与安全导航已通过；完整43项中文短语/真实中文输入法矩阵未验。 |
| REM-022 情境与主动洞察 | **程序合同 PASS；真实 GUI NOT_RUN** | 三类业务变化事件源、至少5秒节流、关闭断订、五段解释结构及安全下一步均有 offscreen 程序证据；未做可见 GUI 验收。 |
| REM-023 文件管理 | **PARTIAL** | 文件整理/筛选与持久化预览继承；真实 Explorer 定位 NOT_RUN，真实重命名仍 FILE-CORE03 LOCKED。 |
| REM-026 收藏与快捷键 | **程序合同 PASS；真实用户迁移 NOT_RUN** | 合成 V1 favorites SQLite 迁移/重复保护、失效应用/目录清理、偏好重开与局部恢复默认边界已补证；真实用户配置未读取。 |
| REM-027 设置中心 | **PARTIAL** | 九类搜索和已有设置偏好/协调状态同步有程序证据；其他模块设置全量同步仍需后续集中验收。 |
| REM-028 诊断报告 | **程序合同 PASS；真实导出 UI NOT_RUN** | 继承本机完整与分享脱敏报告分离、独占新建测试；未在真实桌面文件对话框导出。 |

保留项：V1/main 冻结；FILE-CORE03 LOCKED；V03B UNRESOLVED；REM-005 MITIGATED；五个 static_only 继续锁定；43项稳定 UI ID 未修改；未启用 Windows 系统通知、真实文件重命名或后台未知任务重放。真实 Windows GUI、DPI、输入法、用户数据和长期性能仍需按既定后续计划验证。没有推送、合并、发布或启动 Batch 03。

### 最终源码/报告提交关系

本报告随 FIX01 定向源码、测试与 EE01 清单变更提交到现有 `v2-final-batch02`。本轮源代码提交的完整 Commit、Tree、Parent 由最终交付回执列明；报告所在提交不应将自身的内容哈希写回正文。回退锚点为 FIX01 开工父 `8a4e506972579b83eb5eadcca4cd406745c0edd2`，其父产品源码提交 `57fd4cee516ddea4333c436f31ee0bc01a4634fd` 保留既有完整29范围证据。

## EE01 测试合同同步补充（2026-11-29）

### 哈希与清单

本补充以产品源码基线 `1a0474458611d773832feebfed0f4e0aa8209772`（Tree `2540d22c9b61e1085b07bc3075b657123a759700`）为核验对象。本轮只同步测试合同与报告，不修改产品业务代码。

- `test_gui_closure01.py` 中 `App.qml` 精确源码 pin 更新为实际 SHA-256 `43cfc52eab1503885ecfd9b0324de325b4afdf039870e2cf6f3621a3c0f504f5`。
- `knowledge_core02_test_safety.py` 的 `FINAL_BATCH01_MAIN_SHA256` 更新为实际 `main.py` SHA-256 `2165d6bbee701aaae4f88effc337c0df24e7549251b96fb31643a4680dcd2f1b`。安全插件仅改此哈希字面值；允许命令、参数、路径、工作目录、环境、超时和子进程约束均保持不变。
- 对29个 approved 范围中已验收源码的漂移，同步了69个范围源码哈希条目；上述插件 pin 变更另同步其被引用的4个 approved 范围源码条目。`test_runner.py` 的范围身份继续使用原 canonical SHA-256 `17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534`，不改运行许可。
- 最终 `test_scopes.json` SHA-256 为 `a910a13f5eba58b28ce7bc013b57345543c66f617f85ec3e8fd4e69fc47527de`，`test_runner.py` 的 `EXPECTED_CATALOG_SHA256` 与之完全一致。安全插件 SHA-256 为 `d8e95a0a1411ef832c365a33c601bb0ef0c283c939537f17f5bce7eafbf90f64`。
- `approved_nodes.json` 未修改，SHA-256 仍为 `2a614d070a9a3feccaf838d3ee3d6923044f5f8f71891ab46b5047e166ed82b3`：34个库存范围、1,374个节点、29个 approved 范围共372节点、5个 static_only 范围。批准节点身份、范围节点数和许可状态均保持原样；五个 static_only 均未执行。
- 首轮 verify 有25项 VERIFIED、4项在 preflight 因安全插件 per-scope pin 未同步而 BLOCKED，测试执行为 NOT_RUN。原始失败证据保留。补齐4个精确源码 pin 后重新验证，最终为 **29/29 VERIFIED、0 BLOCKED**，收集清单共372节点。

四处报告范围名称笔误已按独审记录更正为 `product_realuse12`；真实 `function_closure02` 的17个批准节点完整保留。

### Neon 独立结论及跨进程证据

Neon 已确认 A-01 至 A-04、B-01 至 B-05 全部 PASS。本补充附有独立探针 `fix01-cross-process-probes.json` 的归档副本及 SHA-256 清单；探针原件 SHA-256 为 `7d792b2faf95a3ce40e4b3002f820088efa6c5bacdec0de3a43677a89e9c7d6d`。

- A-01 跨 OS 进程重启后技能仍为 disabled；执行入口被阻断，`workflow_runs=0`。
- A-03 3类工作空间关联（favorite、clipboard preset、shortcut）跨进程读回和复制成功；删除来源工作空间后关联行清零；探针记录的剪贴板读取/写入均为0，V1 `workspace_items` 未改动。
- B-03 新进程不会自动恢复总开关、规则或调度监听；queued 工作流不会自动重放。未重新授权时没有候选；明确重新授权后唯一候选为一个 queued request，仍由明确恢复动作完成。最终只产生1个对应 workflow run、2条 activity，恢复后候选清零。

此前关于独立进程组合 `NOT_RUN` 的记录描述的是被 EE01 安全插件阻断的旧尝试，仍作为历史保留；本节所列 Neon 独立跨进程证据是后续补充，不能反向改写旧尝试。

### 指定回归

| EE01 范围 | 节点 | 结果 | Run ID | pytest 执行耗时 |
|---|---:|---|---|---:|
| `gui_closure01` | 12 | 12 PASS，0 FAIL / SKIP / ERROR | `20261129T043430092408Z` | 3.000 s |
| `final_batch01` | 11 | 11 PASS，0 FAIL / SKIP / ERROR | `20261129T043434681201Z` | 7.016 s |
| `function_closure02` | 17 | 17 PASS，0 FAIL / SKIP / ERROR | `20261129T043443549606Z` | 6.985 s |
| **合计** | **40** | **40 PASS，0 FAIL / SKIP / ERROR** | 仅以上三个范围 | pytest 执行合计 17.001 s |

三项命令均经 EE01 命名入口完成，退出码均为0；收集、执行日志及 JSON 摘要均保留。此轮没有重跑其余26个范围，也没有执行五个 static_only 范围。

### 外置证据与本轮差异

完整 EE01 verify/run 原始摘要与日志、首次四项 preflight 阻断证据、Neon 探针副本及 `SHA256SUMS.txt` 保存在外置归档 `D:\codex\handoff\final-batch02-contract-sync-20261129\evidence\final-runner-evidence\`。仓库内测试生成文件未纳入本轮提交。

本轮仅修改 `test_gui_closure01.py`、`knowledge_core02_test_safety.py`、`test_scopes.json`、`test_runner.py` 和本报告；产品业务源码、批准节点身份、静态范围及测试许可均未变化。原始独审与报告中其他历史记录继续保留。