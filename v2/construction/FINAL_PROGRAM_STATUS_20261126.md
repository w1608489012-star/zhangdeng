# 掌灯 V2｜工程协作与阶段成果归档

- 归档日期：2026-11-26
- 工程口号：一个灵活的胖子
- 文档性质：总控管理状态快照；不是施工验收报告，不是发布许可。
- 当前阶段：FINAL-BATCH00 / FIX01，整体 PARTIAL。
- 归档基线：`v2-product-realuse14-fix01`，`b0fd819fcf17b450e22f37f4c3d9d46eb2b8408b`，Tree `8185443da4bb967ade64423c5f6afc6f1af3b4bf`。
- 独立管理归档分支：`v2-management-status-20261126`。不合并至 main，不替代实际施工分支，不以本次管理文档提交冒充原生源码交付。

## 1. 当前固定分工

| 角色 | 职责 | 当前任务 |
|---|---|---|
| 用户 / 产品负责人 | 产品取舍、授权、最终设计及发布裁决 | 确认关键产品决策；不承担常规命令执行 |
| ChatGPT | 总控、任务书、架构协调、验收裁决、风险与台账维护 | 集中收口 Batch 00；维护后续五批路线 |
| WSL Codex CLI | 主线源码施工、通用检查、原生 Git 本地提交及 Bundle | FIX01：修复五个异常范围，交付新提交 |
| Grok Bot（普通 Windows 原生环境） | Bundle 接收、Windows 原生回归和真实 GUI 验收、非强制远端同步、Track X | 验收工具实机验证；接收 FIX01 后完成回归及 GUI |
| Antigravity | 独立审查，不替代施工 | 暂待命；Batch 03 设计冻结与 Batch 05 发布验收两次关键复审 |
| Windows Codex | 备用，当前不承担正式验收 | 待命；不重复排查沙箱/GCM，不与 Bot 同时写同一仓库 |

工程流程：总控任务书 → WSL 独立施工及提交 → Git Bundle（SHA-256、Commit、Tree、Parent、恢复核验）→ Grok Bot 独立 Windows 工作树 → EE01 批准回归与必要真实桌面验收 → 证据归档 → 原生非强制 Git push → 远端身份核验 → 总控裁决。禁止用 GitHub API 拼装提交代替业务源码原生 Git 交付；本管理文档为独立的文档归档。

## 2. 工程基础设施成果

依据施工与验收方报告（总控未亲自实机复跑）：

- Windows Codex 先后出现 GCM 子进程权限错误、.git 写入限制及 AppContainer 低完整性令牌；用户调整界面权限后，临时仓库本地 Git 写入通过，但实际令牌、GCM 与桌面门槛仍未全部通过。停止重复排障。
- WSL Ubuntu 24.04 的 ext4 原生独立仓库已建立，指定已提交基线迁移成功；原生分支、暂存、提交、Bundle 往返均已验证。WSL 远端网络/代理及测试依赖仍有阻断，不是 Windows 验收的替代品。
- Windows Bot 实测非 AppContainer、中完整性、未提权、WinSta0\\Default 交互桌面；成功接收 WSL Bundle、建立独立验收工作树、原生 GitHub fetch。首次检出前设置 core.autocrlf=false，避免检出字节污染。
- Windows 验收仓 3,674/3,674 个检出文件与提交 Blob 字节一致；git fsck 通过；26 个变更文件与施工范围相符，src/ 等冻结路径未修改。已确认远端父基线可见，未推送 Batch 00。

## 3. Batch 00 已交付身份（本地，不是远端交付）

| 项 | 值 |
|---|---|
| 施工分支 | v2-final-batch00 |
| WSL 本地施工 Commit | 1d4aa31de981805b7e745043e9155b2c8e47b207 |
| Tree | b9c6f6569d8d5f8f763dda55150854605236124f |
| Parent | b0fd819fcf17b450e22f37f4c3d9d46eb2b8408b |
| Bundle SHA-256 | 2c9c4ac548facd2e81844444afceefa280c1af35e9657fe0560d54da9dac564b |
| Windows 验收报告 | FINAL_BATCH00_WINDOWS_ACCEPTANCE_REPORT.md |
| 报告 SHA-256（交付方提供） | c8efb721804bd5253c72ff7fa481d0878de74e8762a53590b632e26781888d2d |

WSL 源码整改 REM-009/011/012 已提交；Windows 侧接收及身份核验通过。原施工提交保留，不 amend、不 rebase。当前 FIX01 尚未报告新施工提交或 Bundle。报告及原始证据暂保存在交接方，本文不声称其已全部上传 GitHub。

## 4. Batch 00 实际验收结论

**PARTIAL，不得宣布完成，不得提前进入 Batch 01。**

- EE01 库存：33 个范围、1,334 个批准节点（含 5 个 static_only 范围的库存节点；28 个可执行范围共 332 节点）。五个 static_only 未运行。v09_safe 的 11 个外部源码 pin 不在当前仓库，保持未验证。
- verify：27 PASS / 1 BLOCKED。run：23 PASS / 4 FAIL / 1 BLOCKED，11 个失败节点；4 个 SKIP（REALUSE05 ×3 HWND 归属，REALUSE06 ×1 symlink 策略）。28 个范围通过率 82.1%，不是产品完成度。runner 强制 offscreen，不能当作真实 GUI 验收。
- REM-009：34 条历史 pin 漂移已复现及校准（27 条尾部污染 pin、7 条 ShellBridge 历史 pin），另有 function_closure02 的 CommandNavBridge pin 校准。Windows 报告确认 14 个污染父 blob 中 13 个是精确去除末尾 CRLF 两字节；SettingsPage 同时存在合法业务演进。仍需解决测试内部身份断言及清单收集异常。
- REM-011：能力状态拆分及 43 个唯一稳定 ID 已获静态核验；实际可见窗口行为未完成。
- REM-012：情境草稿编辑、离开/关闭保护静态核验；真实编辑、保存失败等实机行为及截图未完成。
- 原验收包装器误读 ExitCode 导致重复运行；权威结果为 runner JSON，不使用错误心跳汇总。原 GUI 验收脚本在导入及装配阶段失败，未取得可见窗口证据。

### FIX01 集中收尾台账

| 范围 | 异常 | 修复/核验原则 |
|---|---|---|
| skill_core01 | 1 个过期批准节点 ID 导致 collection BLOCKED | 恢复有效历史安全测试合同，不删除批准节点或扩大许可 |
| skill_visible_fix01 | 5 个 PersonalSkillsPage 源码身份断言 FAIL | 追溯实际源码及合法演进，证明合同后校准，禁止盲改哈希 |
| gui_closure01 | 4 FAIL：Ctrl+K、首页/文件文案、QML Blob | 区分真实退化与旧测试；恢复缺失能力或有效更新测试 |
| gui_closure03 | 1 FAIL：旧 fileSearch.persistentMode 字符串 | 以实际会话状态与 Bridge 能力验证新合同 |
| gui_closure04 | 1 FAIL：coordinationEvidenceStatus 缺失 | 查明职责与迁移，若退化则恢复真实行为，禁止空对象应付 |
| Windows 验收工具 | 旧包装器退出码、GUI 导入与装配失败 | Grok Bot 实机验证工具，真实应用入口与隔离数据 |
| REM-011/012 | 真实 GUI 未完成 | 可见窗口、实际交互、截图及操作日志 |

已报告在 WSL 准备以下四个工具文件：`v2/tools/run_windows_approved_scopes.ps1`、`v2/tools/windows_acceptance_summary.py`、`v2/verification/final-batch00/launch_real_windows_gui.py`、`v2/verification/final-batch00/REM-011-012-WINDOWS-UAT.md`。六组模拟汇总、Python 语法与空白检查据报通过；PowerShell 实机验证和真实窗口仍 NOT_RUN。工具变更单独记录，建议独立提交，不能冒充业务修复。WSL 继续 FIX01；Bot 负责工具实测与新 Bundle 的全量批准回归；旧提交不重复回归。

关闭条件：无未解决 FAIL/ERROR/关键 BLOCKED；保持批准节点和 43 ID；说明所有 SKIP 及未验证外部 pin；实机 REM-011/012；源码/测试/证据/远端身份一致；五个 static_only 继续锁定。新提交及证据必须经实际核验后才允许非强制推送至施工分支。

## 5. 剩余主线（Batch 00 后五批）

路线以 PRODUCT-AUDIT01 的责任台账为基础，保留六个主施工阶段和独立 Track X。审查统计 60 项重建需求、34 项剩余责任，原始独立 V0.1 PRD 未找到；不可声称已穷尽全部原始需求。审查评分是评价量表，不是工期百分比。

| 批次 | 主要责任 |
|---|---|
| Batch 00（当前） | 工程卫生、历史 pin/测试合同、UI 状态与草稿保护止血 |
| Batch 01 | 统一普通启动产品模式；服务装配、单实例、生命周期、权限与审计、数据库版本化迁移、技能注册与剪贴板安全、私有索引授权；原数据保留与回滚 |
| Batch 02 | 补齐应用、工作空间、自动化、工作流、资料/技能、剪贴板、文件、检索导航、收藏、情境/协调、设备诊断等实际业务与跨模块闭环；保留重命名预览责任及写入锁 |
| Batch 03 | 四次元 V0.14 交互缺陷整改、Windows Qt/QML Spike、DPI/字体/长列表等；产品负责人正式冻结，第一次关键独立审查 |
| Batch 04 | 按冻结设计施工正式 Qt/QML GUI，统一状态/授权提示、主题密度、可访问性、长列表与页面状态；旧对话框功能等价映射 |
| Batch 05 | 真实 Windows UAT、长时性能、离线安装/升级/回滚/卸载、许可证/SBOM、最终八项发布门禁；第二次关键独立审查及用户发布裁决 |

Batch 01/02 是主体工程高复杂度阶段；后续难度与工期不能提前保证。Batch 03 视觉方向已获认可（四次元、蓝白红金、晴空/夜景双主题），并非正式设计冻结或真实 GUI 通过。设计参考：v2-ui-design-archive，29934ce94413cb42eba3566f8e0b7dfff2526a1c。

### Track X（并行技术攻坚，不是第七批）

- REM-005：V03B 原生文件重命名 UNRESOLVED；FILE-CORE03 LOCKED。RootDirectory 同目录改名契约疑点尚待标准桌面对照复现，不能宣称根因已证实；若需 V1 修复须单独授权，专项诊断和解锁分别裁决。
- REM-006：HWND 窗口识别、归属、最小化恢复、前台切换及工作空间关联。历史诊断仅证明普通桌面识别可行，原失败原因仍未知；REALUSE05 三个 SKIP 仍在。不得绕过 Windows 限制。
- 本轮正式 Track X 尚未启动，Batch 00 的 Bot 验收优先；之后独立分支并行，不阻断 Batch 01—04 主体。最终发布仍须处理相关验收门禁及用户决策。

## 6. 尚待产品负责人确认的取舍

总控建议（未视为用户批准）：保留 V2 文件重命名责任，不提前延期到 V2.1；保留文件整理建议；窗口枚举恢复至可见顶层窗口并将执行权限单独控制；设备诊断同时提供完整本地报告与脱敏分享报告。须在对应施工前确认，不能用管理归档替代授权。

## 7. 不变的工程边界

- V1/main 冻结，独立分支施工；不擅自合并、发布、强推。
- 五个 static_only 锁定；扩大测试执行范围须独立授权。不得删除测试、削弱断言或增加掩盖缺陷的 SKIP。
- 不访问正式用户数据，不清理其他仓库的未提交修改，不绕过安全保护。
- 保持本地提交、跨环境交付、实际验收、远端发布四种状态分开记录。
- 不无限增加施工批次，不重复已通过的环境准入，不进行无目的全面审查。发现新证据时按职责台账滚动更新。
- 尚无 Batch 00 最终 PASS 或正式产品发布结论。

本快照由总控按截至 2026-11-26 的用户转交施工报告、Windows 原生验收报告及既定路线整理。原始日志、报告和实测证据优先于本摘要；报告结论不等于总控独立实机复验。
