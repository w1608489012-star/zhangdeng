# DEVICE-CORE02 交付报告｜设备历史趋势、健康记录与档案新鲜度

日期：2026-11-18  
分支：v2-device-core02  
产品基线：v2-device-core01 @ 96f71aa989354966cec2b131104d7df230a82235  
任务书起始提交：36cc883735c93ef1cafac17b9215881a6044684c（父提交为指定产品基线）  
源码实现提交：e82a128a805131e39d22a5ad0f3f9f92af2bdd62  
最终远端完整 SHA：由最终分支 ref 回读在交付消息中列明；本报告包含在后续文档提交内。

## 结论摘要

本批完成设备历史趋势、设备健康记录和档案刷新新鲜度的 V2 纵向实现。趋势读取复用 V1 TrendAnalyzer 与 LocalStore；历史查询使用隔离数据库的只读连接并在工作线程运行。健康记录列表与详情可查询；按正式施工指令，用户可以在显式启用的设备隔离实验中创建一条人工观察和观察笔记，并重新读取其来源、状态和时间。该手动写入没有进入非设备实验模式。

模型与自动化回归通过。Windows 11 真实可见窗口仅完成首页与设备页、显式开始监测及实际指标观察。用户以物理 Escape 停止了计算机操作会话，随后应用运行会话以 Ctrl+C 结束；因此没有完成趋势图与人工健康记录的可见操作链、第二窗口尺寸、完整键盘操作或正常关闭验证。不得将离屏 QML 测试算作可见界面验收。

## 已实现功能

### 设备历史趋势

- v2/app/domain/device_history.py 复用 V1 TrendAnalyzer 和 LocalStore 的样本、供电状态、事件及健康记录读取路径；历史连接以只读模式打开并启用 query_only。
- 页面呈现 CPU 与内存历史、存在有效数据时的 CPU 频率、供电变化、起止时间、有效/缺失计数、采样空档、不可用原因及规则候选事件。
- 缺失值不补零，频率缺失不表示降频；候选事件明确标作未确诊硬件故障，不将其写成硬件诊断结论。
- 图表系列最多展示 1,000 个点；摘要统计范围仍说明全部隔离会话样本数。历史读取不由每次采样 tick 触发，而由历史页显式刷新。
- v2/app/device_history_bridge.py 在 QThread 中异步读取历史；隔离模式关闭时不打开历史数据库，不启动采样。

### 设备故障与健康记录

- 复用 V1 LocalStore 的 health_cases、health_notes、case_occurrences 和事件查询能力。
- QML 提供记录列表、空状态、错误/加载状态、详情、来源类别与记录时间；切换标签或清除选择会清除旧详情。原始数据库路径、完整记录 ID、审计/证据 JSON 不下发给 QML。
- 在用户显式提交时，V2 DeviceMonitorSession 调用 V1 LocalStore 保存人工观察和一条观察笔记，状态为 open/待观察，来源为人工。保存笔记若失败，已创建观察记录不会被静默丢弃，界面状态报告部分保存并保留 case ID 以供回看。
- 人工观察、监测候选事件与确认的设备事实分别标识。本批没有健康问题确认/解决、自动诊断、系统修复、导出或执行能力。

任务书原文将人工新建与笔记排除在外，与本批正式施工指令要求的真实用户链冲突。源码提交同时更新任务书执行范围勘误：人工观察和一条笔记只限 --dev-isolated-db --dev-device-lab 临时 SQLite；列表/详情读取仍只读，且不扩展为确认或诊断。

### 设备档案新鲜度

- 先运行基线 RED 测试，因刷新结果缺少 refresh_state 而失败，证明旧值可能被当成本次成功读取。
- 修复后区分本次首次读取、变化、未变化、仅有历史值、本次不可用及本次读取值无效。
- 一次显式档案刷新只读取一次 sampler.device_facts；同一快照用于 V1 DeviceProfileService 持久化和当前状态计算。未能读取时保留原始来源、原记录时间和数值，但标成“历史值，未经本次确认”；不删除 V1 历史事实、不改 V1 schema。

## 自动化与回归结果

| 检查 | 状态 | 结果 |
|---|---|---|
| 档案新鲜度基线 RED | PASS（复现成立） | v2/verification/device_core02/01-red-device-profile-freshness.log：基线缺少 refresh_state，测试失败 |
| DEVICE-CORE02 定向域/QML测试 | PASS | 16 项 unittest 全部通过；v2/verification/device_core02/22-unittest-targeted-retry.log |
| 定向稳定性重复 | PASS | 3 次重复，每次 16 项通过；v2/verification/device_core02/11-device-core02-green-repeated.log |
| V2 全量（GitHub API 对齐快照） | PASS | 目标树 83a4e78bbc81e1727c3168aeb9a9e14c232ffbf3 + 源码提交 e82a128a805131e39d22a5ad0f3f9f92af2bdd62：238 passed，1 skipped，117.07 秒；日志 26-v2-remote-snapshot-final.log。首次快照缺少远端 qmldir，首轮失败记录 25；补齐原文件后通过。
| V1 设备/监测及指定相关回归（API 对齐快照） | PASS | 指定 10 个文件：138 passed、12 skipped，20.94 秒；日志 28-v1-remote-snapshot-final.log。首次快照缺少根目录 pyproject.toml，首轮失败 27；补入远端文件后复跑通过。早先本地目录 150 passed 日志 20 单独保留，不作为本项最终结果。
| 更广的额外 V1 回归（旧本地目录） | PARTIAL | 344 passed、16 skipped、3 failed；三项在 tests/test_sb010c_aic03_proactive_coordination.py，均因工作流状态实际为 queued 而测试预期 awaiting_approval。与设备功能无关；未改 V1 源码/旧测试；由于该额外测试来自旧本地目录，基线/环境归因仍 UNKNOWN。日志 19-v1-regressions-final.log |
| V09 回归 | PARTIAL | unittest 共 80 项：50 passed、30 skipped；另有 12 项程序性 Qt/QML smoke 通过。此 smoke 使用 offscreen/software，不作为可见 GUI 证据。日志 15、17 |
| pytest 定向复跑 | FAIL/环境异常 | 使用现有 Qt venv 并借用 Anaconda 的 pytest 模块时，Windows 进程发生原生访问冲突，退出码 -1073741819；保留于 21-targeted-device-final.log。随后在同一 PySide6 6.8.3 venv 以 unittest 运行相同 16 项全部通过；之后 API 对齐快照的 V2 全量 pytest 也通过。该单次原生崩溃仍未定位，不归因于应用代码或测试环境。 |
| compileall / diff | PASS | API 对齐快照的 v2/app compileall 通过（日志 30）；本地授权改动文件 git diff --check 通过，14 个改动代码/QML/测试文件无尾空格和合并标记（日志 23）。

## 历史压力与资源观察

在临时隔离 SQLite 中构造 12,000 条合成采样。全量样本数保持 12,000，图表限制为 1,000 点；本次 history adapter 读取耗时 138.941 ms，脚本墙钟 139.608 ms，返回健康记录 0 条。日志：v2/verification/device_core02/24-long-history-observation.log。

测试还检查历史 bridge.refresh() 不阻塞调用线程，并验证读取连接启用 query_only、前后数据库文件 SHA-256 一致。上述是当前 Windows/Python 环境下的合成夹具观察，不代表更长历史或其他机器的性能承诺。

进程 CPU/RSS、显示器分辨率与 DPI 未实测；没有为测量安装依赖或查询无关进程。正常窗口关闭和临时目录自动清理未完成可见验证。

## MMLR 验收

- **Model — PASS（程序性范围）**：趋势事实复用 V1 数据模型；读写边界、完整样本身份、人工/候选来源、缺测/空档、档案新鲜度、非设备模式隔离均有定向覆盖。健康观察写入仅是本批明确授权的临时数据库用户动作。
- **Material — PARTIAL**：实时监测/档案、历史趋势、健康记录按页面标签组织，复用微光公共组件和主题令牌；离屏 QML 测试通过。真实窗口没有实际浏览趋势和健康记录，布局/滚动/焦点仍待验。
- **Lighting — PARTIAL**：未知、不可用、历史未核验、候选异常、人工观察、部分保存和错误状态都有明确文本/语义；完整键盘焦点、错误提示和窄窗可读性没有在真实窗口逐项验收。
- **Rendering — PARTIAL**：真实 Windows 11 可见窗口在 900×650 Qt 逻辑尺寸打开，首页与设备页可见，显式启动采样后观察到 6 条真实设备样本及 CPU 频率不可用原因 0xC0000BC8。1366×768、趋势与健康记录操作未运行；DPI/显示器分辨率未记录。现场图像未导出为仓库文件；没有把 offscreen 截图冒充可见证据。

### 可见任务链状态

| 项目 | 状态 | 证据/限制 |
|---|---|---|
| 可见启动、首页进入设备页 | PASS（子集） | visible-launch-900x650.log |
| 显式开始监测并显示真实样本 | PASS（子集） | 观察到 6 样本；频率 API 返回不可用 NTSTATUS |
| 首页与设备页来源/状态联动 | PARTIAL | 实际看到了两个页面；完整首页摘要链未核验 |
| 趋势页面可见操作 | BLOCKED | 用户实体 Escape 中止本次计算机操作；QML 自动测试不是 GUI 验收 |
| 新建人工观察、笔记、重读详情 | BLOCKED | 自动化验证通过；本次没有可见交互 |
| 900×650 两页以外完整布局 | NOT_RUN | 没有逐页检查裁切、滚动与按钮可达性 |
| 1366×768 | NOT_RUN | 未运行 |
| Tab/Shift+Tab/Enter/Esc 与焦点 | NOT_RUN | 未完成 |
| 正常关闭、资源释放 | NOT_RUN | 应用通过 Ctrl+C 会话中断退出，退出码 1；不是正常关闭证据 |

截图清单：没有可提交的图片文件。可见窗口画面仅在计算机操作会话中被查看，未可靠导出；不以自动化/离屏渲染代替截图。

## 范围、安全与遗留

- 不修改 V1 main、src 或旧测试；V1 150 项相关测试通过。历史查询和健康记录读取不写正式数据库。所有人工观察测试使用临时 SQLite。
- 未运行真实应用、文件操作、硬件诊断或系统修复；未引入后台驻留、重复采样器或新数据库。非设备实验模式无设备历史连接。
- V03B 八项原生重命名失败继续 UNRESOLVED；FILE-CORE03 继续 LOCKED。UAT03/UAT04 与 DEVICE-CORE01 的窗口尺寸、资源测量、完整焦点链遗留仍保持原状态。
- 未使用 Git 原生 clone/fetch；本轮通过 GitHub API 读取目标树/blob，并组装独立测试快照。完整 V2 回归 238/1 与指定 V1 回归 138/12 在该快照内完成；本地 V1 src/tests 未作修改。读回记录见 v2/verification/device_core02/29-remote-tree-verification.txt。
- 本批只更新 43 项矩阵中设备相关责任，不代表全产品覆盖；视觉 A/B/C/R 路线没有冻结。未开始 DEVICE-CORE03。
- 报告与更新后的 43 项矩阵、功能台账、缺口路线一并提交；最终远端 HEAD 在交付回复中以 GitHub branch ref 实际回读值列示。

## 改动路径

源码与测试：
- v2/app/main.py
- v2/app/domain/device_monitor.py
- v2/app/domain/device_history.py
- v2/app/device_monitor_bridge.py
- v2/app/device_history_bridge.py
- v2/app/shell_bridge.py
- v2/app/qml/pages/DevicePage.qml
- v2/app/qml/pages/DeviceLivePanel.qml
- v2/app/qml/pages/DeviceTrendsPanel.qml
- v2/app/qml/pages/DeviceHealthPanel.qml
- v2/app/qml/components/TrendLineChart.qml
- v2/app/tests/test_device_core01.py
- v2/app/tests/test_device_core02.py
- v2/app/tests/test_device_core02_qml.py
- v2/construction/DEVICE_CORE02_TASK_20261118.md

证据：v2/verification/device_core02/ 下列 RED、GREEN、全量回归、V1/V09、静态检查、性能、API 快照与可见启动日志；新增首次装配失败和修正后通过日志 25–30。
