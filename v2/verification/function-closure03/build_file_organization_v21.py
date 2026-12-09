from __future__ import annotations

import difflib
import hashlib
from pathlib import Path


HERE = Path(__file__).resolve().parent
SOURCE = HERE / "FILE_ORGANIZATION_EXECUTION_DESIGN_V2.md"
DESIGN = HERE / "FILE_ORGANIZATION_EXECUTION_DESIGN_V2_1.md"
MATRIX = HERE / "V21_RESPONSE_MATRIX.md"
PATCH = HERE / "DESIGN_DIFF_V2_TO_V2_1.patch"
SUMS = HERE / "V21_SHA256SUMS.txt"


def replace_block(text: str, start: str, end: str, replacement: str) -> str:
    a = text.index(start)
    b = text.index(end, a)
    return text[:a] + replacement.rstrip() + "\n\n" + text[b:]


def replace_once(text: str, old: str, new: str) -> str:
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"expected one occurrence, found {count}: {old[:90]!r}")
    return text.replace(old, new, 1)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


source = SOURCE.read_text(encoding="utf-8")
doc = source
doc = replace_once(doc, "# FUNC-15 文件整理执行层实施级安全设计 V2", "# FUNC-15 文件整理执行层实施级安全设计 V2.1")
doc = replace_once(
    doc,
    "**状态：设计候选，待 Google 独立复审及总控裁决。**  ",
    "**状态：V2.1 设计勘误候选；四组响应已合并，待 Google 窄范围独立复审及总控裁决。**  ",
)
doc = replace_once(
    doc,
    "**本文件不实现文件操作执行器，不新增产品权限，不修改数据库 schema，不开放写入能力。**  ",
    "**本文件只修订设计与 DDL 草案；不实现执行器、不新增产品权限、不执行 DDL、不修改产品 schema、不开放写入能力。**  ",
)
doc = replace_once(
    doc,
    "**继承：V0.16 主题、当前只读规划卡片、FILE-CORE03 LOCKED、FUNC-15 PARTIAL。**",
    "**继承：V0.16 主题、当前只读规划卡片、FILE-CORE03 LOCKED、FUNC-15 PARTIAL。产品源码及 Product App Tree 必须保持不变。**\n\n**基线：V2 源文件 SHA-256 `51be3751a8908c2b0e86be24596d8af9a633da72e5d746f38486b5961d5ed41a`；Google REVIEW03 归档 14/14 校验通过，SHA256SUMS.txt SHA-256 `ebe732821436440a5be97d7e0979589ecfb5f12b88c5e119b50fab5feba0dc54`。本 V2.1 为设计候选，不代表源码实施正确、实机测试通过或获得施工授权。**",
)

doc = replace_once(
    doc,
    "7. 实施准入、隔离验证、独立复审、Windows 原生验收及正式开放是不同门禁。当前只请求设计审查，不请求任何后续施工或开放授权。",
    "7. 实施准入、隔离验证、独立复审、Windows 原生验收及正式开放是不同门禁。V2.1 只提交设计勘误和后续授权申请，不请求或取得执行层施工、数据库迁移、合成写测试或产品开放授权。",
)

doc = replace_block(
    doc,
    "### 2.1 精确能力建议",
    "### 2.2 路径关系和最小范围",
    r"""### 2.1 精确能力建议

新增独立技能标识：`file.organize`。新增两种独立目录权限标识：

- `filesystem.organize_source`：仅准许对绑定来源目录做授权范围内的列举，以及经独立授权的文件操作所需读取；不能由搜索授权推导写权。
- `filesystem.organize_dest`：仅准许在绑定目标目录范围内按获批合同创建分类子目录和目标落位；不能推导读取目标正文、覆盖、删除或改名既有对象的能力。

每次未来执行还要求技能显式启用、来源 grant、目标 grant 及一次性用户确认同时有效。权限写入 V2 sidecar，不模拟或修改 V1 `PermissionService`。搜索、打开目录、应用登记、工作流执行或其他授权均不能替代整理权限。

授权对象按 grant 记录：`(profile_id, skill_id, permission_id, directory_id, directory_identity, recursive_scope, revision)`。`recursive_scope` 是某一条授权的属性，不是物理目录属性；同一物理目录分别作为 source 与 dest 授权时，各自可有不同的递归范围。用户选择并确认目录时，通过安全句柄核验完整卷身份及 128 位文件 ID。路径前缀不构成授权证明。

每个计划绑定具体的 `source_grant_id`、`destination_grant_id`、两者的权限角色、目录身份、revision 与 `recursive_scope` 快照。授权快照属于计划摘要的规范字段，计划创建后不可在旧计划上静默刷新。任何 grant 撤销、禁用、范围收窄、身份/目录绑定改变或 revision 变化，均使未开始计划失效；正在运行的计划请求协作停止后续项目，不能把已经越过线性化点的当前项伪称为未执行。""",
)

doc = replace_block(
    doc,
    "### 2.2 路径关系和最小范围",
    "### 2.3 撤权线性化及正在进行的单项",
    r"""### 2.2 路径关系和最小范围

- 来源目录和目标目录必须各自完成用户授权，即使它们是同一个物理目录也要分别授予 source/dest 角色。
- 两个根身份完全相同可用于“当前目录文件归入其下分类目录”，但每个项目的目标父目录必须与源父目录身份不同。
- 两个根目录存在严格祖先/后代关系时拒绝该计划，避免枚举与写入互相嵌套。
- 每个项目只能使用已授权根句柄下的合法组件序列；目标组件由已批准的确定性扩展名规则与原文件名生成，不接受任意路径或分隔符。
- source 的 `recursive_scope=0` 只允许直接子文件；`recursive_scope=1` 才允许按已验证组件链递归。dest 的递归范围独立记录，仅可用于目标根下允许的子目录规划/创建范围。
- 计划摘要绑定两个 grant ID、permission role、目录 ID/身份、grant revision、两个 scope snapshot、技能 revision 与规则版本。预览后的任一相关变化使旧计划/票据失效，必须生成新计划并重新确认，不得用刷新基线使旧预览恢复有效。""",
)

doc = replace_block(
    doc,
    "### 3.4 短句柄生命周期",
    "## 4. 文件操作协议（安全合同 #6、#7、#8）",
    r"""### 3.4 短句柄生命周期

句柄所有权按单次计划、单个当前项目明确登记；每个成功取得的句柄只有一个所有者，并在唯一的生命周期路径中尝试释放。句柄不得跨用户操作、视图会话或 120 秒批次边界持有。

若 `CloseHandle` 返回失败，句柄数值可能已无效或已被系统复用；本进程不得重复关闭该数值，也不得通过新建其他句柄、重新初始化对象或重建执行器解除该事实。执行层设置进程级、不可由业务代码清除的安全锁存：阻断本进程后续 file.organize 写操作及依赖受影响资源状态的操作，不扩大为与该资源无关的全应用禁用。当前项/计划标为 `unknown` / `needs_manual`，记录关闭失败、失败前已经确认的副作用和资源状态不确定性。

写账本本身失败或提交结果不明时，锁存仍须保持；不得假定 `needs_manual` 已持久化。保留原始错误和诊断身份，停止后续文件动作。该锁存只能随进程终止而消失；同进程内无“重新验证后解锁”路径。重启是必要条件但不是恢复许可：新进程只做 sidecar 完整性与身份检查、授权状态复核及只读文件事实核对，不自动清理、回滚、重试或续跑；仍有疑问时维持 UNKNOWN 并要求人工处置及新的授权/确认。

未来 V2 不得捕获并吞掉 V1 `FileHandleReleaseError`，不得清除 V1 既有锁存或借 V2 锁存绕过其保护。V1 锁存与 V2 file.organize 进程锁存分别尊重各自所有权；本设计不修改冻结 V1，也不声称 V2 能解除 V1 锁存。""",
)

doc = replace_block(
    doc,
    "### 4.3 目标分类目录创建",
    "## 5. 计划、双重确认及执行状态机（安全合同 #9–#12、#14）",
    r"""### 4.3 目标分类目录创建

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

无副作用 `failed_no_effect` 仅在独立对象事实证明没有持久副作用、临时对象已安全确认清理且资源关闭状态已确认时成立；否则为 `partial` 或 `unknown`。所有异常均禁止自动重试。""",
)

doc = replace_block(
    doc,
    "### 5.1 计划摘要",
    "### 5.2 确认流程",
    r"""### 5.1 计划摘要

只读规划仍是会话内数据。执行准备阶段生成 canonical UTF-8 JSON（稳定字段顺序、明确版本）并计算 SHA-256。摘要绑定 profile、来源/目标 directory ID 与完整根/父/文件身份、具体 `source_grant_id`/`destination_grant_id`、permission role、各 grant revision 与 `recursive_scope` 快照、技能 revision、相对组件、操作模式、目标名称、字节数、冲突状态及规则版本。

授权快照在计划版本中不可变。任一字段变化、重新搜索、来源/目标 grant 撤权或变更、scope 收窄、身份漂移或超过 300 秒 TTL，均使该计划和相关票据失效。权限/作用域变化时旧计划转 `invalidated`，用户必须基于当前有效授权重新生成计划；不能用刷新授权快照的方式复活旧 digest 或旧预览 token。

哈希不是授权本身，也不能阻止具有 sidecar 完全写权限的恶意主体；它用于把用户确认绑定到精确计划、授权身份与版本。""",
)

doc = replace_block(
    doc,
    "### 5.2 确认流程",
    "### 5.3 状态迁移表",
    r"""### 5.2 确认流程

1. **只读预览**：显示来源/目标范围、操作类型、数量、冲突、跳过项、拟建目录、跨卷复制将保留来源、部分完成/UNKNOWN 风险和 5 分钟有效期；不生成执行票据。
2. **第一次确认**：用户主动选择“继续核对此规划”。短事务重新读取技能与两条 grant 的身份、角色、目录、revision、递归范围和对象身份。若与当前 plan snapshot 任一字段不同，原计划转 `invalidated` 并停止；不得就地刷新旧计划的 scope、digest 或 token。全部完全匹配时，仅把同一摘要对应版本转为 `reviewed`。
3. **最终执行确认**：第二个明确确认表面展示同一 plan digest 与逐项动作。确认前及票据领取线性化点再次比对不可变快照和最新 grant；任一变化均拒绝并失效。票据被原子消费后才可逐项进入 §2.3 线性化点。
4. **单项运行**：每项写入开始事实之前复核技能、source/dest grant、身份和摘要。撤权先后由短 `BEGIN IMMEDIATE` 事务决定；撤权后不再启动未开始项目。双击/并发仅一个领取成功。

取消只阻止后续未开始项，并协作请求中断当前可停止的复制；不撤销已成功移动/复制，不承诺回滚。取消后的结果不明则 UNKNOWN。""",
)

doc = replace_block(
    doc,
    "### 5.2 确认流程",
    "### 5.3 状态迁移表",
    r"""### 5.2 确认流程

1. **只读预览**：显示来源/目标范围、操作类型、数量、冲突、跳过项、拟建目录、跨卷复制将保留来源、部分完成/UNKNOWN 风险和 5 分钟有效期；不生成执行票据。
2. **第一次确认**：用户主动选择“继续核对此规划”。短事务重新读取技能与两条 grant 的身份、角色、目录、revision、递归范围和对象身份。若与当前 plan snapshot 任一字段不同，原计划转 `invalidated` 并停止；不得就地刷新旧计划的 scope、digest 或 token。全部完全匹配时，仅把同一摘要对应版本转为 `reviewed`。
3. **最终执行确认**：第二个明确确认表面展示同一 plan digest 与逐项动作。确认前及票据领取线性化点再次比对不可变快照和最新 grant；任一变化均拒绝并失效。票据被原子消费后才可逐项进入 §2.3 线性化点。
4. **单项运行**：每项写入开始事实之前复核技能、source/dest grant、身份和摘要。撤权先后由短 `BEGIN IMMEDIATE` 事务决定；撤权后不再启动未开始项目。双击/并发仅一个领取成功。

取消只阻止后续未开始项，并协作请求中断当前可停止的复制；不撤销已成功移动/复制，不承诺回滚。取消后的结果不明则 UNKNOWN。""",
)

doc = replace_block(
    doc,
    "### 5.3 状态迁移表",
    "## 6. V2 sidecar 数据模型及 SQLite DDL 草案（安全合同 #13）",
    r"""### 5.3 状态迁移表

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

禁止迁移：`invalidated -> running`、`unknown -> running`、`succeeded -> running`、`cancelled -> running`、`needs_manual -> running`。重试必须基于新的计划、当前 grant 身份/版本、独立用户确认及新票据；UNKNOWN 本身不得自动重试。""",
)

ddl = r"""PRAGMA journal_mode = WAL;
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
"""

doc = replace_block(
    doc,
    "### 6.1 存储决策",
    "### 6.3 字段及隐私合同",
    """### 6.1 存储决策

建议未来新增 profile-local `file_organize_v1.sqlite3` sidecar，不改现有 V1/V2 schema，不写 V1 的 `tasks`、`file_operation_plans` 或 `permission_audit`。授权、计划快照、逐项副作用账本及审计必须在同一个 sidecar，以便授权撤销、票据领取和执行事实使用本地短事务串行化。侧车只在经验证的本机文件系统上工作；SQLite WAL 不支持依赖网络文件系统的跨主机共享内存协调。若需迁移/备份，必须执行本节的 WAL 一致性流程，不得只复制主数据库文件或静默复制有效授权。

固定候选 SQLite 配置：数据库初始化时执行 `PRAGMA journal_mode=WAL` 并检查返回值确为 `wal`；每条连接执行并回读 `PRAGMA synchronous=FULL`、`PRAGMA foreign_keys=ON`、`PRAGMA busy_timeout=5000`。未知/不支持/未生效配置均 fail-closed；不回退到 DELETE journal mode。WAL mode 会持久化，但连接级设置仍须逐连接核验。保持 SQLite 默认自动 checkpoint，除非后续性能审查另批。

只在所有读写连接已排空且没有活动事务时进行干净关闭/备份/迁移 checkpoint：调用 `sqlite3_wal_checkpoint_v2(..., SQLITE_CHECKPOINT_TRUNCATE, &pnLog, &pnCkpt)` 或等价的 `PRAGMA wal_checkpoint(TRUNCATE)`，核验 API 返回状态、busy/日志/完成帧报告及主库完整性。不得假定仅收到调用返回就一定完整；存在 reader/writer、busy、日志未完成或任何不一致时，保留数据库及其 WAL/SHM 相关文件并阻止复制/发布。不得手工删除 `-wal`/`-shm`。备份优先用 SQLite Online Backup API；若使用已关闭数据库文件复制，必须先确认完整 checkpoint 与全部连接关闭，并保全需要的同一数据库文件集。

SQL 事务只覆盖 sidecar 内的授权线性化、计划状态与账本写入；不跨文件系统 I/O 持 SQL 事务，也不声称 SQLite commit 与文件操作原子。WAL 在本机提供读写并发但仍只有一个 writer；`busy_timeout` 到期即报告受限失败，不自动重试未知写入。`synchronous=FULL` 加强数据库提交持久性，不证明文件系统侧动作与账本同时提交。

Sidecar 创建、schema migration 与 profile 发布仍需暂存、完整性/外键检查、profile identity 核验后才可发布；任一环节失败不得开放部分权限。新 profile 默认无技能启用、无有效授权。

### 6.2 DDL 候选（仅设计，不执行）

以下是修订后的 V2.1 候选结构，不执行、不迁移现有数据库，也不构成 schema 授权：

```sql
""" + ddl + "```\n\n`recursive_scope` 属于每条 `organize_grants`，不属于唯一物理目录对象。计划通过 grant ID、角色、目录 ID、revision 和作用域快照绑定授权；INSERT/immutability trigger 仅作数据库侧防护，服务仍必须在短事务中复核技能、grant、目录身份和状态。grant 或技能修订触发未开始计划 `invalidated`，正在运行的计划转 `cancel_requested`；服务事务还必须写入对应审计并发出协作取消信号，在下一线性化点拒绝后续项目。""",
)

doc = replace_block(
    doc,
    "### 6.3 字段及隐私合同",
    "### 6.4 Schema 演进及 profile 生命周期",
    r"""### 6.3 字段及隐私合同

- `canonical_path` 仅用于用户定位和重新建立句柄链；身份授权由卷、完整文件 ID 与当前句柄核验决定。
- `*_file_id_hex` 必须完整 128 位；SQL 长度约束只保证格式，不证明身份真实性。
- `recursive_scope` 仅存于 grant，计划的 source/destination 快照与 grant ID、revision 一起进入 canonical digest；任何差异使计划失效。
- `phase` 和 `side_effect_code` 只能取 DDL CHECK 列举的值。迁移/新版本需先定义状态迁移，再更新 CHECK 集合；未知值使读取或执行 fail-closed，不静默归类。
- 相对组件 JSON 必须逐组件验证、拒绝 `..`/分隔符；不能作为单次系统调用路径。
- `source_sha256`/`destination_sha256` 仅跨卷复制在读取/写入后形成；只读规划不读取正文。
- 审计 details 禁止正文、敏感完整路径、令牌明文和任意堆栈；存稳定错误类别、相对对象显示名和安全身份摘要。
- 计划外键级联删除不允许；历史账本及审计需可保留。用户删除 profile 资料时需独立明示数据清除流程，不把文件整理动作伪装成清除。""",
)

close_row_old = "| `CloseHandle` 失败/句柄状态未知 | `running/unknown` | 对象操作状态或资源释放状态不明 | 不重复关闭，不自动继续/重试；保持 `needs_manual` 与安全关闭约束 |"
close_row_new = "| `CloseHandle` 失败/句柄状态未知 | `running/unknown` | 对象操作状态或资源释放状态不明 | 本进程设置不可清除的 file.organize 执行锁存；不重关、不重开解锁；记录已确认副作用与资源 UNKNOWN。进程终止后新进程只读复核且仍不自动重试/清理/续跑 |"
doc = replace_once(doc, close_row_old, close_row_new)

contract_table = r"""## 9. 14 项安全合同逐项追溯矩阵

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

**继承审查状态：** REVIEW03 对 V2 裁决为 10 DESIGN PASS（#1–#4、#7–#10、#12、#14）、3 DESIGN PARTIAL（#5、#11、#13）、1 DESIGN FAIL（#6）。**V2.1 的修订仅是候选响应，不改写 Google 历史裁决；四组须经本轮窄范围独立复审后才可更新设计状态。没有任何执行实现或运行测试因此通过。**"""
doc = replace_block(doc, "## 9. 14 项安全合同逐项追溯矩阵", "## 10. Google 原始 8 项实现级补强响应矩阵", contract_table)

supplement_table = r"""## 10. Google 原始 8 项实现级补强响应矩阵

| # | 原始补强 | V2.1 响应位置 | 继承状态 / 本轮状态 |
|---|---|---|---|
| 1 | 权限名、持久化、撤权互斥、FILE-CORE03 防绕过 | §2、§6、§8 | 原 PARTIAL；递归授权归属及旧计划失效已补文字/DDL，待独审与实现门禁 |
| 2 | 原生同卷/跨卷/创建/操作后核验/句柄锁存 | §3、§4 | 原 FAIL；候选 API/结构/权限已修订，未宣告通过，待窄审及原生实测 |
| 3 | 跨卷删源边界裁决 | §0、§4.5 | 原 PASS 保持；跨卷仅复制保留来源 |
| 4 | 上限、空间、占用、大小写及云占位符 | §3.3、§4.1–4.2 | 原 PASS 保持；本轮未改 |
| 5 | TTL、计划 digest、一次性票据、确认/取消 | §2、§5.1–5.3、§6 | 原 PARTIAL；全失败无效果状态映射补齐，待独审与故障验证 |
| 6 | 精确 DDL、schema 演进、running 恢复分类 | §5.3、§6–7 | 原 PARTIAL；grant scope、快照、枚举 CHECK、WAL 规格补齐，DDL 未执行 |
| 7 | 文件清单、冻结 V1 边界、测试/Pin/UI入口 | §8、§12 | 原 PASS 保持；不扩大本轮范围 |
| 8 | 14项隔离、Windows、门禁验证 | §9、§11、§12 | 原 PASS 保持为设计门禁；隔离写探针与原生验收尚未授权/执行 |"""
doc = replace_block(doc, "## 10. Google 原始 8 项实现级补强响应矩阵", "## 11. 未来验证矩阵及开放门禁", supplement_table)

doc = replace_once(
    doc,
    "| 设计审查 | 静态追溯 14/14 与 8/8；DDL 与状态图审查 | Antigravity审句柄协议及平台支持范围 | 不残留 DESIGN FAIL；条件/未验证项可接受 |",
    "| 设计审查 | 静态追溯 14/14 与 8/8；DDL 与状态图审查 | Google 独立复核 V21-01～04；确认 API 差异与平台边界 | 四组候选勘误无未说明矛盾；仅形成设计意见，不代表施工/运行通过 |",
)
doc = replace_once(
    doc,
    "| UNKNOWN/关闭 | syscall/ledger/close注入，结果不明 | 进程中断、重启、句柄释放异常 | 立即停后续；零自动重试；人工核验只读 |",
    "| UNKNOWN/关闭 | syscall/ledger/close注入，结果不明 | 进程中断、重启、句柄释放异常 | 本进程关闭失败后持续锁存；重启只读核验，不自动解锁/重试/清理/续跑 |",
)

authorization = r"""## 12. 未来实施授权申请矩阵（9 项；本轮均未授权）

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

任何方案变化（V1、schema、权限、测试身份、执行文件、Windows 支持矩阵）都需按影响重新申请。V2.1 与本矩阵均不构成授权。"""
doc = replace_block(doc, "## 12. 未来实施范围申请（非本轮授权）", "## 13. 原始合同来源", authorization)

references = r"""## 13. 原始合同与技术依据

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

V2.1 只作为设计勘误候选：它不提升 FUNC-15 成熟度，不关闭任何安全合同，不授权代码施工、schema 执行、隔离写入、正式测试或产品开放。"""
doc = replace_block(doc, "## 13. 原始合同来源", "\u0000END_OF_FILE\u0000", references) if "\u0000END_OF_FILE\u0000" in doc else doc[:doc.index("## 13. 原始合同来源")] + references + "\n"

if "SetFileInformationByHandle` 对非空 `RootDirectory` 一律拒绝" in doc:
    raise RuntimeError("stale universal Win32 RootDirectory claim remains")
if "recursive_scope INTEGER NOT NULL" in doc and "CREATE TABLE organize_directories" in doc:
    directory_block = doc.split("CREATE TABLE organize_directories", 1)[1].split(");", 1)[0]
    if "recursive_scope" in directory_block:
        raise RuntimeError("recursive_scope remains on physical directory table")
if "CREATE TABLE organize_grants" not in doc or "source_recursive_scope" not in doc:
    raise RuntimeError("grant/plan scope contract missing")

DESIGN.write_text(doc, encoding="utf-8", newline="\n")

matrix = r"""# V2.1 定向设计响应矩阵

**状态：设计勘误候选；待 Google 对本次差异进行窄范围复审。**

## 基线与证据

- Branch：`v2-final-batch05-layout-redesign-implement01`
- Product Commit：`bb1b65d4a54fd4b1d5f1c31a613b4ac9867506b4`
- Product Tree：`d9ae7f78a45ab499541955b7f92f778c987d9a4c`
- Product Parent：`c573179aff5186d4f590c60277c33f531ac3415a`
- Product App Tree：`c9e72d5d9e57c9a68769cfd06e118c369eb56afc`
- Evidence HEAD（开工）：`51395a95bec882ea45fc89200135bdcde015edce`
- Evidence Tree（开工）：`a673c85f5ef5ba7f535637b7366a1a520f238942`
- REVIEW03 archive manifest hash：`ebe732821436440a5be97d7e0979589ecfb5f12b88c5e119b50fab5feba0dc54`；14/14 entries matched.
- Product source and App Tree are unchanged by this design-only package.

## V21-01 至 V21-04 响应

| 责任 | 修订位置 | 处置 | 尚未证明 |
|---|---|---|---|
| V21-01 Windows 原生 rename | §4.4、§4.6、§13 | 明确 class 10 BOOLEAN 与 class 65 ULONG Flags 分离；选择 `NtSetInformationFile` 作为本设计候选；说明 RootDirectory 的官方文档事实与本仓 V1 注释/Google 报告是不同证据层 | 未运行 SetFileInformationByHandle/NtSetInformationFile；未验证文件系统和 OS 兼容性；结构 ABI 仍需未来实现时真实断言及实机测试 |
| V21-02 跨卷权限与临时清理 | §4.3–4.6 | 对应列出源/父目录/临时文件最小访问位；class 13 持柄 disposition；仅清理已确认属于本计划且未发布的 temp；失败进入 UNKNOWN，不按路径删 | 未执行文件写入或清理；访问检查、关闭和部分完成状态均未运行验证 |
| V21-03 grant/状态/SQLite | §2、§5.1、§5.3、§6.1–6.3、§7.1、§9–10 | recursive_scope 移至 grant；计划绑定 grant ID/role/revision/scope snapshot；非法枚举 CHECK；增加 failed 严格条件与 invalidated；锁定 WAL/FULL/foreign_keys/busy_timeout/checkpoint | DDL 未执行；触发器、事务、WAL 崩溃恢复及状态迁移未经验证 |
| V21-04 CloseHandle 锁存 | §3.4、§5.3、§7.1、§9–10 | 关闭失败触发不可清除的进程级执行锁存；不重关、不重开解锁；进程终止后只读核验，不自动恢复许可 | 未注入 CloseHandle 失败；未验证账本失败和重启路径 |

### Windows API 证据冲突的明确处理

Microsoft Win32 `FILE_RENAME_INFO` 文档明确说：若 `FileName` 是相对名，`RootDirectory` 可是用于解析的目录句柄。WDK `FILE_RENAME_INFORMATION` 也把相对文件名与 RootDirectory 句柄列为有效形式。Google REVIEW03 对 `SetFileInformationByHandle` 非空 RootDirectory 的拒绝结论按其仓内运行观察登记，但其归档未提供本轮可复核的原始运行日志；仓内 V1 源码注释也记录 wrapper 在受测 runner 出错。故本设计不把“Win32 一律不支持”写成普遍事实，而基于 V1 既有相对句柄原语选择 `NtSetInformationFile` 候选，等待 Google 指出是否需进一步更正或补证。

| API/结构 | 信息类 | 首字段/不覆盖表达 | 当前设计结论 |
|---|---:|---|---|
| `NtSetInformationFile` + `FILE_RENAME_INFORMATION` | `FileRenameInformation=10` | `BOOLEAN ReplaceIfExists=FALSE` | 默认候选；RootDirectory 为已验证目标父目录句柄；名称为单一相对叶组件 |
| `NtSetInformationFile` + `FILE_RENAME_INFORMATION` Ex 布局 | `FileRenameInformationEx=65` | `ULONG Flags=0` | 可选；Windows 10 1709 起枚举可用，文件系统支持仍须验证；未获能力确认即 fail-closed |
| `SetFileInformationByHandle` + `FILE_RENAME_INFO` | `FileRenameInfo` / `FileRenameInfoEx` | class 对应 union 的 BOOLEAN / DWORD Flags | 官方文档允许 RootDirectory 相对路径；不是本设计默认路径，不能将 wrapper 个案泛化 |

class 65 不得与 BOOLEAN ReplaceIfExists 结构混用。NTSTATUS、IO_STATUS_BLOCK、Win32 BOOL/`GetLastError` 是不同返回合同；保留原始 NTSTATUS，映射失败或未知结果只显示 UNKNOWN。

## 14 项安全合同影响

| 合同 | REVIEW03 原裁决 | V2.1 是否改动 | 本轮处置 |
|---|---|---|---|
| #1 独立能力/双授权 | DESIGN PASS | 是 | recursive_scope 改为 grant 级，待复审 |
| #2 撤权线性化 | DESIGN PASS | 是 | 新旧计划失效与运行中取消边界明确，待复审 |
| #3 稳定身份 | DESIGN PASS | 否 | 原设计保持 |
| #4 重解析点/路径组件 | DESIGN PASS | 否 | 原设计保持 |
| #5 句柄边界/关闭 | DESIGN PARTIAL | 是 | 同进程锁存修正，待复审 |
| #6 原生操作协议 | DESIGN FAIL | 是 | API/结构/权限修订，待复审与实机 |
| #7 无覆盖冲突 | DESIGN PASS | 否 | 原设计保持 |
| #8 move/copy/delete 边界 | DESIGN PASS | 否 | 原设计保持；跨卷保留源 |
| #9 TTL/重核验 | DESIGN PASS | 是 | grant identity/scope 纳入 digest，待复审 |
| #10 双确认/票据 | DESIGN PASS | 否 | 原设计保持 |
| #11 状态事实 | DESIGN PARTIAL | 是 | failed 迁移与副作用条件修正，待复审 |
| #12 取消/temp 清理 | DESIGN PASS | 是 | 具体访问权与持柄 disposition，待复审 |
| #13 schema/恢复 | DESIGN PARTIAL | 是 | grant scope、CHECK、WAL 策略修订，DDL 未执行 |
| #14 UNKNOWN 停止 | DESIGN PASS | 是 | close latch 和 restart 语义细化，待复审 |

## 8 项补强状态

| 补强项 | REVIEW03 状态 | 本轮候选处置 |
|---|---|---|
| #1 权限模型 | PARTIAL | 设计差异已回应，待复审 |
| #2 Windows 原生写协议 | FAIL | 设计差异已回应，待复审；API 运行兼容未测 |
| #3 跨卷保留来源 | PASS | 保持，不变 |
| #4 限额/冲突/云文件 | PASS | 保持，不变 |
| #5 digest/票据/状态 | PARTIAL | failed 条件补齐，待复审 |
| #6 DDL/恢复 | PARTIAL | DDL 与 WAL 候选补齐，待复审/未执行 |
| #7 文件/冻结边界 | PASS | 保持，不变 |
| #8 验证门禁 | PASS | 保持门禁，不代表已验证 |

## 九项后续授权申请（均未获批）

| # | 申请/所需书面授权 | 精确模块/权限/schema | 隔离测试副作用上限 | Windows 原生验证 | 复审及开放先决条件 |
|---|---|---|---|---|---|
| 1 | 逐文件实施范围批准 | 六个 V2 domain 模块；`FilesPage.qml`/目录/装配逐文件审批；零 V1、schema、测试、Pin、runner、安全插件及 main.py 默认开关 | 只允许之后令文明确内容 | 标准非管理员与真实服务装配 | Google 审代码边界；默认关闭 |
| 2 | 三项权限词汇与跨卷语义批准 | `file.organize`、`filesystem.organize_source`、`filesystem.organize_dest`，默认关闭；不改 PermissionService | 仅批准合成授权根 | 撤权、重启、拒绝路径 | Google 复核；产品负责人书面接受跨卷复制保留来源后才可申请开关 |
| 3 | Sidecar schema v1/生命周期批准 | `file_organize_v1.sqlite3`；不改主库/私密库/V1 schema | 隔离 profile DB/WAL/SHM 故障注入 | 本地 NTFS checkpoint、crash/只读恢复 | Google 审 DDL；不自动开放能力 |
| 4 | 合成写测试目录与副作用授权 | 限定隔离临时目录/双本地 NTFS 卷 | 每批≤100项、单文件≤512 MiB、跨卷≤2 GiB | 标准非管理员，目录快照和哈希 | Google 先审安全护栏；不是生产许可 |
| 5 | 14项合同施工验收授权 | 仅获准文件和以上权限 | 仅施工令列名故障/副作用 | NTFS same/cross volume、Junction、确认/取消/关窗 | Google 全14合同红蓝复审 |
| 6 | Windows 平台能力矩阵确认 | 无提权、不支持组合拒绝 | 仅合成对象 | Windows 11、NTFS同卷和双卷、Junction、句柄占用、拒绝和重启；其余组合逐项 ENV-BLOCKED | Google 审原始系统调用/身份记录 |
| 7 | 独立安全复审准入 | 只审最终候选，无权限扩张 | 不新增 | 不替代原生 | Google PASS 必须先于 Grok |
| 8 | 正式产品功能开放 | 单独 UI/service execution gate | 不得由隔离写测试继承 | Grok Windows 11 原生验收 | Google PASS + Grok PASS + 产品负责人签认跨卷语义，再由总控独立开放 |
| 9 | 分开的总控签字 | (a)权限；(b)sidecar schema；(c)隔离写副作用；(d)正式 UI/执行能力开放 | (c) 逐次列具体路径/上限；未签前零写入 | 各阶段分开证据 | (d) 必须在前三阶段与 Google/Grok/产品条件完成后单独签发 |

## 本轮未做与结论

- 未修改产品源码、V1、数据库或 schema 实物、测试、Pin、runner、安全插件、approved nodes。
- 未执行 DDL、文件操作、正式 pytest、EE01 或 static_only。
- 未做 Windows native rename、cross-volume、junction 或 CloseHandle fault-injection 验证。
- V2 原件及 Google 历史报告未覆盖或改写。
- 最终状态只能写“设计勘误候选，待 Google 窄审”；不关闭 FUNC-15、不解锁 FILE-CORE03、不开放执行器。
"""
MATRIX.write_text(matrix, encoding="utf-8", newline="\n")

diff = difflib.unified_diff(
    source.splitlines(keepends=True),
    doc.splitlines(keepends=True),
    fromfile="a/FILE_ORGANIZATION_EXECUTION_DESIGN_V2.md",
    tofile="b/FILE_ORGANIZATION_EXECUTION_DESIGN_V2_1.md",
)
PATCH.write_text("".join(diff), encoding="utf-8", newline="\n")

SUMS.write_text(
    "".join(f"{digest(p)}  {p.name}\n" for p in (DESIGN, MATRIX, PATCH, Path(__file__).resolve())),
    encoding="ascii",
    newline="\n",
)

print(f"design={DESIGN.name} sha256={digest(DESIGN)} bytes={DESIGN.stat().st_size}")
print(f"matrix={MATRIX.name} sha256={digest(MATRIX)} bytes={MATRIX.stat().st_size}")
print(f"patch={PATCH.name} sha256={digest(PATCH)} bytes={PATCH.stat().st_size}")
print(f"sums={SUMS.name} sha256={digest(SUMS)}")
