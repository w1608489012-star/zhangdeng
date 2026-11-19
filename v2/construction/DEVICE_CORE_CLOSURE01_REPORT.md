# DEVICE-CORE-CLOSURE01 设备体系集中安全与质量收口报告

日期：2026-11-19
分支：`v2-device-core-closure01`
任务书提交：`828f8f3aacb71221d0ab59bbf916dc866f942dec`
产品基线：`v2-device-core04` @ `9e765025119fcabcd1437372d8d1f968ba4d0060`
任务书 blob：`5e910f06d998d13a12fe5e94ccdcacd0b89fc5f1`
本次工作树源代码来自与产品基线对齐的隔离 API 快照；任务分支远端 HEAD 开工时为 `828f8f3aacb71221d0ab59bbf916dc866f942dec`，其树为 `c0c32431ac759933f8f920d4b22e54a1859e9e56`。最终远端完整 SHA 见交付回执。

## 结论摘要

| 范围 | 结果 | 说明 |
|---|---|---|
| 导出文件所有权与失败清理 | **PASS（程序性）；PARTIAL（链接夹具）** | Windows 独占句柄、父目录/文件身份、硬链接数和重解析属性检查；竞态哨兵与身份不确定保留测试通过。当前桌面策略不允许创建硬链接及目录/文件符号链接，三项测试为 SKIP，未推断成通过。 |
| 健康报告预览过期判定 | **PASS（隔离 SQLite 程序性）** | 确认时重建有界只读摘要并比较规范化真实内容；同秒问题/记录状态变化、候选事件状态变化、新采样均拒绝旧预览且不写输出；无变化旧快照可导出。 |
| 健康记录写入与事务结果反馈 | **PASS（隔离 SQLite 程序性）** | 以精确新笔记 ID、完整父记录字段及全部关联笔记状态回读；秒级时间戳不变不会误报失败；并发改动父记录或其他问题时不虚报成功。 |
| 设备页退出、详情请求及确认弹窗 | **PASS（离屏真实 QML/桥接）；NOT_RUN（可见 GUI）** | App 路由根负责离页清理；旧异步详情/确认目标失效，页面离开会取消/使旧确认 token 失效，笔记草稿按记录隔离保留。未获本批桌面操作授权，未启动可见窗口。 |
| 趋势截断提示 | **PASS（离屏 QML/合成数据）** | 只绑定趋势数据的 `sample_series_limited`，不再借用健康记录列表截断标志。 |
| CD-07 小项 | **PASS（程序性）** | 缺少 `--dev-isolated-db` 时给出 argparse 错误；设备页与实时设备面板 objectName 唯一，稳定 UI ID 未改。 |
| 真实 Windows 可见渲染 | **BLOCKED / NOT_RUN** | 任务书沿用先前用户中止桌面控制的边界；没有启动窗口、截图、DPI 或可见操作证据。 |
| 原生 Git fetch/clone | **BLOCKED** | 既有 helper 尝试报 `NtCreateDirectoryObject ... 0xC0000022`；关闭 helper 后报 `fatal: unable to get password from user`，未显示或输出凭据。本次用 GitHub API 对齐树、提交 blob/tree 并回读远端代替源码交付核对，不能称作原生检出通过。 |

## 基线、安全边界与范围

- 开工前通过 GitHub API 检查 `v2-device-core-closure01` 指向 `828f8f3aacb71221d0ab59bbf916dc866f942dec`；该提交父项为产品基线 `9e765025119fcabcd1437372d8d1f968ba4d0060`。任务书与唯一施工分支未漂移。
- 运行只使用仓库隔离 V2 实验库和合成测试数据。没有接入正式用户库或个人文件，没有诊断/修复真实设备、启动外部应用或执行真实重命名。
- 未修改 V1 `src/`、V1 `main` 或原有 V1 测试。V1 仅作为回归测试代码被运行。
- **V03B 原生重命名失败保持 UNRESOLVED；FILE-CORE03 保持 LOCKED。** 未合并、发布、冻结视觉路线或启动 APP-CORE01。

## 缺陷、修复与 RED → GREEN

### 1. 导出文件所有权

`v2/app/domain/device_core04.py` 的诊断包与健康报告输出采用 Windows `CreateFileW(CREATE_NEW)`：同名对象创建失败时不赋予本次操作删除权；文件句柄持有卷号/文件索引，父目录句柄避免目录被替换；确认单链接、非目录及非重解析对象后才写入。清理只对仍能通过文件句柄和路径身份双重核对的本次对象发出句柄删除；身份无法核实时关闭句柄并保留文件，返回未知/阻断状态。

V1 诊断快照白名单序列化与字段/schema 继续复用；由 V2 适配层独占创建和清理，避免 V1 writer 的路径式清理与 V2 清理叠加。校验及 SHA-256 针对同一个已打开文件句柄读取的字节。取消/拒绝不创建文件；仅输出至隔离根专用目录，非 Windows 平台拒绝该受限输出路径。

RED→GREEN：旧失败清理会删除在路径预检后插入的合成哨兵；`DEVICE_CORE_CLOSURE01_RED_targeted_sanitized.log` 保留诊断包与报告两类复现及预览过期/状态矛盾 RED。最终竞态哨兵保持名称、内容、SHA-256 和修改时间，确属本次的验证失败可清理，身份无法证实时文件保留。最终硬链接、目录符号链接、文件符号链接夹具因 Windows 当前安全策略不允许创建而为 **SKIP**，非 PASS；运行时仍检查 `nNumberOfLinks`、reparse 属性及句柄路径身份。

### 2. 健康报告预览内容绑定

旧 COUNT/MAX 时间戳组合无法识别原有问题/事件状态变化。现以只读事务中的实际安全摘要字段生成规范化指纹：有界趋势统计、样本范围/缺失/空档、设备事实来源和时间、健康记录状态/来源/待确认/已确认计数、候选事件各状态数。生成时间等非内容值被规范化；事件窗口锚定在预览生成时。确认时在 2 秒预算和取消回调内重新生成摘要；一致时导出原已确认快照，不以新状态悄悄替换；超时、状态不同、旧 token 或身份改变时清除 token 并拒绝输出。

RED→GREEN：新增与原回归涵盖同时间戳下原问题确认、记录状态变化、候选事件结束、新采样及新预览替换旧 token；摘要变化即拒绝且输出目录保持不存在。无变化读取则确认导出原预览。旧 `test_health_report_preview_is_bounded_redacted_and_stale_safe` 原夹具追加的是不改变现有报告字段的普通 action 笔记；将夹具改成待确认 question，使其实际改变报告摘要，继续验证原意（摘要内容变化时过期），没有放宽状态核验。

### 3. 健康记录事务事实及反馈

V1 `LocalStore` 的上下文写入可能在 V2 外层后续校验前已提交。桥接异常恢复不再假定外层 rollback 能撤销已提交写入，也不通过旧同文记录推测成功。

`_health_case_state()` 仅在内存中读取目标父记录全列及全部关联笔记事实。追加笔记必须匹配本次精确 receipt ID、唯一新增笔记、目标记录/类型/内容/来源及其他既有笔记未变；父记录除更新时间外其余字段必须一致。确认和解决也核对完整父记录与全量关联笔记，不能只检查一个问题或单一状态。无完整因果事实时报告结果未确认，要求刷新，不自动重试。详情和日志不暴露完整 ID、正文、路径或审计 JSON。

RED→GREEN：本批第一次完整 V2 运行发现两项 post-commit 用例在同一秒内父更新时间相同而误报失败。修复后按精确新记录身份判断，不要求秒级时间戳必须变化。新增并发父字段变更测试，确保即使目标笔记提交成功，只要父记录同时被外部改动也不宣称核验成功；错误父/子状态和解决时问题状态改变保持拒绝。修复后设备定向集合通过。

### 4. 页面生命周期、趋势提示与 CD-07

设备历史/CORE04 页面活跃状态改由稳定的 `App.qml` 路由所有者同步；离开设备页时清空详情、停用历史读取并使健康报告/诊断确认 token 失效。过期详情响应因 generation/选择 token 检查而丢弃。健康记录问题和解决弹窗绑定其目标，切页、目标清除/更新或组件销毁时关闭；笔记草稿保留在本次 bridge 会话并按完整记录 ID 隔离，页面显示仅本次会话保留。

`DeviceTrendsPanel.qml` 的截断提示绑定实际趋势摘要 `sample_series_limited`；健康列表截断状态独立，不再错误点亮趋势提示。`main.py` 对设备实验缺少隔离数据库参数使用 parser error。`DeviceLivePanel.qml` 使用独立 objectName，页面稳定标识没有更名。

`DEVICE_CORE_CLOSURE01_RED_qml_sanitized.log` 保留离页请求、确认框和趋势提示 RED；最终 QML/桥接回归通过。发现的 Python QML 测试辅助器一度拿到已销毁的 Loader 子对象；现辅助器等待 `devicePage` 已加载稳定并持有当前页引用。该问题仅影响测试寻址，不改应用行为。

## 本批回归结果

所有命令从隔离 API 快照根目录执行，运行解释器为既有 `.venv-win11-uat` Python 3.12/PySide6 6.8.3；不安装依赖。完整原始输出见下列仓库证据路径。

| 检查 | 实际命令/范围 | 结果 | 证据 |
|---|---|---|---|
| V2 全量 | `python -m pytest v2/app/tests -q -rs` | **292 passed, 4 skipped，退出码 0，133.30 秒**。计数高于 271 PASS/1 SKIP 基线；全部基线项目仍由全套目录覆盖。四个 skip 均为当前 Windows 安全策略禁止创建合成 hardlink/symlink fixture，具体在日志列明。 | `v2/verification/evidence/DEVICE_CORE_CLOSURE01_V2_FULL_FINAL.log` |
| V2 定向 | `pytest -q -rs test_device_core_closure01.py test_device_core02_qml.py test_device_core03.py test_device_core04.py` | **57 passed, 3 skipped，退出码 0，20.88 秒**。三个链接夹具 skip 见输出。 | `v2/verification/evidence/DEVICE_CORE_CLOSURE01_TARGETED_FINAL.log` |
| V1 指定相关回归 | `pytest -q tests/test_v02.py tests/test_v03c.py tests/test_v04c.py tests/test_g6b_win01_fix02_monitor_poll.py tests/test_sb005b_quick_commands.py tests/test_sb005c_fix01.py tests/test_sb005c_text.py tests/test_sb005d_diagnostics.py tests/test_sb005e_navigation.py` | **168 passed, 1 skipped，退出码 0**。首次收集因未加入快照 `src` 导入路径而失败，随后补入 `src` 并完整重跑；V1 文件无修改。完整 V1 全量及 13 项历史失败未销账。 | `v2/verification/evidence/DEVICE_CORE_CLOSURE01_V1_RELATED_ENV_FAILURE_sanitized.log`、`DEVICE_CORE_CLOSURE01_V1_RELATED_FINAL.log` |
| V09 | `python -B -m unittest discover -s tests -v`（V09 隔离实验目录） | **Ran 80 tests, OK (skipped=30)，即 50 passed / 30 skipped，退出码 0**。 | `v2/verification/evidence/DEVICE_CORE_CLOSURE01_V09_FINAL.log` |
| Python 编译 | `python -m compileall -q v2/app` | **PASS，退出码 0**。 | `v2/verification/evidence/DEVICE_CORE_CLOSURE01_COMPILEALL.log` |
| whitespace 检查 | 当前快照没有原生 `.git`；用任务分支远端 HEAD 文件建立临时最小 Git diff harness 后运行 `git diff --check`，仅限本批变更路径 | **PASS，退出码 0**；此 harness 仅检查差异格式，不能称为远端 clone。 | `v2/verification/evidence/DEVICE_CORE_CLOSURE01_DIFF_CHECK.log` |

V2 全量首轮日志 `DEVICE_CORE_CLOSURE01_V2_FULL_RED.log` 保留：3 项失败，其中两项为本报告所述秒级更新时间误判；另一项旧 stale-safe 夹具变更本来不影响导出摘要，已换成会改变待确认计数的合成问题。该失败日志不是最终结果。最终完整结果见 `DEVICE_CORE_CLOSURE01_V2_FULL_FINAL.log`。早期红测与逐轮迭代均不覆盖最终完整绿测记录。

## AUDIT-01 问题登记

| ID | 处理结果 | 说明 |
|---|---|---|
| CD-01 | CLOSED（承接既有 CORE04 证据） | 历史 worker 与数据库/临时目录延迟关闭已在上一批隔离测试关闭；本批全量回归保持通过。 |
| CD-02 | CLOSED（本批） | 写入前、提交后异常、精确对象回读和父/子完整状态核验；无证据时 UNKNOWN/未确认、不重试。 |
| CD-03 | CLOSED（程序性，本批） | App 稳定路由拥有者执行离页清理；在途旧详情/刷新结果不能复活。可见 GUI 仍 NOT_RUN。 |
| CD-04 | CLOSED（程序性，本批） | 趋势截断提示使用趋势样本摘要而非健康列表标志；QML 组合覆盖。 |
| CD-05 | DEFERRED | 文件全局信号与重复导航守卫留在集成治理，不属于本批。 |
| CD-06 | CORRECTED / HISTORICAL TEXT PRESERVED | CORE03 曾将“有未确认问题时阻止解决”写成行为；实际允许将父记录标记解决并保留未确认子问题。DEVICE_CORE04_REPORT 已明确勘误，本批继续沿用；不改写历史原文。确认问题不等于解决父记录，解决记录不表示设备修复。 |
| CD-07 | CLOSED（本批小项） | 参数组合错误提示与重复 objectName 已修复并测试。 |
| PR-01/02/03/04、DG-01 | DEFERRED / 未证实性能问题 | 按任务书保留十万记录查询、重复趋势扫描、实验隔离与多连接、GUI 同步采样及 ShellBridge/实验资产治理；本批未以功能测试臆断性能问题。 |

## 三份覆盖台账更新与 43 项稳定 ID

- `v2/verification/V2_COVERAGE01_43_UI_MATRIX.md`：仅追加本批 MMLR 状态和 GUI 责任说明；43 行稳定 ID 原样保留，未增加、删除或重编号。
- `v2/verification/V2_COVERAGE01_FUNCTION_LEDGER.md`：追加设备收口事实与 CD 登记，更新本批回归边界；不把代码存在写成可见界面验收。
- `v2/verification/V2_COVERAGE01_GAPS_AND_MMLR_ROADMAP.md`：补充本批 closed/deferred 和下一步责任，不启动新批次；长期路线及来源索引保留。
- 全文稳定 ID 的实际计数与唯一性核对列于差异检查日志；如检查失败则报告不可交付。

## MMLR 总结

- **Model：PASS（本批隔离程序范围）**——完整对象、版本、任务/笔记关系、有限查询、句柄所有权与异常后事实核验。
- **Material：PARTIAL**——延续微光页面和现有组件，只修正测试/状态绑定所需内容；没有进行设计重构或可见视觉复核。
- **Lighting：PASS（程序性）、PARTIAL（人工体验）**——取消、未知、预览过期、提交未确认、截断和身份变化均有准确的程序反馈；键盘焦点、两种尺寸、截图与人工观察未运行。
- **Rendering：BLOCKED / NOT_RUN**——真实可见窗口、DPI、交互响应、CPU/RSS 与截图未验。离屏 QML 真实加载 App 只能证明程序性绑定，不等于 Windows 可见渲染通过。

## 保留限制与最小人工复核

1. symlink/reparse/hardlink fixture 在本环境被 Windows 安全策略拒绝，因此链接行为未取得可执行 fixture 证据。实际输出仍通过 Windows handle 身份及链接数检查，未知身份时不删除文件；若目标运行环境不能提供该句柄检查，应保持相关导出禁用。
2. 本报告没有宣称全量 V1 通过；只跑了明确相关的 9 个 V1 测试模块。既往 13 项 V1 失败保留，V03B 仍 UNRESOLVED。
3. 原生 Git clone/fetch 未通过；GitHub API 源码树核对不替代 Git 原生检出。
4. 未启动真实 GUI、未输出截图、未测窗口尺寸/DPI/焦点/进程资源。桌面授权恢复后仅需人工核对设备监测/档案、历史趋势截断提示、健康记录确认/解决状态、自检确认弹窗离页失效，以及 900×650 / 1366×768 的页面可达性和关闭清理。
5. 完成后停止，等待总控独立审核及 Antigravity 基于最终固定提交只读复审；不启动 APP-CORE01。
