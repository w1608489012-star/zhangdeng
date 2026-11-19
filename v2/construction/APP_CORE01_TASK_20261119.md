# 掌灯 V2｜APP-CORE01 应用登记与权限管理

日期：2026-11-19
状态：待施工，不代表已实现或验收。
唯一施工分支：v2-app-core01
唯一产品基线：v2-device-core-closure01 @ fbbda61f404092098375270feca1ce9abe6ec092
开工前核对远端 ref/commit/tree、任务书及父提交；漂移停止报告，不覆盖、不强推。

## 0. 产品任务与边界

原设计书继续落地：从“设备”转向“应用与权限”主要功能体系。首批任务链为首页/侧栏进入应用与权限 → 查看已登记合成应用及授权 → 选择具体合成 .exe 目标 → 预览登记及其明确授权副作用 → 取消或显式确认 → 从真实隔离库读取登记状态、身份及审计 → 停用/撤权、重新启用/授权 → 重新验证目标 → 对失效目标显示不可用及明确重新登记路径。所有业务仅限本次临时隔离实验，不真实启动应用。不是新执行引擎、通用审批中心或窗口切换模块。

依据当前树 v2/verification/V2_COVERAGE01_43_UI_MATRIX.md 第32项 skills-apps-tasks、第33项 skills-apps-tasks-apps、第34项技能目录、第35项任务与权限记录、FUNCTION_LEDGER、GAPS_AND_MMLR_ROADMAP，以及 V1 app.py 技能/应用/任务中心和既有接口。只完成第32/33项明确子集，提供与本批实际应用授权关联的有限审计；第34/35项其余技能管理/通用任务审计、第26/27项窗口及工作空间运行视图仍待施工，不以局部视图冒充全功能。原43个稳定 UI ID 不变。参照 MMLR 标准独立分支，不合并；第12/13轮原始候选资料未完整归档，第15轮 A/B/C/R 未冻结。短期不立项 V3，延续“灵活的胖子”。

## 1. 真实 V1 契约与复用

固定基线：
- src/super_brain/applications.py：ApplicationRegistry.register/validate_target/validate_launch_snapshot、inspect_executable；现有身份字段 device/file_index/size/modified_ns，完整路径且存在 .exe，解析 canonical_path。此验证不是 PE 格式、恶意软件检测、数字签名或安全信任证明。合成 .exe 故意不可运行，不称真实有效程序。
- src/super_brain/tasking.py：TaskService.register_application/set_application_enabled 在执行锁内复用 V1 注册/更新，并通知情境目标状态改变；保留 V1 既有副作用。不要绕过 service 直接更新授权表或另建重复 schema。
- src/super_brain/storage.py：register_application 对 canonical_path 的已有记录是 reauthorize，更新身份并重新启用 target 和 app.launch/application.launch grant，写入 application_registered 或 application_reauthorized audit；set_application_enabled 同步 target/grant 并写 application_grant_changed。**登记同时授予目标启动权限是 V1 既有契约，并非纯收藏。** 本批不能把登记误称为不授权，也不能把临时 grant 说成已获真实执行许可。V1 permission_audit 的 details 有路径原文，禁止直接暴露。
- src/super_brain/permissions.py：PermissionService.check_application_launch 是既有检查门，验证技能启用/声明权限/不联网/目标 grant/登记身份；仅在合成目标范围内按需调用检查（或等价复用只读验证）；不得调用 authorize/approve/execute/launcher 创建任何执行许可、启动任务或进程。显示目标登记状态、grant、全局 app.launch 技能状态、身份验证及本批执行 LOCKED 五个不同维度。权限检查通过也不代表可运行。
- src/super_brain/skills.py：读取内置技能的 app.launch 状态和声明，明确 V1 manifest 是能力合同而非 V2 已提供功能；不开放全局技能开关、其他权限种类或任意权限编辑。

不修改 V1 src/tests/main、不迁移正式库、不重复建数据库。优先在 main 的隔离会话所有者下复用 workspace_core.tasks/store（同线程），独立 app catalog domain/bridge/context property，避免把所有新属性塞到 ShellBridge；保持明确资源所有权与关闭顺序，不能由新 adapter 关闭共享 store。只允许新的显式 --dev-isolated-db --dev-app-lab 受控模式（与 plan/file/device lab 互斥）；默认 demo、其他 lab 禁止本模块写登记/授权；在所有模式下真实启动入口不可用。保留已经存在的 app.setQuitOnLastWindowClosed(False)，AUDIT-02 关于缺失该行的指控经固定源码核对撤销（不重复修改）。

## 2. Model：受控目标、明确确认、审计

### 2.1 范围与身份
在隔离根内生成专用固定目录和非可执行合成 .exe 夹具（至少两个重名不同目录的目标、一个不同名、一个已登记/停用或预置的合成状态）；不要扫描 PC、调用系统安装程序清单或启文件选择器访问任意真实路径，不找真实应用/签名/进程/窗口，不读任意文件正文，不执行外部进程。界面以合成相对路径/逻辑目录区别同名目标，用户可选未登记合成目标。仅可在 Python 侧维护本批固定目标白名单及真实完整路径，拒绝传入任意路径、UNC/相对路径穿越、无效后缀、非普通文件、目录重解析/符号链接、硬链接及身份替换；检查授权根及每级路径，验证 native Windows 重解析属性；明确允许的范围内才调用 V1 inspect/register，避免先解析不可信外部路径再拒绝。若平台不能保证关键边界，拒绝登记/重新授权；真实链接夹具测试受限须诚实标 SKIP/PARTIAL。禁止以生成夹具为由修改既存或身份不明文件，不复用 V1 原生文件重命名执行路径。

### 2.2 登记、启停及复核
- 列表与详情从隔离 SQLite 的 application_targets、permission_grants、skills 等实际记录读取，分页/有界展示（例如100条或明确更小合理上限，显示截断）；不假造状态。以稳定 opaque token 绑定完整内部 target ID 或候选身份、操作种类、会话/代次及预览时的相关状态事实，避免列表序号/同名/短ID误写。当前 UI 不显示宿主绝对路径、完整内部 ID、文件身份原值、原始异常和审计 JSON。
- 登记预览只读：显示合成目标相对位置、文件身份检查、当前是否已有 canonical path 对应登记、将产生的授权与结果（新登记/重新登记并恢复授权）。取消不产生 target/grant/audit 写入。明确确认后再次复核根、路径、完整身份、预览版本、现有 target/grant/skill 事实；目标缺失/替换、disabled/revoked 后旧确认、列表刷新/切页/重复确认使 token 失效。调用 V1 TaskService.register_application，核对存储目标、grant、审计及已知 V1 情境目标通知语义。不能暗中重新授权同一 canonical_path；重新登记需单独明确文字和确认。登记后不自动 prepare/approve/execute，不启动外部程序。
- 停用/撤权：绑定指定目标，明确反馈对以后权限检查的影响；确认后调用 V1 set_application_enabled(False)，核验目标和对应 grant。不得宣称已经终止任何运行进程。本批不存在运行中应用，仍无启动资格。
- 重新启用/授权：先检查登记身份仍一致及路径范围，预览当前权限与目标，再显式确认，调用 V1 set_application_enabled(True)。失效登记只允许明确重新登记，不自动更新身份。重复同一已启用/已停用请求不产生额外写入或显式拒绝，禁止无提示重置旧授权。若 target/grant 矛盾或 grant 缺失，不把 enabled 当有效授权，不静默修复；保留需核查状态，依据既有合法重登记行为处理。权限检查与身份复核不写入或修改文件。
- 准确处理 V1 内部事务提交（与设备模块一样，不能假称外层 rollback 撤销已提交动作）；记录具体操作前后目标/授权/对应审计事实，避免依据最新同文记录/时间戳猜测成功。故障前/后写入或回读不一致、notify_scenario_target_state_changed 异常可能形成部分提交，结论应为部分/未知或明确已核验事实，要求刷新而非自动重试。安全守卫在实际写入边界复核，禁止使用未验证的并发窗口作成功保证。
- 状态与审计：仅展示本次实验的应用登记、重新授权、撤权/启用相关记录（精准 target/skill/permission/action 查询，参数绑定、有限条数，不拉10万行扫描）；显示动作、决定、来源、时间及不足/矛盾，不能直接展示 details_json/绝对路径、原始异常、完整 ID。浏览、取消、预览只读；不伪造授权审计、不写虚假启动任务。不得把最后一次决定当当前有效 grant。限定本次场景记录，不称“全部任务与权限历史”。对原有其他业务 action 如未支持则明确范围，不擅自解读。

### 2.3 防回归
无可触发的真实 app launch/窗口激活/外部进程/打开文件操作；对 V1 launch/check/authorize 入口区分读验证和执行调用，用 mock/sentinel/调用计数证明确实无执行/permit/task 创建。其他已有 workspace/file/device 模式保持独立，尤其 FILE-CORE03 仍锁定。此批正常页面与显式操作必须真实接线，而非只展示假列表或空按钮。

## 3. Material / Lighting / Rendering
沿用微光组件和现有 apps 路由（App.qml 的 appsComponent 当前 PlaceholderPage），实现“应用与权限”实际页面。首批默认显示登记列表、选择目标及明确操作、选中详情、有限相关审计；其他技能/任务/运行窗口未接入可诚实标记，不新建大量空壳标签。区分相同名称不同位置，主/次动作、当前状态/身份失效/权限矛盾/未知/待确认、确认与取消，错误反馈清楚；不显示巨大工程审计文本。
- 所有登记、开启、撤权等权利变化都需要用户明确知道“此处只修改本次隔离实验记录；应用启动仍锁定”；无自动操作。离页由稳定路由所有者使选择/预览 token 和确认弹窗失效，不依赖即将销毁的 Loader 子页面；不会把旧目标提交到新目标。
- 界面按 900×650、1366×768 Qt 逻辑尺寸设计，列表滚动、详情、按钮及键盘 focus 作为真实 UAT 责任；保持新 bridge 信号窄，不高频全局刷新。不做全站视觉重构，不冻结 A/B/C/R。
- 用户先前明确中止桌面控制，未经新明确授权不得重新恢复控制、启动真实可见窗口。只做离屏合成 QML 实际 App 装配、路由与控制操作验证；如未获得许可，Rendering BLOCKED/NOT_RUN，不以离屏替代。提交精确手动验收命令/步骤（合成模式、两尺寸、dpi、focus、确认/取消、身份失效、关闭，不启动程序）；获得许可才能执行可见验收。程序查询耗时可基于有界夹具实际记录，不能宣称真实产品性能。

## 4. 既有设备遗留与全局安全责任（不在本批重新整改）
承接 DEVICE-CORE-CLOSURE01 与 AUDIT-02（固定 fbbda61f...）总控裁定：设备隔离程序性阶段通过、完整安全及体验仍 PARTIAL；撤销 AUDIT-02 关于 setQuitOnLastWindowClosed(False) 缺失的误判。保留：输出归属不明时整个 TemporaryDirectory.cleanup 仍可能移除待查文件、句柄初始化失败后 CRT fd 管理、已解决记录子问题确认异常恢复过度保守、正常健康写入与并发校验、CORE04 快速离页返回可恢复旧结果、报告重算在 GUI 主线程、三项链接夹具跳过。所有在正式导出/持久化/集成前具名逐项解决和验收。本批不开放、更改或扩大已有设备输出授权、不进行设备重构；不得将“进入 APP”当销账。若共享会话生命周期变更直接影响上述安全边界，先说明并确保不引入风险。
保留 AUDIT-01 CD-05 文件全局信号/重复导航守卫、PR-01~04 查询/趋势/多连接/同步采样、DG-01 ShellBridge/实验资产治理；UAT03/04 残留、独立设置支线、真实窗口/资源/系统身份限制；13项既往 V1 全量失败（V03B 八项 UNRESOLVED；FILE-CORE03 LOCKED；工作流3、私人库1、Tk滚动1）。无正式用户数据、真实文件执行、后台驻留、网络业务、外部启动、诊断修复、发布或合并。在三份覆盖台账保留上述责任与来源 SHA、未获批准的完整个人报告/自选路径输出等完整责任。

## 5. 验证与交付
新增定向测试覆盖：模式默认禁用/互斥参数；真实 V1 合成登记、授权及审计；取消无写入；同名不同目标、canonical path 重登记、旧 token/重复/停用与撤权、重新启用、身份变化/缺失/越界/链接/非exe；矛盾授权和全局技能停用、审计过滤/脱敏；并发漂移、故障提交前后及通知异常、正确记录不改其他目标；完整 App 离屏路由和弹窗 token 失效；无启动/permit/任务创建及合成文件事实前后保持。使用独立数据库读回，记录实际相关表快照与有意副作用；避免只靠某连接 total_changes 或 mock 证明整个库无写入。必要缺陷以 RED→GREEN，不能为凑 RED 伪造。安全证据只用合成数据，不公开真实路径及凭据。
V2 全量基线292 PASS/4 SKIP，相关 V1 168 PASS/1 SKIP，V09 50 PASS/30 SKIP；运行实际全量、当前 app registration/permission V1 相关回归及之前明确设备/快捷/V03C/V04C/diagnostics 子集、V09、compileall、授权路径 diff --check。报告全部命令/exit code/skip 原因/失败及重试，原生 git fetch/clone 如环境阻塞或未运行如实记录；API 快照严格核对来源/完整性，不冒充原生检出。
允许 V2 app catalog domain/bridge、必要 main/shell/App.qml/apps page/实验夹具与测试、报告/evidence/台账变更；不修改 V1 src/tests/main，不扩展其他模块，不创建正式库。交付 v2/construction/APP_CORE01_REPORT.md，真实功能、权限/身份/副作用证据、MMLR 状态 PASS/PARTIAL/FAIL/BLOCKED/NOT_RUN、三个 coverage 台账（43稳定 ID 唯一不变、长期路线/来源保留）、最终远端 ref/tree/blob、运行源码 SHA。失败或安全关键未知则阻断对应授权操作，不强行下一批。
交付后停止等总控审核。APP-CORE02 才考虑启动前计划/确认许可的合成闭环（实际启动仍另授权）及窗口能力分批落实；不自行启动下一批、不合并、不发布、不立项 V3。
