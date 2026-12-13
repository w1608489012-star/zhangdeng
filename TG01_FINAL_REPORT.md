# FINAL-BATCH05-FILE-ORGANIZATION-TEST-GOVERNANCE01

## 状态

**候选测试与治理材料已构建；等待 Google 独立审查。** 本交付不是正式批准测试集，不是文件整理执行层验收，也不改变产品放行状态。总状态仍为 `INTEGRATION BLOCK / NOT RELEASE READY`，`FUNC-15 PARTIAL`，FilesPage 正式执行入口关闭。

## 身份和范围

| 项 | 身份/结果 |
|---|---|
| 分支 | `v2-final-batch05-layout-redesign-implement01` |
| 产品提交 | `bd95b204bd07f3ff225e1f6ab881805b7fc9f3f8` |
| 产品 Tree | `25fa3bf5b5d0da25950f49086d28e1ea5d0e76ea` |
| Parent | `cc6a42ac2105b95cbec4724f590dc262d2968141` |
| App Tree | `eb2eeafba489b27647fdec42fa2ce5938899efdd` |
| 工作树 | 洁净；测试前后身份一致 |
| V2.1 设计 SHA-256 | `11be717596399327ed37ce267e3b2481e433626352d4d8438a89a2551dcfd511` |
| 独审归档 | `D:\codex\handoff\final-batch05-file-organization-execution-central-review01` |
| 独审 SHA256SUMS | `20820c1afb0acb5eba9c271bfda322ce036a94d370e017591bff58188c1d7154`；19项核对，0差异 |
| 施工归档 | `D:\codex\handoff\FINAL_BATCH05_FILE_ORGANIZATION_TEST_GOVERNANCE01` |

此前附带的 CENTRAL-FIX01 任务在此产品候选中已存在：`cc6a42a..bd95b20` 仅改变六个获准的执行层模块；本轮没有重做后台产品施工。

## 执行摘要

- 建立 49 个未批准的候选节点，跨4个测试文件：30个产品侧contract probes、2个真实子进程退出/SQLite侧车恢复探针、14个评分器负向自测、3个合同矩阵完整性检查。
- 最新候选自测 `20261213T070710Z-1d1378f4`：**49 passed，0 failed，0 errors**。解释器为官方验证 venv：Python 3.12.4、pytest 7.4.4、PySide6 6.8.3、Qt 6.8.3。
- 测试只触及包内有所有权标记的合成目录和合成 SQLite sidecar；底层原生文件系统适配器在便携测试中为 fail-on-call double。没有进行原生目录枚举、移动、复制、发布、清理或真实文件操作。
- 本轮运行正式批准范围：0；EE01：未运行；static_only：未运行；Pin同步：未做。
- Windows原生执行层合同仍需标准非提权 Windows 环境下的专门验证；候选结果不能代替原生验收。

## 产品覆盖缺口

六个模块在现行正式测试目录中没有文件整理执行层测试引用，且在批准范围的 `source_sha256` 中各有 **0条显式 Pin 引用**。这表示“正式批准节点/源码Pin尚未覆盖”，**不是**通过覆盖率工具测得行覆盖率为0%。本轮没有运行代码覆盖率工具。细节见 `module_coverage_matrix.csv`。

| 模块 | 责任 | 主要安全合同 | 候选证据 | 正式状态 |
|---|---|---|---|---|
| `file_organization_bridge.py` | UI/服务适配、隔离前置、取消与恢复入口、默认关闭 | SEC-10/12/14 | bridge/executor closed-by-default；隔离后才可接触原生层 | 无正式节点/Pins |
| `file_organization_executor.py` | 执行编排、副作用与真实终态、UNKNOWN、锁存 | SEC-05/06/07/08/10/11/12/14 | Unknown保守表达、锁存单调与进程重建测试 | 无正式节点/Pins；原生副作用未测 |
| `file_organization_permissions.py` | 源/目标独立授权、范围快照、撤权线性化 | SEC-01/02/09 | 独立grant、授权不蕴含整理、递归范围版本和撤权合同 | 无正式节点/Pins；跨进程并发未测 |
| `file_organization_plan.py` | 规划、身份绑定、摘要、TTL、路径组成 | SEC-03/09 | 128位身份映射、相对组件、显式时区、摘要/TTL | 无正式节点/Pins；真实NTFS对象未测 |
| `file_organization_store.py` | WAL/FULL侧车、DDL约束、事务和profile恢复事实 | SEC-11/13/14 | SQLite配置、CHECK、事务回滚、`os._exit` | 无正式节点/Pins；崩溃边界和迁移原生验收未全覆盖 |
| `file_organization_windows.py` | 目录句柄、对象身份、重解析点、原生文件操作 | SEC-03/04/05/06/07/08/12 | 只测可移植身份/路径拒绝与锁存；原生double禁止实际调用 | 无正式节点/Pins；必须原生验收 |

## 安全候选和限制

候选清单在 `candidate/contracts/`：14项安全合同、11项故障边界、8项恢复观察。每个合同都区分便携断言与必须原生验证的节点。具体映射以及当前覆盖状态见 `security_contracts_14.json`、`fault_recovery_11.json`、`recovery_observations_8.json`。

真实子进程测试使用独立 Python child 与 `os._exit` 验证隔离 sidecar 的事务/状态事实；它们没有执行原生文件副作用，因此不证明“文件操作已发生后崩溃”的恢复安全。撤权单元测试不等于两进程真实并发线性化。SEC-04、06、07、08及相应故障窗口保持 `NATIVE_REQUIRED / ENV-BLOCKED 或 NOT-RUN`。

候选 fixture 通过现有内部验证令牌构造仅供数据库授权语义单元测试使用的合成 `VerifiedDirectory` 对象；该对象从不传给 `WindowsFileSystem`，不能作为目录句柄/授权来源真实性证明。

## 故障恢复记账

11项故障候选保留原V2.1边界。FR-01（运行声明提交前）与FR-08（侧车终态写入不确定）有实际子进程退出证据，但范围仅为合成SQLite。FR-02至FR-07、FR-09至FR-11涉及真实原生操作、句柄、取消或并发撤权的，候选节点仅为待原生实施/执行合同，不计PASS。8种只读恢复观察均要求拒绝自动继续、重试、回滚或清理；冲突/不完整事实保持UNKNOWN与人工复核。

## 自测过程与保留的失败记录

五轮候选运行均在独立目录保存，没有覆盖原日志：

| Run | 结果 | 记录 |
|---|---|---|
| `20261213T070154Z-28267327` | ERROR，collection | 测试错误导入不存在的私有符号 `_digest_payload`；没有测试正文运行 |
| `20261213T070354Z-c9b4ef55` | ERROR，collection | 同一导入问题仍在；原始记录保留 |
| `20261213T070446Z-4dbdf88b` | FAIL，49节点收集 | 测试夹具路径保护拒绝；未因该次结果宣称产品失败 |
| `20261213T070627Z-63af5d43` | FAIL，47/49通过 | 两条候选断言与实际已审业务合同不一致：撤权监听收到 `invalidated, False`；锁存异常为英文消息而测试要求中文。仅修正候选测试期望，未改产品源码 |
| `20261213T070710Z-1d1378f4` | PASS，49/49 | 修正后完整候选自测；原错误与失败材料仍保留 |

上述历史失败是测试建设过程记录。最新PASS仅表示所列未批准候选测试在该精确产品身份及隔离环境下执行通过，不是14项合同总体通过。

## 新正式范围建议（待审，不授权）

见 `candidate/contracts/proposed_formal_scopes.json`：

1. 建议 `file_organization_contract01`：32节点（当前30项模块/合同探针 + 2项真实进程/SQLite隔离探针）。这些节点以外部包内路径记录，若迁入产品仓库，必须重新收集并批准最终node IDs。
2. 建议 `file_organization_test_harness01`：17节点（14个评分器负向测试 + 3项矩阵完整性测试），独立于产品行为范围。
3. Windows原生范围暂不提节点ID；必须先由独立评审冻结原生测试文件、确定环境与可控故障钩子，再单独申请批准。

当前候选测试与正式安全插件/runner尚未接线；不得直接拷入已批准目录后运行。

## Pin与历史责任

规范只读复算结果：29/380；5个 `static_only` / 1,002节点锁定。批准范围中 25范围存在 231条源码Pin失配引用，覆盖61个唯一文件。5个静态范围的仓库内Pin无差异。Runner canonical SHA维持 `17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534`。还有11项外部 `@v09` 源码Pin来源未验证。

六个文件整理执行层模块在现行批准范围中均无显式Pin引用，分别的当前SHA列于 `module_coverage_matrix.csv`。本轮未改变任何官方pin、catalog、approved节点、runner、安全插件或产品源码。全量差集保存在 `evidence/pin-ledger-readonly.json`。

后续治理计划见 `pin_governance_plan.md`，需先完成候选独审、正式测试路径迁移/节点冻结与总控授权，再分离原生测试准入，最后依正式EE01入口开展统一回归。历史 UNKNOWN 现场及FILE-CORE03仍锁定。

## 文件和结果索引

- 候选测试：`candidate/tests/`。
- 隔离合同：`candidate/contracts/`。
- 只读Pin计算器：`candidate/support/recalc_pin_ledger.py`。
- 最新运行原始日志、49 node IDs、运行身份、合成文件系统快照：`evidence/runs/20261213T070710Z-1d1378f4/`。
- 全部中间失败/错误运行：`evidence/runs/` 下各自run目录。
- 全新Windows原生执行SOP：`windows_native_execution_sop.md`。
- 详细Pin治理计划：`pin_governance_plan.md`。

## 结论

TG01候选建设及隔离自测完成，待 Google 审查测试契约、测试隔离和候选充分性。正式批准范围没有新增；原生Windows测试没有执行；不构成执行层开放、FUNC-15关闭或Batch 05放行。
## 正式治理文件身份

本轮只读记录：`test_scopes.json` SHA-256 `fb5a49b909c8ac23bf196bde632c493f133283cd0c03f108f320149923500073`；`approved_nodes.json` SHA-256 `3e306f1ee43da05e596c4662dd1fef5c0404dcfd3cabd34602a95072ea9f8268`；`test_runner.py` 原始 SHA-256 `624afeccbeee4b5454bff12c5c8653b0195b4eb429e4f8100fdd4050f397ea2a`；安全插件 `knowledge_core02_test_safety.py` SHA-256 `433d47efef0cc615bd3883081acd063d6228f250e98859165ee5888684d6043d`。Canonical runner SHA保持`17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534`。详细记录见`evidence/protected_governance_file_hashes.json`。以上官方文件在本轮均未更改。