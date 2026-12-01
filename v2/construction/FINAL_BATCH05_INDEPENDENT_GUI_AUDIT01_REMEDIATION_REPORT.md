# FINAL-BATCH05-INDEPENDENT-GUI-AUDIT01 整改报告

## 结论摘要

本地候选完成 DEF-AUDIT-01、02、03、04、06 的源码整改及定向程序验证；DEF-AUDIT-08 仅同步过期源码身份钉定，原 `static_only` 执行状态保持不变。DEF-AUDIT-05 只形成能力拆分方案，等待专项批准；DEF-AUDIT-07 安全审查已形成结论，但安全插件钉定未修改，`final_batch01` 仍是发布硬阻断。

定向 EE01 `gui_closure04` 共 21/21 PASS；此前保留真实 RED（20 PASS、1 FAIL）。此次仅为 Qt offscreen 程序测试，不等于 Windows 可见 GUI 验收。FIX02、Batch04、Batch05 均未据此关闭。

## 身份与边界

- 分支：`v2-final-batch05`
- 整改基线 Commit：`739e4c1907d36dc2dd4c5209743b0ccb6e8ff53f`
- 基线 Tree：`2a2513a499c8a3bcc89d6ead1ce0b06c4c8d6a80`
- 基线 Parent：`60151262698b4be11dd2f2d313e66d7a469ceffa`
- 基线 `v2/app` Tree：`d347fb7f53ca369e3cc97c2cac9cc74246fa00fc`
- 原始审计 ZIP：`v2/verification/FINAL_BATCH05_INDEPENDENT_GUI_AUDIT01.zip`
- ZIP SHA-256：`268bbb3446f2a48c99d963bf0be727bccbe7092e0e7b38a474b8a13622bc1d7c`，与总控提供值一致。

V1 的 `src/`、顶层 `tests/` 无差异；不修改 `main`。未执行真实外部任务、未连接正式用户数据、未使用 Computer Use、未推送或发布。

## 缺陷责任矩阵

| 责任 | 本轮结果 | 修复与证据 | 限制/后续 |
|---|---|---|---|
| DEF-AUDIT-01 导航上下文丢失 | 已修复，待 Windows 原生复验 | 延迟导航保留 route、section、favorite 与 target 定位参数；显式放弃草稿后恢复原待执行导航动作。 | 原生可见 GUI 未运行。 |
| DEF-AUDIT-02 命令面板恢复动作丢失 | 已修复，待 Windows 原生复验 | 选择另一工作空间时，命令面板打开状态下先保存待恢复动作；通过离页守卫后只消费一次。新增同页换对象反例，见下方 RED/GREEN。 | 搜索字符串由测试辅助器设置；候选选择以 Qt 测试按键事件覆盖。非真实桌面验收。 |
| DEF-AUDIT-03 关闭预检与后端拒绝不一致 | 已修复程序路径，待 Windows 原生复验 | `SessionLifecycleCoordinator` 先执行关闭检查再按序关闭资源；将 workspace-core、file-search 纳入检查。文件搜索忙碌、目录变更未决或任务未决会阻断关闭。关闭阶段失败时调用 QML 恢复入口；草稿在全部守卫成功前不销毁。 | offscreen 用例覆盖关闭恢复逻辑，但不是完整 `main()` 进程关闭集成或 Windows 生命周期验收。D-UAT02-02 仍 OPEN。 |
| DEF-AUDIT-04 ZDButton 主操作样式判定 | 已修复并程序验证 | `tone="auto"` 时使用 `highlighted` 决定 primary/secondary；显式 danger、secondary、quiet 优先。对双主题、双密度及 hover、pressed、disabled、focus、鼠标与键盘激活进行渲染属性测试。 | 产品窗口实际颜色仍待原生 Windows 目视复验。审计所称96处按钮与源码检索口径不完全对应，统一组件规则覆盖所有调用点，但未声称逐项人工核对96处。 |
| DEF-AUDIT-05 工作流草稿编辑与手动执行许可耦合 | 未修改，待专项批准 | 提交最小能力拆分方案：①禁用态草稿查看/编辑；②隔离持久配置许可；③手动运行许可；④工作流/目标任务授权。编辑能力不自动授予运行能力。 | 未启用 `--dev-workflow-manual-run`，未修改隔离边界。等待总控批准后再施工。 |
| DEF-AUDIT-06 Bridge 未连接时 QML 类型/状态异常 | 已修复并程序验证 | 工作空间执行和用户应用 Bridge 增加类型完整的拒绝式 fallback；`canCancelRemaining`、`cancellationRequested` 等布尔项有确定值，未连接时返回不可用且不放宽能力。 | 程序性 QML 测试；原生 Windows 未运行。 |
| DEF-AUDIT-07 安全插件主程序哈希过期 | 审查完成，阻断仍在 | 原 pin 的 main.py SHA 为 `2165d6bbee701aaae4f88effc337c0df24e7549251b96fb31643a4680dcd2f1b`，来自 `44b6decdd885ad0111e5f96e9cb7d9d2b59de215`。审计基线 main.py SHA 为 `c7d0027661c059499a59965947b0cad3b4f7c9a6c79782b0ffc48d04292ec55e`；本轮实际 SHA 为 `2f3d17ab5aa020f59737a24188cb630b86b99537f9ff127343bcbb3826a62b36`。 | 不更新安全插件 pin；`final_batch01` 继续 BLOCKED，等待独立安全复核及总控批准。 |
| DEF-AUDIT-08 static_only 文件身份哈希漂移 | 哈希已同步，执行锁不变 | `v2_full` 中 `test_workspace_core_qml.py` 的源码 SHA 更新为 `2c9861702a503dffa9a3f2db400df8e61abf86874a8d5409e089f3ee1660783b`。仅核验身份，未运行 `v2_full` 或其他 static-only 范围。 | 五个 static-only 均继续锁定、未执行。 |

> 注：DEF-AUDIT-08 的 SHA 应以提交后清单和文件复算结果为最终值；本报告写入前的清单差异复核显示该值为 `2c9861702a503dffa9a3f2db400df8e61abf86874a8d5409e089f3ee1660783b`。如复核发现任何字符差异，应先纠正报告再提交，不能以哈希钉定替代源码来源核查。

## 草稿保护实现

`WorkspaceCoreBridge` 增加显式关闭放弃授权快照，快照绑定工作空间身份、版本、保存态和当前草稿内容。dirty、stale 或管理操作未决时不允许签发。关闭预检只验证授权及快照仍匹配，不提前清空草稿。

离页准备阶段保存可恢复快照。若目标路由提交失败，恢复草稿；若数据库版本已变化，恢复后标记 stale，防止覆盖新版本。命令面板同页切换工作空间现在也经过 `prepare_retarget_navigation()`，避免当前路由相同导致普通导航守卫短路。恢复动作在成功导航前保留，拒绝时草稿和定位信息均留存。

`main.py` 将 workspace-core 与 file-search 注册进现有 `SessionLifecycleCoordinator`。协调器先检查所有守卫，全部通过后才按顺序关闭资源；失败时 QML 恢复窗口及草稿会话。没有新增自动保存或强制丢弃路径。

## RED → GREEN 与测试证据

- RED：`ee01-20261201T100418075744Z-summary.json`，`gui_closure04` 21 节点中 20 PASS、1 FAIL、0 ERROR。失败节点 `test_new_routes_are_registered_and_existing_navigation_guards_remain`。实际 Qt 键盘事件在工作空间草稿 dirty 后通过 Ctrl+K 打开命令面板，并以方向键/Enter 选择另一个工作空间；因为当前仍是 workspace 路由，普通导航预检未调用，`blockedNavigationAction` 为空。这是状态机反例，不是测试装配错误。
- VERIFY：`ee01-20261201T100816516231Z-summary.json`，该范围 21 节点通过 EE01 精确范围核验。
- GREEN：`ee01-20261201T100818113208Z-summary.json`，21 PASS、0 FAIL、0 SKIP、0 ERROR，退出码 0，执行 12.563 秒。
- 覆盖：脏草稿导航/取消/明确放弃、守卫拒绝后草稿保留、同页对象切换、关闭失败后的状态恢复；双主题/双密度按钮状态与对比度；无 Bridge 时安全类型 fallback；命令面板候选导航不产生任务或执行写入。
- 运行环境：Python 3.12.4、pytest 7.4.4、PySide6 6.8.3、Qt `offscreen`。
- 补充静态检查：5 个已修改 Python 文件通过内存 `compile()`；`git diff --check` 通过；8 份精选证据与 `SHA256SUMS.txt` 一致。

程序测试不代表 Windows 原生 GUI、DPI 或可见控件验收。没有宣称已通过真实 Windows 键鼠、窗口关闭或像素颜色验收。

## DEF-AUDIT-07 安全审查记录（不解除门禁）

历史 pin 对应 main.py 与当前文件差异应由独立审查后再决定是否更新 pin。本轮检查 pin 到审计基线的 Git 差异：旧导航守卫的授权判断改为读取 `application_direct_launch.navigationBlocked`，并安装 workspace-core 导航守卫；本轮新增的 main.py 变更仅注册 workspace-core/file-search 关闭前检查及失败时的 QML 恢复回调。未增加子进程、命令行参数、后台调度、默认执行、外部程序启动或正式数据库选择逻辑。

默认无参数启动走产品会话装配，数据目录由 `resolve_persistent_data_root(profile="product")` 选择为当前用户 `LOCALAPPDATA\Zhangdeng\profile` 下的 V2 本地数据根；与正式 V1 数据库隔离。开发实验需明确提供对应许可参数和隔离数据库模式，不能由无参数启动隐式选中。服务装配只注册能力，不等同于触发业务动作。

启动路径及功能检查：

| 项目 | 审查结果 |
|---|---|
| 子进程 | 本轮未增加子进程启动路径。插件的导入探针只接受固定 `sys.executable -B v2/app/main.py --batch01-import-probe` 形式及审核过的 cwd、环境、超时、无 shell 条件；通用 `subprocess.run` 必须先取得精确命令票据，配对的单次 `Popen` 消费票据，其他调用 fail closed。 |
| 默认启动 | 普通启动选择正常产品会话，不自动启动应用、工作流、规则任务或文件操作；此为代码审查结果，本轮未启动产品进程。 |
| 自动化/后台 | 上一会话自动化授权在初始化时撤销，全局/规则授权不恢复，调度监听请求默认关闭；没有后台定时消费者自动恢复。设备监测服务可装配但处于 idle，采样须用户操作。 |
| 工作流/外部动作 | 草稿配置、工作流运行许可及每次任务/目标授权仍分离；工作空间应用启动仍需要身份核验、预览、许可与确认。本轮未授予 `workflow-manual-run`。 |
| 插件其他拦截 | 插件仍拦截/限制 Tk 窗口、`webbrowser`、`os.system`/`os.popen`/`os.startfile`、socket 连接及未经审核的子进程，并将 Qt 测试固定到 offscreen。插件文件 SHA 未变。 |

上述是源码与插件合同静态审查，不是运行时安全认证。安全插件原 SHA `d8e95a0a1411ef832c365a33c601bb0ef0c283c939537f17f5bce7eafbf90f64` 保持不变；禁止替换 pin、绕过或弱化插件。`final_batch01` 仍为发布硬阻断，须先经独立安全复核及总控批准。

## EE01 与测试清单

- `approved_nodes.json` SHA-256 保持 `3e306f1ee43da05e596c4662dd1fef5c0404dcfd3cabd34602a95072ea9f8268`；未改节点身份或执行权限。
- `test_scopes.json` 的源码 SHA 仅随已核验代码变化同步；`EXPECTED_CATALOG_SHA256` 与实际目录同步为 `927311931faa6e035d9389a10e6a1db63ad6b1151304b7afc8f137a2e67000aa`。
- 当前清单 34 个范围：29 个 approved（380 节点），5 个 static-only。static-only：`app_security`、`knowledge`、`v09_safe`、`v1_safe`、`v2_full`；全部未运行。
- 仅对 GUI 定向范围执行上述 verify/run；未执行完整29范围 verify 或回归。
- 11 个 `@v09` 外部源码 pin 的来源仍未验证，保留原状态。

## 本轮改动文件

产品/测试：

- `v2/app/command_nav_bridge.py`
- `v2/app/file_search_bridge.py`
- `v2/app/main.py`
- `v2/app/qml/App.qml`
- `v2/app/qml/components/ZDButton.qml`
- `v2/app/qml/pages/WorkspaceCorePage.qml`
- `v2/app/shell_bridge.py`
- `v2/app/tests/test_gui_closure04.py`
- `v2/app/workspace_core_bridge.py`
- `v2/tools/test_runner.py`
- `v2/tools/test_scopes.json`

另新增本报告和 `v2/verification/FINAL_BATCH05_INDEPENDENT_GUI_AUDIT01_REMEDIATION/` 下本轮 RED、VERIFY、GREEN summary、校验清单及原始运行日志包。原始运行日志按字节保存在 `RAW_RUN_LOGS.zip`，ZIP SHA-256 为 `0f7905ba0168fa7acdda0c6c4b8ac3ede20c54d6df8364cef14e864a92382624`；`SHA256SUMS.txt` 记录解包后 8 份日志/summary 的逐文件 SHA-256。原始审计目录、原始 ZIP 与 `v2/tools/evidence/` 中历史文件未覆盖、未删除、未整体暂存；其未跟踪证据保留在工作区。

## 状态与后续责任

- 已修复、待原生验证：DEF-AUDIT-01/02/03/04/06。
- 待专项批准：DEF-AUDIT-05 能力拆分方案。
- 安全发布阻断：DEF-AUDIT-07，等待独立复核及总控批准；插件 pin 不变。
- 已同步但未运行：DEF-AUDIT-08，五个 static-only 继续锁定。
- Windows 可见 GUI 未运行；D-UAT02-02 保持 OPEN；N-05 保持 PARTIAL；1920×1080 原生环境限制保留。
- FILE-CORE03 继续 LOCKED；V03B 继续 UNRESOLVED；五个 static-only 继续锁定。
- FIX02、Batch04、Batch05 均未关闭；本报告不作设计冻结或产品整体 PASS 声明。

## Git 回执

本地独立提交建立在本报告所列整改基线上，V1/main、远端分支及发布状态均不变。最终 Commit、Tree、Parent、报告 SHA-256、保留的未跟踪历史证据及回退锚点由同批本地交付回执记录；避免在报告内容中写入自身 Commit 或 Tree 造成循环引用。
