# 掌灯 V2｜APP-CORE04 运行窗口与快速切换（隔离替身）

日期：2026-11-19
状态：待施工，不是已经实现/验收。
唯一施工分支 v2-app-core04；唯一产品基线 v2-app-core03 @ fd50063873097d973289913eed2efda6fb055c31，tree 8de725bbc90597cfee366504dce7a21eaa8d803e。
开工回读远端 ref、任务书、父提交及 tree；漂移停止，不覆盖、不强推。继承 APP01~03 任务书、报告和三份覆盖台账。

## 0. 用户任务与范围

完成原43项 UI 责任中的 #26 running-windows（运行窗口与快速切换）及 #27 running-windows-workspaces（运行窗口中的工作空间视图）的隔离业务链：显式刷新合成窗口列表 → 搜索与辨识同名窗口 → 查看工作空间关联状态 → 选择具体窗口 → 预览和明确确认 → V1 一次性授权 → 固定窗口替身复核身份并返回切换结果 → 精确任务/事件/权限审计核验。工作空间分组不等于启动工作空间，不允许打开未运行的应用、批量切换/启动或改变工作空间权限。
本批必须有真实 V1 业务接线，而不是静态示例页面；但全部窗口数据和操作均为合成替身。真实桌面枚举、进程检查、窗口标题获取、窗口激活/恢复、启动或关闭现实进程、截屏、全局钩子、系统修改、联网、正式数据库/个人数据全部禁止。用户此前中止桌面控制，未经新明确授权不恢复控制、不启动真实可见 GUI。真实 Windows 行为验收 NOT_RUN，不能由替身通过抵扣。

## 1. 实际 V1 契约及复用

固定基线已读：
- src/super_brain/windowing.py：WindowIdentity (hwnd, process_id, thread_id, process_created, executable_path, class_name)，WindowInfo/Listing/SwitchResult，identity_token (SHA-256 全身份绑定)、same_window_identity、sanitize_window_title、filter_and_sort_windows、match_workspace_windows。必须保持完整六字段身份，不能用标题、应用名、列表序号、单一 HWND/PID 或短 ID 当操作目标。V1 digest 在 create_window_switch_task 中以 window:<digest> 写入任务 target_path（即使 identity_token 文档说不落库，实际 storage 契约为准）；不持久化原身份、caption、路径。
- src/super_brain/window_service.py 的实际类名为 WindowSwitchService（不是 WindowService），常量 desktop.window.switch / desktop.window.activate。构造时未提供 backend 会默认构造 WindowsWindowBackend，因此必须显式注入唯一固定替身，任何丢失、None、假值、意外替换的 backend 都 fail closed，不可回退真实 backend。enumerate_windows 只在明确触发时读取；workspace_window_statuses 调用真实 WorkspaceService.list_workspaces + match_workspace_windows。prepare_switch(target,user_confirmed) 内部自行分配 UUID 并创建真实任务，取消确认也可能写记录；issue_local_operation 绑定 identity_token，写 window_switch_confirmation (approved/cancelled/denied) 和合法状态事件。不能把 prepare_switch 称为只读预览。V2 先提供纯内存预览、取消时零写（明确不调用 V1 prepare_switch）；若用户明确确认才走 V1 prepare_switch。
- src/super_brain/storage.py 3750+ create_window_switch_task 用 BEGIN IMMEDIATE 查同 digest 待授权/待执行/running 并创建 task/confirmation_requested 事件；完整任务 ID 由 V1 返回 request 提供。对 prepare_switch 内部提交后异常，不能用最后一个任务或同名推断归属。记录真实操作前水位/针对该 digest 的有界查询和可观察 receipt；如果无精确因果证据，锁定未解决状态，只读显示已证事实，不擅自取消未知任务。无 V1 修改。
- WindowSwitchService.execute_switch 使用新 LocalStore，TaskService/claim_local_operation，再验证 permit.resource_id，调用 backend.activate_window 一次，finish_local_operation 记录结果。V1 权限服务 242+ issue_local_operation / 303+ claim_local_operation 验证技能启用、离线权限、task status/approval、一次性消费和 digest，使用独立连接、锁、协调准入。不得伪造授权、直接 UPDATE 写成功或取消。SchedulingWait、拒绝、消费后异常、结果写入异常按真实 DB 事实判断，不重试、不新建后台消费者；仅在本次准确未尝试任务状态允许时用 cancel_request / cancel_pending_task（V1 原子检查 skill/status/attempt）处理。已消费不能叫做“取消窗口”或“撤销切换”。
- V1 WindowsWindowBackend.activate_window 356+ 会核验完整身份，最小化恢复、再核验、SetForegroundWindow 和 GetForegroundWindow 确认。这些是未来真实实现责任，不在本批构造/调用。固定替身模拟同等决策关系而不是调用 Win32。Native API 仍需独立真实验收，不能绕开前台限制。
- V1 tests/test_v05a.py 已有 FakeBackend、身份、跨 service 重复请求、取消、技能停用、工作空间匹配等回归。本批继承并扩展 V2 接线，不重新实现整个 V1 系统。

## 2. Model｜窗口目录、身份、工作空间和切换链

### 2.1 独立实验与真实业务复用
新增 --dev-window-lab，必须与 --dev-isolated-db 同时使用，排斥 plan/file/device/app/app-execution 等实验；默认和其他模式不接入窗口数据/操作，禁止自动扫描。复用 WorkspaceCore 的隔离 LocalStore、TaskService、真实 V1 WindowSwitchService/WorkspaceService，独立 window domain/bridge，不新增通用授权表、store、不堆 ShellBridge 代理。窗口替身仅固定内置合成列表及有限场景，数据不得来自当前运行进程、真实窗体/个人目录；仅必要临时合成文件用于工作空间关联（不可运行、固定相对清单、生成安全，不读正文，不执行）。避免通过真实窗口类导入/构造而产生操作，sentinel 验证。模式开关与装配一致；不提供任意 backend/命令/文本路径注入入口。
明确区分合成“当前窗口列表”和实际系统运行窗口。至少覆盖：同应用多个实例/相同标题、不同应用重名或同 basename 不同路径、最小化、不可操作、关闭/消失、HWND/PID 复用、同进程不同线程/类、枚举失败或部分识别。默认仅按明确刷新/进入后用户触发，过滤和搜索只针对内存快照，限制记录/标题/query 长度，明确截断与部分数据；不可凭不完整列表断定不存在。按需读取，不持续轮询或自动采集。固定替身场景（如刷新替换、拒绝、未确认、恢复失败、未知）由有限受控选项触发，不冒充真实变化；改变场景或列表应失效旧确认。

### 2.2 工作空间运行视图
使用 V1 工作空间真实隔离保存记录：至少两个稳定 workspace_id、不同版本/启用状态、合成应用登记与具体关联（含没有窗口的目标），不以 WorkspaceCorePage 配置列表冒充运行视图。不强行修改既有 fixture 或重新建库；使用专用 lab 初始化合成 workspace/登记记录，只通过合法 V1 服务，记录初始化副作用。仅关联应用类型，非应用项不触发文件访问或其他操作。尊重已保存版本/启用状态，不能用编辑中草稿或名称推断。对 V1 match_workspace_windows 的真实契约要特别保护：Windows 在路径不同的情况下会调用 os.path.samefile(raw_path, observed_path)。所有传入路径必须先由不触达不可信路径的白名单检查限定在本次合成根（路径、目录、重解析/链接、对象事实），仅允许固定合成文件；如果工作空间/窗口记录不匹配或超界，拒绝该行/标未知，不把未经检查的路径交给 samefile，不用真实个人路径构造测试。也可对受控已规范化、完全相同路径的子集复用 V1 匹配，明确不证明 alias/短路径/真实系统文件身份。禁止只按 basename 匹配，不能把失败枚举变为 not_found。显示 present/not_found/unknown、同应用多个候选、工作空间身份及版本变化；选定的是具体窗口，而非工作空间整个配置。切换前复核保存配置、目标完整身份和当时列表代次，但工作空间匹配只是只读状态，不等同启动授权。
查询范围有界，不能扫描大量真实数据；读取/搜索/过滤不写业务记录。记录合成样例下的实际耗时和条数，不宣称真实系统性能。

### 2.3 选择、确认及一次性激活替身
仅用 opaque UI token 映射本次会话的完整 WindowIdentity、列表 generation、具体候选、来源（全部窗口/指定 workspace/version）、状态/场景与期限。QML 不接收完整身份、digest/授权对象、真实路径、HWND/PID/thread、class_name、原异常、审计 JSON；标题/应用名仅安全合成标签，避免记录或日志输出原身份。更新列表、换选择/场景/过滤导致目标消失、工作空间变化、离页/过期/关闭使旧确认无效；弹窗捕获自身 token/内容，confirm/dismiss/cancel 必须显式匹配，不动态取新 token，不留无 token 后门。旧确认不影响新预览。未确认/取消纯内存预览不生成任务；用户确认后真实调用 prepare_switch、精确回读批准/任务与 digest 绑定，然后 execute_switch，仅传固定替身。V1 返回 request/授权不进入 QML、不持久化/不交通用 dispatcher，只在受控 owner 生命周期内存在。调用前对当前快照与权限再复核，替身内部再对完整当前身份和可操作性复核，最小化模拟恢复后再次复核，拒绝 recycled HWND/同名替换；严禁真正 Win32 操作。
模拟结果覆盖：foreground_confirmed、foreground_activation_denied、foreground_not_confirmed、window_restore_failed、stale_window_identity、window_switch_result_unknown、window_target_binding_failed（按实际 V1 合同及测试可达场景）。这些是“模拟前台确认/拒绝/未确认/恢复失败/身份失效/未知”，不是现实 Win32 成功。区分尝试领取、替身调用、模拟恢复、模拟前台确认及结果。状态和布尔结果相互矛盾、未列允许类别、回执/审计不符则 UNKNOWN，不报完成。替身调用计数一次性验证，不能自动重试或绕过 Windows 前台限制。V1 技能停用、权限漂移、重复请求、cross service claim、协调等待、取消前认领、认领后故障及结果提交前后异常明确区分。优先短小同步有界替身路径；若使用 worker，严格 owner/独立连接、generation、关闭排空、无自动重试；不能关闭仍在使用的数据库，不能借模拟增加持续后台任务。

### 2.4 任务与审计核验、关闭
独立窗口任务事实核验：针对完整 task_id、desktop.window.switch、origin=user、target_id NULL、window:<digest>、authorization_decision、attempt、合法事件 previous_status/status/name/detail 链、权限 action/decision/归属和结果类别；按各表顺序和一致只读快照、有界读取，不跨表 ID/秒级时间猜因果。准确区分未确认、批准未消费、取消、门拒绝、准入等待、已消费未确认、模拟结果及矛盾/未知。核对实际 V1 记录后实现，不复用 app.launch 的错误状态假设。可以加 V2 专属 simulation provenance 审计（通过既有 record_permission_decision，受控标记，不伪造 Windows 调用），必须与真实替身回执及准确任务因果一致；审核来源、类别、场景/布尔字段，不依赖单独 result_json。无足够证据即 UNKNOWN；原生数据不被误标模拟/反之。历史有限且脱敏，不能通过最新记录推断本次执行；禁止存持久化标题、原路径、PID/HWND、token、原异常或私人内容。
取消只对明确本次未尝试任务按 V1 支持 API；准入等待不自动重试。发现未知/矛盾任务锁定新操作，提供精确只读核验与安全取消（尚未尝试才允许），禁止擅自消失。关闭前明确复核 unresolved，允许用户明确放弃本次临时实验记录并告知退出后清理；异常退出不保证保留/清理，不伪称持久审计。保持 app.setQuitOnLastWindowClosed(False)、DeferredDeviceShutdown 和已有 APP03 关闭保护，窗口 lab 与其他 lab 互斥，必要共享 owner 改动最小且防回归。不要因关闭异常无限隐藏进程；不处理真实窗口生命周期/持久化恢复，本批不证明该责任已解决。

## 3. Material / Lighting / Rendering
在现有应用与权限中心增加明确二级入口“运行窗口”（或经验证的独立 route；优先避免增加一级导航和破坏原路由），可返回原应用中心，并展示“全部窗口 / 工作空间”视图。可关闭/未接入模式说明真实状态；不建假空壳。使用微光现有组件，区别同名候选、最小化/不可操作、未确认/未知/未找到、窗口已变化及运行锁定，明确“合成列表/模拟切换”。窗口分组与工作空间配置分离，用户能找到具体窗口、预览/取消、回读状态；键鼠/筛选/焦点/列表滚动/两个逻辑尺寸 900x650、1366x768 程序检查。仅实际 App.qml 离屏装配和程序化 QML 交互，不做可见窗口、截图、真实 DPI/键鼠验收，Rendering NOT_RUN。
引用 UI-REDESIGN-DIRECTION01：v2/construction/V2_UI_REDESIGN_DIRECTION_20261119.md @ 42a34eed1e79fe9edd1a0f346a9833753c6304df；界面现代化是后期独立专项，当前不换栈、不冻结 A/B/C/R、不全站重构、不砍原43项责任。业务与界面解耦；当前任务链需真实可操作。

## 4. 定向验证及总控审查门槛
测试覆盖：mode 默认禁用/互斥、缺失 backend fail-closed（monkeypatch 真实 WindowsWindowBackend 构造与方法、系统进程/前台接口为 fail-fast；真实 native 无调用）、纯读取/取消无写、合成同名/克隆身份/完整六字段/最大条数和标题/query、部分或失败枚举、工作空间同路径/同名不同路径/未找到/未知/版本变更/未授权哨兵无路径读取、旧 token/不同弹窗/重复/过期/导航、真实 prepare/claim/execute 替身计数、V1 gate 拒绝/跨 service 重复/准入等待/未尝试取消/身份变化/模拟恢复后变化、所有结果语义、任务事件与审计异常/提交前后失败、关闭 unresolved/资源所有权，实际独立连接 DB 结果及合法 provenance 验证。不要依赖 mock 的成功证明整个业务实际写入；无实际外部进程/窗口、无正式库和真实文件。链接夹具受限诚实 SKIP，原生 API 不计通过。必要真实 RED→GREEN，不能为红测而删保护或伪造缺陷。
基线 AP03 17/0、APP01~03 59/2、V2 351/6、指定 V1 246/4、V09 50/30。运行本批定向、APP全部定向、V2全量、此前指定 V1 13模块并补窗口/工作空间/协调/权限相关模块（只跑隔离/替身及安全范围）、V09 专项、compileall、改动空白检查。保存完整脱敏命令、环境、stdout/stderr、skip原因、exit、失败和复跑日志；原生 Git clone/fetch 阻塞继续如实说明 API 快照和 ref/tree/blob 验证，不冒称 git diff --check，核对 pytest 实际源码/test 路径和最终提交对应（APP03 日志含旧工作副本相对路径，需解释具体运行文件来源，不能混测）。无额外全仓真实执行。
APP03 非门禁根测试日志实收集804项（报告774笔误），767 PASS/22 FAIL/15 SKIP；保留失败清单：8 V03B、3 SB010c主动协调/工作流、1旧Tk滚动条、10构建/部署/辅助脚本。不得销账或归因 V2；完整仓库匹配基线重跑及归因属后续集成门，不为本批盲修。原13项历史 V1 全量失败（另有私人库1项历史失败）仍保留。

## 5. 后续整体安全/集成责任（不在本批扩大整改）
APP03 审查遗留：真实 gate 拒绝但替身未调用时误归 UNKNOWN；模拟结果核验场景/审计详情未全绑定（含 execution_gate canonical 等事实）；路径保护 trigger 仅在专用 app execution lab，普通 app lab/正式库不能据此宣称跨连接保护；异常退出/未知记录保留无真实进程级证据；AP03 过期/预览部分提交/关闭边缘路径及原安全责任仍待应用集中审查。不得开放真实应用或窗口执行前绕过。必须记录真实问题与具体证据/待查性质，不擅自宣称全部通过。仅修复本批直接依赖的安全阻塞，不重开 APP03 或设备整改。
继承 DEVICE AUDIT-01/02 的输出未知归属清理、CRT fd 初始化、健康事务/快回陈旧结果、同步报告、链接夹具、CD05/PR01~04/DG01；UAT03/04、设置独立支线、资源性能、正式数据/持久化/真实 GUI/原生 Git/打包发布责任；V1 main/src/tests 冻结、V03B UNRESOLVED、FILE-CORE03 LOCKED；不接真实个人资料。不立项 V3。

交付 v2/construction/APP_CORE04_REPORT.md，记录真实业务调用、模拟语义、负面测试、未解决边界、MMLR 各层验收及完整远端 SHA/tree/blob/范围。更新三份覆盖台账（原43稳定 ID 不变且唯一，#26/27 只标隔离子集；不冒称真实切换、全局任务或工作空间执行完成）。允许改 V2 window domain/bridge/必要 main、shell 模式/route、AppsPage/新窗口 view/必要 QML、测试、报告/evidence/台账；不改 V1，不合并不发布。若安全关键前置或替身隔离无法证明，对应操作保持 BLOCKED，交付可验证部分。完成停止等待总控；不自行安排 Antigravity、APP-CORE05 或个人资料库施工。下一步由总控安排应用体系集中独立审计，审核后才决定是否收口、进入下一功能体系。
