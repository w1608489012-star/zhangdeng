# SKILL-CORE02 施工报告

**状态：程序性功能交付完成；真实可见 GUI 未验收。** 本批在原个人技能页面中增加两种固定工作流型模板，复用 V1 `PersonalSkillTemplateService`、`PersonalSkillTemplateStore`、`WorkflowService` 和隔离 SQLite。没有开放工作流运行。

## 施工身份与边界

- 仓库：`w1608489012-star/zhangdeng`
- 分支：`v2-skill-core02`
- 指定父 Commit：`cc1699654e8cdc91ddb8a9c808db8cbb1a32beef`
- 指定父 Tree：`a33cff9dd7c63ec0f613df9280677da05982a66b`
- 分支头和父树开工前经 GitHub API 核对一致。
- 本地源码导出目录没有 `.git`；EE01 日志将原生 Git 检出标记为 `BLOCKED`。没有把 GitHub API 对象写入称为本机 Git clone/fetch。
- 沿用 `--dev-isolated-db --dev-skill-lab`，不读取正式技能卡配置，不访问正式资料或用户目录。
- 未修改 V1 `main`、`src/` 或 V1 测试；没有启动应用/工作流步骤、消耗授权或执行文件操作。
- V03B 保持 `UNRESOLVED`；FILE-CORE03 保持 `LOCKED`。

## 已完成范围

1. **设备信息整理模板：** 由 V1 `example_workflow_template()` 生成固定 `device_status`、`diagnostic_summary` 步骤；只编辑卡片名称、说明和调用时的输出配置名称。页面明确标注本批不读取设备信息、不运行步骤。
2. **工作空间审批模板：** 由 V1 `example_workspace_approval_template()` 生成固定 `workspace_check`、`approval`、`workspace_launch` 步骤；可编辑名称、说明和不超过 V1 限制的审批提示。工作空间目标通过 V1 版本、目标身份和权限核验绑定。
3. **卡片管理与调用：** 在既有技能页区分工作空间型、设备信息整理型和工作空间审批型；支持固定工作流卡创建、编辑、复制、启用、停用、确认删除及一次性调用预览。每次审批型调用都必须显式选择绑定工作空间，即使只有一个选项也不自动代选。
4. **配置生成：** 预览及确认复核卡片完整身份/版本、启用状态、模板摘要、绑定空间版本/修订与可用状态。确认经 V1 `materialize()` 进入 `WorkflowService.create_workflow()`，只创建工作流配置。
5. **UNKNOWN 恢复：** 回读不确定时保留准确原操作并阻止两种卡片继续写入；阻止关闭隔离数据库。只读复核可以恢复状态，不自动重试创建。
6. **EE01 范围：** 新增命名 `skill_core02`，清单包含 20 项业务/QML 节点和 1 项 runner 白名单策略节点。`skill_core01` 原 20 项节点身份完整保留；五个历史 `static_only` 范围仍为 `static_only`。

本批不是通用工作流编辑器：步骤类型、结构和执行入口均固定。#34 通用技能管理、#36 工作流中心、#37 通用审批预览、#38 通用编辑器均未完成。

## 隔离数据库事实

专项测试独立只读连接核对确认结果：新建工作流 `version=1`、`enabled=False`、`authorized_version=None`；V1 写入 1 条工作流、1 条 `workflow_versions` 记录和 1 条 `created` 配置事件，事件中的步骤数为 3。`tasks`、`workspace_runs`、`workflow_runs` 计数没有增长。所选工作空间完整 ID 仅保存在 Python/SQLite，QML 使用不透明令牌和安全摘要。

取消、旧确认重放、目标版本变化、应用身份替换、权限撤销均未生成工作流记录。UNKNOWN 测试模拟提交后回读无法确认，验证另一类技能卡不能写入、资源拒绝关闭；恢复只读核验后确认唯一工作流记录，没有重放创建。

## 测试与证据

**环境：** Python `3.12.4`、pytest `7.4.4`、PySide6/shiboken6 `6.8.3`、Qt `6.8.3`。使用隔离环境 `D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe`；`include-system-site-packages=false`。环境基线复用既有核验环境；`sys.base_prefix` 指向 Anaconda 基础解释器，但虚拟环境未继承其 site-packages。

EE01 结构化摘要中的 `baseline_sha=50e7e2c20c3f007ee7e25c2bc4f930eda3fcdfe4` 是安全测试入口自己的固定清单锚点，不是本批产品源码父提交。源码施工父提交仍为本报告开头记录的 `cc1699654e8cdc91ddb8a9c808db8cbb1a32beef`。

仅通过 `python v2/tools/test_runner.py ...` 的批准命名入口运行测试，没有直接调用任意 pytest 参数。

| 命令 | 收集节点 | 结果 | 证据 ID |
|---|---:|---|---|
| `verify skill_core01` | 20 | `VERIFIED`，未执行测试 | `20261121T082102552026Z` |
| `run skill_core01` | 20 | 19 PASS、1 SKIP、0 FAIL、0 ERROR；SKIP 为当前 Windows 账户不能创建 symlink | `20261121T082108618621Z` |
| `verify skill_core02` | 21 | `VERIFIED`，未执行测试 | `20261121T082126306070Z` |
| `run skill_core02` | 21 | 21 PASS、0 SKIP、0 FAIL、0 ERROR | `20261121T082132377680Z` |
| `run efficiency_smoke` | 15 | 15 PASS、0 SKIP、0 FAIL、0 ERROR | `20261121T082148774039Z` |

`skill_core02` 21 项包含双模板 CRUD/固定步骤校验、同名与稳定身份、绑定工作空间显式选择、版本/权限/目标变化、取消/重放、UNKNOWN 恢复与关闭保护、SQLite 独立事实和两条 QML offscreen 交互路径。QML 使用 Qt `offscreen`；这只是程序性交互证据。

**RED→GREEN：** 保留了真实失败日志。初始 Core02 19 节点 RED（1 PASS、18 FAIL）：`20261121T074154512300Z`。测试扩展为 21 节点后，连续修正记录为 `20261121T075808765371Z`（10 PASS/11 FAIL）、`20261121T081008073497Z`（19/2）、`20261121T081114353725Z`（20/1），最终 21/21 PASS。具体发现包括：编辑器把隐藏的默认审批提示传给设备模板、QML 对话框弹层不在普通 `childItems()` 遍历树中，以及测试模板索引/合成工作空间夹具/摘要断言与真实接口不符。修正 QML 只对审批模板传递提示，测试通过 QObject 查找弹层并按实际选项执行。未放宽 V1 校验或安全断言。

实施过程中一次源哈希预检 `20261121T075733343465Z` 因 pin 未同步而 `BLOCKED`，测试未执行；随后在收紧后的哈希清单上 `verify` 通过。另一次 `efficiency_smoke` 预检 `20261121T082014471206Z` 因共用 runner 测试文件哈希未同步而 `BLOCKED`、未收集；同步精确哈希后 `verify` 与 `run` 均通过。上述阻断日志保留，均未记为测试失败或 PASS。

其他检查：`compileall` 对 `v2/app` 全部 Python 文件通过。由于导出目录没有 `.git`，原生 `git diff --check` 为 `BLOCKED`；改用逐文件差异新增行检查 trailing whitespace/conflict marker，结果为 0 项。覆盖矩阵 43 个唯一稳定 ID 与父目录逐项比较完全相同；Core01 approved node 清单与父目录完全一致，仍为 20 项。

本地证据日志及摘要：

- 初始及中间 RED：`v2/tools/evidence/ee01-20261121T074154512300Z-*`、`ee01-20261121T075808765371Z-*`、`ee01-20261121T081008073497Z-*`、`ee01-20261121T081114353725Z-*`。
- 最终白名单与执行：`ee01-20261121T082102552026Z-*`、`ee01-20261121T082108618621Z-*`、`ee01-20261121T082126306070Z-*`、`ee01-20261121T082132377680Z-*`、`ee01-20261121T082148774039Z-*`。
- 哈希预检阻断证据：`ee01-20261121T075733343465Z-*`、`ee01-20261121T082014471206Z-*`。

## MMLR 与覆盖状态

- **Model：PASS（隔离程序范围）**——复用 V1 模板、身份、权限、创建与回读；状态和未知恢复由真实临时 SQLite 事实约束。
- **Material：PARTIAL**——沿用个人技能页、微光公共组件和既有确认框；未做可见 Windows 视觉验收，也没有冻结设计路线。
- **Lighting：PASS（程序交互范围）**——页面和回执区分技能卡启用、空间可用、配置已生成、配置未授权及步骤未运行；取消/失败/未知有相应状态。
- **Rendering：PARTIAL**——QML 组件加载和鼠标式程序交互在 offscreen 通过；真实 Windows 可见 GUI、DPI、手工鼠标键盘、窗口布局均 `NOT_RUN`。
- 43 项矩阵稳定 ID 集合不变；仅更新 #20–22 的 Core01/Core02 责任和测试证据。#34、#36–38 保留未施工状态。

## 遗留风险与交付身份

- Windows 可见 GUI 与人工体验仍为 `NOT_RUN`；不得据此宣称视觉验收通过。
- 原生 Git clone/fetch、`git status`、`git diff --check` 因本地导出目录无 `.git` 为 `BLOCKED`；GitHub API 分支提交和远端对象核验单独记录，不冒充原生 Git 操作。
- 任意工作流模板、步骤编辑、真实 workflow run、正式用户数据与生产配置仍未开放。
- 实现、测试、台账及本批原始证据已提交：Commit `071a989a89650accc1a6da461851a6f9e2e3e28e`，Tree `b5f701bdf4ecdeb15bd43a2063cd05201d1cbf79`。该提交以指定父提交为唯一父节点，已通过 GitHub API 回读核对；分支头已快进到该提交。
- 本报告随后单独提交。最终分支完整 Commit/Tree SHA 以交付回执及远端回读为准；分支没有自动合并。

