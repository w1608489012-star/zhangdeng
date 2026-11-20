# 掌灯 V2｜APP-CORE-CLOSURE01 应用体系有限收口

日期：2026-11-20
状态：待施工。唯一分支 v2-app-core-closure01。
固定产品基线：v2-app-core04 @ 568e50c72fa58965fe0060734eeb5d605a1fc04e
Tree：00b748178808a3d8e88521840807fb8da27baacd
审计任务书：v2/verification/APP_AUDIT01_TASK_20261119.md @ 42487a733c529c138a4c9d7e001e3c9b39b6870d（独立审计支线，不合并）。
依据：Antigravity APP-AUDIT-01 独立报告（用户提交，报告称11项隔离复现；以下已转录总控裁定及源码证据，不假称原报告已入库）。开工核对本分支任务书提交、父提交和树，漂移停止，不覆盖、不强推。继承 APP01~04 任务书、报告及覆盖台账。

## 0. 目标与不可扩大边界
一次有限收口，使登记授权、普通批准后取消、固定应用替身模拟、固定窗口替身切换四条既有隔离链可连续可靠运行，明确拒绝和真正未知不混淆，未核验终止任务不得丢失。不是第五批功能建设或全站重构。
保留模式隔离：--dev-isolated-db 与各实验显式开关、窗口/app/执行/其他 lab 互斥、默认关闭。不得启动任何真实应用，构造真实后端回退，扫描真实窗口或进程，真实桌面激活/恢复、操作系统修改、个人文件/正式库、联网业务。仅固定替身和合成哨兵、独立临时 SQLite。未经产品负责人新明确许可，不恢复桌面控制、不启动可见窗口、不截图。真实 Windows、DPI/人工焦点/渲染 NOT_RUN。V1 main/src/tests 冻结，V03B UNRESOLVED，FILE-CORE03 LOCKED。不合并、不发布、不立项 V3。

## 1. 必修：已复现阻断项

### BUG-01 / AP04-01：窗口连续独立任务的计数
window_switch_lab.py 固定基线 69–167、655–789、818–930：替身 activation_count 是全会话累计，而 marker.fake_backend_calls 及 _verify_task 要求1；REPRO-1 第二次合法切换误锁，REPRO-2 既有成功后拒绝判断也受累计==0影响。
- 在此明确区分每次独立操作和同一请求重放。绑定准确 task/完整 window identity/本次调用前后计数与唯一回执；用本次增量，不重置累计值掩盖重复消费，不伪造调用数。串行 owner、异常路径完整核验；已明确拒绝应为零次目标副作用/替身调用；合法模拟结果要求恰一次，未知、异常、多调用须 fail closed。可保留累计值作观测，不作为本任务成功条件。
- RED→GREEN：同会话同窗口、不同窗口连续合法切换（至少3次，不同确认token及真实V1 task）；成功→门拒绝→再成功；原 token重放仍零新增消费。准确逐任务 event/audit/marker/调用增量验证，真实替身未操作桌面。

### BUG-02：V1 WindowSwitchService 执行门拒绝合同
window_switch_lab.py 713、864–880 的 existing 分支与真实 src/super_brain/permissions.py 474–515 _deny_local_claim 不符：对 pending task 拒绝时 status=failed, authorization_decision=denied, execution_attempted_at_utc 非空，event pending→failed/local_operation_execution_denied, details.category=execution_gate_denied；audit execution_gate/denied。它不证明替身或 Win32 被调用。重复领取已终止任务可能只新增拒绝 audit，不可因此抹去既有合法执行事实。
- 依 V1 实际合同独立核验拒绝路径（先于“approved终态”分支），原确认 approved、完整目标和事件/audit 顺序、任务/attempt、拒绝原因类别、本次替身零调用；可信门拒绝终止后不进入 unresolved，可进行新独立操作；其余矛盾 UNKNOWN，不能简单忽略 attempted 或吞异常。
- 用真实 V1 prepare 后、claim 前停用技能/权限漂移触发首次门拒绝和成功后门拒绝；不以 mock issue_local_operation 拒绝替代 claim 路径，不更改 V1。断言 DB 事实、本次替身零调用、无误锁，重新启用后可继续；重复领取和准入等待另保留安全语义。

### BUG-03a/b：应用模拟执行的已知拒绝、孤儿任务
application_execution_lab.py 248–261、417–464：REPRO-5 真正 V1 gate_denied 且 substitute.calls=0 仍无条件 unresolved；REPRO-11 prepare 异常调用 _cancel_exact 却忽略核验返回值。
- 正确区分 V1 claim_application_launch 消费后 gate_denied 和 window local_operation denial 两种合同，不混用；仅在准确任务、合法链、终态 failed/denied、事实 verified、实际本次替身零调用时解除误锁，明确“执行门拒绝，未调用替身”，不报真实启动、不自动重试。
- 所有创建 task 后异常均保留本次准确任务锚点（ID预分配已有），只读回读；只有确证合法终态且未尝试/未调用才可判安全终止；取消未核验/失败/DB回读异常保留 unresolved、清旧预览、锁后续执行、关闭前复核。不能凭最新任务猜因果，或把“未创建”与“无法核验”混淆。若查无记录也须区分准确读回成功与读取故障。
- 总控额外静态疑点（需复现）：finish_local_operation 异常前未提交时 _facts 可能 verified=True/status=running，现分支不设 unresolved。核验 verified 不能替代 terminal；运行中、已尝试、缺结果或审计、未知均保持准确任务恢复锁，不擅自取消、不补造结果、不重复执行。对提交后通知异常仅凭完整证据判终态。
- RED→GREEN：真实 gate拒绝、本次零调用与后续新操作；prepare写入后异常+取消无结果/假取消/异常、读取失败、finish前失败留 running、finish提交后异常、结果审计失败；独立连接 DB 状态和 recovery_available、关窗/新任务阻断、只读核验。成功/失败/成功连续操作、普通批准后取消与未知锁回归。

### BUG-05：普通 app lab 跨连接路径竞态（总控列必修）
application_catalog.py 298–365 与 main.py 145–168：REPRO-7 普通 app lab 在 _facts 与 V1 check_application_launch/inspect_executable 之间被第二连接换到合成范围外哨兵路径，确有越界元数据读取；执行 lab 触发器对照阻断。无证据真实外部执行。
- 在普通与模拟执行两种专用隔离 app lab 的目录初始化/第一个 V1 路径读取之前，确保相同保护有效（含登记/列表/刷新/预览/确认必经路径）。仅作用于本次隔离DB，不修改 V1 或正式 schema。安装/核查失败或未能证明边界则禁用相关功能，不能回退到无保护读取。严格核验 trigger 定义、所有现有行、路径pair/文件身份/行ID、原子安装与校验时序，Windows 大小写/规范化与 SQLite 实际比较口径一致（不要把 casefold 当任意 Unicode 路径等价证明）。不能依靠同线程 RLock 防第二连接；避免只查 trigger 名称假称有效；保留文件/父目录句柄及链接保护。限制普通实验中的合法登记、再次确认授权/停用启用；不扩大文件身份变更授权。若实验固定身份保护确实禁止文件替换后的重新登记，明确成安全锁定并说明如何在合成范围重新建立实验会话，不悄悄削弱或承诺仍支持；正常同身份 reauthorize 必须保留。
- RED→GREEN：普通 app lab 与专用执行 lab 的真实第二连接在 V1 读取前尝试 UPDATE/INSERT/替换身份/目标ID、大小写别名；合成范围外哨兵不触达，记录阻断时点；触发器失败不调用 V1 inspect；正常登记/同名/启停/重新确认回归。不要访问真实个人文件或恶意改 schema；不外推不受控外部进程/正式数据库安全。

## 2. 同批有限修复（不扩整改范围）
BUG-04：window_switch_lab.py _verify_task 必须以本次 expected digest=identity_token(完整已选预览)、task_id、实际 V1 request.target 和 authorization.resource_id、任务 target_path、事件/audit identity 绑定，不只检查64位格式。执行前核对精确 request/目标、已选版本和完整身份；历史无本次锚点则如实降级，不能拿新选中身份验证旧记录。task/event/audit 统一有界只读事务快照，按各表有序链核验真实 V1 事件、前后状态、详情、来源/场景、恢复与成功布尔事实；拒绝矛盾、缺失、顺序错、额外记录，禁止伪造审计或猜最新。验证正常合法链与取消。prepare_switch 用户确认后 V1 自分配 ID，不返回时不能猜归属；可在调用前只读校验 skill manifest/enabled 及明确预期条件，减少确定拒绝误锁；异常后只有精确 receipt/可证明关联的独占水位才能核验/解除，不能靠一个最新同 digest task 断言本次。否则保持 UNKNOWN 并提供只读核验/明确放弃，避免擅自取消他人任务。WindowSwitchLabBridge.prepareClose 补准确 changed 信号，避免递归或重复刷新；测试关闭弹窗反馈。
BUG-06：application_task_facts.py 235–246 unknown scenario 硬编码不符合实际（REPRO-10 原 success 场景替身异常）。应将本次合法场景与实际结果分开；未知允许合法原场景，核验来源/类别/精确本次绑定；其他类别核验合法 scenario/category 及 gate/事件细节，不把任意/非法场景当未知合法。完整未知仍保持锁，不冒称安全完成。测试真实原 success 等场景异常与篡改回执。
BUG-07：application_execution_lab.py 586 离页取消必须 verified=True 且合法未尝试终态，不能仅 status=cancelled 就清锁；REPRO-6 仅边界加固，不称已证实误清；故障注入取消后审计不一致回归。
UI-01：AppsPage 三个确认 Dialog 声明式 visible 与 .close() 的潜在冲突，原报告未运行QML。先以实际离屏 App/PySide6 复现 token轮换、警告改变、再次 openConfirmation，确认旧事件不起作用、新弹窗打开且展示新内容。确属问题才最小修复，统一可证生命周期；若失败环境标 NOT_RUN，不冒称已修。禁止将用户明确确认替换为自动批准。
HYG-01：删除重复 history_notice 定义（保留真实有效语义）；截断提示按真实 notice 显示；pageLoader.onLoaded 同步 appExecution 与稳定路由 owner，不造成重复读取/重入；窗口历史内部英文 enum 仅作为内部字段，用可读中文；确认弹窗销毁 token 按本次取消语义处理，不误消费新预览。少量针对性回归，不全站改UI。
EVID-01：APP04报告37 vs定向日志36（第37项 runtime imports 测试在全量日志），APP03/04非门禁实际804项而非774；在收口报告及台账中明确勘误、保留原始日志，不篡改历史证据。旧工作副本文件哈希一致不证明全运行模块一致；最终测试验证关键V1/V2运行模块 __file__/源码hash/实际 test来源与固定最终源码，避免混跑。#32/33/35 陈旧APP02说明按实更新；#26/27 仅合成子集。43 ID 唯一不变，不增加未经批准的新功能。

## 3. 验收、门禁和证据
优先在既有 Windows Python/PySide6 环境、独立临时合成数据、offscreen 运行。对已复现 BUG-01/02/03a/03b/05 要有对应有效 RED（固定产品快照独立复现/明确旧版证据，严禁为红测破坏保护）→ GREEN 同条件结果。总控追加疑点及BUG04/06/07等验证。每项记录实际源码路径、操作步骤、前后事实、调用增量、断言与判定；不以写死状态或 mock 唯一证据冒充真实 V1 核验。保持拒绝/取消/未知、无执行权限、旧token、工作空间错绑、身份/路径变化、原有回归；本次可修行为不能牺牲安全。离屏900x650、1366x768及实际App路由，不能替代可见GUI。
基线 APP04定向36（报告37差别见上），APP01~03 59/2，AP03 17/0，V2 380/6，指定 V1 245/5，V09 50/30。运行全部应用及窗口定向、新增收口、V2全量、原13个指定V1相关模块及必要安全替身回归、V09专项、compileall、改动空白检查；保留完整脱敏stdout/stderr、命令/环境/exit、skip理由、失败与复跑，源路径完整性检查及真实远端 tree/blob。原生 Git 能用才用，不冒称 native clone/fetch/diff-check；Antigravity曾报告独立原生检出成功，不代表 Codex 环境已恢复。不复制/修改历史日志以制造一致。链接夹具不支持诚实 SKIP，禁止为了回归启用真实系统执行或可见窗口。APP03/04非门禁22 FAIL/767 PASS/15 SKIP（804项）未归因，不销账；原13项全量历史失败继续保留。任务期间发现新阻断仅处理直接影响此安全/功能闭环的最小问题，必要报告BLOCKED，不扩大工程。

## 4. 明确延期责任
PERF-01：GUI同步历史多连接查询、全局changed重复刷新，在集成/性能阶段处理，未实测不得称确定卡顿；RISK-01：窗口白名单路径 lstat 到 samefile 的竞态，在正式权限开放前保护完整路径（仅合成环境现有限制，未证实真实越权）。正式数据、多进程保护、异常退出/持久化恢复、真实启动/窗口/GUI验收保留；禁止本批解锁。设备AUDIT-01/02（未知输出归属的TemporaryDirectory清理、CRT fd初始化、健康事务、快速离页旧结果、同步报告及CD05/PR01~04/DG01）、文件UAT03/04、设置支线、V03B/FILE-CORE03、历史失败、性能打包发布均保留；setQuitOnLastWindowClosed(False) 早已存在，不作为本次新增成果。不得启动全产品集成、个人资料库、技能或自动化施工。
后期UI重设计依据 v2/construction/V2_UI_REDESIGN_DIRECTION_20261119.md @ 42a34eed1e79fe9edd1a0f346a9833753c6304df；不换栈/冻结A/B/C/R/改变43责任。保持独立domain/窄bridge，禁止借收口大重构。

## 5. 交付与停止
交付 v2/construction/APP_CORE_CLOSURE01_REPORT.md：逐编号状态（PASS/PARTIAL/FAIL/BLOCKED/NOT_RUN）、复现与修复、实际代码/日志、未闭合事项及安全边界、三份覆盖台账、MMLR各层程序性与真实验收分开、最终远端ref/commit/tree/blob及文件范围。必修项不得未验却宣称通过。仅改 V2 应用/窗口 domain/bridge、必要装配/QML、测试、报告/证据/台账；不改V1、不合并、不发布、不新开V3。交付停止，等待总控复核；后续由总控安排 Antigravity 针对性独立复核（非重复全量集中审计），再裁定能否进入个人资料库与个人技能。禁止自行开启 CLOSURE02 或下一功能批次。
