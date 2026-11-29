# FINAL-BATCH02｜本机集中收尾报告

> 本报告为 2026-11-29 本机核验的权威快照，取代云端交接报告中“最终回归尚未执行”及先前库存/节点总数。原交接报告版本保存在 Git 历史（commit 34f6911）和外置历史副本中，原始失败与回归记录均未覆盖。

## 结论与交付身份

**程序回归：PASS。产品责任收口：PARTIAL。** 最终源码上，29 个已批准执行范围全部通过，368 个获准节点中 366 PASS、2 个既有 Windows 符号链接 SKIP、0 FAIL、0 ERROR。测试通过只证明对应程序合同，不代表 14 项产品责任全部完成；下表逐项保留尚未闭合的能力和验收责任。

- 分支：v2-final-batch02。
- 本次完整回归源码：commit 57fd4cee516ddea4333c436f31ee0bc01a4634fd，tree 87982ffddab2b9e67cc41dfb327e1954717fdeb5，parent 311b4236e5a0038f739513eb21672176f2861a03。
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

## EE01 清单继承与最终执行

当前清单列出 34 个范围：29 个 approved、5 个 static_only。approved_nodes.json 从 Batch 02 归档基线的 1,345 个稳定节点身份增长到 1,370 个：基线 1,345 个均逐项保留，未删除、未改写身份；新增 25 个身份由既有云端施工提交带入。29 个 approved 范围合计 368 个节点。5 个 static_only 范围（app_security、knowledge、v09_safe、v1_safe、v2_full）本次全部未运行。完整 29 范围均通过 Runner 的源码、清单、依赖、插件及节点收集前置检查。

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

## 14 项 REM 合同核验

下表将“该范围程序测试通过”和“产品合同完成”分开。除 REM-007、015、020、028 的列明程序闭环外，其余责任保留为 PARTIAL，不能由 29 范围全绿自动销项。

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

## 重点合同裁定

- **工作空间与收藏/剪贴板：** FavoritesBridge 能将工作空间作为可收藏对象，Favorite 页面能够保存目标身份；但工作空间页没有持久化的剪贴板对象绑定，也没有证据显示剪贴板内容随工作空间恢复。因此“工作空间关联剪贴板/收藏对象”不宣称完成。
- **本地提醒与系统通知：** V1 automation 的 notification 生成持久化应用内活动；设备事件可合并成一条本地活动，且测试明确断言不发送桌面/系统通知。没有为了追求“通知”字样擅自引入 OS toast。
- **建议、授权、执行：** 自动化/情境触发、工作流排队、工作空间待确认和真实启动授权继续分离。未知结果不自动重试。
- **文件能力：** 搜索/定位/整理建议与重命名写入分离；本次不解除 FILE-CORE03。

## 边界与剩余验收

- Windows 可见 GUI、真实屏幕尺寸/DPI、Windows 文件关联与资源管理器操作、中文输入法、正式用户应用、真实剪贴板与正式个人数据库均为 NOT_RUN。
- 真实生产档案迁移、长期性能和规模化运行不在本次自动化测试证明范围。
- V03B 保持 UNRESOLVED；FILE-CORE03 保持 LOCKED；REM-005 保持 MITIGATED。
- v09_safe 外部来源未验证；两项历史符号链接 SKIP 保留；五个 static_only 范围继续锁定。
- 43 个稳定 UI ID 清单未修改；未进行视觉重设计。
- 没有合并、发布、推送或启动 Batch 03。

## 证据索引

本机外置归档路径：
D:\codex\handoff\final-batch02-local-closeout-20261129\evidence\

- 最终全回归：final-full-rerun/final-full-results.json，SHA256 清单：final-full-rerun/SHA256SUMS.json。
- 修复前 RED：final-full/final-full-results.json，SHA256 清单：final-full/SHA256SUMS.json。
- final_batch01 定向 RED/GREEN：guard-pin-redgreen/。
- 上一版报告完整副本：history/FINAL_BATCH02_REPORT_pre-local-closeout.md。
- 原有 608 项交接归档仍位于此前云端交接归档目录，未改动。
