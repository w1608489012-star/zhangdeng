# FINAL-BATCH00-FIX01 修复与 Track X 集成报告

## 范围与结论

本报告涵盖基线 `1d4aa31de981805b7e745043e9155b2c8e47b207` 后的 FINAL-BATCH00 FIX01 修复，以及批准的 Track X 提交集成。Windows 原生 28 范围回归与 REM-011/012 实际桌面 GUI 验收尚未在 WSL 执行，交由 Grok Bot 完成。

原 Windows 证据包 `/tmp/final-batch00-windows-evidence/` 共 48 个文件，SHA-256 核验通过；权威判定为 23 PASS、4 FAIL、1 BLOCKED。旧包装器的误重试结果未作为判定依据。

## FIX01 五个范围

| 范围 | 根因判定与修复 | 保留合同 |
|---|---|---|
| `skill_core01` | 批准节点名 `test_skill_core01_is_the_only_newly_authorized_named_scope` 被改名，导致收集阻断。恢复精确节点名，并在同一节点中保留 28 approved / 5 static_only 完整矩阵断言。 | 节点总数不变；锁定 runner 门禁未改。 |
| `skill_visible_fix01` | 5 个节点均在 QML 加载前被过期的 `PersonalSkillsPage.qml` SHA pin 拦截。既有 FIX01 已审阅持久工作空间绑定、搜索、类别筛选和排序等源码变化并校准对应 pin；未删除行为断言或放宽检查。 | 保留 6 个节点和五份 QML 身份检查。 |
| `gui_closure01` | 失败来自过期合同：快捷键现由 V2 偏好提供并限定为应用内快捷键；Home 使用明确的“未接入文件搜索”状态；App shell 已包含审阅过的会话接线。更新具体文案与来源身份合同。 | 保留 12 个节点、43 个稳定 UI ID；不注册系统全局热键。 |
| `gui_closure03` | `SettingsPage.qml` 通过 `fileStatus()` 的局部 `search` 引用读取 `persistentMode`；原断言要求不符合实现的 `fileSearch.persistentMode` 字面字符串。合同改为检查实际 helper 与持久模式分支。 | 10 个节点不变；设备服务状态门禁不变。 |
| `gui_closure04` | 缺少可见的统一证据状态对象，原测试在主要分区均找不到 `coordinationEvidenceStatus`。协调页新增状态标签，区分本地证据已读取与不可用/尚未读取，并说明建议须回到来源复核。测试检查各主要分区的禁用合成状态。 | 保留 13 个节点；情境服务未连接时仍不可保存或触发草稿。 |

## Windows 包装器

Windows PowerShell 5.1 包装器用 `Start-Process -Wait -PassThru` 等待子进程后读取真实 `ExitCode`，并与权威 runner JSON 状态分开记录。已通过且属于同一 Bundle Commit 的范围跳过，不会无条件重跑。锁定 runner 的业务门禁未修改。

`windows_acceptance_summary.py --self-test` 通过无害模拟结果覆盖 PASS、FAIL、BLOCKED、ERROR、SKIP 和混合状态；各状态计数及退出逻辑通过。Windows PowerShell 实机验证仍由 Grok Bot 执行。

## Track X 导入与集成

Grok Bot 交付 Bundle：`/tmp/zhangdeng-final-track-x01.bundle`，字节数 `27162507`，SHA-256 `6c74e50567201c504affddfe7c0d6ac906b49001a1a864626a6029a00db264c1`。Bundle 完整历史与 ref 核验通过，使用原生 Git 导入，没有重置现有分支。

批准候选：

- 分支：`v2-final-track-x01`
- Commit：`48205b73eb163731ca7ab11ef262bff56e9f5beb`
- Tree：`29e0313841e426aca8fadd3f465785f2bf369547`
- Parent：`fc463da6e4176e35784c90edac4ce77c8e081d16`

集成提交为保留双边历史的原生 merge commit `fcd0d48b943b742bdf2ed59534a8d2f77774e437`，Tree `e1adf0f6860bcc48dfb1237a4d3bb97542fa6973`，Parents 为 `b82732287a0dc0f7a3e1cc58635624d8f2f41cb8` 与批准候选 `48205b73eb163731ca7ab11ef262bff56e9f5beb`。

保留的 Track X 成果包括 HWND owner PID 归属、已登记应用子孙绑定、跨进程授权混淆防护、PID/创建时间身份校验、REALUSE05 测试修复、真实 GUI 取图与 Windows 原生预检工具，以及原始截图和证据。历史 Track X 报告及其三个 SHA-256 sidecar 均核验通过。原提交所附证据仍记录 8/8 合成身份用例与 REALUSE05 7/7 通过；这些是既有 Windows 证据，本轮未重跑 Windows 回归。

### 祖先链逐级创建时间核验

对 Track X 逻辑补齐了逐跳父子创建时间检查，覆盖窗口刷新枚举绑定和执行前实时绑定。每跳校验当前父进程创建时间不晚于子进程，比较可用的历史身份记录，并将整条已验证祖先链的 PID、创建时间、映像和登记目标一起记录。链路缺失、身份不可确认、父子时间倒置、PID 复用或目标记录冲突均失败关闭。

确定性合成身份验证共 12/12 通过，包括合法多层链、相同时间刻度、直接祖先 PID 复用、中间层 PID 复用造成父链时间倒置、中间祖先身份缺失、祖先退出、子 PID 不在进程快照以及创建时间不可比较。中间层反例中叶进程晚于链上两个祖先，但中间进程早于其当前父 PID；逐跳校验拒绝该链，而仅比较叶进程与所有祖先会错误放行。结果保存在 `v2/construction/track-x01-evidence/identity-verify/ancestor-created-synthetic-cases.json`。

### 共享清单与 runner

没有覆盖任一方整份清单。合并后保留 FIX01 的 28/5 范围集合、恢复的 skill_core01 节点、GUI 测试合同及既有 pin；纳入 Track X 的 REALUSE05 与窗口后端 pin。最终仅按最终源码校准 `product_realuse05` 的 `registered_application_windows.py` pin，并重算 `test_scopes.json` 锚点。`test_runner.py` 的 RUN_SCOPES、SCOPE_IDS 与安全门禁保持原值；只更新目录哈希锚点。最终所有 repo 内来源 pin 均匹配。

## 最终静态与合同核验

- `python3 v2/tools/test_runner.py list`：PASS，28 approved 与 5 static_only 范围可读。
- `python3 v2/tools/windows_acceptance_summary.py --self-test`：PASS，6 类模拟组合通过。
- 1,334 个库存节点一致；其中 28 个 approved 范围共 332 节点。
- 5 个 static_only 范围保持锁定；`FeatureCatalog.js` 有 43 个互异稳定 UI ID。
- 全部受影响 repo 内源码 pin 匹配；catalog、approved_nodes 与规范化 runner 哈希链一致。
- 修改后的 Python 文件通过 `py_compile`；Git whitespace 检查通过，`test_scopes.json` 保留 CRLF。
- 相对 FINAL-BATCH00 基线 `1d4aa31`，没有 `src/` 或 `v1/` 路径变化；V1 冻结路径核验通过。
- Windows 原生回归及真实桌面 GUI：本轮未执行，交由 Grok Bot 统一验收。

## 提交、冻结与后续责任

FIX01 历史提交保留：包装器修复 `36f9bfff2552a17bcb29f15605cf0b71c422bcdc`、五范围修复 `64283ccdc80519bc24b2ddcf1d5cfd66f1580116`、修复报告 `b82732287a0dc0f7a3e1cc58635624d8f2f41cb8`。Windows 验收准备工具的独立历史提交 `e5e8c02dcf67ccd4f845119d6423c9372e74beec` 保留。

REM-005 保持 MITIGATED；V03B 历史根因保持 UNRESOLVED；FILE-CORE03 保持 LOCKED。V1/main 不变，Batch 01 不启动，不合并 main，不发布。最终统一 Bundle 的路径、哈希和独立恢复回执见交付目录中的 sidecar 与最终交接信息。
