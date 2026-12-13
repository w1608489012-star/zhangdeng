# FINAL-BATCH05-FILE-ORGANIZATION-TEST-GOVERNANCE-FIX02

## 执行结果与准入边界

本轮限定测试工程整改已完成，交付一个待独立复审的测试候选。**这不是正式批准测试集，也不是产品文件整理安全验收或发布批准。**

- 便携候选：55 个产品合同/恢复节点与 21 个测试工程自检节点，共 76 节点，最终隔离自测 PASS（228 阶段记录）。
- Windows 原生候选：16 节点已在拟入仓布局下重新收集，均为 `COLLECTED_NOT_RUN`。实际原生运行门禁为 `ENV-BLOCKED`：当前进程处于 AppContainer，且未建立获准原生测试边界；测试文件操作未开始。
- 正式批准状态：未批准。`test_scopes.json`、`approved_nodes.json`、`test_runner.py`、官方安全插件及 Pin 未修改；未运行现行正式 pytest、EE01 或 static_only。
- 产品状态继续为 `INTEGRATION BLOCK / NOT RELEASE READY`；FUNC-15 仍 PARTIAL，FilesPage 正式执行入口仍关闭。

## 一、身份

### 产品仓

| 项目 | 值 |
|---|---|
| Branch | `v2-final-batch05-layout-redesign-implement01` |
| Commit | `bd95b204bd07f3ff225e1f6ab881805b7fc9f3f8` |
| Tree | `25fa3bf5b5d0da25950f49086d28e1ea5d0e76ea` |
| Parent | `cc6a42ac2105b95cbec4724f590dc262d2968141` |
| App Tree | `eb2eeafba489b27647fdec42fa2ce5938899efdd` |
| 工作树 | 开工、候选运行和收尾核验均洁净 |
| 权威 V2.1 设计 SHA-256 | `11be717596399327ed37ce267e3b2481e433626352d4d8438a89a2551dcfd511` |

官方安全插件 `v2/app/evidence/knowledge_core02_test_safety.py` SHA-256 仍为 `433d47efef0cc615bd3883081acd063d6228f250e98859165ee5888684d6043d`。所有正式目录与 Pin 均保持未变。

### 独立测试候选仓

施工起点为 `cde40c71d38f16c3cddd6eacb68062deb349f6c0`，其父提交为 `d7ca6e20da3ff50e77e8ce11f1e1a3cbeaca148d`。本轮最终本地提交身份见同包 `DELIVERY_RECEIPT.md`。候选仓与产品仓分离。

## 二、FIX-A：TGR02-NAT-01 Junction helper

移除 `cmd.exe /c mklink` 测试方式，改用固定的 Python/Win32 helper `candidate/helpers/file_org_junction_child.py`。候选只接受四种枚举位置，校验 marker 管理的合成根、祖先链、目标在隔离边界内、helper 源身份及实际创建对象类型；输出需包含 Junction reparse tag 与对象身份。只有 helper 明确报告不支持时才可 SKIP；helper 异常、错误输出或创建后对象类型不符均为 FAIL。原有四个产品拒绝 Junction 节点保持原合同。

独立安全插件提案及差异位于 `candidate/proposals/knowledge_core02_test_safety_tg01_proposal.py` 与 `.patch`。helper 精确 SHA 和调用约束在 `candidate/contracts/security_plugin_helper_whitelist_proposal.json`。这是提案，不是官方插件更改或批准。

## 三、FIX-B：TGR02-NAT-02 子进程加载与身份

`file_org_native_crash_child.py` 现在先核实固定候选/正式布局允许的源文件集合、逐文件 SHA-256、产品 Git 身份及六个产品执行层模块 Pin；正式布局还要求精确产品仓路径。候选源与正式目标布局各自使用明确导入路径。新增 `--import-smoke`，只做固定身份核验和导入，禁止接受目录、方案或故障操作参数。

独立 import smoke：`evidence/native_child_import_smoke/20261213T114654Z-2ceb24c9/`，结果 PASS、`filesystem_calls=0`。六个原生崩溃节点的旧 `ModuleNotFoundError` 原始运行 JSON 已逐字节保留于 `evidence/historical_review02/EVIDENCE_02_NATIVE_16_UNMODIFIED_RUN.json`（SHA-256 `59e2c2ad79ce7a84328a53fc3b926600446929f772bf8db1374a6571b11d276f`）。本轮不删除旧失败，也不以 smoke 替代六项崩溃场景运行。

## 四、FIX-C：TGR02-NAT-03 / NAT-04

原生移动前先读取源文件摘要，避免“移动后再读源路径”。六个真实子进程崩溃场景增加 hook 与 observed outcome 的逐场景精确对应断言：

| 场景 | 必须观察到的结果 |
|---|---|
| `before_same_volume_move` | `ambiguous` |
| `after_same_volume_move` | `observed_target_only` |
| `after_category_directory_create` | `ambiguous` |
| `during_cross_volume_chunk` | `observed_temp_only` |
| `after_temp_verify_before_publish` | `observed_temp_only` |
| `after_cross_volume_publish` | `observed_source_and_target` |

同时核对对应 hook、running 账本状态、源/目标/临时对象身份及内容事实。对于移动后源已不存在的场景不再尝试从旧路径读取摘要。六个节点只收集、未执行；以上是候选断言增强，不是原生结果 PASS。

## 五、FIX-D：入仓及安全插件治理准备

### WP-01 / WP-02

四个子进程调用均采用固定参数、显式 `cwd`、`shell=False` 和有限超时；移除不合规 `check=False` 显式参数。Profile ID 验证为 `^tg01-[0-9a-f]{32}$`，且插件提案和 helper 两端都有约束。意外参数、错误路径、缺失 marker、身份不符及超时在启动子进程前拒绝。

### WP-03

NAT-02 helper 加载路径与哈希清单已固定，import-only smoke 通过。六个崩溃节点尚未在合规原生环境运行，故原生白名单仍是条件提案，不能批准正式执行。

### WP-04

不提交任何 `cmd.exe` 白名单。提案仅增加专用 Junction helper 精确路径/哈希/参数合同。隔离政策自测 5 个允许与 13 个拒绝案例 PASS；自测未创建 subprocess，未执行文件操作 helper，未修改产品仓或官方插件。两项故障注入结果明确为模拟 fail-closed，不声称真实插件进程创建验证。

提案整体仍为 `PROPOSAL_ONLY_NOT_APPROVED`。范围逐项结论和所需条件见 `candidate/contracts/security_plugin_helper_whitelist_proposal.json`。

## 六、拟入仓路径及重新收集

在隔离临时副本中从批准产品 HEAD 的 `git archive` 生成 app staging，应用候选的拟入仓路径和隔离官方插件副本，仅执行 `--collect-only`。最终收集记录：

- `file_organization_contract01`：55 个唯一节点，3 个测试模块。
- `file_organization_native_windows01`：16 个唯一节点，1 个测试模块，状态 `COLLECTED_NOT_RUN`。
- `file_organization_test_harness01`：21 个自检节点，2 个模块，继续独立于产品 EE01。
- 共 6 个实际测试模块；76 个便携节点由前两类便携集合（55+21）构成，16 原生节点独立。

收集凭据：`candidate/contracts/formal_staging_collection.json` 与 `evidence/native_collection/20261213T114655Z-f33d35ee/collection.json`。全部拟入仓路径、SHA-256 与产品依赖在 `candidate/contracts/formal_path_dependencies.json`。拟入仓不表示批准；节点身份须在后续正式迁移后重新冻结。

## 七、FIX-E：归档勘误

四项勘误集中登记在 `TG02_ERRATA.md`。旧 FIX01 报告、旧 ZIP 和旧 SHA 清单均保留原样；新包独立标识 FIX02 和自己的摘要。FR-10 文字已精确说明真实注入窗口及“单项复制取消”与“后续批次项不启动”之间的覆盖差异。

## 八、运行证据

| 项目 | 实测结果 | 证据 |
|---|---|---|
| 便携候选 | 76/76 PASS，228 阶段记录，退出码 0 | `evidence/runs/20261213T114709Z-84466585/run.json` 及同目录原始日志/清单 |
| 正式路径隔离收集 | 55 + 16，全部唯一，收集退出码 0，未执行测试体 | `candidate/contracts/formal_staging_collection.json` |
| 安全插件提案负向/正向自测 | 5 正向、13 负向 PASS；无 subprocess/文件操作 | `evidence/plugin_policy_selftests/20261213T114643Z-91fc4169/plugin_policy_selftest.json` |
| 原生 helper import smoke | PASS；文件系统调用数 0 | `evidence/native_child_import_smoke/20261213T114654Z-2ceb24c9/result.json` |
| 原生候选收集 | 16 个唯一节点，`COLLECTED_NOT_RUN` | `evidence/native_collection/20261213T114655Z-f33d35ee/collection.json` |
| 原生运行门禁 | `ENV-BLOCKED`；AppContainer 无法建立批准边界；文件操作未开始 | `evidence/native_preflight/20261213T114658Z-a1e81eab.json` |

便携运行使用 `D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe`，Python 3.12.4、pytest 7.4.4、PySide6 6.8.3、Qt 6.8.3。使用全新候选合成根并保留运行后快照；产品仓运行前后身份一致。原生执行未绕过隔离、未提权、未更改安全配置。

此前 staging 适配中有若干工具迭代失败，原始日志保留。仅最终成功 staging 的收集记录纳入本次结果；历史失败不覆盖、不伪报为产品测试失败。

## 九、合同与覆盖追溯

- 14 项安全合同：`candidate/contracts/security_contracts_14.json` 与 `security_contract_coverage.csv`。
- 11 项故障边界：`candidate/contracts/fault_recovery_11.json` 与 `fault_recovery_coverage.csv`。
- 8 类恢复观察：`candidate/contracts/recovery_observations_8.json` 与 `recovery_observations_coverage.csv`。
- 六个产品模块覆盖/Pin 矩阵：`module_coverage_matrix.csv`。未纳入 approved scope 仅表示批准治理覆盖缺口，不是覆盖率工具测得零行覆盖。
- 新建议范围及节点：`candidate/contracts/proposed_formal_scopes.json`，正式批准状态为 `NOT_APPROVED`。

## 十、Pin 及历史责任

本轮只读 canonical 复算见 `evidence/pin_recalculation.json`：29 approved scopes / 380 nodes / 527 scope Pin refs；25 范围、328 节点、61 唯一源码文件、231 引用失配；5 个 static_only / 1,002 节点维持锁定；canonical runner SHA `17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534`；11 个外部 `@v09` Pin 未验证。没有同步 Pin。

继承 TGR01-DEF-01/02/04/05/06 关闭责任及 55 便携产品节点、21 自检节点证据；不重新打开后台整改。四项 OBS-CR01-01～04 继续挂账。历史 UNKNOWN 现场未访问、未修改。FUNC-15 PARTIAL、FILE-CORE03 LOCKED、DEF-08 PARTIAL 等边界均保留。

## 十一、复审待办与停止点

本轮交付后停工，交 Google 对 FIX02 差异、候选安全合同、节点覆盖和隔离提案定向独立复审。原生 16 项须在另行批准、非提升、非 AppContainer 的标准 Windows 环境完成准入；跨卷节点另需第二块本地 NTFS 卷。官方插件、catalog、approved nodes、Pins 与正式 EE01 运行必须等待单独批准。没有开放 file.organize 产品执行能力。
