# APP-CORE04｜运行窗口与快速切换施工报告

## 交付结论

本批在 `v2-app-core04` 上完成了隔离运行窗口任务链：运行窗口列表、搜索筛选、合成工作空间运行视图、切换前预览、显式确认、V1 一次性授权消费、固定替身响应及任务/权限审计回读。

**此交付没有验证或开放真实 Windows 窗口扫描、恢复、前台激活或真实应用启动。** 可见 GUI、真实窗口身份、真实前台行为、窗口尺寸/DPI、人工焦点和屏幕截图均为 `NOT_RUN`。离屏 Qt 测试和启动装配 smoke 仅证明程序性组件链，不能代替真实窗口验收。

## 基线与范围

- 仓库：`w1608489012-star/zhangdeng`
- 分支：`v2-app-core04`
- 本批开始前远端 HEAD / 任务书提交：`ec81539e03dc034e09b0bd19ce4842978100de5d`
- 指定产品基线：`fd50063873097d973289913eed2efda6fb055c31`
- 任务树：`126ca1b68bcb401f3967fe24797cdb971920e434`
- 本报告依据：`v2/construction/APP_CORE04_TASK_20261119.md`
- 本地施工副本不含 `.git` 元数据；远端提交通过已授权 GitHub 接口以原 HEAD 为父提交构造。未执行原生 Git clone/fetch/commit；因此不声称原生 Git 提交流程通过。推送后将独立核对 branch HEAD、tree 与变更 blob。
- 开工回核证据：`v2/verification/evidence/APP_CORE04_REMOTE_BASELINE_CHECK.log`（GitHub API 读取 branch ref、任务书、commit 及 recursive tree；不是原生 Git fetch）。

最终源码/测试路径：

- 新增：`v2/app/domain/window_switch_lab.py`、`v2/app/window_switch_bridge.py`、`v2/app/qml/pages/WindowSwitchPage.qml`、`v2/app/tests/test_app_core04.py`、`v2/app/tests/test_window_switch_qml.py`。
- 修改：`v2/app/main.py`、`v2/app/shell_bridge.py`、`v2/app/workspace_core_bridge.py`、`v2/app/domain/workspace_state.py`、`v2/app/qml/App.qml`、`v2/app/qml/pages/AppsPage.qml`、`v2/app/qml/components/Sidebar.qml`、`v2/app/tests/test_qml_smoke.py`。
- 台账：`v2/verification/V2_COVERAGE01_43_UI_MATRIX.md`、`V2_COVERAGE01_FUNCTION_LEDGER.md`、`V2_COVERAGE01_GAPS_AND_MMLR_ROADMAP.md`。
- 报告与证据：本报告及 `v2/verification/evidence/APP_CORE04_*`。V1 的 `main`、`src/`、原测试均未修改。

## 实现内容

1. **独立模式。** 新增 `--dev-window-lab`，必须与 `--dev-isolated-db` 同用，并与计划、文件、设备及应用实验模式互斥。窗口样例、目标登记、权限、工作空间、任务及审计仅写入本次临时 SQLite 与隔离根。默认演示模式只连接禁用 Bridge，不读取窗口清单。
2. **固定窗口替身。** `WindowSwitchLabAdapter` 显式把非空 `_FixedSyntheticWindowBackend` 注入 V1 `WindowSwitchService`。测试将 V1 `WindowsWindowBackend` 构造器替换为立即失败函数，证明正常装配不会构造真实后端。枚举只返回内存固定样例；模拟激活不会调用 Win32、启动/恢复进程或改变桌面。
3. **身份与工作空间关联。** Python 内部保留完整 `WindowIdentity`。UI 只获得本次会话随机句柄和安全名称，不接收 HWND、PID/TID、完整身份、路径、授权令牌或审计 JSON。工作空间运行视图使用 V1 `WorkspaceService` 与 `match_workspace_windows()`，且先将 workspace ID、目标 ID、授权样例路径三方约束到固定夹具；错绑显示未知，不按应用名称匹配。
4. **预览、确认与审计。** 预览和取消只在 Python 内存中进行，取消不创建任务/授权/审计。显式确认后才调用 V1 `prepare_switch(user_confirmed=True)`，复核完整窗口身份及工作空间版本，再通过 V1 `execute_switch()` 消费一次性授权并调用固定替身一次。操作后核对 V1 task、events、permission audit 和模拟来源标记；矛盾或未知结果不宣称成功，阻止后续切换并保护导航/退出。未尝试请求可通过 V1 取消接口取消并读回；提交返回异常时以精确记录回读判断结果。
5. **界面入口。** 在应用与权限页增加二级“运行窗口”入口，不增加顶层导航；新页面有明确隔离说明、显式刷新、筛选、工作空间视图、同名窗口列表、场景替身、预览确认对话框和只读历史刷新。切换到其他页面时使选择/预览失效；未知状态会触发导航守卫。默认模式页面禁用，不读取真实窗口。

## RED → GREEN 与测试证据

- **初始装配 RED：** 先新增 `test_app_core04.py`，在实现尚不存在时运行，1 个模块导入错误（缺少 `domain.window_switch_lab`，exit 2）。这只证明新测试先于实现，不计作产品缺陷；`APP_CORE04_INITIAL_RED_MODULE.log`。
- **状态核验 RED：** 真实模拟 V1 已取消但未领取的任务时，旧核验顺序先因任务最终 `authorization_decision=denied` 归类为未知，导致取消无法核验。失败测试 `test_unconfirmed_request_can_be_cancelled_before_one_shot_claim`，exit 1；`APP_CORE04_RED_CANCEL_SANITIZED.log`。
- **最小修复/GREEN：** 将已取消状态分支置于批准终态校验之前，要求原确认 audit 为 approved、最终 task 决策和取消 audit 为 denied、事件为 pending→cancelled、且 `execution_attempted_at_utc` 为空。追加提交后返回 false 的精确读回测试、关闭重试只读复核测试及历史刷新零写测试。
- APP-CORE04 领域、QML 与相关 QML smoke：**37 passed，exit 0**；最终记录 `APP_CORE04_TARGETED_FINAL_SANITIZED.log`。新增回归断言工作空间匹配仅能看到预先白名单内路径，并断言 APP-CORE04 关键运行模块来自本批当前源码树；逻辑窗口尺寸断言仅为离屏程序检查。
- APP01—03 定向回归：**59 passed / 2 skipped，0 failed，exit 0**；APP-CORE03 单独 **17 passed / 0 skipped**。两个 skip 是 Windows 策略不允许创建测试用硬链接与符号链接夹具。日志分别为 `APP_CORE04_APP01_03_TARGETED_SANITIZED.log`、`APP_CORE04_AP03_BASELINE_SANITIZED.log`。
- V2 全量：**380 passed / 6 skipped / 0 failed，exit 0**；最终完整 `-vv -rs` 输出保留于 `APP_CORE04_V2_FULL_FINAL_SANITIZED.log`。基线 APP-CORE03 为 351/6；此前 V2 测试均保留并新增 APP-CORE04 回归。六个 skip 都是 Windows 策略阻止合成硬链接/符号链接夹具，不是功能测试通过。
- 指定 V1 相关 13 模块：**245 passed / 5 skipped，0 failed，exit 0**；本次多出的一项 skip 是受限运行时无法创建可用 Tk 窗口。另 2 项为平台不能切换本地时区的 DST 用例、2 项 Windows 原生窗口行为按既有 SOP 延期。V1 `main`、`src/` 和原测试未修改；日志 `APP_CORE04_V1_RELATED_SANITIZED.log`。
- 正确 V09 隔离工程 `v2/experiments/V09/zhangdeng_v2_archlab`：**50 passed / 30 skipped，0 failed，exit 0**；日志含逐项 skip 理由：17 项 durable-journal、12 项 sandbox-file 用例为 POSIX-only，另 1 项为仅非 Windows 负向探针。`APP_CORE04_V09_SANITIZED.log`。
- 指定 V1 13 模块的追加工作空间/导航定向回归：**3 passed / 16 deselected，0 failed，exit 0**；只选择工作空间预览取消不启动、同名工作空间明确选择、版本过期拒绝三个测试。日志 `APP_CORE04_V1_WORKSPACE_NAV_EXTRA_SANITIZED.log`。V1 13 模块中的 V05A 窗口、V02/V03C 工作空间与权限、V04C 协调模块均已随指定集运行；V1 APP 源码与测试未修改。
- pytest 对 APP01/02/03 测试行报告了其它隔离工作目录作为导入来源。本批对 current test 文件与 pytest 标示的 prior-copy 文件做 SHA-256 对照，APP01/02/03 三个测试文件均字节一致；APP-CORE04 新增测试另以运行时断言确认 `main`、窗口域、窗口 Bridge 与 Workspace Bridge 从当前本批源码树导入。证据 `APP_CORE04_TEST_SOURCE_AUDIT.log` 与最终 V2 日志中的 `test_window_lab_runtime_imports_come_from_this_v2_source_tree`。
- 最终源码后的 `python -m compileall -q v2/app`：**PASS，exit 0**，stdout/stderr 为空；`APP_CORE04_COMPILEALL_FINAL.log`。
- 误选完整仓库副本后运行的根级宽口径诊断，单独保留为非门禁：**22 failed / 767 passed / 15 skipped，exit 1**。这不是指定 V1 清单，也不是 V09；失败未归因本批。此前 APP-CORE03 报告记录的另一根级快照为 774 项、22 failures/15 skipped，两次收集范围不一致，不进行直接趋势推断。当前复测日志 `APP_CORE04_APP03_ROOT_NON_GATE_RECHECK_SANITIZED.log`。
- 原生 `git diff --check` 返回 129，提示当前副本没有 `.git` 元数据；证据 `APP_CORE04_GIT_DIFF_CHECK.log`。最终对 17 个源码、测试、报告和台账文件逐行检查，**尾随空白 0 项**；UI ID 检查为 43 行、43 个唯一连续 ID。证据分别为 `APP_CORE04_WHITESPACE_CHECK_FINAL.log`、`APP_CORE04_UI_ID_CHECK_FINAL.log`。不得将自定义检查写成 Git 命令已通过。
- 一次额外的错误范围命令尝试同时收集 V1 根测试与 V2 测试，在收集期因该隔离副本缺少仓库 `tools` 模块而中断（3 collection errors），未进入测试执行，已记录为 `APP_CORE04_V2_WRONG_SCOPE_COLLECTION_ERROR.log`，不纳入 V2 或 V1 结果。另一次最初使用 venv `python -m pytest` 未把现有 pytest 运行库加入 Python 路径，得到 `No module named pytest`；未执行测试，后续用同一 Python 3.12.4 venv 加现有 pytest 路径完成全部指定测试，记录 `APP_CORE04_TARGETED_RUNNER_MISCONFIG.log`。两者均为运行命令配置问题，不归为产品失败。
- 窗口路径守卫回归测试早期使用了不存在的 `workspace_items.target_path` 列，产生 1 项测试夹具 SQL 错误；改为修改隔离实验的登记目标表后，路径越界回归 PASS。该 RED 迭代是测试夹具错误，不是应用功能故障，保留于 `APP_CORE04_TEST_GUARD_SCHEMA_ITERATION_FAILURE.log`；最终定向与全量 GREEN 日志为准。

## 安全验证

| 检查 | 状态 | 证据与范围 |
|---|---|---|
| 窗口模式需要隔离 DB、互斥其他实验 | PASS | `test_app_core04.py` 模式解析及入口参数检查 |
| 不构造 V1 真实 Windows 后端 | PASS | monkeypatch `WindowsWindowBackend` 后，固定替身仍由 V1 服务持有 |
| 同名多实例使用独立完整身份 | PASS | 多个同名合成窗口得到不同会话句柄；工作空间 target/workspace/path 错绑显示 unknown |
| 预览/取消不写数据库 | PASS | SQLite `total_changes`、task 数量前后比较 |
| 显式确认仅调用固定替身一次，V1 一次性授权和审计可核 | PASS | V1 task/event/audit 回读及固定替身调用计数 |
| 部分/失败枚举、身份变化、拒绝、未知结果阻断 | PASS | 具名合成场景回归；未知时导航守卫保持阻断 |
| 真实桌面枚举/窗口恢复/前台激活/真实应用启动 | NOT_RUN | 未构造或调用真实后端，未扫描桌面、未启动应用 |
| 人工鼠标键盘、真实窗口截图、尺寸/DPI/性能 | NOT_RUN | 本批未获真实桌面操作许可；未用离屏结果替代 |

另以 `QT_QPA_PLATFORM=offscreen` 启动 `main.py --dev-isolated-db --dev-window-lab`，令 `QGuiApplication.exec()` 立即返回，入口、隔离模式与 QML 装配退出码为 0。该记录仅为程序性启动 smoke，明确不是可见 GUI 验收：`APP_CORE04_OFFSCREEN_ENTRYPOINT.log`。

## MMLR 状态

| 层 | 状态 | 本批实际证据与未覆盖 |
|---|---|---|
| Model | PASS（隔离程序范围） | V1 `WindowSwitchService`/`WorkspaceService`/`TaskService`/`PermissionService`/`LocalStore`；完整身份绑定、一次性授权、精确事件和审计因果回读、取消/未知保护。不能外推真实 Win32 或正式数据。 |
| Material | PARTIAL | 页面复用微光 Palette、SectionCard、StatusNotice；QML 装配和交互测试通过，未进行真实屏幕视觉检查或布局裁决。 |
| Lighting | PARTIAL | 预览、取消、拒绝、恢复失败、身份变化、部分枚举和 UNKNOWN 均有不同反馈；真实键盘焦点、按钮可达性及人工操作未验。 |
| Rendering | NOT_RUN | 未启动可见窗口、无截图、无真实 DPI/尺寸/性能测量；offscreen QML/startup 仅是程序性证据。 |

## 覆盖台账、文件范围与遗留

- 更新三份台账，保持 43 项 ID 原样：`v2/verification/V2_COVERAGE01_43_UI_MATRIX.md`、`V2_COVERAGE01_FUNCTION_LEDGER.md`、`V2_COVERAGE01_GAPS_AND_MMLR_ROADMAP.md`。ID 26/27 表明运行窗口/工作空间运行视图已实现待验，不能推断完整旧版 UI 或真实窗口通过。
- 本批新增/修改限定于 `v2/app/`、三份 V2 覆盖台账、`v2/construction/APP_CORE04_REPORT.md` 及 `v2/verification/evidence/APP_CORE04_*`。
- 历史 APP-CORE03 根级 22 项失败继续作为非门禁、未归因记录；V03B 八项继续 `UNRESOLVED`，FILE-CORE03 继续 `LOCKED`。设备 AUDIT-01/02 和既有设备遗留责任保留。V1 冻结；不合并、不发布、不冻结视觉路线，也不启动下一批。

## 最终远端提交

本报告与本批源码/证据作为一个提交推送至 `v2-app-core04`。本报告不在提交正文中自引用其自身 Git SHA；交付消息会报告经 GitHub ref 和 commit/tree/blob 回读确认的完整远端 SHA。
