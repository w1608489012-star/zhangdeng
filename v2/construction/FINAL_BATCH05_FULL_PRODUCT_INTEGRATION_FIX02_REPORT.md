# FINAL-BATCH05-FULL-PRODUCT-INTEGRATION-FIX02 报告

## 1. 结论

DEF-01、DEF-03、DEF-04、DEF-05 的限定整改和隔离探针已完成，候选结果为 **synthetic GREEN / 待 Antigravity INTEGRATION-REVIEW02**。这不是正式产品发布验收；项目仍为 **INTEGRATION BLOCK / NOT RELEASE READY**。未运行 EE01、五个 `static_only`、正式业务回归或可见 GUI 验收；没有同步 Pin。

DEF-02、DEF-06、DEF-07 依照总控裁决保持已关闭的合同状态，本轮未修改其源码。DEF-08 仅保留已批准的只读方案，本轮没有生成文件重命名任务、计划、正文读取或实际写入。

## 2. Git 身份与施工范围

- 分支：`v2-final-batch05-layout-redesign-implement01`
- 起始回执：`52cef104e5e186f2b8c2b9034c83c4638515858c`
- 起始 Tree：`d326f51e0b500e988f124756f108075ab6629284`
- DEF-01 独立本地提交：`d9001c4d57ebad93d39f10fa060e2276e692e52f`
- DEF-03/04/05 本地提交：`2adfb6b4e1abf20ba7b4447fbc604d758b8ab523`
- 产品候选 Tree：`b92adf2abf68bc31b7edf2da053bd023b2215afd`
- 产品候选 App Tree：`a2dc6659dd74203cd3a1299ccf4f3acfcca43847`
- 两个产品提交均保留起始提交及彼此的普通父子关系；没有改写历史。
- 产品源码改动共 7 个文件：`workspace_core_bridge.py`、`persistent_app_workspace.py`、`personal_knowledge_lab.py`、`clipboard_read_bridge.py`、`scenario_insight_lab.py`、`scenario_insight_bridge.py`、`CoordinationPage.qml`。

未修改 V1、`main.py`、安全插件、`test_scopes.json`、`approved_nodes.json`、`test_runner.py`、正式测试、Pin、批准节点、安全锁、SQL schema、运行授权或审批机制。

## 3. 缺陷整改矩阵

| 责任 | 状态 | 实施与证据 | 边界及剩余责任 |
|---|---|---|---|
| DEF-01 持久化恢复原子性与审计完整性 | **候选 GREEN** | 空档案恢复在单一 `BEGIN IMMEDIATE` 事务中写入恢复工作空间、V1 格式 `workspace_created` 审计及比较并交换的档案身份标记，单次提交；失败注入覆盖空间插入、审计插入、身份更新；独立子进程在提交前异常退出；失败时业务事实不变。成功恢复、重启幂等、多后继确定性选择、目标关联及合成应用授权/收藏/任务历史保全均通过。删除审计改为按 `id DESC` 每页 256 条完整检索，没有固定 5,000 条上限；有效证明位于第 5,000、5,001 和 5,200 名的场景均找到；近似或篡改证明拒绝。 | 原 S09 RED 及原正常删除/最后空间保护证据继承 review01 原始归档；本轮无正式整机或 EE01 验收。只使用合成 product-profile 数据库。 |
| DEF-03 文件权限边界 | **候选 GREEN** | 索引允许的已登记权限组合限定为准确的 `file.search/filesystem.search` 与 `filesystem.open_directory/filesystem.open_directory`；活动重命名权、未知或错配组合拒绝。搜索及目录定位撤权互不代替；目录身份替换立即以 `directory_changed` 拒绝。未授权调用没有创建私人索引库，正文读取仍要求独立授权。 | 仅合成空目录；没有访问正式用户目录或文件正文。FILE-CORE03 仍 LOCKED。 |
| DEF-04 剪贴板生命周期 | **候选 GREEN** | 未装配、成功/失败读取、任务执行中拒绝关闭、关闭成功与重复关闭、关闭后属性通知、迟到回调、所有相关直接入口拒绝均由 fake reader 覆盖。关闭后清除快照及确认状态、解绑服务引用；系统剪贴板调用数为 0。 | 未访问真实系统剪贴板；没有可见 GUI 实机验收。 |
| DEF-05 独立权限审计记录 | **候选 GREEN** | 在 `task_id IS NULL` 的只读分页区展示登记/授权/撤权、目录授权、工作空间、个人技能和需复核的旧记录；原任务关联摘要保留。50 条首屏、69 条分页、排序、同事实多记录、无敏感正文/路径/原始原因、读取失败不报空、恢复读取、关闭状态及空库成功状态均有独立探针。 | `#23` 的全部工具/Ctrl+K 导航原证据沿用；本轮没有真实可见 GUI 操作。应用页直接登记 EXE 仍是独立未完成责任，真实 EXE 启动仍未执行。 |

## 4. RED/GREEN 证据索引

本地证据包 `D:\codex\handoff\final-batch05-full-product-integration-fix02\` 中保留探针源码及 JSON 原始结果：

- `probe_def01.py` / `def01_transaction_and_audit_probe.json`：三处事务失败注入；`os._exit(73)` 提交前进程中断；成功恢复及二次启动；多后继排序、workspace_items、应用授权、收藏、任务及事件审计保全；审计排名 5,000/5,001/5,200；8 种错误审计证明拒绝。
- `probe_def03_def04.py` / `def03_def04_isolated_probe.json`：权限对照、独立撤权、活动重命名拒绝、错误组合拒绝、目录身份变化拒绝、索引未创建、正文授权独立；fake clipboard reader 的未装配/成功/失败/关闭/迟到回调/关闭后拒绝。
- `probe_def05.py` / `def05_permission_audit_probe.json`：真实 V1 存储接口写入合成授权审计，独立权限记录只读显示与分页；任务关联记录未被重复搬入独立列表。
- `coordination_qmllint.txt`：PySide6 6.8.3 `pyside6-qmllint` 检查 `CoordinationPage.qml`，退出码 0、0 个 Error、124 条 Warning。警告包括现有未限定上下文访问及缺少静态上下文类型信息；这不是 GUI 或运行时通过证明。
- `prior_review01/`：保留原 S09 RED、正常删除事务、最后工作空间保护及 S11 数据保全的历史独立复核报告和 JSON。历史证据未重写。

Python 运行时为 3.12.4，PySide6 6.8.3。三个自定义探针退出码均为 0；本轮没有运行 pytest 或 EE01。探针只创建位于 `D:\codex\tmp` 的可丢弃合成数据。

## 5. DEF-08 及既有业务完整性账本

更新后的 44 项完整账本随报告提交：

- `FINAL_BATCH05_FULL_PRODUCT_INTEGRATION_FIX02_LEDGER_44.md`
- `FINAL_BATCH05_FULL_PRODUCT_INTEGRATION_FIX02_LEDGER_44.csv`

账本继续保留 44 项及 REVIEW01 的 A/B/C/D/E/F/G 分类计数；本轮只更新 FUNC-04、FUNC-09、FUNC-21、FUNC-26、FUNC-39 的证据说明。没有根据合成探针自动把部分实现升级为完整可用。FUNC-21 的应用页 EXE 登记缺口仍保留。

DEF-08 未实施：保留正式授权目录的内存只读预览设计及其十项安全不变量；没有调用 `tasks.prepare_file_rename()`、写计划表、读正文或重命名。

## 6. 测试影响与安全治理

以当前源码重新核算 29 个 approved 范围的 Pin：

- 7 个改动文件直接被 **20 个 approved 范围 / 247 节点**引用（`skill_core01`、`skill_core02`、`skill_visible_fix01`、`gui_closure04`、`function_closure01/02/04/05`、`product_realuse01/02/02_fix01/03/04/05/06/07/08/10/14`、`final_batch01`）。
- 当前仍为 **25 个范围 / 328 节点**存在源码 Pin 失配；失配来源文件为 44 个、失配 Pin 条目 145 条，当前 29 个范围清单内无缺失文件路径。相较本轮基线文档的 42 文件/143 条，新增的两条来自此前匹配的 `scenario_insight_lab.py` 与 `scenario_insight_bridge.py`，均在 `product_realuse14`； affected scope union 没有超出既有 25 个范围。
- `test_scopes.json` 中 runner canonical SHA 仍为 `17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534`。本轮不改 Pin，不执行 verify/run。
- 既有 10 处固定哈希迁移、5 处设计合同迁移、12 个缺 Pin 覆盖文件、11 个外部 `@v09` Pin 来源未验证均继续登记；5 个 `static_only` 保持锁定。

上述影响计数是完整性治理账本，不代表通过了相关测试。待独立审查、总控后续授权精确 Pin 与回归。

## 7. 保留及未完成责任

- DEF-02、DEF-06、DEF-07：仅按总控指定合同继承关闭状态。
- DEF-08 至 DEF-14、PLAN-VAL-01 至 PLAN-VAL-05：依原责任保留；未经授权的应用启动、调度或外部任务未执行。
- D-UAT02-02 OPEN；FILE-CORE03 LOCKED；V03B UNRESOLVED；REM-005 MITIGATED；N-05 PARTIAL；LAT-02 PARTIAL。
- 43 项业务入口现有错误未连接数量为 0 的历史结论仅限服务装配；不替代各项业务可用性验证。
- 不涉及真实用户数据库、私人目录、剪贴板正文或真实可执行程序。
- 无真实 Windows 可见 GUI、真实桌面交互或应用关闭整机验收结论。

## 8. 交付与停止点

本地提交、产品 Tree/App Tree、报告提交和 SHA-256 汇总由外置 `PACKAGE_METADATA.json`、`SHA256SUMS.txt` 与 ZIP 外层回执记录，以避免报告对自身 Git 身份或 ZIP 哈希自引用。当前停止于本地候选，交 Antigravity INTEGRATION-REVIEW02 独立复审。

