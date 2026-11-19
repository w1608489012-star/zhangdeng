# 掌灯 V2｜APP-CORE03 受控执行机制与结果核验（仅测试替身）

日期：2026-11-19
状态：待施工。唯一分支 v2-app-core03；唯一产品基线 v2-app-core02 @ 13c1086597c7ce2226606980933531d9b19f4ccb，tree a134817cbbab2ace1583e4776cab7a78a0f53191。
开工核对远端 ref、任务书、父提交、tree，漂移停止；不强推、不覆盖。继承 APP01/02 两份任务书、报告及三份覆盖台账。

## 0. 本批用户任务链与授权边界

从已有应用登记/启动预览，推进到“明确确认一次模拟执行 → 消费 V1 一次性授权 → 固定测试替身返回结果 → V1 真实任务/权限审计写入 → 独立回读并显示结果/失败/未知”。仍为不可运行合成 exe + 隔离临时库。**测试替身是唯一许可的执行端；没有真实进程启动、窗口激活、进程扫描、系统修改、正式用户库、真实文件或网络业务。** 不能因为 V1 claim 将任务标为 running 就宣称现实应用正在运行。不是运行窗口体系、后台任务调度器或全局审批建设。
默认 APP-CORE02 “授权演练后立即取消”行为保留。新模拟消费另设显式开发开关（建议 --dev-app-execution-lab 必须与 --dev-isolated-db --dev-app-lab 同时使用且排斥其他 lab），普通 app lab 和 demo 无新执行入口。开关、模式文案与真实装配严格一致。模拟结果用固定受控场景选择（成功观察、请求未提交、已提交但未确认、执行区间未知），不可将任意命令、路径、参数、程序或 launcher 实例交给 UI。测试替身不使用 subprocess、ShellExecute、CreateProcess、os.startfile、系统 PID 查询、外部 DLL 执行入口，不返回现实 PID 或声称真实进程。数据中如需 V1 LaunchOutcome.process_id 验证，只用明确合成标记/None，UI 一律不暴露为真实 PID。测试与真实用户操作分界必须明确。
本批只接受程序性/offscreen 证据；未经新明确用户授权，严禁桌面控制、真实可见 GUI 或截图。

## 1. APP02 遗留三项前置门槛

### AP02-01 事件状态与因果证据
固定基线 application_launch_preview.py _facts_for_task（114–209）：读取 previous_status 但主要按事件数量、status 集合判断，未核对有序链/未知额外事件；awaiting_authorization 矛盾分支给 UNKNOWN 文案却仍可能 verified=True。严格修复这些真实缺口，不仅修文案。依据实际 V1 状态机、事件名称、previous_status/status、details、audit action/decision/归属/排序及任务字段，定义各合法路径（等待、预检拒绝、直接取消、确认后未尝试取消，以及第2节新模拟消费）。读取需一致快照、有界查询、按完整 ID；事件和 audit 分别按其记录顺序核验，不以跨表 ID 强行推断时间，不依赖秒级时间相等判因果。未知、缺失、重复、顺序错、出现互斥动作/状态、矛盾结果字段或超限 => verified=False/UNKNOWN，不作为准许批准、执行、已取消或正常终止的依据。合法 V1 拒绝/取消事件按真实契约处理；保留事实与推论差异。不要让缺记录的部分提交被误报“未开始”。RED→GREEN 注入矛盾等待、倒序/错误 previous_status、额外 execution 事件、审计顺序错、假成功、截断。无需为了 RED 测试改 V1。
不同模拟/原有取消演练的历史来源必须明确区分；不要把同一隔离库其他业务 task 当成本批执行，不把测试 outcome 当真实启动。对批准后模拟 gate 已消费但被 V1 拒绝的情况，execution_attempted_at_utc 非空仅证明执行门已认领，不证明调用测试替身或提交系统启动。

### AP02-02 未知任务与关闭生命周期
固定基线 application_launch_preview.py close（708–725）只处理 _preview，既存 _unresolved 未再次明确核对即设 closed；main.close_resources -> WorkspaceCoreBridge -> _IsolatedResource.close -> TemporaryDirectory.cleanup。必须保留任务身份、实际终止/未知状态和明确反馈，不静默丢弃未解决记录，不称关闭为取消成功。离页/切目标/过期/关闭立即撤销确认令牌及任何尚未交付的模拟请求；仅对本批完整 ID、未尝试且状态允许的任务执行安全终止。未知执行结果不重复提交、不以 cancel 停止已开始操作。关闭阶段至少一次只读核验已 unresolved 任务（不能擅自重新批准/重复执行）；仍待核查时提供显式恢复/结束路径及关闭决策，保留可核验的安全证据直至明确的有界收尾或用户确认放弃本次临时记录。不得承诺持久保存却让 TemporaryDirectory 自动删除；如果选择保留隔离证据，说明实际目录所有权、退出/异常/清理语义，严格限本批合成资料、不新增任意路径或正式审计持久化入口。无法保证闭环则锁定模拟入口/报告 BLOCKED，不无限挂住 GUI 或关闭活跃资源。关闭请求后的执行/审批必须禁止，资源按 owner 顺序处理；如采用 worker，线程/连接归属、取消、排空、有界等待、重复 close 和异常退出都须证明，不关闭仍在使用的库。优先同步、短小有界的合成链，不为虚构后台执行新造线程池。SQLite busy timeout/读写耗时实测，不能声称所有操作绝对有界或流畅。保留既有 device deferred shutdown 和 app.setQuitOnLastWindowClosed(False)，不修改设备模块安全策略。RED→GREEN 已批准但取消异常、已存在 unresolved 后关窗、关窗重复、异常收尾、记录未终止且回读失败等。

### AP02-03 DB 并发、路径和提交因果
固定基线 application_catalog.py _public_row/guarded_launch_target 检查旧 DB 行后 V1 会重新读取，当前锁主要同一 service；文件句柄不能锁 DB。_verify_written 对 enable/disable 未核验登记身份等不变字段，register 在错误/无返回 ID 时可能依新行猜测本次操作。复查所有真实 V1 read/prepare/approve/claim 与原有登记/授权写入，保留 APP02 静态路径绑定、父级句柄、过期 token 修复。
- V1 复查会再次读取登记路径；安全边界必须在 V1 实际读取前成立，不能仅靠调用返回后发现越界。明确受控独占隔离库/owner thread 及跨连接事务边界，用真实第二连接故障注入证明检查时漂移受限；不能把同线程 RLock 当跨进程锁。调用 V1 前后完整路径/目标/身份/grant/skill/任务 facts 绑定，严格拒绝范围外路径、设备/UNC/alias、重解析与替换，不访问真实文件；仅用另一个临时合成哨兵目录验证未触达，避免纯 mock 替代关键边界。V1 内部 commit 和 claim 使用独立连接，不能包外层事务假称原子，也不得造成死锁。若实际路径读取无法保证受控，阻断对应调用，报告限制；不准通过关闭保护测试或改 V1 来通过。
- 登记/启停 verify_written 核实实际返回 ID、目标及 grant 前后差异（包括期望不变字段）、新的审计 watermark 与相关事实；无法精确区分同目标并发提交/通知异常 => UNKNOWN/部分事实，不凭相同最新 audit 或秒级时间猜因果。正常路径和异常路径均检查。未知后不自动重试，不对其他目标写入；任务结果读回也遵循 AP02-01。用 V1 实际角色和锁范围，不另造权限数据库。
- 第2节执行前/消费时必须 revalidate 本次唯一授权、目标和任务状态，在合成文件及父目录句柄保护下，实际 V1 claim 事务自身的路径/身份校验仍保留。资源状态警告变化必须重新呈现并取得新 token 的确认，不能通过固定参数绕过。报告清晰区分同进程受控假设与外部竞争未证明。所有安全关键未知 fail closed；前置失败不得开放模拟消费。

## 2. Model｜真实 V1 一次性授权消费 + 测试替身

固定源码契约（13c10865）：
- src/super_brain/tasking.py 504–623 prepare_launch 创建真实 awaiting_authorization task/preview/audit，approve_launch 经资源判断和 PermissionService.issue_application_launch 生成真实 ApplicationLaunchRequest，将 task 转为 pending/approved。保留精确 task_id、确认及警告变化复核。批准不等于消费/启动。
- 624–635 execute_launch_request 验证签发对象，持 _execution_lock 调 claim_application_launch，然后才调用注入的 ApplicationLauncher.launch。采用 V1 真实接口，不自造授权或直接更新任务表。permissions.py 1025+ claim 独立 SQLite BEGIN IMMEDIATE，先检查 pending/approved、attempt 未使用、协调准入，再写 execution_attempted_at_utc、running/execution_attempt_claimed；随后再次验证 skill/grant/path/identity；拒绝可能已认领并记 execution_gate_rejected/denied。重复消费有 duplicate_submission denial，不能改回已有成功任务。SchedulingWait 可无认领，明确待协调/未尝试，不自动重试或无限排队。真实 V1 调度记录按契约核验，不接入后台执行消费者。
- tasking.py 666–710 finish_launch/mark_launch_unknown/fail_launch；成功为 submitted + 初次观察仍运行，completed；已提交但未确认/未提交是 failed/launch_not_confirmed，结果字段区分；执行区间异常 running -> mark_launch_unknown（failed + unknown_needs_review，不等于已知失败）。finish_launch 回写自身异常时可能已提交；仅按真实事实核验，不能自动重复启动。790–815 execute_application_launch_and_audit 新建 worker-owned LocalStore/TaskService；如复用此 helper，说明 store/线程和锁边界、异常和 SchedulingWait 语义；或者在同一 owner thread 复用 execute_launch_request + finish_launch/mark_launch_unknown，明确使用 V1 服务的同等语义和生命周期，而非复制 V1 权限检查/任务写入。V1 WindowsApplicationLauncher（launcher.py）真实 CreateProcessW 路径一律禁止注入、构造和调用；本批不执行它，不使用 shell 或通用 launcher factory。
- 不要复用 APP02 的确认后立即取消再去消费该请求。普通演练照旧；新模拟链由另一次明确用户确认（含“仅测试替身、将消耗一次性授权且写入临时事实”）产生独立请求，绑定本次 task/目标/动作/模拟场景/有效期/资源状态，不能通过旧 token、切换模式或失败回调触发。选择场景变化必须失效确认。授权 request 仅在专用方法栈帧/有限 owner 生命周期中存在，不能曝给 QML、持久化、通用 dispatcher 或其他任务；调用固定封闭测试替身，不接受用户注入。V1 gate 的实际消费应执行一次，测试替身可在合成场景记录可核验调用事实；通过 DB attempt+有序 gate 审计+替身回执/本次结果回读区分未尝试、认领后拒绝、模拟请求提交、替身观察、未知。回执不要持久化伪造业务事实；历史若无足够来源/回执仅作有限事实/UNKNOWN。所有真实任务、事件、审计由 V1 产生，禁止伪造实际运行进程、真实 PID 或人为补成功记录。
- 执行结果明确区分：模拟提交且初次观察成功（非现实运行、非长期存活）、模拟已提交但未确认/即时退出、未提交、消费前拒绝/取消、消费后 gate 拒绝、执行结果未知、准入等待、部分提交。重复提交、旧 request、伪造 request、撤权/禁用/同名替换/文件身份变化、资源警告变化、过期确认、离页关闭都验证。已认领或已提交不能宣称“取消程序”，仅安全核验；不自动重试、不 kill、不恢复已批准请求到新消费者。后续真实执行必须另获用户独立授权，APP03 通过不代表解锁。
- 只用既有独立 app catalog/launch domain + 窄桥接，复用现有隔离库；必要时独立模拟执行适配器，与既有预览互斥、确立唯一任务 owner，禁止双队列/双 preview 写同一目标，不把职责继续堆进 ShellBridge。历史按所选目标及本批唯一任务，脱敏、有限条数和稳定查询计划，不扫描十万行，实际给出查询样本耗时；避免依赖最新记录或短 ID。绝不修改 V1 src/tests/main，不迁移正式数据库。

## 3. Material / Lighting / Rendering
沿用 AppsPage 与微光公共组件，明确隔离模式、只读/预览写入/模拟批准消费的区别，以一条完整任务链组织，不做全站重构。UI 分开显示审批、门槛认领、模拟提交、模拟观察与结果、未确认/恢复，以及实际启动 LOCKED。任何测试 result 或状态都不得暗示真实应用启动成功。确认/取消/状态变化反馈具体，旧弹窗 confirm/dismiss/cancel 事件携带各自 token 且不得影响新任务；警告重新确认，不自动执行。普通 app lab 原有功能保留；未开启执行 lab 不可触发新 API。所有新动作真实接线，禁止装饰性空按钮。离屏 App 装配/900x650 和1366x768逻辑尺寸/键鼠程序路径，真实可见 Windows/DPI/focus/截图/体验 NOT_RUN。提供手工验收步骤但不实际执行可见窗口。
必须读取产品负责人界面重设计记录 v2/construction/V2_UI_REDESIGN_DIRECTION_20261119.md @ 42a34eed1e79fe9edd1a0f346a9833753c6304df（独立分支），后期界面专项独立评审，当前不换栈、不冻结视觉方案、不删减原43责任 ID、不合并该分支；业务和界面解耦，精修不是本批目标。参考 MMLR 独立标准。

## 4. 证据、回归与长期责任
新增定向测试：第1节三项 RED→GREEN/真实负面用例；模式参数/默认关闭/普通演练不变；真实签发与 V1 claim/一次性消费/拒绝/所有终止结果；实际 DB 前后 task/event/audit/permit/coordination 相关状态与独立连接回读；准确替身调用计数（首次与重复、未确认/取消/revoke/身份变更均测试）、实际执行 gate 与替身阶段不同，错误/故障注入含提交后通知异常、finish失败前后、未知、重复、SchedulingWait、两连接竞争、关窗已有 unresolved；源级和运行级 sentinel 确证无真实 launcher/系统进程/任意路径接口调用；真实 App 离屏装配及旧 token、生命周期、防重复交互，合成文件事实保持；链接夹具 SKIP 如实，不声称真实链接/原生执行通过。不得真实启动外部程序；pytest 子进程/既有测试运行器区别于产品业务执行，相关 V1 只跑假/隔离 launcher 路径。
基线 V2 334 PASS/6 SKIP，APP01/02 42/2，相关 V1 245/5，V09 50/30。执行新 APP 定向、V2 全量、相关 V1 权限/任务/应用启动/协调/设备/文件/快捷回归以及 V09、compileall、范围 diff-check；恢复保存实际完整脱敏 stdout/stderr/skip原因/exit/命令/环境/失败复跑证据，不只写数字摘要。V1 5 skip 需核实实际各项条件；不照搬报告。原生 Git 未可用则如实记录 API 快照与远端 ref/tree/blob 核验，不声称 clone/fetch。APP01 偶发文件选择时序失败继续保留。
V1 main/src/tests 冻结，13项既往全量失败未销账，V03B UNRESOLVED、FILE-CORE03 LOCKED。设备 AUDIT-02 关窗 flag 缺失误判已撤销，输出未知所有权的 TemporaryDirectory cleanup 矛盾、CRT fd 初始化异常、健康事务/快速返回旧结果、同步报告重算及链接 fixture 待正式安全门；AUDIT-01 CD05/PR01~04/DG01、UAT03/04、设置独立支线、性能、正式数据、安全持久化、发布仍保留。在本批只处理直接关联 APP 安全与生命周期，不展开设备整改。
更新三份覆盖台账，43个稳定 ID 唯一/不变，32/33/35 应用管理及合成预览/模拟消费/相关审计子集；不能将此批当真实应用启动或通用任务/技能中心已完整交付，#26/27运行窗口及#34技能仍后续。后期界面现代化记录引用不丢失。
交付 v2/construction/APP_CORE03_REPORT.md，实际源码与证据、AP02 三项 disposition、未解风险、MMLR PASS/PARTIAL/FAIL/BLOCKED/NOT_RUN（区分程序性和可见验收）、完整远端 ref/tree/blob/source SHA 及差异范围。仅改 V2 必要 app domain/bridge/main/App/AppsPage、测试、隔离 owner 必需安全变化、报告/evidence/台账。若安全前置不能证明，保留旧功能并锁新入口，提交实际部分成果，不扩展权限。完成即停止等待总控。不自行开启 APP-CORE04、真实应用启动、Antigravity 审计、不合并、不发布、不立项 V3。
