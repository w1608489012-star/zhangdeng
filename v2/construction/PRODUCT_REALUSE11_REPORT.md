# PRODUCT-REALUSE11 施工报告

日期：2026-11-25  
分支：`v2-product-realuse11`  
施工父提交：`1a1a7d5191c0819115ac5ae1373ed5bda1bf2fe3`  
父 Tree：`96a1fb7fd8e8d1d8394a3ff4e2e89e368f5d32f6`

## 结论

- **规则管理与隔离执行链：程序性 PASS。** 新增的 17 个精确测试、FUNCTION-CLOSURE01/04/05、PRODUCT-REALUSE10 及 EE01 效率烟测均通过。
- **源代码编译：PASS。** Python 3.12.4 下 `compileall -q v2/app` 退出码为 0。
- **可见 Windows GUI：NOT_RUN。** 本批未启动可见窗口；QML 证据来自 EE01 限定的 offscreen 程序测试，不代表真实 GUI 验收。
- **长期运行性能与多时区实机验证：PARTIAL / NOT_RUN。** 获得了短测试耗时及确定性调度证据，没有进行长时间常驻、CPU/内存或多个真实系统时区测量。

## 基线与交付身份

开工时通过 GitHub API 核验 `v2-product-realuse11` 指向指定父提交，且父提交 Tree 与任务书相符。当前工作目录是源码导出目录，没有 `.git` 元数据，因此原生 Git fetch、status、diff、commit、push 与本地 commit/tree 身份检查均为 **BLOCKED**。本批不能将 GitHub API 文件、Tree、Commit、ref 操作称为原生 Git 检出或 push。

EE01 摘要仍把工具基线记为 `50e7e2c20c3f007ee7e25c2bc4f930eda3fcdfe4`；这是导出目录内测试入口的固定基线字段，不是本批产品父提交。测试运行时源身份由 EE01 的已审核精确清单及源文件哈希核验。指定产品基线以 GitHub 远端提交/Tree 回读为准。

功能源码、测试、清单和原始证据提交：Commit `7c7d4519dd4cc3b4d0a26eeea9554062c4aec1c4`，Tree `706bf0a139f72d642d0696208b78fcec7301304c`，父 Commit 为指定基线。报告作为该交付的后续文档提交；最终分支头身份以报告提交后的 GitHub 回读为准。

## 实际实现

本批将规则配置接入 REALUSE04 的持久化 `LocalStore` 会话，没有建立第二套规则库或任务队列。

- 规则适配器保留 V1 `AutomationRuleService` 的定义校验、版本、启停、授权、手动运行与历史接口，增加多规则搜索、分类、复制和持久会话状态。重启恢复配置，但撤销此前会话的总开关及单条规则确认；不恢复可执行令牌。
- 新的窄调度适配器复用 V1 `process_due_schedules()`、本地 occurrence 计算、迟到/错过判断、去重状态、协调准入、`claim_next()`、`begin_action()` / V1 执行动作和真实活动/事件读取。V2 在 V1 的派发边界重新校验规则身份、版本、定义、授权范围及本批动作白名单，并对隔离数据库安装/核对约束触发器。
- 应用内 Qt 定时唤醒只在显式模式及本次会话授权有效时活动；实际处理在有生命周期保护的工作线程中运行。关闭时停止新唤醒；在工作线程仍活动或结果未决时拒绝关闭和提前释放数据库。历史/活动浏览只读。
- QML 增加规则搜索、分类、复制与手动/一次性/每日/每周配置和状态反馈；明确提醒授权后会在掌灯运行期间自动执行。既有单次日程适配器获得兼容性修正，日期输入默认可见；该修正没有增加执行能力。

主要变更源码：

| 文件 | SHA-256 |
| --- | --- |
| `v2/app/domain/automation_rule_lab.py` | `05428938ade7be1a334c77d8d60da3437faaf74c9af0e2336d6bee70e1e0fa3f` |
| `v2/app/domain/automation_persistent_lab.py` | `48a54f641e4adfbc00afac72ca765946e0d38b1cb80a960129bf872828181a58` |
| `v2/app/domain/automation_persistent_schedule.py` | `7a4a808e0c6b153d098f0ced012a10e2a052fd62b039fb5363c929388446470a` |
| `v2/app/domain/automation_once_schedule_lab.py` | `0cb6a5538eefa1abe856a47b877130b96d2f737b453b0fe5bf56629dc24e3b61` |
| `v2/app/automation_rule_bridge.py` | `df4166019811fdaf243c776754efa87cda40c78e1d6c277bea8d0a4b5725f850` |
| `v2/app/main.py` | `ab4ae4a8c96472ded95ed33fa0d69557690112b28e2d75cf633320ce3e185e74` |
| `v2/app/qml/pages/AutomationPage.qml` | `397897c1c1e0016698a65a8ab814671ed849b9973a5bfaa9efe90bc20bbdb4f7` |
| `v2/app/tests/test_product_realuse11.py` | `00d51e28d68eeb31a4659b4971992fa7cf926e182177dd586feba728f56c9ed2` |
| `v2/tools/test_runner.py` | `47cd5cf7bea19dd96423ca2dc1b99cd411c5df6055180ef3c24c9952c979be24` |
| `v2/tools/tests/test_test_runner.py` | `f439e0d98af810e7e55ada98af0049e462e660bd748503125527cc22b3bf5696` |
| `v2/tools/test_scopes.json` | `8e29c0ea05c29ab499696123437666264f63dbfb823d39c30ebaaf18800326c7` |
| `v2/tools/approved_nodes.json` | `2a705e59e3c86fc2d224b2c5f25a1a9bb6c9cc45e9e5e0d24ab346e2a0683066` |

未修改 V1 `src/`、V1 原有测试或 `main`。

## 模式、动作和授权边界

持久化日程许可为 `--dev-automation-schedule`，必须同时提供：

`--dev-isolated-db --dev-workspace-user-app-lab --dev-app-workspace-persistent --dev-automation-lab --dev-automation-manual-run --dev-automation-schedule`

少任一参数均拒绝启动；与旧的独立 `--dev-automation-once-schedule` 互斥。普通模式和仅 `--dev-automation-lab` 的配置模式不启用调度器。

新增自动化执行范围仍严格限制为 V1 已支持且本批测试验证的 `manual`、`schedule/once`、`schedule/daily`、`schedule/weekly`，以及本地动作 `record_event`、`diagnostic_summary`。新建规则默认停用。总开关、单条规则与动作范围权限相互独立；启用确认绑定版本与定义。动作不包含任意脚本、Shell、文件修改、应用启动或工作流运行。外部副作用仍必须走已有模块的独立授权合同；本批没有为自动化提供绕过入口。

## V1 调度合同与事实核验

- V1 负责本机时间 occurrence、日程去重、20 秒迟到宽限、运行状态转换、协调准入与执行历史。本批测试在隔离 SQLite 中通过真实 V1 服务执行，使用冻结时钟覆盖一次性、每日和每周 occurrence。
- 测试核对独立 SQLite 中规则版本/禁用与授权状态、运行记录、V1 事件、活动、调度 occurrence 去重状态；已完成结果要求事实相互吻合。
- 超过 V1 迟到宽限的计划按错过处理，不补执行；重复唤醒不重复生成运行。规则软删除后可以创建同名的新身份，旧记录不恢复为有效规则。
- 时区签名变化会使本会话日程确认失效并停止派发；跨会话不会恢复旧授权。应用关闭时不运行后台调度，也不自动补执行关闭期间错过的计划。
- 写入提交后响应丢失时，适配器以独立只读数据库事实锚点恢复唯一 occurrence；无法唯一核实时保留 UNKNOWN，阻断新写入、重放及关闭。
- 运行器活跃、锁/资源状态未决或数据库事实不明时，不报告完成，不提前删除/关闭其依赖的资源。

夏令时不存在时刻、系统时钟和时区变化的具体行为沿用当前 V1 合同；本批用确定性时钟和时区签名变化测试，没有在多个真实 Windows 时区/DST 边界上实测，不能据此宣称覆盖所有系统时区。

## RED → GREEN 与回归

隔离环境：Python 3.12.4、pytest 7.4.4、PySide6 6.8.3，Qt offscreen，EE01 安全插件及精确节点入口。为避免 Windows 临时路径影响既有 WorkerFileLock 回归，测试临时目录使用短路径 `D:\codex\p11tmp`；未修改 V1。

| 范围 | 最终验证 | 最终执行 | 结果 |
| --- | --- | --- | --- |
| `product_realuse11` | `20261125T035753569827Z`：17节点 VERIFIED | `20261125T035801762471Z`：17 passed，0 failed/error/skip，4.375s | PASS |
| `function_closure05` | `20261125T035709647435Z`：15节点 VERIFIED | `20261125T035715753571Z`：15 passed，0 failed/error/skip，6.234s | PASS |
| `function_closure04` | `20261125T035728271336Z`：18节点 VERIFIED | `20261125T035735478170Z`：18 passed，0 failed/error/skip，4.156s | PASS |
| `function_closure01` | `20261125T035813246680Z`：12节点 VERIFIED | `20261125T035819140341Z`：12 passed，0 failed/error/skip，2.719s | PASS |
| `product_realuse10` | `20261125T035828218387Z`：10节点 VERIFIED | `20261125T035834499433Z`：10 passed，0 failed/error/skip，1.578s | PASS |
| `efficiency_smoke` | `20261125T040208806520Z`：15节点 VERIFIED | `20261125T040214819921Z`：15 passed，0 failed/error/skip，0.875s | PASS |

合计 87 个获准节点通过。上述不等于 V2 全量回归；五个 `static_only` 范围 `v2_full`、`knowledge`、`app_security`、`v1_safe`、`v09_safe` 未执行且仍锁定。

失败证据保留：

- `20261125T031430823452Z`：首次新范围 RED，1 passed、15 error；适配器继承初始化写入 `schedule_mode_enabled` 属性，但旧单次日程子类没有 setter。
- `20261125T035346543089Z`：新增兼容回归 RED，16 passed、1 failed，精确失败为旧单次日程适配器的初始化合同。
- `20261125T034919605635Z`：FUNCTION-CLOSURE04 关联回归早期 RED，8 passed、10 failed、8 error；包括既有排队恢复/teardown 无法完成。未归因成 V1 缺陷，随后在短测试临时路径下同范围全绿。
- `20261125T035426758682Z`：FUNCTION-CLOSURE05 早期 RED，9 passed、6 failed、4 error，包含活动调度关闭断言及 QML 可见性问题。
- `20261125T035520882683Z`：第二轮 QML RED，13 passed、2 failed，分别暴露时区说明与单次日程日期字段的界面合同不一致。

修复后将兼容写入显式落到单次日程适配器，并让旧日期字段由默认一次性草稿状态驱动显示；同一导航/保存/调度服务合同未被绕过。以上 RED 原始日志没有覆盖或删除，后续相关范围重新收集并通过。

全部最终 EE01 `collect.log`、`run.log`、`summary.json` 与 RED 文件保留在 `v2/tools/evidence/`。原生 `git diff --check` 因无 `.git` 元数据无法执行；未将自制文本扫描冒称为该检查。

## EE01 清单完整性

对工作区保存的基线清单与本批清单做逐项、有序比较：父清单 **1,292** 个批准节点全部保持不变；仅新增 `product_realuse11` 的 **17** 个精确节点，总计 **1,309**。五个静态范围仍标记 `static_only`，未执行。清单以 UTF-8 JSON 解析成功。

已在实现提交和报告提交后的 GitHub 分支头 `4ebb7215c02bb7c573e5c4704cfadd79a9b94895`（Tree `64a01f5835444e48f5bc8f17cffe7a20ae156593`）完成远端回读：递归 Tree 未截断；本批58个目标路径均存在且其 blob SHA 与写入对象一致。远端 `approved_nodes.json` 与 `test_scopes.json` 均完整 UTF-8 解码并解析为 JSON。将远端清单与指定父提交文件逐数组、逐顺序比较，1,292 个旧节点完全相同；新增范围17项；总计1,309项；五个静态范围仍是 `static_only`。远端报告 Blob SHA 为 `fe92b8e1ad7ca12b27f7912b98d71f7cff9b0616`。随后仅再更新本报告的远端核验说明；其最终报告 Blob、Commit 和 Tree 将在最终交付回读中核验。

## 性能、GUI 与剩余边界

- 本批程序专项单次执行 4.375 秒；FC05/04/01、REALUSE10、效率烟测各自耗时见上表。这些是小规模测试耗时，不是长期生产性能结论。
- 多规则并存、V1 occurrence 去重、错过任务、会话授权失效、worker 关闭保护及未知结果恢复有确定性测试证据。长期调度唤醒频率、空闲 CPU/内存、长时间数据库增长及多小时稳定性 **NOT_RUN**。
- Windows 可见窗口、DPI、鼠标/键盘和真实墙钟到点验收 **NOT_RUN**；offscreen QML 测试仅作程序证据。
- 实际自动化范围仍限于本批两类本地动作。V1/产品原设计中没有在此批验证或接入的其他条件、动作及外部模块调用，不宣称完成。关闭软件期间没有后台调度保障。
- V03B 继续 `UNRESOLVED`；FILE-CORE03 继续 `LOCKED`。未合并、未发布。

## 变更路径

源码、QML、测试（包括 `test_test_runner.py` 的精确范围守卫回归）、EE01 清单与原始证据已进入上述实现提交；本报告作为其子提交进入同一分支。由于本工作目录没有原生 Git 元数据，使用 GitHub API 创建 Commit/Tree 并以预期 SHA 更新分支引用；这不是原生 Git push。报告最终 Commit/Tree 与 Blob 将在报告提交后从 GitHub 回读，并由交付回执给出最终分支 SHA。
