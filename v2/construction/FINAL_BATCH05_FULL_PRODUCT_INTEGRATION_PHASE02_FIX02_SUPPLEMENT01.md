# FINAL-BATCH05-PHASE02-FIX02-SUPPLEMENT01
## 路径句柄安全技术评估与精确范围补充

日期：2026-12-07

状态：技术设计建议已形成；产品实施仍待冻结 V1 范围裁决。本文不是产品修复通过报告。

## 1. 身份与变更边界

| 项目 | 身份 |
|---|---|
| 分支 | v2-final-batch05-layout-redesign-implement01 |
| 本文写作前 HEAD | a3818c712256a7bc7236a4d2ae08a6856a820ef6 |
| 本文写作前 Tree | 39c612c25fb1d72bfb81a38053ee2742d5f55ee7 |
| App Tree | babee507d04763b0b8a1ad36c2fab4a0f9a50bbe |
| 产品基线 | 6df82de832fc7536103d9de24bfb68449fb1bddd |
| 先前精确范围申请提交 | a3818c712256a7bc7236a4d2ae08a6856a820ef6 |

本次只新增技术研究与范围申请材料。没有修改产品代码、V1、正式测试、Pin、runner、安全插件、批准节点或数据库；没有执行正式 pytest、EE01 或 static_only。

## 2. 裁决摘要

建议继续以“每次只打开一个路径组件、以已验证父目录句柄为 RootDirectory、直接从已验证目录句柄枚举”的能力边界实施。采用 Go 的旧 Windows 单组件 fallback 作为兼容路线研究对象；不是复制 Go 或 hcsshim 代码。

当前 V2 重命名预览和正式文件搜索都存在已复现的检查后按路径重新打开风险。只修预览会把同类风险留在正式搜索。因此完整修复仍需要一处明确的冻结 V1 例外：src/super_brain/file_operations.py。现有批准边界没有授权修改该 V1 文件，本报告不据此自行施工。原先的范围申请仍有效；本补充把技术路线、Windows API 差异及本机证据精确化。总控批准该单文件例外前，不做预览半修复。

当前状态继续为 DEF-08 PARTIAL、DEF-08-TOCTOU01 OPEN、FILE-CORE03 LOCKED、INTEGRATION BLOCK / NOT RELEASE READY。

## 3. 本机合成句柄探针

环境：Windows 11 build 26300，Python 3.12.4，C: 上 NTFS。探针只创建一个临时空目录和一个零长度合成文件，不读取文件正文、不修改产品文件，完成后关闭句柄并清理夹具。

实际观察：

- NtCreateFile 使用父目录 HANDLE、单一子项名、OBJ_DONT_REPARSE | OBJ_CASE_INSENSITIVE 打开既有合成文件，返回 STATUS_SUCCESS（0x00000000）。这仅证明普通单组件打开可用；没有符号链接/重解析点夹具，因此不是拒绝重解析点的证明。
- GetFileInformationByHandleEx 使用 FileIdExtdDirectoryRestartInfo（0x14）从目录 HANDLE 枚举成功。返回的 empty-probe.txt 项带 FILE_ID_128；其 16 字节身份与相对打开该文件所得 FILE_ID_INFO 完全一致。
- 对该临时 NTFS 目录，Python st_dev = FILE_ID_INFO.VolumeSerialNumber = 8533820472464784357；st_ino = FILE_ID_128 前8字节按 little-endian 解释的低64位 = 30399297485092190；高64位为0。对该零长度合成文件也观察到对应匹配。
- 原始 JSON：D:/codex/handoff/final-batch05-phase02-fix02-scope-request/windows_handle_identity_probe.json；SHA-256：f8994f8be06fd6ea718ad2efea373df53f6dc74af8c9e7cf4cb2c80205144ccb。

证据边界：这是单一 Windows build、单一 C: NTFS 临时卷和有限合成对象的可行性观察。不能外推到其他卷、ReFS、FAT/exFAT、SMB、目录挂载点、其他 Windows 版本或非零 FILE_ID_128 高64位对象。也没有执行竞态 GREEN、符号链接或中间组件替换验证。

### 3.1 补充独立运行及句柄释放记录

为记录关闭结果，使用同一隔离探针脚本在新的临时目录独立运行一次；这是第二次 API 可行性探针，不覆盖或改写前述原始运行。该次同样只创建一个临时空目录和一个零长度合成文件，不读文件正文。

- 环境仍为 Windows 11 build 26300、Python 3.12.4、C: NTFS。
- 相对打开在 RootDirectory 目录句柄上仅传入单一子项名，NtCreateFile 返回 `STATUS_SUCCESS`；对象属性为 `OBJ_DONT_REPARSE | OBJ_CASE_INSENSITIVE`。
- 从该目录句柄调用 `FileIdExtdDirectoryRestartInfo` 成功枚举；枚举中 `empty-probe.txt` 的完整 16 字节 FILE_ID_128 与相对打开所得子文件句柄的 FILE_ID_INFO 相同。
- Python `st_dev` 与卷序列号相同，`st_ino` 与该样本 FILE_ID_128 低 64 位 little-endian 相同，高 64 位为零。此映射只对本次样本成立，不证明所有文件系统或文件 ID 均能映射到既有两字段身份。
- 探针记录的两个 `CloseHandle` 结果均为成功，`all_handles_closed=true`；临时夹具随后清理。未建立或读取重解析点，也未运行竞态注入。
- 当前运行 JSON：`D:/codex/handoff/final-batch05-phase02-fix02-supplement01-20261207/evidence/windows_handle_identity_probe.json`，SHA-256：`2f4f9004ade4e627639a475235f023b73da98bc00583480a989008f0d07c1716`。
- 当前运行脚本：`D:/codex/handoff/final-batch05-phase02-fix02-supplement01-20261207/evidence/windows_handle_identity_probe.py`，SHA-256：`deac2ae49af6eef657a28ad0067d989e8efd2636d537dde2d4925f6c2f0a64c4`。

此记录与上一次可行性探针各自保留、分别校验。两次运行均不是产品实现、正式测试或 TOCTOU GREEN 证据。

## 4. 公开实现及版本、身份、许可登记

| 资料 | 实际查看内容与可复核身份 | 许可/来源状态 | 对本案的取舍 |
|---|---|---|---|
| Go os.Root 设计文章 | Go 1.24 引入 Root 能力对象；文章解释路径先解析再检查存在 TOCTOU 风险。文章不是代码提交，浏览日期 2026-12-07。 | Go Authors，BSD-style；没有从文章单独确认 Git commit。 | 借鉴把打开目录句柄作为能力边界；Go Root 允许在根内解析符号链接，与掌灯“拒绝未经批准的重解析点”合同不完全相同。 |
| Go Windows at_windows.go | 研究 Openat、O_NOFOLLOW_ANY、RootDirectory、OBJ_DONT_REPARSE 及 fallback。相关完整提交：59ea07ba27f521de41bbfab78a6a12f71c2fb17c，处理旧 Windows 不支持 OBJ_DONT_REPARSE；问题记录为 Go #78131。源码网页为后续版本视图，修复提交是精确身份。 | Go Authors BSD-style。未复制或改编源码。 | fallback 只接受单一路径组件；使用 FILE_OPEN_REPARSE_POINT，并检查返回句柄的 reparse 属性。因为该标志只阻止末级跟随，调用者必须逐组件以父句柄为 RootDirectory。作为主要兼容设计参考。 |
| Go issue 78131 | 记录 Windows 10 build 10240 对 OBJ_DONT_REPARSE 的兼容问题，以及后续 Go 修复提交 59ea07ba27f521de41bbfab78a6a12f71c2fb17c。 | Go 项目 issue；许可随代码仓库 BSD-style。 | 不能把 OBJ_DONT_REPARSE 当作所有 Windows 版本都可用。应先做安全能力识别，未支持时才走逐组件 fallback；未知状态一律拒绝。 |
| Microsoft hcsshim safeopen.go | 实际查看 GitHub `main` 分支的 405 行文件视图，抓取日期 2026-12-07；该页面没有给出文件当前 HEAD SHA，因此该 `main` 源码快照身份未固定，不把它作为可复现的固定版本结论。另核对 v0.15.0 发布提交完整身份 `900183417d29765de2947de22a6e72c22c195550`；该提交是发布页身份，不声称其 `safeopen.go` 内容与所读 `main` 相同。 | GitHub 上仓库 `LICENSE` 明确为 MIT。未复制代码。 | 借鉴 RootDirectory 句柄路线。它是通用容器文件系统库，能力远超本案；不能整体移植。文件中还存在不属于本案目标范围的路径式操作，故只采纳逐段核查的相对打开概念。 |
| Rust cap-std Dir | crate 4.0.3；发布源码提交 b7acf8e8807fe3fab991884d2208b7e03d35a409（2026-08-20 release commit）；Dir API 提供相对打开/枚举能力。 | Apache-2.0 WITH LLVM-exception OR Apache-2.0 OR MIT。未引入依赖、Rust runtime 或代码。 | 借鉴 capability Dir 的对象所有权概念；其语义允许根内符号链接，与本案严格拒绝策略不同。 |
| Microsoft NtCreateFile / OBJECT_ATTRIBUTES | 在线文档，2026-12-07 查阅。RootDirectory 文档明确支持相对目录句柄打开；OBJECT_ATTRIBUTES 文档描述 OBJ_DONT_REPARSE 遇到 reparse 时失败。 | Microsoft Learn living documentation，无 Git commit。 | NtCreateFile 是低层接口，必须正确处理 NTSTATUS、结构布局、句柄与每次 API 失败；不把接口名称本身当作安全证明。 |
| Microsoft GetFileInformationByHandleEx / FILE_ID_INFO / FILE_ID_EXTD_DIR_INFO | 在线文档，2026-12-07 查阅。FileIdInfo 结构是卷序列号 + 128位文件 ID；扩展目录信息可返回子项 128位 ID；GetFileInformationByHandleEx 的具体信息类受系统及底层驱动支持影响。 | Microsoft Learn living documentation，无 Git commit。 | 以完整句柄身份及同目录句柄提供的目录项身份建立对应；目标文件系统不支持时不得降级为路径字符串身份。 |
| Go GO-2026-4602 | 通告引用修复提交 657ed934e85dc575aad51356c4b437961e7c1313。其问题是目录枚举后取子项元数据时仍可通过路径越过 Root。 | Go Authors BSD-style。仅作为安全告警，不复制源码。 | 必须保证子项元数据也来自目录枚举记录或从同一父句柄做受限相对打开；严禁再用 entry.stat(path)、路径 lstat 等重新解析子项。 |

公开链接：

- [Go 路径安全设计](https://go.dev/blog/osroot)
- [Go Windows 相对打开实现](https://go.dev/src/internal/syscall/windows/at_windows.go)
- [Go 旧 Windows 兼容问题](https://github.com/golang/go/issues/78131)
- [Go 兼容修复提交](https://go.googlesource.com/go/%2B/59ea07ba27f521de41bbfab78a6a12f71c2fb17c)
- [hcsshim safeopen.go](https://github.com/microsoft/hcsshim/blob/main/internal/safefile/safeopen.go)
- [hcsshim v0.15.0 发布身份](https://github.com/microsoft/hcsshim/releases/tag/v0.15.0)
- [hcsshim v0.15.0 完整发布提交](https://github.com/microsoft/hcsshim/commit/900183417d29765de2947de22a6e72c22c195550)
- [hcsshim MIT 许可证](https://github.com/microsoft/hcsshim/blob/main/LICENSE)
- [cap-std Dir API](https://docs.rs/cap-std/4.0.3/cap_std/fs/struct.Dir.html)
- [cap-std 4.0.3 release commit](https://github.com/bytecodealliance/cap-std/commit/b7acf8e8807fe3fab991884d2208b7e03d35a409)
- [NtCreateFile](https://learn.microsoft.com/en-us/windows/win32/api/winternl/nf-winternl-ntcreatefile)
- [OBJECT_ATTRIBUTES](https://learn.microsoft.com/en-us/windows/win32/api/ntdef/ns-ntdef-_object_attributes)
- [GetFileInformationByHandleEx](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-getfileinformationbyhandleex)
- [FILE_ID_INFO](https://learn.microsoft.com/en-us/windows/win32/api/winbase/ns-winbase-file_id_info)
- [FILE_ID_EXTD_DIR_INFO](https://learn.microsoft.com/en-us/windows/win32/api/winbase/ns-winbase-file_id_extd_dir_info)
- [GO-2026-4602](https://pkg.go.dev/vuln/GO-2026-4602)
- [CreateFile3](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfile3)

## 5. Windows API 能力与兼容矩阵

| 能力/路线 | 文档或实测 | 版本/文件系统限制 | 处理决定 |
|---|---|---|---|
| NtCreateFile + RootDirectory | 官方函数文档支持目录句柄相对打开；本机 Windows 11 26300 对一个普通单组件合成文件实际成功。 | 原生 API 的结构与状态码需自行审慎封装；本机没有验证符号链接、junction、竞态或旧 Windows。 | 作为逐级相对打开底层候选，不直接传多组件不可信相对路径。 |
| OBJ_DONT_REPARSE | OBJECT_ATTRIBUTES 文档描述拒绝解析 reparse；Go #78131 确认 Windows 10 build 10240 兼容问题。本机单组件普通文件打开成功。 | Microsoft NtCreateFile 页面参数对 Attributes 的说明较窄，文档间存在契约范围差异；本机只测普通对象。 | 需要受控能力探针；若确认不支持，才可使用经验证的单组件 fallback。未知/其他失败不能误判为可 fallback。 |
| 旧版 fallback | Go 精确实现说明 FILE_OPEN_REPARSE_POINT 只影响最终组件，并将输入限制为一个 basename 后检查返回句柄属性。 | 当前仅有上游实现证据，尚未在旧 Windows 实机和掌灯代码中复现。 | 不传分隔符、盘符、冒号、空、. 或 ..；返回对象含 reparse 属性即拒绝。该机制必须独立实现并审核。 |
| GetFileInformationByHandleEx + FileIdExtdDirectoryRestartInfo | 当前 build 26300 对合成 NTFS 目录句柄实际成功；返回 FileId128 与相对打开子文件的 FileIdInfo 匹配。 | Microsoft FILE_ID_EXTD_DIR_INFO 页面标注 Minimum supported client: None supported，与本机实测成功不一致；不能仅凭 API 名称承诺所有客户端/文件系统可用。 | 仅运行时能力通过后使用。若信息类或 provider 不支持，按精确 ID 对账路线评估；无法证明时拒绝，不路径降级。 |
| FileIdBothDirectoryInfo | Microsoft GetFileInformationByHandleEx 列出 0x0A/0x0B 信息类，结构使用较窄文件 ID。 | 需要完整 FileIdInfo 对账，且现有登记仅 st_dev/st_ino。其他文件系统低64位映射未验证。 | 只能作为经过文件系统能力校验的兼容候选，不能用作无条件替代。 |
| FILE_ID_INFO | 本机 C: NTFS 目录和文件实测：卷序列号与 st_dev 相等；ID 低64位 little-endian 与 st_ino 相等，高64位为0。 | Microsoft 页面也标注 Minimum supported client: None supported；其他卷、FS、非零高64位未验证。 | 现有 schema 不变；仅 exact pair 可表示且实测映射有效时继续，否则 fail-closed。不得截断非零高64位冒充匹配。 |
| CreateFile3 + FILE_FLAG_DISALLOW_PATH_REDIRECTS | Microsoft 文档说明可报告被重解析点/符号链接重定向的路径。 | Minimum supported client 为 Windows 11 24H2；它仍然以路径开头，不能替代旧系统兼容的父句柄逐组件 walk。 | 备选能力，不作为唯一实现或全路径字符串单次打开方案。 |
| hcsshim share-delete 策略 | 参考实现允许 FILE_SHARE_DELETE。 | 不同分享模式会与现有用户句柄发生冲突；无 delete sharing 会暂时阻止目录重命名/删除。 | 首选短期句柄并允许常规共享；安全性来自对象句柄身份，不靠长时间锁住用户目录。路径身份若改变，丢弃预览并重新核验。 |

当前产品声明支持的文件系统矩阵尚未建立。首先仅能报告本机 C: NTFS 合成对象探针结果。ReFS、exFAT/FAT、其他 NTFS 卷、SMB/UNC、映射/替代驱动器、卷挂载点及不同 Windows 版本均未验证。对不支持、未知或身份不可映射的目标，安全行为应是清晰拒绝，不是路径 API 回退。

## 6. 推荐的掌灯实施边界

1. 授权对象仍以现有 DirectoryIdentity 为输入。打开时通过句柄重读文件系统身份；在本机已观察到的映射范围内，卷序列号对 st_dev，FILE_ID_128 低64位对 st_ino。若 FILE_ID_128 高64位非零、文件系统无法给出可信 ID 或映射未经核实，拒绝生成结果；不改数据库 schema。
2. 初始路径不得在一次调用中把全部剩余路径交给弱化 fallback。先取得可信的本地卷根句柄，再对每个规范化组件执行相对打开和身份/类型校验。第一版先拒绝 UNC、设备路径、替代驱动器、挂载点穿越等未经验证的根种类。
3. 每个组件名必须是单一合法名称；拒绝空、.、..、斜线、反斜线、冒号及根路径形式。首选 OBJ_DONT_REPARSE + FILE_DIRECTORY_FILE。已探明不支持该属性时，fallback 每次只开一个组件，设置 FILE_OPEN_REPARSE_POINT，并从返回句柄查询 FILE_ATTRIBUTE_REPARSE_POINT；reparse 项拒绝，不跟随。
4. 根目录枚举通过同一个已核验 HANDLE 调用 FileIdExtdDirectoryInfo/RestartInfo。若目录项后续需要进一步元数据或递归，应当以其名字作为一个组件从该父 HANDLE 相对打开，核对返回 HANDLE 的完整身份与目录记录 ID，再读取属性/枚举；不对名字拼接绝对路径，不调用 Path.stat/scandir/DirEntry.stat。
5. 权限撤销在操作前后复核。输出只由句柄枚举事实构成；若授权状态、原始登记身份或已授权路径的安全重开核验发生变化，丢弃整份预览/搜索结果并给出真实失败。不得把后置拒绝当成已经没有越权枚举。
6. 句柄只在一次同步读取期间短时持有；所有返回、取消和异常路径均 finally 关闭。若发生共享冲突、取消、API 返回未知状态或关闭异常，不自动重试。没有必要通过长期拒绝 FILE_SHARE_DELETE 锁定用户目录；允许并发重命名时，句柄仍代表已经打开的授权对象，若名称绑定发生变化则不发布结果。
7. 目录遍历只能保证访问对象身份不被路径替换偷换，不等于文件系统提供原子快照。若目录内容在运行期改变，应保留现有一致性检验并中止/要求重新预览；不得把两个时间点的数据拼成已验证快照。
8. 只使用目录项名字和文件系统元数据，不读正文；不写计划表、执行表或数据库；不产生 rename task；不创建、移动、修改、删除文件；预览仍纯内存并保留5分钟有效期与取消清理合同。

该设计对普通并发替换、重解析点与路径竞态提供对象句柄级边界；不声称抵御内核/完全系统权限攻击、恶意文件系统驱动或有权篡改用户设备命名空间的对手。

## 7. 句柄共享、目录变化与性能

不建议通过长期不共享 delete 的目录句柄来保证安全。短期持有句柄并在句柄上枚举，目标对象不会因名称替换而变成另一个对象；这种方式避免与 Explorer 或用户的常规重命名/删除操作长期争抢。若对象在操作期间从授权路径移出，读取仍只来自原先授权身份；在结果交付前进行安全重开与身份复核，路径绑定已变化就清弃结果。

现有只读预览没有真实执行端，故在列表生成时发现变化应返回需要重新预览/身份变化状态。文件搜索应继承已有取消、深度、数量及分页合同，不能因视觉或安全修复新增隐式无限扫描。句柄数量应与实际递归栈绑定并在异常中收敛；不建立长期句柄缓存。

## 8. 强制验证矩阵及当前状态

| 场景 | 已有证据 | 本轮状态 |
|---|---|---|
| 原 D2 检查后路径替换、后置拒绝 | REVIEW01 原始证据及独立合成复演 | RED / CONFIRMED；仍须保留 |
| 正式搜索根目录替换 | 独立合成复演返回未经授权的合成名称 | RED / CONFIRMED |
| 普通本机目录句柄相对打开 | Windows 11 build 26300 合成单组件 NtCreateFile | API PROBE PASS；非竞态 GREEN |
| 同一目录句柄扩展目录枚举 | FileIdExtdDirectoryRestartInfo 枚举合成文件 | API PROBE PASS；非符号链接测试 |
| 目录项 ID 与打开句柄 ID 一致 | 精确 128-bit bytes 一致 | 单个 C: NTFS 合成文件 PASS；非跨卷证明 |
| 已授权目录替换后拒绝未经授权目标枚举 | 尚未对句柄实现实施 | NOT RUN |
| 中间组件替换、枚举过程中变化 | 尚未对句柄实现实施 | NOT RUN |
| 符号链接及 junction | 本轮没建链接；此前 junction 专项证据仍按原级别保留 | 本轮新方案 ENV-BLOCKED / NOT RUN |
| 搜索递归子目录相对打开 | 尚未实施 | NOT RUN |
| 撤权、取消、异常及句柄释放 | 尚未实施 | NOT RUN |

不能把 API 探针列为业务修复通过；当前没有安全 GREEN。没有重跑正式 pytest、EE01、static_only 或 GUI 矩阵。

## 9. 精确施工范围请求

建议总控只批准以下两处产品改动。FIX02 原始范围申请中的 CreateFile3-first / 不共享 delete 只是较早的候选，不再是推荐方案；按本文件第11节的逐级句柄相对打开方案复核。

| 文件 | 限定责任 |
|---|---|
| src/super_brain/file_operations.py | 提供 Windows 受限目录句柄打开、身份核验与同句柄枚举原语；将 search_directory 根目录及递归子目录切至原语；保持原筛选、授权、分页、取消、排序及返回合同。此项是冻结 V1 单文件例外请求，不得隐含扩大。 |
| v2/app/domain/readonly_file_rename_preview.py | 用同一原语替代路径式检查/枚举，保持纯内存只读预览、撤权与5分钟生命周期。 |

明确不申请修改 tasking.py、file_search.py、main.py、V1 数据库/schema、其他 V1 文件、正式测试、Pin、runner、安全插件或批准节点。不引入第三方依赖或新 runtime。

只有这两条业务路径共用并通过相同安全原语后，才进入 D2、递归搜索及其关联测试。若总控不批准冻结 V1 文件范围例外，维持两个路径的 TOCTOU 风险开放，不实施预览-only 半修复。

## 10. 下一阶段准入门槛

取得精确源码范围裁决后，先提交实现候选，再按正式测试授权执行。候选不得绕过 EE01。GREEN 必须记录授权身份、每级父/子 HANDLE 的 FileId、目录枚举调用所用 HANDLE 的 FileId、枚举结果来源、撤权水位、错误/取消和所有 CloseHandle 结果。路径替换夹具必须在“授权检查后、句柄打开前”和“枚举开始前”两个同步点注入；未经授权目录名称不得进入任何枚举结果缓冲，不只是不进入 UI。

当前阶段结束点：技术研究及精确单文件范围理由归档，等待总控裁决。保持 DEF-08 PARTIAL、TOCTOU01 OPEN；不宣称修复，不进行原生最终验收。

## 11. SUPPLEMENT01 路线裁决与精确例外申请

本节是本报告的最新技术路线，并取代旧范围申请包中“CreateFile3 为优先实现”及“通过拒绝 delete sharing 阻止目录改名”的初步建议。CreateFile3 保留为能力备选；它要求 Windows 11 24H2 或更高版本，不能单独满足旧版兼容目标。短时句柄允许通常的 read/write/delete sharing；安全边界来自已打开对象的完整身份及同句柄枚举，而非长时间锁住目录。

### 11.1 建议实现合同

1. 只在 Windows 本地卷、API 与文件系统能力均已实际探测通过的情况下启用。先打开本地卷根目录句柄，再将授权目录路径拆成规范化单一组件；每次只以已核验父目录 HANDLE 为 `RootDirectory` 相对打开一个组件。第一版拒绝 UNC/SMB、设备命名空间、替代驱动器、卷挂载点穿越及其他身份无法稳定映射的形式。
2. 首选逐组件 `NtCreateFile` + `OBJ_DONT_REPARSE`。只有经明确能力探针确认该 flag 不受支持时，才允许使用逐组件 fallback：`FILE_OPEN_REPARSE_POINT` 打开末级对象，然后从返回句柄查询并拒绝 reparse 属性。fallback 一次只接受 basename；任何未知/访问拒绝/共享冲突/其他失败均不得误判成“不支持 flag”并降级。
3. 每级目录句柄查询 `FILE_ID_INFO`，并与目录项身份及既有授权 `DirectoryIdentity(st_dev, st_ino)` 对账。现有 NTFS 样本只证明 volume serial → `st_dev`、FILE_ID_128 低64位 → `st_ino`、高64位为零。非零高64位、身份查询不支持、provider 身份不可信、卷序列或文件 ID 无法精确表示时 fail-closed；不截断、不按名字/时间戳替代、不改 schema。
4. 以已核验的目录 HANDLE 调用句柄相对目录枚举（首选 `FileIdExtdDirectoryRestartInfo` / 对应完整 FileId 的目录信息类）。每个目录项的名称、属性及 128 位身份从该句柄的枚举记录取得。递归子目录须从同一父句柄逐组件相对打开并核对枚举记录 FileId；禁止拼绝对路径后调用 `scandir/stat/lstat/DirEntry.stat` 获取子项元数据。任何必需能力不支持时，不回退至路径枚举。
5. 在已打开及枚举之后复核权限授权状态和授权身份水位。若目录路径重新安全解析后身份已改变，或授权被撤销，则丢弃全部结果。实际枚举始终来自先前核验的对象 HANDLE；后置复核仅为纵深保护，不能替代句柄安全。
6. 句柄仅在一次同步枚举期间短时持有并在所有退出路径关闭。允许常规 share flags，避免长期阻挡用户重命名/删除；并发改名/移除时，打开句柄仍指向原对象，最终路径绑定复核不一致则不发布结果。不自动重试 `SHARING_VIOLATION`、`ACCESS_DENIED`、`SQLITE_BUSY` 类比错误、未知 API 状态或关闭异常。
7. 目录枚举不是原子快照。沿用现有一致性检查；发现目录内容或身份变化即终止并要求重新预览/搜索。禁止将不同时间点结果合并后标成已核验快照。
8. 继续保持只读：不读正文、不写库、不创建任务/计划、不创建/移动/修改/删除真实文件。预览仍遵守五分钟有效期及取消清理。

### 11.2 本机身份与句柄探针边界

本机新增的第二次合成探针记录在 `evidence/windows_handle_identity_probe.json`。其 SHA-256 为 `2f4f9004ade4e627639a475235f023b73da98bc00583480a989008f0d07c1716`，脚本 SHA-256 为 `deac2ae49af6eef657a28ad0067d989e8efd2636d537dde2d4925f6c2f0a64c4`。这次样本上两个句柄关闭均返回成功；目录句柄所枚举条目的 16 字节 ID 与单组件相对打开所得文件句柄 ID 相同。完整运行数据见该 JSON。

该实验不含 junction、符号链接或竞态注入，不能证明重解析点拒绝、逐级 walk 的抗替换性、旧版 fallback 或所有文件系统的身份映射。它是 API 可行性/对象 ID 对照探针，不是产品测试或安全 GREEN。

### 11.3 需要总控批准的精确源码范围

请求只批准以下两文件，且将第一项明确作为一次冻结 V1 单文件范围例外：

| 文件 | 限定责任 |
|---|---|
| `src/super_brain/file_operations.py` | 增加 Windows 逐级句柄相对打开、完整身份核验及同句柄枚举原语；将 `search_directory()` 的根及递归目录接入该原语，保持筛选、授权、分页、取消、排序及现有返回合同。不得触及其他 V1 文件。 |
| `v2/app/domain/readonly_file_rename_preview.py` | 使用上述同一原语完成授权目录只读名称预览、冲突检查与身份复核；保持纯内存、零正文读取、零写库、零执行任务、撤权丢弃及五分钟生命周期。 |

不申请修改 `v2/app/domain/file_search.py`、`src/super_brain/tasking.py`、`main.py`、数据库/schema、Python 测试、Pin、runner、安全插件、批准节点或其他任何文件；不引入第三方依赖或新 runtime。正式搜索调用链已经经 V2 服务委托到冻结 V1 `search_directory()`，因此不修改这一路径就无法闭合共同竞态；只修预览会保留正式搜索已确认的越权枚举。

### 11.4 获批后必须独立通过的验证

- 两条既有 RED 均保留；在“授权身份读取后/安全根句柄打开前”和“已开根目录/实际枚举前”同步注入替换，证明实际目录枚举 HANDLE 的 FileId 与授权身份一致，或在首次不匹配时拒绝，且未授权目标名称未进入任何目录项缓冲。
- 根、中间组件、授权目标及递归子目录的替换/reparse 测试；真实 NTFS junction、文件和目录符号链接仍按环境可用性单独标记。
- 每项记录父/子 HANDLE 的 FileId、枚举使用 HANDLE 的 FileId、枚举记录来源、权限撤销水位、返回状态及每个 `CloseHandle` 结果。
- 身份映射测试覆盖 volume serial、128 位 ID、字节序及高64位；不匹配/不支持时拒绝。保留旧授权档案兼容性；若无法符合则另行提交 schema/身份范围申请。
- 目录改名/移除共享冲突、取消、异常、枚举中变化及正常关闭；句柄资源为零泄漏，关闭失败不自动重试或清除 UNKNOWN。
- 两条路径都证明零正文读取、零文件变更、零写库、零任务/计划，并回归现有业务筛选/分页/取消及预览冲突合同。

当前不授权实现或执行产品测试。待总控批准上述精确范围并另行给出匹配安全 Pin/测试准入后再进入产品 RED/GREEN；若不批准 V1 例外，则两条受影响路径均保持 OPEN，不做预览单边修复。
