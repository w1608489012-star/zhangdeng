# FUNCTION-CLOSURE02-FIX01 报告

## 交付身份

- 仓库：`w1608489012-star/zhangdeng`
- 分支：`v2-function-closure02-fix01`
- 指定父 Commit：`3631be52c238db5b1b62c8a02930a4165c076036`
- 指定父 Tree：`988147432ded10955e9c4bf1ebbbf942ab28a114`
- 本地源码来自无 `.git` 元数据的导出目录。原生 Git 工作树状态及 `git diff --check` 为 **BLOCKED**；安全测试通过 EE01 入口执行，远端交付使用 GitHub Git 数据接口并以指定父 Commit 作父提交。

## 修复范围

本批仅收口工作流配置实验的关闭及离页保护，没有增加工作流执行能力或更改 V1。

### FC02-01｜关闭保护

- `WorkflowCenterLabAdapter.prepare_close()` 按 UNKNOWN、待确认预览、未保存草稿的顺序拒绝关闭，并给出对应状态。安全状态返回允许。
- `close()` 先执行同一预检；不再静默清除待确认令牌，也不绕过未保存草稿保护。UNKNOWN 只可经独立只读核验解除。
- `WorkflowCenterBridge` 暴露待确认状态、关闭提示与 `prepareClose()`。应用关闭前会检查工作流模块；关闭提示提供继续编辑、明确放弃草稿、返回预览或明确取消等操作。
- 只读复核后若仍有草稿，会再次要求用户明确处理。没有新增强制丢弃 UNKNOWN 的路径。

### FC02-02｜统一导航保护

- 主窗口在统一 Shell guard 中同时检查 UNKNOWN、待确认预览和草稿。
- `ShellBridge.navigate()` 与 `prepare_navigation()` 在被 guard 拒绝时发出导航阻断信号，因此普通路由及直接调用 Shell 的入口使用相同守卫。
- Ctrl+K 选择和“返回搜索”保留被阻断的导航意图；用户明确取消预览、放弃草稿或完成只读核验后，才可继续原导航。取消操作只消费本次预览令牌，不写工作流配置。
- 工作流页面增加安全取消当前待确认意图的入口。取消失败时保留令牌与页面状态，不清空 UNKNOWN。

## RED → GREEN 与测试

测试范围由原 `function_closure02` 的 12 个节点扩为 17 个：原 12 项全部保留，新增 5 个精确节点。批准节点清单从 1,138 增至 1,143，只有本批这 5 项追加；五个 `static_only` 范围的节点数与执行模式未变。

| 阶段 | EE01 运行 | 结果 |
|---|---|---|
| RED（修复前） | `ee01-20261122T124618552727Z` | 17 collected，12 passed、5 failed、0 skipped、0 errors，退出码 1。五个新增关闭/导航节点均复现失败。 |
| 中间复跑 | `ee01-20261122T125053453482Z`、`ee01-20261122T125154445591Z` | 分别 15/17、16/17 通过。复核后修正了测试操作路径：待取消预览由实际 QML 页面创建；返回来源测试先从不同来源导航，避免目标页与当前页相同。对应原始失败日志和摘要一并保留。 |
| GREEN 前核验 | `ee01-20261122T125311088614Z` | 精确收集并校验 17 个节点，退出码 0；尚未执行测试。 |
| GREEN | `ee01-20261122T125312817233Z` | 17 passed、0 failed、0 skipped、0 errors，退出码 0。 |

验证运行环境为隔离 Python 3.12.4、pytest 7.4.4、PySide6 6.8.3；EE01 安全插件和 offscreen/software Qt 环境启用。完整脱敏原始日志及 JSON 摘要位于 `v2/tools/evidence/`：

- RED：`ee01-20261122T124618552727Z-run.log`、`ee01-20261122T124618552727Z-summary.json`
- GREEN 收集：`ee01-20261122T125311088614Z-collect.log`、`ee01-20261122T125311088614Z-summary.json`
- GREEN 执行：`ee01-20261122T125312817233Z-run.log`、`ee01-20261122T125312817233Z-summary.json`
- 中间复跑：`ee01-20261122T125053453482Z-run.log`、`ee01-20261122T125053453482Z-summary.json`、`ee01-20261122T125154445591Z-run.log`、`ee01-20261122T125154445591Z-summary.json`

新增节点覆盖：

1. UNKNOWN、待确认预览及草稿的关闭预检；只有明确解决后才允许关闭。
2. 写入后 UNKNOWN 阻止窗口关闭；独立只读复核后可以正常关闭，隔离数据库运行记录不增加。
3. 未保存草稿关闭时先询问；继续编辑保留草稿，明确放弃后不产生数据库写入。
4. 待确认预览关闭时必须明确取消；之后仍单独处理草稿。
5. 普通 Shell 导航、Ctrl+K 工作空间选择、返回来源搜索均受统一离页守卫保护；显式放弃后才继续导航，SQLite 配置计数不变。

同一精确范围继续验证既有工作流创建、修改与版本冲突、软删除、取消与重放阻断、独立数据库回读、UNKNOWN 恢复及 offscreen QML 保存预览交互，共 17/17 通过。没有运行其他测试范围；五项 `static_only` 未执行。

补充检查：修改后的 Python 文件 `compileall` 退出码 0；修改文件 UTF-8 文本末尾空白扫描为 0。EE01 `list` 成功，报告批准节点合计 1,143，五个静态范围数量分别为 479、62、104、277、80，仍均为 `static_only`。

## 安全边界与遗留

- 只在临时隔离 SQLite 和合成工作空间中运行程序性测试；没有调用工作流启动、运行器、审批、外部程序或实际执行消费者。
- `src/`、V1 `main`、V1 原有测试、正式数据及整体视觉路线未修改。
- MMLR：Model **PASS**（隔离工作流状态与资源关闭约束经定向测试）；Material **PARTIAL**（复用现有微光颜色令牌，未做视觉路线调整）；Lighting **PASS（程序性）**（草稿、预览取消、UNKNOWN 的提示和明确选择经 offscreen 交互测试）；Rendering **PARTIAL**（Qt offscreen 程序交互通过，真实 Windows 可见 GUI 未授权且 **NOT_RUN**）。
- 原生 Git clone/worktree 和 `git diff --check` 仍为 **BLOCKED**，不以 EE01、API Tree 或程序测试冒充原生 Git 验证。
- V03B 仍为 `UNRESOLVED`；FILE-CORE03 仍为 `LOCKED`。

最终远端 Commit 与 Tree 由本次交付记录给出；本报告不把程序性测试结果表述为真实 GUI 验收。
