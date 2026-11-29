# FINAL-BATCH02 正式归档与阶段验收

日期：2026-11-29（Asia/Taipei，UTC+8）

本文为总控批准的 Batch 02 正式归档。总控裁决：GO。Batch 02 产品业务施工及独审正式结束。现授权 Grok Bot 仅完成最终归档与远端交付。本文只记录已批准的阶段结论、本机已核验的源码身份、已打开的既有报告与外置证据，以及后续责任；不增加产品功能，不重跑测试，不追加独立审查，不调用 Computer Use，不合并 main，不创建发布版本，不启动 Batch 03，也不宣布产品发布。

## 一、总控 GO 裁决

2026-11-29，总控作出 GO 裁决，并声明：

- Batch 02 产品业务施工及独审正式结束。
- Neon 确认 A-01 至 A-04、B-01 至 B-05 全部 PASS。
- 最后三项测试合同阻断已经同步修复。
- 29/29 approved 范围 VERIFIED。
- 指定三个范围合计 40 PASS。
- 0 FAIL、0 ERROR、0 BLOCKED。
- 授权范围仅限最终归档与远端交付。

本次归档步骤未重新测试、未追加审查，上述测试结论沿用总控裁决及既有官方报告、外置证据。

## 二、核验身份

- 仓库：`w1608489012-star/zhangdeng`（https://github.com/w1608489012-star/zhangdeng）
- 目标 GitHub 分支：`v2-final-batch02`
- 本机对象库：`D:\codex\zhangdeng-final-batch00-candidate`（其 `.git` 同时挂有多份工作树）
- 已独审产品源码锚点 Commit：`1a0474458611d773832feebfed0f4e0aa8209772`
- 已独审产品源码 Tree：`2540d22c9b61e1085b07bc3075b657123a759700`
- 产品源码提交说明：`fix(v2): complete final batch02 targeted closeout`
- 产品源码 Parent：`8a4e506972579b83eb5eadcca4cd406745c0edd2`
- 产品提交时间：2026-11-29 11:47:39（Asia/Taipei，UTC+8）

最终测试合同同步提交（以本机实际 Git 对象为准，非预先指定）：

- Commit：`25e6dd009ff1c0071e1961bca9cf1ab856270c24`
- Tree：`1bfd6e053e8a9fb572d3314c11e2d2663054aab6`
- Parent：`1a0474458611d773832feebfed0f4e0aa8209772`（即上述产品源码锚点）
- 提交说明：`chore(v2): sync final batch02 test pins`
- 提交时间：2026-11-29 12:38:47（Asia/Taipei，UTC+8）

对 `1a047445` 与 `25e6dd00` 的 `git diff --name-status` 仅含下列 5 个文件，与总控允许的最后同步增量一致；产品业务源码无额外变化：

- `v2/app/tests/test_gui_closure01.py`
- `v2/app/evidence/knowledge_core02_test_safety.py`
- `v2/tools/test_scopes.json`
- `v2/tools/test_runner.py`
- `v2/construction/FINAL_BATCH02_REPORT.md`

本归档提交是 `25e6dd00` 的子提交，仅追加本文件 `v2/construction/FINAL_BATCH02_ARCHIVE_REPORT.md`，不修改产品源码，也不覆盖 `FINAL_BATCH02_REPORT.md` 或其他历史报告。归档提交的 Commit、Tree 及本文件 SHA-256 由提交后的交付回执与同目录校验文件记录，不把自身哈希写回正文。归档后，产品源码锚点 `1a047445` / Tree `2540d22c` 仍可从本机历史到达，且内容不变。

上述 Commit 与 Tree 已在本机对象库核对一致。用于写入本文件的工作树在归档前于同步提交 `25e6dd00` 上保持干净；其他已有脏工作树均未使用、未改动。

## 三、原 14 项 REM 独审与收口状态

下列状态分版本记录，互不改写、不相加。本次未重新裁定。

### 3.1 原集中独审（FIX01 前，受审源码 `57fd4cee`）

来源：`D:\codex\handoff\final-batch02-audit\FINAL_BATCH02_AUDIT_REPORT.md`（SHA-256 `5c381cf7326ba5889fb915f1245ca002a701c3c78d41936c16854ff4d3a178eb`）。该报告最终裁决为 **NO-GO**，理由是发现 4 项 Class A 真实缺口，建议收口后定向复验再放行。其 14 项独立裁定原文状态如下：

| REM | 独审裁定（原文） |
|---|---|
| REM-007 六类跨来源异常恢复及持久化状态 | 程序完成（轻余 B） |
| REM-014 统一任务与权限审计、全局协调 | 主体完成（余 B/D） |
| REM-015 应用登记与独立启动 | 程序完成（余 C） |
| REM-016 多工作空间、目录混排、取消剩余项与对象持久关联 | 未闭合（存在 A） |
| REM-017 周期调度、错过日程、时区变化、重启恢复与事件联动 | 主体完成（余 B） |
| REM-018 工作流已有合法步骤、内置示例与失败处理 | 存在制衡阻断（A）+ 余 B |
| REM-019 私人资料联动 | 程序完成（余 C） |
| REM-020 个人技能模板 | 程序完成（余 C） |
| REM-021 全对象快捷命令与快速控制 | 未闭合（存在 A） |
| REM-022 事件驱动、≥5 秒节流、五段解释与简报直达 | 主体完成（余 B） |
| REM-023 文件管理筛选、定位、整理建议与预览规则 | 程序完成（余 C） |
| REM-026 收藏迁移、对象关联与快捷键 | 迁移完成（关联归 A-03，余 B/C） |
| REM-027 设置中心搜索与真实业务状态同步 | 主体完成（余 B） |
| REM-028 诊断报告 | 程序完成（余 C） |

该独审同时将当时必须收口的缺口归为 A-01 至 A-04，将证据不足项归为 B-01 至 B-05，并将正式 GUI / 真机 / 发布事项列为 C 类、不阻断本批关闭的保留责任。此 NO-GO 为历史独审结论，不得改写成已通过。

### 3.2 FIX01 后官方报告中的 14 项状态（合同同步补充之前）

来源：同步提交 `25e6dd00` 内 `v2/construction/FINAL_BATCH02_REPORT.md`（SHA-256 `d95e80d7f47e45de8d9891f709d3c415332035aa2b3e7615337637ffbb7d8e97`）之「FIX01 后 14 项 REM 最终状态」表。该表写于 Neon 跨进程补证写入本报告补充节之前，其中 REM-007 / REM-017 仍记载跨独立 OS 进程组合为 NOT_RUN。该历史表述予以保留，不以后续补证反向改写此表：

| REM | 当时结论 |
|---|---|
| REM-007 跨来源故障与恢复 | PARTIAL（六类恢复已补证；跨独立 OS 进程重启组合被安全插件阻断，尚未实测；UNKNOWN 不重试） |
| REM-014 统一任务、权限审计与协调 | 程序合同 PASS；可见 UI NOT_RUN |
| REM-015 应用登记与独立启动 | 程序合同 PASS；真实用户应用 NOT_RUN |
| REM-016 多工作空间 | PARTIAL（运行中取消未启动目标已闭环，对象引用可持久关联；完整组合仍有遗留） |
| REM-017 周期调度与事件联动 | PARTIAL（occurrence 与幂等本轮通过；DST/时区及错过语义引用既有回归；跨 OS 进程组合 NOT_RUN） |
| REM-018 工作流步骤 | PARTIAL（离线示例与失败/取消有测试；文件/信息整理步骤仍未接入可靠安全合同） |
| REM-019 私人资料联动 | PARTIAL（继承显式剪贴板导入证据；真实文件关联与个人资料 GUI 未运行） |
| REM-020 个人技能模板 | 程序合同 PASS；可见 GUI NOT_RUN |
| REM-021 快捷命令与快速控制 | PARTIAL（动态对象安全导航已通过；完整 43 项中文短语/真实输入法矩阵未验） |
| REM-022 情境与主动洞察 | 程序合同 PASS；真实 GUI NOT_RUN |
| REM-023 文件管理 | PARTIAL（整理/筛选与预览继承；真实 Explorer 定位 NOT_RUN，真实重命名仍 FILE-CORE03 LOCKED） |
| REM-026 收藏与快捷键 | 程序合同 PASS；真实用户迁移 NOT_RUN |
| REM-027 设置中心 | PARTIAL（九类搜索与已有同步有程序证据；其他模块全量同步仍待后续验收） |
| REM-028 诊断报告 | 程序合同 PASS；真实导出 UI NOT_RUN |

### 3.3 合同同步补充、Neon 确认与总控收口

同份 `FINAL_BATCH02_REPORT.md` 的「EE01 测试合同同步补充」写明：此前关于独立进程组合 `NOT_RUN` 的记录描述的是被 EE01 安全插件阻断的旧尝试，仍作为历史保留；Neon 随后补充了独立跨进程证据，且 Neon 确认 A-01 至 A-04、B-01 至 B-05 全部 PASS。总控据此结束 Batch 02 产品业务施工及独审，并签发 GO。本次归档不把 3.1 的 NO-GO 或 3.2 表中的 NOT_RUN 改写成当时已通过，只追加记录这一后继收口。

仍属后续责任、不得标记为本批 PASS 的事项，见第八节。

## 四、A 类四项修复及 B 类五组补证

项目定义来自原独审报告；修复与补证内容来自 `FINAL_BATCH02_REPORT.md` 及 FIX01 独审报告。Neon 确认全部 PASS。本次未重新测试或再审。

A 类四项：

- A-01 工作流技能启停：移除初始化阶段静默启用 `workflow.engine` 的行为，停用状态在重装配后保持，执行入口被阻断。
- A-02 运行中取消后续工作空间目标：接入 V1 `WorkspaceService.cancel(run_id)`，仅取消未开始的后续入口；已提交的首项外部进程不被终止或标为撤销。
- A-03 工作空间对象关联：在 V2 专属表持久化收藏、剪贴板转换预设与快捷入口引用；不保存剪贴板正文，不改冻结的 V1 `workspace_items`。
- A-04 动态快捷命令导航：对已登记应用、目录、收藏及工作空间对象按当前身份复核后只导航定位，不触发执行。

B 类五组：

- B-01：六类跨来源恢复的 SQLite/事件事实索引。
- B-02：跨模块任务聚合、并发上限与 P2 严重异常暂缓补证。
- B-03：周期、DST/时区、错过日程与重启恢复补证（含后补的 Neon 独立跨 OS 进程证据，见第六节）。
- B-04：离线示例、失败/取消、事件节流与五段解释补证。
- B-05：收藏迁移、失效清理、设置同步与局部默认恢复补证（合成数据；真实用户迁移未执行）。

FIX01 定向独审报告（`D:\codex\handoff\final-batch02-audit\FINAL_BATCH02_FIX01_AUDIT_REPORT.md`，SHA-256 `ccefbac150c2595f023686e74fa0ebfce0d3c3f74bc7161bfa0d7e13fddfd6f7`）在产品逻辑上裁定 A-01 至 A-04 与 B-01 至 B-05 均 PASS，但因 3 项 EE01 测试合同 / 哈希 pin 漂移当时仍为 NO-GO。总控确认该 3 项阻断已在最终同步提交中修复，故产品逻辑通过与合同同步通过应分条记录，不得把 FIX01 独审当时的 NO-GO 改写为当时已 GO。

## 五、分版本测试结果（不相加）

不得将不同版本结果相加，也不得把历史全量或定向回归冒称为“最新完整回归”。

### 5.1 历史完整回归（FIX01 前）

来源：`FINAL_BATCH02_REPORT.md` 历史快照，以及独审对 `D:\codex\handoff\final-batch02-local-closeout-20261129\evidence\final-full-rerun\` 的核验记录。

- 已测源码：`57fd4cee516ddea4333c436f31ee0bc01a4634fd`（Tree `87982ffddab2b9e67cc41dfb327e1954717fdeb5`）
- 官方 29 范围：29/29 PASS
- 节点合计：366 PASS、2 既有 Windows 符号链接 SKIP、0 FAIL、0 ERROR
- 两项 SKIP 均为原有 symlink 权限限制，未新增 SKIP，也未改写为通过
- 此为历史基线，不是 FIX01 后或合同同步后的完整回归

### 5.2 FIX01 定向回归

来源：同份官方报告及 FIX01 独审报告。仅运行 5 个受影响范围，未重跑完整 29 范围。

| 范围 | 结果 |
|---|---|
| product_realuse03 | 11/11 PASS |
| product_realuse10 | 13/13 PASS |
| product_realuse12 | 11/11 PASS |
| product_realuse13 | 23/23 PASS |
| product_realuse14 | 9/9 PASS |
| 合计 | 67 PASS、0 FAIL、0 SKIP、0 ERROR |

外置证据目录：`D:\codex\handoff\final-batch02-fix01-20261129\evidence\`。

### 5.3 最终合同同步（与上两节分开记录）

来源：`FINAL_BATCH02_REPORT.md` 补充节，并已打开外置摘要 `D:\codex\handoff\final-batch02-contract-sync-20261129\evidence\verify-final-summary.json`（SHA-256 `69d68c6c6d826d43ab4fac2f823be1cc44008d73d59ff7d74ea218a381a1e03a`）。该摘要含 29 条记录，状态均为 VERIFIED，退出码均为 0。

- 产品源码基线：`1a047445` / Tree `2540d22c`；本轮只同步测试合同与报告，不修改产品业务代码
- 29/29 approved 范围 VERIFIED，0 BLOCKED；收集清单共 372 节点
- 指定三个范围定向运行合计 40 PASS、0 FAIL、0 ERROR、0 SKIP，未重跑其余 26 个 approved 范围，也未执行五个 static_only 范围：

| 范围 | 节点 | 结果 | Run ID |
|---|---:|---|---|
| gui_closure01 | 12 | 12 PASS | 20261129T043430092408Z |
| final_batch01 | 11 | 11 PASS | 20261129T043434681201Z |
| function_closure02 | 17 | 17 PASS | 20261129T043443549606Z |

首轮 verify 曾有 4 项因安全插件 per-scope pin 未同步而 BLOCKED，原始失败证据保留；补齐精确源码 pin 后重验为 29/29 VERIFIED。不得用此 40 PASS 或 29 项 VERIFIED 取代第 5.1 节的历史 366 PASS，也不得与 67 PASS 相加。

## 六、Neon 独立跨 OS 进程恢复实证

已打开并核验下列实际证据，不发明未打开的细节：

- 原件：`D:\codex\handoff\final-batch02-audit\fix01-cross-process-probes.json`，SHA-256 `7d792b2faf95a3ce40e4b3002f820088efa6c5bacdec0de3a43677a89e9c7d6d`
- 合同同步归档副本：`D:\codex\handoff\final-batch02-contract-sync-20261129\evidence\final-runner-evidence\neon-fix01-cross-process-probes.json`（字节与 SHA-256 与原件一致）
- 说明报告：上述 FIX01 独审报告；合同同步目录中的 `neon-fix01-audit-report.md` 与该独审报告 SHA-256 相同

探针文件实测要点：

- A-01：第二进程重开后 `a01_still_disabled_across_os_restart=true`，`a01_start_blocked_while_disabled=true`，`a01_workflow_runs_count=0`。
- A-03：第二进程读回 3 类关联（`clipboard_preset`、`favorite`、`shortcut`），复制带出 3 条；删除来源工作空间后原关联行清零；第一进程记录 `clipboard_reads=0`、`clipboard_writes=0`、`v1_workspace_items_count=0`。
- B-03：第二进程在重新授权前，总开关、规则与调度监听均为关闭，`candidates_before_reauth=0`，`replay_blocked_before_reauth=true`，`recover_blocked_before_reauth=true`，遗留工作流保持 `queued` 且 `activities_before_recovery=0`。显式重新授权后候选为 1 个 `queued_request`，仍不自动执行；显式恢复后 `wf_run_state_after_recovery=completed`，`activities_after_recovery=2`，对应 workflow run 为 1，候选清零。两个探针的第二进程退出码均为 0。

官方报告明确：被 EE01 安全插件阻断的旧独立进程尝试仍作为历史 NOT_RUN 保留，不能用本节证据反向改写旧尝试记录。

## 七、库存节点、批准节点与稳定 UI ID

来源：同步提交内 `FINAL_BATCH02_REPORT.md` 合同同步补充，以及同提交中的 `v2/tools/approved_nodes.json`。

- `approved_nodes.json` SHA-256：`2a614d070a9a3feccaf838d3ee3d6923044f5f8f71891ab46b5047e166ed82b3`（已对该 blob 计算，与报告记载一致）
- 34 个库存范围、1,374 个库存节点
- 29 个 approved 范围共 372 个批准节点
- 5 个 static_only 范围保持锁定、未执行
- 批准节点身份、范围节点数和许可状态在合同同步中未改

43 个稳定 UI ID：来源为同份 `FINAL_BATCH02_REPORT.md`（FIX01 后保留项：“43项稳定 UI ID 未修改”）以及 FIX01 独审报告（“43 项稳定 UI ID 完整未改”）。本次归档未重数、未修改该清单。

## 八、后续责任（未执行，不记为 PASS）

下列事项未被本批执行，不得标记为 PASS，也不构成本次归档的新测试结论：

- 正式 / 可见 Windows GUI 验收，含真实屏幕尺寸与 DPI
- 真机验收，含中文输入法、真实用户应用启动、真实 Explorer 定位与文件关联打开、真实系统剪贴板、真实导出对话框
- 长期性能与规模化运行 / 压力测试
- 真实用户数据 / 生产档案迁移
- 发布环境与产品发布验收

此外，官方报告仍保留：文件/信息整理类工作流步骤未接入新的安全合同；完整 43 项中文短语矩阵未验；设置中心其他模块全量同步仍待后续集中验收。这些同样不是本批 PASS。

## 九、工程边界（保持不变）

- V1 / main 冻结。
- FILE-CORE03 LOCKED。
- V03B UNRESOLVED。
- REM-005 MITIGATED。
- 五个 static_only（`v2_full`、`knowledge`、`app_security`、`v1_safe`、`v09_safe`）保持锁定。
- `v09_safe` 外部 pin / 外部来源仍未验证，沿用既有官方记录。
- 未启用 Windows 系统通知、真实文件重命名或后台未知任务自动重放。
- 历史报告、原始运行日志与外置证据继续保留，不覆盖、不上传原始运行日志、私人资料、正式数据库、凭据或无关文件。

## 十、最终源码身份、报告身份、外置证据索引与远端映射

本机正式身份：

- 产品源码：`1a0474458611d773832feebfed0f4e0aa8209772` / Tree `2540d22c9b61e1085b07bc3075b657123a759700`
- 测试合同同步：`25e6dd009ff1c0071e1961bca9cf1ab856270c24` / Tree `1bfd6e053e8a9fb572d3314c11e2d2663054aab6` / Parent `1a047445…`
- 本归档文件路径：`v2/construction/FINAL_BATCH02_ARCHIVE_REPORT.md`
- 本归档提交身份：见交付回执
- 官方施工报告：`v2/construction/FINAL_BATCH02_REPORT.md`，SHA-256 `d95e80d7f47e45de8d9891f709d3c415332035aa2b3e7615337637ffbb7d8e97`

主要外置证据（均保留在本机，不作为本次 GitHub 上传对象）：

- 原集中独审：`D:\codex\handoff\final-batch02-audit\FINAL_BATCH02_AUDIT_REPORT.md`
- FIX01 / Neon 独审：`D:\codex\handoff\final-batch02-audit\FINAL_BATCH02_FIX01_AUDIT_REPORT.md`
- Neon 跨进程探针：`D:\codex\handoff\final-batch02-audit\fix01-cross-process-probes.json`
- 历史完整回归：`D:\codex\handoff\final-batch02-local-closeout-20261129\evidence\final-full-rerun\`
- FIX01 定向证据：`D:\codex\handoff\final-batch02-fix01-20261129\evidence\`
- 合同同步证据（含 29 范围 verify 摘要、指定三范围运行日志、SHA256SUMS.txt）：`D:\codex\handoff\final-batch02-contract-sync-20261129\evidence\`

GitHub 交付方式：推送前远端 `v2-final-batch02` 已存在，当前为 `aa1174e2e9bb03f9bdbcf00dabe73e7a0ce10d62`（`docs(v2): finalize FINAL-BATCH02 cloud handoff`，Tree `597f30fb1f66322fd87cdf97dc1acb57121ae386`，Parent `116812a3b3408606cd05f549976159c6732d0ae9`）。该交接历史与本机完整施工历史在共同祖先 `9e77fa693f8db57664074bdca56cc73c0a78b58c`（FINAL-BATCH01 正式归档）之后分叉，互不为祖先，故不得非强制快进，也不得强推覆盖。将在远端交接提交 `aa1174e2` 之上建立等价源码快照：先以与本机同步提交相同的 Tree `1bfd6e05` 生成快照提交，再以与本机归档提交相同的 Tree 生成仅含本归档文件的文档提交，使远端最终产品业务源码内容与 `2540d22c` 一致，测试合同与官方文档与本机归档提交一致。本机完整历史与 Bundle 保留。源码快照提交为 `44b6decdd885ad0111e5f96e9cb7d9d2b59de215`（Parent `aa1174e2e9bb03f9bdbcf00dabe73e7a0ce10d62`，Tree `1bfd6e053e8a9fb572d3314c11e2d2663054aab6`，与本机同步提交 `25e6dd00` 的 Tree 完全相同）。本机归档提交与其上对应的远端文档提交映射，见交付回执。

须保持不变、不得覆盖的远端引用：

- `main`：`1b2fe97f697d04ca09b9af5c2d5e71e4d1da236a`（V1/main 冻结）
- `v2-final-batch00`、`v2-final-batch01`、`v2-final-track-x01`
- 云端施工独立分支 `cloud/final-batch02-rem-completion`（推送前为 `715b1f8943444944d4032b449a9b837162d510a5`）

## 十一、保持边界

本归档不修改产品源码，不重跑 29 范围，不追加独立审查，不调用 Computer Use，不开 PR，不合并或推送 `main`，不创建 GitHub Release 或产品发布版本，不启动 Batch 03。
