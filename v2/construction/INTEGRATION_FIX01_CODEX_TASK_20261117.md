# 掌灯 V2｜INTEGRATION-FIX01：工作空间切换、计划与历史的状态一致性

日期：2026-11-17
状态：**隔离开发授权**，不是 V2 全产品/架构定稿，不是正式真实数据接入。
审查母本：`v2/construction/INTEGRATION_AUDIT01_REPORT_20261117.md`（先读）。

## 0. 分支和施工原则
- 仓库 `w1608489012-star/zhangdeng`，施工分支：**`v2-integration-fix01`**；从 CORE04-FIX01 已核对提交 `ff3c02aaa9d2bcbd4e6f6e42f0d0d398e5d60ec8` 创建。
- 在 Windows 现有 venv 下**实际改代码、运行自动化并提交远端**；不要交一份口头计划就结束，也不要求用户逐页人工 GUI 点击。
- 保护本地未提交更改，不执行 `reset --hard`、force-push、不改 V1 `src/` 或 `main`，不发布、不合并 PR、不系统安装或提权。
- 只在 `--dev-isolated-db --dev-plan-lab` 使用临时 SQLite、合成非可运行目标；默认模式不加载 V1 模块/数据库。
- 不创建额外业务页面、不重写 V1 QuickCommandService、WorkspaceService、TaskService、LocalStore 的存储/权限逻辑；不开放真实执行、授权、文件或窗口操作。Qt 架构继续候选。
- 先写**真正的交叉模块失败测试**，验证审查推导是否能重现；如果不能重现，要根据实证修正审查判断，不得强行改代码造 bug。

## 1. P1：工作空间 A → B 时计划归属不混乱
目前列表 `WorkspaceCoreBridge.selectWorkspace()` 和 Ctrl+K 的 `CommandNavigation.confirm_selection()` 分别直接选 WorkspaceEditor。CORE03 `PlanPreviewAdapter` 的 preview 属于某一个已保存空间，独立于编辑器的当前选择。

实现一个**狭窄且可共同复用的切换守卫/协调方法**（设计由 Codex 在审阅现有对象关系后确定，尽量少增代码）：
1. A 已有待授权、stale 或 UNKNOWN 且未安全结束的预览时，**不允许**通过工作空间列表或 Ctrl+K 静默切到 B。保留 A、其草稿、待处理 preview 和来源搜索上下文；提示“请先取消并核查 A 的计划，不能直接切换”。
2. 切换守卫**不得主动调用任何有写入副作用的取消**；用户显式点“取消计划并核查”后，V1 cancel 真正写入并完成核验，才允许切到 B。如结果 UNKNOWN，不能抹去 A 风险而宣称成功。
3. 已取消且核验成功后 A→B：旧 A preview 的原始 run/task/audit 记录**仍完整保留**在隔离 SQLite 供 CORE04 阅读，但新的 B 页面不得继续把它展示为“当前 B 的计划”。允许通过安全**仅内存视图重置/归属更改**关闭旧已结清视图，不能删审计、重用旧 ID、自动生成 B 计划。
4. 用户试图切到**同一个 ID**时，仍需沿用 CORE02-FIX01 的版本重新读取与脏草稿/冲突保护；不能为了切换守卫重新引入同 ID v1/v2 并发缺陷。
5. 顶部 Ctrl+K 搜索与侧栏列表两条入口必须共用同一守卫，不得只修 QML `onClicked` 路径；搜索来源/查询/选中 command ID 保持。
6. 用户离开整个工作空间页面和正常退出仍沿用 CORE03 的预览取消/核验路径，不能增加双重取消。异常未知状态不静默重试。

## 2. P1：CORE03 显式操作后 CORE04 历史同步
1. 点击“生成启动前计划”并**确实产生 task/run** 后，历史区无需用户再点刷新，即可看到同一工作空间新记录为待授权。点击显式取消后，刷新出的同一条记录应从等待授权转为“已核验取消”或“需核查”，严格以持久事实为准。
2. 预览失败但发生部分写入/取消不确定时，历史显示真实可读记录且保留 UNKNOWN 证据不足，不得推断“没记录”或“已安全取消”。
3. 历史刷新必须走现有 `WorkspaceHistoryAdapter.refresh(expected_workspace_id=...)` 等**纯 SELECT**，不得从查询逻辑触发 V1 prepare、cancel、approve、execute；要用 `connection.total_changes`、Mock 失败断言证明没有额外写操作。预览/取消本身的预期写入必须单独计数，不混同为“历史写入”。
4. 信号/事件应只在显式动作后发一次有界的刷新或调度，不要用户每输入一个字、每触发 `workspaceCore.changed` 就重复查 DB。反复点击/重复信号不得新建多条任务。
5. B 当前被选中后，只读历史必须按 B 的稳定 workspace ID 展示，不能混入 A 的 run；同名工作空间也不能串组。
6. 当页面被销毁时自动取消旧预览，后续再进入工作空间页需要按真实 ID 更新历史；不能将旧 cancelled 状态误读为当前仍待授权。

## 3. 限制范围：P2 暂不扩张
- 对独立桥接/模型的状态同步仅做必要的最小协调；不要为了修两项 bug 自创庞大事件总线、并发服务或新的持久存储。
- 首页 `HomePage.qml` 目前清楚声明合成样例。可在报告中标为「暂未接入」，但**本批不接入设备监测、运行器或真实指标**。
- 保留原第14轮 UI 的布局结构，不重复做四页面空壳，不冻结 Qt 技术选择。

## 4. 自动化验收门槛
必须至少有以下**跨模块**测试（分开写 service 与 offscreen QML；用真实 V1 合成 store/服务）：
- A 待授权计划→工作空间列表选 B：必须阻止，无隐式 cancel/approve/execute、新 task/run，A 仍被选中，A 计划与草稿保持；文本说明明确。
- 同场景用 Ctrl+K 选 B：相同结果，原 query/source/selected command ID 不丢。
- 显式取消 A 且持久证据核验成功→切 B：允许，B 不展示 A 计划；切回 A 历史仍可查到已核验取消。
- A 取消出现 UNKNOWN 或部分写入未知→切 B：不虚报安全，不能清除风险。
- A 没有计划时切 B：正常；A/B 同名不同 ID 仍正确；A dirty 草稿的原有防丢规则仍生效；同 ID 外部 v2 更新遵循 FIX01 版本规则。
- A 生成预览→无需点历史刷新即可显示待授权；取消→自动显示 verified_cancelled 或 UNKNOWN，历史读本身不写库；重复 UI 事件不得重复创建任务。
- 预览正常退出、切页返回、搜索来源恢复、900×650 offscreen QQuickWindow 的基本控件仍可用；默认模式依旧无 V1 导入/访问。
- 与 `permission=workspace.launch` 的 CORE04-FIX01 相关测试必须通过。完整人工可见 GUI 验收仍为 `NOT_RUN`。

复跑基线：
- V2 全量至少包含现有 100 项 + 本轮新增交叉模块用例；不要为了维持 100/100 删除测试或掩盖 SKIP。
- V1 快捷命令 19 项、V1 `test_v03c.py` 32 项、V09 80 项（Windows 平台相关 30 SKIP）、CORE01/02/03/04 定向回归，记录各实际数和退出码。
- Windows 普通权限；记录实际 Python、Qt、SQLite 版本、`QT_QPA_PLATFORM=offscreen` 使用范围及编码设置；保留失败复现的 RED 日志、修复后的 GREEN 和全量证据。
- 任何未覆盖人工 GUI、真实用户数据库、正式授权/执行，继续 `NOT_RUN`，不得虚报 PASS。

## 5. 交付
- 增量源码、测试和证据提交并推送 `v2-integration-fix01`。
- 完整报告：`v2/construction/INTEGRATION_FIX01_REPORT.md`，包含缺陷复现、跨模块事件顺序、协调不变量、真实数据库副作用、所有回归命令与失败/跳过统计、仍未覆盖项。
- 完成后回读远端实际 SHA。**不合并 V1 main、不发布、不碰真实数据。**
