# FINAL-BATCH00-FIX01 修复与交付报告

## 范围与状态

本报告依据 `/tmp/final-batch00-windows-evidence/` 中的权威摘要和完整失败日志整理。证据包 48 个文件的 SHA-256 均通过；实际判定为 23 PASS、4 FAIL、1 BLOCKED，忽略旧包装器造成的无效重试记录。

FIX01 的五个范围已修复并形成提交。Windows 范围回归、28 范围完整回归及 REM-011/012 实际桌面 GUI 由 Grok Bot 执行；本报告不将静态检查写作运行通过。

## 五个范围

| 范围 | 根因判定与修复 | 合同保留 |
|---|---|---|
| `skill_core01` | 批准节点名 `test_skill_core01_is_the_only_newly_authorized_named_scope` 在测试源码中被改名，导致收集阻断。恢复该精确节点名，并在节点内保留完整 28 approved / 5 static_only 矩阵断言。 | 节点总数不变；锁定 runner 门禁未改。 |
| `skill_visible_fix01` | 5 个节点均在 QML 加载前被过期的 `PersonalSkillsPage.qml` SHA pin 拦截。既有 FIX01 已审阅持久工作空间绑定、搜索、类别筛选和排序等源码变化，更新对应来源 pin；未删行为断言或放宽检查。 | 保留原 6 个节点和五份 QML 身份检查。 |
| `gui_closure01` | 失败由过期合同造成：快捷键现从 V2 偏好读取并限定为应用内快捷键；Home 当前使用明确的“未接入文件搜索”文案；App shell 已增加经审阅的会话接线。保留现有快捷键、导航及身份合同，并将缺失状态断言改为核对当前完整文案。 | 12 个节点、43 个稳定 UI ID 不变；不注册系统全局热键。 |
| `gui_closure03` | `SettingsPage.qml` 通过 `fileStatus()` 的局部 `search` 引用读取 `persistentMode`；原断言要求不符合实现的 `fileSearch.persistentMode` 字面字符串。修正结构合同以检查实际 helper 和持久模式分支。 | 10 个节点不变，设备服务状态门禁不变。 |
| `gui_closure04` | 四个主要页面状态没有统一的可见证据状态对象，原测试确实无法找到 `coordinationEvidenceStatus`。在协调页增加状态标签：区分本地证据已读取与不可用/尚未读取，并保留“建议需回到来源复核”的边界；测试检查各主要分区中的禁用合成情境状态。 | 13 个节点不变；情境服务未连接时仍不能保存或触发草稿。 |

## Windows 包装器

Windows PowerShell 5.1 包装器使用 `Start-Process -Wait -PassThru` 等待进程，再刷新进程对象并记录真实 `ExitCode`。结构化 runner JSON 仍是范围状态的权威来源，进程退出码单独记录；已通过且属于同一 Bundle Commit 的范围继续跳过，不会被无条件重跑。没有修改锁定 runner 的业务门禁。

`windows_acceptance_summary.py --self-test` 使用无害模拟结果覆盖 PASS、FAIL、BLOCKED、ERROR、SKIP 与混合结果：各状态计数准确，退出码逻辑为 PASS/SKIP=0、FAIL=1、BLOCKED/ERROR=2，严重状态优先级为 ERROR、BLOCKED、FAIL。Windows PowerShell 实机验证留给 Grok Bot。

## 静态与合同核验

- `python3 v2/tools/test_runner.py list`：PASS；28 approved 与 5 static_only 范围可读，来源与清单锚点匹配。
- 批准节点清单：1,334 个总节点；28 个 approved 范围共 332 节点；5 个 static_only 保持关闭。
- `FeatureCatalog.js`：43 个互异稳定 ID。
- 修改后的 Python 文件通过 `py_compile`。
- `git -c core.whitespace=cr-at-eol diff --check`：PASS；`test_scopes.json` 保留原有 CRLF。
- Windows 运行回归及真实 GUI：未在 WSL 执行，等待 Grok Bot 原生验收。

## 提交与工具边界

- Windows 验收准备工具仍单独保留在历史提交 `e5e8c02dcf67ccd4f845119d6423c9372e74beec`。
- PS 退出码修复独立提交：`36f9bfff2552a17bcb29f15605cf0b71c422bcdc`。
- 五范围修复提交：`64283ccdc80519bc24b2ddcf1d5cfd66f1580116`。
- 分支：`v2-final-batch00`；原施工基线：`1d4aa31de981805b7e745043e9155b2c8e47b207`。

## Track X 集成状态

指定候选为 `v2-final-track-x01` / `48205b73eb163731ca7ab11ef262bff56e9f5beb`。本地原生 Git 获取入口失败后没有继续排查网络，已请求 Grok Bot Bundle 的 WSL 可读路径。收到并核验 Bundle 前，不宣称 Track X 已集成，也不生成最终集成 Bundle。

收到 Bundle 后需逐项协调共享测试、清单及源码身份，并补齐多层祖先链逐级父子创建时间核验与中间层 PID 复用确定性反例。REM-005 保持 MITIGATED、V03B 保持 UNRESOLVED、FILE-CORE03 保持 LOCKED；V1/main、28 个 approved 范围与 5 个 static_only 范围保持冻结。Batch 01 不启动，不合并 main，不发布。
