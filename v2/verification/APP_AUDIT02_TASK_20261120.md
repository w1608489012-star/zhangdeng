# 掌灯 V2｜APP-AUDIT-02 有限收口独立复核

日期：2026-11-20
执行：Antigravity（只读独立复核员）
固定产品：v2-app-core-closure01 @ a20c71b6bf315877deae673d47a990a6f467c898
产品 tree：2fc4167d26bb3b6b4c3bec9a8c793ec941fb1227
任务书支线：v2-app-audit02，审计对象始终是上述固定产品 SHA，而非任务书支线 HEAD。
目的：验证 APP-AUDIT-01 已复现阻断缺陷是否修复并判断能否结束应用体系主要隔离施工。不是第二次全体系集中审计，不以新增低优先级发现延长施工。

## 0. 边界与来源
只读：禁止改产品、原测试、配置、正式库，禁止提交/推送/合并/发布；不自行施工。可在独立 scratch 用固定快照、新建合成临时 DB/fixture、独立脚本复现，结束清理并提供实际结果和方法。原生 Git 可用才使用，否则核对 GitHub API ref/tree/blob 和实际导入源，不假称 native checkout。未具备依赖则如实 NOT_RUN，不安装或修改系统。
真实应用启动、真实窗口枚举/激活/恢复、进程扫描、个人路径/正式数据、联网业务、系统修改、桌面控制、可见GUI及截图仍严禁。固定替身显式注入，真实 WindowsWindowBackend/WindowsApplicationLauncher fail-fast。测试运行器不等于产品启动权限。离屏 Qt 仅程序验证；无 PySide6 可做领域级复核，明确未运行QML。不得借复核开放新权限。
基线链：APP04 568e50c72fa58965fe0060734eeb5d605a1fc04e → CLOSURE01 任务书 d7cece711980e1c08ad717b8f2d90d59bbe75af0 → 最终 a20c71b6bf315877deae673d47a990a6f467c898（相对任务书 ahead 2、42个V2变更路径）。main冻结 1b2fe97f697d04ca09b9af5c2d5e71e4d1da236a。阅读 v2/construction/APP_CORE_CLOSURE01_TASK_20261120.md 与 APP_CORE_CLOSURE01_REPORT.md；对照 APP_AUDIT01_TASK_20261119.md @42487a733c529c138a4c9d7e001e3c9b39b6870d、APP04基线源码、既有审计发现（任务书已转录必要证据）。复核不要求全量重跑或重读整个 V1。

## 1. 第一优先：已复现必修项的独立 GREEN
尽可能复用 APP-AUDIT-01 scratch 复现思路（不得用修过的源码覆盖原基线来声称通过），用当前固定产品快照实际执行以下最小场景。区分本轮亲自运行、只读日志核对、静态支持、未运行。
- BUG-01（REPRO-1）：同一 window lab 至少三次独立合法窗口切换，含同窗两次、异窗一次；每次不同 task/确认令牌、调用增量1，累计递增，历史准确，无错误锁定；旧 token 重放不消费、不新增任务。核对真实 V1 task/event/audit 与 marker，不仅看函数返回值。
- BUG-02（REPRO-2）：真实 prepare_switch 批准后、claim_local_operation 前停用技能/权限，首个任务拒绝及已有成功后的拒绝，均准确终态 failed/denied、attempt非空、pending→failed/local_operation_execution_denied、gate denied，替身本次调用0；不误锁，重新启用后独立合法切换能继续。勿用 mock issue 拒绝替代真实 claim。另核对正常取消与准入等待未失效。
- BUG-03a（REPRO-5）：应用模拟在批准后真实执行门拒绝，V1 gate_denied事实匹配、固定替身0、无错误恢复锁，下一独立操作可继续。不得因取消锁而将真正未知变成功。
- BUG-03b（REPRO-11）及总控新增 running 疑点：prepare写入后抛错，取消不获核验/异常、准确任务读回故障，保持准确锚点/恢复锁、禁止新预览/保护退出；finish写入前异常留running必须锁定，通知提交后异常仍按真实结果证据，不重复提交、不补造审计。合法已核验取消可解除。至少覆盖一次真实部分提交和一次真实结果写回异常，不把 mock 假结果当完整链。
- BUG-05（REPRO-7）：普通 app lab 与执行 lab 同样在首个 V1 路径读取前启用完整隔离目标guard。用第二SQLite连接对固定合成目标尝试改到另一个临时合成哨兵，证明在 V1 inspect_executable 之前阻断且哨兵未触达。检查主键完整性、同身份正常再次授权/启停/登记仍成立。只做合成数据，不访问真实外部路径，不删除保护触发器或改原业务。结果按受控隔离边界表述，不外推正式多进程。

## 2. 总控残余疑点：仅有限校准
以下为静态发现，并非已经证实的新阻断；优先验证实际影响，不因代码风格另开施工。
- BUG-04：window_switch_lab.py 863–1073 的一致性只读连接/目标摘要与request绑定已加强；但取消和执行门拒绝分支可能未校验完整中间批准事件名、previous_status/status/details，模拟 marker 的 scenario/restored 与本次实际回执可能未严格绑定。用准确合成 task 修改中间事件/场景或恢复标志，核对是否被误判已验证、是否影响当前操作、历史或锁解除。同文件1098+ cancel_unattempted 使用 _verify_task(task_id) 无 request/expected_digest，判断实际安全影响。_task_created_after 仅按 rowid 水位、唯一行、digest等选择，确认隔离 owner 范围能否证明本次归属；无精确证据不要要求猜测解锁，不能把安全UNKNOWN当越权。对确定错误给最小验收/修复建议。不要把已由 V1 绑定阻断的假设宣称发生执行越权。
- BUG-05 边缘：application_catalog.py 303–413，现有行验证用 normcase/normpath，触发器旧行条件 IN 用精确文本；normalize_sql 对整个SQL casefold/split可能改变字符串常量语义。核对实际新建库/固定装配能否出现允许但不受保护的行，区别安全初始化阻断和正常路径竞态；考虑 SQLite 合法写入方式是否绕过固定身份（如替换/主键），仅在合成受控第二连接范围内验证真实可达性，禁止扩大到恶意DDL/正式库。若无法证明可达则说明边界，别据此要求全库重构。
- BUG-06/07：合法原场景异常→已核验unknown并仍锁定；普通结果场景匹配；离页取消缺verified或attempt非空时保留未解决任务。检查修复没有把已验证终态与仍running混同。
- UI-01：若已有PySide6可用，独立离屏验证警告变化/令牌轮换后重新打开、旧事件不操作新预览；此前施工方实际针对性日志21 PASS。无法运行明确NOT_RUN，勿要求可见GUI。
- HYG-01：window_switch_bridge.py prepareClose 已补 changed；但 WindowSwitchPage.qml 约244行仍直接拼接 modelData.verification 英文内部枚举，且原窗口QML未修改（销毁确认生命周期未明证）。核对实际界面/域数据，记录轻微未闭合项即可，不因英文展示阻止阶段封板，除非实际可复现影响核心操作或安全。
- EVID-01：日志数字与台账勘误、运行源 provenance；核对远端 21 PASS收口、107 PASS/2 SKIP 全APP+收口定向、401/6 V2、244/6指定V1、50/30 V09，区分原报告 APP04 定向36而37仅含全量新增测试。92个可读模块来源/哈希日志，原生diff-check BLOCKED；只读日志不算独立重跑。原APP03/04非门禁804项=767 PASS/22 FAIL/15 SKIP，未归因/未销账；本批错范围中断不能计入正式结果。43稳定ID不变（1限定验证/7待验/12部分/23未建，20/43覆盖含设置支线，不是产品完成率）。

## 3. 结束标准与延期
仅在确实复现仍阻断核心合法使用、未核验任务失去保护或突破本批隔离安全范围时，建议有限补丁；提供准确触发条件与影响。不因静态低风险、无PySide6、真实桌面尚未授权、轻微文案或已明确延期的责任要求继续全量审计。必修项如无法独立运行，按证据区分静态支持/未验证，不报虚假PASS。
PERF-01（同步历史多连接、刷新放大）留集成/性能，RISK-01（窗口路径 lstat→samefile 竞态）留正式权限开放前；正式多进程、异常退出持久化、真实Win32、应用启动、可见GUI/DPI、设置支线、设备AUDIT-01/02、文件UAT03/04、V03B UNRESOLVED、FILE-CORE03 LOCKED、历史13项V1失败与22项非门禁失败全保留。UI现代化决定 @42a34eed1e79fe9edd1a0f346a9833753c6304df 后续独立专项，当前不重构、不改V1、不立项V3。不重复检查无关模块。

## 4. 交付
直接返回简明 Markdown 复核报告，不推送：
- 固定 SHA/tree、实际来源、运行环境及范围；原生 Git/导入路径实际情况。
- BUG-01/02/03a/03b/05及running疑点逐项：独立运行结果/实际任务与替身事实/是否证实修复/未运行限制。其余残余按证据说明，不重复全文审计。
- 仍存在的阻断缺陷（如有）与最小修复；非阻断遗留清单。
- MMLR：隔离Model、Material/Lighting、Rendering分别裁定，真实启动/窗口/GUI仍NOT_RUN/LOCKED。
- 结论建议：可否结束应用体系主要隔离施工并进入个人资料库/个人技能；说明未验证事项及只读清理声明。不给无依据评分。
完成停止等待总控。不自行启动CLOSURE02或新功能；总控保留最终裁定。
