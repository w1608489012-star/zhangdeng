# PRODUCT-REALUSE02 施工报告

## 结论

**总体：PARTIAL。** 已在显式隔离模式中接通“用户选择单个本机 `.exe` → V1 登记与身份复核 → 加入并保存工作空间 → 单独授权 → V1 启动预览与确认 → V1 创建真实进程 → 独立 SQLite 与进程映像回读”。自动化端到端验证使用仓库提供的无害 smoke executable 副本，没有启动用户安装的软件。真实用户应用的可见窗口操作及日常模式验收仍为 `NOT_RUN`。

本报告引用的源码及证据提交：`e71e0e62215805771ab6ad8759976ffb2f81fe08`；Tree：`670ad829afc99454dafcb70c4999ee4816c49af7`。该提交以指定父提交为唯一父节点。报告文件随后作为独立子提交加入同一分支；最终分支头以交付时远端核验结果为准。

## 基线与提交方式

- 分支：`v2-product-realuse02`
- 父 Commit：`def5fac55c8acdc8f6897df909061ec2cb9e33f7`
- 父 Tree：`60023b0103b1b66a187b07e70c1f4cc151284721`
- 施工前已从 GitHub 核对分支头、父提交及父 Tree。
- 工作目录是导出源码目录，没有 `.git` 元数据；原生 Git 状态、`git diff --check` 和 `git push` 因此为 `BLOCKED`。源码与证据通过 GitHub API 创建提交，并用 `expected_sha=def5fac...`、`force=false` 更新目标分支；远端返回成功。没有强推或覆盖其他分支。

## 已实现

1. 新增隔离模式 `--dev-isolated-db --dev-workspace-user-app-lab`，依赖隔离数据库并与其他实验模式互斥。默认模式不初始化用户应用登记适配器。
2. 工作空间页提供系统文件选择器，只接受用户明确选择的本机 `.exe`；不扫描磁盘，不接受 UNC/网络路径、快捷方式、脚本或命令行参数。界面只显示所选文件名，不把绝对路径传给 QML。
3. 通过 V1 `TaskService.register_application()` 登记，并复核规范路径、Windows 文件身份和 SHA-256。V1 登记合同可能产生初始授权；适配层立即撤至禁用/无授权状态，独立读取目标和审计事实，只有验证无授权后才向用户开放后续操作。
4. 用户明确确认后才单独授予目标权限。登记、加入工作空间、保存、授权是不同操作；保存使用现有 `WorkspaceEditor`，不另建工作空间服务或权限表。
5. 复用 V1 `WorkspaceService.prepare_launch()` 计划预览和 `execute_launch_request()` 执行入口。启动确认绑定工作空间版本、目标身份、内容指纹和授权审计周期；撤权后重新授权也不会复活旧令牌。启动线程在 V1 执行期间固定所选文件句柄并复核内容指纹，避免确认后替换文件。
6. 结果只在独立 `LocalStore` 读回任务、运行项、目标身份、V1 事件及精确权限审计，并核对操作系统进程 ID 与映像路径。进程创建被核验不等同于应用已完全加载。未知结果不自动重试，并保留关闭阻断。
7. `WorkspaceCorePage.qml` 按固定 smoke 实验与用户自选应用实验显示不同说明；修正执行中状态文案，避免把所选应用称为固定目标。

## 自动化证据

环境：Windows Python 3.12.4、pytest 7.4.4、PySide6 6.8.3。所有测试通过 EE01 命名入口及其安全插件执行，Qt 为 offscreen；未运行五个 `static_only` 范围。

| 验证 | 结果 | 说明 |
|---|---|---|
| `verify product_realuse02` | VERIFIED，8 节点 | 收集集合、来源哈希与执行清单通过 |
| `run product_realuse02` | PASS，8/8，0 fail/skip/error | 40.937 秒；最终日志及摘要在 `v2/verification/product-realuse02-evidence/` |
| `verify product_realuse01` | VERIFIED，7 节点 | 共享 V1 工作空间启动链回归 |
| `run product_realuse01` | PASS，7/7，0 fail/skip/error | 29.875 秒 |
| `compileall -q v2/app` | PASS | 本批应用 Python 源码编译检查 |
| 文本改动空白扫描 | PASS | 10 个源码/清单文本文件，无行尾空格或冲突标记；原生 `git diff --check` 因无 `.git` 为 BLOCKED |
| Windows 可见 GUI | NOT_RUN | 未打开真实界面，不以 offscreen 结果替代 |

RED/GREEN 记录保存在证据目录：初始 RED 为 0/8，准确暴露新模式参数与隔离桥接尚不存在；迭代中的 4/8 和 7/8 失败也保留。修复包括让编辑器状态与 V1 已禁用目标事实一致、授权回读后重新加载工作空间，以及把 smoke 进程验收等待上限提高到覆盖实际 V1 资源预检耗时。一次来源哈希预检曾在测试启动前 BLOCKED；更新受影响源码哈希后重新执行 verify 和 run，失败尝试没有运行测试。

自动化真实进程验收选择的是隔离临时目录中的 `selected-safe-test.exe`，它是仓库 `workspace_launch_smoke.exe` 的副本。测试通过 V1 启动链创建了操作系统进程，并验证进程映像路径与目标匹配。SQLite 检查确认：登记后目标为禁用且无 `app.launch` 授权；保存后工作空间版本为 2、只有一个应用目标；预览后只有一个 V1 workspace run；重复确认不增加运行；完成后独立 Store 读回该 run 为 completed、恰有一个运行项、授权审计至少 4 条，并且历史对应目标工作空间。适配器的结果核验还要求父/子任务、运行、执行事件、完成事件及父子权限审计满足 V1 合同。

## 安全与范围结果

- `approved_nodes.json` 的 GitHub 父 Blob 为 `3cce6015b8669078c4efd9d91e9d123052a5fb57`。与本地清单按节点身份逐项对照：父版 19 个 scope、1,203 个批准节点零差异；本批新增 `product_realuse02` 的 8 个精确节点，当前共 1,211 个。
- 当前 `approved_nodes.json` SHA-256：`7eface3c09c3cfd1d9e8d07d9b05775e552ab3c00bc27c6520c9ed43e6481a11`；EE01 catalog SHA-256：`a7b20b792c10329a9af4ac1b826db75607357ae6c7924de5d2397b6c61481b6d`；runner canonical SHA-256：`2dad71eef46f434121ad47e9a8b550f614e7c17219a650b4a612ac3ecbd0c312`。
- 本批只提交 V2 应用源码、测试、EE01 清单及脱敏证据，没有提交 V1 `src/`、V1 测试或正式数据修改。没有启动任何用户安装的应用。
- V03B 仍为 `UNRESOLVED`；FILE-CORE03 仍为 `LOCKED`。

## 修改路径

- 新增：`v2/app/domain/user_application_workspace_lab.py`、`v2/app/user_application_workspace_bridge.py`、`v2/app/tests/test_product_realuse02.py`。
- 修改：`v2/app/main.py`、`v2/app/workspace_core_bridge.py`、`v2/app/domain/workspace_execution_lab.py`、`v2/app/qml/pages/WorkspaceCorePage.qml`、`v2/tools/test_runner.py`、`v2/tools/test_scopes.json`、`v2/tools/approved_nodes.json`。
- 新增脱敏 RED/GREEN、预检和节点清单对照证据：`v2/verification/product-realuse02-evidence/`。

## 尚未完成与限制

- 用户自己选择的第三方应用未在本批运行；其安全登记、权限、文件替换和真实启动闭环仍待人工在隔离实验模式确认。应用启动后自身可能读取或写入其数据，本批没有验证应用的内部行为。
- 真实 Qt 可见窗口、鼠标键盘、窗口尺寸、关闭与 DPI 验收均为 `NOT_RUN`。
- 用户自选目标的 UNKNOWN 响应丢失与失败注入没有在本批单独覆盖；沿用的固定 smoke 共享启动路径完成 REALUSE01 的 7 项回归，但这不替代针对任意用户应用的故障验收。
- 当前入口仍限于显式开发实验参数，不是默认模式，也不是正式安装版本。

因此，源码具备用户自选单个 `.exe` 的隔离登记、授权与 V1 启动能力；但没有真实用户应用可见验收，整体维持 PARTIAL，不能宣称正式日常使用已验收。

## MMLR 简述

- **Model：PASS（隔离 smoke 链）/ PARTIAL（用户应用本体未验）**：V1 服务、单目标身份、权限与数据库回读接线。
- **Material：PARTIAL**：沿用现有微光页面作必要增量，未做可见界面检查。
- **Lighting：PARTIAL**：登记、授权、启动与 UNKNOWN 文案/状态区分已接线；真实交互仍未验。
- **Rendering：NOT_RUN**：无真实窗口截图或人工操作证据。

## 回退锚点

若总控决定回退，本批源码/证据提交之前的精确状态为父 Commit `def5fac55c8acdc8f6897df909061ec2cb9e33f7` / Tree `60023b0103b1b66a187b07e70c1f4cc151284721`。本分支未合并其他施工分支。

