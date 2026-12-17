# DEVICE-CORE03 施工与验收报告

日期：2026-11-19

仓库：`w1608489012-star/zhangdeng`

分支：`v2-device-core03`

施工基线：`v2-device-core01` @ `077c0435f02a09057779be201e7e6376db4ee02e`

任务书提交：`f0c366898cc120c1dc211252ef5df22ca719417a`

开工核验：GitHub API 分支读取确认 `v2-device-core03` 仍指向任务书提交 `f0c366898cc120c1dc211252ef5df22ca719417a`，其 tree 为 `e9fba2b63037b680cf688355040d8ea9a8bd9e45`，父提交为指定产品基线。未使用原生 `git fetch/clone`；本轮不得据此宣称原生远端检出通过。

## 结果摘要

| 项目 | 结果 | 证据/限制 |
|---|---|---|
| 隔离 SQLite 的健康记录追加、问题确认、记录解决与回读 | **PASS（程序性）** | 复用 V1 `LocalStore` 既有表与接口；所有人工写入都需在显式设备实验模式，并回读核实。 |
| 异步历史详情身份与过期结果保护 | **PASS（自动化）** | 清空详情、切页、换选中项、刷新代次变化时，迟到结果不能覆盖当前对象；工作由单线程 `QThreadPool` 运行，完成信号延后至 worker 退出。 |
| 趋势时间轴、缺失与空档表达 | **PASS（程序性）** | 使用样本 UTC 时间戳定位，重复/无效时间与真实采样空档断开；缺失值不补 0，断点在下采样中保留，显示点数有界为 1,000。 |
| 三项遗留中的覆盖台账与来源/顺序 | **PASS（文档核对）** | 已更新 43 UI 矩阵、跨模块总台账及长期缺口/MMLR 路线；43 个稳定 UI ID 全部保留且唯一。 |
| 真实 Windows 可见窗口操作、截图与 DPI/布局验收 | **BLOCKED / NOT_RUN** | 用户明确要求未经授权不得恢复桌面控制。本轮未启动可见窗口、未截屏、未操作鼠标键盘，也未测窗口尺寸/DPI/关闭后的进程退出。离屏 QML 测试不代替 GUI 验收。 |
| 原生 Git 远端检出 | **NOT_RUN** | 远端状态由 GitHub API 核对；未执行 Git 原生 fetch/clone。 |

## 实际实现

### 健康记录与问题确认闭环

- 通过 V1 `LocalStore` 已有 health case/note 存储，实现持续添加人工观察、处理动作、处理结果和待确认问题。记录带来源与时间，写入后回读并核对对象身份和内容。
- 历史读取复用 V1 `src/super_brain/trends.py` 的 `TrendAnalyzer` 与 `src/super_brain/storage.py` 的 `LocalStore`；未新增数据库或改动 V1 schema。
- 增加明确的单条问题确认流程。确认前复核待确认笔记的完整身份、所属记录与状态；确认后重新读取状态。确认一条问题不会自动解决其父记录。
- 独立提供“将该健康记录标记为已解决”的显式操作；有未确认问题时阻止解决。该动作只改变隔离数据库中的记录状态，不表示设备故障已修复。
- 人工记录、规则/监测候选、自动采集事实和已确认问题在界面状态与数据来源上区分。记录人工处理动作只描述用户输入的记录，不调用系统操作。
- Python 到 QML 仅传递本次会话的 opaque token；不把完整数据库 ID 暴露给 QML。错误身份、过期 token、非设备实验模式均安全拒绝。

### 异步历史详情竞态

- 用刷新代次、视图活动状态、选择 epoch 与请求身份共同判断异步结果是否仍对应当前 UI。切页、清空详情、快速切换记录或重新刷新后，旧请求结果被丢弃。
- 确认和解决动作绑定当前 opaque token 与完整父/子对象关系，提交时再查当前状态；确认完成后延迟只读刷新，避免详情响应和确认状态竞态。
- 线程完成顺序测试先复现“worker 尚未退出而 UI 已收到完成通知”。最终用单线程 `QThreadPool` 承载历史读取，并在确认 worker 停止后发布完成状态；避免旧 `QThread` 生命周期在 Qt 测试运行时触发原生 abort。

### 趋势图真实时间与断点

- 趋势数据以 UTC epoch 时间戳定位横轴；保留格式化时间供显示。
- 样本缺失、不合法或时间戳无法解析时不伪造数值；时间戳重复/逆序或采样间隔异常时插入断点。断点按原始数据检测，再透传到有界下采样结果，图表不连出跨空档的连续线段。
- CPU、内存、有效频率、供电状态及样本时间/数量/缺失统计继续通过 V1 `TrendAnalyzer` 与 LocalStore 既有读取能力提供；候选异常仅作为线索，不作为确诊事实。

## RED → GREEN 证据

修复前的隔离回归实际复现了以下缺口，脱敏失败摘要保留在 `v2/verification/evidence/`：

1. 清空详情后迟到响应重新填入旧详情，以及选择 B 后 A 的慢响应覆盖当前选择。
2. 历史样本缺少真实 `timestamp_epoch`，趋势图不能按真实时间定位，采样间隔也未保留可绘制断点。
3. 受控健康记录会话没有追加笔记实现，观察/问题写入测试失败。
4. 历史 worker 完成通知先于线程退出，且 ShellBridge 缺少专用历史更新信号。

修复后 `test_device_core03.py` 为 **14 passed**；相关 QML 状态/交互与完整 V2 回归均通过。最终完整日志为 `DEVICE_CORE03_GREEN_v2_full_final.log`。第一次异步线程生命周期方案出现 Qt 原生 abort，已保留本地诊断证据；最终版本改为受控单线程池，并以全量测试重新验证。未把早期失败或离屏窗口结果写成可见验收通过。

## 测试与程序性性能观察

环境：Windows 11、Python 3.12、现有 PySide6 6.8.3 环境；未安装系统级工具、未提权。测试使用临时 SQLite 与合成样本。

| 验证 | 实际结果 | 日志 |
|---|---:|---|
| V2 全量自动化 | **254 passed, 1 skipped**，121.12 s | `v2/verification/evidence/DEVICE_CORE03_GREEN_v2_full_final.log` |
| DEVICE-CORE03 定向域测试 | **14 passed**，5.14 s | `v2/verification/evidence/DEVICE_CORE03_V2_core03_qtpoll_final.log` |
| 相关 V1 回归（10 个指定测试文件） | **144 passed, 1 skipped**，24.73 s | `v2/verification/evidence/DEVICE_CORE03_V1_relevant_regressions_final.log` |
| V09 回归 | 80 项：**50 passed, 30 skipped** | `v2/verification/evidence/DEVICE_CORE03_V09_regression_final.log` |
| `compileall v2/app` | **PASS**，退出码 0 | `DEVICE_CORE03_compileall_final.log` 与 `DEVICE_CORE03_compileall_exit_code.txt` |
| `git diff --check`（本批明确文件清单） | **PASS**，无空白错误 | `DEVICE_CORE03_git_diff_check.log` 与退出码文件 |
| 合成趋势读取/资源烟测 | **PASS（程序性单次观察）** | `DEVICE_CORE03_perf_smoke.py`、`DEVICE_CORE03_perf_smoke_output.log`、退出码文件 |

资源烟测生成 12,000 条合成 SQLite 样本后读取趋势快照：服务报告读取 **255.64 ms**，实测 `load_snapshot` **256.51 ms**；返回点数 1,000/上限 1,000。该 Python 进程峰值 working set 为 **29,585,408 bytes（约 29.59 MB）**。CPU 时间差 **29.8906 s**覆盖合成样本生成和读取全过程，不能归因成纯查询时间。该测量不含 Qt 渲染或可见窗口，不构成产品性能保证。

先前完整 V1 套件已记录 **776 passed、15 skipped、13 failed**；本轮没有重跑，也没有修改 V1。八项 V03B Windows 原生重命名执行仍 **UNRESOLVED**；其余历史失败继续保留原归因，不由本轮选定 V1 子集结果销账。

该完整 V1 结果中的 13 项失败按原日志保留：SB008 临时私人资料库初始化 1 项；SB010 工作流状态预期 `awaiting_approval`、实际为 `queued` 3 项；V03B Windows 原生文件执行 8 项（继续 UNRESOLVED）；旧版 Tk 工作流详情滚动条映射 1 项。原始日志包含受限环境临时路径，未随本批提交；脱敏失败清单保留在 `DEVICE_CORE03_V1_full_failures_sanitized.log`。本轮一次相关 V1 子集的首次启动因未传入 V1 `src` 导入目录而出现 collection error；补齐导入路径后，指定子集重新运行并取得 144 passed/1 skipped，配置错误记录在 `DEVICE_CORE03_V1_runner_setup_sanitized.log`，不计作代码失败。

## MMLR 验收状态

- **Model — PASS（程序性）**：复用既有 V1 LocalStore/趋势服务和既有数据库表；写入/回读复核、身份与状态守卫、独立的“确认问题”与“解决记录”状态均有隔离 SQLite 测试。
- **Material — PARTIAL**：在现有微光设备页面中加入趋势与健康记录能力、状态说明和确认弹窗；只完成离屏 QML/对象树与交互检查，未做本轮可见视觉对照或窄窗观察。
- **Lighting — PARTIAL**：人工、自动事实、候选和确认状态有明确文案；确认/取消、保存错误及未解决问题安全阻断有程序测试。鼠标键盘焦点和用户实操反馈未验。
- **Rendering — BLOCKED / NOT_RUN**：遵守未获授权不得控制桌面的指令，本轮未启动任何真实可见窗口，未采集截图、DPI、屏幕分辨率、尺寸/响应或关窗资源数据。自动化 QML 测试与资源烟测不是渲染验收。

## 可见验收的后续手动步骤（需用户明确授权后执行）

在 Windows PowerShell、仓库根目录与已安装的现有虚拟环境中运行：

```powershell
.\.venv-win11-uat\Scripts\python.exe .\v2\app\main.py --dev-isolated-db --dev-device-lab
```

仅在用户允许后，检查设备页三个标签、历史选择/刷新后旧详情是否清除；录入合成观察、处理结果和待确认问题；分别取消/确认指定问题，核对父记录仍未解决，再单独解决；观察趋势空档和缺失；测试 900×650 与 1366×768 的可达性、Tab/Shift+Tab/Enter/Esc、页面切换、正常关闭和临时 SQLite 清理。确认/解决仅作用于本次临时数据库；不得执行系统诊断、修复或外部应用启动。

## 台账与范围

更新文件：

- `v2/verification/V2_COVERAGE01_43_UI_MATRIX.md`
- `v2/verification/V2_COVERAGE01_FUNCTION_LEDGER.md`
- `v2/verification/V2_COVERAGE01_GAPS_AND_MMLR_ROADMAP.md`

本轮代码变更：

- `v2/app/domain/device_monitor.py`
- `v2/app/domain/device_history.py`
- `v2/app/device_monitor_bridge.py`
- `v2/app/device_history_bridge.py`
- `v2/app/shell_bridge.py`
- `v2/app/qml/components/TrendLineChart.qml`
- `v2/app/qml/pages/DeviceHealthPanel.qml`
- `v2/app/qml/pages/DevicePage.qml`
- `v2/app/tests/test_device_core02.py`
- `v2/app/tests/test_device_core02_qml.py`
- `v2/app/tests/test_device_core03.py`

矩阵仍有 43 项、43 个唯一稳定 ID；长期顺序、来源提交与未完成责任继续保留。候选/待裁决路线未升级为批准功能。DEVICE-CORE01 的未完可见验收不因这批程序测试而销账。

## 改动范围与边界

本批只提交 V2 应用代码、测试、证据和上述 V2 台账。V1 `main`、`src/` 和原有 V1 测试均未修改；未访问正式用户数据库/文件，未联网采集设备数据，未执行系统诊断、修复或外部应用启动。FILE-CORE03 继续 **LOCKED**，V03B 原生重命名执行继续 **UNRESOLVED**。没有合并、发布、冻结视觉路线或启动后续施工批次。

提交前与推送后都必须重新读取 `v2-device-core03` 远端 HEAD 和本报告所在 blob；最终 SHA 以报告提交 SHA 为准。由于报告内容不能包含自身的 Git SHA，本段应与最终交付消息中的完整远端 HEAD 一并阅读。
