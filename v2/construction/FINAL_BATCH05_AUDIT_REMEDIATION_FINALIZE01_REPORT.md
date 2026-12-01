# FINAL-BATCH05-AUDIT-REMEDIATION-FINALIZE01 报告

## 结论

本轮完成已批准的工作流配置与手动运行权限解耦，并对工作空间 dirty 草稿的导航、关闭和失败恢复路径作定向核查与测试。结果是程序性候选，等待 Antigravity 安全专项复审及 Grok Bot 原生验证；不代表 Windows 原生 GUI 已通过，也不关闭 FIX02、Batch04 或 Batch05。

## 基线身份

| 项目 | 身份 |
| --- | --- |
| 分支 | v2-final-batch05 |
| 本轮父 Commit | 927848dc20ac3f54d5775c44c6ce798ee473e103 |
| 父 Tree | 0b6436e126d51216e4ac5815920726726efb1fb5 |
| 父 Commit 的父提交 | 739e4c1907d36dc2dd4c5209743b0ccb6e8ff53f |
| 父 App Tree | 88748be5300cd2a3a909088f3beddf228176a3e8 |
| 父报告 | FINAL_BATCH05_INDEPENDENT_GUI_AUDIT01_REMEDIATION_REPORT.md |
| 父报告 SHA-256 | 4e6c5a0ba23049732790d3c66d6d874982ec0d4a35df54564b02acbb830fdd2d |

工作树原有未跟踪 EE01 历史证据未清理、覆盖或整体暂存。本轮只将专门整理的证据目录纳入提交。

## 本轮实现

### DEF-AUDIT-05：四层工作流能力边界

1. **禁用态草稿查看与编辑**：独立工作空间步骤编辑器可在持久配置实验会话中显示。工作流选择仍拒绝已启用或已有授权版本的对象；草稿编辑仅针对已保存、停用且未授权的配置。
2. **持久配置许可**：新增明确的 persistent configuration capability，仅由隔离持久会话组合产生。保存使用既有 V1 WorkflowService、LocalStore 和 validate_definition，不建立新数据库或执行引擎。
3. **手动运行许可**：仍由独立 workflow-manual-run 参数控制，本轮没有传入、启用或默认恢复该参数。
4. **具体任务执行授权**：工作流授权、运行确认、目标授权及人工审批仍独立存在；配置许可不能代替其中任何一项。

仅配置模式下，工作空间步骤保存为禁用工作流配置。引用的工作空间必须存在，但界面明确说明不会核验应用身份、文件状态或运行资格。保存后仍为 enabled=False、authorized_version=NULL。运行、授权、恢复和继续执行入口由界面隐藏或禁用，并由后端能力门拒绝。直接调用审批 Bridge 也会因缺少 cross-module execution capability 被拒绝。

## 草稿与关闭保护核查

- 脏草稿在用户明确选择放弃前保持原值；SQLite 表计数在被守卫拒绝时不变。
- 普通导航和命令导航使用同一离页保护；继续编辑保留草稿，明确放弃才尝试准备目标导航。
- 导航预检失败、读取/丢弃失败或实际导航未提交时，不清除草稿；导航未提交会恢复草稿快照并清除一次性授权。
- 关闭前授权绑定当前草稿身份。实际关闭门会重新比较身份；状态变化、stale 或 unresolved 会拒绝。
- 关闭时草稿不会在既有关闭门全部通过前销毁。关闭失败恢复窗口、草稿和提示，并清除旧的一次性关闭授权。
- SessionLifecycleCoordinator 先执行所有检查，再顺序关闭资源。隔离资源清理现记录已完成回调的索引；重试时从拒绝的回调继续，不重复调用已完成回调，且工作流存储和临时目录留到所有资源所有者完成后才关闭。

边界：这不是跨所有业务 Bridge 的事务回滚机制。若某个非根资源已成功关闭、后续另一个资源随后失败，系统不重新构造已关闭的 Bridge。本轮程序证据证明草稿及核心隔离资源不被提前销毁、一次性授权不复用、已完成清理步骤不重放；不声称任意关闭失败后所有页面服务均可原地恢复。该边界列入原生复验和独立安全复审。

## 缺陷矩阵

| 项目 | 本轮状态 | 证据与保留项 |
| --- | --- | --- |
| DEF-AUDIT-01 | 待原生验证及独立复审 | 导航上下文、对象定位和被拦截动作恢复由父候选既有修复承接；本轮定向复验 dirty 导航失败仍保留草稿。 |
| DEF-AUDIT-02 | 待原生验证及独立复审 | Ctrl+K 导航与普通导航采用同一草稿守卫；真实键击复验交 Bot。 |
| DEF-AUDIT-03 | 待原生验证及独立复审 | 关闭检查先于清理；一次性关闭授权绑定草稿身份，关闭失败恢复草稿。完整 Windows 进程生命周期未测。 |
| DEF-AUDIT-04 | 待原生验证及独立复审 | 继承父候选 ZDButton 样式修复；本轮相关页面范围定向回归通过，实际窗口颜色仍待 Bot 原生复验。 |
| DEF-AUDIT-05 | 已实施，待安全专项复审 | 编辑与持久配置和运行权限分离；本候选不包含手动运行许可。 |
| DEF-AUDIT-06 | 待原生验证及独立复审 | 继承父候选 Bridge 未连接时的拒绝式 fallback 与类型化属性修复；真实未连接桌面状态仍待 Bot 核验。 |
| DEF-AUDIT-07 | 未批准、仍阻断 | 未修改安全插件钉定。当前 main.py 哈希不在旧安全插件允许列表中，final_batch01 运行门失败关闭。 |
| DEF-AUDIT-08 | 清单同步候选、锁不变 | 仅同步已核验的批准源码 pin；五个 static_only 范围未运行。 |

## 定向 EE01 结果

本轮只运行新增及受影响的已批准范围，没有重跑完整 29 范围矩阵。

| 范围 | Verify | Run | 结果 |
| --- | --- | --- | --- |
| gui_closure04 | 20261201T113537702456Z | 20261201T113546026198Z | VERIFIED；21 PASS |
| function_closure02 | 20261201T113539719608Z | 20261201T113602450762Z | VERIFIED；17 PASS |
| function_closure03 | 20261201T113541212982Z | 20261201T113610560701Z | VERIFIED；20 PASS |
| product_realuse12 | 20261201T113542669704Z | 20261201T113621055789Z | VERIFIED；11 PASS |
| product_realuse13 | 20261201T113544301053Z | 20261201T113641334030Z | VERIFIED；23 PASS |
| **合计** | **5 VERIFIED** |  | **92 PASS，0 FAIL，0 SKIP，0 ERROR** |

RED 证据：
- 20261201T110708545834Z：缺少持久配置许可和工作空间步骤编辑入口的反例，20 PASS、1 FAIL。
- 20261201T112918922179Z：部分资源关闭失败后已完成回调被重放的反例，20 PASS、1 FAIL。

20261201T113448292660Z 保留了一次测试编写阶段的 Python 语法错误记录；该记录不是产品测试结果，修正测试语法后由最终 21 PASS 运行取代。其原始文件未删除。

此前 final_batch01 最新运行证据 20261201T073527125404Z 为 10 PASS、1 FAIL：唯一失败发生在受限安全插件的子进程调用门，因 main.py SHA 不匹配而拒绝子进程。该测试未在本轮重跑；不得绕过该门或更新插件 pin。本轮也未执行完整 29 范围回归及真实 Windows 可见 GUI。

## EE01 清单和源码身份

- test_scopes.json 仍为 34 个范围：29 approved、5 static_only。
- approved_nodes.json 与本轮父提交逐字节相同，SHA-256 为 3e306f1ee43da05e596c4662dd1fef5c0404dcfd3cabd34602a95072ea9f8268；没有增删批准节点。
- 清单非源码 pin 合同字段与父版本相同。本轮仅对 25 个 approved 范围更新受影响文件的精确源码 pin，涉及六个源码文件；所有 approved 源码 pin 复算为 0 个不匹配。
- test_runner.py 规范化 SHA-256 为 17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534；清单当前 SHA-256 为 7fda7ba87cc7689d6865db41dc78842c02b31cb68fca3566280af8d7c6270315，runner 常量与实际一致。
- 安全插件文件 SHA-256 仍为 d8e95a0a1411ef832c365a33c601bb0ef0c283c939537f17f5bce7eafbf90f64；本轮未改插件内容或其安全钉定。
- 五个 static_only 范围仍锁定且未执行：app_security、knowledge、v09_safe、v1_safe、v2_full。
- 11 个 @v09 外部源码 pin 未从外部取得或读取；v09_safe 保持 static_only，不能将这些 pin 标作来源已验证。完整逐范围、逐文件身份记录见 verification 目录的 approved-scope-source-identity.json。

## 修改文件

产品与测试：
- v2/app/domain/workflow_center_lab.py
- v2/app/main.py
- v2/app/qml/pages/WorkflowCenterPage.qml
- v2/app/tests/test_gui_closure04.py
- v2/app/workflow_center_bridge.py
- v2/app/workspace_core_bridge.py

EE01 精确 pin 同步：
- v2/tools/test_runner.py
- v2/tools/test_scopes.json

交付文档：
- 本报告
- FINAL_BATCH05_AUDIT_REMEDIATION_FINALIZE01_SECURITY_REVIEW.md
- FINAL_BATCH05_AUDIT_REMEDIATION_FINALIZE01_BOT_REVALIDATION_SOP.md

原始 RED/GREEN、verify/run 日志与总结、byte-exact main.py 与候选代码差异位于 source-diffs.zip；来源身份及 SHA256SUMS 均位于 v2/verification/FINAL_BATCH05_AUDIT_REMEDIATION_FINALIZE01/。

## 未关闭责任与边界

- DEF-AUDIT-07：安全插件 main.py 钉定未获批准更新，final_batch01 执行仍为发布阻断。
- DEF-AUDIT-05：限制权限解耦候选待 Antigravity 独立安全专项复审。
- DEF-AUDIT-01/02/03/04/06：待 Bot Windows 原生验证与独立复审。
- N-05 仍 PARTIAL；D-UAT02-02 仍 OPEN。
- FILE-CORE03 仍 LOCKED；V03B 仍 UNRESOLVED；REM-005 仍 MITIGATED。
- 双主题、双密度的真实可见渲染及 Windows 输入法没有在本轮验证。
- V1/main 未修改；不推送、不合并、不发布、不启动 Batch06。

本报告不在自身内容中嵌入最终 Commit SHA；最终本地 Git Commit、Tree、Parent、App Tree 和报告 SHA-256 随交付回执提供。
