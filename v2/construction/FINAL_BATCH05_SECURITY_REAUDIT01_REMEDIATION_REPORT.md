# FINAL-BATCH05-SECURITY-REAUDIT01 整改报告

## 裁决状态

**PARTIAL，等待 Antigravity 安全复审及 EE01 许可更新。** DEF-SEC-01 与 DEF-SEC-02 的修复代码已提交，新增反例和生命周期回归已写入原批准的 `gui_closure04` 范围。初始 RED 有真实执行记录；修复后的 GREEN 运行被 EE01 源码哈希门禁阻断，因此本报告不宣称两项缺陷已通过回归，也不宣称 FIX02、Batch04 或 Batch05 已关闭。

本次安全插件更新的附条件不成立：V2 `main.py` 的最终哈希与令中条件要求的获准哈希不同。安全插件及其钉定均未修改，未尝试绕过门禁。

## 工程身份

| 项目 | 身份 |
|---|---|
| 分支 | `v2-final-batch05` |
| 整改源码提交 | `4011c4599db6b505461bd94e1c3e26656e7d425b` |
| 整改源码 Tree | `3fa1f4de8ab6d80c8636db13c79e24acf2401c09` |
| Parent | `3d931a26c621e9937395363f0e69af5dde9b5adb` |
| 整改源码 App Tree | `2c7d3da57e3b0a6fda6b2bc8333415ef2d513c37` |
| 开工基线 Tree / App Tree | `fa7d1bc87ca4c2ff8788392812f49f2a7679b5ff` / `7620b33deaec10fe51cb33f5177d0787ecedffd7` |

基线 HEAD、Tree、Parent、分支及 App Tree 与施工令相符。正式报告与原始复验副本将作为后续独立文档提交；该文档提交身份在本报告归档后的 Git 回执中提供。

## DEF-SEC-01｜工作流状态变化保护

**实现状态：已提交；程序 GREEN：BLOCKED，待复验。**

根因是编辑会话保留了选中时读取的工作流状态。之后若同一工作流被启用或授权，旧会话仍可能继续准备配置更新。只在预览时读取状态不能防止预览后发生变化，也不能防止最终读取与写入之间的竞争。

修复在 `workflow_center_lab.py` 做了三层保护：

1. 刷新时发现所选工作流已删除、启用或授权，解除其编辑绑定，但保留未保存草稿及明确状态；未明确取消草稿前，不允许改选、新建或保存。
2. `prepare_save()` 重新读取并核对版本、启用状态和授权状态；`confirm_intent()` 仍核验预览所依据的 SQLite 事实快照。状态或事实变化时拒绝提交，保留草稿，不覆盖数据库。
3. 为最终读取到 V1 `WorkflowService.update_workflow()` 写入之间的竞态，在当前 SQLite 连接安装 TEMP 触发器。触发器在同一写入事务中拒绝已启用或已授权记录的配置更新。它不改变 V1 表结构，也不替代 V1 写入服务。被该触发器拒绝时，适配器只因事务明确回滚而解除该次写入 UNKNOWN；不清除工作流授权、不丢弃草稿、不自动重试。

`test_gui_closure04.py` 的既有测试节点现包含：状态在准备保存前变化、签发预览后变化、最终只读快照后/调用 V1 写入前发生状态竞争，以及停用且未授权配置的正常保存。断言核对版本、授权状态、工作流版本数、配置事件数和草稿保留。RED 运行在首次“刷新后选中身份”断言处已复现旧状态，故该轮未走到同一测试函数后续所有注入阶段；后续阶段尚无已执行的 RED/GREEN 证据。

## DEF-SEC-02｜Bridge 生命周期与受限关闭恢复

**实现状态：已提交；程序 GREEN：BLOCKED，待复验。**

关闭后的设备监测、设备历史、设备管理和情境洞察 Bridge 曾继续暴露可用状态；QML 关闭检查也未完整调用设备监测的既有 `prepareClose()`。原关闭流程可能先停止服务或清理资源，再发现另一项检查拒绝退出。

修复将关闭检查与资源清理分开：

- 相关 Bridge 关闭后明确报告 `enabled=False`、已关闭/已退出状态，向 QML 发出刷新通知，并拒绝后续业务调用；历史数据 freshness、诊断预览和一次性令牌在关闭时失效。
- `App.qml` 将设备监测的既有 `prepareClose()` 加入窗口关闭门禁。
- `SessionLifecycleCoordinator.prepare_close()` 在不可逆清理前运行关闭检查。检查成功状态只供紧接的关闭流程消费一次；重试会重新核验。
- `DeferredDeviceShutdown` 在触发暂停、关闭 Bridge、停止私人资料工作或关闭数据库之前先执行统一关闭预检。预检失败时保留服务和隔离资源。若后续某项清理失败，明确报告受限状态，并从首个未完成清理步骤恢复；已完成步骤不重复执行，核心数据库和草稿不会提前删除。
- 正常应用关闭检查使用适用的 `prepareClose()`，而非把 `invalidateOnShutdown()` 误当作退出检查。最终源码因此必须改动 V2 `main.py` 的关闭装配。

新增断言覆盖关闭后状态和后端拒绝、QML 关闭门禁、预检失败不清理资源，以及关闭重试不重复完成过的步骤。原 RED 实际观察到关闭后的 `DeviceMonitorBridge.enabled` 仍为真，以及窗口关闭预检拒绝后窗口已隐藏。修复后的断言尚未运行通过，故这里只记录实现与可复验测试，不认定 GREEN。

## EE01 证据与测试结果

| 阶段 | 运行身份 | 结果 |
|---|---|---|
| 施工前 RED | `20261202T000346406074Z`，`gui_closure04`，Python 3.12.4 / pytest 7.4.4 / PySide6 6.8.3，Qt offscreen | 21 节点：18 PASS、3 FAIL、0 ERROR。复现节点为工作流旧编辑会话、关闭后设备监测仍可用、设备监测关闭门禁未阻止主窗口退出。原始运行中首个工作流断言失败后，该测试函数后续注入路径未执行。 |
| 修复后 EE01 verify | `20261202T002249081687Z`，`gui_closure04` | **BLOCKED / execution NOT_RUN**：预检明确报 `reviewed source hash changed: v2/app/main.py`。没有 post-fix pytest 结果。 |
| `final_batch01` | 未执行 | **NOT_RUN**。安全插件许可仍按原哈希工作；不得绕过插件。 |
| 静态检查 | 本地只读静态核验 | `git diff --check` 通过；10 个修改后的 Python 源/测试文件 AST 解析通过；`test_scopes.json` JSON 解析通过。该结果不替代 EE01 pytest、QML 可见验收或 Windows 原生验收。 |

原始日志没有修改，副本及基线审计 ZIP 位于 `v2/verification/FINAL_BATCH05_SECURITY_REAUDIT01_REMEDIATION/`，并附 SHA-256 清单。

## 安全钉定裁决

本轮开始时 V2 `main.py` 哈希为条件要求的 `89b2df172b3ea7e221c79ef2fbe41bbe4e17917ce40fcca3dc42413263cb76ff`；为保证统一预检早于资源释放，最终文件必须调整关闭检查和清理装配，哈希变为：

`7c6fc102660cf234be34432bd055e080b0975c0afd2c427026f498b7bea14289`

因此停止安全插件更新。`knowledge_core02_test_safety.py` 未改动，文件 SHA-256 前后均为 `d8e95a0a1411ef832c365a33c601bb0ef0c283c939537f17f5bce7eafbf90f64`；其中 `FINAL_BATCH01_MAIN_SHA256` 常量未改动，当前值仍为 `2165d6bbee701aaae4f88effc337c0df24e7549251b96fb31643a4680dcd2f1b`。`test_scopes.json` 中安全插件钉定及 `main.py` 源码钉定均保留原值，`approved_nodes.json` 未修改，SHA-256 仍为 `3e306f1ee43da05e596c4662dd1fef5c0404dcfd3cabd34602a95072ea9f8268`。

仅更新了 `gui_closure04` 对测试文件和 `App.qml` 的实际源码哈希，以及 runner 对应的 catalog 哈希；没有改动批准节点身份、执行范围或安全插件判定。更新后的 `test_scopes.json` SHA-256 为 `8af0783385bf8c14e92cde050731ae77759ce47a558ef8ae5c3c5404aebabc3e`，runner `EXPECTED_CATALOG_SHA256` 与之相符。由于 `main.py` 仍与受审 pin 不同，EE01 正确阻断执行；不得仅为得到绿灯而同步该 pin。

## 安全边界与不变量

- 本次修改仅在 V2 `v2/app` 和 EE01 工具/清单；未修改 V1 服务源码或 `main` 分支。
- 不启用 `workflow-manual-run`；不新增工作流执行资格、外部动作、调度器或授权。
- 原工作流运行拒绝断言未删改，但本轮未取得其 post-fix 运行证据。
- 不修改 `approved_nodes.json`；无新增或删除批准节点，`gui_closure04` 原有 21 节点合同不变。
- `v2_full`、`knowledge`、`app_security`、`v1_safe`、`v09_safe` 均保持 `static_only`，本轮未运行。
- 不访问正式用户数据库、个人文件或真实剪贴板；不调用 Computer Use。
- FILE-CORE03：LOCKED；V03B：UNRESOLVED；N-05：PARTIAL；D-UAT02-02：OPEN；REM-005：MITIGATED；11 个 `@v09` 外部源码 pin 来源仍未验证。

## 变更文件

产品和验证合同提交 `4011c4599db6b505461bd94e1c3e26656e7d425b` 共 12 个文件：

- `v2/app/domain/workflow_center_lab.py`
- `v2/app/deferred_device_shutdown.py`
- `v2/app/session_lifecycle.py`
- `v2/app/main.py`
- `v2/app/qml/App.qml`
- `v2/app/device_monitor_bridge.py`
- `v2/app/device_history_bridge.py`
- `v2/app/device_core04_bridge.py`
- `v2/app/scenario_insight_bridge.py`
- `v2/app/tests/test_gui_closure04.py`
- `v2/tools/test_scopes.json`
- `v2/tools/test_runner.py`

## 待办与复验

1. Antigravity 对最终 `main.py` 差异及关闭安全不变量作限定安全复审。
2. 依据复审裁决重新满足 EE01 精确源码 pin 门禁，再运行获准的 `gui_closure04`，确认上述四阶段状态反例、SQLite 事实和关闭重试断言的 GREEN 结果。
3. 只有在获准源码身份与相应 pin 已审查后，才运行 `final_batch01`；当前为 NOT_RUN。
4. 随后由既定 Windows 原生验收方完成 Bridge/GUI 关闭和工作流权限边界复验。

本轮不推送、不合并、不发布、不启动 Batch06。未完成独立安全复审及 post-fix EE01 GREEN 前，FIX02、Batch04、Batch05 维持未关闭状态。
