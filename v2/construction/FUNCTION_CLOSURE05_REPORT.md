# FUNCTION-CLOSURE05 施工与验证报告

## 交付结论

- **程序性功能与回归：PASS**（EE01 精确范围；隔离 SQLite；V1 真实日程与动作链）
- **Windows 可见 GUI：NOT_RUN**。本批只运行 Qt offscreen 程序测试，不以其代替实机验收。
- **原生 Git 检出、状态与 `git diff --check`：BLOCKED**。当前交付目录没有 `.git` 元数据；GitHub 分支与对象通过 GitHub API 核验。远端 Commit/Tree SHA 由交付响应提供。
- V03B 仍为 **UNRESOLVED**；FILE-CORE03 仍为 **LOCKED**。

## 基线核验

GitHub 分支 `v2-function-closure05` 开工时指向 Commit `42f176302c40e03df16ff67891db9053d663a238`，其 Tree 为 `fdfc00fcfd5cd9b328f76ed04117a3a7e4aea459`，与指定父提交一致。来源是 GitHub API 对分支、Commit 和 Tree 的读取；本地导出工作区没有 `.git`，因此没有声称完成原生 clone/fetch。

已检查 V1 `AutomationRuleService` 的 `process_due_schedules()`、`scheduler_wait_seconds()`、`_once_occurrence()`、`claim_next()`、`begin_action()`、`execute_action()`、`list_runs()`、`run_events()`、`activities()`。V1 提供本机日程解析、20 秒迟到宽限、去重状态、全局日程扫描、FIFO 领取、WorkerFileLock 与动作执行；扫描和 FIFO 都是全局合同，不能直接开放给只允许一个受控规则的 V2 页面。

因此 V2 在隔离数据库上安装窄约束：仅一条一次性本机日程、仅 `record_event` / `diagnostic_summary`、禁止非许可队列进入、限制单一待领取 occurrence，并在 V1 领取及动作派发边界复核规则身份、版本、授权、动作与 occurrence。数据库事实仍由 V1 服务和 SQLite 产生，不另建调度器、队列或状态机。

## 实现范围

1. `main.py` 增加 `--dev-automation-once-schedule`。该许可要求同时提供 `--dev-isolated-db --dev-automation-lab --dev-automation-manual-run`，并沿用实验模式互斥检查；普通演示及原 FC04 模式没有一次性定时监听器。
2. 新增 `automation_once_schedule.py`：复用 V1 `AutomationRuleService`，对一次性规则、队列范围、到期 occurrence、领取和动作派发做隔离门禁，并用独立只读 SQLite 连接核验运行、事件、活动和计划去重事实。
3. 新增 `automation_once_schedule_lab.py`：把定时授权绑定规则完整身份、版本、定义和本机时区身份；只在获明确授权后启用监听。QTimer 仅负责唤醒，V1 数据库处理在独立工作线程及独立 `LocalStore` 连接中完成。线程未结束、结果未知或 WorkerFileLock 尚未核验时拒绝关闭并保留隔离资源。
4. 扩展 `AutomationRuleBridge`、`AutomationPage.qml`、`App.qml`：展示本机时间、授权后将自动执行的说明、日程状态、结果状态和关闭保护。授权总开关与规则仍须分别确认；一次性日程到点不要求第二次运行确认。
5. 禁止日常/每周循环、通知、工作流/工作空间/文件/应用操作、外部命令、网络和后台常驻。默认自动化模式仍不创建该服务。

## RED → GREEN 与数据事实

初期 RED 揭示了具体缺口，失败日志未覆盖或删除：

- `ee01-20261123T064509717481Z`：1 PASS、7 FAIL，暴露初始接线/授权/日程合同不完整。
- `ee01-20261123T085703530761Z`、`ee01-20261123T085816078831Z`：各 4 PASS、4 FAIL、4 ERROR。失败路径进入 UNKNOWN 后保留运行锁，测试 teardown 因未完成只读恢复而拒绝关闭；这是保护行为，不以强制清理伪造通过。
- `ee01-20261123T092523784382Z` / `ee01-20261123T092940857884Z`：运行线程仍 UNKNOWN。日志定位到线程重建 V1 `TaskService` 时缺少必需的 `sample_interval_seconds`，导致服务无法初始化并保留隔离资源。修复为按应用既有值 `10` 构造独立线程服务后，真实 V1 路径完成。
- QML 定向检查也先后复现了测试未选择“规则编辑”分类、以及状态面板位于规则分类而非编辑分类的测试定位问题；按页面真实分类切换后再检查，不更改产品业务或弱化断言。

最终 `function_closure05` 共 **15/15 PASS，0 FAIL、0 ERROR、0 SKIP**，pytest 执行耗时 5.46 秒；EE01 摘要耗时口径为 6.234 秒（含其执行包装耗时）。最终精确集合在 `approved_nodes.json` 中，验证日志：

- Verify：`ee01-20261123T094228701556Z-collect.log`、`ee01-20261123T094228701556Z-summary.json`，15 个节点收集成功。
- GREEN：`ee01-20261123T094230093307Z-collect.log`、`ee01-20261123T094230093307Z-run.log`、`ee01-20261123T094230093307Z-summary.json`。
- `ee01-20261123T093214453527Z` / `ee01-20261123T093215811851Z` 是增加两项 V1 动作/停用测试前的13节点中间检查，不计入最终15节点结果。

真实 V1 运行测试在可控时钟下驱动 QTimer，到点后通过 V1 `process_due_schedules()`、`claim_next()` 与 `execute_action()` 完成一次 `record_event`。独立 SQLite 回读确认只有一条新增运行、一条本地活动，运行事件顺序与完成结果一致，活动内容匹配批准定义，且 `workflow_runs` / `workspace_runs` 未增加。另一测试真实执行 V1 `diagnostic_summary`，回读 `local_health_history` 来源与动作结果。定时到点本身用确定性测试时钟而非等待真实未来日期；因此这证明程序性到期路径，不是实机长期等待观察。

RED/收口过程的完整 EE01 原始日志保留在 `v2/tools/evidence/`，包括初始 RED、响应丢失/UNKNOWN RED、TaskService 初始化失败、QML 分类检查失败及最终 GREEN。所有日志经过 EE01 脱敏；只含合成规则与隔离数据库证据。

## 验收矩阵

| 要求 | 状态 | 证据/边界 |
|---|---|---|
| 四个显式启动参数及其他实验模式互斥 | PASS | `test_once_schedule_mode_requires_all_four_flags_and_excludes_other_labs` |
| 两级授权、默认禁用、取消与重复唤醒不重复 | PASS | 规则/总开关确认测试；同一 occurrence 再扫描和时钟回拨的记录计数不变 |
| 两种许可本地动作经 V1 真实处理 | PASS | `record_event` 与 `diagnostic_summary` 使用隔离数据并独立回读 |
| V1 全局扫描及 FIFO 风险门禁 | PASS | RED/合同测试显示未加边界的 V1 扫描可创建两条规则运行；V2 SQLite 约束和精确候选门拒绝扩域 |
| 资源准入、20 秒迟到宽限、错过与时钟回拨 | PASS | 协调任务占用时等待准入；超过宽限记为 missed；回拨不重建运行 |
| 重启/关闭期间不补跑，时区身份变化需重新授权 | PASS（程序性） | 新适配器不会恢复旧授权监听；时区签名变化阻断；无真实 Windows 时钟/重启周期等待 |
| 夏令时不存在的本机时间不平移执行 | PASS（确定性） | V1 occurrence 返回无有效时刻时记录 missed 且没有活动；未在真实 DST 切换当天等待 |
| 规则停用后排队 occurrence 不派发 | PASS | V1 真实处理创建 queued 事实；明确停用后转 skipped，无 action_started 或活动 |
| 提交/响应未知时不重放，关闭保护 | PASS（程序性） | 注入 V1 日程写入后响应丢失；UNKNOWN 阻断第二次调用/关闭，仅只读恢复 |
| Qt 后台线程退出与资源释放 | PASS（程序性） | 线程闸门测试证明关闭等待线程结果、资源关闭后数据库可读写/关闭；不代表 Windows 窗口实机退出已验 |
| Windows 可见 GUI、实际日期到点等待、DPI与实机窗口关闭 | NOT_RUN | 本批没有可见窗口授权或截图 |
| 原生 Git 检出/`git diff --check` | BLOCKED | 导出目录无 `.git`；另做 `compileall` 与目标文件尾随空白检查 |

## EE01 清单及回归

GitHub 父提交中的17个既有 scope 共 **1,181 个节点**。程序化逐 scope 比较父版和本次 `approved_nodes.json` 的数组及顺序，17 组均完全一致；新增仅 `function_closure05` 的15个明确节点。本次总数 **1,196**。

父版与当前以下安全限制保持一致：`v2_full`、`knowledge`、`app_security`、`v1_safe`、`v09_safe` 仍为 `static_only`，未执行；四个禁用 Tk 基节点签名及其参数化实例限制未改变。`efficiency_smoke` 是原批准可执行范围，15项通过。

最终源码身份经过 EE01 哈希守卫；清单 SHA-256：

- `approved_nodes.json`: `648b2fe4980b36bc83df7229d13f4bbab57f915dab5274b82936d56de8bdd410`
- `test_scopes.json`: `850b12c1bcb20858e2b83fd1fd7731a919fa24c8c2607f9b86f376fc758bbf48`
- `test_runner.py` 的规范化 Runner SHA-256：`cc67f074fb1409ceab32ba26a638a4c80795662ad5a820f1361cabc60a6dceca`

最终基线回归（均经 EE01 命名入口，offscreen）：

| 范围 | 结果 | 运行证据 |
|---|---:|---|
| `function_closure01` | 12/12 PASS | `ee01-20261123T094300628706Z` |
| `function_closure02` | 17/17 PASS | `ee01-20261123T094305183756Z` |
| `function_closure03` | 20/20 PASS | `ee01-20261123T094312758373Z` |
| `function_closure04` | 18/18 PASS | `ee01-20261123T094322245750Z` |
| `efficiency_smoke` | 15/15 PASS | `ee01-20261123T094327692466Z` |

上述回归合计 82 项全通过；加 FC05 最终15项，共97个本批通过节点。`compileall -q v2/app` 退出码0，UTF-8/JSON 清单校验通过，改动源文件尾随空白扫描0项。`git diff --check` 因无 Git 元数据而未执行，不能据替代扫描声称该命令通过。

## 修改路径

- `v2/app/main.py`
- `v2/app/shell_bridge.py`
- `v2/app/automation_rule_bridge.py`
- `v2/app/domain/automation_rule_lab.py`
- `v2/app/domain/automation_once_schedule.py`（新增）
- `v2/app/domain/automation_once_schedule_lab.py`（新增）
- `v2/app/qml/pages/AutomationPage.qml`
- `v2/app/qml/App.qml`
- `v2/app/tests/test_function_closure05.py`（新增）
- `v2/tools/test_runner.py`
- `v2/tools/test_scopes.json`
- `v2/tools/approved_nodes.json`
- 本报告及报告引用的脱敏 EE01 日志/摘要

未修改 V1 `src/`、V1 原有测试或正式数据。隔离 SQLite 和测试生成的合成记录未作为数据库文件提交。

## MMLR 与剩余限制

- **Model：PASS（程序性）**——使用 V1 日程、授权、执行锁、动作服务及 SQLite 事实；V2 仅加隔离边界。
- **Material：PARTIAL**——沿用微光页面与组件，定时授权文案和状态已接线；未做整体视觉改版。
- **Lighting：PARTIAL**——提供授权/等待/完成/错过/失败/UNKNOWN 等程序状态与危险边界提示；真实视觉对比、布局及可读性未验。
- **Rendering：NOT_RUN**——没有可见 Windows GUI；offscreen 测试只证明 QML 加载和分类状态。

程序性覆盖不能证明真实日期等待、Windows 系统时钟前后跳、实际时区切换事件、跨 DST 的真实机器时间行为或可见窗口中的关闭交互。只允许一个隔离一次性 schedule；并行多日程明确不支持。V03B 原生重命名八项仍 UNRESOLVED，FILE-CORE03 仍 LOCKED。

## 提交身份与回退

- 回退锚点：`42f176302c40e03df16ff67891db9053d663a238` / Tree `fdfc00fcfd5cd9b328f76ed04117a3a7e4aea459`。
- 本地 `.git` 不存在。最终远端提交通过 GitHub API 基于该精确父提交创建，并以分支 head 重新读取核验；这不是原生 `git push`。最终 Commit 与 Tree 的完整 SHA 由交付响应列出，并以远端分支读取结果为准。
- 未合并、未发布；没有启动 FC06。
