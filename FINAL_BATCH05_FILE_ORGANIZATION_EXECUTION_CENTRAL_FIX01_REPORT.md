# FINAL-BATCH05 文件整理执行层集中整改交付报告

日期：2026-12-09  
状态：**施工候选已保存；等待总控初审与 Antigravity 定向独立复审。执行层不合格放行、不开放正式能力。**

## 1. 结论

本轮按授权仅修改六个既有 V2 文件，完成中央审计 CA01 的四项确认缺陷、两项未完成设计责任及直接相关保护：

- Profile 未决恢复状态阻止同档案新规划、签发票据及执行。
- 句柄关闭不确定性进入进程级不可解除锁存。
- 递归源目录从已核验根句柄逐组件相对打开。
- 跨卷空间预检及 120 秒单批截止保护。
- 文件 I/O 期间不持有 SQLite 写事务；授权撤销提交后通知正在执行的计划停止后续步骤。
- 严格限制临时清理状态、完整 SQLite integrity check 与 WAL checkpoint 状态核验，并向关窗状态反馈锁存信息。
- 另修复 RED 复演发现的 observed_target_only 错误分类。

**不能据此宣布安全合同全通过。** 真实同卷句柄相对移动仍为 **ENV-BLOCKED / INCONCLUSIVE**；真实跨卷 2,800,000 字节运行、真实 native CloseHandle 故障、符号链接实机与正式产品装配仍未完成。本候选仍未获独立复审，正式执行入口保持未接入、默认关闭。

## 2. Git 身份

| 项目 | 身份 |
|---|---|
| Branch | v2-final-batch05-layout-redesign-implement01 |
| 施工前基线 Commit | cc6a42ac2105b95cbec4724f590dc262d2968141 |
| 施工前 Tree | 6fc90972f5518c64a01fba06eaace58ff80f7bbc |
| 施工前 App Tree | 082dee5c4c4d41e50dd0834d5bbb961930059c61 |
| 最终本地产品 Commit | bd95b204bd07f3ff225e1f6ab881805b7fc9f3f8 |
| 最终 Tree | 25fa3bf5b5d0da25950f49086d28e1ea5d0e76ea |
| Parent | cc6a42ac2105b95cbec4724f590dc262d2968141 |
| 最终 App Tree | eb2eeafba489b27647fdec42fa2ce5938899efdd |

施工前工作树洁净。提交后工作树洁净。产品提交只包含以下六个获准文件，未推送、合并或发布。

## 3. 六项整改矩阵

| 责任 | 处置及实现 | 定向证据 | 当前状态 |
|---|---|---|---|
| CA01-GAP-01 恢复协议 / Profile 门禁 | 新增只读恢复观察、逐项目身份/授权核对、8 类结果、证据摘要及显式人工确认；规划、最终票据、执行、claim 均检查同档案未决状态；不自动恢复、不重试、不补偿文件。 | logical_green_candidate01: 32/32 PASS；包括真实子进程重开同一 SQLite 档案仍被阻断、8 类分类、观察不写库、拒绝过期观察证据、显式事实确认。 | 合成逻辑验证通过；待独审；未做正式产品装配验收。 |
| CA01-DEF-01 进程级锁存 | _latch() 同步触发无清除接口的进程级 SafetyLatch；新建 Executor/Bridge 仍被阻断；关窗不伪报锁存已消失。 | latch_green_candidate01: 2/2 PASS；其中 CloseHandle 故障为合成注入，不是真实 OS CloseHandle 失败。 | 合成逻辑通过；真实 native close 失败未验证。 |
| CA01-DEF-02 递归源根身份 | _run_item() 先打开并核验已授权源根，再从该句柄逐组件打开源父目录；执行前复核源文件身份和计划属性。 | native_green_candidate01: 根、祖先、源文件替换拒绝；身份及相对打开子探针通过。 | 合成目录上的实际 Windows 句柄/身份探针通过；移动执行本身未通过验证。 |
| CA01-GAP-02 空间及截止时间 | 规划与执行预检目标卷可用空间，要求 规划字节数 + max(64 MiB, 5%)；批次用 monotonic 120 秒截止；过期记录一次并停止后续步骤，不自动拆批重试。 | 逻辑确定性时间探针通过；native 目标卷空间查询/阈值探针通过。 | 定向合成探针通过；真实慢盘压力场景未做。 |
| CA01-DEF-03 事务锁与撤权 | _chunk_guard() 在文件动作前以短事务核验并提交，I/O 期间不持 SQLite 写事务；授权写入事务提交后通知活动计划取消后续步骤。 | 逻辑并发探针确认撤权线程在模拟 I/O 未释放前已提交，cancel_event 已设置，下一步拒绝；probe negative self-test 证明旧写锁能阻塞 writer。 | 合成并发证据通过；未进行正式服务/磁盘压力运行。 |
| CA01-DEF-04 深度收口 | 只有 none 或 temp_cleanup_confirmed 可留在 failed_no_effect；启用完整 PRAGMA integrity_check；负 WAL frame/checkpoint 失败闭锁；关窗报告锁存。 | 完整性/WAL 正反探针及临时清理状态探针通过；逻辑集成结果包含于 32/32。 | 合成逻辑通过；待独审。 |

### 额外 RED/GREEN：恢复目标仅存在

独立 RED logical_green_v7.log 记录：预期 observed_target_only，旧候选实际为 ambiguous。根因是目标身份等于来源身份的检查结果没有同步到 target_present。本候选已修正，logical GREEN 的 recovery outcome target_only 现为 PASS，观察到目标身份与来源身份一致，源项缺失，且未读正文、未写库或改动文件。

## 4. 原始 RED 与探针结果

| 证据 | 实测 |
|---|---|
| Google CA01 原始独立 RED | 原始 JSON 保留；3 项均证实：未决 Profile 未阻断新计划、同进程重建执行器绕过实例锁存、文件 I/O 期间 SQLite 撤权写入被阻塞。 |
| 目标仅存在 RED | 保留完整原始 logical_green_v7.log。 |
| 逻辑 GREEN | 32 PASS、0 FAIL；含子进程重启、并发撤权、8 类恢复观察、审查票据一次性、事务事实、完整性/WAL、截止时间与清理状态。 |
| 锁存 GREEN | 2 PASS、0 FAIL；注入的 CloseHandle 回调仅调用一次；新 Executor 持续锁定。 |
| Windows native 探针 | 4 PASS、1 ENV-BLOCKED、0 FAIL；根/相对身份、根/祖先/文件替换拒绝、空间阈值与查询失败闭锁通过。 |
| 证据一致性门禁 | 9 PASS、0 FAIL；检查 JSON/日志一致、必需检查存在且唯一、Google 原始 RED 和本轮 RED 保留。该门禁只验证证据结构，不是产品测试。 |

### 明确的探针夹具记录

- logical_green_v8.log 是临时数据库位置设置错误造成的夹具问题，不作为产品 FAIL；修正夹具后候选逻辑探针 32 项通过。原始日志保留在 evidence/history/。
- evidence_gate_candidate01.log 是旧证据门禁把唯一允许明确标记的 native 环境阻断也要求为 PASS 所致。门禁规则已收窄为：只允许同卷移动这一项为 ENV-BLOCKED，其余全部 PASS；最终 evidence_gate_candidate02.log 为 9/9。旧日志原样保留。
- 同卷移动最终探针配置已核验目录句柄和结构偏移；实际调用仍返回 NTSTATUS=0xC0000008 (STATUS_INVALID_HANDLE)、Win32 6。来源仍存在、目标不存在，没有文件移动。**不推断根因为沙箱，也不把它记为产品 PASS；结论为 ENV-BLOCKED / INCONCLUSIVE，需在 Google/Grok 已验证的标准 Windows 用户进程复验。**

## 5. 14 项原安全合同追溯

V2.1 原始设计状态（10 DESIGN PASS、3 DESIGN PARTIAL、1 DESIGN FAIL）不被本报告改写。本候选只记录实现施工证据，不更新合同裁决。

| 合同 | 本轮关系及证据 | 未关闭项 |
|---|---|---|
| #1 来源/目标独立授权 | 原有独立 grant/skill 边界保留；profile 门禁正向验证。 | 执行服务仍未接入正式 UI，未进行完整正式授权流。 |
| #2 每项前核验与撤权 | 撤权提交后活动计划收到通知，当前已线性化步骤可结束，下一步拒绝；32 项逻辑证据。 | 未做正式服务装配/压力环境验收。 |
| #3 稳定根、父、文件、目标身份 | 源根从已核验根句柄相对逐级打开；替换拒绝探针。 | 同卷实际移动未能验证。 |
| #4 重解析点与路径边界 | 既有 V2.1 相对句柄实现未削弱；继承既有 Junction 证据。 | 本轮未重跑真实符号链接/Junction；相关实机组合仍按既有 ENV-BLOCKED/未验证责任。 |
| #5 句柄释放及 TOCTOU | 无清除进程锁存、CloseHandle 单次尝试、异常不伪报关闭。 | 故障注入为合成回调，未诱发真实 OS 关闭失败。 |
| #6 移动、复制、创建与清理 | 同卷和跨卷执行代码被保留并加截止/身份保护。 | 同卷 native 移动 ENV-BLOCKED；真实跨卷复制、临时发布与失败清理未完成。 |
| #7 禁止覆盖 | 原 no-overwrite 目标检查及身份校验保持。 | 由于 native move 未验证，不宣称端到端通过。 |
| #8 跨卷复制保留来源 | 复制并保留来源路径未改为删源。 | 未在两个真实本地 NTFS 卷执行 2,800,000 字节测试。 |
| #9 TTL、digest、授权再核验 | 规划、票据、执行、claim 入口增加未决 Profile 检查；原授权/digest/TTL 守卫保留。 | 正式产品流程未执行。 |
| #10 双确认、取消及防重放 | 既有设计与实现合同未扩大；本轮撤权/取消后续步骤。 | 未重复运行原生双确认/取消/防重放综合验收。 |
| #11 逐项状态及恢复事实 | 8 类只读观察与用户明确确认后状态收敛；未知事实保持阻断。 | 需要独立复审审核恢复状态迁移与真实现场事实合同。 |
| #12 临时文件取消/清理 | 只将能确认完成的清理计入 failed_no_effect；其他结果保持 UNKNOWN。 | 真实跨卷临时对象生命周期未完成原生复验。 |
| #13 Sidecar、审计及恢复 | 完整 integrity check、WAL frame 严格判定、恢复证据摘要及事务写入。 | schema 未改；崩溃恢复/标准 Windows profile 集成未重新验收。 |
| #14 UNKNOWN 停止及不重试 | 进程锁存、Profile 未决计划锁、无自动恢复/重试。 | 独立审查前不认为执行安全合同关闭。 |

## 6. 范围、权限及 Pin 治理

- 修改文件：仅 6 个 V2 文件，完整 patch 位于 source/product-diff.patch。
- v2/tools/test_scopes.json、test_runner.py、approved_nodes.json、安全插件、main.py、V1、FilesPage 和数据库 schema 均未修改。
- 执行清单实测为 29 approved scopes / 380 nodes，5 static_only / 1,002 nodes。
- 六个文件在 test_scopes.json 中没有直接源码 Pin 引用；对批准范围测试文件的静态调用扫描未发现执行模块调用。product_realuse06（9 节点）仅有既有 FilesPage 只读建议采纳断言，属于间接关联，未执行。
- 继承 Pin 治理基线 25 个失配范围 / 328 节点、61 唯一失配文件 / 231 条引用；本轮没有同步 Pin 或改动任何 Pin 锚点，数字按只读核验保持不变。
- 正式 pytest、EE01、static_only 均未运行，遵守施工令限制。

## 7. 执行层与遗留门禁

| 状态 | 事项 |
|---|---|
| 已实施、合成探针通过、待独立复审 | 本报告六项整改、目标仅存在分类、profile gate、并发撤权、数据库完整性和状态闭锁。 |
| ENV-BLOCKED / INCONCLUSIVE | 标准 Windows 用户进程下的同卷无覆盖移动原生验证；候选实测返回 invalid handle，操作无副作用。 |
| NOT TESTED | 双本地 NTFS 卷 2,800,000 字节跨卷复制；本次未获第二卷安全写入环境。 |
| NOT TESTED | 真实 OS CloseHandle 失败；只有合成 callback 故障注入。 |
| 待原生/独立验证 | 真实符号链接、目录符号链接、旧版 Windows；UI 输入与人工确认；正式装配和实际服务调用。 |
| 保持未开放 | 正式 FilesPage 执行入口仍未接入；执行器默认禁用；无正式产品文件操作。 |
| 明确保留 | 原 UNKNOWN 计划、账本及文件现场没有读取、重试、修改、清理或回滚。没有访问真实用户档案或真实私人文件。 |

继承而不解除：FUNC-15 PARTIAL、FILE-CORE03 LOCKED、DEF-08 PARTIAL、V03B UNRESOLVED、REM-005 MITIGATED、D-UAT02-02 OPEN；44 项业务成熟度不变。DEF-01～07 已关闭责任不在本轮重新打开。其余历史锁定与挂账继续有效。

## 8. 交付物索引

- source/product-diff.patch：基线至最终 Commit 的六文件完整源码差异。
- evidence/red/：Google 原始 RED 及目标仅存在分类 RED。
- evidence/green/：候选机器记录、原始日志、最终证据门禁。
- evidence/history/：已标注为夹具/旧门禁问题的历史日志，未覆盖。
- tools/：隔离探针与证据门禁脚本。
- inherited_audit/：原始中央独审交付物和 V2.1 权威设计副本。
- manifests/：源码哈希、Pin 影响、Git 回执及校验文件。
- FINAL_BATCH05_FILE_ORGANIZATION_EXECUTION_CENTRAL_FIX01.bundle：完整本地分支历史 Git Bundle。

### 停止点

本地候选及交付物保存后停止。交总控初审，再由 Antigravity 针对六项整改及 14 项合同剩余证据进行独立复审。不得开放执行能力，不得自行关闭缺陷或声明执行层完成。
