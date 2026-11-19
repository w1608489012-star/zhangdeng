# 《掌灯 V2》DEVICE-CORE04 施工与交付报告

日期：2026-11-19
仓库：`w1608489012-star/zhangdeng`
施工分支：`v2-device-core04`
任务书提交：`139e3435af5bf773faeaf33b536c783e58003f72`
产品基线：`v2-device-core03` @ `19c35f724144df581ad4b544102869af05e87131`

## 结论

隔离实验模式中的只读本地自检、脱敏诊断包、设备健康报告预览与受控离线 HTML 已实现并通过自动化回归。DEVICE-CORE03 的两项前置安全问题已用 RED→GREEN 证据收口。未启动真实可见窗口、未恢复桌面控制；渲染、键盘、窗口尺寸、DPI、截图及真实用户体验仍为 **BLOCKED / NOT_RUN**，离屏 Qt 测试不替代它们。

所有数据库和生成文件均限制在本次临时隔离实验根目录。没有访问正式数据库、个人文件或硬件扫描；没有外部进程、网络诊断、系统修复、提权或 V1 源码/原有测试修改。V03B 八项 Windows 原生重命名仍 **UNRESOLVED**，FILE-CORE03 仍 **LOCKED**。

## 基线核对与远端操作

开工前由 GitHub API 重新读取：`v2-device-core04` HEAD 为 `139e3435af5bf773faeaf33b536c783e58003f72`，tree 为 `6269139160e002ce11fc6f972c5f84ec4d6ccf5d`，父提交为指定产品基线 `19c35f724144df581ad4b544102869af05e87131`。任务书路径为 `v2/construction/DEVICE_CORE04_TASK_20261119.md`，内容从该分支完整读取。基线未漂移。

当前本地目录是任务运行器提供的文件快照，不是包含该 Git 历史和远端配置的原生工作副本。施工以此快照运行测试，远端源码将直接以 GitHub API 对指定基线创建提交并核对 ref/tree/blob；没有执行 `git fetch` 或原生 clone，故 **原生远端检出：NOT_RUN**。交付消息会报告推送后从远端读取的完整 SHA。

## 前置收口：RED → GREEN

| 问题 | RED 证据 | 修复与 GREEN 证据 | 状态 |
|---|---|---|---|
| 在途 QThreadPool 读取与关窗/临时数据库清理之间没有可验证的关闭状态 | `DEVICE_CORE04_RED_preconditions.log`：受控慢读取用例发现旧 `DeviceHistoryBridge` 没有 `shutdownComplete`，无法证明读取退出后才清理；用例确实在 worker 阻塞期间发起关闭 | `DeviceHistoryBridge` 改用取消事件、SQLite progress handler、活动线程池检测与有限 wait；新增 `DeferredDeviceShutdown`，关窗时立即暂停新的采样和派发，异步等待历史与 CORE04 worker 退出后才关闭监测连接、其他资源和临时目录。事件控制测试分别证明单个历史 worker 及历史与自检同时在途时，数据库都保留到所有 worker 退出后才清理；目标日志 `DEVICE_CORE04_GREEN_targeted.log` | **PASS（程序性）** |
| 追加笔记异常后用旧同文记录猜测本次保存成功 | 同一 RED 日志：故意在写入前抛错且库内已有同文笔记，旧逻辑断言失败（错误返回 `True`） | `DeviceMonitorSession` 每次操作清除旧凭证，只在 V1 写入返回新 note ID 后保存精确 `(case, type, content, id)` 回执；异常恢复只用该新 ID 重新读回。无回执时返回未确认并要求先刷新，不重试。测试覆盖写入前失败、已有同文记录、写入后异常、旧回执不能证明后续请求 | **PASS（程序性）** |

RED 日志中的第三个初始失败是断言文案与新状态措辞不一致，属于测试期望调整，不作为独立产品缺陷。保留原始脱敏失败断言，没有改写成通过。关窗等待超过提示阈值时只提示仍在等待，不强杀线程、不提前删数据库、不以有限等待超时冒充完成。

### 提交后取消路由复核

交付后的 QML 复核确认两个确认框原本已分别连接 `createDiagnosticPackage(false)` 与 `createHealthReport(false)`，没有产品取消路由缺陷。原静态 QML 回归只断言了健康报告取消动作，未断言诊断包取消动作。本批补足两条分别唯一的取消断言；定向证据为 `DEVICE_CORE04_GREEN_cancel_binding_test.log`。这是测试覆盖补强，不增加功能范围，也不新增 RED 缺陷结论。

### DEVICE-CORE03 报告勘误

上一批 `DEVICE_CORE03_REPORT.md` 的“有未确认问题时阻止解决记录”表述与代码及验收测试不符：V1 允许在某一条问题已确认后，将父健康记录单独标记为已解决，即使另有一条问题仍待确认；后者继续保持待确认。**问题确认与记录解决是两个独立状态**，解决记录不代表问题均已确认、硬件故障已确诊或设备已修复。本报告与更新后的功能台账采用实际行为；历史报告原文及原日志未改写。

同一历史报告将 CORE02 产品基线写成 `v2-device-core01`，正确分支为 `v2-device-core02`，SHA `077c0435f02a09057779be201e7e6376db4ee02e` 不变。本轮只在此处勘误。

## 实际功能范围

### 本地自检

- 仅 `--dev-isolated-db --dev-device-lab` 实例化真实 V1 `DiagnosticsService`，绑定本次临时 SQLite。配置检查位置也派生自本次临时根目录；目录不存在时报告缺配置，不创建配置文件、不迁移数据库。
- 每次自检前重新核验 DB、配置目录和 V1 配置文件的 containment；配置目录/配置文件若变成符号链接、reparse point、非预期文件类型或硬链接多引用，拒绝继续读取。验证失败只反馈固定错误类型，不把目标路径传给 QML。
- 检查范围在页面明确说明：隔离配置、隔离 SQLite/schema、固定部署源码清单和已有隔离状态。来源探测仅检查固定 V1 源码文件存在性，不导入模块、不检查用户安装目录或真实设备，不把源码存在描述为模块可运行。V1 返回的正常、留意、未知、错误状态在 bridge 中使用固定映射呈现；异常只显示异常类型，不显示原始异常文本或路径。
- 由用户显式开始后在单线程 `QThreadPool` 异步运行；支持取消、完成、失败和未知状态。重复触发被 busy 状态拒绝；关闭时取消并等待 worker 退出后再释放 DB/临时目录。
- 使用 V1 固定字段导出预览及 ZIP 白名单写入能力。用户确认后用生成文件名、排他创建及路径 containment 校验，只写隔离输出子目录；写后核对 ZIP 条目、schema 和上限。取消不创建文件。

### 设备健康报告

- 单独的只读预览使用 V1 `TrendAnalyzer` 及 V1 设备事实标签/来源文案，并读取既有隔离 LocalStore 表；不复用会暴露原始笔记/设备值的 V1 完整个人 HTML 生成器。
- 趋势查询仅汇总最近最多 5,000 条样本，事件概况限定 90 天，事实类别固定白名单，健康状态按状态/来源聚合。预览包含时间范围、纳入/总样本数、CPU/内存/有效频率的有效与缺失数量及统计、供电计数、候选事件数、采样空档、设备事实来源类型和记录时间、人工/自动/推断记录状态与待确认问题计数。候选事件明确不是已确诊硬件故障；历史事实以来源和记录时间表达，不声称本次刷新读取成功。
- 读取连接为 `mode=ro` / `query_only` 并在读事务后回滚关闭；SQLite progress handler 与 2 秒预算提供取消和受限超时。预览 token 绑定当前摘要指纹；确认导出前重新核对，过期时拒绝写文件。报告由独立离线模板生成、HTML 转义、限 512 KiB、不含脚本或外部 HTTP 资源。
- 设备报告和诊断 ZIP 用途不同。两个输出都需单独明确确认，只在隔离临时根目录中创建新文件，不覆盖既有文件、不上传、不自动打开；会话关闭时由隔离目录所有者清理。

## 隐私、权限及副作用核验

- 诊断与健康报告预览都在合成隔离 SQLite 上对业务表计数前后比较；自检/报告预览没有更改表记录。程序会读取 SQLite 的只读 schema 和聚合数据，不是全库事务审计器。
- 注入合成笔记正文、记录标题、细节、设备型号值及路径标记；报告预览、已生成 ZIP 的 `diagnostic.json` 和 HTML 均检查无这些字符串。还核验 ZIP 只有白名单文件、固定 schema、字节上限；HTML 不包含 `<script>` 或 `http(s)://`。报告取消时不建输出目录；数据变化后旧预览确认被拒绝；确认输出后取得新随机文件名、字节数和 SHA-256。
- 输出目录 resolve/lstat 检查隔离根、符号链接/重解析点及既有目标；使用 `O_EXCL`，错误清理只针对本次随机目标。未向 QML 暴露数据库/输出绝对路径或完整数据库身份。
- 没有检查真实个人配置、剪贴板、用户目录、系统日志、窗口标题、网络或外部进程；没有启动设备采样器、执行修复或真实文件操作。

## 测试与回归结果

运行环境：Windows 11、Python 3.12、任务指定既有 `.venv-win11-uat` 与 PySide6 环境；自动化用例使用隔离 SQLite/合成内容。日志均在 `v2/verification/evidence/`。

| 验证 | 结果 | 证据 |
|---|---:|---|
| DEVICE-CORE04/CORE03/QML smoke 定向 | **38 passed** | `DEVICE_CORE04_GREEN_targeted.log` |
| QML 双取消动作专测 | **1 passed** | `DEVICE_CORE04_GREEN_cancel_binding_test.log` |
| V2 全量 | **271 passed, 1 skipped** | `DEVICE_CORE04_V2_full.log` |
| 相关 V1 设备/监测/诊断/快捷命令回归 | **169 passed** | `DEVICE_CORE04_V1_relevant_regressions.log` |
| V09 回归 | **80 项：50 passed, 30 skipped** | `DEVICE_CORE04_V09_regression.log` |
| 43 项 UI 稳定 ID 检查 | **43 行、43 个唯一 ID（1–43）**，未新增第 44 项 | `DEVICE_CORE04_coverage_matrix_ids.log` |
| RED 初始证据 | 两项安全问题真实失败；另有一项文案断言调整，未算作产品缺陷 | `DEVICE_CORE04_RED_preconditions.log` |
| `compileall v2/app`、本批文件 whitespace/diff check | **PASS，退出码 0**。本地快照没有 Git HEAD，所以 whitespace 检查使用临时 alternate index 对提交文件清单相对空树执行；它不冒充与远端基线的完整 diff。第一次检查发现 2 个文件末尾空行和报告 Markdown 行尾空格，已修正并复查通过。 | `DEVICE_CORE04_compileall.log`、`DEVICE_CORE04_git_diff_check_initial.log`、`DEVICE_CORE04_git_diff_check.log` |

上一轮在此前 V2 全量 263 passed/1 skipped 基础上，本批补入 DiagnosticsService 缺配置/schema/读取失败/锁竞争/超时/取消与配置范围安全测试，以及此前新增的异步桥接、并发 worker 关闭和 QML 测试均由本次 271/1 全量运行实际包含。当前没有减少 V2 用例基线。

本批相关 V1 选择集包括 `test_v02.py`、`test_v03c.py`、`test_v04c.py`、`test_g6b_win01_fix02_monitor_poll.py`、`test_sb005b_quick_commands.py`、`test_sb005c_fix01.py`、`test_sb005c_text.py`、`test_sb005d_diagnostics.py`、`test_sb005e_navigation.py`。因本轮禁止未授权窗口，未运行会创建可见 Tk 窗口的旧 GUI 测试。V1 完整套件以往的 776 passed、15 skipped、13 failed 及其原有归因不由本批子集销账；V03B 八项原生执行仍 UNRESOLVED。

## MMLR 验收

| 层 | 状态 | 证据与界限 |
|---|---|---|
| Model | **PASS（隔离程序性）** | 复用 V1 DiagnosticsService、TrendAnalyzer、LocalStore 既有 schema；读写范围、取消、过期报告、精准 ID 收据与关闭顺序均有合成隔离测试。无正式数据。 |
| Material | **PARTIAL** | 自检与健康报告组成独立设备页区域，沿用微光公共卡片、按钮、状态文字；仅离屏 QML smoke 检查对象加载与功能开关，无真实视觉验收。 |
| Lighting | **PARTIAL** | 明示检查范围/来源、未知/留意/失败/取消、候选非诊断、两个输出区别与确认边界；真实键盘、焦点及用户理解未测。 |
| Rendering | **BLOCKED / NOT_RUN** | 遵守用户要求，没有启动可见窗口或桌面控制；无截图、窗口尺寸/DPI/分辨率、视觉裁切、真实鼠标键盘、关闭进程/临时目录观察。Offscreen QML 不计可见 PASS。 |

## 保留限制与人工验收步骤

当前自检只代表该隔离数据库、隔离配置目录和固定部署源码清单，不是硬件自检、完整系统诊断、模块 importability 或正式 V1 配置检查。健康报告是受限摘要，不等同 V1 完整个人健康报告。程序测试没有证明不同 Windows DPI/窗口尺寸下布局、响应时间或视觉层级。原生远端 fetch/clone 未运行。

在获得可见窗口操作授权后，可由用户自行在 Windows PowerShell、项目根目录使用现有环境执行：

```powershell
.\.venv-win11-uat\Scripts\python.exe .\v2\app\main.py --dev-isolated-db --dev-device-lab --dev-window-size 900x650
```

仅检查合成隔离会话：进入设备页的自检/报告区，显式启动自检并取消一次，再完整运行并查看状态；比较诊断包预览的包含/排除项，分别取消和确认 ZIP；运行报告预览，核对样本范围/缺失/空档/来源/健康状态，再分别取消和确认离线 HTML；关闭窗口并检查进程退出与临时目录清理。之后可用 `--dev-window-size 1366x768` 重复。不得让检查触发硬件扫描、系统修复、外部启动或任意路径导出。真实窗口项只有实际操作后才可改为 PASS。

## 变更路径

- 新增：`v2/app/deferred_device_shutdown.py`、`v2/app/device_core04_bridge.py`、`v2/app/domain/device_core04.py`、`v2/app/qml/pages/DeviceSelfCheckPanel.qml`、`v2/app/tests/test_device_core04.py`、本报告及 DEVICE-CORE04 证据/矩阵 ID 日志。
- 修改：`v2/app/main.py`、`v2/app/device_history_bridge.py`、`v2/app/domain/device_history.py`、`v2/app/device_monitor_bridge.py`、`v2/app/domain/device_monitor.py`、`v2/app/qml/pages/DevicePage.qml`、`v2/app/tests/test_device_core03.py`、`v2/app/tests/test_qml_smoke.py`，以及三份 V2 coverage 台账。
- V1 `main`、`src/`、原有 V1 测试均未修改；本地 V1 副本仅用于回归执行。
