# FINAL-BATCH05-INTEGRATED-REGRESSION-CLOSURE02
## 统一回归整改候选报告

日期：2026-12-02（Asia/Taipei）  
状态：**WIP / NOT ACCEPTED；等待 Antigravity 最终差异复审及总控精确 Pin 授权**

## 1. 结论

已按总控裁决移除 `d060eb2` 的共享连接 UDF/TEMP trigger 保护实现，并在统一 WIP 候选中落实 B2：短生命周期专用 `LocalStore` 连接、单工作流生命周期事件水位、事务内纯 SQL TEMP 保护、实际写入仍调用未修改的 V1 `WorkflowService`。同一候选还包括 DEF-REG-02 工作流选中态与编辑资格分离，以及 REALUSE14 关闭 Bridge 测试装配修正。

当前仅有代码审阅和静态检查证据。**没有对新候选运行 pytest、EE01 verify/run、compileall、QML 或 GUI 测试。**因此 B2、DEF-REG-02、测试装配修正均为“已实现、待复审及测试”，不标记 GREEN。原九范围 135 节点的旧结果是候选前证据，不能代表本候选结果；29 范围全量回归仍 NOT_RUN。

## 2. 工程身份

| 项目 | 身份 |
|---|---|
| 分支 | `v2-final-batch05` |
| 整改前最新文档 HEAD | `abbe246fd467a88c74519a7e99b5a80b7e21a6bf` |
| 整改前 Tree | `34c5f93f0bc68bec3c0a44738964b423bf618ea5` |
| 整改前 App Tree | `6ac6a63da72546b1a1c621bee477b80d62dabadc` |
| 产品施工候选 | `648b58debea188fe1b6951cf6a41eee19d38a386` |
| 候选 Tree | `4416ba24646dc00bbe995235d34b53823882d559` |
| 候选 Parent | `abbe246fd467a88c74519a7e99b5a80b7e21a6bf` |
| 候选 App Tree | `d8248d3304c7a2f02c1973409d6dcdd091591558` |
| 本地工作树 | tracked 文件干净；历史未跟踪 EE01/归档证据保留 |

`d060eb26f3d7c76c8721fd7a6cb725ae705b2888` 及其报告提交 `abbe246…` 保留在历史中。新候选是其子代，替换了产品实现；没有 reset/clean，也未覆盖历史证据。产品源码候选与本报告后续归档提交分开记录。

## 3. 统一候选实际改动

候选共改动 7 个文件：

- `v2/app/domain/workflow_center_lab.py`：B2 配置写入隔离、事件水位/事务事实、UNKNOWN 与资源保留处理；另拆分工作流选中、只读详情和编辑资格。
- `v2/app/workflow_center_bridge.py`：暴露分离后的选择、编辑能力与冲突状态。
- `v2/app/qml/pages/WorkflowCenterPage.qml`：保留已授权/启用对象选中和详情，按能力分别开放编辑、停用、运行及历史入口；草稿控件以编辑资格禁用。
- `v2/app/tests/test_function_closure02.py`：在既有节点内准备事务竞争、回滚、BUSY、V1 合法更新/删除及护栏清理反例。
- `v2/app/tests/test_function_closure03.py`：准备选中态与权限能力分离的既有节点断言。
- `v2/app/tests/test_gui_closure04.py`：准备经服务接口执行的跨连接 ABA 竞争反例。
- `v2/app/tests/test_product_realuse14.py`：保留关闭 Bridge 拒绝操作断言，并使用活跃隔离合成 Bridge 验证编辑。

候选差异为 7 文件、约 1,343 行新增、295 行删除（测试和测试夹具占较多）。原测试函数名与参数化身份核对未见改变；批准清单文件没有改动。详细哈希与每个范围的 source pin 影响见 `v2/verification/FINAL_BATCH05_INTEGRATED_REGRESSION_CLOSURE02/PIN_IMPACT.json`。

## 4. L3 影响分析：B2 数据库与业务合同

### 4.1 共享数据库连接使用方

正常产品装配由 `WorkspaceCoreBridge.tasks.store` 持有共享 `LocalStore`。相关使用方包括：

| 连接/服务使用方 | 对本次变更的影响 |
|---|---|
| `WorkflowCenterLabAdapter` 与 V1 `WorkflowService` | 原共享连接继续用于读取、启停、授权、运行、队列事实及预览；B2 只把 V2 配置更新/软删除写调用放到专用连接。 |
| `AutomationPersistentLab`、手动/定时自动化适配器 | 可读取和联动工作流、创建自动化来源运行；必须确认配置变更后原 V1 联动与来源授权不受 TEMP 护栏影响。 |
| `ScenarioInsightLabAdapter` / V1 `WorkflowService` | 读工作流与情境关联；事件回调可能发生同步调用，列入连接所有权和重入验证。 |
| `WorkflowCenterBridge` | 读取配置、审批、运行、事件历史；不应看到未提交或半提交配置。 |
| 工作空间、应用、文件、目录、任务历史适配器 | 多个适配器复用 `workspace_core.tasks.store`；不得在其共享连接安装 B2 临时护栏。 |
| SQLite 持久触发器 | 工作流运行、协调队列及审计派生事实由 V1/现有 DB trigger 维护；B2 不复制这些写逻辑。 |

以上复用关系来自源码装配和既有 L3 影响分析；本轮没有启动应用作运行时观测。

### 4.2 V1 合同与 B2 边界

V1 `WorkflowService.update_workflow()`、`delete_workflow()` 在同一连接的 `BEGIN IMMEDIATE` 事务内做技能/版本检查并写工作流行、版本或删除状态、配置事件、运行失效等事实；异常由 V1 事务回滚。`set_workflow_enabled()`、运行创建和自动化来源入口继续走各自 V1 检查，不受 B2 writer TEMP trigger 影响。V1 源码未改。

B2 的专用连接仍指向同一隔离数据库文件。适配器为一个经选中且版本化核验的 V2 update/delete 操作打开短生命周期 `LocalStore`，在该连接创建 TEMP marker 表与纯 SQL TEMP triggers，再创建 V1 `WorkflowService(writer_store)` 并调用 V1 的 update/delete。TEMP 表、trigger 仅属于该写连接，不安装在共享连接，不构成第二数据库或第二业务引擎。

授权快照记录选中时的完整工作流行签名、当前定义 JSON、版本历史数，以及该 workflow_id 的配置事件水位 `(count, max(event_id)`。准备保存与确认预览均对照最初选中基准，不能用 refresh 后的状态静默重置旧基准。最终写入事务中的 TEMP trigger 再比较目标行、定义/版本历史和该对象事件水位，并限制本次 V1 更新/删除可发生的字段变化。它只约束目标 workflow_id；无关工作流事件不应误拦。启用再停用仍产生该工作流生命周期事件/水位变化，即使最终字段回到原值，也应使旧编辑会话冲突。

V1 写事务期间的 TEMP AFTER trigger 写入临时 commit marker。事务结束后先关闭专用连接，再经独立 SQLite 连接读取工作流、版本、配置事件和相关事实；marker 与独立事实不一致、读取失败、写入结果不明或连接无法释放时保持 UNKNOWN/阻断，不重放操作。成功、拒绝、回滚及关闭异常都要求专用连接释放或显式保留待核验状态。

### 4.3 水位可靠性、风险与局限

- `workflow_config_events` schema 中 `event_id` 为 `INTEGER PRIMARY KEY`。V1 `_config_event_tx` 采用 INSERT，相关状态变化和事件由相同事务提交；当前 V1 `WorkflowService` 源码未发现更新或删除这些事件的服务路径。因此“追加事件水位”是**V1 服务写入合同**。
- 数据库本身没有禁止任意 SQL UPDATE/DELETE 的不可变约束；拥有原始数据库写权限的代码可改变事件表。故 `(count, max(event_id))` 不是防篡改审计签名，信任范围是遵循现有 V1 服务合同的应用写入者。需由 Antigravity 复核该保证是否足以作为旧会话保护依据。
- `LocalStore` 构造函数会在 `busy_timeout=3000` 下执行版本迁移/触发器确保流程；候选只在初始化完成后把专用连接 busy timeout 设为 0。故业务写事务不自动等待/重试 SQLITE_BUSY，但专用 store 初始化阶段仍可能受现有迁移锁等待影响。该路径未运行验证，审查时需核实隔离数据库已迁移状态、setup 错误分类和资源释放。
- 同一 adapter 的配置写锁非阻塞并限制所属线程；跨连接竞争依赖 SQLite 写事务序列化及事务内 trigger，而不是进程级全局锁。跨进程/跨 adapter 下的 BUSY、错误响应和 UNKNOWN 必须用批准测试验证。
- TEMP marker 随专用连接生命周期存在；进程崩溃会丢失临时 marker。应用不能据此自动重试；必须只读核验持久工作流、版本、事件和运行事实，无法唯一判定时保持 UNKNOWN。
- 没有进行事务或句柄实测。本报告确认的是方案已落实于代码候选，不是实现正确性或运行通过结论。

## 5. DEF-REG-02 与 REALUSE14 装配

适配器现在保留目标身份和最新对象详情，同时单独计算 `can_edit_selected` / `can_edit_draft` 与 edit conflict。已启用或已授权对象不再因编辑禁用而丢失选中状态；配置编辑和草稿 mutation 仍拒绝，页面可按既有授权展示允许的只读详情、停用/撤权、受控运行预览与历史入口。没有开放 workflow-manual-run，也没有增加执行授权。REALUSE14 测试候选保留关闭 Bridge 后写入应拒绝的断言，并在隔离合成数据上用另一活跃 Bridge 做编辑场景。

以上仅为源码/测试装配核对，QML 可见性和后端权限均未运行验证。三类能力（查看定位、编辑、执行授权）仍须分别验收。

## 6. 原回归失败责任账本

九范围旧候选在 135 个批准节点上曾报告 119 PASS、16 FAIL、2 ERROR、0 SKIP；这是 `b695cd…` 安全钉定候选前的运行证据。16 FAIL + 2 ERROR 是 18 个事件，涉及 17 个 pytest 节点；E01 与 F07 是同一节点的 teardown ERROR/FAIL，E02 是另一个 `[smoke]` 节点。当前候选没有运行，不能将旧结果抵销或重新归因。逐条状态见 `FAILURE_DISPOSITION.csv`。

| 组别 | 项目 | 当前候选处置状态 |
|---|---|---|
| 已确认产品回归 | F02、F03：共享连接 trigger 拦截 V1 合法 update/delete | B2 候选移除共享连接护栏并改用专用连接；待双向 GREEN |
| 工作流对象状态 | F09–F12：授权后选中态消失，导致详情/运行入口不可达 | DEF-REG-02 候选保留对象选中并分离编辑资格；待验证 |
| 测试装配 | F16：shutdown Bridge 被测试继续当作活跃服务 | 候选改为关闭实例拒绝 + 活跃合成实例执行编辑；待验证 |
| runner/claim/准入未知因果 | F01、F04、F05、F07、F08 | 没有新根因证据或产品修改；待获准原样复验 |
| 锁/临时路径异常 | F06、F13–F15 | FileNotFoundError 阶段已记录，精确 NTFS 路径/所有者和根因未证实；不改 runner/锁逻辑 |
| 清理异常 | E02、W01 | WinError 5/32 仍是独立待查清理/句柄现象；不清理历史目录、不强杀进程 |

历史原始日志不复制、不覆盖，引用见 `v2/verification/FINAL_BATCH05_REGRESSION_CLOSURE01/INPUT_EVIDENCE_SHA256.json` 与既有运行证据目录。完整逐项原始描述保留在原始 `FAILURE_RESPONSIBILITY_MATRIX.csv`；本候选逐项 disposition 单独保存在新证据目录。

## 7. 双向合同验证矩阵

候选内准备了在既有 approved 节点中运行的反例，不变更测试清单或节点身份。计划与状态见 `BIDIRECTIONAL_CONTRACT_MATRIX.csv`。覆盖方向如下：

**安全保护 A：**选中后变化、启用再停用 ABA、预览签发后变化、版本不变但授权改变、V1 实际事务开始前跨连接状态变化、更新/删除竞争、旧运行预览失效、事务回滚后草稿保留、未知结果不重试、手动运行许可仍拒绝。

**合法业务 B：**停用且未授权配置正常修改、V1 合法更新/软删除/启停授权、版本变化后旧运行预览失效、无关对象事件不误拦、同步观察者回调合法写入、已授权工作流身份仍可定位并提供合同允许的非编辑入口。

**事务/资源 C：**活动共享事务拒绝、准备/护栏安装失败、V1 写入异常回滚、SQLITE_BUSY 不重试、连接关闭异常保持 UNKNOWN 并可安全复核、多次操作无 TEMP 护栏残留、每条路径释放专用 LocalStore。

矩阵所有条目现阶段状态均为 **NOT_RUN / awaiting source review and exact pin approval**。代码中存在相应故障注入断言不等于它们已执行通过。

## 8. 精确 Pin 影响及锁状态

本轮改变 7 个 pinned source 文件；相应 EE01 pin 仍保持父基线值，**未更新**。直接/关联受影响的 6 个 approved scope 共 101 个节点：

| Approved scope | 节点数 | 本候选覆盖的变更 Pin |
|---|---:|---|
| `gui_closure04` | 21 | `WorkflowCenterPage.qml`、`test_gui_closure04.py` |
| `function_closure02` | 17 | domain、bridge、page、`test_function_closure02.py` |
| `function_closure03` | 20 | domain、bridge、page、`test_function_closure03.py` |
| `product_realuse12` | 11 | domain、bridge、page |
| `product_realuse13` | 23 | domain、bridge、page |
| `product_realuse14` | 9 | page、`test_product_realuse14.py` |
| **合计** | **101** | 6 scopes |

具体旧 Pin、候选文件 SHA-256、未改 catalog/runner/approved node 证明见 `PIN_IMPACT.json`。候选 tests 不可运行，须先 Antigravity 一次性审查最终差异，再由总控授权精确同步相关 Pin。

核验的不变量：

- `v2/tools/approved_nodes.json` 未改，SHA-256 `3e306f1ee43da05e596c4662dd1fef5c0404dcfd3cabd34602a95072ea9f8268`。
- `v2/tools/test_scopes.json` 未改，SHA-256 `4a7fa128a952a8db8ea2b2a57d7a2d04b66c21387851bfa3a5bed570e5c8c85b`。
- `v2/tools/test_runner.py` 未改；工作树 SHA-256 `f73cfce676e6e43894d41f543b0fea26c76206eead92932237bbfe29895c8a08`，canonical SHA `17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534`。
- `v2/app/main.py` SHA-256 `7c6fc102660cf234be34432bd055e080b0975c0afd2c427026f498b7bea14289`；安全插件 SHA-256 `433d47efef0cc615bd3883081acd063d6228f250e98859165ee5888684d6043d`，均未改。
- `src/super_brain/`、V1/main 未改；5 个 `static_only` 范围未运行。
- 11 个 `@v09` 外部源码 Pin 来源仍未验证，未变更、未运行。

## 9. 静态证据及未运行事项

当前候选已留存的静态检查：`git diff --check` PASS；修改过的 Python 源码/测试 AST parse PASS；对比父版确认既有测试函数名及参数化 decorator 身份未改变。证据与精确命令状态见 `STATIC_CHECKS.txt`。这些检查没有导入或执行业务服务，不能证明 SQLite 并发、事务、UI、权限或 Windows 文件锁合同。

未运行：pytest、任何 EE01 verify/run、compileall、QML、GUI、Windows 实机、五个 static_only。按总控门禁，新候选不得在 Antigravity 复审与精确 Pin 批准之前测试。

## 10. 一次性后续验收路径

1. Antigravity 对最终 7 文件源码/测试差异作一次集中复审，重点检查 B2 SQL 约束边界、事件水位、`LocalStore` 初始化迁移/忙锁、事务事实和连接释放，以及双向合同。
2. 总控按审查意见授权精确 Pin 同步；不得改变 `approved_nodes.json`、节点数、执行权限、static_only 或外部 Pin。
3. 先对适用批准范围执行 EE01 `verify` 再 `run`。按原令核心 4+1 关、9 范围 135 节点、全部 29 范围 380 节点的门禁推进；同一源码身份上已核验且合法的证据可按总控裁定复用。遇到真实 FAIL/ERROR 停止晋级并保留原始证据。
4. 全部 29 个批准范围满足合同后，再交 Grok Bot 进行 Windows 原生集中复验。当前没有进入该阶段。

## 11. 保留状态、风险与回退

N-05 PARTIAL；D-UAT02-02 OPEN；FILE-CORE03 LOCKED；V03B UNRESOLVED；REM-005 MITIGATED；OBS-SEC1-01 与 DEF-SEC2-01 为 P3；11 个 `@v09` 外部 Pin 来源未验证；五个 `static_only` 锁定；未启用 `workflow-manual-run`。FIX02、Batch04、Batch05 未关闭。本轮不推送、不合并、不发布、不启动 Batch06。

产品候选回退参考为 Parent `abbe246fd467a88c74519a7e99b5a80b7e21a6bf`。该回退仅指产品树选择，不要求执行 reset/clean；所有 WIP 和历史证据均保留。最终文档提交及证据哈希在本报告文件外的本地 Git 回执中记录。
