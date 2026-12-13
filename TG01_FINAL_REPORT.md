# FINAL-BATCH05-FILE-ORGANIZATION-TEST-GOVERNANCE01

## 总结与裁决边界

本轮完成文件整理执行层的**独立测试候选、隔离自测及治理材料**。这不是正式批准测试集，不是执行层安全验收，不开放产品能力，也不构成发布资格。

产品状态保持 `INTEGRATION BLOCK / NOT RELEASE READY`；`FUNC-15 PARTIAL`；FilesPage 正式执行入口关闭。六项后台安全整改仍按总控裁决 CLOSED；本轮没有修改或重新开启产品整改。

## 1. 身份与范围

| 项目 | 核验值 |
|---|---|
| 产品分支 | `v2-final-batch05-layout-redesign-implement01` |
| 产品 HEAD | `bd95b204bd07f3ff225e1f6ab881805b7fc9f3f8` |
| 产品 Tree | `25fa3bf5b5d0da25950f49086d28e1ea5d0e76ea` |
| Parent | `cc6a42ac2105b95cbec4724f590dc262d2968141` |
| Product App Tree | `eb2eeafba489b27647fdec42fa2ce5938899efdd` |
| 产品工作树 | 开工及候选运行前后均洁净；身份未变化 |
| 权威 V2.1 设计 SHA-256 | `11be717596399327ed37ce267e3b2481e433626352d4d8438a89a2551dcfd511` |
| 施工独立证据仓起点 | `d7ca6e20da3ff50e77e8ce11f1e1a3cbeaca148d`，Tree `247fe1ecb4cd2b1bfd277fa4671edacefd0b6ac7`，Parent `16605f7d564ffa6671ac338284e01cb217386822` |
| Google REVIEW01 归档 | `D:\codex\handoff\final-batch05-file-organization-test-governance-review01` |
| 独审归档 SHA256SUMS 自身 | `7365c69356403e2afcf351e020a8d71701cf031e7708e1c53d64485c27fee459` |
| 独审归档 | 17项逐项校验，0差异 |

产品仓与独立候选证据仓分离；证据仓 HEAD 不代表产品 HEAD。

### 候选工作范围

- 便携候选：76个 pytest 节点，四个测试模块：55个产品合同/恢复节点、21个评分器与矩阵自检节点。
- 原生候选：16个独立节点；已完成收集与精确 ID 固定，未运行测试正文。
- 合同账本：14项 V2.1 安全合同、11项故障边界、8项恢复观察。
- 建议的范围划分：`file_organization_contract01` 55节点；`file_organization_test_harness01` 21节点；`file_organization_native_windows01` 16节点，须独立批准及环境审查。

“当前批准测试未引用六个执行层模块”指批准目录/Pin 治理缺口，不表示覆盖率工具测得行覆盖率为0%。本轮未运行覆盖率工具。六模块映射及精确当前 SHA 见 `module_coverage_matrix.csv`。

## 2. 测试候选建设

### 2.1 14项安全合同

`candidate/contracts/security_contracts_14.json` 为追溯源；派生的 `security_contract_coverage.csv` 为可审查视图。每项包含候选节点、原生候选节点、状态及证据边界。未覆盖的原生事实没有被便携测试冒充。

覆盖主题包括独立源/目标授权与搜索权限隔离、撤权及并发、完整身份、路径与重解析点边界、句柄锁存、同卷移动/跨卷复制、不覆盖、来源保留、计划摘要/授权范围/TTL 绑定、双确认与一次性令牌、准确副作用终态、临时对象清理、sidecar 崩溃恢复、UNKNOWN/Profile 执行门。

### 2.2 11项故障与恢复

`fault_recovery_11.json` 为合同来源，并为每项记录故障边界、注入类型、必须观察的事实、实际候选节点、证据模式及状态。

- FR-01：产品 `_claim()` 事务中的真实子进程 `os._exit`，只证明合成 SQLite 在声明提交前的回滚事实。
- FR-08：真实子进程退出，只证明合成 sidecar 的 UNKNOWN 持久事实；不涉及文件操作副作用。
- FR-11：使用同步事件让 worker 停在 I/O 屏障，另一个线程提交撤权，再验证后续项目不启动。此为真线程交错合成测试，不证明多进程原生线性化。
- FR-02 至 FR-07、FR-10：精确原生测试节点已收集但没有运行；不计为通过。
- FR-09：便携进程锁存已测；真实 `CloseHandle` 失败尚未注入。

`fault_recovery_coverage.csv` 的 `evidence_mode` 与 `candidate_status` 将真实进程退出、合成异常、原生候选未运行分别记录。故障窗口未命中、缺证据、测试 harness 错误不得计 PASS。

### 2.3 八项恢复观察

`recovery_observations_8.json` 和对应 CSV 覆盖无副作用、源与目标并存、仅目标、仅临时对象、身份变化、拒绝访问、不可读及事实歧义。观察接口只读；不自动续跑、重试、回滚、删除或“修复”账本。未绑定实际候选节点的原生观察责任维持未验证。

### 2.4 真实产品代码与测试隔离

候选导入并调用受审产品 Python 模块，不复制产品执行逻辑。便携侧将 `WindowsFileSystem` 原生接口保持为不允许真实调用的 fail-on-call 依赖；授权语义需要的测试身份是 fixture-only 的合成对象，绝不传入原生文件系统接口。

所有测试使用本轮独立证据目录中新建的标记根、合成文件和 SQLite sidecar。夹具拒绝产品仓目录、用户目录嵌套、重解析点祖先、缺失或不匹配 marker；失败证据不自动清理。历史 UNKNOWN 现场未读取、未修改。评分器要求精确节点集及 pytest setup/call/teardown 原始阶段记录；缺失证据、未命中故障窗口、未知状态和 harness 异常不能得到 PASS。负向自测覆盖这些拒绝路径。

## 3. 实际验证结果

### 3.1 最新便携候选

| 项目 | 实际值 |
|---|---|
| 运行 ID | `20261213T092933Z-630a3ff6` |
| 结果 | **76 passed；0 failed；0 errors** |
| 解释器 | `D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe` |
| Python / pytest | Python 3.12.4 / pytest 7.4.4 |
| PySide6 / Qt | 6.8.3 / 6.8.3 |
| 实际收集节点 | 76；阶段结果记录228条（每节点 setup/call/teardown） |
| 安全环境 | 包外新建 synthetic root；marker、文件/sidecar 快照保留 |
| 产品身份前后 | 与上表完全相同，工作树洁净 |
| 正式范围 / EE01 / static_only | 0 / 未运行 / 未运行 |
| Pin 同步 | 未做 |

完整原始日志、确切 node IDs、每节点阶段报告、候选源文件 SHA-256 及快照：`evidence/runs/20261213T092933Z-630a3ff6/`。
运行封存的24个候选 Python/JSON 源哈希与当前候选文件复算完全一致：`evidence/final_source_hash_verification.json`（无缺项、无多项、无差异）。

### 3.2 原生 Windows 候选

| 阶段 | 结果及边界 |
|---|---|
| 固定版本收集 | 16节点 `COLLECTED_NOT_RUN`，不运行测试正文；原始 stdout/stderr 及清单保存在 `evidence/native_collection/20261213T092444Z-7edb94e4/` |
| 原生执行门 | `ENV-BLOCKED`，理由：当前进程是 AppContainer，不能建立批准的原生测试边界；证据 `evidence/native_preflight/20261213T092446Z-d72fa2be.json` |
| 环境事实 | Windows build `10.0.26300`，非提升令牌，D: 本地固定 NTFS；Py3.12.4 / PySide6 6.8.3 / Qt6.8.3 |
| 执行副作用 | `file_operations_started=false`；原生测试根未创建，原生候选测试正文未运行 |
| 跨卷 | 未提供第二个本地 NTFS 测试卷；跨卷节点仍需单独环境门 |

收集不是执行通过。不得绕过 AppContainer、提权、改 ACL/策略或用同卷模拟跨卷。Windows 符号链接/Junction、句柄移动/复制、崩溃边界及原生清理仍未验证。

### 3.3 保留的运行历史

所有历史运行目录保持原样；不覆盖失败日志。清单见 `evidence/run_history.csv`。

历史记录显示候选开发中曾有导入/收集错误、夹具路径保护问题、测试预期与真实状态合同不一致、线程交错建模不足及追溯节点引用错误。每轮原始证据均保留；问题分别修正了候选夹具、同步屏障或账本引用，没有修改产品源码或放宽安全断言。早期49节点 PASS 和中间76节点 PASS 不替代最终候选身份结果。最终状态由 `20261213T092933Z-630a3ff6` 支持；该运行记录还封存运行前候选 Python/JSON SHA-256 并确认运行期间未改变。

## 4. 六模块覆盖及未来正式范围提案

`module_coverage_matrix.csv` 将六个产品模块分别关联产品责任、V2.1 合同、现有候选节点、正式范围/Pins 覆盖及所需环境。

建议提案（**NOT APPROVED**）：

| 候选范围 | 节点 | 内容 | 后续条件 |
|---|---:|---|---|
| `file_organization_contract01` | 55 | 产品合同、隔离 sidecar 崩溃与恢复候选 | Google 独立审查；如迁移到产品仓，重收集并冻结新的精确 node IDs、路径与哈希 |
| `file_organization_test_harness01` | 21 | 评分器负向自测、追溯矩阵完整性 | 评估留在包外作为工程自检；不应混作产品行为验收 |
| `file_organization_native_windows01` | 16 | NTFS 原生句柄、移动/复制/重解析点和六个真实子进程崩溃边界 | 单独安全审查、明确环境准入、精确 Pin、非提升且非 AppContainer Windows；跨卷需要第二本地 NTFS 卷 |

上述 scope、node IDs、依赖哈希都只是审查提案，不代表可执行批准节点，也不接入 EE01。

## 5. 原生执行 SOP 与安全插件申请

`windows_native_execution_sop.md` 规定未来标准非提升、非 AppContainer 的 Windows 10/11 本地 NTFS 验收步骤、环境检查、候选收集、明确执行开关、文件系统快照、失败保留、跨卷条件和停止规则。SOP 不构成授权。

固定子进程 helper 目前位于候选仓；官方安全插件只信任已登记路径、SHA-256、完整 argv、cwd、超时、环境和进程选项。`candidate/contracts/security_plugin_helper_whitelist_proposal.json` 仅申请审查三种 helper 的路径/hash/参数合同，以及受控 Junction 建立调用合同；**没有修改或扩展安全插件**。将候选文件迁入受信路径前必须得到单独批准、复核精确字节和重算哈希。

## 6. Pin 治理只读复算

依照 `canonical_runner_hash()` 只读复算，产品身份仍为施工基线：

- 29 approved scopes / 380 nodes；
- 25个失配 approved scopes / 328节点；
- 61个唯一失配源码文件 / 231条真实失配引用；
- 5个 `static_only` / 1,002节点继续锁定；
- canonical runner SHA-256：`17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534`；
- 11个外部 `@v09` Pin 来源未验证。

数字是失配引用、唯一文件及受影响范围的不同口径，不能相互替代。Pin 明细见 `evidence/pin-ledger-readonly-final.json`。本轮没有修改 `test_scopes.json`、`approved_nodes.json`、`test_runner.py`、正式测试、安全插件或任何 Pin。

## 7. 归档身份与变更范围

- 产品代码、冻结 V1、数据库 schema、正式测试、批准节点、runner、安全插件和官方 Pin 均未改动。
- 修改范围局限于独立候选证据仓：候选测试、合同 JSON、候选运行器、隔离 helper、生成的追溯矩阵及报告。
- 施工阶段所有错误和失败日志均保留；本次形成的新便携通过运行、原生节点收集和环境阻断记录均按各自 run ID 独立保存。
- 原始归档、历史未知现场和原有证据未清理、覆盖或重写。

最终本地候选 Commit、Tree、Parent、产品身份、Bundle、ZIP 与摘要清单在提交完成后记录于 `DELIVERY_RECEIPT.md` 和 `SHA256SUMS.txt`。

## 8. 待审/未验证责任

1. Google 审查测试合同是否与 V2.1 权威设计逐项一致、追溯是否充分、fixtures 与评分器是否可靠。
2. 原生16节点没有运行；需合规标准 Windows、非提升、非 AppContainer。跨卷还要第二本地 NTFS 卷。
3. 原生故障注入后恢复只允许只读观察；不自动恢复执行、回滚或清理 UNKNOWN。
4. 子进程白名单申请需要核准测试路径与候选 helper 的最终哈希；不得直接复制进现有受信目录。
5. 正式新测试范围和 Pin 仍待独立审查与总控批准；迁移候选路径后必须重收集 exact IDs。
6. `OBS-CR01-01` 至 `OBS-CR01-04` 继续挂账；本轮只补了合同追溯，不改后台执行器。
7. `FILE-CORE03 LOCKED`、历史 UNKNOWN 现场、11个外部 `@v09` Pin 等状态保持不变。

**结论：**测试候选建设及便携隔离自测完成；原生能力保持未运行并被环境门阻断。等待总控初审及 Google 独立审查，不宣布14项安全合同整体通过、FUNC-15关闭或 Batch 05 放行。
