# FUNC-15 文件整理执行层实施级安全设计 V2

**状态：设计候选，待 Google 独立复审及总控裁决。**  
**本文件不实现文件操作执行器，不新增产品权限，不修改数据库 schema，不开放写入能力。**  
**继承：V0.16 主题、当前只读规划卡片、FILE-CORE03 LOCKED、FUNC-15 PARTIAL。**

## 0. 决策摘要

本设计采用以下保守首版边界：

1. `file.organize` 是独立能力；来源和目标分别授权。搜索授权、目录定位授权、应用登记、审批或其他功能授权均不能推导文件写权。
2. 首版只包含两种单项操作：**同卷跨父目录移动**；**跨卷复制并保留来源**。不实现跨卷“复制后删除来源”，也不提供独立删除、覆盖、任意改名或批量重命名。
3. 同一父目录中的移动一律拒绝，不能借整理入口实现 `FILE-CORE03` 已锁定的原地改名。源根与目标根可以是同一已授权目录，但每个项目仍须移动到不同的父目录；来源根与目标根若仅部分重叠则拒绝。
4. 文件系统动作由未来的 V2 句柄层完成。不能把 `resolve()`、`exists()`、路径式 `stat()` 或“先检查再用完整路径打开”当作授权或 TOCTOU 保护。现有 V1 只读安全原语可以供只读核验复用；其私有句柄对象不跨层传递，V1 `src/` 保持零修改。
5. 权限、计划、逐项执行事实和恢复账本建议保存在独立 V2 sidecar 数据库，与 V1 LocalStore、任务表及权限审计分离。所有新授权默认关闭；旧搜索授权不迁移为整理授权。
6. 文件系统与 SQLite 没有共同原子事务。任何系统调用与账本不能一致确认时都进入 `unknown / needs_manual`；不自动重试、不自动回滚、不自动继续。
7. 实施准入、隔离验证、独立复审、Windows 原生验收及正式开放是不同门禁。当前只请求设计审查，不请求任何后续施工或开放授权。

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

- `filesystem.organize_source`：仅准许对其绑定目录做列举与读取执行所需元数据/文件数据；不能写入或删除。
- `filesystem.organize_dest`：仅准许在其绑定目标目录范围内创建分类子目录和目标副本/移动落位；不能读取目标文件正文、覆盖、删除或改名既有对象。

每次执行还要求 `file.organize` 技能处于显式启用状态，并同时具备当前项目所需的来源授权、目标授权及最终一次性确认。上述授权均由 V2 sidecar 保存；不写入或模拟 V1 `PermissionService` 权限。搜索、打开目录、重命名、工作流执行或其他授权都不能替代这三项条件。

授权按 `(profile_id, skill_id, permission_id, directory_id, directory_identity, recursive_scope)` 绑定，包含版本号与撤权时间。用户选择并确认来源/目标目录时，通过安全句柄核验身份后记录卷身份及 128 位文件 ID。权限范围不由路径前缀字符串推导。

### 2.2 路径关系和最小范围

- 来源目录和目标目录必须各自完成用户授权，即使它们是同一个物理目录也要分别授权 source/dest 角色。
- 两个根身份完全相同可用于“当前目录文件归入其下分类目录”，但目标父目录必须与源父目录身份不同。
- 两个根目录若存在严格祖先/后代关系，拒绝该计划，避免源枚举和目标写入互相嵌套以及递归范围混淆。
- 每个项目仅能使用已授权根句柄下的合法组件序列。目标组件由已批准确定性扩展名分类规则与原文件名生成；不得接受任意路径或分隔符。
- `recursive=False` 的来源只能包含直接子文件；递归授权必须逐组件枚举并验证句柄链。目标授权应绑定精确目标根，目标创建只能位于该根内。
- 任一根身份、递归范围、授权版本或技能状态变化即使文件路径字符串未变，也使所有相关计划失效。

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

句柄所有权按单次计划、单个当前项目明确登记；每次打开必须在 `try/finally` 中唯一释放。不得跨用户操作、视图会话或 120 秒批次边界持有。关闭失败时资源状态为 unknown，禁止再次盲关可能已被系统复用的句柄，当前项/计划转 `unknown`，阻止后续动作并保持应用安全退出保护。只有新的、独立句柄核验能证明相应资源状态后才允许解除限制。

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

只在用户最终确认后创建。按目标根句柄逐组件检查：已有目录必须是普通目录且身份确认；缺失末级分类目录时，仅使用目标父句柄相对的 `NtCreateFile(FILE_CREATE | FILE_DIRECTORY_FILE | FILE_OPEN_REPARSE_POINT, OBJ_DONT_REPARSE)` 创建一个新目录，不能使用 `OPEN_IF` 静默接纳并发对象。若并发出现同名项，重新相对打开并验证属性/身份后，按合同重新预览；不能确认即停。

每个目录创建都先记账为 `running/creating_directory`，返回句柄后记录新身份并标记 `directory_created`。后续文件项失败时，保留已创建目录并准确报告；不自动删除空目录，因为这会变成未经独立批准的补偿删除。

### 4.4 同卷移动

仅当源与目标卷身份一致、源文件句柄拥有经确认的 DELETE 访问、目标父目录句柄有效且父身份不同、目标不存在时执行。源句柄短持并阻止他人写/删共享；目标父句柄保持不允许 delete sharing。

候选操作：对已经核验的源文件句柄调用 `SetFileInformationByHandle(FileRenameInfoEx)`（或经批准的经典 `FileRenameInformation`），结构中的 `RootDirectory` 指向已核验目标父目录句柄，文件名仅是合法目标叶组件，`ReplaceIfExists=FALSE`。不得对完整目标路径调用 `MoveFileEx` 或执行 path-based rename。API 结构、版本兼容和所需访问位必须在施工前独立审查。

调用成功后，经仍持有的源句柄复核源 ID 未变，并从目标父句柄相对打开目标叶项核对目标身份相同、父身份相同。若旧源名仍存在、目标身份不匹配、API 返回与事实不一致或 CloseHandle 未确认，计划转 `unknown`/人工核验；不再发起第二次 rename。

### 4.5 跨卷复制并保留来源

仅当卷身份不同时使用此路径。源读句柄仅申请 `FILE_READ_DATA` 与属性权限，不授写/删；打开时不允许 `FILE_SHARE_WRITE`/`FILE_SHARE_DELETE`，共享冲突直接失败。目标临时名采用不可预测 ID 的单组件，例如 `.zd-org-<plan-id>-<item-id>.tmp`；通过目标父句柄相对 `NtCreateFile(FILE_CREATE | FILE_NON_DIRECTORY_FILE | FILE_OPEN_REPARSE_POINT, OBJ_DONT_REPARSE)` 独占新建，不可复用既有临时文件。

按固定 1 MiB 块读取/写入同一对已核验句柄，边读边计算 SHA-256 和字节数。每块之前检查取消、授权版本、总时限和磁盘错误。完成后 `FlushFileBuffers`，复核目标临时文件完整身份、大小和哈希；随后以无覆盖的句柄相对 rename 将临时文件发布为最终名，再用目标父句柄相对打开最终名核对对象身份和哈希。来源保持原位置且完整身份/大小/修改时间不变。

没有批准跨卷“复制后删除来源”。目标副本成功并核验且来源仍存在时，状态为 `succeeded_copy_source_retained`，用户文案明确“已复制到目标位置，原文件仍保留”。任何复制中断都不将计划报为已完成。仅在本进程仍持有其创建的临时文件句柄、身份完全相同且未发布的情况下，才可按具体批准的安全清理合同处理临时文件；否则保留并标 `unknown`，不能靠路径删除。

### 4.6 其他异常

空间不足、共享冲突、权限拒绝、目录/文件消失、身份变化、卷变化、关闭失败、写入失败、Flush 失败或 API 未知状态均不得自动重试。能够从独立句柄事实明确确认“没有产生副作用”时记录 `failed/no_effect_confirmed`；无法确认时记 `unknown`。已建立的其他条目和目录不会自动回滚。

## 5. 计划、双重确认及执行状态机（安全合同 #9–#12、#14）

### 5.1 计划摘要

只读规划仍是会话内数据。执行准备阶段生成 canonical UTF-8 JSON（稳定字段顺序、明确版本）并计算 SHA-256，绑定 profile、source/destination directory IDs、完整根/父/文件身份、相对组件、操作模式、目标名称、字节数、冲突状态、权限修订号、技能修订号和规则版本。任何字段变化、重新搜索、授权变化、身份漂移或超过 300 秒 TTL 均作废全计划。

哈希不是授权本身，也不能阻止具有数据库完全写权限的恶意主体；它用于把用户第二次确认绑定到精确计划版本。

### 5.2 确认流程

1. **只读预览**：显示源与目标路径（在用户授权范围内）、操作类型、数量、冲突、跳过项、将创建的目录、跨卷复制将保留来源、部分完成/UNKNOWN 风险及 5 分钟有效期。无执行按钮或票据。
2. **第一次确认**：用户主动选择“继续核对此规划”。生成不可执行的 reviewed 版本；重新读取双权限与文件/目录身份，更新摘要。任何风险变化使版本失效。
3. **最终执行确认**：另一个明确确认表面展示当前摘要及逐项动作，用户主动确认后，执行器原子消费一次性票据并原子领取计划。取消/关闭不执行；审计实际发生的确认/取消，不伪造执行。
4. **单项运行**：对每项执行 §2.3 线性化核验和 §3/§4 句柄核验。计划一旦领取不能再次领取；双击或并发调用仅一个 `UPDATE ... WHERE state='ready' AND claimed_at IS NULL` 可成功。

用户取消仅阻止后续未开始项并请求中断当前可协作操作；不撤销已经成功的移动/复制，不承诺回滚。取消确认结果不明则 UNKNOWN。

### 5.3 状态迁移表

| 对象 | 当前状态 | 事件及必要前提 | 下一状态 | 持久事实/用户表达 |
|---|---|---|---|---|
| 计划 | `planned` | 用户第一次确认且摘要仍匹配 | `reviewed` | 已审核本版规划；尚未操作文件 |
| 计划 | `reviewed` | 双权限/身份/冲突重新核验通过并签发短票据 | `ready` | 等待最后确认；票据绑定摘要及过期时间 |
| 计划 | `ready` | 一次性票据原子消费成功 | `running` | 当前规划已开始逐项处理 |
| 计划 | `planned/reviewed/ready` | 用户取消/关窗且无副作用 | `cancelled` | 规划已取消；文件未改变 |
| 计划 | `running` | 请求取消 | `cancel_requested` | 正在停止后续项目；不表示回滚 |
| 计划 | `running/cancel_requested` | 全部项成功且事实可确认 | `succeeded` | 逐项报告真实结果 |
| 计划 | `running/cancel_requested` | 至少一项成功，且至少一项失败/未执行 | `partial` | 已完成/未完成项目分别列出 |
| 计划 | 任意活动态 | 某项结果或资源状态无法确认 | `unknown` | 结果未确认；停止后续项目，不自动重试 |
| 计划 | 任意终态 | 人工只读核验补录事实 | `needs_manual` 或经有审计的终态 | 不执行补偿动作；记录证据来源 |
| 项目 | `planned` | 授权和身份核验进入线性化点 | `running` | 记录 `operation_started` 与权限版本 |
| 项目 | `running` | 无覆盖移动/复制及独立事实复核通过 | `succeeded_move` / `succeeded_copy_source_retained` | 记录源/目标身份及哈希（跨卷） |
| 项目 | `running` | 证明确无副作用的明确错误 | `failed_no_effect` | 错误类别与持久事实；不重试 |
| 项目 | `running` | 调用后/Flush/Close/读取回核事实不确定 | `unknown` | 原因保留；整批停止 |
| 项目 | `planned` | 整批停止或取消时尚未开始 | `not_attempted` | 无副作用，不表示失败 |
| 项目 | `planned` | 用户选择排除/目标冲突 | `skipped_conflict` / `skipped_by_user` | 不进入执行 |

禁止迁移：`unknown -> running`、`succeeded -> running`、`cancelled -> running`、`needs_manual -> running`。重试必须成为新计划、新授权核验和新用户确认；UNKNOWN 本身不得自动重试。

## 6. V2 sidecar 数据模型及 SQLite DDL 草案（安全合同 #13）

### 6.1 存储决策

建议未来新增 profile-local `file_organize_v1.sqlite3` sidecar，不改现有 V1/V2 schema，不写 V1 的 `tasks`、`file_operation_plans` 或 `permission_audit`。授权和执行账本必须在同一个 sidecar，以便权限撤销版本、票据领取和逐项状态拥有可串行的本地事实。若未来产品要求把数据纳入统一备份/迁移，必须另行审查 sidecar 生命周期和备份合同；不允许静默将授权复制到新 profile。

数据库应 `foreign_keys=ON`、`synchronous=FULL`、事务模式选择经 Windows 原生崩溃测试验证的配置。sidecar 创建、schema migration 和 profile 发布需采用暂存文件、完整性检查与原子发布；失败不得使部分权限可用。已有旧 profile 的新 sidecar 默认创建“无技能启用、无授权”状态，用户必须重新授权。

### 6.2 DDL 候选（仅设计，不执行）

```sql
PRAGMA foreign_keys = ON;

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
    recursive_scope INTEGER NOT NULL CHECK (recursive_scope IN (0, 1)),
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
        'partial','failed','cancelled','unknown','needs_manual'
    )),
    schema_version INTEGER NOT NULL CHECK (schema_version = 1),
    plan_digest_sha256 TEXT NOT NULL CHECK (length(plan_digest_sha256) = 64),
    source_directory_id TEXT NOT NULL REFERENCES organize_directories(directory_id),
    destination_directory_id TEXT NOT NULL REFERENCES organize_directories(directory_id),
    source_grant_revision INTEGER NOT NULL,
    destination_grant_revision INTEGER NOT NULL,
    skill_revision INTEGER NOT NULL,
    rule_version TEXT NOT NULL,
    created_at_utc TEXT NOT NULL,
    expires_at_utc TEXT NOT NULL,
    first_confirmed_at_utc TEXT,
    final_confirmed_at_utc TEXT,
    ticket_hash_sha256 TEXT UNIQUE,
    claimed_at_utc TEXT,
    cancel_requested_at_utc TEXT,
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
    phase TEXT NOT NULL,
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
    side_effect_code TEXT NOT NULL DEFAULT 'none',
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
```

### 6.3 字段及隐私合同

- `canonical_path` 仅用于用户定位和重新建立句柄链；身份授权必须由卷+完整文件 ID+句柄核验决定。
- `*_file_id_hex` 必须完整 128 位；SQL 长度约束只保证格式，不证明身份真实性。
- 相对组件 JSON 必须逐组件验证、拒绝 `..`/分隔符；不能作为单次系统调用路径。
- `source_sha256`/`destination_sha256` 仅跨卷复制在读取/写入后形成；只读计划不读取正文。
- 审计 details 禁止正文、敏感完整路径、令牌明文和任意堆栈；存稳定错误类别、相对对象显示名和安全身份摘要。完整内部诊断进受限日志，按隐私保留策略清除。
- 计划外键级联删除不允许：历史账本及审计需可保留。用户删除 profile 资料时应使用独立的用户明示数据清除流程，不把文件整理操作伪装成清除。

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
| `CloseHandle` 失败/句柄状态未知 | `running/unknown` | 对象操作状态或资源释放状态不明 | 不重复关闭，不自动继续/重试；保持 `needs_manual` 与安全关闭约束 |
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

| # | 原合同 | 设计机制/预计位置 | 正向与反例验证 | 当前实现/门禁 |
|---|---|---|---|---|
| 1 | 来源目标独立授权、独立 `file.organize`，不能由 search 推导写权 | §2 的 V2 sidecar 双 grant；permissions/store 模块 | 仅 source、仅 dest、仅 search、技能禁用、目录嵌套均 0 写入拒绝 | 设计已回应；权限词汇、DDL 均未施工，待独审/总控 |
| 2 | 每项开始前核验技能、双授权、对象；撤权停后续 | §2.3 原子线性化点、撤权版本、取消通知 | 项目间 source/dest/skill 撤权；当前项和后续项状态分别核验 | 未实现；需并发撤权故障注入 |
| 3 | 绑定源根、源父、源文件、目标根/父稳定身份 | §3 完整卷身份+128 位 ID；DDL identity columns | 同名替换、祖先替换、父变更、ID 不支持/复用注入均拒绝或 UNKNOWN | 只读原语存在；执行绑定未实现 |
| 4 | 所有路径组件拒绝 symlink/Junction/reparse/cloud | §3.2–3.3 句柄相对打开和属性检查 | root/中间/叶/目标分类目录 NTFS Junction；云/未知 tag | 只读 Junction 历史证据不能替代写端实机；待实现/原生 |
| 5 | 全链路句柄边界和 TOCTOU | §3/4 的 parent-relative handle operations、无路径写回 | 检查后替换、操作前/中替换、共享冲突、句柄释放失败 | 写侧未实现；独立安全审查必须先行 |
| 6 | 同卷、跨卷、目录创建、删除语义明确 | §0/4：同卷跨父移动、跨卷复制保留来源、受控 mkdir、无删除 | 同卷 ID 不变；跨卷哈希、源保留；mkdir 中断/冲突 | 设计级已答；原生操作合同待复审 |
| 7 | 禁止覆盖、冲突清楚处理 | §4.1–4.2、真实大小写标志、无覆盖最终调用 | 同名/大小写/批内冲突、目标占用/锁定/低空间/超限 | 只读规划有基础分类；执行未实现 |
| 8 | 区分 move/copy/copy-delete，不夹带批量删除 | §0、4.4–4.5 仅两操作枚举 | 检查 UI/DDL/调用链无 delete 枚举、source retain | 设计选择跨卷 copy-only；无执行代码 |
| 9 | 短 TTL，执行前完整重新核验 | §5.1 SHA256 canonical digest、300 秒、逐项身份检查 | 过期、改规则、撤权、对象漂移均拒绝 | 当前只读规划有 5 分钟；执行侧未实现 |
| 10 | 双重确认、取消默认安全、一次性防重放 | §5.2 两确认、ticket hash、原子领取 | 并发双击只有一领取；取消/关窗 0 文件动作；票据复用拒绝 | 未实现；后续正式测试准入另批 |
| 11 | 逐项及计划准确状态，持久事实回读 | §5.3 state machine、§6 ledger、§7 readback | mkdir后移动失败、部分完成、终态DB失败回读 | 未实现；非事务边界已明确 |
| 12 | 协作取消不称回滚、临时文件安全 | §4.5 1MiB chunk cancellation、独占 temp、保守清理 | copy块边取消、清理失败、用户关窗、权限撤销 | 未实现；不自动删除未知temp |
| 13 | 计划账本、审计与只读恢复/schema | §6 DDL、§7恢复扫描、sidecar schema v1 | 每个写入阶段前后崩溃，0 自动文件动作；旧/坏 DB | 设计已回应；schema迁移未获授权/未实现 |
| 14 | UNKNOWN/句柄关闭未知即停、禁止自动重试 | §3.4、§5.3、§7 | close故障、操作结果不明、连续调用、重启 | 继承既有 fail-closed 原语思想；本执行层未实现 |

## 10. Google 原始 8 项实现级补强响应矩阵

| # | 原始补强 | 本版响应位置 | 尚待审查/实机事项 |
|---|---|---|---|
| 1 | 权限名、持久化、撤权互斥、FILE-CORE03 防绕过 | §2、§6、§8 | sidecar 和能力模型是否可批准；锁粒度及并发行为 |
| 2 | 原生同卷/跨卷/创建/操作后核验/句柄锁存 | §3、§4 | `NtCreateFile`、`SetFileInformationByHandle` 结构、Flags、访问掩码、NTSTATUS |
| 3 | 跨卷删源边界裁决 | §0、§4.5 | 首版不删源；产品负责人是否接受“复制保留来源”作为跨卷能力 |
| 4 | 上限、空间、占用、大小写及云占位符 | §3.3、§4.1–4.2 | 配额数值需基准测试；Windows 属性/API 实测 |
| 5 | TTL、计划digest、一次性票据、确认/取消 | §5.1–5.2、§6 DDL | 防双击并发测试、关窗/票据日志契约 |
| 6 | 精确DDL、schema演进、running恢复分类 | §6–7 | sidecar lifecycle、原子替换、crash一致性实测 |
| 7 | 文件清单、冻结V1边界、测试/Pin/UI入口 | §8、§12 | 未来实现令须冻结具体差异与批准节点 |
| 8 | 14项隔离+Windows+门禁验证 | §9、§11 | 当前没有任何真实写操作测试；未来需单独施工批准 |

## 11. 未来验证矩阵及开放门禁

| 阶段/合同 | 隔离合成验证 | Windows 原生/独立检查 | 必须通过条件 |
|---|---|---|---|
| 设计审查 | 静态追溯 14/14 与 8/8；DDL 与状态图审查 | Antigravity审句柄协议及平台支持范围 | 不残留 DESIGN FAIL；条件/未验证项可接受 |
| 权限 | 双目录组合、未授权、过期、技能关闭、撤权 | 标准用户真实授权界面和撤权时序 | 不从搜索授权提升；所有拒绝 0 副作用 |
| 身份/路径 | NTFS隔离root、中间组件/叶替换、128位ID | NTFS Junction真实并发替换；按批准时启用symlink | 实际访问对象身份等于授权对象；未知拒绝 |
| 同卷移动 | 无覆盖跨父 rename、同父拒绝、占用/冲突/权限 | 标准Windows账户，多次真实NTFS操作 | 目标ID等于源ID；唯一父句柄；源名/目标事实正确 |
| 跨卷复制 | 分块/hash/空间/取消/Flush/发布故障 | 两个独立本地NTFS卷；源保留、目标摘要一致 | source未删除；无覆盖；副作用每阶段可回读 |
| 目录创建 | 缺失、并发同名、reparse竞态、部分创建 | 实际句柄相对mkdir与替换 | 只能在目标根内；冲突fail-close；失败不假报无副作用 |
| 冲突/上限 | 大小写敏感/不敏感、批内重复、大小上限 | NTFS实际目录设置、磁盘空间、文件占用 | 无覆盖；超限先拒绝；无自动分批 |
| 计划和确认 | TTL、digest变化、双确认、并发票据、取消 | UI实际两确认/键鼠/关窗 | 每票据一次；取消不承诺回滚；动作对象与确认一致 |
| 撤权并发 | 每个动作前后撤source/dest/skill | 原生双线程/独立进程同步点 | 未开始后续项100% `not_attempted`；当前动作如实 |
| UNKNOWN/关闭 | syscall/ledger/close注入，结果不明 | 进程中断、重启、句柄释放异常 | 立即停后续；零自动重试；人工核验只读 |
| 数据/审计 | sidecar损坏/旧版/未来版、事务失败、源profile不变 | NTFS原子替换/ACL标准用户 | 原profile不变；部分schema不可用；无伪造事件 |
| 安全数据 | 正文读取控制、敏感路径日志检查 | 核对实际系统调用及文件哈希 | 规划0正文读；跨卷只读源、写目标；无敏感日志泄露 |

运行证据必须记录精确候选 SHA、数据库/profile身份、卷与文件系统、操作请求、系统调用/身份事实、sidecar前后读回和测试时间。离屏/UI截图不能替代实际系统调用证据；程序化测试不能替代原生人工验收。

## 12. 未来实施范围申请（非本轮授权）

仅当本设计通过独立复审后，另行申请：

1. 精确批准 V2 新增/修改文件（初始候选见 §8），逐文件差异和可回滚提交。
2. 批准 `file.organize`、`filesystem.organize_source`、`filesystem.organize_dest` 的产品权限词汇及 UI 授权流程。
3. 批准 sidecar 数据生命周期、schema v1 和迁移/备份/删除门禁。
4. 批准受限 Windows 11 NTFS 合成写验证目录、文件数量/字节上限和故障注入范围。
5. 正式测试/Pin/批准节点治理另行提交，不修改或运行未批准的正式测试、EE01、static_only。
6. 明确不解锁 `FILE-CORE03`、不修改冻结 V1；若后来发现现有接口不足，先暂停并申请精确例外。
7. 实施候选完成后须先 Antigravity 安全复审，再 Grok Bot 原生 Windows 验收；正式产品开放仍需单独裁决。

当前只有本设计和只读规划边界；本文件不是以上任何许可。

## 13. 原始合同来源

- FUNCTION-CLOSURE03 原始施工令：FC03-A、FC03-B、FC03-C，尤其是第 III 节 14 项执行安全合同、第 IV 节 8 项实现级设计补强及其门禁。
- FUNCTION-CLOSURE02 Google REVIEW02：`DELIVERABLE_04_FC02C_READONLY_ORG_PLAN_14CONTRACTS.md`、`DELIVERABLE_05_EXECUTION_DESIGN_14_SECURITY_CONTRACTS.md`、`DELIVERABLE_06_EXECUTION_GATING_AND_AUTH_CHECKLIST.md`。
- 历史设计原件：`v2/verification/function-closure02/FILE_ORGANIZATION_EXECUTION_DESIGN.md`（保留，不覆盖）。

上述材料定义原始产品合同；本 V2 是补充设计候选，不提升任何业务成熟度、FUNC-15 状态或安全权限。
