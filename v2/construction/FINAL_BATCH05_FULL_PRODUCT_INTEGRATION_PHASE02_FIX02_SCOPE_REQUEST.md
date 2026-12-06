# FINAL-BATCH05-PHASE02-FIX02｜DEF-08 路径竞态整改范围申请

状态：`PRE-IMPLEMENTATION GATE / SCOPE APPROVAL REQUIRED`
产品裁决仍为：`INTEGRATION BLOCK / NOT RELEASE READY`。本文件不代表 DEF-08 修复完成或通过。

## 1. 基线与施工边界

| 身份 | 核验值 |
|---|---|
| Branch | `v2-final-batch05-layout-redesign-implement01` |
| 产品 Commit | `6df82de832fc7536103d9de24bfb68449fb1bddd` |
| 产品 Tree | `6b38078f29bf07acd64e25f471dc876ca043e492` |
| 产品 Parent | `7ca2698f8129deb969e7f8aed7c4adbff9b33286` |
| App Tree | `babee507d04763b0b8a1ad36c2fab4a0f9a50bbe` |
| 开工时报告 HEAD | `c16b8507a149cce529ee64c2ed28ceda8964a643` |
| 开工时报告 Tree | `ac621e20560e34a2cb913c506933eb88c099bdca` |
| 开工时报告 Parent | `6df82de832fc7536103d9de24bfb68449fb1bddd` |
| 开工时工作树 | 干净 |

本轮未修改产品源码、正式测试、Pin、runner、安全插件、批准节点或 V1。正式测试、EE01 和 `static_only` 均未执行。

施工前对 `D:\codex\handoff\final-batch05-full-product-integration-phase02-review01\SHA256SUMS.txt` 的22项逐一复算，22/22 匹配。FIX01 ZIP SHA-256 与总控给定值一致：`9b944184c1e255ba74ce3e79db022cbcf978afb556de9b11e511f7779a11f569`。

## 2. D2 根因及身份事实

原始复审证据 `evidence/step2_3_4_dual_mode_invariants_and_windows_fs.json` 的 SHA-256 为 `e2e5354175efbf9002c082cf17a695e71178c8ea7138f34105046bde68626c14`。其 D2 记录：授权目录检查后，`os.scandir(path)` 按路径重新打开目录并在内存枚举了替代目录的名称；后置身份检查随后拒绝预览，保留项目数为0。后置拒绝没有撤销已发生的越权枚举。

对当前候选进行的独立合成复演见 `codex_preview_d2_replay.json` 及 `replay_preview_d2.py`：

| 观测 | Windows Python `st_dev` / `st_ino` |
|---|---|
| 授权对象身份 | `8533820472464784357 / 36591746972618067` |
| 路径检查时对象身份 | `8533820472464784357 / 36591746972618067` |
| `os.scandir` 打开调用边界的路径对象身份 | `8533820472464784357 / 106679016173572508` |

受控替换后实际枚举到合成名称 `secret-only-name.txt`；随后后置检查返回 `PermissionDenied: directory contents changed while reading`，预览保留0项。源文件正文未读、文件未修改、夹具复原并清理。这里的对象身份是合成夹具上的 `st_dev/st_ino` 观测；旧 `os.scandir(path)` 没有暴露其内核目录句柄，因此不把该边界观测夸大为从已打开枚举句柄读取的 FileId 证据。对于本受控单线程钩子，路径在边界观测和 `scandir` 调用之间没有第二次替换。

## 3. 同类问题存在于正式文件搜索路径

当前 V2 正式搜索入口 `v2/app/domain/file_search.py` 将执行委托给 V1 `TaskService.execute_file_search_request()`，再进入 `src/super_brain/file_operations.py::search_directory()`。该函数对每个目录执行 `_assert_no_reparse_components(directory)`，随后调用 `os.scandir(directory)`；递归目录重复相同的检查—按路径打开模式。其调用链不改变授权主体，但重新按路径打开仍留下相同竞态窗口。

开工基线源码 SHA-256：`v2/app/domain/readonly_file_rename_preview.py` = `a931a1f80086e71290e8fe516d9df58c2f8feb55a35350edb6270bf455fb1f4a`；`src/super_brain/file_operations.py` = `8efd4bf1cb26ee6f6b5f5f812a3e2114667a17d7cc11cb37a845863697c8fc82`；`src/super_brain/tasking.py` = `39c148cffff24ccf8180a2442911dfcfe8fa57d52865d18ec8e43b3971e61d37`；`v2/app/domain/file_search.py` = `63ff5cfe87d53ccc5e7977196a58023478e7938dda0719aa0340abf49b528126`。

独立合成复演见 `codex_filesearch_race_replay.json` 和 `replay_filesearch_race.py`：

| 观测 | Windows Python `st_dev` / `st_ino` |
|---|---|
| 授权对象身份 | `8533820472464784357 / 36873221949328723` |
| 搜索检查时对象身份 | `8533820472464784357 / 36873221949328723` |
| `os.scandir` 打开调用边界的路径对象身份 | `8533820472464784357 / 106960491150283164` |

当前正式搜索函数在受控替换下枚举了 `secret-only-name.txt`，并把该合成名称作为搜索命中返回。没有读取正文或修改文件。该结果证明问题不限于预览；若仅修复预览，相关正式搜索路径仍会保留相同类别的竞态风险。

## 4. Python 路径 API 的能力边界与句柄机制可行性

当前两个缺陷点均把路径字符串交给 `os.scandir(path)`。前置 `lstat()` 和后置身份核验能发现一部分替换，却不能让枚举使用已核验的同一个对象。正确的安全边界需把授权身份绑定到实际打开的目录句柄，并直接从该句柄枚举。

当前执行主机为 `Windows-11-10.0.26300-SP0`。外置 `handle_api_feasibility.py` 在一次性合成目录上确认 `CreateFile3` 与 `GetFileInformationByHandleEx` 可用：以目录句柄查询 `FileIdInfo` 并通过 `FileIdBothDirectoryInfo` 枚举得到合成名称；本次环境的 volume serial 与 `st_dev` 相同，FileId 低64位与 `st_ino` 相同。该结果仅是当前环境的 API 可行性证据，不是竞态修复、安全 GREEN 或跨文件系统兼容性证明。当前这次临时 Junction 创建探针被执行环境以 Access Denied 拒绝；未重试、未提权、未改系统设置。REVIEW01 原归档中的真实 NTFS Junction 证据保留原等级；文件和目录符号链接仍是 `ENV-BLOCKED`。

候选实现应满足以下原则：

1. Windows 上仅在能打开目标目录并禁止路径重解析时继续；对不支持的 API、路径重定向、身份不匹配、共享冲突或句柄查询失败一律 fail-closed。
2. 通过目录句柄而非路径字符串枚举。打开后以 volume serial 与 file ID 核验授权对象；持有必要的祖先/目标句柄，并避免共享 delete，以阻止枚举期间目录自身被重命名或替换。若无法取得稳定句柄，拒绝预览/搜索。
3. 递归搜索必须针对每个子目录重复句柄核验，跳过重解析项；不得回退到 `os.scandir(path)`。目录内容在枚举期间变化时，沿用现有一致性检查并拒绝不确定结果。
4. 保留后置身份检查作为纵深保护，而非唯一防线；保留现有撤权水位、授权检查、失败状态、取消与资源关闭行为。
5. 不读取文件正文、不写数据库、不创建执行任务、不修改文件；`FILE-CORE03` 继续锁定。
6. 先验证授权登记已有的 `DirectoryIdentity(st_dev, st_ino)` 与句柄身份映射在全部声明支持的本地文件系统上一致。若不能证明，当前对象身份不匹配时拒绝；本轮不改 schema。

`CreateFile3` 可使用 `FILE_FLAG_DISALLOW_PATH_REDIRECTS` 拒绝由符号链接或重解析点导致的路径跳转，并要求 Windows 11 24H2 或更高版本；目录枚举信息可由 `GetFileInformationByHandleEx` 在指定句柄上取得，文件 ID 信息由 `FileIdInfo` 返回。[CreateFile3](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfile3)、[CREATEFILE3_EXTENDED_PARAMETERS](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/ns-fileapi-createfile3_extended_parameters)、[GetFileInformationByHandleEx](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-getfileinformationbyhandleex)、[FILE_ID_INFO](https://learn.microsoft.com/en-us/windows/win32/api/winbase/ns-winbase-file_id_info)、[FILE_ID_BOTH_DIR_INFO](https://learn.microsoft.com/en-us/windows/win32/api/winbase/ns-winbase-file_id_both_dir_info)。在低于24H2的 Windows 上不得静默回退到路径枚举；需产品兼容策略批准后，采用经独立审查的等价句柄实现或 fail-closed。

## 5. 最小源码范围申请

建议且仅请求以下两个产品文件：

| 文件 | 请求原因及限定改动 |
|---|---|
| `src/super_brain/file_operations.py` | **请求一次明确的 V1 冻结范围例外**：加入可复用的 Windows 句柄安全目录枚举/身份核验原语；将 `search_directory()`（含递归子目录）切换到该原语，保留现有筛选、授权、分页、取消、排序及报告合同。不得改变 V1 权限或执行范围。V2 当前搜索链已有对该服务函数的委托，无须复制一套搜索业务逻辑。 |
| `v2/app/domain/readonly_file_rename_preview.py` | 使用同一安全原语进行已授权目录名称枚举、目标冲突扫描及身份复核；维持预览纯内存、无写库、无正文读取、无执行任务、撤权清理与5分钟有效期。 |

预期不修改 `v2/app/domain/file_search.py`、`src/super_brain/tasking.py`、`main.py`、数据库 schema、Python 测试、Pin、runner、安全插件或批准节点。若原语不能在不改动上述范围的前提下正确接入，停止并重新申请精确范围。

若不批准 `src/super_brain/file_operations.py` 例外，建议不要做仅针对预览的半修复；应保持 `DEF-08-TOCTOU01` OPEN，记录 V2 预览和正式搜索两个独立受影响路径，并由总控决定是否接受这项残余风险或另行限定范围。

## 6. 获批后验证计划（本次尚未执行）

- RED：本次两条受控路径替换复演，作为基准；保留对象身份、枚举事件、后置结果。
- GREEN：在实际句柄打开和枚举同步点注入路径替换；证明返回给消费者的枚举句柄 FileId 就是授权对象，或者在打开前拒绝；未经授权目标的名称不进入枚举结果。
- 检查路径中间组件替换、目录联接/重解析点、撤权及撤权后重授权、目录内容变化、选中文件身份变化、句柄打开/身份查询/枚举失败、取消及异常清理。
- 对文件搜索重复覆盖根目录和递归子目录，不触发真实搜索用户目录；使用全新隔离合成目录和无正文读取的名称查询。
- 回归既有9项安全不变量、4项 Junction、20项名称/冲突、7项生命周期、正式/实验模式、零文件变更/零正文读取/零数据库预览写入/零执行任务与计划、5分钟过期及取消清理。
- 记录 OS 版本、文件系统、授权身份、打开句柄身份、实际枚举句柄身份及资源释放；无法创建真实符号链接时继续 `ENV-BLOCKED`。
- 当前不执行产品测试、pytest、EE01、`static_only` 或原生 GUI 测试；须待总控给出后续精确授权。

## 7. 当前结果与责任状态

| 项目 | 当前状态 |
|---|---|
| D2 预览路径竞态 | `RED / CONFIRMED`：合成替换目标名称实际被枚举，后置检查随后拒绝 |
| 正式 V1 文件搜索竞态 | `RED / CONFIRMED`：合成替换目标名称实际被枚举并返回为搜索命中 |
| 句柄 API 基础可行性 | `PROBE PASS / NOT A SECURITY FIX` |
| 本轮产品源码修改 | 0 文件 |
| 本轮正式测试 / EE01 | 未执行 |
| 真实文件/目录符号链接 | `ENV-BLOCKED`（继承 REVIEW01） |
| 当前临时 Junction 探针 | `BLOCKED`：执行环境拒绝创建；未重试 |
| DEF-08 / DEF-08-TOCTOU01 | `PARTIAL / OPEN` |
| 整体质量状态 | `INTEGRATION BLOCK / NOT RELEASE READY` |

继承且不重跑的有效证据继续保留：此前已通过的安全不变量1–8及10；不变量9的 Junction/重解析点和路径穿越子项；真实 NTFS Junction 4项、文件名/冲突20项、预览生命周期7项、正式与实验模式装配、8组可见 Qt 矩阵、正文零读取、文件零修改、预览零写库、零可执行任务/计划、5分钟有效期及取消清理。符号链接创建验收仍为 `ENV-BLOCKED`，不得升格。

继承治理账本：29个批准范围/380节点、25范围/328节点 Pin 失配、47个源码文件/173条失配 Pin、32节点历史失败及其归因、11个 `@v09` 外部 Pin 来源未验证、5个 `static_only` 锁定；本轮无源码变更，不增加或同步 Pin。`main.py` 安全插件身份失配责任保持原状态。44项业务完整性账本只增加本附录的 DEF-08-TOCTOU01 状态说明，其余43项与 FIX01 CSV/MD 原文一致；未重写旧账本。

## 8. 证据位置及可复核身份

外置交接目录：`D:\codex\handoff\final-batch05-phase02-fix02-scope-request\`。含 REVIEW01 原始 D2 JSON 与文件系统报告副本、两条独立 RED 探针及原始 JSON、句柄 API 可行性脚本/结果、继承的44项业务账本及 SHA-256 清单。原 REVIEW01 归档未改写。

本报告提交为文档审查回执；它不会改变上述产品 Commit 或 App Tree。最终文件 SHA-256 记录在外置包 `SHA256SUMS.txt`。
