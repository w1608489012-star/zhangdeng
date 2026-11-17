# 掌灯 V2｜FILE-CORE02：隔离重命名预览、冲突检查与取消核验

日期：2026-11-17
状态：**一批完整施工授权；单线开发**。不是实际文件重命名、不是正式用户目录接入、不是 V2 技术选型冻结。

## 0. 工作分支与基线

- 仓库 `w1608489012-star/zhangdeng`；唯一施工分支 `v2-file-core02-rename-preview`，已从通过阶段验收的 `v2-file-core01-readonly-search` @ `b64d2d18c02a56e92a2454fc60a959880f6ea67c` 创建。
- 请先读 `v2/construction/FILE_CORE01_REPORT.md`、`FILE_CORE01_FIX01_REPORT.md`，并直接复核 `src/super_brain/tasking.py`、`file_operations.py`、`permissions.py`、`storage.py` 的实际接口；再读 `v2/app/domain/file_search.py`、`file_search_bridge.py`、`workspace_core_bridge.py`、`qml/pages/FilesPage.qml`、`main.py` 和现有测试。
- 施工**一次完成**：实际 Python adapter + Qt bridge + 现有 FilesPage 中的预览/冲突/取消 UI + 测试 + 证据 + 报告 + commit/push。中途普通 bug 在本批内自修，不要为每个按钮要求产品负责人确认。
- 开工前核对 `git status`、基线 SHA，保护本地未提交改动；禁止 `reset --hard`、force push、PR 自动合并、V1 `main`/`src/` 改动、系统安装、运行正式安装包。
- 上一批曾发生 `file_search.py` 被日志整理命令截成 1 字节的 P0 事故。**不可对源码批量覆写/格式化后不复检**；最终必须**从远端提交重新建立干净检出**运行 import、实验初始化与关键回归，校验所有新/旧适配器文件长度、Git blob、工作树无未提交更改；不要用施工目录全绿替代交付完整性。
- V1 V03B 的 8 个重命名执行相关测试在 FILE-CORE01 施工前相同环境基线已失败；保持可追踪，**不在本批并行启动独立 V1 修复**，不能因此宣称重命名执行安全或对其造假通过。

## 1. V1 真正接口与不允许跨越的安全界限

已核对实际 V1 实现：
1. `TaskService.prepare_file_rename(directory_id, source_paths, RenameRule)` 先由 `check_file_directory("file.rename",id,"filesystem.rename")` 验证 grant 与目录身份、递归范围，再调用 `FileOperationService.prepare_rename()`。
2. `FileOperationService.prepare_rename()` 通过 `build_rename_preview()` 做只读取文件元数据的预检。**只要有有效 item，就会生成持久 task、plan、file_operation_items、状态事件**，此时 `awaiting_authorization`，但**不修改目标文件**。若没有有效项会拒绝创建计划；部分冲突时可能只保存有效项，需向用户明确“哪些条目没有纳入计划”。
3. `RenameRule` 提供 `prefix`、`suffix`、`replace`、`sequence` 模式；本批优先支持可严格验证的 `prefix`、`suffix`、`replace`（若加入 sequence，必须完整测定其递增语义，不可猜测）。
4. `TaskService.cancel_file_plan(task_id)` 可取消尚处于 `awaiting_authorization` 的计划，写入取消审计、逐项 `not_attempted`、plan 与 task 的持久 `cancelled` 状态及 `file_plan_cancelled_before_execution` 事件。取消调用返回**不能直接等于核验成功**，必须复读一致性与完整关联。
5. **禁止调用/暴露** `approve_file_rename(user_confirmed=True)`、`issue_file_rename`、`claim_file_rename`、`execute_file_rename_request`、`FileOperationService.execute_rename`、`rename_without_replacement`、`os.rename`、`Path.rename`、`os.replace` 等文件变更路径（测试夹具的显式合成文件创建不在此禁令内；V1 旧回归会在自己的临时夹具测试执行，不能当成 V2 获准执行）。
6. **“预览”不等于零副作用**：只有按下“生成重命名预览”才允许产生临时 SQLite task/plan/audit；筛选、勾选、填写规则、看历史、切页、刷新列表不能调用 `prepare_file_rename`。
7. 不使用用户文件选择器、不允许登记任意本地/网络/云目录，不接入真实路径，所有实验仅在本轮自动创建的 `TemporaryDirectory` 中进行，严格退出清理。

## 2. 真实可用的最小纵切

### 2.1 既有 FILE-CORE01 不回退，增添独立合成预览夹具

- 保留现有 `--dev-isolated-db --dev-file-lab`。默认、纯 isolated-db、plan-lab 模式绝不自动创建目录或加载文件预览。
- 在现有 FILE-LAB 的**同一隔离 SQLite、TaskService、TemporaryDirectory** 中**新增专门的“合成重命名预览”目录**，内有可预览的普通文件、已存在目标名、不同扩展名、同名潜在冲突、子目录等；用 V1 `register_file_directory(...,allow_search=True,allow_rename=True,allow_open_directory=False)` 注册。这里只授予**隔离合成目录**的文件重命名 grant；实际 V2 **无批准/执行入口**。
- **原先四个搜索夹具的授权状态维持原样**，特别是只读搜索目录的 `filesystem.rename` grant 仍禁用。原测试如将数量固定为四项，可随新增第五项作**透明且严格**调整，保留原四项各自行为的断言，不降低测试门槛。
- 在 UI 上把“搜索授权”与“重命名预览权限”明确区分：搜索成功不意味着有重命名权限。只在完整 V1 rename grant 可验证且目标属于新建合成预览目录时允许生成预览。

### 2.2 从搜索结果选择源文件，不能靠路径文本回传

- 在现有文件结果列表中加入逐项选择（可提供本页全选/清空），由 Python 持有**源条目完整路径、目录 ID、搜索 generation、文件身份**；QML 仅传**当前会话与结果代次绑定的安全索引/不透明条目键**，不得回传任意绝对路径或根据用户输入拼路径。不能复用会变动的显示短 ID 当身份。
- 只允许选择**当前已完成、审计匹配、目录权限依旧有效**的 FILE-CORE01 结果；若原适配器没有保留完整 hits，可最小扩展其 Python 内部只读缓存，并在新搜索/翻页/改变条件/目录/撤权/离页/失败/取消时彻底失效，禁止跨页旧索引被解释为新结果。
- 本批先限制到一个有界批量（建议 <=20 条，不能超过 V1 MAX_RENAME_ITEMS），只选择真实 V1 搜索结果，拒绝目录、链接、重解析点、非当前结果、重复条目、空选择、无 rename grant；**避免从 UI 输入自由源路径**。

### 2.3 生成并展示真正的 V1 预览

- 在 `FilesPage.qml` 增加小而明确的“重命名预览（不执行）”区：选择规则（prefix/suffix/replace）、参数、已选数量、“生成预览”、“取消此计划”。保留已有文件搜索全部操作、对象名、滚动、文件列表、Ctrl+K 与空间草稿状态。
- 明确展示**原文件名 → 拟改文件名、预检状态、冲突数量与安全摘要、未纳入计划数量、计划版本/临时状态**；禁止给人“已重命名”的暗示。出现冲突时提示哪些未纳入，绝不把部分成功当所有项目通过。
- `RenamePreview` 中的 source/destination 是**真实绝对路径**，不能直接进入 QML、日志、报告或未授权 DTO。只由 Python 使用 V1 的 `validate_file_in_directory` /安全相对路径映射和严格清洗后生成白名单 DTO；完整 task/plan ID 仅留 Python 内部，QML 获取可显示的短码亦**不用于关联校验**。
- 引入极窄的 `FileRenamePreviewAdapter` 和 `FileRenamePreviewBridge`（或经核查后一致的等价层），共用 V1 store/task、文件搜索结果归属；不复制 V1 文件路径验证与重命名规则。**不暴露任何“批准/执行” slot**。
- **未结束计划互斥**：已有 `awaiting_authorization`、取消失败/未知/部分写入，不能生成第二个计划；用户修改规则、选择源文件、刷新目录、离开文件页时，不得静默“关闭卡片=已取消”，必须显式写入 V1 取消并核验，失败则保持 UNKNOWN/阻止新预览。可在页面离开时走安全取消核验，不得通过只清空内存掩盖残留任务；退出阶段保留有限的恢复说明，不承诺临时数据跨崩溃持久。
- UI 模式说明须明确“预览会写临时任务与审计；取消也会写审计；没有实际改名或正式数据访问”。
- 预览生成仍沿用 V1 的完整目录/grant/路径/版本验证；生成后若授权被撤销、目录被替换、源文件改动、计划状态外部变化，不允许继续把结果标成“安全可执行”，可标“预览已过期/需核查”。既然本轮**没有执行按钮**，不必制造未来执行授权接口。

## 3. 安全测试与验收门槛

**先 RED 后 GREEN**，从“旧文件页没有重命名预览控件/服务”的真实合同失败开始，不需要为制造红灯伪改既有源码。至少覆盖：

1. 从同一合成搜索目录选择结果，prefix/suffix/replace 分别产生真实 V1 `prepare_file_rename` 预览；目录、规则、项目关联正确，结果文件实际名称/字节/mtime 始终不变（**本批不得跑 V2 真正重命名操作**）。
2. 授权为仅 `filesystem.search` 的原四目录不能越权生成重命名计划；新预览目录 grant 有效才允许。目录停用、rename grant 撤销、目录身份替换、非递归子项、链接/重解析点、已删除或变更文件均合理拒绝或标注未知。
3. 模拟目标已存在、大小写碰撞、批内目标冲突、重名/无改变、路径越界、Windows 保留名/非法字符、全无 ready、部分 ready/部分冲突：准确展示有效项与排除项；所有失败时不伪造预览成功。
4. **真实 V1 持久证据**：仅显式生成操作会创建 plan/task，复读 `get_task`、`file_operation_plan`、`file_operation_items`、事件与审计，严格核对完整 ID、目录、plan version、item_count、状态、路径只在隔离根内。不把“awaiting_authorization”叫“可执行”。
5. 取消要经过真实 `cancel_file_plan` 并验证 `cancelled` task/plan、终结事件、每项 `not_attempted`、权限审计。故障注入取消抛错/部分写入/审计不一致时状态 UNKNOWN、禁止再次生成，不得自动重试。
6. 搜索结果变化后旧选择必失效。切目录/翻页/筛选/搜索失败/离页、点击返回/关闭窗口，不得漏掉未解决预览状态，且不创建隐式预览或授予执行权限。
7. Qt 900×650/1366×768 offscreen 用鼠标与键盘跑“搜索→选择→预览→显示冲突→取消”，主要控件及状态可访问；默认模式不 import V1、不出现可用预览入口；人工可见 GUI/DPI 继续 `NOT_RUN`。
8. 证明生产可触达的 V2 对象中**没有** approve/issue/claim/execute rename 路径；静态检查 + mock 防调用 + 文件哈希/名称快照同时验证。注意测试旧 V1 文件重命名用例会有真实**合成**文件写入，不等于本轮新 UI 可执行。
9. V2 基线是 **152 项：151 PASS、1 SKIP**，全部保留，并加入新测试；V1 快捷命令19、V03C32、V04C31、V1 文件搜索定向5 PASS/1 SKIP、V09 80（50 PASS/30 SKIP）继续按真实命令回归，保留所有跳过信息。
10. V03B 全量作为**已知基线失败**复测或准确引用同环境对照：施工前38项中8 FAIL/5 SKIP；新增变更若引入**新的**失败必须阻断；不能把旧8项说成通过，也不提前为之开展另一条并行修复。
11. `compileall`、`git diff --check`、独立干净检出导入/启动探针，所有测试日志记录退出码/环境；源码与文档变更产生后必须重新核验 Git blob、字节数及状态，避免上次单 LF 交付事故。

## 4. 交付定义

- 一次交付：Python 适配层、Qt bridge、修改现有 `FilesPage.qml`、测试、真实 RED/GREEN 及完整回归日志、`v2/construction/FILE_CORE02_REPORT.md`，提交推送 `v2-file-core02-rename-preview` 并回读远端 HEAD。
- 报告清楚区分“预览准备/取消确实写临时数据库”与“没有修改目标文件”；记录冲突/未知处理、无执行入口证据、数据库关联核验、测试数目与跳过、继承 V03B 风险、人工 GUI `NOT_RUN`。
- 不做 FILE-CORE03（正式确认与执行）、不开放任意目录、不启用真实用户文件或发布。只有本批通过独立验收后才定下一批；无需另开并行任务。
