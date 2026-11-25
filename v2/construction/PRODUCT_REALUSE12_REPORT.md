# PRODUCT-REALUSE12｜工作流与跨模块联动报告

## 交付判定

**总体：PARTIAL。** 工作流中心已接入 V1 真实工作流服务和 REALUSE04 持久会话；隔离环境中完成了工作流保存、独立人工授权、V1 审批、工作空间启动及 SQLite 独立回读。个人技能模板也能生成默认停用、未授权的 V1 工作流配置，并在工作流中心再次授权后运行。

自动化规则到工作流的派发仍被 V2 的 `manual` 来源门禁拒绝；本批不绕开门禁。未接入的工作流步骤、未完成的可见 Windows GUI 和长期性能观察均保留为缺口。

| 项目 | 状态 | 说明 |
| --- | --- | --- |
| 基线身份 | PASS | 远端分支 `v2-product-realuse12` 开工时指向指定父 Commit `fadbac2352b775389bf4f4795d04ea9c3a751e5f`；父 Tree 为 `a64f56106bb2358840b066f80ba312a92aa51b27`。 |
| V1 服务复用 | PASS | V2 使用 V1 `WorkflowService`、`WorkflowRunner`、`LocalStore`、`WorkspaceService`、`TaskService`、`PermissionService` 与已有工作空间执行链。未修改 V1 `src/`。 |
| 工作流配置、编辑和回读 | PASS | 创建、编辑、排序、搜索、分类、复制为未保存草稿、软删除及禁用默认状态；列表来自同一隔离 LocalStore。保存和删除继续使用 V1 版本与写入合同。 |
| 工作空间检查、审批及启动 | PASS（隔离固定目标） | V1 工作流依序进入等待审批；明确通过后，经 REALUSE04 工作空间执行服务启动固定无害测试目标。独立 SQLite 证明工作流步骤、审批事件、子任务、工作空间运行和进程事实。 |
| 个人技能模板联动 | PASS（固定模板） | 技能模板先只生成 `enabled=False`、`authorized_version=NULL` 的配置；之后在工作流中心单独授权并确认手动运行。无隐式执行。 |
| 自动化规则联动 | BLOCKED | V1 `start_from_automation()` 能创建 `source_kind=automation` 的运行，但 V2 `ApprovedWorkflowRunner` 仅领取 `manual` 来源，其他来源会被拒绝；V2 自动化适配器仍拒绝 `start_workflow`。维持安全门禁，没有创建不可消费的运行。 |
| Windows 可见 GUI | NOT_RUN | 本批只有 Qt offscreen 程序性交互；没有真实 Windows 窗口、鼠标键盘、DPI 或截图验收。 |
| 原生 Git 操作 | BLOCKED | 当前源码导出目录没有 `.git` 元数据，无法执行原生 `git status`、`git diff --check`、fetch 或 push。远端提交通过 GitHub Git Data API 创建并按预期父 SHA 更新分支引用；这不是原生 Git push。 |

## 实际功能与数据链

- **持久化与编辑：** 工作流配置存于 REALUSE04 持久化会话使用的 V1 `LocalStore`。工作流中心读取 V1 `list_workflows()` 事实；复制操作先形成草稿，只有用户通过现有确认后才调用 V1 保存。新增本地搜索和按步骤类别筛选；已有创建、编辑、版本冲突、软删除和历史查看合同保留。
- **可运行步骤：** 继承 `device_status`、`diagnostic_summary`、`execution_summary`。本批另接入固定工作空间流程步骤 `workspace_check`、`approval`、`workspace_launch`。其他 V1 步骤不因其存在而自动开放。
- **授权与审批：** 配置保存、工作流启用、运行确认和工作空间审批分别处理。工作空间步骤在审批前生成并绑定 V1 启动计划；审批拒绝时调用 V1 取消并独立回读子计划，不把计划请求或取消请求直接描述为成功。
- **执行：** V2 `ApprovedWorkflowRunner` 在显式跨模块模式下再次检查完整步骤快照，再委托到已有工作空间执行适配器；固定目标经 V1 授权、计划、任务和启动器链执行。未批准的启动器默认拒绝。
- **技能：** P12 专项验证了持久会话中的 `PersonalSkillLabAdapter` 和工作流中心共享 V1 LocalStore：`device_info` 技能模板生成的工作流先保持停用、未授权、无运行记录；随后独立授权并手动确认后，V1 运行器完成两项只读步骤。REALUSE08 既有跨会话技能回归也通过。
- **自动化：** 专项验证了 V2 `start_workflow` 仍被拒绝且没有创建 `workflow_runs`。当前没有自动化触发工作流的运行路径；这项联动等待单独建立可核验的跨来源授权、审批和恢复合同。

## 隔离执行事实

使用临时 SQLite、固定合成工作空间及仓库内哈希固定的无害测试程序，没有启动用户安装的应用。

最终 P12 专项中，独立 `LocalStore` / V1 `WorkflowService` 回读得到：

- 唯一工作流运行 `source_kind=manual`、版本 1、状态 `completed`；五个步骤依次为设备摘要、诊断摘要、工作空间检查、人工审批和工作空间启动，全部完成；存在 `approval_approved` 事件。
- 单条工作空间运行和子任务均为 `completed`，启动请求已提交；SQLite 中 `process_confirmed_running=1`。独立进程核验确认 PID 有效，映像路径与已登记的合成目标一致。
- 固定测试进程随后自然退出；测试等待该退出后才清理隔离资源，没有强制终止目标。
- `workflow_runs` 总数为 1，`source_kind=automation` 数为 0；自动化适配测试确认不产生工作流运行。

另一条快速退出目标测试得到真实的**部分失败**：V1 记录请求已提交、进程创建事实及退出码，但确认时目标已退出，工作空间运行是 `partial_failure`、启动步骤是 `failed`。界面和数据库没有把“创建过进程”误报为“当前仍在运行”或整体成功。

审批拒绝测试确认对应的子计划进入 V1 取消记录；审批通过与拒绝都经隔离 SQLite 回读。只读历史和详情查看没有触发新运行。

## EE01 清单与回归

- 父清单的 **1,309 个批准节点**逐数组、逐顺序对照完全一致；本批只增加 `product_realuse12` 的 11 个精确节点，总计 **1,320**。
- 五个静态范围继续为 `static_only`，没有执行：`v2_full`、`knowledge`、`app_security`、`v1_safe`、`v09_safe`。
- 旧范围的节点数组、文件范围、执行权限和其他非来源合同未变。因共享 V2 文件有改动，相关旧范围的来源哈希已同步为当前源码哈希；未开放新执行范围。
- EE01 精确清单对照记录：`v2/tools/evidence/product-realuse12-manifest-audit.json`。

| 范围 | 结果 | 运行证据 |
| --- | --- | --- |
| `product_realuse12` | **11/11 PASS**，0 fail / error / skip，20.313 秒 | `ee01-20261125T062407000549Z` verify；`ee01-20261125T062408769004Z` run |
| `function_closure02` | **17/17 PASS** | `ee01-20261125T060643332561Z` |
| `function_closure03` | **20/20 PASS** | `ee01-20261125T060652866112Z` |
| `function_closure04` | **18/18 PASS** | `ee01-20261125T060704396702Z` |
| `function_closure05` | **15/15 PASS** | `ee01-20261125T060711793034Z` |
| `product_realuse02` | **8/8 PASS** | `ee01-20261125T060722440304Z` |
| `product_realuse04` | **9/9 PASS** | `ee01-20261125T060808716306Z` |
| `product_realuse08` | **9/9 PASS** | `ee01-20261125T060901234152Z` |
| `product_realuse11` | **17/17 PASS** | `ee01-20261125T060942539011Z` |
| `efficiency_smoke` | **15/15 PASS**，0 fail / error / skip，0.954 秒 | `ee01-20261125T062441667696Z` verify；`ee01-20261125T062442994655Z` run |

上述关联回归共 128 项通过；P12 另 11 项通过。测试环境为已核验隔离 Python 3.12.4、pytest 7.4.4、PySide6 6.8.3，Qt offscreen。为避开 Windows 深层临时路径限制，测试临时目录被限定在仓库证据目录下。原始日志和 JSON 摘要与本报告一同提交。

**保留的 RED 证据：** `ee01-20261125T045919318080Z` 是初次测试导入路径错误；`ee01-20261125T055735463954Z` 暴露测试对 SQLite 整数字段的布尔断言假设；`ee01-20261125T060030322472Z` 暴露测试错误读取了 V1 结果中不存在的字段，并在目标仍运行时尝试清理；`ee01-20261125T062302918345Z` 证明未保存复制草稿会正确阻止适配器关闭。后续分别改正测试导入/断言、改为独立 OS 进程事实核验并等待目标自然退出、以及在 QML 回归中明确取消草稿；最终 P12 专项全绿。没有通过放宽业务安全断言来消除这些失败。

## MMLR 与性能

- **Model：PASS（本批已覆盖纵切片）**——V1 配置、运行、审批和任务事实为权威来源；确认绑定工作流版本和目标；自动化来源被明确拒绝。
- **Material：PARTIAL**——延续现有微光工作流中心，仅增加搜索、类别筛选和复制草稿入口；没有进行全站视觉重构。
- **Lighting：PASS（程序合同）**——配置、授权、审批、部分失败、拒绝及未知状态在适配层保持不同状态；offscreen QML 测试验证复制入口生成草稿且不写数据库。
- **Rendering：NOT_RUN**——真实 Windows GUI、显示器、DPI 和用户可见性未验收。
- **性能：PARTIAL**——P12 11 节点全套耗时 20.313 秒，含临时隔离初始化、V1 启动和自然退出等待；这不是单步骤延迟或生产性能测量。CPU/内存、审批等待长期占用、多规则并发和长时间运行未测。
- `python -m compileall -q v2/app`：PASS。原生 `git diff --check` 与 Git 工作树状态因缺少 `.git`：BLOCKED；另有编译与清单完整性 JSON 证据。

## 遗留缺口

1. 自动化到工作流联动：BLOCKED，需另行确立并验证 V2 对 automation 来源的授权、审批、执行和 UNKNOWN 恢复路径。
2. 本地信息整理、文件搜索及更多 V1 工作流步骤：本批未接通，不能由已有服务类型推断可执行。
3. V1 工作空间启动失败、目标退出及部分成功已经按逐项真实结果显示；并行目标、自动补偿和外部副作用回滚不属于本批，也未实现。
4. 真实 Windows 可见 GUI：NOT_RUN；QML 证据仅为 offscreen。
5. 大规模工作流、并发协调、CPU/内存、长时运行及审批等待性能：NOT_RUN。
6. 跨进程持久化继续使用 REALUSE04 `LocalStore`；本批的跨会话技能配置行为由 REALUSE08 回归覆盖，P12 没有重新做独立进程重启测试。

## 文件与提交身份

主要改动限于 V2 启动接线、工作流适配器/Bridge、工作空间固定启动器接线、现有工作流 QML、11 节点 P12 测试及 EE01 清单。V1 `src/` 与 V1 原有测试没有修改；V1 服务源码哈希仍由 EE01 范围核对。

- `approved_nodes.json` SHA-256：`11dac1d5893a18020223eafd25be34570bebf498067d76911572804868f235f0`
- `test_scopes.json` SHA-256：`182efe1169b8655c8d8dc60914db0aef01e77a2a8d960c907c950d0e4a40ceb4`
- `test_runner.py` 原文件 SHA-256：`40bd2086c96a0c3b07a46a55795d25053825e61229e92fa487e32b93344b2728`；EE01 锚点规范化 SHA-256 仍为 `d050f5e240f2cbe5fdf10bbddc9f2d79a2c21ec3b2b62c33487b39c9a1449c8a`

实施代码与证据提交：Commit `21e67279e482ff506770dbbdae62e0de78856cdd`，Tree `5969fc9d55d44c8e4594db5087c4dea0358234cb`；其父 Commit / Tree 为 `fadbac2352b775389bf4f4795d04ea9c3a751e5f` / `a64f56106bb2358840b066f80ba312a92aa51b27`。本报告作为后续提交记录；最终报告提交身份见交付回执。当前工作目录没有 `.git`，故通过 GitHub API 创建对象并以预期父 SHA 更新分支；原生 Git fetch/push 与工作树状态检查为 BLOCKED。

V03B 继续 **UNRESOLVED**；FILE-CORE03 继续 **LOCKED**。本批后停止，不合并、不发布、不自动开始下一批。
