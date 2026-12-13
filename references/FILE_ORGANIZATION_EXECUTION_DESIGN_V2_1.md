# FUNC-15 文件整理执行层实施级安全设计 V2.1

**状态：V2.1 设计勘误候选；四组响应已合并，待 Google 窄范围独立复审及总控裁决。**  
**本文件只修订设计与 DDL 草案；不实现执行器、不新增产品权限、不执行 DDL、不修改产品 schema、不开放写入能力。**  
**继承：V0.16 主题、当前只读规划卡片、FILE-CORE03 LOCKED、FUNC-15 PARTIAL。产品源码及 Product App Tree 必须保持不变。**

**基线：V2 源文件 SHA-256 `51be3751a8908c2b0e86be24596d8af9a633da72e5d746f38486b5961d5ed41a`；Google REVIEW03 归档 14/14 校验通过，SHA256SUMS.txt SHA-256 `ebe732821436440a5be97d7e0979589ecfb5f12b88c5e119b50fab5feba0dc54`。本 V2.1 为设计候选，不代表源码实施正确、实机测试通过或获得施工授权。**

## 0. 决策摘要

本设计采用以下保守首版边界：

1. `file.organize` 是独立能力；来源和目标分别授权。搜索授权、目录定位授权、应用登记、审批或其他功能授权均不能推导文件写权。
2. 首版只包含两种单项操作：**同卷跨父目录移动**；**跨卷复制并保留来源**。不实现跨卷“复制后删除来源”，也不提供独立删除、覆盖、任意改名或批量重命名。
3. 同一父目录中的移动一律拒绝，不能借整理入口实现 `FILE-CORE03` 已锁定的原地改名。源根与目标根可以是同一已授权目录，但每个项目仍须移动到不同的父目录；来源根与目标根若仅部分重叠则拒绝。
4. 文件系统动作由未来的 V2 句柄层完成。不能把 `resolve()`、`exists()`、路径式 `stat()` 或“先检查再用完整路径打开”当作授权或 TOCTOU 保护。现有 V1 只读安全原语可以供只读核验复用；其私有句柄对象不跨层传递，V1 `src/` 保持零修改。
5. 权限、计划、逐项执行事实和恢复账本建议保存在独立 V2 sidecar 数据库，与 V1 LocalStore、任务表及权限审计分离。所有新授权默认关闭；旧搜索授权不迁移为整理授权。
6. 文件系统与 SQLite 没有共同原子事务。任何系统调用与账本不能一致确认时都进入 `unknown / needs_manual`；不自动重试、不自动回滚、不自动继续。
7. 实施准入、隔离验证、独立复审、Windows 原生验收及正式开放是不同门禁。V2.1 只提交设计勘误和后续授权申请，不请求或取得执行层施工、数据库迁移、合成写测试或产品开放授权。

### 0.1 业务操作表

| 情形 | 首版行为 | 来源是否保留 | 绝不执行 |
|---|---|---|---|
| 同卷、源与目标父目录不同 | 通过目标父目录句柄执行一次无覆盖的原子重命名/移动 | 移出原位置 | 覆盖、自动改名、同父目录改名 |
| 跨卷 | 在目标卷建立独占临时副本、校验内容、无覆盖发布 | **保留来源** | 跨卷删源、将复制描述为移动 |
| 目标分类目录不存在 | 仅在用户最终确认后按句柄相对路径新建；计划中显式列出 | 不适用 | 隐式创建、完整路径递归创建 |
| 目标名称冲突/大小写冲突 | 拒绝该项；整批确认前显示冲突 | 保留来源 | 覆盖、自动加序号或跳过后仍报成功 |
| `UNKNOWN`、撤权、身份漂移或句柄释放未知 | 停止本项后续动作及整批后续项，进入人工核验 | 不推定 | 重放系统调用、自动补偿、自动清理未知对象 |

## 1. 范围、术语与不变事实

### 1.1 当前阶段和未来阶段

| 阶段 | 可做事项 | 本设计状态 |
|---|---|---|
| 当前获准阶段 | 只读规划、合成只读探针、执行层设计 | 规划卡片已存在；本轮只修复其授权边界 |
| 未来施工准入 | 新增权限模型、sidecar schema、句柄执行层、故障注入 | 未获准；需本设计复审及总控精确施工令 |
| 未来隔离运行验证 | 合成 NTFS 写操作、故障注入、权限和崩溃验证 | 未获准；须在施工令中明确目录、身份及写入范围 |
| 未来原生验收 | 标准 Windows 桌面真实键鼠、原生权限与文件系统行为 | 需 Grok Bot 在隔离档案执行 |
| 正式产品开放 | 面向真实用户开放整理执行权限 | 必须单独由总控与产品负责人批准 |

只读规划成功不等于计划已确认；确认不等于权限；权限不等于某次操作已执行；文件系统结果不能由按钮状态推断。

### 1.2 文件系统前提

首版候选平台为 **Windows 11、经验证的本地 NTFS 卷**。Windows 10、ReFS、FAT/exFAT、网络/映射驱动器、云占位符、未知文件系统及不支持完整文件身份的文件系统，在各自能力未实测并获批准前一律 fail-closed。兼容分支通过合成测试不能代替 Windows 实机兼容性证明。

不得声称抵御拥有完全系统权限的恶意主体。威胁模型覆盖普通并发用户/程序对目录和文件的创建、删除、替换、重命名、授权撤销、进程崩溃、磁盘空间不足、共享冲突、服务/API 失败及返回结果不明。

## 2. 能力与授权合同（安全合同 #1、#2、#9、#10）

### 2.1 精确能力建议

新增独立技能标识：`file.organize`。新增两种独立目录权限标识：

- `filesystem.organize_source`：仅准许对绑定来源目录做授权范围内的列举，以及经独立授权的文件操作所需读取；不能由搜索授权推导写权。
- `filesystem.organize_dest`：仅准许在绑定目标目录范围内按获批合同创建分类子目录和目标落位；不能推导读取目标正文、覆盖、删除或改名既有对象的能力。

每次未来执行还要求技能显式启用、来源 grant、目标 grant 及一次性用户确认同时有效。权限写入 V2 sidecar，不模拟或修改 V1 `PermissionService`。搜索、打开目录、应用登记、工作流执行或其他授权均不能替代整理权限。

授权对象按 grant 记录：`(profile_id, skill_id, permission_id, directory_id, directory_identity, recursive_scope, revision)`。`recursive_scope` 是某一条授权的属性，不是物理目录属性；同一物理目录分别作为 source 与 dest 授权时，各自可有不同的递归范围。用户选择并确认目录时，通过安全句柄核验完整卷身份及 128 位文件 ID。路径前缀不构成授权证明。

每个计划绑定具体的 `source_grant_id`、`destination_grant_id`、两者的权限角色、目录身份、revision 与 `recursive_scope` 快照。授权快照属于计划摘要的规范字段，计划创建后不可在旧计划上静默刷新。任何 grant 撤销、禁用、范围收窄、身份/目录绑定改变或 revision 变化，均使未开始计划失效；正在运行的计划请求协作停止后续项目，不能把已经越过线性化点的当前项伪称为未执行。

### 2.2 路径关系和最小范围

- 来源目录和目标目录必须各自完成用户授权，即使它们是同一个物理目录也要分别授予 source/dest 角色。
- 两个根身份完全相同可用于“当前目录文件归入其下分类目录”，但每个项目的目标父目录必须与源父目录身份不同。
- 两个根目录存在严格祖先/后代关系时拒绝该计划，避免枚举与写入互相嵌套。
- 每个项目只能使用已授权根句柄下的合法组件序列；目标组件由已批准的确定性扩展名规则与原文件名生成，不接受任意路径或分隔符。
- source 的 `recursive_scope=0` 只允许直接子文件；`recursive_scope=1` 才允许按已验证组件链递归。dest 的递归范围独立记录，仅可用于目标根下允许的子目录规划/创建范围。
- 计划摘要绑定两个 grant ID、permission role、目录 ID/身份、grant revision、两个 scope snapshot、技能 revision 与规则版本。预览后的任一相关变化使旧计划/票据失效，必须生成新计划并重新确认，不得用刷新基线使旧预览恢复有效。

### 2.3 撤权线性化及正在进行的单项

V2 授权 store 的并发序列化锁只保护授权快照/计划领取，不跨长时间文件复制持有 SQLite 事务。每项动作开始前，执行协调器在一个短 `BEGIN IMMEDIATE` 事务中核对技能、双目录授权、身份版本、计划摘要及撤销版本，并将该项状态从 `not_attempted` 原子置为 `running`。此提交是该项操作的**开始线性化点**。

撤权事务使用同一协调锁提交撤权版本并发送当前执行的协作取消事件。已在线性化点之前开始的单项不可被伪称“未执行”；撤权后禁止启动后续项。长时间跨卷复制在每个数据块前检查撤权/取消，尝试停止并仅按已持有的临时文件句柄安全处理本次已创建的临时文件。若当前系统调用或清理结果不能确认，记 `unknown`，停止整批，不重试。已经成功提交的同卷移动不回滚。

若撤权与短系统调用竞态，谁先取得线性化锁决定该单项是否已开始；审计记录实际顺序。撤权 UI 必须显示正在进行/结果未确认状态，不承诺撤权能够逆转已开始操作。

### 2.4 FILE-CORE03 防绕过

任何 `source_parent_identity == target_parent_identity` 的项目都拒绝，且没有“整理改名”例外。计划接口不提供独立 rename 操作枚举；未来审查需确认没有隐藏 API、旧票据或 task route 可调用通用重命名路径。不得将 `filesystem.organize_dest` 授权转换为 `filesystem.rename`。

## 3. Windows 句柄与对象身份协议（安全合同 #3、#4、#5）

### 3.1 身份编码

每个对象身份至少保存：卷序列号（64 位无符号）和 `FILE_ID_INFO.FileId` 原始 16 字节（以固定 32 位十六进制小写字符串/字节形式无损存储），身份版本和文件系统类型。显示或持久化不得截断到 64 位。身份仅在句柄被持有并完成本次核验的上下文内标识对象；不得把 Windows File ID 当成永不复用的永久主键。

源文件额外保存大小、修改时间、属性、硬链接数等只读事实。必须确认 `FILE_STANDARD_INFO.NumberOfLinks == 1`；多硬链接拒绝。文件系统不支持 `FileIdInfo` 或身份接口失败即拒绝，不回退到名称、时间戳或 `st_ino` 近似匹配。

### 3.2 根和组件安全打开

1. 对用户选定路径进行纯词法检查（拒绝 UNC、设备命名空间、盘符异常、`.`/`..`、空组件、冒号、流语法、分隔符注入和超长输入）；词法检查只是输入校验，不是授权证明。
2. 取得可信本地卷根句柄并验证卷 GUID/卷序列号与预期本地卷一致。之后所有目录/文件组件逐个相对父目录句柄打开，绝不把多组件相对字符串交给可能穿越重解析点的单次调用。
3. 目录组件候选调用：`NtCreateFile`，`OBJECT_ATTRIBUTES.RootDirectory` 指向已验证父目录句柄，`ObjectName` 仅含一个组件，`OBJ_DONT_REPARSE`、`FILE_OPEN_REPARSE_POINT`、`FILE_DIRECTORY_FILE`，访问位仅含所需枚举/属性权限。取得返回句柄后用 `GetFileInformationByHandleEx(FileAttributeTagInfo)` 检查目录属性并拒绝任何 reparse tag，再用 `FileIdInfo` 比对预期身份。
4. 文件元数据候选调用同样是单组件相对打开，使用 `FILE_NON_DIRECTORY_FILE | FILE_OPEN_REPARSE_POINT`，只申请属性读取；检查属性、完整身份、大小/时间与硬链接数。任何属性未知、身份不符、删除中或重解析点均 fail-closed。
5. `OBJ_DONT_REPARSE` 仅当返回状态明确为 `STATUS_INVALID_PARAMETER` 且独立能力探针确认该选项不受支持时，才允许进入已审查的单组件兼容路径：仍相对父句柄打开并含 `FILE_OPEN_REPARSE_POINT`，随后以句柄属性检查拒绝 reparse。访问拒绝、共享冲突、其他 NTSTATUS、未知状态不得触发降级。兼容路径需独立代码审查和 Windows 实机门禁。
6. 初始根链的每一段均以句柄身份接续；授权根的最终卷、根 File ID 和注册身份一致后才可操作。禁止用 `Path.resolve()` 跟随路径后再把结果当作安全根。

### 3.3 枚举和子项

目录枚举对已验证且短期持有的目录句柄执行（候选：`NtQueryDirectoryFile(FileIdExtdDirectoryInformation)`）；不能先枚举字符串路径再以名称回开。枚举条目的 128 位 ID、属性和父句柄身份作为本次候选，不是永久证明。要读取或操作子项时，必须相对当前父句柄再次打开单组件并核对条目 ID。目录子项继续逐级打开；不能根据路径 `stat` 元数据。

调用 `GetFileInformationByHandleEx(FileCaseSensitiveInfo)` 读取目标父目录真实大小写敏感状态。目录身份、大小写标志或项目顺序任何变化都重新核验。子目录/根短时句柄持有 `FILE_SHARE_READ | FILE_SHARE_WRITE`，不允许 `FILE_SHARE_DELETE`，以防操作期间目录被移出授权树；遇共享冲突立即拒绝，不降低共享约束、不重试。

属性 `FILE_ATTRIBUTE_REPARSE_POINT`、目录/文件对象类型不符、`FILE_ATTRIBUTE_OFFLINE`、`FILE_ATTRIBUTE_RECALL_ON_OPEN`、`FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS`（对应文档化掩码）均拒绝。未知属性/标签、云占位状态不确定、链接/硬链接或文件对象无法稳定绑定时也拒绝，不触发内容召回。

### 3.4 短句柄生命周期

句柄所有权按单次计划、单个当前项目明确登记；每个成功取得的句柄只有一个所有者，并在唯一的生命周期路径中尝试释放。句柄不得跨用户操作、视图会话或 120 秒批次边界持有。

若 `CloseHandle` 返回失败，句柄数值可能已无效或已被系统复用；本进程不得重复关闭该数值，也不得通过新建其他句柄、重新初始化对象或重建执行器解除该事实。执行层设置进程级、不可由业务代码清除的安全锁存：阻断本进程后续 file.organize 写操作及依赖受影响资源状态的操作，不扩大为与该资源无关的全应用禁用。当前项/计划标为 `unknown` / `needs_manual`，记录关闭失败、失败前已经确认的副作用和资源状态不确定性。

写账本本身失败或提交结果不明时，锁存仍须保持；不得假定 `needs_manual` 已持久化。保留原始错误和诊断身份，停止后续文件动作。该锁存只能随进程终止而消失；同进程内无“重新验证后解锁”路径。重启是必要条件但不是恢复许可：新进程只做 sidecar 完整性与身份检查、授权状态复核及只读文件事实核对，不自动清理、回滚、重试或续跑；仍有疑问时维持 UNKNOWN 并要求人工处置及新的授权/确认。

未来 V2 不得捕获并吞掉 V1 `FileHandleReleaseError`，不得清除 V1 既有锁存或借 V2 锁存绕过其保护。V1 锁存与 V2 file.organize 进程锁存分别尊重各自所有权；本设计不修改冻结 V1，也不声称 V2 能解除 V1 锁存。

## 4. 文件操作协议（安全合同 #6、#7、#8）

### 4.1 通用前置条件

最终确认后、每个单项线性化前核对：计划 5 分钟内有效且摘要相同；文件名符合 Windows 单组件规则；来源/目标授权与技能有效；源/目标根、父目录及文件身份和授权记录一致；没有 reparse、云文件、硬链接、大小写冲突、路径超限、锁冲突或未决 UNKNOWN；目标不存在；源和目标父身份不同；任务上限未超。拒绝条件不能通过“忽略冲突”按钮改变。

每批硬上限建议：100 项；单文件最多 512 MiB；跨卷复制总计最多 2 GiB；单条相对路径最多 30,000 个 UTF-16 code units、组件最多 255 个 UTF-16 code units；整批最多 120 秒。任何超限在执行开始前整体拒绝，不自动拆分成更多批次。指标需独立审查并在性能验收后确定，未批准前按更小值执行。

空间预检用 `GetDiskFreeSpaceExW` 查询目标卷，要求可用空间不少于本批跨卷复制字节数加 `max(64 MiB, 5% of planned bytes)` 余量。该预检不是空间保证；写入中仍可能不足，必须按当前状态报告失败/未知。

### 4.2 名称和冲突

- 仅允许单一合法叶名称：不含路径分隔符、冒号/ADS、NUL、控制字符、保留 DOS 设备名、空名称、尾随空格/句点；遵守 NTFS 组件长度界限。
- 不改用户原文件名，不自动追加序号，不自动覆盖，不支持用户输入任意目标路径。
- 目标冲突按已核验目标父目录 `FileCaseSensitiveInfo` 判断：大小写不敏感目录用 Windows 大小写规则；大小写敏感目录按其真实合同比较。出现无法解析的大小写冲突即 `unknown`。
- 批内生成相同规范化目标的项目全部标冲突，不由排序决定任一项胜出。
- `CREATE_NEW`/无替换重命名作为最终原子冲突保护；预检不存在不能代替原子 no-overwrite。

### 4.3 目标分类目录创建

仅在用户最终确认后创建。按目标根句柄逐组件检查：既有目录必须是普通目录且身份确认；缺失末级分类目录时，只能用已验证目标父目录句柄相对的 `NtCreateFile`，`CreateDisposition=FILE_CREATE`、`FILE_DIRECTORY_FILE | FILE_OPEN_REPARSE_POINT`、`OBJ_DONT_REPARSE`，且名称只有一个合法组件。不得用 `OPEN_IF` 接纳并发对象。目标父目录句柄只取完成该操作所需的最小权限，其中创建子目录需要 `FILE_ADD_SUBDIRECTORY (0x0004)`，身份/属性复核可另需 `FILE_READ_ATTRIBUTES (0x0080)`，同步 I/O 才请求 `SYNCHRONIZE (0x00100000)`；不得请求 `FILE_DELETE_CHILD`。新目录句柄只取复核、枚举所需权限。

每个目录创建先记录 `running/creating_directory` 意图；返回句柄后复核对象类型与身份，再记录 `directory_created`。若后续文件项失败但新目录仍存在，不能报告“无副作用失败”；计划按真实完成项为 `partial` 或 `unknown`。不自动删除空目录，因为那会成为未经单独授权的补偿删除。

### 4.4 同卷移动

仅当源与目标卷身份一致、来源文件对象已由可信句柄核验、源句柄拥有 `DELETE (0x00010000)`、目标父目录已核验且与源父身份不同、目标不存在时，才考虑一次句柄相对移动。最小相关访问要求：源文件 `DELETE | FILE_READ_ATTRIBUTES (0x00000080)`，需要同步 I/O 时再加 `SYNCHRONIZE (0x00100000)`；目标父目录 `FILE_ADD_FILE (0x00000002) | FILE_READ_ATTRIBUTES`，需要同步 I/O 时再加 `SYNCHRONIZE`。不得用 `FILE_DELETE_CHILD` 替代源对象 DELETE，也不得申请宽泛 `GENERIC_ALL`。

**本 V2.1 选定候选调用**为 `ntdll!NtSetInformationFile`，使用已经核验的源文件句柄、已核验目标父目录句柄作为 `RootDirectory`，并把单一目标叶名称作为相对名；不调用完整路径 `MoveFileEx` 或 path-based rename。选用此路径依据是本产品 V1 `file_operations.py` 已有的相对句柄原语和 Google 归档所记载的本仓运行观察，而非声称 Win32 API 普遍禁止非空 `RootDirectory`。

**证据边界勘误：**微软 `FILE_RENAME_INFO` 文档明确允许在 `FileName` 为相对名时将 `RootDirectory` 设为目标目录句柄。因此 Google REVIEW03 中“Win32 `SetFileInformationByHandle` 一律拒绝非空 RootDirectory”的表述不作为普遍 API 规则写入本版。本仓 V1 源码注释记录其受测运行器上的 Win32 wrapper 曾返回 `ERROR_INVALID_PARAMETER`；该注释是本仓实现观察线索，本轮未重跑原生探针，也未取得该原始运行日志。未来实现应按明确锁定的 `NtSetInformationFile` 路径构建，不依赖此处未重现的 Win32 wrapper 失败结论。若未来评估 Win32 替代路径，须独立提交结构、运行器与原生证据审查。

`NtSetInformationFile` 的调用合同：`FileHandle`、`IO_STATUS_BLOCK*`、信息缓冲区、`ULONG Length`、`FILE_INFORMATION_CLASS`；同卷目标名相对 `RootDirectory` 指定的父句柄，且不得含分隔符。默认使用 class `FileRenameInformation=10`，其首字段为 1-byte `BOOLEAN ReplaceIfExists=FALSE`；class `FileRenameInformationEx=65` 是另一信息类，首字段为 `ULONG Flags=0`，不得把 BOOLEAN 布局或 `ReplaceIfExists` 语义混入 Ex 调用。Ex 的官方枚举可用性从 Windows 10 version 1709 起；这不证明所有文件系统/系统组合都支持其语义，故只作未来可选路径，未通过能力与原生验证时拒绝，不在操作失败后换 class 重试。

结构缓冲区必须按目标 Python/Windows ABI 建立并校验：64 位布局中 `RootDirectory` offset 8、`FileNameLength` offset 16、变长 `FileName` offset 20；32 位布局依 ABI 重新计算并独立断言。class 10 与 class 65 各自使用独立 ctypes 结构定义，断言字段宽度、偏移、对齐、指针宽度及最小/实际 buffer length。`FileNameLength` 是 UTF-16 字节数而非字符数，尾随 NUL 非必需；分配长度至少为 `offsetof(FileName)+FileNameLength`，不得把固定 `WCHAR[1]` 的 C 结构总尺寸误当作变长字符串长度。

NTSTATUS 失败不得读取 `GetLastError` 充当原因。调用必须保留原始 NTSTATUS，并依据所采用的同步完成合同检查返回状态及 `IO_STATUS_BLOCK.Status`；如异步/`STATUS_PENDING` 无法完成和读取最终状态，不得宣告成功。可用 `RtlNtStatusToDosError` 映射面向用户的错误类别，同时保留原码；若映射不可用或结果为 `ERROR_MR_MID_NOT_FOUND`，显示安全的“未能确认操作结果”文案并锁定为 UNKNOWN。绝不将 Win32 错误码反向当成 NTSTATUS。

调用后，通过已持有源句柄和目标父句柄相对回读对象身份、源名/目标名事实。API 返回成功但实际身份/目录项事实不匹配、返回与回读矛盾或任一句柄关闭未确认，均为 `unknown`；不再调用第二次移动。

### 4.5 跨卷复制并保留来源

仅当卷身份不同才采用复制并保留来源；本版不取得源删除权限。源文件句柄仅申请 `FILE_READ_DATA (0x00000001) | FILE_READ_ATTRIBUTES (0x00000080)`，必要时 `SYNCHRONIZE`，且不授 `FILE_WRITE_DATA` 或 `DELETE`。目标父目录句柄需 `FILE_ADD_FILE (0x00000002) | FILE_READ_ATTRIBUTES`，必要时 `SYNCHRONIZE`。临时目标在该目标父目录中以不可预测、单组件名称通过相对 `NtCreateFile(FILE_CREATE | FILE_NON_DIRECTORY_FILE | FILE_OPEN_REPARSE_POINT, OBJ_DONT_REPARSE)` 独占创建，绝不复用既有目标。

临时目标句柄最小需要 `FILE_READ_DATA | FILE_WRITE_DATA (0x00000002) | FILE_READ_ATTRIBUTES | DELETE (0x00010000)`，以及所选同步 I/O 方式实际需要的 `SYNCHRONIZE`。`DELETE` 仅用于本次句柄相对发布/失败清理，不授予用户通用删除能力。父目录不得因此取得 `FILE_DELETE_CHILD`。

按固定 1 MiB 块读取/写入同一对已核验句柄，边读边算 SHA-256 和字节数。每块前检查取消、grant revision、总时限和磁盘错误；完成后 Flush、复核临时对象身份/大小/哈希，再以 class 10 `NtSetInformationFile(FileRenameInformation)`、`ReplaceIfExists=FALSE`、`RootDirectory=目标父句柄` 将唯一临时叶名发布为最终叶名。仍持有源句柄核验来源保持原位置且身份/大小/修改时间未变；从目标父句柄相对回读目标身份与哈希。任何跨卷删源步骤均不在本设计授权内。

只可清理本次计划创建、尚未发布、仍持有其原句柄且完整身份匹配的临时文件。经独立规则确认属于本次对象后，以 `NtSetInformationFile(FileDispositionInformation=13)` 在该句柄上提交 `BOOLEAN DeleteFile=TRUE`，该类操作要求句柄具有 `DELETE`；禁止 `unlink`、路径删除、宽泛目录删除权限及对不明/已发布对象的补偿清理。记录 cleanup intent 与 API 结果；只有 disposition 成功、唯一句柄关闭得到确认，并按安全相对核验确认该临时叶项已不存在时才记 `temp_cleanup_confirmed`。若标记删除、关闭或后续事实有任一不确定，记录 `temp_cleanup_failed/unknown`，不得盲目重试或按同名再删。CloseHandle 失败还触发 §3.4 的本进程锁存。

跨卷成功状态必须明确为 `succeeded_copy_source_retained`（“已复制到目标位置，原文件仍保留”）。取消只阻止后续项并尽力中断当前块式复制，不承诺回滚已确认的目录或目标副作用。发生部分副作用记 `partial`；无法确认临时/已发布目标、源状态或 ledger 提交记 `unknown`。

### 4.6 错误和状态映射

`NtSetInformationFile`、`NtCreateFile` 等 Native API 的原始 NTSTATUS 与 `IO_STATUS_BLOCK.Status` 作为内部诊断事实保存；只把经过已知映射的安全类别展示给用户，不显示原始堆栈或路径敏感数据。`RtlNtStatusToDosError` 仅负责 NTSTATUS 到 Win32 系统码的单向展示映射；未知码、缺少映射、API 不可用、操作可能已部分发生或回读与系统调用返回不一致时，使用 UNKNOWN/“结果尚未确认”，不虚构“未执行”。Win32 API 失败则只使用对应 Win32 返回合同的错误码，不混用 NTSTATUS。

无副作用 `failed_no_effect` 仅在独立对象事实证明没有持久副作用、临时对象已安全确认清理且资源关闭状态已确认时成立；否则为 `partial` 或 `unknown`。所有异常均禁止自动重试。

## 5. 计划、双重确认及执行状态机（安全合同 #9–#12、#14）

### 5.1 计划摘要

只读规划仍是会话内数据。执行准备阶段生成 canonical UTF-8 JSON（稳定字段顺序、明确版本）并计算 SHA-256。摘要绑定 profile、来源/目标 directory ID 与完整根/父/文件身份、具体 `source_grant_id`/`destination_grant_id`、permission role、各 grant revision 与 `recursive_scope` 快照、技能 revision、相对组件、操作模式、目标名称、字节数、冲突状态及规则版本。

授权快照在计划版本中不可变。任一字段变化、重新搜索、来源/目标 grant 撤权或变更、scope 收窄、身份漂移或超过 300 秒 TTL，均使该计划和相关票据失效。权限/作用域变化时旧计划转 `invalidated`，用户必须基于当前有效授权重新生成计划；不能用刷新授权快照的方式复活旧 digest 或旧预览 token。

哈希不是授权本身，也不能阻止具有 sidecar 完全写权限的恶意主体；它用于把用户确认绑定到精确计划、授权身份与版本。

### 5.2 确认流程

1. **只读预览**：显示来源/目标范围、操作类型、数量、冲突、跳过项、拟建目录、跨卷复制将保留来源、部分完成/UNKNOWN 风险和 5 分钟有效期；不生成执行票据。
2. **第一次确认**：用户主动选择“继续核对此规划”。短事务重新读取技能与两条 grant 的身份、角色、目录、revision、递归范围和对象身份。若与当前 plan snapshot 任一字段不同，原计划转 `invalidated` 并停止；不得就地刷新旧计划的 scope、digest 或 token。全部完全匹配时，仅把同一摘要对应版本转为 `reviewed`。
3. **最终执行确认**：第二个明确确认表面展示同一 plan digest 与逐项动作。确认前及票据领取线性化点再次比对不可变快照和最新 grant；任一变化均拒绝并失效。票据被原子消费后才可逐项进入 §2.3 线性化点。
4. **单项运行**：每项写入开始事实之前复核技能、source/dest grant、身份和摘要。撤权先后由短 `BEGIN IMMEDIATE` 事务决定；撤权后不再启动未开始项目。双击/并发仅一个领取成功。

取消只阻止后续未开始项，并协作请求中断当前可停止的复制；不撤销已成功移动/复制，不承诺回滚。取消后的结果不明则 UNKNOWN。

### 5.3 状态迁移表

| 对象 | 当前状态 | 事件及必要前提 | 下一状态 | 持久事实/用户表达 |
|---|---|---|---|---|
| 计划 | `planned` | 用户第一次确认且摘要仍匹配 | `reviewed` | 已审核本版规划；尚未操作文件 |
| 计划 | `reviewed` | 双 grant、身份、冲突复核通过并签发短票据 | `ready` | 等待最后确认；票据绑定计划摘要及过期时间 |
| 计划 | `ready` | 一次性票据原子消费成功 | `running` | 本规划已开始逐项处理 |
| 计划 | `planned/reviewed/ready` | 用户取消/关窗且无副作用 | `cancelled` | 规划已取消；文件未改变 |
| 计划 | `planned/reviewed/ready` | 任一绑定 grant 被撤销、禁用、收窄或 revision/身份变化 | `invalidated` | 此版本失效；没有开始文件动作；必须重新规划及确认 |
| 计划 | `running` | 请求取消或 grant 发生变化 | `cancel_requested` | 停止后续项目；当前已开始项如实收敛，不表示回滚 |
| 计划 | `running/cancel_requested` | 全部项成功且事实可确认 | `succeeded` | 逐项报告真实结果 |
| 计划 | `running/cancel_requested` | 至少一项成功/目录或发布副作用保留，或存在未执行/跳过项，且无 UNKNOWN | `partial` | 已完成、失败及未执行项分别列出 |
| 计划 | `running/cancel_requested` | 至少一项 `failed_no_effect`，全部项均已结算；无成功/UNKNOWN/运行/未尝试/跳过项，且没有持久目录、临时文件或目标副作用 | `failed` | 整批失败；独立事实证明没有留下持久操作结果；瞬态临时对象须已确认清理并记入账本 |
| 计划 | 任意活动态 | 某项结果、句柄或资源状态不能确认 | `unknown` | 结果未确认；停止后续项目，不自动重试 |
| 计划 | 任意终态 | 人工只读核验补录事实 | `needs_manual` 或经审计的事实终态 | 不执行补偿动作；记录证据来源 |
| 项目 | `planned` | grant、身份、计划摘要核验通过并进入线性化点 | `running` | 记录 `operation_started` 与授权版本 |
| 项目 | `running` | 无覆盖移动/复制及独立事实复核通过 | `succeeded_move` / `succeeded_copy_source_retained` | 记录源/目标身份及跨卷哈希 |
| 项目 | `running` | 明确错误且独立事实证明无持久副作用，资源关闭与临时清理均已确认 | `failed_no_effect` | 错误类别与真实瞬态/清理事实；不重试 |
| 项目 | `running` | 已有副作用但未完成/未能清理 | `needs_manual` 或计划 `partial` | 逐项列明已确认的副作用，不能称无影响失败 |
| 项目 | `running` | 调用后/Flush/Close/回读事实不确定 | `unknown` | 保留原因；整批停止 |
| 项目 | `planned` | 整批停止或取消时尚未开始 | `not_attempted` | 无副作用，不表示失败 |
| 项目 | `planned` | 用户选择排除/目标冲突 | `skipped_conflict` / `skipped_by_user` | 不进入执行 |

只有全部执行项均为 `failed_no_effect`，且至少有一项失败，才允许计划终态 `failed`；若有目录创建、已发布目标、未清理临时文件、成功项、未尝试/跳过项或结果未知，应按持久事实进入 `partial` 或 `unknown`，不得用 `failed` 隐藏副作用。`unknown` 优先级最高。

禁止迁移：`invalidated -> running`、`unknown -> running`、`succeeded -> running`、`cancelled -> running`、`needs_manual -> running`。重试必须基于新的计划、当前 grant 身份/版本、独立用户确认及新票据；UNKNOWN 本身不得自动重试。

## 6. V2 sidecar 数据模型及 SQLite DDL 草案（安全合同 #13）

### 6.1 存储决策

建议未来新增 profile-local `file_organize_v1.sqlite3` sidecar，不改现有 V1/V2 schema，不写 V1 的 `tasks`、`file_operation_plans` 或 `permission_audit`。授权、计划快照、逐项副作用账本及审计必须在同一个 sidecar，以便授权撤销、票据领取和执行事实使用本地短事务串行化。侧车只在经验证的本机文件系统上工作；SQLite WAL 不支持依赖网络文件系统的跨主机共享内存协调。若需迁移/备份，必须执行本节的 WAL 一致性流程，不得只复制主数据库文件或静默复制有效授权。

固定候选 SQLite 配置：数据库初始化时执行 `PRAGMA journal_mode=WAL` 并检查返回值确为 `wal`；每条连接执行并回读 `PRAGMA synchronous=FULL`、`PRAGMA foreign_keys=ON`、`PRAGMA busy_timeout=5000`。未知/不支持/未生效配置均 fail-closed；不回退到 DELETE journal mode。WAL mode 会持久化，但连接级设置仍须逐连接核验。保持 SQLite 默认自动 checkpoint，除非后续性能审查另批。

只在所有读写连接已排空且没有活动事务时进行干净关闭/备份/迁移 checkpoint：调用 `sqlite3_wal_checkpoint_v2(..., SQLITE_CHECKPOINT_TRUNCATE, &pnLog, &pnCkpt)` 或等价的 `PRAGMA wal_checkpoint(TRUNCATE)`，核验 API 返回状态、busy/日志/完成帧报告及主库完整性。不得假定仅收到调用返回就一定完整；存在 reader/writer、busy、日志未完成或任何不一致时，保留数据库及其 WAL/SHM 相关文件并阻止复制/发布。不得手工删除 `-wal`/`-shm`。备份优先用 SQLite Online Backup API；若使用已关闭数据库文件复制，必须先确认完整 checkpoint 与全部连接关闭，并保全需要的同一数据库文件集。

SQL 事务只覆盖 sidecar 内的授权线性化、计划状态与账本写入；不跨文件系统 I/O 持 SQL 事务，也不声称 SQLite commit 与文件操作原子。WAL 在本机提供读写并发但仍只有一个 writer；`busy_timeout` 到期即报告受限失败，不自动重试未知写入。`synchronous=FULL` 加强数据库提交持久性，不证明文件系统侧动作与账本同时提交。

Sidecar 创建、schema migration 与 profile 发布仍需暂存、完整性/外键检查、profile identity 核验后才可发布；任一环节失败不得开放部分权限。新 profile 默认无技能启用、无有效授权。

### 6.2 DDL 候选（仅设计，不执行）

以下是修订后的 V2.1 候选结构，不执行、不迁移现有数据库，也不构成 schema 授权：

```sql
PRAGMA journal_mode = WAL;
PRAGMA synchronous = FULL;
PRAGMA foreign_keys = ON;
PRAGMA busy_timeout = 5000;

CREATE TABLE organize_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
-- schema_version=1; profile_id 必须与当前 V2 profile identity 精确匹配。

CREATE TABLE organize_skill_state (
    skill_id TEXT PRIMARY KEY CHECK (skill_id = 'file.organize'),
    enabled INTEGER NOT NULL CHECK (enabled IN (0, 1)),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    updated_at_utc TEXT NOT NULL
);

CREATE TABLE organize_directories (
    directory_id TEXT PRIMARY KEY,
    profile_id TEXT NOT NULL,
    canonical_path TEXT NOT NULL,
    volume_serial_hex TEXT NOT NULL CHECK (length(volume_serial_hex) = 16),
    file_id_hex TEXT NOT NULL CHECK (length(file_id_hex) = 32),
    identity_format INTEGER NOT NULL CHECK (identity_format = 1),
    filesystem_kind TEXT NOT NULL,
    enabled INTEGER NOT NULL CHECK (enabled IN (0, 1)),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    created_at_utc TEXT NOT NULL,
    updated_at_utc TEXT NOT NULL,
    UNIQUE (profile_id, volume_serial_hex, file_id_hex)
);

CREATE TABLE organize_grants (
    grant_id TEXT PRIMARY KEY,
    profile_id TEXT NOT NULL,
    skill_id TEXT NOT NULL CHECK (skill_id = 'file.organize'),
    permission_id TEXT NOT NULL CHECK (
        permission_id IN ('filesystem.organize_source', 'filesystem.organize_dest')
    ),
    directory_id TEXT NOT NULL REFERENCES organize_directories(directory_id),
    recursive_scope INTEGER NOT NULL CHECK (recursive_scope IN (0, 1)),
    enabled INTEGER NOT NULL CHECK (enabled IN (0, 1)),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    granted_at_utc TEXT NOT NULL,
    revoked_at_utc TEXT,
    UNIQUE (profile_id, skill_id, permission_id, directory_id)
);

CREATE TABLE organize_plans (
    plan_id TEXT PRIMARY KEY,
    profile_id TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN (
        'planned','reviewed','ready','running','cancel_requested','succeeded',
        'partial','failed','cancelled','invalidated','unknown','needs_manual'
    )),
    schema_version INTEGER NOT NULL CHECK (schema_version = 1),
    plan_digest_sha256 TEXT NOT NULL CHECK (length(plan_digest_sha256) = 64),
    source_directory_id TEXT NOT NULL REFERENCES organize_directories(directory_id),
    destination_directory_id TEXT NOT NULL REFERENCES organize_directories(directory_id),
    source_grant_id TEXT NOT NULL REFERENCES organize_grants(grant_id),
    destination_grant_id TEXT NOT NULL REFERENCES organize_grants(grant_id),
    source_grant_revision INTEGER NOT NULL CHECK (source_grant_revision >= 1),
    destination_grant_revision INTEGER NOT NULL CHECK (destination_grant_revision >= 1),
    source_recursive_scope INTEGER NOT NULL CHECK (source_recursive_scope IN (0, 1)),
    destination_recursive_scope INTEGER NOT NULL CHECK (destination_recursive_scope IN (0, 1)),
    skill_revision INTEGER NOT NULL CHECK (skill_revision >= 1),
    rule_version TEXT NOT NULL,
    created_at_utc TEXT NOT NULL,
    expires_at_utc TEXT NOT NULL,
    first_confirmed_at_utc TEXT,
    final_confirmed_at_utc TEXT,
    ticket_hash_sha256 TEXT UNIQUE,
    claimed_at_utc TEXT,
    cancel_requested_at_utc TEXT,
    invalidation_reason_code TEXT,
    terminal_reason_code TEXT,
    terminal_detail_safe TEXT,
    CHECK (claimed_at_utc IS NULL OR ticket_hash_sha256 IS NOT NULL)
);

CREATE TABLE organize_plan_items (
    item_id TEXT PRIMARY KEY,
    plan_id TEXT NOT NULL REFERENCES organize_plans(plan_id),
    ordinal INTEGER NOT NULL CHECK (ordinal >= 0),
    operation_mode TEXT NOT NULL CHECK (operation_mode IN ('same_volume_move','cross_volume_copy_keep_source')),
    state TEXT NOT NULL CHECK (state IN (
        'planned','skipped_conflict','skipped_by_user','not_attempted','running',
        'succeeded_move','succeeded_copy_source_retained','failed_no_effect','unknown','needs_manual'
    )),
    phase TEXT NOT NULL CHECK (phase IN (
        'not_started','preflight','creating_directory','moving','creating_temp','copying',
        'flushing_temp','verifying_temp','publishing','cleaning_temp','terminal'
    )),
    source_relative_parts_json TEXT NOT NULL,
    target_relative_parts_json TEXT NOT NULL,
    source_root_volume_hex TEXT NOT NULL,
    source_root_file_id_hex TEXT NOT NULL,
    source_parent_volume_hex TEXT NOT NULL,
    source_parent_file_id_hex TEXT NOT NULL,
    source_file_volume_hex TEXT NOT NULL,
    source_file_id_hex TEXT NOT NULL,
    source_size_bytes INTEGER NOT NULL CHECK (source_size_bytes >= 0),
    source_modified_ns INTEGER NOT NULL,
    destination_root_volume_hex TEXT NOT NULL,
    destination_root_file_id_hex TEXT NOT NULL,
    destination_parent_volume_hex TEXT,
    destination_parent_file_id_hex TEXT,
    created_directory_identity_json TEXT,
    source_sha256 TEXT,
    destination_file_identity_json TEXT,
    destination_sha256 TEXT,
    temp_leaf_name TEXT,
    bytes_copied INTEGER NOT NULL DEFAULT 0 CHECK (bytes_copied >= 0),
    operation_started_at_utc TEXT,
    operation_finished_at_utc TEXT,
    side_effect_code TEXT NOT NULL DEFAULT 'none' CHECK (side_effect_code IN (
        'none','intent_recorded','directory_created','temp_created','temp_data_written',
        'temp_flushed','same_volume_move_published','cross_volume_copy_published_source_retained',
        'temp_cleanup_requested','temp_cleanup_confirmed','temp_cleanup_failed','unknown'
    )),
    error_class TEXT,
    error_code TEXT,
    updated_at_utc TEXT NOT NULL,
    UNIQUE (plan_id, ordinal),
    UNIQUE (plan_id, item_id)
);

CREATE TABLE organize_audit (
    audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id TEXT NOT NULL,
    plan_id TEXT REFERENCES organize_plans(plan_id),
    item_id TEXT REFERENCES organize_plan_items(item_id),
    actor_kind TEXT NOT NULL CHECK (actor_kind IN ('user','system','recovery_reviewer')),
    action TEXT NOT NULL,
    decision TEXT NOT NULL,
    occurred_at_utc TEXT NOT NULL,
    details_json TEXT NOT NULL CHECK (json_valid(details_json) = 1)
);

CREATE INDEX organize_items_plan_state_idx ON organize_plan_items(plan_id, state, ordinal);
CREATE INDEX organize_audit_plan_time_idx ON organize_audit(plan_id, occurred_at_utc, audit_id);

-- Service transaction must validate both grant roles/profile/directory/enabled/revision/scope
-- before INSERT and before issuing/consuming a ticket. Existing plans never refresh snapshots.
CREATE TRIGGER validate_plan_grants_before_insert
BEFORE INSERT ON organize_plans
WHEN NOT EXISTS (
    SELECT 1 FROM organize_grants g
    WHERE g.grant_id = NEW.source_grant_id
      AND g.profile_id = NEW.profile_id
      AND g.skill_id = 'file.organize'
      AND g.permission_id = 'filesystem.organize_source'
      AND g.directory_id = NEW.source_directory_id
      AND g.enabled = 1 AND g.revoked_at_utc IS NULL
      AND g.revision = NEW.source_grant_revision
      AND g.recursive_scope = NEW.source_recursive_scope
      AND EXISTS (
          SELECT 1 FROM organize_directories d
          WHERE d.directory_id = g.directory_id
            AND d.profile_id = NEW.profile_id
            AND d.enabled = 1
      )
) OR NOT EXISTS (
    SELECT 1 FROM organize_grants g
    WHERE g.grant_id = NEW.destination_grant_id
      AND g.profile_id = NEW.profile_id
      AND g.skill_id = 'file.organize'
      AND g.permission_id = 'filesystem.organize_dest'
      AND g.directory_id = NEW.destination_directory_id
      AND g.enabled = 1 AND g.revoked_at_utc IS NULL
      AND g.revision = NEW.destination_grant_revision
      AND g.recursive_scope = NEW.destination_recursive_scope
      AND EXISTS (
          SELECT 1 FROM organize_directories d
          WHERE d.directory_id = g.directory_id
            AND d.profile_id = NEW.profile_id
            AND d.enabled = 1
      )
)
OR NOT EXISTS (
    SELECT 1 FROM organize_skill_state s
    WHERE s.skill_id = 'file.organize'
      AND s.enabled = 1
      AND s.revision = NEW.skill_revision
)
BEGIN
    SELECT RAISE(ABORT, 'plan_grant_snapshot_mismatch');
END;

CREATE TRIGGER keep_plan_authorization_snapshot_immutable
BEFORE UPDATE OF profile_id, plan_digest_sha256, source_directory_id, destination_directory_id,
                 source_grant_id, destination_grant_id, source_grant_revision,
                 destination_grant_revision, source_recursive_scope, destination_recursive_scope,
                 skill_revision ON organize_plans
WHEN OLD.profile_id IS NOT NEW.profile_id
  OR OLD.plan_digest_sha256 IS NOT NEW.plan_digest_sha256
  OR OLD.source_directory_id IS NOT NEW.source_directory_id
  OR OLD.destination_directory_id IS NOT NEW.destination_directory_id
  OR OLD.source_grant_id IS NOT NEW.source_grant_id
  OR OLD.destination_grant_id IS NOT NEW.destination_grant_id
  OR OLD.source_grant_revision IS NOT NEW.source_grant_revision
  OR OLD.destination_grant_revision IS NOT NEW.destination_grant_revision
  OR OLD.source_recursive_scope IS NOT NEW.source_recursive_scope
  OR OLD.destination_recursive_scope IS NOT NEW.destination_recursive_scope
  OR OLD.skill_revision IS NOT NEW.skill_revision
BEGIN
    SELECT RAISE(ABORT, 'plan_authorization_snapshot_immutable');
END;

CREATE TRIGGER invalidate_plans_after_grant_change
AFTER UPDATE OF profile_id, skill_id, permission_id, directory_id, recursive_scope,
                enabled, revision, revoked_at_utc ON organize_grants
WHEN OLD.profile_id IS NOT NEW.profile_id
  OR OLD.skill_id IS NOT NEW.skill_id
  OR OLD.permission_id IS NOT NEW.permission_id
  OR OLD.directory_id IS NOT NEW.directory_id
  OR OLD.recursive_scope IS NOT NEW.recursive_scope
  OR OLD.enabled IS NOT NEW.enabled
  OR OLD.revision IS NOT NEW.revision
  OR OLD.revoked_at_utc IS NOT NEW.revoked_at_utc
BEGIN
    UPDATE organize_plans
       SET state = CASE WHEN state = 'running' THEN 'cancel_requested' ELSE 'invalidated' END,
           invalidation_reason_code = 'grant_changed',
           cancel_requested_at_utc = CASE
               WHEN state = 'running' THEN strftime('%Y-%m-%dT%H:%M:%fZ','now')
               ELSE cancel_requested_at_utc END
     WHERE (source_grant_id = NEW.grant_id OR destination_grant_id = NEW.grant_id)
       AND state IN ('planned','reviewed','ready','running');
    -- The service transaction reads affected plans and appends one audit row per state change.
    -- If audit persistence fails, that grant mutation transaction must roll back.
END;

CREATE TRIGGER invalidate_plans_after_skill_change
AFTER UPDATE OF enabled, revision ON organize_skill_state
WHEN OLD.enabled IS NOT NEW.enabled OR OLD.revision IS NOT NEW.revision
BEGIN
    UPDATE organize_plans
       SET state = CASE WHEN state = 'running' THEN 'cancel_requested' ELSE 'invalidated' END,
           invalidation_reason_code = 'skill_changed',
           cancel_requested_at_utc = CASE
               WHEN state = 'running' THEN strftime('%Y-%m-%dT%H:%M:%fZ','now')
               ELSE cancel_requested_at_utc END
     WHERE state IN ('planned','reviewed','ready','running');
    -- The service transaction appends the corresponding audit rows and signals active workers.
END;
```

`recursive_scope` 属于每条 `organize_grants`，不属于唯一物理目录对象。计划通过 grant ID、角色、目录 ID、revision 和作用域快照绑定授权；INSERT/immutability trigger 仅作数据库侧防护，服务仍必须在短事务中复核技能、grant、目录身份和状态。grant 或技能修订触发未开始计划 `invalidated`，正在运行的计划转 `cancel_requested`；服务事务还必须写入对应审计并发出协作取消信号，在下一线性化点拒绝后续项目。

### 6.3 字段及隐私合同

- `canonical_path` 仅用于用户定位和重新建立句柄链；身份授权由卷、完整文件 ID 与当前句柄核验决定。
- `*_file_id_hex` 必须完整 128 位；SQL 长度约束只保证格式，不证明身份真实性。
- `recursive_scope` 仅存于 grant，计划的 source/destination 快照与 grant ID、revision 一起进入 canonical digest；任何差异使计划失效。
- `phase` 和 `side_effect_code` 只能取 DDL CHECK 列举的值。迁移/新版本需先定义状态迁移，再更新 CHECK 集合；未知值使读取或执行 fail-closed，不静默归类。
- 相对组件 JSON 必须逐组件验证、拒绝 `..`/分隔符；不能作为单次系统调用路径。
- `source_sha256`/`destination_sha256` 仅跨卷复制在读取/写入后形成；只读规划不读取正文。
- 审计 details 禁止正文、敏感完整路径、令牌明文和任意堆栈；存稳定错误类别、相对对象显示名和安全身份摘要。
- 计划外键级联删除不允许；历史账本及审计需可保留。用户删除 profile 资料时需独立明示数据清除流程，不把文件整理动作伪装成清除。

### 6.4 Schema 演进及 profile 生命周期

sidecar 自己有单调 `schema_version`。迁移在 sidecar 暂存副本上以单事务执行 DDL、`PRAGMA integrity_check`、外键检查及 profile identity 核验，成功后才替换正式 sidecar。旧 schema 不支持、未来版本、损坏、身份错配或校验异常均 fail-closed；原数据库字节保留且整理技能禁用。不得改 V1 schema v12。Windows 进程中以原子替换/文件句柄约束执行，具体 Win32 行为需实机评审。

profile 复制/迁移不复制有效整理 grants、一次性票据或 `ready/running` 执行授权。历史审计可作为只读历史保留；活动中的计划转为 `needs_manual` 只读状态，不能重放。副本首次启用前用户重新授权两个目录。

## 7. 崩溃边界、真实副作用及只读恢复（安全合同 #11–#14）

### 7.1 崩溃/异常矩阵

| 故障边界 | 账本可能状态 | 文件系统可能事实 | 重启时只读处置 |
|---|---|---|---|
| `running` 提交前崩溃 | `ready` / `not_attempted` | 本项未过线性化点 | 重新授权后可重新预览；不能自动开跑 |
| `running` 已提交、同卷 rename 前崩溃 | `running` | 通常源仍在、目标无；但不得靠通常推断 | 对授权句柄只读核验。能证明无副作用可标 `needs_manual/no_effect_observed`；不能自动重放 |
| 同卷 rename 成功、成功账本提交前崩溃 | `running` | 目标可能为同一 File ID，旧源名缺失 | 只读比对源/目标身份和审计；标 `needs_manual/observed_target_identity`，不自动补记成功、不重命名 |
| 目标目录创建成功、目录身份账本提交前崩溃 | `running` | 新目录可能存在，是否本进程所建需验证 | 只读核验，标 `needs_manual`；不自动删除或接纳未知目录 |
| 跨卷复制块写到一半 | `running/copying_temp` | 临时文件可能部分写入 | 只读核验临时名/身份/大小；不自动续拷或删除；标 `needs_manual` |
| 完整 Flush/Hash 后、最终发布前崩溃 | `running/temp_verified` | 可能存在完整私有临时副本 | 只读校验并标 `needs_manual`; 不自动发布 |
| 最终无覆盖发布成功、终态提交前崩溃 | `running/publishing` | 目标完整副本存在、来源保留 | 只读核对哈希和身份；人工确认后记录，不自动重放复制 |
| SQLite 状态更新失败 | `running` 或未知提交结果 | 文件操作可能已发生 | 重新打开数据库独立核对；任何不确定即锁定为 `unknown` |
| `CloseHandle` 失败/句柄状态未知 | `running/unknown` | 对象操作状态或资源释放状态不明 | 本进程设置不可清除的 file.organize 执行锁存；不重关、不重开解锁；记录已确认副作用与资源 UNKNOWN。进程终止后新进程只读复核且仍不自动重试/清理/续跑 |
| 取消发生于块间 | 当前 item `running`，后项 `not_attempted` | 可有已写 temp 或已完成前序项 | 停止新项；只读核验；不承诺回滚，temp 不确定时 UNKNOWN |
| 撤权发生在项目线性化前/后 | 前项可未开始；后项不得开始 | 已开始项可能完成或 UNKNOWN | 根据授权版本与时间顺序核验；无后续项目自动执行 |

### 7.2 只读恢复协议

启动时先 integrity-check sidecar 并扫描 `running/cancel_requested/unknown` 项。恢复扫描本身不得写计划、清理文件、提交任务或自动更改实际文件。仅对仍有明确用户授权且身份可复核的来源/目标根做句柄只读核验；失去授权时只展示“无法核实”，不得为恢复而临时重新授权。

恢复检查器给出 `observed_no_effect`、`observed_source_and_target`、`observed_target_only`、`observed_temp_only`、`identity_changed`、`access_denied`、`unreadable`、`ambiguous` 结果及证据，不自动设成功/失败。用户或审查员经明确确认后，另写一条 `recovery_reviewer` 审计事件；不能触发文件操作。任何歧义保持 `needs_manual`，整理能力在此 profile 内被阻断，直到合法人工处理。

### 7.3 实际副作用账本

`side_effect_code` 在调用前写 `intent_recorded`；目录创建、移动、临时文件创建、数据块写入、Flush、目标发布分别记录阶段/时间/实际身份。无任何行可写“已执行”只基于 QML 信号、future 完成或系统调用返回；终态需 sidecar 回读以及句柄事实核对。

系统文件操作和 SQLite commit 不能同原子。操作成功但 ledger 不确定，宁可 false negative `UNKNOWN`，不得在数据库写“失败、无影响”或自动重放。

## 8. 计划模块边界与文件级施工清单（安全合同 #1–#14）

下表是未来可能施工清单，不是本轮权限：

| 文件/模块候选 | 单一职责 | 依赖/限制 |
|---|---|---|
| `v2/app/domain/file_organization_permissions.py` | V2 sidecar 技能及双目录授权、撤权版本与短锁 | 不调用 V1 授权写接口；新权限默认关闭 |
| `v2/app/domain/file_organization_store.py` | 上述 DDL、迁移、原子票据领取、计划/逐项账本及审计 | 单独 schema；不修改 `LocalStore` 或 V1 DB |
| `v2/app/domain/file_organization_windows.py` | 最少句柄根链、逐组件安全开/建目录、枚举、同卷 rename、跨卷 copy、ID/关闭管理 | 只支持批准 Windows/FS；无路径式写入后备 |
| `v2/app/domain/file_organization_plan.py` | 从已授权 search results 建确定性规划/摘要与 preflight | 沿用只读规划业务规则，不读取正文 |
| `v2/app/domain/file_organization_executor.py` | 原子领取、逐项授权检查、动作状态与取消/UNKNOWN | 不自动重试/补偿；不得路由到通用 delete/rename |
| `v2/app/domain/file_organization_bridge.py` | 结构化展示状态、确认入口、只读恢复视图 | 仅从真实 service state 映射，权限未获批不可装配 |
| `v2/app/qml/pages/FilesPage.qml` | 现有规划卡片的未来确认/结果呈现 | 不新增稳定 ID/入口，除非批准新增入口；本轮不改 |
| 功能目录/服务装配文件 | 明确未授权、disabled、ready、partial、UNKNOWN | 需逐文件授权，不把页面存在视为能力开放 |

### 明确不做

- 不修改冻结 V1 `src/`、`PermissionService`、V1 SQL/schema、V1 `FileOperationService`。
- 不修改 `main.py`、正式测试、runner、安全插件、Pin、approved nodes。
- 不写入现有 `tasks`、文件操作执行计划、V1 权限表；不新增工作流任务或调度入口。
- 不新增可执行控件、隐藏触发器、预置执行票据或持久化规划能力。
- 不提供通用“文件改名”“删除”“覆盖”“撤回/回滚”模块。
- 不解锁 `FILE-CORE03`，不将已关闭 DEF 重新纳入。

如独审认为必须改冻结 V1 或既有 schema，须另提交文件、函数、合同、影响、回滚策略与 Pin 范围的精确申请；本设计不预先批准。

## 9. 14 项安全合同逐项追溯矩阵

| # | 原合同 | 设计机制/预计位置 | 正向与反例验证 | V2.1 响应及门禁 |
|---|---|---|---|---|
| 1 | 来源目标独立授权、独立 `file.organize`，不能由 search 推导写权 | §2、§6 grants | 仅 source、仅 dest、仅 search、技能禁用、目录嵌套均拒绝且 0 写入 | 角色与递归范围绑定 grant；设计候选待独审，未授权实施 |
| 2 | 每项开始前核验技能/双授权/对象；撤权停后续 | §2.3、§5.1、§6 trigger | 项目间撤权、当前项事实、下一项阻断 | revision/scope/身份纳入计划；未实现，待并发故障验证 |
| 3 | 绑定源根、源父、源文件、目标根/父稳定身份 | §3、DDL identity fields | 同名替换、祖先替换、ID 不支持/复用注入拒绝或 UNKNOWN | 保留 V2 已审设计；本轮未改安全原语 |
| 4 | 所有路径组件拒绝 symlink/Junction/reparse/cloud | §3.2–3.3 | root/中间/叶/分类目录重解析点与云状态拒绝 | 保留 V2 已审设计；真实原生验证仍为后续门禁 |
| 5 | 全链路句柄边界、TOCTOU 与释放锁存 | §3.2–3.4、§7 | 替换竞态、共享冲突、关闭失败、重启 | 关闭失败后同进程不可解除锁存；重启只读复核，不自动恢复执行 |
| 6 | 同卷移动、跨卷复制、目录创建、删除语义明确 | §4.3–4.6 | 结构 ABI、无覆盖、精确 access mask、临时清理及 NTSTATUS | 修订为 `NtSetInformationFile` 候选；RootDirectory 规则按 MS 文档及本仓观察分开陈述；尚待独审与真实 Windows 验证 |
| 7 | 禁止覆盖、冲突清楚处理 | §4.1–4.2、§4.4–4.5 | 同名/大小写/批内冲突/目标占用 | 保留 V2 无覆盖合同；未实施 |
| 8 | 区分 move/copy/copy-delete，不夹带批量删除 | §0、§4.5、DDL operation mode | 跨卷源保留、无删除枚举 | 保留只复制并保留来源，未授权变更 |
| 9 | 短 TTL，执行前全链重新核验 | §2.1–2.2、§5.1–5.2 | 撤权、scope 收窄、身份变化使旧计划拒绝 | plan 绑定 grant ID/role/revision/scope；未实现 |
| 10 | 双重确认、取消安全、一次性防重放 | §5.2、DDL | 双击、取消/关窗、票据重放拒绝 | 保留 V2 设计；未实施，正式测试另批 |
| 11 | 逐项/计划准确终态及持久事实回读 | §5.3、§6、§7 | 全失败无效果、部分副作用、UNKNOWN | 补充 running/cancel_requested → failed 的严格条件；scope 变化计划失效 |
| 12 | 协作取消不称回滚；临时文件安全 | §4.5、§5.2–5.3 | 持柄 disposition、取消、清理失败 | 增 DELETE 权限、class 13 与身份限制；不授权通用删除 |
| 13 | 计划账本、审计、恢复与 schema | §6.1–6.4、§7 | 非法枚举拒绝、grant 绑定、WAL/checkpoint/崩溃恢复 | grant 级 scope、plan 快照、CHECK、WAL+FULL 规格修订；DDL 仍仅设计草案 |
| 14 | UNKNOWN/关闭状态不明即停，禁止自动重试 | §3.4、§4.6、§5.3、§7 | CloseHandle 故障、连续调用、进程重启 | 同进程锁存到进程终止；重启不自动恢复授权/执行 |

**继承审查状态：** REVIEW03 对 V2 裁决为 10 DESIGN PASS（#1–#4、#7–#10、#12、#14）、3 DESIGN PARTIAL（#5、#11、#13）、1 DESIGN FAIL（#6）。**V2.1 的修订仅是候选响应，不改写 Google 历史裁决；四组须经本轮窄范围独立复审后才可更新设计状态。没有任何执行实现或运行测试因此通过。**

## 10. Google 原始 8 项实现级补强响应矩阵

| # | 原始补强 | V2.1 响应位置 | 继承状态 / 本轮状态 |
|---|---|---|---|
| 1 | 权限名、持久化、撤权互斥、FILE-CORE03 防绕过 | §2、§6、§8 | 原 PARTIAL；递归授权归属及旧计划失效已补文字/DDL，待独审与实现门禁 |
| 2 | 原生同卷/跨卷/创建/操作后核验/句柄锁存 | §3、§4 | 原 FAIL；候选 API/结构/权限已修订，未宣告通过，待窄审及原生实测 |
| 3 | 跨卷删源边界裁决 | §0、§4.5 | 原 PASS 保持；跨卷仅复制保留来源 |
| 4 | 上限、空间、占用、大小写及云占位符 | §3.3、§4.1–4.2 | 原 PASS 保持；本轮未改 |
| 5 | TTL、计划 digest、一次性票据、确认/取消 | §2、§5.1–5.3、§6 | 原 PARTIAL；全失败无效果状态映射补齐，待独审与故障验证 |
| 6 | 精确 DDL、schema 演进、running 恢复分类 | §5.3、§6–7 | 原 PARTIAL；grant scope、快照、枚举 CHECK、WAL 规格补齐，DDL 未执行 |
| 7 | 文件清单、冻结 V1 边界、测试/Pin/UI入口 | §8、§12 | 原 PASS 保持；不扩大本轮范围 |
| 8 | 14项隔离、Windows、门禁验证 | §9、§11、§12 | 原 PASS 保持为设计门禁；隔离写探针与原生验收尚未授权/执行 |

## 11. 未来验证矩阵及开放门禁

| 阶段/合同 | 隔离合成验证 | Windows 原生/独立检查 | 必须通过条件 |
|---|---|---|---|
| 设计审查 | 静态追溯 14/14 与 8/8；DDL 与状态图审查 | Google 独立复核 V21-01～04；确认 API 差异与平台边界 | 四组候选勘误无未说明矛盾；仅形成设计意见，不代表施工/运行通过 |
| 权限 | 双目录组合、未授权、过期、技能关闭、撤权 | 标准用户真实授权界面和撤权时序 | 不从搜索授权提升；所有拒绝 0 副作用 |
| 身份/路径 | NTFS隔离root、中间组件/叶替换、128位ID | NTFS Junction真实并发替换；按批准时启用symlink | 实际访问对象身份等于授权对象；未知拒绝 |
| 同卷移动 | 无覆盖跨父 rename、同父拒绝、占用/冲突/权限 | 标准Windows账户，多次真实NTFS操作 | 目标ID等于源ID；唯一父句柄；源名/目标事实正确 |
| 跨卷复制 | 分块/hash/空间/取消/Flush/发布故障 | 两个独立本地NTFS卷；源保留、目标摘要一致 | source未删除；无覆盖；副作用每阶段可回读 |
| 目录创建 | 缺失、并发同名、reparse竞态、部分创建 | 实际句柄相对mkdir与替换 | 只能在目标根内；冲突fail-close；失败不假报无副作用 |
| 冲突/上限 | 大小写敏感/不敏感、批内重复、大小上限 | NTFS实际目录设置、磁盘空间、文件占用 | 无覆盖；超限先拒绝；无自动分批 |
| 计划和确认 | TTL、digest变化、双确认、并发票据、取消 | UI实际两确认/键鼠/关窗 | 每票据一次；取消不承诺回滚；动作对象与确认一致 |
| 撤权并发 | 每个动作前后撤source/dest/skill | 原生双线程/独立进程同步点 | 未开始后续项100% `not_attempted`；当前动作如实 |
| UNKNOWN/关闭 | syscall/ledger/close注入，结果不明 | 进程中断、重启、句柄释放异常 | 本进程关闭失败后持续锁存；重启只读核验，不自动解锁/重试/清理/续跑 |
| 数据/审计 | sidecar损坏/旧版/未来版、事务失败、源profile不变 | NTFS原子替换/ACL标准用户 | 原profile不变；部分schema不可用；无伪造事件 |
| 安全数据 | 正文读取控制、敏感路径日志检查 | 核对实际系统调用及文件哈希 | 规划0正文读；跨卷只读源、写目标；无敏感日志泄露 |

运行证据必须记录精确候选 SHA、数据库/profile身份、卷与文件系统、操作请求、系统调用/身份事实、sidecar前后读回和测试时间。离屏/UI截图不能替代实际系统调用证据；程序化测试不能替代原生人工验收。

## 12. 未来实施授权申请矩阵（9 项；本轮均未授权）

以下逐项继承 REVIEW03 交付物 07。该矩阵是未来申请清单，不是批复；任何一项授权都不能替代其余项。各阶段仍按“受控实现 → 隔离验证 → Google 独立安全复审 → Grok Windows 原生验收 → 产品开放单独裁决”推进。

| # | 申请事项 | 所需权限 / schema | 精确文件或模块 | 合成测试允许副作用（未来另批） | Windows 原生验证 | 独立复审 | 正式产品开放条件 |
|---|---|---|---|---|---|---|---|
| 1 | 精确实施文件清单与 V2 模块边界 | 不自动授产品权限或写能力；零 V1/schema 默认修改 | 新增 `v2/app/domain/file_organization_permissions.py`、`file_organization_store.py`、`file_organization_windows.py`、`file_organization_plan.py`、`file_organization_executor.py`、`file_organization_bridge.py`；拟修改 `FilesPage.qml`、功能目录/服务装配文件须逐文件批准。冻结 V1 `src/`、V1 schema v12、正式测试、Pin、runner、安全插件及 `main.py` 默认正式开关零修改 | 只做当时施工令点名的隔离作用，未点名的写入/执行不允许 | 标准非管理员账户；验证真实装配与文件句柄合同 | Google 先核源码差异与授权边界 | 只有所有开关仍默认关闭，另行批准正式 UI 暴露 |
| 2 | 新能力和权限词汇 | `file.organize`、`filesystem.organize_source`、`filesystem.organize_dest`；默认关闭，不从 search 推导；不修改 V1 PermissionService | 只限经批模块及授权界面；来源与目标角色独立 | 仅测试明确授权的合成 source/dest 目录 | 验证授权、撤销、重启及真实拒绝路径 | Google 核验无权限提升 | 产品负责人接受跨卷“复制并保留来源”，总控另发权限开放令 |
| 3 | Sidecar schema 与生命周期 | `file_organize_v1.sqlite3`、schema v1；不改主库、私密库或 V1 schema；需批 migration/backup/profile-copy 规则 | 仅 `file_organization_store.py` 与逐文件批准的 sidecar 装配 | 合成 profile 的 DB/WAL/SHM 暂存、故障注入、重启；禁止触达真实 profile | 本地 NTFS 标准用户，验证 WAL checkpoint、崩溃与只读恢复 | Google 核 DDL/数据保全/事务边界 | schema 安全评审 PASS 且另有产品开放授权 |
| 4 | 隔离文件写入测试范围 | 不新增生产授权；仅施工令指定合成路径/双本地 NTFS 卷 | 测试夹具在仓库外临时目录；不得用真实用户目录 | 上限：100 项、每文件 512 MiB、跨卷总量 2 GiB；只有再次签发的施工令才能启用文件写入副作用 | 两个本地 NTFS 卷、标准非管理员、结果与快照核对 | Google 先审副作用和回滚/UNKNOWN约束 | 隔离测试 PASS 不代表生产开放 |
| 5 | 14 项安全合同的实现验收 | 严格沿用第2、3项批准；不自动扩权 | 获准模块及后续逐文件批准范围 | 权限隔离、撤权并发、128位身份、重解析点、同卷移动、跨卷哈希源保留、冲突/上限、双确认、取消、11类崩溃窗口及 0 自动重试 | 真 Junction、同/跨卷、句柄占用/拒绝、重启恢复 | Google 独立源码安全审查，0 越权/路径回退/V1变化 | 全部合同与原生验收通过后仍须产品负责人确认 |
| 6 | Windows 原生支持矩阵 | 无提权；未获准系统/文件系统默认拒绝 | 运行环境与获准 V2 模块 | 仅合成目录 | Windows 11 标准非管理员、本地 NTFS 同卷及双 NTFS 卷、Junction；symlink 仅在合法环境可用时；键鼠确认/取消/关窗；占用/拒绝/重启。Win10、ReFS、FAT/exFAT、网络盘、云占位符未逐项验证则 fail-closed/ENV-BLOCKED | Google 审核采集的 NTSTATUS/Win32/身份事实 | 只对验证并明确支持的组合申请开放 |
| 7 | 独立安全复审 | 复审不授写权限 | 最终实现候选与证据 | 无新增副作用 | 不替代 Grok 实机验收 | Google Antigravity 先做源码、红蓝安全、Pin 规范化复核 | Google PASS 只是必要条件之一 |
| 8 | 正式产品执行能力开放 | 需要独立正式产品权限与 UI 开放裁决 | 正式 UI/service enablement 单独列明 | 不由设计或隔离施工自动继承 | Grok Windows 11 原生人工验收 PASS | Google PASS + Grok PASS + 产品负责人书面确认“跨卷复制保留来源”语义与风险告知 | 三项同时满足后仍需总控单独书面开放令 |
| 9 | 总控必须分别签发的专项书面批准 | 分签：(a) 权限词汇/能力；(b) sidecar schema v1；(c) 隔离合成写测试范围与副作用；(d) 正式 UI/执行能力开放 | 每份批准逐文件/权限边界编号；(d) 不得并入施工令默认为获批 | (c) 明列路径、数量/字节上限与清理责任；未批前 0 写副作用 | (c) 与 (d) 使用不同门禁和证据 | 每个批准范围先由 Google 按对应阶段复审 | (d) 单独批准且满足第8项全部先决条件 |

任何方案变化（V1、schema、权限、测试身份、执行文件、Windows 支持矩阵）都需按影响重新申请。V2.1 与本矩阵均不构成授权。

## 13. 原始合同与技术依据

原始产品合同来源：

- FUNCTION-CLOSURE03 原始施工令：FC03-A、FC03-B、FC03-C，尤其第 III 节 14 项执行安全合同、第 IV 节 8 项实现级设计补强及门禁。
- FUNCTION-CLOSURE02 Google REVIEW02：`DELIVERABLE_04_FC02C_READONLY_ORG_PLAN_14CONTRACTS.md`、`DELIVERABLE_05_EXECUTION_DESIGN_14_SECURITY_CONTRACTS.md`、`DELIVERABLE_06_EXECUTION_GATING_AND_AUTH_CHECKLIST.md`。
- Google FUNCTION-CLOSURE-REVIEW03：本次核验的 14 项安全合同、8 项补强矩阵及执行授权清单；原归档保留在 `D:\codex\handoff\final-batch05-function-closure-review03\`。
- 历史设计原件：`v2/verification/function-closure02/FILE_ORGANIZATION_EXECUTION_DESIGN.md`；本 V2.1 不覆盖历史 V2 或更早原件。

Windows API 与 SQLite 技术依据（查阅日期 2026-12-09；只支持设计事实核对，不证明本产品实机兼容）：

1. Microsoft `SetFileInformationByHandle`：https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-setfileinformationbyhandle
2. Microsoft `FILE_RENAME_INFO`：https://learn.microsoft.com/en-us/windows/win32/api/winbase/ns-winbase-file_rename_info
3. Microsoft WDK `FILE_RENAME_INFORMATION`：https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/ntifs/ns-ntifs-_file_rename_information
4. Microsoft WDK `NtSetInformationFile`：https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/ntifs/nf-ntifs-ntsetinformationfile
5. Microsoft WDK `FILE_INFORMATION_CLASS`：https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wdm/ne-wdm-_file_information_class
6. Microsoft file access rights：https://learn.microsoft.com/en-us/windows/win32/fileio/file-access-rights-constants
7. Microsoft `RtlNtStatusToDosError`：https://learn.microsoft.com/en-us/windows/win32/api/winternl/nf-winternl-rtlntstatustodoserror
8. SQLite Write-Ahead Logging：https://sqlite.org/wal.html
9. SQLite PRAGMA reference：https://sqlite.org/pragma.html
10. SQLite WAL checkpoint API：https://sqlite.org/c3ref/wal_checkpoint_v2.html

技术解释边界：Microsoft Win32 与 WDK `FILE_RENAME_INFO` 文档均描述了相对 FileName 可由 `RootDirectory` 句柄锚定；该文档事实优先于 REVIEW03 报告中的普遍化表述。Google 报告及 V1 注释中记录的本仓 wrapper 错误仍作为产品特定观察保留，但本轮未进行原生复现。NtSet class 10/65、实际文件系统行为、结构布局、访问检查、NTSTATUS 与各支持版本须在未来获准的 Windows 原生门禁验证。

V2.1 只作为设计勘误候选：它不提升 FUNC-15 成熟度，不关闭任何安全合同，不授权代码施工、schema 执行、隔离写入、正式测试或产品开放。
