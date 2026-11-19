# 掌灯 V2｜APP-CORE02 应用启动前预览与授权确认

日期：2026-11-19
状态：待施工，不代表已实现或通过。
唯一施工分支：v2-app-core02
唯一产品基线：v2-app-core01 @ ede225d510abb208f1d7978d776e40d8c6727da9
开工回读远端 ref、任务书、父提交、tree；漂移停止，不覆盖、不强推。
继承 APP_CORE01_TASK_20261119.md / APP_CORE01_REPORT.md 和三份覆盖台账。

## 0. 任务与边界

用户任务链：应用与权限 → 指定已登记合成目标 → 显式生成启动前预览 → 查看目标身份、目标 grant、全局技能、资源策略、授权要求和实际执行锁 → 取消或明确进行本次隔离确认演练 → 真实 V1 任务/审计事实回读 → 在未尝试执行前结束该任务 → 查看该任务与授权历史。先完成第1节安全前置，否则禁止接入新确认演练。不是实际启动、运行窗口管理、通用审批或全站重构。仍只允许 --dev-isolated-db --dev-app-lab，固定不可运行合成 .exe，其他模式禁用；无正式库、任意路径、文件选择器、真实应用发现/启动、窗口激活、联网、后台常驻。任何 V1 真正执行入口不得接线。

## 1. APP-CORE01 两项前置安全收口及事务证据

### 1.1 数据库登记路径/合成目标强绑定

固定基线 application_catalog.py _facts、_public_row（335–405）、_guarded_candidate（256–271）。V1 PermissionService.check_application_launch -> ApplicationRegistry.validate_target 会依据数据库 executable_path 调用 inspect_executable；当前仅比较合成路径身份和登记身份，未在调用 V1 前把 executable_path 与候选安全路径绑定，数据库漂移可导致越界元数据读取。
- 任何调用 V1 validate_target/check_application_launch/prepare_launch/approve_launch 等使用登记路径的入口前，先从 DB 读取事实，不访问未核实路径，严格比较完整 target ID、canonical_path、executable_path、固定候选及当前文件身份。先做不访问文件系统的路径/字符串约束，再在白名单内逐级校验；异常 DB 路径包括 UNC、设备路径、ADS、相对路径、非预期 alias/其他合成文件，一律阻断并明确状态。撤权等纯 DB 安全操作可按精确目标规则设计，不能因此读取外部路径。
- 保持 Windows 文件句柄只读、拒绝写/删共享、链接和重解析检查；补足父级身份及路径重新解析竞态（不能凭单一文件句柄保证父级路径未变）。将 V1 实际读取/写入的路径和已验证对象保持绑定至调用完成；对无法证明的边界 fail closed，非 Windows 不得宣称原生同等保证。仅合成范围；测试外部哨兵亦须另一个测试临时目录内合成文件，mock/调用轨迹证明未读取，禁止真实个人文件。
- RED/GREEN：篡改合成库登记 executable_path 为另一个合成范围外哨兵（canonical/identity 保留），验证旧 _public_row 确有 V1 越界检查调用；修复后 Browse/Refresh/Prepare/Confirm 不得访问该路径或调用不合规 V1 入口。覆盖登记 path 和 candidate 身份不一致、路径替换、父目录/链接、授权状态改变及原有撤权语义；链接环境 SKIP 如实记录。

### 1.2 确认 token 真正贯穿界面

固定基线 application_catalog.py prepare_action 生成 token，但 confirm_action() 无参数，只消费当前 _preview；application_catalog_bridge.py confirmAction() 和 AppsPage.qml onClicked 同样未携带 token。
- 接口显式接收本次预览的 opaque token（不是列表 token 或完整内部 ID），绑定目标、动作、会话/代次、实际相关 DB/文件事实、期限。Dialog 在打开时捕获自身 token 和对应内容，不能点击时再动态读取当前 token。旧确认/取消/关闭事件不能消费新预览；错误/缺失/过期 token 保守拒绝，不误动其他目标；防重复/重入。取消/离页/刷新按各自生命周期安全失效。
- 用实际 QML/Bridge 路径测试预览 A 被 B 替换后 A 的确认、取消、关闭事件，确保 B 没有被 A 授权或消费，且不会错写同名目标。域测试同样覆盖精确 token、空 token、重复、过期及原有行为。不要保留无 token 的可写后门或为兼容旧测试放宽接口；更新旧测试表达新合同。

### 1.3 提交结果因果性（不另立大重构）

application_catalog.py _facts 对未登记目标 audit_max=0；_verify_written 用 global MAX(id) 和目标/动作/decision，不能充分证明本次写入，尤其此前已存在历史或并发同目标。V1 register_application/set_application_enabled 内部提交，随后 notify_scenario_target_state_changed 可能异常。
- 操作前记录真实 audit watermark（未登记也如此），绑定本次实际 target、grant 变化、返回 ID（如有）、事件/审计及前后身份；对 enable/disable 也核验未改变的登记身份和对象。不要只凭最新同目标同动作、时间戳或旧相同记录推断因果；缺精确证据时标记 UNKNOWN/部分提交，不自动重试。
- 明确 V1 执行锁及 SQLite 事务边界；在同一 owner thread / 受控隔离会话内最小修复，不声称外部写入竞争完全解决，若无法证明确认状态仍有效则拒绝/降级，保留真实事实。正常与异常路径都需测试，含写前失败、写后通知异常、并发漂移、旧 audit、错误目标与不变字段。禁止修改 V1 或复制出第二套业务权限系统。

## 2. 新功能：真实 V1 启动前预览与有限隔离确认演练

### 2.1 复用契约（固定产品基线已核对）
- src/super_brain/tasking.py 504–548 TaskService.prepare_launch(command,target_id,task_id=...) 创建 task（origin=user, target_path）、transition awaiting_authorization/preview_created、V1 权限门校验、preflight/audit、DeviceStatusProvider 和 evaluate_resource_policy，返回 TaskPreview；**不是只读**。失败可能已经留下 task/拒绝记录。固定 command=app.launch，V2 预分配唯一完整 task_id，保存在本次会话内，便于失败后按精确 ID 读回，不能扫描全库猜新任务。
- 549–623 approve_launch(user_confirmed, acknowledged_device_state, ...) 在当前 task 等待授权时重新检查资源警告；可能返回 requires_warning_acknowledgement；肯定确认时 issue_application_launch 返回真正的 V1 AuthorizedApplicationLaunch/ApplicationLaunchRequest，并写 user_confirmation approved、pending/execution_approved_waiting。这不是实际进程启动。
- 637–665 cancel_task 对 awaiting_authorization 或 approved pending 等未执行任务写 user_cancel/denied 与 task_cancelled；原授权字段可能改为 denied，但历史批准记录仍存在。取消与执行未尝试是不同事实。
- permissions.py 1000–1024 issue_application_launch；1025+ claim_application_launch 才会消耗授权并标 execution_attempted_at_utc/running。launcher.py WindowsApplicationLauncher 调 CreateProcessW。**严禁 claim、execute_launch_request、execute_application_launch_and_audit、WindowsApplicationLauncher.launch、finish_launch 等任何执行或伪造执行结果调用。** 不发给 worker、调度器或 QML 真正执行请求；不让 pending 授权任务进入可执行队列。
- 本批设计选择：允许在完全隔离、无执行消费者的测试会话内显式进行 V1 肯定确认演练；实际返回的请求不得逸出专用 Python 方法、不得留存在 bridge/domain 属性/持久化/日志、不得传给 launcher。确认后立即按准确 task_id 进行取消并回读 terminal/never attempted，全过程单一受控操作。若不能证明执行消费者隔离或未尝试终止，不接入肯定批准路径：改为仅预览+取消，并标确认演练 BLOCKED，报告阻塞。不得以“模拟成功”伪造批准/取消/运行记录，不增加用户实际执行授权。本设计不开放真实启动。
- V1 的真实路径、审计 details 和原始异常不直接出现在 UI。资源策略读的是本次隔离库既有状态，而非本轮采集真实设备；不启用监测、不产生真实硬件查询；缺样本/未知须如实展示，实际资源警告按 V1 规则，不能伪造健康状态来绕过。必要时仅在合成测试中注入明确标识的状态。

### 2.2 状态机、预览与确认
- 在现有独立 app catalog domain/bridge 下建立窄的启动预览子适配器/明确 owner，复用共享 store/TaskService，不增第二套 DB，不堆 ShellBridge。当前 app lab 中仅一个有效预览任务，指定真实已登记固定合成目标，严格复核第一节路径/身份/grant/skill，未知/拒绝明确反馈。先只读查看与显式生成真实任务分离，界面提前说明生成预览会写临时任务及审计；取消登记确认仍零写，两类取消不能混淆。
- 显示具体目标名/合成位置、登记授权、全局技能、身份、资源政策及来源、当前任务状态、实际执行永久锁定；精确任务 token 绑定对象/动作/版本/有效期、确认时重新核验当前目标、文件、grant、skill、任务状态、预览快照及资源警告；变化时禁止悄悄替换目标或沿用旧确认。警告改变需用户再次看见并明确确认（新 token），不自动重试或自动批准。
- 肯定演练按钮必须叫“确认授权演练（不启动）”或同等明确用语；状态从等待授权→确认已记录→未执行取消（以真实历史回读为准），与“用户直接取消”不同。若肯定批准已提交而取消失败，标明批准事实/未执行状态/终止未确认，锁定新预览、禁止任何执行，允许仅对准确本次任务的显式核验/安全取消；不要将未证实状态写成已完成。
- 否定/取消或离页、过期、目标/授权/技能变化、关闭，应使操作 token 立即失效；按准确 task_id 安全终止仍未尝试的本批任务并核验结果，不越权取消他人任务。若失败/状态不一致，保留恢复入口和明确提示，不自动重试，不覆盖或丢失 unresolved 状态。App 稳定路由所有者执行清理；共享 store 关闭前完成本批任务处理，不破坏 DEVICE-CORE04 deferred shutdown，保留 main.py app.setQuitOnLastWindowClosed(False) 已存在事实。真实进程启动永远无入口。
- 精确 task/task_events/permission_audit 的关联回读；检查完整 task_id、target_id、skill、origin、动作、前后状态/授权决定、execution_attempted_at_utc、事件/audit 及关联身份。仅当前目标和本批任务、有界 SQL/分页，不能用短 ID/最新记录推断，不能把 task 结束当进程退出；区分等待、拒绝、已确认、未执行取消、未知/矛盾。有限历史显示来源/时间/事实，不暴露真实路径、完整 ID、审计 JSON、原始错误。任务创建失败后的部分提交也必须可核验。

## 3. MMLR 与 UI 方向（新增正式记录）

产品负责人已批准后期界面现代化重设计方向：独立记录 v2/construction/V2_UI_REDESIGN_DIRECTION_20261119.md @ 42a34eed1e79fe9edd1a0f346a9833753c6304df（分支 v2-product-ui-redesign-decision01，blob f6ba59d8fe7e7b3b054397c1f17f3a11f4d6a064）。读取并遵守。此分支只引用、不合并，不现在重设计、换栈或冻结 A/B/C/R。主体功能→产品整合→界面专项→体验/性能→最终验收是建议路线。V1 成熟业务、安全继承；V2 最终界面重新组织，保留全部43项责任与微光设计身份。当前 UI 是可操作施工界面，仍须清晰、组件化和安全，不能做占位。
Model：任务、预览、权限、对象匹配和实际未执行证据；Material：现有 AppsPage 适度增加启动前预览/确认/历史；Lighting：清晰告知预览会写临时记录、明确批准演练/取消/未知，安全 token 与页面生命周期；Rendering：离屏实际装配与逻辑尺寸检查，真实可见 Windows 窗口未授权，NOT_RUN/BLOCKED。无用户新授权不恢复桌面控制、不启动可见窗口、不截图。提供 900×650 /1366×768 最短手工验收步骤，仅合成预览与取消/演练，不实际启动。不要借未来视觉专项推迟安全缺陷。

## 4. 回归、长期责任及停止条件

定向测试：第1节真实 RED→GREEN/必要旧测试合同更新；默认禁用/互斥、真实 V1 prepare/app identity/grant/skill 拒绝、生成任务/正确 audit/零 execution_attempted、确认与资源警告重新确认、不确认/取消、旧 token 和新预览、同名及状态漂移、重复操作、精确任务终止、离页/关窗/异常前后/未知及 recovery；mock/sentinel 验证所有执行/claim/launcher/调度入口绝无调用、无进程、无执行尝试标志、批准请求未外泄、合成文件事实不变，核验实际 DB 全部相关事实，不只依据 mock 或同一连接 total_changes。覆盖离屏 App 实际路由、弹窗、两种尺寸、旧事件绑定；Windows hardlink/symlink/reparse 若受限诚实 SKIP，不能推断通过。禁止真实硬件查询、正式数据和外部文件路径。
基线 V2 309 PASS/6 SKIP；APP01 17/2；V1 242/1；V09 50/30。实际跑 V2 全量、APP 定向、相关 V1 启动/权限/任务/设备/文件/快捷等回归、V09、compileall、限定 diff --check；报告完整命令、输出、退出码、失败和重试，APP01 偶发文件搜索 QML 时序失败仍记为集成观察，不为通过而削弱。原生 Git 不可用则如实标 API 快照来源及 ref/tree/blob 核对，不能声称 native clone。
V1 main/src/tests 冻结；13项既往 V1 全量失败仍未销账；V03B UNRESOLVED、FILE-CORE03 LOCKED。设备 AUDIT-02 已撤销关窗设置缺失误判，保留输出未知归属时 TemporaryDirectory 清理矛盾、CRT fd 初始化异常、健康事务与快速离页结果、报告 GUI 同步成本及链接夹具；AUDIT-01 CD05/PR01~04/DG01、UAT03/04、独立设置支线、原生 Git/真实 GUI/正式数据/持久化/性能/发布责任不丢失。不在本批重新展开设备整改。
更新三份覆盖台账（43个稳定 ID 一致且唯一，不新增/删减/重编号），第32/33/35项明确本批只接合成应用登记、预览及其审计子集；运行窗口#26/27、其他技能#34、全局任务、真实应用执行仍未建或锁定。保留完整路线来源和后期 UI 方向记录。仅改 V2 app domain/bridge/必要 main、App、AppsPage、测试、报告/evidence/台账；不修改 V1、不合并、不发布、不立项 V3。
交付 v2/construction/APP_CORE02_REPORT.md，逐项事实、修复与证据、MMLR PASS/PARTIAL/FAIL/BLOCKED/NOT_RUN、实际源码 SHA、最终远端 ref/commit/tree/blob、完整差异路径。第一节安全前置未过或第二节演练不能证明无执行消费者，则按阻断范围报告，不强行开放。完成停止等待总控；不自行启动 APP-CORE03，不安排 Antigravity（由总控在应用体系阶段完成后统一安排）。
