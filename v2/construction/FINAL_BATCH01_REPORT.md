# FINAL-BATCH01 施工报告

## 交付身份

- 分支：`v2-final-batch01`
- 父提交：`8b64d414bd8bf9e124df98cc44cd75b553e0ad2b`
- 父 Tree：`2f6548b47055e3d5585b16cf6e8743df72738368`
- 已验收产品源码锚点：`ec559e8a7366e84de56606fe5c5b742ae4405585`
- 工作目录：`D:\codex\zhangdeng-final-batch01`
- 运行证据归档：`D:\codex\handoff\final-batch01-evidence-20261127`

本批使用原生 Git 工作树。报告提交后，最终 Commit、Tree、Parent 和可恢复 Bundle 身份以本地交付回执为准。未推送 GitHub、未合并、未发布。V1/main 未修改。

## 总体结论

本批程序性施工完成，尚不构成正式日常使用或 Windows 可见验收通过。服务装配、生命周期、隔离迁移、剪贴板交互和数据权限路径已实现并通过选定的 EE01 程序测试。统一技能体系仅部分完成；真实用户数据迁移、真实剪贴板、实际桌面交互和完整旧范围回归未执行。

## 六项责任

| 责任 | 状态 | 结果与边界 |
|---|---|---|
| A 正常产品启动与统一服务装配 | PASS（程序性） | 普通启动选择独立的 V2 持久化配置目录；实验模式仍分离。主业务服务共用既有 V1 `LocalStore`/`TaskService`，私人知识库保持独立数据库。产品模式不自动启动应用、任务、工作流、定时规则或设备采样。没有使用真实用户配置启动应用。 |
| B 生命周期与资源管理 | PASS（选定程序路径） | 新增统一关闭协调器，按序执行关闭门禁与资源释放；失败时保持关闭阻断并保留未完成清理。导航守卫支持去重、注销和一次性预检；快捷命令路径避免重复执行守卫。未进行可见 GUI、长时间运行或全模块关闭压力验收。 |
| C 正式数据迁移 | PASS（合成隔离迁移） | 提供显式离线迁移工具，按资产清单验证来源，创建备份及隔离暂存副本，校验 SQLite 完整性与数据摘要，迁移 V1 本地结构后记录版本账本，再以新目标原子落位。存在目标时拒绝覆盖；失败保留回滚副本并不修改源数据。只使用合成数据测试；真实用户数据迁移和迁移向导未执行/未建设。 |
| D 统一技能注册体系 | PARTIAL | 技能目录从真实 V1 `SkillRegistry` 读取九类内置技能的登记、能力状态和模块入口，支持单次确认的启用/停用状态。没有建设所有技能共用的通用调用执行器和统一任务历史；各模块仍由既有业务服务负责实际调用与审计。 |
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

父清单包含 1,334 个节点。本批对原清单每个旧范围的节点数组及顺序做了程序化逐项比较：全部 1,334 项保持不变；仅增加 `final_batch01` 的 11 个精确节点。最终清单共 1,345 项。原 28 个可执行范围合同未改变；五个 `static_only`（`v2_full`、`knowledge`、`app_security`、`v1_safe`、`v09_safe`）保持锁定。新增范围只有 `final_batch01`，未开放任意 pytest 参数。批准清单 SHA-256：`4008be0b635e9a82cab73740163242c3fb46e141731ab24052c40942837ed6a1`；范围清单 SHA-256：`01713d405516c68088086d588030f2a3fa90997490e1fc02670b3d64ab958716`；运行器中的范围清单锚点与文件哈希相符。

环境：隔离 Python 3.12.4、pytest 7.4.4、PySide6 6.8.3。所有执行均通过 EE01 命名入口；Qt 使用 offscreen。没有执行五个静态范围，也没有运行完整 28 范围回归。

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

失败和成功的原始日志、收集日志、JSON 摘要及测量记录已归档于 `D:\codex\handoff\final-batch01-evidence-20261127`，不混入源码提交。归档共 127 个文件，包括经哈希核对的 125 个运行证据文件、性能测量记录及索引。REALUSE09 的测试曾改写仓库内追踪的性能测量 JSON；该文件已恢复到父基线内容，新的测量证据另存归档。

## 未完成与限制

- Windows 可见窗口、真实鼠标/键盘、DPI、实际系统退出与恢复验收：`NOT_RUN`。本批只进行了 offscreen 程序交互。
- 对正式 V1 用户数据的实际迁移：`NOT_RUN`；未经授权不读取真实数据。
- 真实系统剪贴板读取、写入和清空：`NOT_RUN`；自动测试使用替身。
- 完整 28 个批准范围回归：`NOT_RUN`；只执行表中风险相关范围。
- 统一九类技能的共用调用/审计引擎：`PARTIAL`，未实现。
- 五个静态范围保持锁定；既有两个符号链接 `SKIP` 与 `v09_safe` 外部来源未验证责任维持原记录，未被本批销账。
- FILE-CORE03 继续 `LOCKED`；V03B 继续 `UNRESOLVED`；REM-005 继续 `MITIGATED`。
- 43 个稳定 UI ID 未删除或重命名；本批没有进行全站 UI 改造。

## 回退锚点

产品源码回退锚点为已验收源码提交 `ec559e8a7366e84de56606fe5c5b742ae4405585`。新分支从归档 HEAD `8b64d414bd8bf9e124df98cc44cd75b553e0ad2b` 创建；本批提交仅位于 `v2-final-batch01`。恢复时应检出该父提交，而非覆盖或改写 Batch 00 历史。最终本地 Commit/Tree 与 Bundle 校验信息在交付回执记录。
