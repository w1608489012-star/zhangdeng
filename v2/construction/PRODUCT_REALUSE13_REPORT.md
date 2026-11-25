# PRODUCT-REALUSE13｜自动化与工作流联动收口报告

## 交付判定

**总体：PARTIAL。** 在显式隔离许可下，自动化手动触发及一次性日程可通过 V1 服务创建唯一工作流运行；单一工作流消费者可领取并执行本批验证的步骤。涉及工作空间副作用的工作流会停在 V1 审批关口，只有独立批准后才进入 REALUSE04 的执行链。V1 提交后响应丢失的场景保留 UNKNOWN，必须先经 V1 取消和只读事实核验才能解锁。

本批没有开放普通模式自动化。真实定时器长期运行、关闭期间错过日程的生产应用行为、复杂未接入步骤和 Windows 可见 GUI 尚未完整验收。因此不宣称整个跨模块自动化体系已完成。

| 项目 | 状态 | 证据与范围 |
| --- | --- | --- |
| 远端基线 | PASS | 开工复核时，远端分支 v2-product-realuse13 指向指定父 Commit 284717a0d724bf0e2be1469887586e4675904b5d；指定父 Tree 为 f4d3700e153c870d89ceee623aa8e9a9d445eeb5。提交时以父 SHA 作非强制更新保护。 |
| 本地原生检出 | BLOCKED | 当前源码导出目录没有 .git。它不是远端父提交的完整工作树；目录清单曾见 38 个同名文件内容不同、910 个本地独有路径和 3,055 个远端独有路径。已对本批纳入的关键源码和测试清单做定向比较，但不能把本地目录称为干净的原生检出。 |
| 来源授权与绑定 | PASS（隔离专项） | 新联动许可要求全部既有隔离、自动化、工作流、工作空间用户应用与持久会话门禁；绑定保存工作流身份、版本、定义快照及授权状态。撤权、停用、改版或定义变化使旧绑定失效。 |
| 手动规则触发工作流 | PASS（隔离专项） | 经 V1 AutomationRuleService 创建运行，并由 V1 WorkflowService.start_from_automation 建立一条 source_kind=automation 的工作流运行；独立 SQLite 回读来源、规则、版本、步骤、事件和活动。 |
| 一次性日程触发 | PASS（可控时钟专项） | 通过 V1 一次性日程处理逻辑创建唯一 occurrence 和关联运行。重复处理不增加自动化运行或工作流运行。未等待真实墙钟到点，因此不代表长期定时唤醒性能验收。 |
| 工作流消费者及审批 | PASS（合成目标） | 一个 V2 工作流消费者驱动 V1 工作流服务。工作空间运行首先处于 awaiting_authorization，启动请求与进程事实均为空；批准后才经既有执行链启动固定无害合成目标，并核验进程映像身份。 |
| 提交响应丢失恢复 | PASS（故障注入路径） | V1 已提交工作流运行但返回 ID 前抛错时，自动化进入 UNKNOWN；只读核验发现唯一 queued 子运行后仍保持阻断。经 V1 取消，再独立核对状态后才解锁；没有重放或执行步骤。 |
| 普通模式与未授权动作 | PASS（程序测试） | 联动许可缺失或任一前置门禁缺失时模式解析拒绝；规则及工作流授权分离；未绑定或失效工作流不进入执行。 |
| Windows 可见 GUI | NOT_RUN | 本批运行的是 Qt offscreen 程序测试；没有可见窗口、鼠标键盘、DPI 或真实截图验收。 |
| 原生 Git fetch/push 与 diff 检查 | BLOCKED | 缺少 .git 元数据。文件和 Commit 通过 GitHub API 写入与读取；这不是原生 Git push。 |

## 实际实现

- 新增显式参数 --dev-automation-workflow-link。它不能独立开启，需同时满足隔离数据库、自动化、自动化手动触发、一次性日程、工作流实验、工作流手动运行、工作空间用户应用和持久化应用工作空间许可。其他独立实验仍互斥。
- 自动化规则可选择一个已保存工作流并绑定完整 ID、版本、步骤定义及授权快照。只有联动许可启用时才允许此动作；没有绑定、规则/工作流停用、撤权、删除、版本或定义变化时拒绝旧确认与派发。
- 手动和一次性日程入口都复用 V1 AutomationRuleService 与 WorkflowService.start_from_automation。V2 没有增加第二套调度器、队列或工作流运行表。
- 一个 WorkflowCenterBridge 负责自动化来源的工作流消费。来源必须明确为本次已核验的 automation occurrence；执行前再次核验规则、来源运行、工作流版本和步骤快照。步骤执行及事件仍由 V1 工作流服务记录。
- 自动化创建工作流运行不等于工作流完成。需要人工审批的工作空间步骤先生成 V1 授权等待记录，不提交启动请求；审批通过后再通过已有工作空间执行及应用身份保护。自动化授权不会替代工作流授权、工作空间计划确认或单项目标权限。
- AutomationPage 增加绑定工作流的选择与状态说明。offscreen 测试确认只显示符合绑定与授权条件的选项。未把页面文案或排队状态当成执行成功。

## 独立数据与安全事实

P13 专项使用隔离 SQLite、受控临时目录、固定无害合成应用及可控时间。没有读取正式用户数据库，没有启动用户安装应用，也没有访问个人目录。

1. 手动规则运行：V1 数据中仅有一条关联运行；source_kind、source_id、source_rule_id 与自动化 occurrence 相符。两步 workflow run 都记录版本 1 和 completed；独立读取 workflow_events 与 workflow_activities 相互核对。该本地步骤场景没有创建 workspace_runs。
2. 一次性日程：V1 日程处理创建一个自动化 occurrence 和一个工作流关联；重复处理仍只有一条。之后由同一工作流消费者执行并从 SQLite 回读终态。
3. 审批及目标副作用：审批前工作空间记录为 awaiting_authorization，目标项 ready，request_submitted 与 process_confirmed_running 均为空，测试进程列表为空。明确批准后，只有一个合成目标进程被创建；独立核对 PID 存在、映像路径与已登记的临时目标一致，工作流和工作空间事实关联正确。测试等待进程自然退出后才清理目标目录。
4. 响应丢失：故障注入发生在 V1 start_from_automation 已提交而调用方未收到返回值之后。初始 RED 显示适配器错误地报告 failed。修复后，同一故障令运行返回 UNKNOWN；SQLite 中恰有一条 automation occurrence 和一条 queued workflow run，没有活动或已执行步骤。只读复核没有解除阻断；通过 V1 cancel 后再核对 workflow run、取消事件、步骤和活动事实，确认 cancelled 且仍只有一条运行，才解锁。
5. 重放、规则/工作流授权撤销以及版本变化的阻断由 P13 精确节点覆盖。UNKNOWN 不自动重试；历史浏览不触发新运行。

## 可执行步骤与未接入责任

本次隔离路径保留既有只读步骤 device_status、diagnostic_summary、execution_summary，并接入 V1 既有工作空间检查、授权目标检查、approval 和 workspace_launch。工作空间启动仍受人工审批与 REALUSE04 单项执行权限控制。

本地信息整理、文件搜索及其他 V1 步骤没有在本批获得新的可执行许可。现有文件服务与工作流步骤并不自动构成安全的工作流调用合同；没有完整目标身份、权限、取消和结果恢复证据的步骤继续未接入。通知、Shell、外部命令、任意文件写入及其他未批准动作仍拒绝。

一次性日程使用可控时钟验证 V1 到期处理和去重，未等待真实日期到点；应用关闭期间错过日程、时钟跳变和长时唤醒的实机行为保留为后续验证项。周期性日程在 V1 合同内但未在本批纳入自动化到工作流的端到端测试。等待审批时不保留第二个消费者；长期空闲与并发压力未测。 此外，本批未针对 automation 来源单独做人工拒绝、审批超时、审批等待中规则撤权、WorkerFileLock 冲突、协调器拒绝准入和进程重启后的恢复故障注入；P12 通用审批拒绝测试不能替代这些跨来源场景验收。

## 测试及证据

环境：隔离 Python 3.12.4、pytest 7.4.4、PySide6 6.8.3；Qt offscreen；使用 EE01 命名入口及既有安全插件。五个 static_only 范围未运行。 EE01 摘要中的 baseline_sha 50e7e2c20c3f007ee7e25c2bc4f930eda3fcdfe4 是既有 EE01 执行框架锚点，不是本批产品父 Commit；本批产品基线仍为 284717a0d724bf0e2be1469887586e4675904b5d。

| 测试范围 | 实际结果 | 执行时间 | 证据 |
| --- | --- | --- | --- |
| product_realuse13 RED | 7 PASS、1 FAIL、0 SKIP/ERROR，退出码 1 | 14.453 秒执行 | ee01-20261125T092620407152Z-run.log 与 summary.json |
| product_realuse13 GREEN | 8 PASS、0 FAIL/SKIP/ERROR，退出码 0 | EE01 14.297 秒；pytest 日志 13.44 秒 | ee01-20261125T093025670940Z-verify summary.json；ee01-20261125T093031696451Z-run.log 与 summary.json |
| product_realuse11 关联回归 | 17 PASS、0 FAIL/SKIP/ERROR，退出码 0 | 4.875 秒执行 | ee01-20261125T093119515319Z-verify summary.json；ee01-20261125T093121554864Z-run.log 与 summary.json |
| product_realuse12 关联回归 | 11 PASS、0 FAIL/SKIP/ERROR，退出码 0 | 18.922 秒执行 | ee01-20261125T093128419525Z-verify summary.json；ee01-20261125T093130692027Z-run.log 与 summary.json |
| Python compileall | PASS，退出码 0 | 1.5 秒 | 命令仅编译 v2/app；无执行业务操作 |

RED 的准确原因是：V1 已提交唯一工作流运行，但返回 ID 丢失时，旧逻辑把 UNKNOWN 结果标成 failed。最小修复补充有界只读关联事实核验；无法唯一确认或运行仍 queued 时继续锁定，只有 V1 取消与只读回读一致后才解除。

EE01 清单继承核验：从远端父提交读取 UTF-8 JSON，父清单 31 个既有范围合计 1,320 节点；本地 31 个旧数组逐项、逐顺序完全相同。仅新增 product_realuse13 的 8 个精确测试节点，合计 1,328。五个 static_only 的范围状态、节点数组和文件边界保持不变。清单核验摘要位于 v2/tools/evidence/product-realuse13-manifest-audit.json。EE01 执行入口的规范化哈希为 6ffc79afa6b31bb11c5023e2339f6ee340e36fd09c9454c9d86a4bfed2a64de1；执行入口权限未放宽。

## MMLR 状态与缺口

- Model：PASS（仅已测试纵切片）。自动化规则、occurrence、工作流运行、版本、步骤、审批及工作空间执行事实由 V1 服务和隔离 SQLite 提供；联动确认与来源绑定可核验。
- Material：PARTIAL。沿用现有自动化页和工作流组件，只增加工作流绑定选择与状态解释；没有进行整体视觉重设计，也未做可见窗口检查。
- Lighting：PASS（程序合同）。自动化授权、工作流授权、待审批、已批准、执行中、终态和 UNKNOWN 不合并成单一成功状态；副作用启动必须经过原人工审批。
- Rendering：NOT_RUN。offscreen 结果只证明程序交互，不代替 Windows 可见窗口验收。
- 性能：PARTIAL。定向测试耗时已记录；没有长期调度、并发或资源压力测量。

## 变更范围

本批仅修改 V2 联动模式、自动化规则/持久化适配器、工作流适配器/Bridge、AutomationPage、P13 精确测试、EE01 清单及本报告/证据。未修改 V1 src、V1 原有测试或工作流视觉路线。

主要源码：
- v2/app/main.py
- v2/app/automation_rule_bridge.py
- v2/app/domain/automation_rule_lab.py
- v2/app/domain/automation_persistent_lab.py
- v2/app/domain/automation_persistent_schedule.py
- v2/app/domain/workflow_center_lab.py
- v2/app/domain/workflow_manual_run.py
- v2/app/workflow_center_bridge.py
- v2/app/qml/pages/AutomationPage.qml
- v2/app/tests/test_product_realuse13.py
- v2/tools/approved_nodes.json
- v2/tools/test_scopes.json

本地导出工作目录无原生 Git 元数据，因而 git diff --check、原生 fetch/push 和干净检出均为 BLOCKED。远端变更以 GitHub API 基于指定父 Commit 创建，再通过 expected_sha 且 force=false 更新目标分支。该方式不冒称原生 Git push。提交和 Tree 的完整 SHA 由 GitHub 交付回执提供。

V1 保持冻结；V03B 继续 UNRESOLVED；FILE-CORE03 继续 LOCKED。本批后停止，不合并、不发布、不启动下一批。


## 提交身份

源码、测试、EE01 清单和原始证据提交：Commit 8aa5a5f95977f1894fda62bbd1e528377f61f413，Tree 43a4a5a8cc685f985d70fa9b6d014c07ae5d7d8a，父 Commit 284717a0d724bf0e2be1469887586e4675904b5d。该提交基于指定远端父 Tree 创建；本报告补充记录未完成的跨来源故障注入项。报告更新提交后的最终分支 Commit 和 Tree 以交付回执为准。
