# PRODUCT-REALUSE04｜应用工作空间持久化与重启复用报告

## 交付结论

**总体状态：PARTIAL。** V2 显式持久化实验模式可将两个合成应用及其工作空间跨会话、跨新进程保存和读取；重新打开时不会自动启动应用，应用身份与权限会重新核验，旧会话确认不会复用。之后通过 V1 工作空间执行链，确认能为两个固定、无害的仓库测试程序创建进程，并由隔离 SQLite 回读逐项目记录。

程序创建事实得到验证，但本轮测试程序很快正常退出。V1 因无法证明它们仍在运行，将每项记录为 `failed`、整体记录为 `partial_failure`，而不是成功。本报告不把短暂进程创建描述成持续运行成功，也不把本轮程序性测试等同于真实用户应用验收。

## 基线与边界

- 仓库：`w1608489012-star/zhangdeng`
- 交付分支：`v2-product-realuse04`
- 父 Commit：`909d9b5cab178962897ac97a239dbc41fc7af8e9`
- 父 Tree：`cfd1be9c16ee5f5306b82ef92140b79b4a789b47`
- 回退锚点：上述父 Commit。
- 交付 Commit/Tree：以本报告所在的远端分支头提交元数据为准；准确完整 SHA 随交付回报，并从 GitHub 分支及提交对象回读核验。

本工作区是没有 `.git` 元数据的导出目录。原生 Git checkout、`git diff --check` 与原生 `git push` 均为 **BLOCKED**。交付使用已授权 GitHub Git 对象接口创建提交并更新指定分支；不会称其为原生 Git push。V1 `main`、`src/` 及原有 V1 测试未修改。本批未访问真实用户数据库或个人文件，未启动用户安装的应用，没有开放自动化。

## 实际实现

1. 新增 `--dev-app-workspace-persistent`。只有同时提供 `--dev-isolated-db --dev-workspace-user-app-lab` 才接受；与其他互斥实验模式组合会拒绝启动。未指定时默认演示和旧临时实验模式保持原行为。
2. 独立数据位置为当前 Windows 用户的 `%LOCALAPPDATA%\ZhangdengV2-Lab\product-realuse04\workspace.sqlite3`。使用 V1 `LocalStore` 的单一数据库和既有应用、工作空间、权限、任务、历史及审计表；没有另建业务数据库。
3. 新增只用于隔离模式所有权标识的窄 V2 标记表，并在同库保留用户明确登记目标与工作空间的绑定关系。目录与数据库检查拒绝 UNC/穿越/重解析组件，核验所有者与 ACL、可写性、SQLite `quick_check`、V1 schema 版本、V2 标记及其绑定工作空间。打开旧库前先只读预检；损坏、标记不符或版本不兼容时拒绝接管，不执行迁移、清空或覆盖。
4. 启动时仅恢复已登记目标，重新校验规范身份、文件指纹和 V1 权限事实。文件缺失、替换或撤权会标为不可用/未授权。不会恢复旧确认令牌、执行中的内存标记或临时授权，也不会自动创建新运行。
5. 持久模式正常关闭仅释放单实例锁并关闭数据库，不删用户保存的数据；旧临时实验仍清理其自有临时目录。工作空间页面只增加模式和数据状态说明，没有整体重设计。
6. 已存在的任务/运行事实以只读方式恢复。无法核实的旧运行仍为 UNKNOWN，阻止新计划和不安全退出；仅独立只读复核能解除阻断。关闭掌灯不会向外部应用发送终止指令。

## 真实验证事实

专项测试使用专门注入的临时 LocalAppData 目录、临时 SQLite、合成目标和仓库内固定测试程序。

- 会话 A 创建并保存含两个不同合成应用的工作空间，检查目标顺序、版本及授权事实；关闭后数据库仍存在。
- 会话 B 在同一隔离目录重开，读取相同工作空间 ID、版本和目标顺序。删除/重复播种未发生。
- 独立 Python 子进程再次打开相同数据目录，读到两个目标、工作空间版本和空运行历史；子进程仅查询，没有启动目标。
- 替换一个合成文件后身份/指纹复核将其标为不可用且阻止预览；撤销另一个目标权限后，重开仍显示未授权，不能依赖旧会话授权。
- 重新打开后必须重新生成 V1 预览并获取新的一次性确认，旧令牌不能继续使用。通过 V1 执行服务启动两个固定 quick-exit 测试程序；独立 SQLite 回读到一个整体运行、两个按顺序排列的目标结果，每项 `request_submitted=1`、`process_confirmed_running=0`。适配器观察到两项进程均已创建，随后各以退出码 0 结束；V1 状态因没有持续运行确认而如实为两项 `failed`、整体 `partial_failure`。因此，**进程创建 PASS；持续运行结果 NOT_ESTABLISHED**，不宣称应用仍运行或启动后正常工作。
- 注入损坏数据库及未知 `user_version`，两种情况均在接管写入前拒绝，原始数据库字节保持不变。
- 路径穿越和模拟重解析组件被拒绝。既有临时实验模式关闭后仍删除其临时资源。
- 写入未决历史时恢复为 UNKNOWN，拒绝新预览且不重放原运行。

## RED / GREEN 与测试

运行环境：隔离 Python 3.12.4、pytest 7.4.4、PySide6 6.8.3；所有自动化均通过 EE01 `v2/tools/test_runner.py` 命名入口，Qt 为 offscreen。offscreen 结果不代表可见 GUI 验收。

| 范围及证据 ID（UTC） | 结果 | 说明 |
|---|---:|---|
| `product_realuse04` `20261124T040748028451Z` | RED：1 PASS / 7 FAIL | 新持久化链尚不存在，首次回归真实揭示缺口。保留原始收集、运行和 JSON 摘要。 |
| `product_realuse04` `20261124T050412792536Z` | 9 PASS / 1 ERROR | 新增不支持 schema 保持字节测试后，teardown 发现测试夹具的 SQLite 连接只退出事务上下文、未显式关闭，Windows 因文件占用报 WinError 32。该失败运行留下的一个隔离夹具目录在核对目录边界及无重解析点后清除。 |
| `product_realuse04` `20261124T050622527213Z` | GREEN：9 PASS / 0 FAIL / 0 ERROR / 0 SKIP | 夹具改为显式关闭连接后通过；未删除、忽略或减弱失败断言，最终通过运行未留下临时夹具目录。 |
| `efficiency_smoke` `20261124T050751277480Z` | 15 PASS / 0 FAIL / 0 ERROR / 0 SKIP | EE01 安全入口和来源守卫烟测。 |
| `product_realuse01` `20261124T044239805830Z` | 7 PASS | 原单目标链回归。 |
| `product_realuse02` `20261124T044316150496Z` | 8 PASS | 登记及单应用回归。 |
| `product_realuse02_fix01` `20261124T044403638943Z` | 6 PASS | 进程生命周期与关闭保护回归。 |
| `product_realuse03` `20261124T044605085560Z` | 9 PASS | 多目标顺序与逐项结果回归。 |

REALUSE01—03/FIX01 回归发生在最后一项只改测试连接关闭方式之前；当时业务源码已是本次测试的同一版本。当前重跑的 `efficiency_smoke` 与新专项均通过。父清单 1,226 个节点按完整节点数组逐项比对保留；新增 `product_realuse04` 9 个精确节点，当前总计 1,235 个。证据 `v2/tools/evidence/PRODUCT_REALUSE04_NODE_INHERITANCE_AUDIT.json` 记录父 inventory Git blob、父 scope 数及逐项保持结果。五个 `static_only` 范围仍为 `static_only`，未执行。

已对本批 Python 文件进行内存编译，共 11 个文件，语法通过；对本批文本文件做了尾随空白检查，未发现问题。原生 `git diff --check` 因没有 `.git` 元数据保持 BLOCKED。

## 验收状态

| 项目 | 状态 | 依据/边界 |
|---|---|---|
| 隔离多应用及工作空间跨会话持久化 | PASS | 专项测试 + 同一目录重建会话回读。 |
| 独立新进程重启读取且不启动应用 | PASS | 经审核的固定子进程只读辅助脚本和 SQLite 事实。 |
| 恢复后的身份/权限重新核验 | PASS | 替换合成文件、撤权后拒绝旧状态。 |
| 重新预览、重新确认及 V1 进程创建 | PASS（仅合成目标进程创建事实） | 一次性预览与确认、实际 OS 进程创建、V1 运行/事件及 SQLite 项事实。 |
| 两目标持续运行或真实用户应用行为 | NOT_RUN | 固定 quick-exit 测试程序已退出；未启动用户安装应用。 |
| 损坏/未知版本保护、UNKNOWN 防重放 | PASS | 只读预检拒绝、字节保持，未知运行阻止新写入。 |
| 持久库关闭后保留、临时实验清理 | PASS | 独立测试数据目录中的真实文件事实。 |
| Windows 可见 GUI、鼠标键盘、DPI 和截图 | NOT_RUN | 本批只运行程序性 offscreen 测试。 |
| 原生 Git fetch/checkout/diff/push | BLOCKED | 导出工作目录不含 `.git`；远端更新由 GitHub Git 对象 API 完成并会回读核对。 |
| V03B / FILE-CORE03 | UNRESOLVED / LOCKED | 保留既有状态，本批未触碰。 |

## MMLR 与剩余限制

- **Model — PASS（程序性）**：使用同一 V1 LocalStore 数据库，身份、版本、权限、持久化与未知状态都有隔离 SQLite 断言。
- **Material — PARTIAL**：只增加持久化状态提示，未进行全页面视觉、窄窗口或跨 DPI 收口。
- **Lighting — PASS（程序性）**：身份失效、未授权、持久库不可用及 UNKNOWN 均有阻断状态；没有把进程创建伪报为仍在运行。
- **Rendering — NOT_RUN**：未启动可见 Windows GUI，无真实窗口截图。

持久模式当前是显式本地验证模式，不代表已完成正式日常使用认证。仍需单独进行真实 Windows 可见界面与本机用户选择应用验收，并确认真实应用在该系统上的启动/持续运行反馈。没有经过这些验收前，不应将测试目标结果外推到任意用户程序。没有任何数据迁移、后台自启动或自动恢复执行。

## 本批文件与证据

本分支只纳入与 REALUSE04 相关的 V2 代码、EE01 精确范围及必要报告/脱敏日志；不纳入 V1 `src/` 修改。关键路径：

- `v2/app/domain/persistent_app_workspace.py`
- `v2/app/domain/user_application_workspace_lab.py`
- `v2/app/domain/workspace_execution_lab.py`
- `v2/app/workspace_core_bridge.py`
- `v2/app/main.py`、`v2/app/shell_bridge.py`、`v2/app/qml/pages/WorkspaceCorePage.qml`
- `v2/app/tests/test_product_realuse04.py`
- `v2/app/evidence/knowledge_core02_children/product_realuse04_reopen.py`
- `v2/app/evidence/knowledge_core02_test_safety.py`、`v2/app/tests/test_knowledge_core02_safety.py`
- `v2/tools/test_runner.py`、`v2/tools/test_scopes.json`、`v2/tools/approved_nodes.json`
- `v2/tools/evidence/PRODUCT_REALUSE04_NODE_INHERITANCE_AUDIT.json` 及表中列出的脱敏 EE01 原始证据。

本次 8 组运行的收集日志、原始 pytest 输出及 JSON 摘要以运行 ID 保存在 `v2/tools/evidence/product-realuse04-submitted/`。提交副本已脱敏本机路径和环境位置，保留失败节点、异常原因、计数、退出码及 RED/GREEN 事实；本机原始日志不上传。最终远端完整 Commit、Tree、分支 HEAD、变更文件清单和 blob 核验结果以交付回报中从 GitHub 回读的值为准。
