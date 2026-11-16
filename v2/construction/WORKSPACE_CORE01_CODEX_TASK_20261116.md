# 掌灯 V2｜WORKSPACE-CORE01：真实业务能力继承的第一条纵向任务链
日期：2026-11-16
状态：**隔离施工授权**；不是 V2 功能需求冻结、技术架构冻结、真实数据迁移或正式发布授权。

## 本批任务的目标
不继续堆四页面占位，不先施工 FILES01。把 SHELL01 现有的「工作空间」从**硬编码的两条合成文字目标**向 V1 已有的**可验证工作空间实体与服务**迁移，形成最小可审计纵向链：

**查看工作空间列表 → 选择有稳定 ID/版本的配置 → 编辑名称/说明 → 检查未保存状态 → 保存到隔离 SQLite 测试库 → 重新读取 → 关闭/重开测试库再次读取**。

本批只允许**隔离测试数据库中的配置持久化**；不允许启动应用或目录、不允许真实授权、不允许打开/搜索/重命名用户文件。UI 上任何「启动」「授权执行」仍须禁用。

用户要求开发优先，完整人工 GUI 验收放在后期；本批不反复询问用户点击窗口，自动化结果必须如实记录。

## 仓库/版本边界
- 仓库：`w1608489012-star/zhangdeng`。
- **施工分支：`v2-workspace-core01`**；从 `v2-ui-shell01` 的 `a8e5660edb315783170c17a90dc941b3c0ed1bab` 创建。
- V2 界面已有位置：`v2/app/`；第14轮 HTML：`v2/design/round14/02_四页面原型/`；SHELL01 报告：`v2/construction/SHELL01_REPORT.md`。
- **V1 来源为同仓库 `src/super_brain/` 模块，绝对不写 `main`、PR #35、V1 安装目录、V1 用户配置与数据库。** 不复制一套平行实现替代 V1 安全逻辑，不修改旧 V1 文件，除非得到新授权。
- 原 SHELL01 和 V06—V09 实验及证据全部保留。
- 如果本地未同步最新分支，先安全 fetch；有本地未提交变更先保护，不 `reset --hard`/force push。

## 已核对源码事实（不是施工者可任意更改的假设）
阅读这些实际方法，不能仅凭本任务书二次猜测：
- `src/super_brain/automation.py`：`WorkspaceService(TaskService)`；`list_workspaces()` 返回每个工作空间及目标描述，`create_workspace(name,description,items)`、`update_workspace(workspace_id,name,description,items)`；`prepare_launch(...)`、`approve_launch(...)`、`execute_launch_request(...)` 分离、带权限/审计，**本批不可调用这些启动方法**。
- `src/super_brain/tasking.py`：`TaskService(LocalStore,sample_interval_seconds)` 持有共享技能、权限等服务。
- `src/super_brain/storage.py`：`LocalStore(Path)`、`workspace(id)`、`workspaces()`、`workspace_items(id)`，持久化有 `workspace_id`、`version`、`enabled`；`update_workspace` 会令 `version=version+1`，因此**无更改时必须由新适配层阻止写入**。数据库仅允许自动创建在临时测试目录；现有 V1 schema 由 `LocalStore` 维护，不要复制 DDL 或擅自迁移真实用户库。
- `v2/app/domain/workspace_state.py`：SHELL01 模型需要 **恰好两个** `tuple[str]` 合成目标，只有内存 revision；它不等于 V1 的 `(target_type,target_id)` 稳定身份和权限模型。**严禁把“演示文字目标”直接写到 V1 的 workspace_items**。
- V1 工程已有 `tests/test_sb005b_quick_commands.py` 等 `TemporaryDirectory + LocalStore + TaskService + WorkspaceService` 示例可参考测试隔离搭建。

## 施工范围与实施顺序
1. **先写映射与不变量测试，再接 QML。** 对外提供只读快照 DTO/VM（建议字段：`workspace_id`、`name`、`description`、`version`、`enabled`、`items`；每个目标带真实 `target_type`/`target_id`，可显示名称与缺失/受限状态不得伪造）。真实目标路径等敏感值只在用户明确需要时显示；日志默认脱敏。
2. 通过独立应用层 Adapter/Repository **调用已有** `WorkspaceService` 与 `LocalStore`，不在 QML 直接访问 SQL 或文件权限服务。需明确 Store/Service 初始化、关闭、错误模型、线程归属；从 Python 到 QML 只暴露必要只读/配置编辑方法。
3. 使用 `tempfile.TemporaryDirectory()` 构造全新隔离 SQLite 及必要的合成登记项。最低测试两条不同 ID 工作空间；不要访问真实电脑应用/个人目录。可使用 `WorkspaceService.create_workspace(..., items=[])` 建立不含可执行目标的样本，再验证名称/说明保存与持久化。若目标项测试必须要应用/目录，先在临时目录建立**不可执行的测试夹具**，仅进行服务级输入检查，不做任何 launch。
4. 在新 UI 配置模式（可选 `--dev-isolated-db`，或仅在测试注入）接入上述真实的业务服务，保证**默认启动仍为已有安全合成模式**；不可暗中切到 V1 默认数据路径。隔离模式须显著标注「测试数据库／不执行」。
5. 最少实现：列表加载/选择、编辑名称和说明、dirty 状态、保存到隔离库、reload/重开持久验证；目标编辑/排序如无法安全绑定 V1 ID，则保留禁用并标原因。切页保留草稿或明确请求丢弃，不能静默保存。
6. 对 `workspace_id` 和 `version` 做**保存前状态校验**：旧快照版本发生变化或记录被删/停用时拒绝无提示覆盖并重新加载。注意 V1 `WorkspaceService.update_workspace` 自身的签名不接收 `expected_version`；需要通过适配层/明确事务安全措施验证并记录竞态风险，不能仅声称有乐观锁。若无法做到安全原子校验，**本批先只开放只读列表 + 草稿展示，并把持久保存禁用**，报告缺口，不伪造通过。
7. 特别检查：保存失败不丢草稿；空名称/重复保存/无变化不增加版本；重开后版本和名称一致；错误状态有原因；结果只来自当前隔离数据库。任何后台线程不能越过 Store 的线程所有权。

## 禁止清单
- 不调用 `prepare_launch`、`approve_launch`、`execute_launch_request` 或任何真实程序启动/文件操作 API。
- 不使用用户的真实 V1 schema v12 数据文件，不执行迁移或覆盖，不执行系统级安装，不改用户系统 DPI、全局配置或权限。
- 不把纯合成 QML 测试写成真实 Windows 交互 PASS；不凭已有 V09 的成功替本轮冒领。
- 不为追求“看起来完整”先加更多无功能页面或虚构设备状态。
- 不得修改 `main`、自动合并 PR、推 Release。

## 测试与交付门槛
- 纯 Python 单测：至少包括空列表、两 ID 同名/不同名、选择与重新选择、dirty 保存、无变化、空名称、已删除记录、并发版本变化、模拟持久化失败、重启库持久化与错误无敏感泄露。只有真实测过才能标 PASS。
- Qt 程序性烟测：有条件时检查真实 `QQuickWindow` 的列表/选中/状态绑定；截图/人工 GUI 检查本轮继续 `NOT_RUN`。保留 SHELL01 16 项和 V09 80 项既有回归，不允许静默跳过原有失败。
- 用本机 Windows 普通权限运行并记录**实际命令、Python/PySide 版本、PASS/FAIL/SKIP 数**。不要求用户逐步点窗口。
- 新源码、测试、回归日志、`v2/construction/WORKSPACE_CORE01_REPORT.md` 均 commit + push 到 `v2-workspace-core01`；从 GitHub 远端回读并核对 SHA。
- 完工后报告：实际做到的是只读显示还是隔离 SQLite 配置保存；哪些安全不变量得到测试、哪些因竞态风险禁止保存；未来对接真正 V1 用户数据需要哪些单独授权。**本批不得宣称 V2 完工**。

## 推进纪律
这不是让 Codex 再编一份泛泛计划；按目标落实成源码和可执行测试。如发现技术安全阻断，优先给出最小可复现失败和诚实的部分交付，不要擅自放宽安全门槛。所有新源码继续上传 GitHub；验证后再决定是否有价值启动下一个纵向任务链。
