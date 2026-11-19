# APP-CORE03｜受控执行与运行结果核验报告

日期：2026-11-19
仓库：`w1608489012-star/zhangdeng`
施工分支：`v2-app-core03`
任务书提交：`b0ae0ecb0c64fe654655a94df9b4c89e511feec6`
产品基线：`13c1086597c7ce2226606980933531d9b19f4ccb`
任务书源树：`0c0108a027dcc10a198294950b31caa39e6797dd`

## 结论

- **安全前置 AP02-01/02/03：程序性 PASS。** 在隔离 SQLite 与合成应用目标内完成事件/审计一致性、未解决任务恢复与关闭、路径身份和写入因果核验。
- **APP-CORE03 固定替身模拟：程序性 PASS。** 显式隔离执行模式真实调用 V1 一次性授权消费链，执行端仅为固定的进程内测试替身；成功、失败、未提交、未确认、未知及准入等待均有状态与审计回读。
- **真实程序运行：NOT_RUN。** 没有调用真实启动器、ShellExecute、CreateProcess、外部进程、窗口激活或扫描接口。模拟提交和模拟结果不代表现实程序启动。
- **可见窗口与人工交互：NOT_RUN。** 本批未恢复桌面控制、未启动 V2 可见窗口；离屏 QML 检查仅作程序装配证据。
- **V03B：UNRESOLVED；FILE-CORE03：LOCKED。** V1 保持冻结。无合并、发布或 APP-CORE04 施工。

## 范围与实现

本批在 V2 独立应用领域适配层中完成，不修改 V1 `main`、`src/` 或原测试：

- 新增 `application_task_facts.py`：对任务事件及权限审计进行有界、稳定 ID、只读快照核验；按各自记录顺序检查任务、事件和审计，不使用跨表时间戳伪造因果。
- 修复 `application_launch_preview.py` 与 Bridge：矛盾事件、未知/截断/重复/顺序错误均 fail-closed；加入未解决任务恢复复核和关闭保护。只有确认未尝试且状态可复核的任务才可安全取消；运行中或未知任务不会被关闭流程冒充为已取消，临时数据放弃需明确动作。
- 加固 `application_catalog.py`：在 V1 读取前把 DB 目标路径和完整身份绑定到固定合成目标；隔离库中设置跨 SQLite 连接的保护触发器；核对 V1 实际返回目标、关键身份字段、授权变化及操作前后的精确审计水位。无法建立唯一提交因果时报告 UNKNOWN，不猜测“最新目标”。
- 新增 `application_execution_lab.py` 与窄 Bridge；只在同时指定 `--dev-isolated-db --dev-app-lab --dev-app-execution-lab` 时装配。普通演示和既有 APP-CORE02 授权后立即取消模式不新增执行入口。模式不可用时执行按钮保持关闭。
- 固定替身不接受用户输入命令、任意路径或程序对象。每次模拟须独立确认并绑定目标、任务、场景、版本/授权和有效期；过期、权限漂移、重复消费、身份变化及未解决任务均拒绝继续。
- QML 只显示脱敏对象摘要和模拟状态；不暴露原始路径、完整 ID、授权 token、审计 JSON 或真实 PID。窗口关闭时先核验/保护未解决任务，再等待适配器资源收束。

### 状态语义

| 场景 | V1 一次性授权门 | 测试替身 | 可核验结果 | 安全处理 |
|---|---|---|---|---|
| 成功观察 | 消费一次 | 被调用一次 | `simulated_success` | 仅标为模拟观察成功 |
| 替身失败 | 消费一次 | 返回固定失败 | `simulated_failure` | 保留失败任务/事件/审计 |
| 请求未提交 | 消费路径按场景记录 | 不生成提交回执 | `simulated_not_submitted` | 不描述为已启动 |
| 已提交但未确认 | 消费一次 | 提交后无确认 | `simulated_unconfirmed` | 保留待核实语义，不报真实成功 |
| 执行区间未知 | 消费/结果链出现未知 | 不重试 | `unknown` | 锁住后续执行；只读恢复/明确放弃 |
| 协调准入等待 | 不消费授权门 | 不调用 | 等待/未尝试 | 不自动重试，只能显式取消 |

结果审计与 V1 任务、事件、执行门事实按本次操作水位做精确关联。独立 SQLite 回读是断言依据；QML 文案不是提交成功证据。



### 实际测试命令

以下均使用现有 Python 3.12.4 虚拟环境和临时/隔离数据；QML 自动化设置 `QT_QPA_PLATFORM=offscreen`，没有启动可见窗口。

- AP03 定向：`python -m pytest -vv v2/app/tests/test_app_core03.py`
- APP01/02/03 定向：`python -m pytest -vv -rs v2/app/tests/test_app_core01.py v2/app/tests/test_app_core02.py v2/app/tests/test_app_core03.py`
- V2 全量：`python -m pytest -vv v2/app/tests`
- V1 指定 13 模块：`python -m pytest -vv tests/test_v02.py tests/test_v03a.py tests/test_v03c.py tests/test_v04a.py tests/test_v04c.py tests/test_v05a.py tests/test_v05a_fix01_win32_abi.py tests/test_g6b_win01_fix02_monitor_poll.py tests/test_sb005b_quick_commands.py tests/test_sb005c_fix01.py tests/test_sb005c_text.py tests/test_sb005d_diagnostics.py tests/test_sb005e_navigation.py`
- V09：在隔离 V09 实验工程根目录运行 `python -m pytest tests -vv`；该工程只读使用，未改动其源码。
- 编译：`python -m compileall -q v2/app`

## AP02 前置缺陷 RED→GREEN

| 审查项 | RED 复现 | 修复与 GREEN |
|---|---|---|
| AP02-01 事件顺序/状态/审计矛盾 | 两项初始回归复现：额外执行事件、错误 `previous_status` 被误核验 | 严格校验有序合法链与每条审计归属；对应回归进入最终全量套件 |
| AP02-02 未解决任务恢复/关闭 | 两项初始回归复现：缺少关闭复核，未知任务有被关闭逻辑误取消风险 | 新增复核、未尝试取消和明确放弃保护；运行中/未知任务不自动取消 |
| AP02-03 跨连接路径与提交因果 | 初始 RED 中“启用操作期间身份字段并发改变”复现了旧回写误报；注册错误返回 ID 已是安全行为 | 保护目标身份，并以精确返回 ID、静态身份字段与审计水位核验提交；对应测试通过 |
| AP02-03 路径竞态控制 | 初始 RED 文件中一条调用了当时尚未加入的保护 API，不能作为有效产品 RED，已排除计数。随后以测试副本关闭保护触发器做负向对照，第二连接成功改写合成目标并在 `mutation_rejected` 断言处失败 | 同一保护开启的路径竞态回归通过；越界合成哨兵未被 V1 检查 |

RED 原始运行是 6 failed / 1 passed，其中 5 项为有效复现、1 项是上述测试装配问题；不得将 6 项全数计作产品缺陷。负向对照和修复后单测分别见 `APP_CORE03_RED_GUARD_DISABLED_SANITIZED.log`、`APP_CORE03_GREEN_PATH_GUARD_SANITIZED.log`。

跨连接触发器验证的是本批隔离 SQLite 目标；它不证明任意外部进程、恶意修改数据库 schema 或不受控正式数据库场景的普遍竞争安全。

## 自动化与回归

环境：Windows Python 3.12.4、PySide6 6.8.3、pytest 7.4.4；隔离临时数据库和合成应用文件。QML 测试使用 offscreen，仅作程序性验证。

| 检查 | 真实结果 | 状态与证据 |
|---|---:|---|
| AP03 定向领域/Bridge/QML | 17 passed，11.49 秒 | PASS；`APP_CORE03_DOMAIN_SANITIZED.log` |
| APP-CORE01/02/03 定向 | 59 passed / 2 skipped，38.07 秒，exit 0 | PASS；两项为 Windows 策略拒绝创建的合成 hard-link/symlink 夹具，未宣称通过；`APP_CORE03_TARGETED_DETAILED_SANITIZED.log` |
| V2 全量 | 351 passed / 6 skipped，171.49 秒，exit 0 | PASS；6 项链接/重解析夹具受 Windows 策略限制；逐项原因见 APP_CORE03_V2_SKIP_REASONS_SANITIZED.log；`APP_CORE03_V2_FULL_GREEN_SANITIZED.log` |
| 指定 V1 相关 13 模块 | 246 passed / 4 skipped，34.77 秒，exit 0 | PASS；V1 源码和测试未修改；4 项为平台时区能力与 Windows-only 条件跳过；逐项原因见 APP_CORE03_V1_SKIP_REASONS_SANITIZED.log；`APP_CORE03_V1_RELATED_GREEN_SANITIZED.log` |
| V09 隔离实验原测试 | 50 passed / 30 skipped，0.62 秒，exit 0 | PASS；运行于 V09 工程目录；逐项原因见 APP_CORE03_V09_SKIP_REASONS_SANITIZED.log；`APP_CORE03_V09_SCOPE_SANITIZED.log` |
| `compileall -q v2/app` | exit 0 | PASS；`APP_CORE03_COMPILEALL.log` |
| 空白检查 | 变更源码、测试、报告与台账未发现行尾空格 | PASS（因工作副本没有 Git 元数据，未声称运行原生 `git diff --check`）；`APP_CORE03_WHITESPACE_CHECK.log` |

### 跳过原因补充记录

- V2 6 项：两个 synthetic hard-link/symlink 夹具创建被 Windows 策略拒绝；设备闭环中的 symlink、hard-link、目录 symlink 夹具不受当前策略支持；文件搜索的 synthetic symlink 创建也被拒绝。未把这些路径称为已通过。
- 指定 V1 4 项：两项 DST 用例无法在当前环境切换本地时区；两项 Windows native API 验收明确延期至真实 Windows 11 SOP。
- V09 30 项：17 项 durable-journal 与 12 项 sandbox-file 用例为 POSIX-only 实验，另 1 项是仅供非 Windows 环境验证的负向探针。
- 三个补充命令均为 exit 0，完整 -vv -rs 输出分别位于 APP_CORE03_V2_SKIP_REASONS_SANITIZED.log、APP_CORE03_V1_SKIP_REASONS_SANITIZED.log、APP_CORE03_V09_SKIP_REASONS_SANITIZED.log。首轮补充命令的相对重定向路径和 V09 pytest 环境曾设置错误，已改用绝对证据路径及现有 Anaconda pytest 路径后成功；这些是运行器设置问题，不计作产品测试失败。

### 非门禁的错误范围运行记录

曾在临时不完整副本上误运行仓库根 `pytest tests`：首次因缺少根级 `tools/` 等依赖而无法收集；补入有限的远端辅助文件后收集了 774 项，结果 767 passed / 22 failed / 15 skipped。该命令不是任务书规定的 V09 专项，也不是本批 13 个 V1 模块回归。副本没有完整仓库根资产，结果不用于宣布通过或归因本次 V2 改动；完整脱敏日志 `APP_CORE03_ROOT_SUITE_DIAGNOSTIC_SANITIZED.log` 供总控检查。最终 V09 专项仍为上表 50/30；V1 指定回归仍为 246/4。此前 V2 首轮 31 项 QML 失败来自可选 Bridge 上下文未声明，已修复安全访问后重跑全量为 351/6；首次与最终日志分别保留。

## 三层覆盖台账更新与 43 项责任

已更新：

- `v2/verification/V2_COVERAGE01_43_UI_MATRIX.md`：稳定 UI ID 32（应用/任务总览）、33（应用登记）、35（任务/授权历史）的 APP-CORE03 补记；原 43 项 ID 未重排。
- `v2/verification/V2_COVERAGE01_FUNCTION_LEDGER.md`：新增受控模拟执行的实现、证据、状态和风险。
- `v2/verification/V2_COVERAGE01_GAPS_AND_MMLR_ROADMAP.md`：记录本批范围、Rendering 未验及保留责任；未启动后续模块。

本批只实现一个隔离任务链，不代表通用任务中心、权限管理中心、窗口切换、真实应用运行或 43 项 UI 已完成。

## MMLR 验收

| 层 | 状态 | 依据 |
|---|---|---|
| Model | **PASS（程序性/隔离范围）** | V1 TaskService、PermissionService、ApplicationLaunchRequest 与 LocalStore；隔离 SQLite；严格对象身份、版本/权限复核、一次性授权 claim、任务事件/结果/审计回读、未知状态保护及 RED/GREEN 测试 |
| Material | **PARTIAL（程序性）** | 复用现有微光 Apps 页面及 Bridge 结构；QML 装配和脱敏边界通过自动化。未进行可见窗口检查，不能给视觉完成结论 |
| Lighting | **PARTIAL（程序性）** | 失败、未提交、未确认、未知、等待授权、拒绝和取消各有区分；人工可读性/焦点/确认节奏未验 |
| Rendering | **NOT_RUN** | 未启动窗口、未截图、未执行鼠标键盘或显示尺寸验收；offscreen 不是可见 GUI 证据 |

## 安全边界及遗留

- 仅在实验开关明确开启后使用测试替身；默认演示和普通 APP-CORE02 模式无模拟消费入口。
- 不连接正式用户库，不访问个人目录/文件，不启动应用或外部程序，不扫描进程、不激活窗口、不修改系统。
- 未证明正式数据库及任意外部竞争者上的全局串行安全；本批只对受控实验 DB 提供双连接核验。
- 人工可见 GUI、跨进程/长时恢复验收为 NOT_RUN；不能由自动化测试抵扣。
- 保留设备 AUDIT-01/02、UAT03/04、设置支线、性能与发布治理等原责任；未裁决的 A/B/C/R 视觉路线继续待裁决。
- 原生 Git 远端读取未成功：网络权限获批前一次得到 DNS 解析失败；获批后 DNS 可达，但受管 Windows 会话中的 Git credential-manager 无法启动（NtCreateDirectoryObject access denied），且未开启终端凭据提示。没有打印或复制任何凭据。通过已授权 GitHub API 核对基线 tree/blob，并在提交后回读远端 ref/commit/tree/blob；不冒称 native clone/fetch。

## 文件清单

源码/测试：`v2/app/application_execution_lab_bridge.py`、`v2/app/application_launch_preview_bridge.py`、`v2/app/main.py`、`v2/app/shell_bridge.py`、`v2/app/domain/application_catalog.py`、`v2/app/domain/application_execution_lab.py`、`v2/app/domain/application_launch_preview.py`、`v2/app/domain/application_task_facts.py`、`v2/app/qml/App.qml`、`v2/app/qml/pages/AppsPage.qml`、`v2/app/tests/test_app_core03.py`。

测试证据位于 `v2/verification/evidence/APP_CORE03_*`。本地工作副本无 `.git`，提交范围按远端任务书 tree `0c0108a027dcc10a198294950b31caa39e6797dd` 精确构造；不包含本地无关设备闭环日志或临时 V09 runner 辅助文件。

## 远端交付

最终分支、commit、tree 和提交源码 blob 将在推送后通过 GitHub API 再次读取核验。最终远端完整 SHA 同步记录于本次交付消息；不合并、不发布。
