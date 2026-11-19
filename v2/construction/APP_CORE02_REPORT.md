# 掌灯 V2｜APP-CORE02 交付报告

日期：2026-11-19
分支：`v2-app-core02`
产品基线：`v2-app-core01` @ `ede225d510abb208f1d7978d776e40d8c6727da9`
任务书提交：`86d85115f38455bff47fb25b00a0a1c50981409d`
方向记录：`v2/construction/V2_UI_REDESIGN_DIRECTION_20261119.md` @ `42a34eed1e79fe9edd1a0f346a9833753c6304df`

## 1. 远端基线与施工范围

GitHub API 回读确认 `v2-app-core02` 在开工时指向任务书提交 `86d85115f38455bff47fb25b00a0a1c50981409d`，tree 为 `f286364d629b8854dd338735009f80a2faa3a200`；与产品基线比较为 ahead 1、behind 0，唯一差异是本任务书，没有基线漂移。当前源代码是在该远端 tree 的隔离 API 快照上施工；环境工作目录没有 `.git` 元数据，因此没有声称完成 Git 原生 clone/fetch。交付通过 GitHub API 创建 blob/tree/commit，并在 push 后重新读取 ref、commit/tree 和变更源码 blob。

本批只实现应用启动前预览和隔离授权确认演练，未接入真实程序启动、窗口激活、系统扫描或实际授权消费。隔离模式必须由 `--dev-isolated-db --dev-app-lab` 显式启用，且与其他实验模式互斥；样例目标固定在合成目录内，不可运行。默认模式不创建该适配器。V1 `main`、`src/` 和既有测试未修改；不接入正式数据库、用户目录、真实文件或真实应用。

## 2. 实际功能与安全边界

### 2.1 前置安全修复

- **数据库登记路径绑定。** 在 V1 身份检查/权限检查前先从隔离库读取目标事实，核对完整 target ID、登记 canonical/executable 路径、固定合成候选、当前文件和父目录身份。数据库路径漂移、路径别名/范围外哨兵、目标身份变化或授权事实矛盾时 fail-closed；拒绝将未核实的 DB 路径交给 V1 检查。Windows 使用只读句柄持有目标和父级，核对最终路径及文件身份到 V1 调用完成。
- **确认 token 贯穿完整 UI 链。** Domain 生成与当前目标/操作/状态快照绑定的随机确认 token；Bridge 和 QML 弹窗捕获各自预览 token。刷新、换目标、过期或外部状态变化会使旧 token 失效；旧弹窗的取消、确认或关闭事件不能更改新预览、关闭新确认框或写入新任务。
- **提交结果与审计因果核验。** 登记/授权改变/预览使用明确目标 ID 和任务 ID；提交后按操作前后状态、精确目标、任务事件及授权审计回读。V1 提交后通知抛错时仅以事实核验是否已提交；结果不确定则进入阻断/恢复态，不盲目重试或报告成功。

### 2.2 启动前预览与授权演练

- 复用 V1 `TaskService.prepare_launch()`、`PermissionService.check_application_launch()`、`TaskService.approve_launch()` 与 `cancel_task()`，使用现有隔离 LocalStore，不新增业务表或权限体系。
- 页面显示合成目标身份摘要、目标授权与全局技能检查、资源策略状态/警告、预检状态和“真实启动锁定”。缺失资源样本显示未知，不补造数值；原始路径、完整 ID、原始审计 JSON、provider 原因文本不送入 QML。
- 用户可取消启动前计划并回读精确任务/事件/取消审计。正向演练仅在 Windows 且适配器被证明没有任何执行消费者时开放：本批启动装配未创建 launcher、worker、dispatcher、queue；确认调用 V1 授权接口后只回读事实并立即取消任务。测试以 fail-fast 替身拦截执行请求消费、claim、执行 helper 和 Windows launcher；任务最终 `cancelled`，`execution_attempted_at_utc` 为空。演练不启动进程，也不把预览包装成真实运行。
- 任务历史最多显示所选完整 target ID 最近 20 条启动预览事实；逐项回读任务、事件和授权审计。历史刷新/浏览不新增任务、事件或审计写入；无法确认的一致性显示未知状态。
- 新增 QML 可选上下文保护。仅工作空间等不提供 `appCatalog` 的程序性 App.qml 装配不再产生错误警告；应用实验装配仍会在真实 catalog 对象变化时同步历史。

### 2.3 RED → GREEN 证据

| 复现 | 修复前 | 修复后 |
|---|---|---|
| 远端任务书源码基线中的 DB 路径身份、确认 token、全局审计水位三项安全测试 | 三项均失败，见 `APP_CORE02_RED_BASELINE.log`；对应原源码按远端 taskbook tree 复现 | 隔离域回归通过，见 `APP_CORE02_GREEN_PREVIEW_SAFETY.log` 与最终定向日志 |
| 已打开 A 确认框后切到 B；发送 A 的 dismiss/cancel/confirm 事件 | 6 项参数化测试失败：A 的旧事件会把 B 的确认框隐藏，见 `APP_CORE02_RED_STALE_DIALOG.log` | 6 项通过；B 预览、token、确认状态及数据库均保持不变，见 `APP_CORE02_GREEN_STALE_DIALOG.log` |
| V1 授权回写后通知异常、合成文件身份被替换、外部 grant 变化、资源状态变化和过期确认 | 原本缺少恢复/替换保护 | 新增测试检查精确恢复取消、拒绝身份替换、token 轮换及无执行尝试，见 `test_app_core02.py` |

`APP_CORE02_RED_PRECHECK.log` 是这三项真实 RED 的首次 pytest 复现；`APP_CORE02_RED_BASELINE.log` 是同一缺陷在远端任务书源树上的独立重放摘要，两个日志不重复计数。`APP_CORE02_RED_BASELINE_SETUP_FAILURE.log` 记录一次错误装载 baseline 模块时 dataclass harness 抛错，不计为产品失败。早期全量测试曾使用不含 PySide6 的主解释器启动，且 workspace-only QML harness 未提供可选 `appCatalog` 属性；该次仅用于发现运行器/可选上下文问题，不作为最终回归结论。使用项目虚拟环境并修复可选 target 后重新完整运行。

## 3. 测试与证据

环境：Windows 11 `10.0.26300`，Python 3.12.4，PySide6 6.8.3。运行现有 `.venv-win11-uat` Python，借用现有 Anaconda pytest 包路径；未安装依赖、未提权、未安装系统工具。QML 自动化设置 `QT_QPA_PLATFORM=offscreen`，仅为程序测试。

| 检查 | 实际结果 | 证据 |
|---|---:|---|
| APP-CORE01 + APP-CORE02 定向 | **42 PASS / 2 SKIP**，24.53 秒，exit 0 | `v2/verification/evidence/APP_CORE02_TARGETED_FINAL.log`、`*_EXIT.txt` |
| V2 全量 | **334 PASS / 6 SKIP**，158.09 秒，exit 0；基线为 APP-CORE01 的 309 PASS / 6 SKIP | `v2/verification/evidence/APP_CORE02_V2_FULL_FINAL.log`、`*_EXIT.txt` |
| 指定 V1 相关 13 模块 | **245 PASS / 5 SKIP**，36.41 秒，exit 0 | `v2/verification/evidence/APP_CORE02_V1_RELATED_FINAL.log`、`*_EXIT.txt` |
| V09 回归 | **50 PASS / 30 SKIP**，0.35 秒，exit 0 | `v2/verification/evidence/APP_CORE02_V09_FINAL.log`、`*_EXIT.txt` |
| Python 编译 | `python -m compileall -q v2/app` exit 0 | `v2/verification/evidence/APP_CORE02_COMPILEALL.log` |
| 改动空白检查 | **PASS**，31 个新增/修改候选路径无空白错误 | `v2/verification/evidence/APP_CORE02_DIFF_CHECK.log` |
| 43 UI 稳定 ID | 43 项且唯一、编号 1–43 不变 | `v2/verification/evidence/APP_CORE02_UI_ID_CHECK.log` |

V2 的 6 项跳过沿用原基线限制：合成硬链接/符号链接夹具 2 项、设备链接夹具 3 项、FILE-LAB 符号链接夹具 1 项；Windows 策略拒绝创建这些测试夹具。APP 定向的 2 项同为链接夹具限制。跳过不表示链接路径被实测通过。V1 回归 5 项 skip 按各自模块条件跳过；本批未修改其原有测试。

## 4. MMLR 验收矩阵

| 层 | 状态 | 实际证据与边界 |
|---|---|---|
| Model | **PASS（隔离程序范围）** | V1 任务/权限/数据库事实；路径和完整身份强绑定；确认 token、精确事件与审计因果核验；正向隔离演练后立即取消、执行尝试字段为空；历史读取无写入。没有证明/开放真实启动。 |
| Material | **PASS（程序装配）** | 在已有微光 AppsPage/公共令牌内接入预览、资源状态、确认框和有限历史；新增长 bridge-independent target 使不含应用桥的现有路由测试无 QML warning。未进行全站视觉重构。 |
| Lighting | **PASS（自动化状态表达）** | 授权、执行锁、资源未知/警告、取消、旧 token、冲突与恢复状态有程序测试；QML 不暴露原路径、全 ID 或原审计 JSON。真实用户能否理解文案和焦点层次尚未观察。 |
| Rendering | **NOT_RUN** | 未获可见桌面操作授权，本批没有启动真实窗口、截图、鼠标/键盘、屏幕 DPI 或窗口尺寸验收。Offscreen QML 只计程序检查，不冒充 GUI。 |

没有施工前后可见截图。授权后可在 APP-CORE02 独立候选上手动核对：进入应用与权限 → 选固定合成目标 → 生成预览 → 检查授权/资源警告 → 取消核验；在实验明确允许且确认无消费者时再做一次隔离授权演练，并核对任务历史显示已取消、未尝试执行。严禁启动合成目标。

## 5. 台账、遗留与风险

更新且不重编号：

- `v2/verification/V2_COVERAGE01_43_UI_MATRIX.md`：ID 32/33/35；仍为 43 个稳定 ID。
- `v2/verification/V2_COVERAGE01_FUNCTION_LEDGER.md`：加入应用启动前预览与隔离授权演练责任。
- `v2/verification/V2_COVERAGE01_GAPS_AND_MMLR_ROADMAP.md`：记录本批覆盖与 Rendering 缺口，不授权后续批次。

本批源码/测试路径：

- `v2/app/domain/application_catalog.py`
- `v2/app/application_catalog_bridge.py`
- `v2/app/domain/application_launch_preview.py`
- `v2/app/application_launch_preview_bridge.py`
- `v2/app/main.py`
- `v2/app/qml/App.qml`
- `v2/app/qml/pages/AppsPage.qml`
- `v2/app/tests/test_app_core01.py`
- `v2/app/tests/test_app_core02.py`
- `v2/verification/evidence/APP_CORE02_*.log` 与对应退出码
- 本报告和三份覆盖台账

保留风险：本批测试环境依赖无法创建的链接 fixtures；未做真实 GUI；单独实验范围内的路径/权限与 SQLite 操作不代表正式部署或真实应用可执行资格。V03B 八项 Windows 原生重命名仍 `UNRESOLVED`；FILE-CORE03 仍 `LOCKED`；设备体系、安全审计及 UAT03/04 原有长期责任均保留。第 12–15 轮路线未因此裁决，后期 UI 现代化方向文档独立保留。APP-CORE03 未启动。

远端提交：本报告和源码最终提交后的完整分支 HEAD、tree 与关键 blob SHA 将在 push 后用 GitHub API 独立回读，并在交付消息报告。未合并、未发布、未强推。
