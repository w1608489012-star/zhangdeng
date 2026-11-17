# 掌灯 V2｜FILE-CORE01：授权范围内安全只读搜索（完整业务纵切）
日期：2026-11-17
**执行定位：一次施工完成可测试的“目录选择→搜索→结果→取消/核验”纵切，减少纯研究/独立 UI 批次。**
状态：V2 临时隔离实验，不是正式文件工具接入、UI 技术选型冻结或发布许可。

## 0. 基线、施工节奏与边界
- 仓库 `w1608489012-star/zhangdeng`，**唯一施工分支**：`v2-file-core01-readonly-search`；从 PRODUCT-INTEGRATION01-FIX01 已通过 SHA `e369297096d7e848a0e0e925e22d415b912a6117` 创建。
- 现在**直接实施** Python 适配层、最窄 Qt bridge、`FilesPage.qml` 实际界面、临时夹具、跨模块测试、RED/GREEN 记录、完整回归、GitHub 提交与报告。别只交设计说明，也不必为每个小步骤找用户验收。允许在同一批中修复施工发现的问题。
- 检查 git status，保护未提交更改，**不得** reset --hard、force push；不改 V1 `main`、V1 `src/`、PR 或真实用户数据，不合并、不部署、不安装系统工具。
- 所有文件访问仅限**程序新建的专属 TemporaryDirectory** 内合成文件；不得扫描桌面/下载/文档、磁盘根、其他真实目录，绝不可用 OS 文件选择器让本轮进入任意目录。不得启动程序、打开文件、读文件正文、移动/改名/删除/写入用户文件、联网。
- **明确语义**：只读指“不修改被搜索目标的内容”，不是“零数据库副作用”。V1 文件搜索会写任务、状态和权限审计；这些写入仅发生在本轮临时 SQLite，且只能由显式搜索触发。首页/搜索输入/刷新/切页不得暗中搜索或建任务。
- 正式可见 Windows GUI、真实文件、DPI、完整 43UI 仍 NOT_RUN；Qt Quick 仍实验候选。

## 1. 已独立核对的 V1 API 与关键真实行为

1. `src/super_brain/tasking.py:TaskService.register_file_directory(directory_path,allow_search=True,allow_rename=False,allow_open_directory=False,recursive=...)` 创建登记目录与搜索 grant（会向临时 SQLite 写入授权/审计）；UI **不提供登记任意真实路径**。
2. `TaskService.set_file_directory_enabled(id,False)` 与 `set_file_directory_grant(id,"file.search","filesystem.search",False)` 可用来测试目录停用/撤权（临时数据库）。
3. `TaskService.prepare_file_search(id, FileSearchOptions(...))` 核查 `PermissionService.check_file_directory("file.search",id,"filesystem.search")`，然后**写 task 与授权审计、生成有状态一次性搜索请求**。不得称此方法纯查询，也不能在打字/进入页面时调用。
4. `TaskService.execute_file_search_request(request,cancel_event)` 在 V1 `claim_file_search` 中**二次核查目录、授权、路径身份、调度、单次执行状态**，然后调用 `file_operations.search_directory`。这是读取文件名/元数据并扫描目录的授权过程，**不能绕开 V1 claim 直接搜索任意路径**。
5. `tasking.execute_file_search_and_audit(database_path,sample_interval_seconds,request,cancel_event)` 是 V1 已实现的 worker 封装：创建独立 `LocalStore`，执行 V1 claim/搜索，完成时回写 task/result 或失败审计，并关闭 worker Store。它可能抛 `SchedulingWait`（排队等待），**不是所有异常都能写成“任务已失败/已取消”**；要复读真实状态确认。
6. `FileSearchOptions`、`FileSearchReport`、`FileSearchHit` 定义于 `file_operations.py`；`search_directory` 有预设深度/扫描/结果/页面上限，跳过 reparse/symlink，报告 `total_matches`、`scanned_entries`、`skipped_links`、`errors`、`cancelled`、`truncated`、`truncation_reason`。原始 `hit.path` 与 `errors` 会包含机器路径，**不得直接传 QML 或原样写测试报告/普通日志**。
7. `LocalStore.list_file_directories(limit=...)`、`get_file_directory(id)`、`file_directory_grant(...)`、`get_task(task_id)`、`task_events(task_id)` 可作有界只读状态核查。禁止复刻 SQL 改写权限、假造 grant 或“通过预检”状态。
8. 原 Tk `file_gui.py` 的 `start_search`、`cancel_active`、`_poll` 和既有 V1 文件测试作为参考；**不能把 Tk GUI 移植为第二个文件业务服务**，也不能机械假设取消请求已经撤销所有任务影响。

## 2. FILE-CORE01 实际产品纵切

### 2.1 显式隔离文件实验入口
- 新增 `--dev-file-lab`，必须同时有 `--dev-isolated-db`。为避免一次施工引入复杂多实验并存，**本批若与 `--dev-plan-lab` 同时出现则明确拒绝启动并解释互斥**；不得静默只启用其中一个。其他既有三种启动模式完全不变。
- 使用 CORE01 已经持有的**同一专属 TemporaryDirectory、LocalStore 和 TaskService**。可通过窄公开接口取得临时根目录，避免各模块随意访问 `_isolated_resource` 私有成员；如新建 resource owner，必须保证 worker 结束后再清理临时库和目录。
- 在临时根内创建一至两个仅供测试的合成目录及各类极小虚构文件（带子目录、不同扩展名、关键词命中/不命中），登记一个有效 `filesystem.search` grant；可有一个明确停用/未授权测试目录。所有目录文件都由本轮主动生成，仅用于搜索，不存用户真实文本/路径。注册只发生在显式实验模式初始化。
- `ShellBridge` 首页/侧栏正确区分“临时文件搜索实验：目录元数据只读扫描；显式搜索写临时任务/审计；不会改文件、不会授权重命名、正式用户目录未接入”；原三个模式文案与测试不回退。不要让固定 demo 文案掩盖真实临时 SQLite 行为。
- 默认模式的 `FilesPage` 仍明确“尚未接入/只演示”，无 V1 import、LocalStore、目录扫描。纯 `--dev-isolated-db`、纯 planlab 模式也不自动启用文件扫描。

### 2.2 新文件搜索适配器与 UI
- `FileSearchAdapter`（名称可小调）与 Qt bridge 复用 `TaskService`、`LocalStore`。Qt 仅接收**白名单 DTO**：合成目录显示名称、内部分配的安全序号、权限状态、递归状态、每项的安全文件名、相对合成根路径（必要时）、扩展名、大小、修改时间、命中数、扫描数、跳过链接数、错误**数量**、是否截断及分页。不得传原始绝对路径、`target_path`、原始错误文本、请求授权对象、完整 task ID、SQL JSON 等。
- 页面优先可用：**选定测试目录→关键词及可选扩展名→点击“搜索文件（只读）”→状态/结果列表→翻页/取消**。不增加第五张占位页；替换原 `FilesPage.qml` 占位内容，保留现有导航和窄屏 900×650 可滚动。
- 目录范围、递归/非递归、命中、空结果、未开始、授权失败、目录失效、扫描部分错误、超限截断、已取消、排队等待、未知状态，各自清楚区别。不把“0 命中”描述为“全盘不存在”；不把“截断的计数”叫全目录精确总数；不把无请求的系统受限当搜索失败。
- 仅用户明确点击搜索/下一页才通过 V1 `prepare_file_search` 生成新 task；搜索词输入、结果浏览和页面切换**不得**发起请求。翻页若需要重新扫描，也须明示“切换页将重新搜索并生成临时任务记录”；不要假装对缓存无代价翻页。搜索选项须使用 V1 `FileSearchOptions` 的上限（建议 page_size<=50），不绕过规则。
- 结果字段如文件名有可疑文本，显示前按长度/控制字符安全处理；相对路径来自 V1 返回文件路径经真实根校验后转换，仅从临时夹具目录内派生，**绝不做点击打开文件、文件内容预览或修改文件的功能**。
- 不抢焦点、不阻塞 QML 主线程：优先使用现有 V1 `execute_file_search_and_audit` 放在一个受控 worker（如 `ThreadPoolExecutor(max_workers=1)`）；使用 Qt 主线程信号/QTimer 获取结果并渲染，**不得从 Python worker 线程直接操作 QML/桥属性**。创建/准备请求必须在正确线程安全约束下完成。
- 取消按钮触发既有 `threading.Event` 停止请求；等待真正任务终态并复读 Store。窗口正常关闭、切换页面、异常/调度等待需要明确生命周期处理（必要时阻止退出直到可控安全阶段、或如实标 UNKNOWN）；**不允许在 worker 仍运行/访问 DB 时删除 TemporaryDirectory**。不能简单丢弃 future 并宣称已停止。不要静默自动重试或重复使用同一个一次性 permit。
- 只能说“未修改目标文件”，不能说“未触碰文件系统”；扫描读取测试目录的名称/元数据是本批明确功能。

### 2.3 V1 复核与错误边界
- 准备前、实际 claim 前及显示结果时复核当前完整目录 ID 与授权状态/文件夹身份；若中途停用/撤权，必须拒绝新搜索，已排队请求在 V1 claim 复核失败时不显示旧结果。测试撤权窗口必须受控可重复，不伪造 V1 授权结果。
- 结果只属于明确目录+选项+请求代次；切换目录、撤权或新搜索时立即清除/隔离上一代数据，旧 worker 晚返回不覆盖新状态。**区分排队 pending、running、completed、cancelled、failed、UNKNOWN。**
- V1 worker 的 `SchedulingWait` 和执行 claim 失败不得展示“成功0条”或“安全取消”；应读取当前 task 与审计，不可证明终态就标需核查，并禁止无边界重试。
- 搜索本身会写入临时 task/audit；结束状态、浏览结果、取消状态分别以持久记录/真实 report 校验。普通浏览/刷新不写 SQLite，不新增授权 token。
- 不能新增其他敏感能力：重命名、拖拽移动、批量操作、打开目录、索引真实家目录、全文内容提取、全盘搜索、插件、云同步、Windows Shell 启动都禁用。

## 3. 一批做完的自动化门槛（RED→GREEN，避免重复小轮）
新增至少覆盖：
1. 三种旧 CLI 模式 + 新 file-lab 模式，非法标志组合拒绝；默认模式不 import V1／扫描。
2. 显式在测试临时目录登记搜索授权，关键词+扩展名筛选、子目录递归策略、页大小、空结果与截断；结果顺序/数量真实来自 V1，路径只以安全相对名显示。
3. **调用真实 V1 prepare + worker/claim + finish**，临时 SQLite 确有 task、grant、search audit、terminal task；无任何合成文件内容/文件名被修改；每个搜索任务均可追溯，不把 DB 写入误称“纯只读”。
4. 目录停用、授权撤销、目录身份替换、权限过期（如支持）、符号链接/联接点处理、不可读、搜索部分错误/取消/截断/失败；注入撤权发生在 `prepare` 后 `claim` 前的场景。
5. 并发和生命周期：重复点击不创建平行搜索；取消不虚报“已经停止”；切目录/离开页面旧结果失效；worker 未完成时不删除临时资源；异常 `SchedulingWait` 不假造终态。
6. 安全 DTO 不包含绝对系统路径、原始 V1 exception 字符串、授权 token、完整 task ID。无 `os.startfile`、`subprocess`、文件写/rename/remove；正式用户数据库永远不参与测试。
7. Qt offscreen `QQuickWindow`：键盘/鼠标、搜索/结果/取消反馈、900×650 与 1366×768 内容滚动可达；其它页面、Ctrl+K/草稿/计划/历史无回归。
8. 测试/日志中明确正样本、失败注入及残留任务状态；先保存能复现旧 FILE 占位功能缺失的 RED（可以是新 UI 合同测试缺对象），随后 GREEN。不可删除旧测试以提高数字。
9. V2 **128 项既有基线必须全部保留**，新增后跑全量；V1 快捷命令19、V03C32、V1 文件搜索现有测试（先检索并跑相关单测）、V09 共80（Windows 50 pass/30 skip）均记录完整命令、退出码、OS/Python/PySide6/Qt/SQLite。Qt offscreen 不算可见 UAT。
10. `python -m compileall -q v2/app`、`git diff --check` 必须通过；错误与 skip 不掩盖，报告不捏造效率提升。

## 4. 交付与下一步
- 完整代码、`FILE_CORE01_REPORT.md`、红绿灯/最终测试证据提交并推送 `v2-file-core01-readonly-search`，回读远端真实 SHA。
- 报告写明：V1 prepare/claim/worker 接口、**DB 写入与文件只读区分**、grant 失效结果、worker/任务清理与未知状态、DTO 脱敏、功能尚未覆盖（真实路径/重命名/设置/DPI/UAT/架构）。
- 如果 V1 的并发/调度安全门挡住实验，不要复制权限绕过；保留可实施的真实只读纵切与失败证据，标注尚未通过的门槛，而不是宣称全部 PASS。
- **下一阶段候选**：FILE-CORE02 安全预览（只允许先设计/实现 rename preview，不允许在 CORE01 中直接打开写操作），由 CORE01 的验证结果决定，不提前施工或冻结。
