# FINAL-BATCH05-FULL-PRODUCT-INTEGRATION-FIX04 报告

## 裁决状态

这是提交 Antigravity `INTEGRATION-REVIEW04` 前的施工候选，不是独立复审结论。整体继续 `INTEGRATION BLOCK / NOT RELEASE READY`；本报告不关闭 DEF-05 或 OBS-INIT-AUDIT01。

## Git 身份

- Branch：`v2-final-batch05-layout-redesign-implement01`
- Product Commit：`3a222251b73f1071bf15331468bb1f491574095e`
- Tree：`261abdbf5893802404b73fcd464b4d310bc1e42a`
- Parent：`cc18badbfbca51cffccd0e5b580a8424c86dd66f`
- App Tree：`3433b78d8c5723277d89567131edc477e9d40f74`
- 前一项快照修复提交：`cc18badbfbca51cffccd0e5b580a8424c86dd66f`（parent `ad08e82b5678eefc10217b1f23d427d3e092702c`）
- OBS 单独提交：`3a222251b73f1071bf15331468bb1f491574095e`（其父为前述快照提交）
- 产品源码差异限于 `v2/app/domain/scenario_insight_lab.py` 与 `v2/app/workspace_core_bridge.py`。文档和证据另行归档。

## BUG-D05-SNAP01：共享快照连接安全

### 实现

持久化产品装配在构造共享连接消费者前安装 SQLite connection-wide authorizer。每个只读快照只在确认连接原先不处于事务中时创建，并记录 token、savepoint、尝试状态及拥有线程。没有确认由本次操作创建的事务时，不执行连接级回滚。

`ROLLBACK TO`/`RELEASE` 清理失败后，代码先将连接置于 fail-closed 状态、重新注册 authorizer 使既有语句缓存失效；只有事务确属本快照、回滚后 `in_transaction == False` 且只读健康探针 `SELECT 1` 成功，才解除污损门禁。任一恢复证据失败时，门禁持续拒绝共享连接的读写。刷新、任务历史、权限审计翻页、协调状态不会覆盖连接异常并返回虚假成功。

### 合成定向验证

探针位于 `evidence/fix04_probe.py`；原始结果 `evidence/fix04-probe-results-20261206T082804Z.json`。使用可丢弃 SQLite 档案，无正式数据库、私人文件、系统剪贴板、目标程序、自动化或工作流。

- REVIEW03 的原五类快照故障均复现：读取异常后 ROLLBACK TO 失败；RELEASE 失败；ROLLBACK TO 成功而 RELEASE 失败；审计翻页读异常后 ROLLBACK TO 失败；翻页 RELEASE 失败。
- 正常读取：第一页50条、下一页新增12条；均释放事务，读取没有改变 `total_changes`。
- 可恢复清理失败路径：仅回滚本次快照；`SELECT 1` 核验通过；之后共享 V1 服务合成写入成功，且事务结束。
- 不可恢复路径：兜底回滚失败或健康探针失败时持续拒绝缓存查询、后续刷新、分页及共享 V1 服务写入；被拒绝写入没有落库。真实状态显示连接不可用。
- 调用前已有合法外部事务：快照操作拒绝开始，外部事务仍打开、调用方仍能看到自己的未提交行并自行回滚；连接未被错误标污。
- 多次读取、分页和正常恢复后继续读写均有独立数据记录。

## OBS-INIT-AUDIT01：首次启动审计与原子性

首次持久化初始化在单个 `BEGIN IMMEDIATE` 下写入默认工作空间、权限审计与档案身份标记，复用 V1 `LocalStore._insert_permission_audit`、文件授权变更事务上下文及原始业务表；不更改 V1/schema。精确 reason：`系统首次启动初始化本地默认工作空间配置；未授予应用或目录权限`；details.origin=`initial_bootstrap`；既有 action=`workspace_created`、decision=`completed` 保持不变。事务提交后发送原有场景目标状态通知。

- 新隔离档案：1 个默认工作空间；审计 action/decision/details 与身份 marker 指向同一 workspace；应用和目录登记/授权计数均为0。
- 正常重复启动：工作空间数1，initial_bootstrap 审计数1，身份版本与 workspace 匹配。
- 用户主动创建仍保留既有 V1 reason，不写 `initial_bootstrap` origin。
- 删除证明触发的系统自动恢复仍为 `automatic_recovery`，与首次初始化区分。
- 已存在合法档案正常打开。
- 五个注入点（workspace insert、audit insert、meta CREATE、meta INSERT、commit）和子进程提交前中断均未留下部分 workspace/audit/profile marker；权限授予为零。所有注入均只操作可丢弃合成数据库。

### 安全限制及准确状态

注入失败后，V1 `LocalStore` 已完成的通用 schema 初始化仍存在，但三项 bootstrap 事实全部回滚。随后现有 `PersistentDataLease` 只读预检因缺少模式身份标记而拒绝接管该 markerless 数据库，未修改或自动重建。**本候选不宣称该中断档案可自动重试恢复**，也未改动预检规则；这是 fail-closed 行为，不造成部分启动事实或权限扩张。若独审认为首次启动故障后需要原地安全重试，需另行批准对 `persistent_app_workspace.py` 的精确范围扩展和完整身份验证方案。

## 排序观察

合成样本显示原始带时区时间字符串的字典序可能不同于 UTC 实际时间顺序：`2026-01-01T01:00:00+02:00` 实际早于 `2026-01-01T00:30:00+00:00`，但字符串顺序可能相反。本轮未修改“最近记录”排序或分页合同。建议独立评估是否按解析后的 UTC 时间排序并设计同时间戳稳定次序，不将观察擅自扩为整改。

## FIX03 元数据勘误

附加勘误见 `FINAL_BATCH05_FIX03_METADATA_ERRATUM.md`。历史 ZIP、原始文件与 SHA256 清单保持不变。真实 parent 为 `1bc1930b550f082aa629aa961d0cbc8070ca42e3`。

## 测试、Pin 与安全边界

- `py_compile` 两个变更 Python 文件：通过。
- `git diff --check`：通过。
- 外置合成探针：初始化和快照故障矩阵完成；无正式 EE01。
- 未执行正式测试、EE01 或 static_only；未修改测试、Pin、approved_nodes、runner、安全插件、V1 或 schema。
- 本轮 direct impact 为20个 approved 范围、247个批准节点，见 `FINAL_BATCH05_FULL_PRODUCT_INTEGRATION_FIX04_TEST_GOVERNANCE.md`。累计 Pin 错配仍是25范围/328节点、145条/44文件（开工前后相同）；待统一精确同步批准。
- 保留五个 static_only、FILE-CORE03 LOCKED、V03B UNRESOLVED、REM-005 MITIGATED、D-UAT02-02 OPEN、N-05 PARTIAL；DEF-02/03/04/06/07及DEF-01按总控已关闭状态保持。DEF-05继续 PARTIAL，等待本轮独立复审。
- 保留 DEF-08—DEF-14、PLAN-VAL-01—PLAN-VAL-05及其他既有未关闭责任；不推送、不合并、不发布、不启动 Batch06。

## 交付证据

Bundle 包含本报告、44项账本、测试治理与勘误、两项源码完整差异、原始 REVIEW03 故障证据引用、FIX04 脚本及所有未覆盖历史结果的运行 JSON、Git 身份与 SHA256SUMS。原始历史归档不改写。
