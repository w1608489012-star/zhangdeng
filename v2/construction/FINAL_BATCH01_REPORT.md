# FINAL-BATCH01 施工报告

## 交付身份

- 分支：`v2-final-batch01`
- 父提交：`8b64d414bd8bf9e124df98cc44cd75b553e0ad2b`
- 父 Tree：`2f6548b47055e3d5585b16cf6e8743df72738368`
- 产品施工提交：`003136908c278dae2bf873d30935d00578296b34`
- 产品施工 Tree：`9ba05313da7aa571f8fc26e277cae44f9159fa23`
- 本次集中收尾起始锚点：`6a098848371ccfad4ad467b821bd5c39d6a0b53e`
- 已验收产品源码锚点：`ec559e8a7366e84de56606fe5c5b742ae4405585`
- 工作目录：本机独立施工仓（路径不随报告公开）
- 运行证据归档：本机私有证据目录（路径不随报告公开）

本批使用原生 Git 工作树。产品施工提交是主体成果锚点；本次集中收尾从 `6a098848371ccfad4ad467b821bd5c39d6a0b53e` 继续，增补统一技能调用/审计底座、相关定向测试、EE01 来源哈希及本报告。最终提交、Tree、Parent 和可恢复 Bundle 身份以本地交付回执为准。未推送 GitHub、未合并、未发布。V1/main 未修改。

## 总体结论

本批程序性施工完成，尚不构成正式日常使用或 Windows 可见验收通过。服务装配、生命周期、隔离迁移、剪贴板交互和数据权限路径已实现并通过选定的 EE01 程序测试。本次集中收尾补齐了统一技能路由与真实任务审计读取底座，并补充了退出重开、UNKNOWN 保留和导航守卫测试；统一技能通用执行器、独立进程启动竞争测试、真实用户数据迁移、真实剪贴板、实际桌面交互和完整历史范围回归仍未完成。

## 六项责任

| 责任 | 状态 | 结果与边界 |
|---|---|---|
| A 正常产品启动与统一服务装配 | PASS（程序性） | 普通启动选择独立的 V2 持久化配置目录；实验模式仍分离。主业务服务共用既有 V1 `LocalStore`/`TaskService`，私人知识库保持独立数据库。产品模式不自动启动应用、任务、工作流、定时规则或设备采样。没有使用真实用户配置启动应用。 |
| B 生命周期与资源管理 | PARTIAL（已验证主要程序路径） | 新增统一关闭协调器，按序执行关闭门禁与资源释放；失败时保持关闭阻断并保留未完成清理。导航守卫支持去重、注销和一次性预检；快捷命令路径测试为每次导航仅触发一次守卫。持久化会话在同一进程内重复打开被锁阻止，关闭后可重开；合成待办与 UNKNOWN 任务跨会话保留且未自动重放。底层使用 Windows 文件区间锁，但本批未启动第二个独立产品进程实测竞争；可见 GUI、长时间运行及全模块关闭压力验收未执行。 |
| C 正式数据迁移 | PASS（合成隔离迁移） | 提供显式离线迁移工具，按资产清单验证来源，创建备份及隔离暂存副本，校验 SQLite 完整性与数据摘要，迁移 V1 本地结构后记录版本账本，再以新目标原子落位。存在目标时拒绝覆盖；失败保留回滚副本并不修改源数据。只使用合成数据测试；真实用户数据迁移和迁移向导未执行/未建设。 |
| D 统一技能注册体系 | PARTIAL（统一调用/审计底座已接入） | `SkillCatalogBridge` 连接真实 V1 `SkillRegistry`、`TaskService` 与受守卫的 `ShellBridge`；入口核对技能启用状态、声明范围和权限服务可用性，再路由到现有业务模块。目标级授权仍由各业务服务在具体操作时经 V1 `PermissionService` 重核，实际任务与审计仍由 V1 服务写入，不在路由时伪造任务或成功。增加了有界、脱敏的 V1 任务/事件/权限审计只读视图与真实 file.search 事实测试。尚无共用的直接执行器；统一任务历史的完整 GUI 展示留待 Batch 02。FILE-CORE03 的重命名入口保持拒绝。 |
| E 剪贴板能力整合 | PASS（合成程序路径） | 使用 V1 剪贴板任务服务和 11 种既有转换定义，提供用户显式读取、预览、转换/复制、确认清空及快照一致性检查。操作在单个按需工作线程中执行，剪贴板正文不写普通日志；未自动监听。只用合成剪贴板替身，未读取或修改真实剪贴板。 |
| F 权限撤销与私人缓存 | PASS（集成及既有专项证据） | 产品会话复用持久目录权限注册和文件搜索能力，私人知识库维持独立数据库及正文授权边界。撤权会阻止后续访问并使旧结果失效；撤权与缓存清理状态分开，清理仍需独立范围确认，不删除来源文件。对应 REALUSE07 专项回归通过；未接触真实目录或私人资料。 |

### 迁移内容与回滚

迁移命令要求用户明确指定来源目录，并要求一次性确认短语；不是普通启动时自动扫描或导入。仅接受实现中列出的本地资产，拒绝重解析点/路径逃逸、超限或格式不符的文件，并保持源资产只读。支持主业务 SQLite、独立私人资料库、主题/密度偏好和技能模板等资产；不能映射的配置保留在备份供后续人工处理，不伪造迁移成功。迁移失败时不发布目标配置；恢复依赖迁移前备份与同目录暂存副本。所有这些均由合成源数据验证。

## 主要改动

- 新增 `v2/app/session_lifecycle.py`：统一退出门禁与按序资源关闭。
- 新增 `v2/app/domain/data_migration.py`、`v2/tools/migrate_profile.py`：离线、版本化、可核验的隔离迁移流程。
- 修改 `v2/app/main.py`：正常产品配置目录与共享服务装配，保留实验入口。
- 修改 `v2/app/deferred_device_shutdown.py`、`v2/app/shell_bridge.py`、`v2/app/command_nav_bridge.py`、`v2/app/workspace_core_bridge.py`：关闭协调和导航守卫生命周期。
- 修改 `v2/app/clipboard_read_bridge.py`、`v2/app/qml/pages/ClipboardPage.qml`、`v2/app/qml/App.qml`：按需剪贴板操作与界面交互。
- 修改 `v2/app/skill_catalog_bridge.py`、`v2/app/qml/pages/SkillsCatalogPage.qml`、`v2/app/qml/pages/SettingsPage.qml`：技能目录能力状态和设置接线。
- 修改 `v2/app/domain/persistent_app_workspace.py`：持久会话相关工作空间接线。
- 新增 `v2/app/tests/test_final_batch01.py`，并更新两个受影响测试文件的接口/源码身份断言。
- 更新 EE01 清单与入口：`v2/tools/approved_nodes.json`、`v2/tools/test_scopes.json`、`v2/tools/test_runner.py`。

未修改 `src/`、V1 业务源码、V1 原有测试或 `main` 分支。

## EE01 测试清单与执行

父清单包含 1,334 个节点。本批对原清单每个旧范围的节点数组及顺序做了程序化逐项比较：全部 1,334 项保持不变；仅增加 `final_batch01` 的 11 个精确节点。最终清单共 1,345 项、29 个已批准执行范围（343 个节点）和5个 `static_only` 范围。原28个执行范围合同未改变；五个静态范围（`v2_full`、`knowledge`、`app_security`、`v1_safe`、`v09_safe`）保持锁定。新增范围只有 `final_batch01`，未开放任意 pytest 参数。批准清单 SHA-256：`4008be0b635e9a82cab73740163242c3fb46e141731ab24052c40942837ed6a1`；当前范围清单 SHA-256：`6a391f01551e36abf7cdc3f8d19fdc2cd6e7f0b16ccf186e0cee316989a2ceec`；运行器中的范围清单锚点与文件哈希相符。

环境：隔离 Python 3.12.4、pytest 7.4.4、PySide6 6.8.3。所有执行均通过 EE01 命名入口；Qt 使用 offscreen。没有执行五个静态范围，也没有运行完整 29 范围回归。

| 命名范围 | 结果 | Run ID |
|---|---:|---|
| `final_batch01` | 11 PASS，0 FAIL/ERROR/SKIP | `20261127T122124161133Z` |
| `gui_closure01` | 12 PASS | `20261127T121355799435Z` |
| `product_realuse04` | 9 PASS | `20261127T121110136874Z` |
| `product_realuse07` | 14 PASS | `20261127T121140325944Z` |
| `product_realuse08` | 9 PASS | `20261127T121913621773Z` |
| `product_realuse09` | 9 PASS | `20261127T121955666840Z` |
| `product_realuse10` | 10 PASS | `20261127T121402724117Z` |
| `product_realuse11` | 17 PASS | `20261127T121157116601Z` |
| `efficiency_smoke` | 15 PASS | `20261127T121204945747Z` |

所列运行合计 106 PASS、0 最终 FAIL/ERROR/SKIP；各范围的清单核验也通过。另有 `compileall` 与 `git diff --check` 通过。以上是选定范围结果，不代表完整历史回归或 GUI 实测通过。

### 保留的 RED 与修复

- `final_batch01` 初次执行出现 9 PASS/1 FAIL。合成迁移用例暴露 Windows 暂存目录路径过长，备份目标长度达到 263 字符并触发路径错误。将工具自有暂存目录前缀从 `.profile-stage-` 缩短为 `.p-` 后，完整 11 节点通过；没有减弱路径断言。
- `gui_closure01` 初次 11 PASS/1 FAIL，原因是 `App.qml` 源码身份 pin 落后于本批实际改动；更新为新文件精确哈希后，12 节点通过，其他来源断言保留。
- `product_realuse10` 初次 9 PASS/1 FAIL，原因是旧测试替身没有实现当前导航 API `navigate_prepared`；更新替身并增加一次预备导航调用断言后，10 节点通过。

## 集中收尾补充（2026-11-27）

本次增量文件：`v2/app/main.py`、`v2/app/skill_catalog_bridge.py`、`v2/app/qml/pages/SkillsCatalogPage.qml`、`v2/app/tests/test_final_batch01.py`、`v2/tools/tests/test_test_runner.py`、`v2/tools/test_runner.py`、`v2/tools/test_scopes.json` 及本报告。没有改动 V1 源码或 `approved_nodes.json`；旧批准节点身份未变。

### 统一技能路由与真实审计底座

- `SkillsCatalogPage.qml` 的技能入口统一调用 `SkillCatalogBridge.invokeSkill()`。Bridge 从 V1 注册表核对启用状态、已审查的技能路由及权限服务连接，再经受守卫的 `ShellBridge.navigate()` 进入对应现有模块；离页守卫拒绝时不发生导航或业务写入。
- 该入口是受控路由和状态检查入口，不代替各业务服务执行。用户在目标模块明确操作后，由原有 V1 服务核对具体资源权限并创建真实任务/权限审计。重命名明确保持锁定，其他未登记路由拒绝调用。
- `taskHistory()` 从 V1 SQLite 有界读取任务、事件及权限审计，只返回固定字段；不返回路径、任务结果正文或文件内容。专项测试确认：无目录搜索授权时 PermissionService 拒绝且没有任务；有授权时由 V1 file.search 服务产生真实任务、完成事件及权限审计，随后可从统一只读视图读回；历史结果中不含合成文件正文或目标路径。
- `invokeSkill()` 打开功能页本身不生成任务，避免将导航伪装成执行。统一任务历史可视化仍未实现。

### 单实例、重开、UNKNOWN 与导航

- 持久数据由 `PersistentDataLease` 对 Windows 持久配置目录持有操作系统文件区间锁；本批定向测试验证同一进程重复装配第二个产品 Bridge 被锁拒绝，首个会话关闭后可重新打开。由于未启动第二个隔离产品进程，跨进程竞争验收为 `NOT_RUN`；当前结论不冒称完整单实例实机通过。
- 定向测试在隔离 SQLite 中写入合成 `pending` 任务和 V1 `app.launch` 的 `unknown_needs_review` 事实，关闭并重建服务后均原样回读；没有调用启动器、没有新增 workflow/workspace run，也没有自动重试。
- 情境草稿脏状态由 ShellBridge 的统一导航守卫检查。定向测试核验：dirty 时阻止跳页并发送一次 `navigationBlocked(current, target)`；保存成功或显式放弃状态清除后允许继续，关闭门禁在 dirty 状态阻断。快捷命令选择工作空间及返回来源页时均只调用一次守卫。QML 保存/放弃信号接线做了源码断言；未进行真实窗口输入或可见 GUI 验收。

### 本次补充测试证据

下列执行继续通过 EE01 命名入口，Python 3.12.4 / pytest 7.4.4 / PySide6 6.8.3、Qt offscreen。`verify` 只收集并核对清单，不计作测试执行。

| 范围 | 最终相关执行 | 证据 Run ID | 状态 |
|---|---:|---|---|
| `final_batch01` | 11 PASS，0 FAIL/ERROR/SKIP | `20261127T131426801866Z` | PASS |
| `skill_core01` | 19 PASS，1项既有 Windows symlink SKIP | `20261127T130910008984Z` | PASS（保留既有 SKIP） |
| `skill_core02` | 21 PASS | `20261127T130924230965Z` | PASS |
| `gui_closure04` | 13 PASS | `20261127T130936444320Z` | PASS |
| `efficiency_smoke` | 最新重跑15 PASS | `20261127T131722963584Z` | PASS |

最后一次定向代码修改后，重新执行 `verify`：`final_batch01` 11节点、`skill_core01` 20节点、`skill_core02` 21节点、`gui_closure04` 13节点、`efficiency_smoke` 15节点均为 `VERIFIED`。相关原始运行日志、收集日志和 JSON 摘要均保存在本机独立证据归档；最终归档文件名、哈希索引在交付回执中列明。

本次治理测试曾发现旧断言仍将批准范围计数固定为28/33，但清单实际为29/34（新增的 `final_batch01` 已在父基线注册）。修正的是测试中对真实清单的范围计数，未更改旧节点、节点身份、五个 `static_only` 状态或任何执行许可。失败 Run ID：`20261127T130421245990Z`、`20261127T130802724677Z`；原始 RED 日志保留在证据归档。修正后 Core01/Core02 及 `efficiency_smoke` 均通过。

此前失败和成功的原始日志、收集日志、JSON 摘要及测量记录归档于本机私有证据目录，不混入源码提交；该既有归档有127个文件，包括经哈希核对的125个运行证据文件、性能测量记录及索引。本次收尾另存 `closeout-followup` 子目录，94个新生成的 EE01 日志/摘要均逐个比对 SHA-256，另有 `SHA256SUMS.json` 索引；校验后仅从工作树移走了这些精确匹配本轮 Run ID 的文件，归档副本保留。REALUSE09 的测试曾改写仓库内追踪的性能测量 JSON；该文件已恢复到父基线内容，新的测量证据另存归档。

## 未完成与限制

- Windows 可见窗口、真实鼠标/键盘、DPI、实际系统退出与恢复验收：`NOT_RUN`。本批只进行了 offscreen 程序交互。
- 对正式 V1 用户数据的实际迁移：`NOT_RUN`；未经授权不读取真实数据。
- 真实系统剪贴板读取、写入和清空：`NOT_RUN`；自动测试使用替身。
- 完整 29 个批准范围回归：`NOT_RUN`；本次只执行表中风险相关范围与集中收尾定向测试。
- 九类技能的统一直接执行引擎：`NOT_RUN` / 未建设；现有统一入口只完成注册状态检查、安全路由、目标级 V1 授权交接与有界审计事实读取。
- 独立第二产品进程竞争同一持久配置目录：`NOT_RUN`；仅验证同进程重复装配阻断、关闭后重开以及操作系统文件锁实现。
- 五个静态范围保持锁定；既有两个符号链接 `SKIP` 与 `v09_safe` 外部来源未验证责任维持原记录，未被本批销账。
- FILE-CORE03 继续 `LOCKED`；V03B 继续 `UNRESOLVED`；REM-005 继续 `MITIGATED`。
- 43 个稳定 UI ID 未删除或重命名；本批没有进行全站 UI 改造。

## 回退锚点

产品源码回退锚点为已验收源码提交 `ec559e8a7366e84de56606fe5c5b742ae4405585`。产品施工提交 `003136908c278dae2bf873d30935d00578296b34`（Tree `9ba05313da7aa571f8fc26e277cae44f9159fa23`）的直接父提交为归档 HEAD `8b64d414bd8bf9e124df98cc44cd75b553e0ad2b`；本次集中收尾保留 `6a098848371ccfad4ad467b821bd5c39d6a0b53e` 为回退锚点，新增内容仅在独立 Batch 01 分支。恢复时不得覆盖或改写 Batch 00 历史。最终提交/Tree 与 Bundle 校验信息在交付回执记录。


## FINAL-BATCH01-FIX01 集中修复收尾（2026-11-28）

修复起点为本地分支 `v2-final-batch01` 的 `eaaf5ae5eb81ce77bfdfece1ea0fddda90d8d7c6`（Tree `bc9ceb8fa22dc9639b271da40835261cafbad219`，Parent `900d0a1099b3faee896ef26f06c85476275bfc68`）。该提交在本机精确检出。未推送、未合并、未发布；未使用 Computer Use；V1 `src/` 与原有 V1 测试未修改。

### 七项责任处理

| 问题 | 结果 | 修复和证据 |
|---|---|---|
| BLOCK-01 正常启动导入顺序 | PASS（启动引导） | `main.py` 在 Bridge 导入前将仓库 `src/` 加入模块搜索路径。`final_batch01` 通过真实 Python 子进程直接执行 `v2/app/main.py`，移除 `PYTHONPATH` 后仍能完成产品启动引导模块导入。完整可见窗口启动未在本轮执行，记为 NOT_RUN。 |
| BLOCK-02 关闭保护 | PASS（程序合同） | `App.qml` 以安全的 `typeof` 检查处理旧实验模式中可能不存在的 `clipboardReader` / `skillCatalog` 对象；统一生命周期协调器注册 `skill_catalog.prepareClose`。UNKNOWN、活动任务及其他现有关闭门禁仍保留。FINAL-BATCH01、WORKFLOW-03/04 与 GUI-01 offscreen 回归通过。 |
| BLOCK-03 SettingsPreferences 导入合同 | PASS | 在 `main.py` 保留 `PreferenceStore` 与 `SettingsPreferenceService` 的独立导入形式；没有删除或放宽调用断言。最终全量的 `final_batch01`（11/11）及 `product_realuse10`（10/10）通过。 |
| BLOCK-04 迁移 CLI 模块路径 | PASS（合成隔离数据） | 独立 CLI 现在加入 `v2/app` 与冻结 V1 `src/` 两个导入根。测试以真实 Windows 子进程和固定 CLI 脚本运行确认流程，在临时 `LOCALAPPDATA` 与合成 V1 SQLite 上迁移。独立回读核验备份、目标完整性及源数据未改变；不访问真实用户资料。ConPTY 仅承载该隔离 CLI 的标准输入输出，不执行 Shell 命令。 |
| BLOCK-05 剪贴板权限与审计 | PASS（替身测试） | `readText`、`copyPreview`、`clearClipboard` 的直接业务入口均创建真实 V1 任务并消费 `PermissionService` 一次性本地授权；技能停用或权限缺失时拒绝。拒绝、成功及结果状态由 V1 TaskService/SQLite 事实回读。审计只记录操作类型和安全类别，不含正文；清空继续绑定读取快照、短期单次确认令牌和界面二次确认。使用合成剪贴板，不读写真实系统剪贴板。 |
| P2-01 目录身份选择 | PASS | 测试依 `registry_key == first_key` 选择准确目录，不再依赖随机返回顺序。`product_realuse06` 全量范围通过，保留既有 Windows symlink 能力 SKIP。 |
| P2-02 关闭责任一致性 | PASS | `skillCatalog.prepareClose` 纳入现有 `SessionLifecycleCoordinator` 并由 `App.qml` 在兼容性检查后调用；测试核对 UNKNOWN / 未解决保护、检查失败保留资源以及允许关闭的既有路径，没有扩大生命周期架构。 |

测试没有把直接导航描述成技能执行，没有把剪贴板读取/复制/清空的请求当作成功回执。未授权拒绝路径确认系统替身没有读/写副作用；允许路径确认独立任务与权限审计回读。剪贴板正文未出现在任务事件和权限审计断言结果中。

### 最终安全清单与源码身份

`approved_nodes.json` 与修复父提交逐字节相同；原 1,345 项清单库存、343 个可执行节点身份、29 个批准执行范围及五个 `static_only` 范围均保留。没有增删批准节点，也没有开放 `v2_full`、`knowledge`、`app_security`、`v1_safe` 或 `v09_safe`。测试范围文件仅同步本批实际修改源码的精确 SHA-256，并与安全插件及 EE01 Runner 的摘要链相互匹配；格式恢复为基线 CRLF，避免将整份清单/安全插件表现成无关换行重写。追踪的 REALUSE09 性能 JSON 和 REALUSE01 进程事实 JSON 在测试执行后均恢复为父提交内容；本次环境测量副本留在本地证据归档。

### 最终回归

此前一次最终候选全范围诊断在默认临时路径下出现工作流锁路径 `FileNotFoundError` 与清理 `WinError 32`，且 GUI-01 暴露了一个落后的 `App.qml` SHA 固定值。根因是受限桌面把过长临时路径映射到不存在的父目录；同一工作流代码和节点在施工令允许的进程级私有短 TEMP/TMP 下重新运行通过。GUI-01 修正的是测试源码身份固定值，原有行为断言未改变。原始 RED 日志继续保留，不被本次结果覆盖。

最终候选使用 本机受控短路径目录作为仅对该回归进程生效的 TEMP/TMP，通过 EE01 命名入口依次运行全部29个批准范围；五个静态范围未执行。结果为 **341 PASS、0 FAIL、0 ERROR、2 SKIP**（343 个执行结果）。两个 SKIP 仅为既有 Windows 符号链接能力限制，分别位于 `product_realuse06` 与 `skill_core01`，未新增跳过。三个先前失败工作流范围独立复验分别为 `function_closure03` 20/20、`function_closure04` 18/18、`function_closure05` 15/15；最终一轮分别为 `20261128T011834588459Z`、`20261128T011844234761Z`、`20261128T011849956315Z`。最终 GUI-01 为12/12（`20261128T011857771927Z`），REALUSE06 为7 PASS / 1既有SKIP（`20261128T012610942946Z`），REALUSE10 为10/10（`20261128T012717103185Z`），FINAL-BATCH01 为11/11（`20261128T011813999294Z`）。完整29范围逐项结果、退出码、运行 ID 与对应原始日志见下方私有本地证据归档。

最终来源核验 `verify` 对受影响的12个命名范围通过，使用 Python 3.12.4、pytest 7.4.4、PySide6 6.8.3，Qt offscreen。`compileall` 与 `git diff --check` 在提交前执行；最终源码编译和空白检查状态见交付回执。没有完整 Windows 可见 GUI 验收。

原失败与最终绿色证据均保存在本机私有目录 本机私有交付证据归档目录，归档包含原始日志/摘要及 SHA-256 清单；当前清单摘要待交付回执列明。日志不随产品源码提交，不上传。此归档保留了初始 RED、默认 TEMP 全量回归异常、短 TEMP 定向复测及最终29范围运行。

### 修改边界与交付身份

本次只修改 V2 启动、关闭与剪贴板连接、迁移 CLI 搜索路径、对应隔离测试/精确 EE01 来源哈希及测试报告。`approved_nodes.json` 未变，五个静态范围继续锁定。V1/main 保持冻结；FILE-CORE03 继续 LOCKED；V03B 继续 UNRESOLVED；REM-005 继续 MITIGATED。真实剪贴板、真实用户数据、真实窗口 GUI 均未访问。

本批修复实现提交为 `fb91248c17a4f4a0fb78cd482407b02d096b042e`，Tree `181960c9c517259b732ed0f6545e803bfdab325d`，Parent `eaaf5ae5eb81ce77bfdfece1ea0fddda90d8d7c6`。本报告仅追加本批最终身份、完整回归与本地证据归档索引，作为随后的文档收尾提交；最终报告提交身份及可恢复 Bundle 校验值列于交付回执。提交仅位于 `v2-final-batch01`，不改写 Batch 00 历史。
