# PRODUCT-REALUSE08｜个人技能与模板真实使用闭环报告

## 交付身份与结论

- 仓库：`w1608489012-star/zhangdeng`
- 分支：`v2-product-realuse08`
- 施工父 Commit：`95864beed3153e868faea56e0eb156752e687dff`
- 父 Tree：`9f42837d77ed42c475854932845512d6b497ca68`
- 源码、测试、证据及报告初版提交：`b604c1be02f706ae235088ee575e35a3b27b7ecd`
- 该提交 Tree：`2b06ff81d78fa202555f5cd0cc2043406b7c9c0e`
- 回退锚点：上述父 Commit；本批不改 V1、不合并、不发布。
- **程序性验收：PASS（限本报告列出的隔离测试范围）。真实 Windows 可见 GUI：NOT_RUN。**
- 本地来源是无 `.git` 元数据的导出目录；原生 Git checkout、`git diff --check` 和 `git push` 为 **BLOCKED**。提交通过已连接的 GitHub API 建立独立分支并在提交后远端回读；不称作原生 Git push。

## 实际完成

1. **技能卡持久化与管理**：在 REALUSE04 持久应用/工作空间会话中接入 V1 `PersonalSkillTemplateService` / `PersonalSkillTemplateStore`。现有 V1 模板格式和保存保护保留；V2 侧车仅保存工作空间绑定摘要，并限制路径、大小及损坏状态。支持创建、编辑、复制、启停、确认删除及重新创建会话后的回读。页面增加名称搜索、类型分类和排序。
2. **真实工作空间绑定**：技能卡绑定到已持久保存的工作空间，不把临时选择当作永久绑定。调用前重新核验技能卡身份/版本、工作空间完整 ID/版本、目标摘要、应用身份与授权。预览与确认连接既有 `WorkspaceExecutionLabAdapter` 和 V1 `WorkspaceService`；一次性确认重复提交被拒绝。取消预览保留 V1 计划/取消事实，并核验没有运行目标。
3. **受控真实执行证据**：自动化只启动仓库内固定、哈希固定的无害测试 EXE `workspace_launch_smoke.exe`，不启动用户安装的软件。测试从新会话恢复已启用技能卡，走 V1 工作空间预览及执行链；进程创建与运行事实、`workspace_runs` 和 `workspace_run_items` 的目标、完成状态、提交及进程核验字段均独立回读一致。合成程序自行退出，掌灯不终止它。此为隔离测试程序事实，不代表用户真实应用已验收。
4. **工作流模板**：保留两种固定 V1 模板路径。用户可以保存、编辑、复制模板并生成 V1 工作流配置；新配置必须为 `version=1`、`enabled=False`、`authorized_version=NULL`，且 `workflow_runs=0`。没有接入统一会话的工作流运行仍未开放；不将生成配置说成工作流运行。
5. **目录和权限状态**：既有通用技能目录仍为只读内置声明目录，展示来源、声明权限、启用状态与执行资格；个人技能卡单独管理。技能启用不授予执行权限，工作流配置也不自动取得执行资格。目标撤权、工作空间版本变化和身份不匹配会使调用拒绝。
6. **同会话接线**：新增个人技能能力必须显式使用 `--dev-personal-skill-lab`，并依赖 `--dev-isolated-db --dev-workspace-user-app-lab --dev-app-workspace-persistent`；缺少依赖时启动配置被拒绝。REALUSE04 持久会话同时初始化既有目录注册与文件搜索；再明确启用 `--dev-knowledge-lab` 时，可使用独立私人资料库连接。主业务、私人资料库及技能模板文件仍保持各自的数据边界。本批未运行全模块 GUI 联合验收，不能把能力接线等同于全组合实机验收。

## RED → GREEN

- 首个有效专项 RED：`20261124T123328790332Z`，9 节点中 2 通过、7 失败。V1 `create_card()` 已提交记录，但刷新阶段把 `sqlite3.Row` 当成位置序列处理，适配器误报“原有配置保持不变”；只读数据库已显示卡片存在。
- 最小修复：工作空间目标摘要读取同时支持 `sqlite3.Row` 的具名列与原序列形式；并区分 V1 已提交后侧车/刷新失败与业务写入未提交，避免错误描述及盲目重试。
- 后续 RED `20261124T123447980429Z` / `123836226051Z` 揭示确认令牌重复回调、撤权测试状态、QML 对象释放/临时文件清理和排序测试时间精度问题。修复只限本功能链；无 UNKNOWN 放行，无清理断言删除。
- 既有 Core01 回归 RED `20261124T124607889280Z` 暴露旧令牌处理改变了 UNKNOWN 只读恢复契约。修复后保留未知/阻断优先检查，再拒绝过期或重复令牌。
- 最终专项 GREEN：`20261124T124043729022Z`，9/9 PASS、0 FAIL、0 ERROR、0 SKIP。Core01、Core02 与关联回归见下表。

## EE01 测试与证据

测试环境：隔离 Python 3.12.4、pytest 7.4.4、PySide6 6.8.3；QML 为 offscreen 程序交互。每个数据库和应用目录由测试临时夹具创建。所有执行均先经 EE01 `verify`，再由命名 `run`；不运行五个 `static_only` 范围。

| 命名范围 | 最终运行 | 结果 |
|---|---|---|
| `product_realuse08` | `20261124T124043729022Z` | PASS：9/9 |
| `skill_core01` | `20261124T124707920604Z` | 19 PASS、1 项既有 Windows symlink SKIP；0 FAIL / ERROR |
| `skill_core02` | `20261124T124734043709Z` | PASS：21/21 |
| `product_realuse01` | `20261124T124840731413Z` | PASS：7/7 |
| `product_realuse02` | `20261124T124914938579Z` | PASS：8/8 |
| `product_realuse02_fix01` | `20261124T125015713345Z` | PASS：6/6 |
| `product_realuse03` | `20261124T125223233154Z` | PASS：9/9 |
| `product_realuse04` | `20261124T125522513803Z` | PASS：9/9 |
| `efficiency_smoke` | `20261124T125613819714Z` | PASS：15/15 |
| `product_realuse07` | `20261124T125624715969Z` | PASS：14/14 |
| `product_realuse06` | `20261124T125648636049Z` | 7 PASS、1 项既有 Windows symlink SKIP；0 FAIL / ERROR |

以上最终范围共收集126个节点：124 PASS、2 SKIP、0 FAIL、0 ERROR。symlink 跳过原因是当前 Windows 账户不能创建测试符号链接；未提权、未修改系统策略、未移除测试断言。REALUSE05 的 HWND/真实窗口验收债务按任务边界继续归档，本批未运行其窗口操作测试。完整 `v2_full` 及 `knowledge`、`app_security`、`v1_safe`、`v09_safe` 均未执行，保持静态锁定。

报告引用的原始日志与 JSON 摘要随分支保存于 `v2/tools/evidence/`：以上各最终运行 ID 对应 `-collect.log`、`-run.log`（verify 阶段无运行日志）及 `-summary.json`；主要 RED 为 `ee01-20261124T123328790332Z-*`、`123447980429Z-*`、`123836226051Z-*`、`124607889280Z-*`。日志路径已脱敏。独立语法核验：8 个 Python 文件 AST 解析通过；2 个 JSON 文件 UTF-8/JSON 解析通过；11 个修改文本文件无行尾空白。由于没有 `.git`，不声称 `git diff --check` 已执行。

## EE01 节点继承

已通过 GitHub 读取父提交清单，并与本地完整解析结果逐项比较：父版本 **26 个范围、1,264 个节点**的每个原有节点数组完全一致；仅新增 `product_realuse08` 一个批准范围，精确列出9个节点，现为27个范围、1,273个节点。`v2_full`、`knowledge`、`app_security`、`v1_safe`、`v09_safe` 的节点与 `static_only` 设置未改动且未执行。父 `approved_nodes.json` Blob SHA 为 `c47535d7cd05b452f6bc611c0c7da4022afa1c55`；本地清单 SHA-256 为 `0ba2da797c7614db0c603c05aea0397cd112746212d71074fb6e75f7b52fd50f`。最终提交后将再次从指定远端分支读取 UTF-8 清单并核对节点总数与哈希。

## MMLR 与未完成项

- **Model｜PASS（隔离程序链）**：真实 V1 模板服务、持久工作空间及执行服务、版本/身份/权限复核、进程与数据库回读已覆盖。未接入正式用户数据。
- **Material｜PARTIAL**：沿用现有微光技能页；offscreen QML 页面及搜索/分类/排序/绑定交互通过。未做真实窗口视觉验收。
- **Lighting｜PASS（状态契约）**：区分技能启用、目标授权、工作流配置和运行资格；取消、撤权、过期确认及 UNKNOWN 有隔离测试。
- **Rendering｜NOT_RUN**：真实 Windows 窗口、DPI、鼠标键盘、布局与人工体验均未验收。

遗留：功能仍需显式 `--dev-*` 持久隔离实验模式；尚未授权用户真实软件自动执行测试；工作流只到配置生成，未运行；未证明 REALUSE04—07 所有页面在一个真实 GUI 会话中的完整联合体验；REALUSE05 HWND 项保持原状态。V03B 仍为 **UNRESOLVED**，FILE-CORE03 仍为 **LOCKED**。不因此将产品判为已适合正式日常使用。

## 变更范围

- `v2/app/main.py`
- `v2/app/domain/personal_skill_lab.py`
- `v2/app/domain/workspace_execution_lab.py`
- `v2/app/personal_skill_bridge.py`
- `v2/app/qml/pages/PersonalSkillsPage.qml`
- `v2/app/tests/test_product_realuse08.py`
- `v2/app/tests/test_skill_core02.py`
- `v2/tools/tests/test_test_runner.py`
- `v2/tools/test_runner.py`
- `v2/tools/test_scopes.json`
- `v2/tools/approved_nodes.json`
- `v2/tools/evidence/` 下本报告引用的脱敏 RED、verify、run、collection 与 summary 证据
- 本报告

为避免报告试图自引用其自身提交，源码、测试和完整证据的提交与 Tree 记录在上方；随后仅报告最终远端回读结果会形成一次报告校订提交。校订后的最终分支 HEAD Commit 与 Tree 以交付摘要及 GitHub 分支元数据为准。
