# FINAL-BATCH05-PHASE02-DEF-CENTRAL-FIX02

## 交付报告

日期：2026-12-08

状态：实施候选完成，等待总控初审；不表示 DEF-09～14、DEF-08 或 Batch 05 关闭。

## 1. 基线与身份

施工分支：`v2-final-batch05-layout-redesign-implement01`

开工证据 HEAD：`07e9a3c1a7242b524f3456ef1440547df6f031bb`

开工 Tree：`1afab3d459c1b36e6a9353351a496db74e090c59`

开工 Parent：`130e4877691774d9bcb1b02a3da238a2e57dff7b`

开工 App Tree：`58597ca218b374bdc266362b4a25ebe407afc3a8`

继承产品基线：`645514e15f578be6ca5c7c156158759467f010cd`；Product Tree `07409357b36d55126789a8de5e452483e68e0ed6`；App Tree 与开工证据 HEAD 一致。

产品整改提交：`9d6f9efadc4e5e02592fdd4b50505859f713f877`

产品 Tree：`93db55106f6ba692559bb86539a89f0a1d5e1c0b`

产品 Parent：`07e9a3c1a7242b524f3456ef1440547df6f031bb`

产品 App Tree：`17f51e248a34fc5b26f5dee6d63010f41efd964a`

最终 `v2/app/domain/data_migration.py` SHA-256：`d25f0bb6f1e111d4881fd067305c29440e5a07e6d5add283b5a3d84231bbf2f5`

Google REVIEW02 归档：`D:\codex\handoff\final-batch05-phase02-def-central-review02\`，施工前核验19/19项匹配；`SHA256SUMS.txt` 哈希为 `75a768023c35554d3281f8c68d3ff661ae46392d84858196cd1bf9dd947f3b95`。开工时分支及工作树洁净；六项此前通过的责任未重做。

产品提交只改一个产品文件：`v2/app/domain/data_migration.py`（+565/-5）。未改 V1、数据库 schema、正式测试、Pin、runner、安全插件、批准节点或其他产品源码。

## 2. 责任结果

| 责任 | 实施结果 | 本轮状态 |
|---|---|---|
| DCR02-MIG-01 | 暂存私密库撤销继承的二层目录正文同意，清除正文索引及缓存；保留私人闪记；在目标主库写入标明 `origin=profile_migration` 的系统迁移审计 | 实施完成，待独立复审 |
| DCR02-MIG-02 | 禁用自动化总开关、规则、工作流及相关权限；停止旧队列及未消费审批；区分未开始工作与已开始/结果不明工作 | 实施完成，待独立复审 |
| 故障回滚与旧 schema | 私密归一化、主库权限归一化、审计写入及发布前四处故障注入均阻止发布并清理暂存；旧私密 schema v1 可迁移且不改 schema 版本 | 合成隔离探针通过 |
| Qt6 正式启动/关窗 | 当前 Python 环境无 PySide6/Qt6 | `ENV-BLOCKED`；未以离屏探针替代 |

## 3. 迁移数据与权限合同矩阵

| 输入/目标数据 | 迁移方式及数据保留 | 迁移时权限/活动状态处理 |
|---|---|---|
| V1 主 SQLite（`super-brain.sqlite3` 或兼容候选）→ V2 `workspace.sqlite3` | SQLite backup 到暂存区，再按既有 V1 schema 迁移；工作空间、技能、任务、配置、运行、审批和审计历史保留 | `file_directories`、`file_directory_grants`、`permission_grants`、`application_targets` 全部停用；停用操作记录为系统迁移审计；自动化与工作流授权状态清除；自动化总开关关闭 |
| V1 私人资料 SQLite（可选候选）→ V2 `app-data/knowledge/personal-knowledge.sqlite3` | 暂存副本处理；`flash_notes` 原样保留；v1/v2 私密 schema 的结构与 `user_version` 不改 | 清空 `directory_index_consents`、`indexed_text_files` 及存在的 `indexed_text_chunks`；写入系统迁移审计，不冒充用户主动撤权；第一层重新授权不能恢复旧缓存；二层须由用户重新确认 |
| `ui-preferences.json` / `preferences.json` | V1 偏好按既有解析器转换；V2 偏好验证后复制 | 仅主题与密度偏好，无授权执行票据 |
| `shortcuts.json`、`favorites.json` | 严格校验后复制 | 导航/显示配置，无执行授权 |
| `personal-skill-templates.json`、`personal-skill-bindings.json` | 严格校验后迁移到 V2 私人技能配置目录 | 仅模板及工作空间绑定版本/摘要；不包含数据库任务许可或可执行授权令牌；不会启用手动工作流运行 |
| `config.ini` | 原件保留在迁移备份；只读取经校验的设备采样间隔并生成 V2 偏好 | 非权限配置；越界值不应用 |
| `migration-backups/source-workspace.sqlite3` 与 `source-personal-knowledge.sqlite3` | 作为回滚用的逻辑来源快照保留，来源目录本身不变 | **重要边界：回滚快照保留迁移前授权/同意及正文缓存，供离线恢复；它们不是活动 V2 数据库路径，运行时服务只绑定规范目标路径。本轮没有重写回滚快照。不能据此声称产品档案中的每个归档文件都已无旧授权；请总控/独审确认该现存回滚档案边界符合既有备份合同。** |

代码范围核查未发现 V2 活动服务从 `migration-backups` 加载数据库；该目录仅由迁移模块创建/校验。备份快照仍可由本机有文件权限的操作者直接读取，属于文件系统所有者边界，本轮没有改变或扩大该边界。

## 4. RED / GREEN 原始证据

完整运行事实见 `v2/verification/def-central-fix02/raw/migration_closure_probe.json`，探针为专用临时配置与 SQLite，不访问真实用户档案。

### MIG-01

- RED 使用原产品候选 `645514e15f578be6ca5c7c156158759467f010cd`：源库含有效二层同意和已缓存正文；只恢复第一层 `filesystem.search` 后，旧索引搜索返回1条，`build_index` 接受并发生1次正文读取，复现绕过。
- GREEN 同条件：活动目标私密库在重新授权前 `directory_index_consents=0`、`indexed_text_files=0`；只恢复第一层后搜索0条、状态 `not_indexed`，重建被 `index_not_authorized` 拒绝，正文读取调用0次。
- 明确重新授予二层同意后，合成索引正常建立1个文件；迁移后闪记数量仍为1，闪记逻辑摘要一致。
- 迁移写入的私密撤权审计包含 `origin=profile_migration`，决策为系统 `revoked/cleared`，reason 明确不是用户主动操作。

### MIG-02

- 迁移前合成主库包含自动化总开关启用、启用规则、启用工作流、活动文件/应用权限、queued 与 awaiting-approval 工作、旧审批及运行记录。
- 活动目标发布前，六类权限/执行状态计数均归零：文件目录、目录授权、通用权限、应用目标、自动化规则、工作流。
- 尚未开始的 task（pending/awaiting_authorization/deferred）取消并拒绝旧授权；文件计划与工作空间计划同步停止，未执行项标为 `not_attempted`。
- 运行中任务及已开始或存在历史执行证据的任务保留为 `unknown_needs_review`，`automatic_retry=false`；已知成功/部分失败子项历史保留，不会被改写成“未执行”。
- automation queued/claimed（未开始）变为 skipped；运行中及矛盾状态变为 unknown；工作流 queued/awaiting-approval 不再继续；运行中及有活动步骤的矛盾状态进入 `needs_review`；未消费 workflow approvals 取消，已消费审批保持历史状态。
- 合成应用文件只用于权限拒绝验证；只请求授权/claim 服务，未调用外部启动器，未执行任何目标程序。

## 5. 回滚、保全及兼容性证据

原始探针共有4个预发布失败点：私密缓存清理、主库授权归一化、私密撤权审计写入、发布前资产校验。每项均观测到迁移失败、目标不存在、来源主/私密库哈希不变、无本次暂存目录残留、锁文件不存在。

迁移前后主库选定业务/历史表计数没有减少（包含 workspaces、tasks/task_events、workflow runs/steps/approvals/events、automation runs/events/activities、文件计划/项目及权限审计）；新增事件与审计为本轮真实系统迁移记录。源私密闪记数据保持；目标中的 cache 与 consent 清零。

旧私密 schema `user_version=1` 的完整迁移通过：1条闪记保留，consent/cache归零，`user_version` 仍为1，源主库和私密库哈希不变。

同一目标再次预览迁移时在预览阶段因目标已存在而拒绝；目标目录树前后摘要一致，未覆盖。

合成源档案全部文件的相对路径与 SHA-256 迁移前后相同。仅允许的 V2 暂存副本被规范化。

## 6. 验证环境及边界

- Python：3.12.4；PySide6/Qt6 不可导入。
- 静态语法编译：本轮产品模块与专用探针通过。
- `git diff --check`：通过。
- 专用迁移隔离探针：`overall=PASS`。
- 正式 pytest、EE01、五项 `static_only`：均 `NOT_RUN`，符合令书。
- 正式应用首次启动与窗口关闭：`ENV-BLOCKED`，未声称通过。
- 未访问正式用户数据库、私人文件或系统剪贴板；未启动目标应用、自动化或工作流。

`probe_harness_duplicate_guard_observation.txt` 记录了探针最初将“已存在目标时 preview 阶段正确拒绝”误当成迁移结果的 harness 迭代；修正后同一重复迁移合同被作为预期拒绝核验。它不是产品缺陷 FAIL。`probe_console.txt` 是最终隔离探针的控制台副本；JSON 是结构化原始记录。`probes/__pycache__/*.pyc` 为解释器生成的探针字节码，不属于产品源码。

## 7. Pin 影响复算（只读）

manifest：`v2/tools/test_scopes.json` SHA-256 `fb5a49b909c8ac23bf196bde632c493f133283cd0c03f108f320149923500073`；runner canonical SHA 未变：`17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534`。

29 approved scopes / 380 nodes；5 static_only scopes / 1,002 nodes 继续锁定。

相对本轮开工 HEAD 只读对比：既有失配仍为25个范围 / 328节点 / 57唯一文件 / 230条引用；本轮新增失配引用为0。`data_migration.py` 只有 `final_batch01` 1个范围、11节点直接引用，且其旧 Pin 在开工时已经失配；新文件 SHA 已记录但未同步。static_only 中现有失配引用单独统计为1范围/80节点，本轮没有运行任何 static_only。

原始明细：`v2/verification/def-central-fix02/raw/pin_impact_readonly.json`。未修改 `test_scopes.json`、`approved_nodes.json` 或 runner。

## 8. 源码差异及提交

源码差异仅限 `v2/app/domain/data_migration.py`：

1. 暂存私密 DB 的 schema/完整性预检、 consent/cache 清理、笔记摘要/结构验证、迁移事实审计。
2. 主库目录授权、自动化开关/规则、工作流授权清除及活动队列/审批生命周期收口。
3. 根据任务执行尝试、开始时间、结果、关联文件计划/工作空间项状态，区分未开始工作和必须人工核查的已开始/结果不明工作；不自动重试。
4. 对状态矛盾的工作流活动步骤走既有 UNKNOWN 恢复，不把它当作干净队列跳过。

证据与探针独立放在 `v2/verification/def-central-fix02/`。产品提交不含报告或探针。

## 9. 待总控/独审裁决

1. 审查两项整改是否满足 MIG-01 / MIG-02 原合同。
2. 明确 `migration-backups` 中保留源时权限与正文索引的归档边界是否接受；本轮未修改备份语义，也未把它们作为活动数据库安全证明。
3. Qt6 正式首次启动及正常关闭仍需环境具备后补验。
4. 本轮不关闭任何历史责任，不上调44项业务评级。

## 10. 文件清单

- 产品：`v2/app/domain/data_migration.py`
- 探针：`v2/verification/def-central-fix02/probes/migration_closure_probe.py`
- Pin只读复算：`v2/verification/def-central-fix02/probes/pin_impact_readonly.py`
- 原始探针/Pin记录：`v2/verification/def-central-fix02/raw/`
- 完整源码补丁：`v2/verification/def-central-fix02/raw/source_diff.patch`
- Git 身份机读记录：`v2/verification/def-central-fix02/raw/git_identity.json`
- 证据目录校验：`v2/verification/def-central-fix02/SHA256SUMS.txt`
- 本报告：`v2/construction/FINAL_BATCH05_PHASE02_DEF_CENTRAL_FIX02_REPORT.md`

交付 ZIP、Git Bundle 与全部 SHA-256 由随附校验清单核验；本报告不宣称远端推送、合并、发布或 Batch 06。
