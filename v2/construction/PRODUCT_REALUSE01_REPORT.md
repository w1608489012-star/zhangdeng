# PRODUCT-REALUSE01｜工作空间真实启动最小闭环报告

## 结论

**整体：PARTIAL。** 固定无害目标的 V1 启动链已由 Qt Quick 程序性交互实际创建 Windows 进程，并通过独立 SQLite、Windows 进程映像和历史详情核验；但本批没有启动真实可见窗口，也没有由用户在可见页面完成任务，因此不宣称完整真实使用验收通过。

## 来源与边界

- 仓库：`w1608489012-star/zhangdeng`
- 分支：`v2-product-realuse01`
- 施工父 Commit：`f35ebe81bbf6110f8f196247e1a50ac3876e7c90`
- 施工父 Tree：`9c7c5dc8f5e3a90d9b2323c09de0256a09bdedb1`
- 开工时通过 GitHub API 核对分支 HEAD、父 Commit 与 Tree 完全一致。
- 导出工作目录没有 `.git`：原生 Git 状态/提交检查为 **BLOCKED**。本交付通过 GitHub API 创建提交并以预期父 SHA 更新分支；这不是原生 `git push`。
- V1 `main`、`src/`、V1 测试未修改。所有 SQLite、复制后的目标和运行记录都在每次测试专属临时目录；V03B 仍为 `UNRESOLVED`，FILE-CORE03 仍为 `LOCKED`。

## 实际实现

新增独立模式 `--dev-isolated-db --dev-workspace-execution-lab`，与其他实验模式互斥。没有同时提供隔离数据库许可时程序拒绝启动该模式。普通模式不创建启动目标或工作空间执行服务。

模式仅将本批固定目标复制到实验临时目录，并核对二进制 SHA-256、V1 登记的完整路径、规范身份与文件身份。QML 不能传入任意路径；工作空间适配器仅允许一个已保存、启用且绑定该固定目标的版本。未保存草稿、版本变化、目标撤权、文件身份变化及过期/重复确认均阻止授权或启动。

用户确认后复用 V1 `WorkspaceService.approve_launch()`、`execute_launch_request()`、`TaskService`、`PermissionService` 和 `WindowsApplicationLauncher`。V1 Windows 启动器使用 `CreateProcessW`，不通过 Shell 命令字符串启动。执行在非守护工作线程中完成；窗口关闭、导航及临时数据库清理会等待运行结束，并在 UNKNOWN 时保留数据库、拒绝关闭。UNKNOWN 只允许独立只读复核，不自动重试。

测试目标源码 `v2/app/evidence/test_targets/workspace_launch_smoke.cs` 只有等待 10 秒并退出的固定行为；目标二进制 SHA-256：`db374c2e6db8c372bd6393be5fad02c7dede91be960f17f4c61d1b5488540907`。没有网络、文件读写、子进程或其他业务行为。

页面增加固定目标草稿入口、保存、V1 启动预览、单独授权确认、状态、只读恢复，以及既有历史页面回读。预览本身不授权；确认令牌一次性且绑定完整工作空间版本、目标身份和 V1 预览任务。计划取消、请求/执行/核验、失败和 UNKNOWN 使用不同状态。

## 真实进程与数据库证据

在 Python 3.12.4、pytest 7.4.4、PySide6 6.8.3 的隔离环境中，EE01 `product_realuse01` 7 个精确节点通过。Qt Quick 测试采用 `offscreen`，通过工作空间页面控件完成保存、预览、取消、授权、确认；V1 随后真实调用 Windows `CreateProcessW` 启动固定 `.exe`。独立进程查询验证了 PID `19320` 当时仍在运行且映像路径与固定目标一致。进程自然退出后，测试才允许关闭并清理临时资源。

独立 `LocalStore` 回读事实见 [`real-launch-facts.json`](../verification/product-realuse01-evidence/real-launch-facts.json)：同一合成工作空间两条运行记录分别为 `cancelled` 与 `completed`；已确认运行、父任务、目标项、子任务均为 `completed`；记录的可执行路径与登记目标一致；V1 子任务事件包含 `execution_attempt_claimed` 与 `launch_request_completed`；父级 `workspace.launch` 用户确认、子级 `application.launch` 确认及执行门审计均存在；历史详情读回为 `completed`。该证据不包含本机绝对路径。

## RED → GREEN 与回归

原始脱敏日志均保存在 [`product-realuse01-evidence/`](../verification/product-realuse01-evidence/)：

- RED `red-plan-state-*`：3 项失败、2 项 teardown error。目标撤权后状态保持 `stale`，用户取消后执行适配器没有同步为 V1 的 `cancelled`。最小修复让 V1 计划生命周期变化同步清除旧令牌并更新执行状态。
- RED `red-v1-path-contract-*`：2 项失败、2 项 teardown error。回读断言误把 V1 运行项的 `target_path` 当作规范路径；实际 V1 合同持久化登记后的可执行路径，导致真实成功与故障注入失败都被保护性地判为 UNKNOWN。修正为分别核对运行项可执行路径、V1 目标规范身份/文件身份及执行事件。原测试在无法核验时拒绝关闭并保留数据库是正确保护；修正后最终运行没有 teardown 错误。
- GREEN `green-product-verify-*` / `green-product-run-*`：EE01 先收集验证 7 个节点，再运行 **7 passed / 0 failed / 0 error / 0 skipped**，执行 30.312 秒。包含真正启动、独立回读、一次性令牌重放拒绝、UNKNOWN 只读恢复和失败注入路径。
- 既有获准回归 `regression-gui-closure02-*`：验证 15 节点；**15 passed / 0 failed / 0 error / 0 skipped**，执行 13.938 秒，包括工作空间保存/版本和页面交互回归。
- `compileall v2/app`：PASS。
- EE01 原有 1,196 节点身份逐项保留，并增加本批 7 个精确节点，总计 1,203；5 个 `static_only` 范围保持禁止执行。本报告中的 EE01 `baseline_sha=50e7…` 是继承测试入口内部的清单基准标识；本批源代码父 Commit 是上面独立核验的 `f35ebe…`。
- 源码导出目录无 `.git`，故原生 `git diff --check` 不可执行；未将其记为通过。提交文件采用 UTF-8，源码与 JSON 清单经 Python `compileall`/解析及 EE01 校验。

## 验收状态

| 项目 | 状态 | 证据/限制 |
|---|---|---|
| 单一固定目标的保存、预览、明确授权与真实 V1 启动 | PASS（程序性） | 真实 Windows 进程创建，非模拟返回值 |
| 独立任务、运行项、事件、审计及历史回读 | PASS（程序性） | `real-launch-facts.json` 与测试断言 |
| 未保存草稿、旧版本、目标撤权、重复确认阻断 | PASS（程序性） | 7 项精确 EE01 测试 |
| 计划取消、启动故障反馈、UNKNOWN 只读恢复、关闭保护 | PASS（程序性） | 精确测试及 RED/GREEN 日志 |
| 多目标部分成功 | NOT_RUN | 本批固定为单目标，无法产生部分成功；不开放多目标执行 |
| 授权后运行中的用户取消 | NOT_RUN | 未暴露未经核实的中途终止能力；已测试确认前取消计划 |
| Windows 可见窗口、人工鼠标键盘操作、DPI、截图 | NOT_RUN | Offscreen QML 不抵扣真实 GUI 验收 |
| 默认模式/其他实验模式回归 | PARTIAL | 新模式互斥测试通过；既有 GUI-02 15 项回归通过，未运行全量测试 |
| 原生 Git 检查与 `git push` | BLOCKED | 工作目录无 `.git`；使用 GitHub API 提交/分支更新，未称为原生 push |

## 修改文件

- 执行与状态：`v2/app/domain/workspace_execution_lab.py`、`v2/app/domain/plan_preview.py`、`v2/app/domain/workspace_core.py`。
- 隔离模式与桥接：`v2/app/main.py`、`v2/app/shell_bridge.py`、`v2/app/workspace_core_bridge.py`、`v2/app/workspace_execution_bridge.py`。
- 页面与关闭保护：`v2/app/qml/App.qml`、`v2/app/qml/pages/WorkspaceCorePage.qml`。
- 固定目标：`v2/app/evidence/test_targets/workspace_launch_smoke.cs`、`workspace_launch_smoke.exe`。
- 测试与 EE01 白名单：`v2/app/tests/test_product_realuse01.py`、`v2/tools/test_runner.py`、`v2/tools/test_scopes.json`、`v2/tools/approved_nodes.json`。
- 报告与脱敏证据：`v2/construction/PRODUCT_REALUSE01_REPORT.md`、`v2/verification/product-realuse01-evidence/`。

## 距离日常使用的缺口

目前是真实启动“本批固定、短时、合成目标”的隔离验收能力，不是任意真实工作空间执行功能。仍需可见 Windows 人工验收、目标选择与正式权限产品规则、运行中的取消合同、较长运行的恢复体验，以及经过独立安全审查后才可能开放的目标范围。当前不授予真实第三方应用启动、任意路径或多目标执行能力。

## 提交身份说明

GitHub API 交付以施工父 Commit 为单亲提交，分支更新使用预期父 SHA `f35ebe81bbf6110f8f196247e1a50ac3876e7c90`，不合并、不发布。由于报告与源码同属一个 Git tree，报告无法在同一 tree 内引用自身最终 Commit/Tree 哈希；最终 GitHub 回读的完整 Commit 与 Tree SHA 随交付回执提供。回滚锚点为施工父 Commit `f35ebe81bbf6110f8f196247e1a50ac3876e7c90`。
