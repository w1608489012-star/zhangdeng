# FINAL-BATCH00-FIX01 修复与交付报告

## 结论

本批修复集中在测试合同与来源身份核验；没有修改产品业务源码、V1 或锁定 runner 的业务门禁。Windows 专属回归及 REM-011/012 可见 GUI 验收由 Grok Bot 执行，本报告不把静态检查称为 Windows 运行通过。

## 五个范围

| 范围 | 发现及处置 | 保留的合同 |
|---|---|---|
| `skill_core01` | `approved_nodes.json` 中包含不存在的节点 `test_skill_core01_is_the_only_newly_authorized_named_scope`。已用新节点 `test_approved_scope_matrix_preserves_all_approved_and_static_only_ranges` 替换，测试实际断言完整的 28 个 approved 范围与 5 个 static_only 范围。 | scope 仍为 20 节点；没有删除测试或扩大授权。全清单仍 1,334 节点。 |
| `skill_visible_fix01` | 旧 UI pin 对应 `c292846` 时的个人技能页。与现行 `PersonalSkillsPage.qml` 做版本差异核对后，确认后续变化是持久工作空间绑定、搜索/类别筛选/排序及相应调用说明；其他四个 pinned UI 文件内容未变。更新这一个 SHA-256。 | 保留原 6 个节点与五份 UI 身份检查；测试行为断言没有放宽。 |
| `gui_closure01` | 旧 Home 文案仍声称快捷键只作草稿，和当前 Settings 实际支持的 V2 偏好保存不符；快捷键也由当前偏好服务动态提供。更新为准确的应用内快捷键/全局热键合同。`App.qml` 整文件身份已从 `e2ec794` 后发生集成变化，审阅当前 shell 变更后将 pin 更新到现行 blob，并检查动态 Ctrl+K/Escape、应用级作用域及导航守卫。 | 维持 43 个 UI ID 和原 12 节点；不把快捷键描述成系统全局热键。 |
| `gui_closure03` | 当前提交已包含状态文案合同修正：Settings 仅在 `deviceCore04.enabled` 时报告“设备只读服务已接入”；未连接时说明“当前会话尚未接入设备监测”。对应测试对 demo、device lab、app lab 三种模式分别核对。 | 仅测试合同，无业务状态扩张。该修正已存在于 FINAL-BATCH00 基线，本 FIX01 保留并静态复核。 |
| `gui_closure04` | 当前测试 helper 为 CoordinationPage 显式注入 `ScenarioInsightBridge`；未提供时创建禁用 bridge，另用合成 `DraftAdapter` 测试草稿/保存失败状态。检查表明缺失的是测试上下文对象，不是产品建议数据。 | 维持 13 节点；合成 evidence 保持隔离，失败保存仍断言 dirty 状态保留。该接线已存在于 FINAL-BATCH00 基线，本 FIX01 保留并静态复核。 |

## 验证

- `python3 v2/tools/test_runner.py list`：PASS；锁定清单及 runner/catalog 锚点可读，33 个范围保持原分类。
- 静态结构核验：PASS；五个范围的源码 SHA、节点总数及函数/类节点名均匹配。
- 清单计数：PASS；28 approved、5 static_only、1,334 批准节点；`FeatureCatalog.js` 有 43 个互异稳定 ID。
- 修改 Python 文件 `py_compile`：PASS。
- `git -c core.whitespace=cr-at-eol diff --check`：PASS。`test_scopes.json` 保持仓库既有 CRLF；未改换行策略。
- 五个范围的 pytest/Windows 回归、完整 28 范围 Windows 回归及真实 GUI：本批未运行，交由 Grok Bot。

## 工具边界与历史

Windows 验收工具四文件独立提交：`e5e8c02dcf67ccd4f845119d6423c9372e74beec`。FIX01 业务测试合同和锁定清单更新另行提交，不与工具变更混在一个提交中。旧提交、原始验收日志及历史截图证据均保留。

当前分支：`v2-final-batch00`。FIX01 Commit、Tree、Parent、Bundle 文件与 SHA-256 以 Bundle 核验回执为准；这些最终对象身份不在包含自身的报告中自引用。

## 冻结边界

V1/main、FILE-CORE03 与五个 static_only 范围保持冻结。没有开启 Batch 01。完成 Bundle 交付后停止，等待 Grok Bot 验收。
