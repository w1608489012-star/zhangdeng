# PRODUCT-REALUSE03｜多应用工作空间闭环报告

## 交付身份

- 仓库：`w1608489012-star/zhangdeng`
- 分支：`v2-product-realuse03`
- 父 Commit：`afc7a611faca265e615c32e428e42b1e268c5730`
- 父 Tree：`ea72817e3db25c9524b14a86aead4d554fbfbfa2`
- 施工范围：V2 隔离应用实验链；未修改 V1 `src/`、V1 `main` 或 V1 测试。
- 原生 Git 状态：**BLOCKED**。施工导出目录没有 `.git` 元数据；远端基线分支与指定父 Commit 比较结果为 identical（ahead/behind 均为 0）。提交通过已授权 GitHub API，采用父提交作为更新保护，不把 API 提交描述为原生 Git push。
- 代码、测试和本报告首版提交：d7f4f161805ad75bc67778bb7c0d229f2ad72a6f；对应 Tree：d331ffa0163fb5f9697d88f01b33a9cbbdb44b51。最终报告修订提交为该提交的后继，最终分支 HEAD/Tree 见交付消息。

## 结论

**业务程序验收：PARTIAL。** V2 使用 V1 `WorkspaceService.execute_launch_request()` 对一个工作空间的完整有序目标列表发起一次执行请求，由 V1 顺序处理目标。真实隔离程序测试证明两个不同合成应用目标均进入真实进程创建路径，并逐项回读；本次主要实测结果为第一项完成、第二项进程已创建后快速退出并记录失败，整次运行准确显示为部分结果，没有将第二项或整次运行误报成功。三目标编辑、重排、移除、保存和独立 SQLite 回读通过。

**Windows 可见界面：NOT_RUN。** Qt/QML 的程序级兼容检查不代替真实 Windows GUI、鼠标键盘、DPI 或截图验收。真实用户安装的应用没有被测试启动。

## 实际实现

1. 沿用 `WorkspaceEditor`、V2 应用登记适配器以及 V1 注册、`PermissionService` 和工作空间服务；每个应用身份单独登记和授权。目标必须是明确选择并通过路径、文件身份及内容指纹复核的本地可执行文件。
2. 工作空间草稿支持逐项添加、重排和移除。重复添加同一目标身份会被阻止。保存继续使用 V1 工作空间服务及版本控制；仅遵循 V1 已有的最多 30 项合同，没有增设产品上限。
3. 预览逐项展示顺序、目标摘要和权限状态。执行前再次核对保存版本、目标内容身份、独立应用授权、目标可用性及完整列表；任一项目未授权、身份变化或版本冲突时，阻止整份计划，不静默跳过。
4. 总体确认绑定本次工作空间版本和目标身份。执行通过一次 V1 `execute_launch_request()` 请求完成，未由 V2 拼接多个单项启动调用，也未自建执行循环或并行启动逻辑。
5. 结果模型逐项保留 V1 的任务/运行状态、请求是否提交、进程创建及当前进程事实。成功、失败、未提交、部分成功和未知状态分开呈现；未知结果不自动重试。
6. 恢复流程使用独立只读 SQLite 连接复核运行、顺序项目、子任务结果及执行事件。V1 已提交但响应丢失时，保持 UNKNOWN 并锁定新确认；只有回读事实唯一且一致时解除，不重新启动。
7. 进程生命周期继承 REALUSE02-FIX01：掌灯关闭不代表终止外部应用；仍在运行的隔离测试目标或未知状态会阻止其所属临时资源提前清理。
8. `WorkspaceCorePage.qml` 增加目标列表、顺序调整/移除和每项结果显示，QML 不接收可执行文件绝对路径。仅做程序级 QML 装载/接线覆盖，未做真实窗口验收。

## SQLite 与进程证据

- 三目标配置场景：三个独立目标 ID 写入草稿；将第三项移至首位并移除中间项后保存。第二个 SQLite 连接直接读取工作空间行与顺序项目，核对版本为 2、顺序与预期一致；运行和任务数量均为 0。重复添加已登记目标被拒绝。
- 双目标 V1 启动场景：V1 顺序处理两项目。项目 0 的隔离长运行程序真实创建并核验；项目 1 的隔离快速退出程序真实创建后退出。独立 SQLite 回读得到一个工作空间运行、两个按顺序排列的项目；第一项完成且 `process_confirmed_running=1`，第二项失败、`request_submitted=1`、`process_confirmed_running=0`。整次运行状态为 `partial_failure`，V2 的逐项结果分别为 completed / failed。
- 预提交失败场景：第二项目由安全测试替身返回 V1 结构化的“未提交”结果。第一项目成功、第二项目失败且未创建进程；读取子任务结果确认 `launch_request=not_submitted`。没有把第二项误报为已启动。
- 提交后响应丢失场景：真实 V1 多目标调用提交后注入返回异常。界面进入 UNKNOWN，重复确认被拒绝；独立 SQLite 只见一个运行和两个有序项目，任务结果为部分失败。只读核验恢复原有两个项目结果；调用计数仍为 1，运行数量仍为 1。
- 其余定向场景验证每项目授权、文件内容改变、单项目撤权、工作空间保存版本变化、重复确认及旧确认阻断。
- 自动程序只使用仓库内哈希固定的无害合成可执行文件，并复制到临时隔离目标目录；不启动用户安装的应用、不访问正式数据库或用户文件。

以上事实由 `v2/app/tests/test_product_realuse03.py` 中的独立 SQLite 断言及 EE01 原始测试执行记录支撑。进程状态只是操作系统进程创建/存活核验，不代表目标软件完成初始化或功能可用。

## RED → GREEN

- 初次多目标复现：`ee01-20261124T015909746874Z-collect.log`、`-run.log`、`-summary.json`，6 项失败；目标配置、独立授权及多目标计划等行为尚未接通。
- 事务/并发复现：`ee01-20261124T022358256017Z-collect.log`、`-run.log`、`-summary.json`，7 失败、1 通过；定位到外部读取连接看不到未提交更新的问题，修复为沿用 LocalStore 事务提交边界。
- REALUSE02-FIX01 回归中的中间失败保留：时间戳 `023955828645Z`（4 通过、2 失败）及 `024516295015Z`（5 通过、1 失败）的 collect/run/summary 原始文件。其后修复单目标结果字段兼容、只读恢复事实核验及测试替身的 V1 结果契约；未删除原始失败证据。
- 最终 REALUSE03 精确范围：`ee01-20261124T031302316878Z-collect.log`、`-run.log`、`-summary.json`，9 项通过、0 失败/错误/跳过，退出码 0，执行 147.843 秒。源码哈希与此次独立 SQLite 回读增强后的测试一致。

## 回归与安全清单

使用隔离 Python 3.12.4、pytest 7.4.4、PySide6 6.8.3，通过 EE01 命名入口：

| 范围 | 精确节点 | 结果 | 执行耗时 |
|---|---:|---|---:|
| `product_realuse01` | 7 | PASS：7 通过 | 28.609 秒 |
| `product_realuse02` | 8 | PASS：8 通过 | 43.500 秒 |
| `product_realuse02_fix01` | 6 | PASS：6 通过 | 118.281 秒 |
| `product_realuse03` | 9 | PASS：9 通过 | 147.843 秒 |
| `efficiency_smoke` | 15 | PASS：15 通过 | 0.937 秒 |

本批上述执行共 45 项通过、0 失败、0 错误、0 跳过。当前版本另通过五个范围的精确 `verify`：01/02/FIX01/03/efficiency 分别收集 7/8/6/9/15 个节点，`execution_status=NOT_RUN`（verify 仅核验清单和收集，不计为测试通过）。

- 远端父版 `approved_nodes.json` 的 21 个既有范围数组逐项不变；新增长度为 9 的 `product_realuse03` 范围。批准节点条目从 1,217 增为 1,226。
- 五个范围 `v2_full`、`knowledge`、`app_security`、`v1_safe`、`v09_safe` 的节点数组和 `static_only` 执行限制保持原样，均未执行。
- `approved_nodes.json` SHA-256：`c11470c6310bbddb18d2566f29d895d8a0ae8edf5cd50907241fdc2e0ff6c0b6`；与 `test_scopes.json` 中锚点匹配。
- EE01 `verify` 已核验 `product_realuse03` 的 9 个精确节点及源码哈希。测试入口的规范化哈希门槛未降低。
- `compileall`：PASS。受改动文件 UTF-8 可读及尾随空白检查：PASS。`git diff --check`：BLOCKED（无 `.git` 元数据，不能声称原生 Git 检查通过）。脱敏日志扫描未发现本机绝对路径或凭据形态字符串。

## 变更文件

- `v2/app/domain/user_application_workspace_lab.py`
- `v2/app/domain/workspace_execution_lab.py`
- `v2/app/workspace_core_bridge.py`
- `v2/app/user_application_workspace_bridge.py`
- `v2/app/workspace_execution_bridge.py`
- `v2/app/qml/pages/WorkspaceCorePage.qml`
- `v2/app/tests/test_product_realuse03.py`
- `v2/app/tests/test_product_realuse02_fix01.py`
- `v2/tools/test_runner.py`、`v2/tools/test_scopes.json`、`v2/tools/approved_nodes.json`
- RED/GREEN 原始日志与结构化摘要：本报告所列 `ee01-20261124T015909746874Z`、`022358256017Z`、`023955828645Z`、`024516295015Z`、`024744280556Z`、`024952328019Z`、`025029692135Z`、`031246455331Z`、`031302316878Z`、`031617508037Z`、`031619490653Z`、`031621103733Z`、`031622623834Z`、`031623926772Z` 对应的 collect/run/summary 文件（verify 仅有 collect/summary）。这些原始证据不覆盖。
- 本报告：`v2/construction/PRODUCT_REALUSE03_REPORT.md`

V1 `main`、V1 `src/` 与 V1 原有测试不在本批变更列表中。

## MMLR 状态与遗留

- **Model：PASS（程序级）**——执行委托给 V1 多目标合同；V2 逐项校验授权、目标身份、顺序、版本与隔离 SQLite 事实。
- **Material：PARTIAL**——沿用现有微光工作空间页，新增目标列表与分项状态；未做真实 Windows 视觉检查。
- **Lighting：PARTIAL**——部分成功、失败、未提交与 UNKNOWN 有不同状态，关闭/重试边界保留；可读性及键鼠体验待实机验收。
- **Rendering：NOT_RUN**——未启动真实可见窗口，未核验 900×650/1366×768、DPI、鼠标键盘或截图。

限制：本批验证的是隔离实验模式中的程序链，不代表普通模式已开放，也不证明用户任意本机应用都兼容。双目标实跑样例为一项成功、一项快速退出；两项均有独立过程/数据库结论，整体正确为部分结果。新建视觉/交互的真实 Windows 验收未执行。V03B 仍为 UNRESOLVED；FILE-CORE03 仍为 LOCKED。REALUSE02-FIX01 的外部应用生命周期回归通过，但真实用户应用关闭行为与多目标实机体验仍未在 GUI 验收。

## 回退锚点

回退到父 Commit `afc7a611faca265e615c32e428e42b1e268c5730` / Tree `ea72817e3db25c9524b14a86aead4d554fbfbfa2`，即可移除本批 V2 多目标工作空间增量。不得通过回退或清理用户数据的方式处理任何未知运行事实。

---

本报告的代码、测试及证据提交身份以本分支远端最终交付记录为准；最终完整 Commit 与 Tree 在交付消息中给出，以避免报告内容对自身 Git 对象 SHA 产生循环引用。
