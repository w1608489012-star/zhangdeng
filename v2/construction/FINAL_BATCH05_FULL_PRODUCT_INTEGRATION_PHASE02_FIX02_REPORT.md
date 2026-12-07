# FINAL-BATCH05 FULL PRODUCT INTEGRATION PHASE02 FIX02

## 结论与状态

本地施工候选已形成，提交给 Antigravity 做定向独立复审。此报告不关闭 DEF-08，也不宣称产品已通过安全验收。

- DEF-08：PARTIAL
- DEF-08-TOCTOU01：待独立复审
- DEF-08-SEARCH-TOCTOU01：待独立复审
- FILE-CORE03：LOCKED
- 整体：INTEGRATION BLOCK / NOT RELEASE READY

本轮使用可丢弃合成目录与数据库。未读取真实私人目录或文件正文，未执行重命名，未生成重命名任务或执行计划。

## 精确身份

施工分支：`v2-final-batch05-layout-redesign-implement01`

批准的产品基线：

- Commit：`6df82de832fc7536103d9de24bfb68449fb1bddd`
- Tree：`6b38078f29bf07acd64e25f471dc876ca043e492`
- App Tree：`babee507d04763b0b8a1ad36c2fab4a0f9a50bbe`

本轮产品提交分开保存：

| 提交 | Parent | Tree | 范围 |
|---|---|---|---|
| `e09fe68f56ff21affe69b162f67058fa01d45a51` | `c7b7fc689252180ae86685128f2221b2e68e0fdf` | `1f96dfa01700a65e3d44228b5ae79f1db4677f16` | V1 单文件例外：安全目录枚举原语 |
| `a749c7874e16c64299e981105f4b1996972ca4fe` | `e09fe68f56ff21affe69b162f67058fa01d45a51` | `e60355a7782f0287150d59c8629f9b35c2ff30df` | V2 预览及获准身份接线 |

当前产品候选为 `a749c7874e16c64299e981105f4b1996972ca4fe`，Product Tree `e60355a7782f0287150d59c8629f9b35c2ff30df`，App Tree `b41d203fe8b45640d814d640c810899d5116e994`。文档提交另行记录在最终交付清单中。

本轮产品差异严格限于五个获准文件：

- `src/super_brain/file_operations.py`
- `src/super_brain/permissions.py`
- `src/super_brain/tasking.py`
- `src/super_brain/personal_knowledge.py`
- `v2/app/domain/readonly_file_rename_preview.py`

以上五个文件的 SHA-256 见交付包 `IDENTITY_MANIFEST.json`。没有修改 schema、测试、Pin、runner、安全插件或其他 V1/V2 源码。

## 实现内容

### V1 共享目录安全原语

`file_operations.py` 增加 Windows 句柄安全目录快照与直接子文件身份核验：

1. 仅接受可验证的本地固定卷或可移动卷。以卷根句柄为起点，将句柄最终卷 GUID 与卷挂载点返回的 GUID 对照；拒绝 UNC、网络驱动器、设备路径和不支持的平台。
2. 路径按单一组件逐级打开；每次 `NtCreateFile` 使用已核验父目录句柄作为 `RootDirectory`，不把多组件相对路径交给底层 API。
3. 优先使用 `OBJ_DONT_REPARSE`。只有其精确失败状态为 `STATUS_INVALID_PARAMETER` 时才尝试兼容路径；兼容路径仍为单组件打开，带 `FILE_OPEN_REPARSE_POINT`，并检查返回句柄属性。访问拒绝、共享冲突及其他未知失败不会触发降级。
4. 通过句柄读取 `FILE_ID_INFO` 的 128 位 FileId 与卷序列号；目录 ID 与枚举记录交叉核对。身份保留 Python 任意精度整数，不截断为 64 位；无法取得身份时拒绝。
5. 目录项来自已核验目录句柄的 `GetFileInformationByHandleEx` 枚举缓冲区。文件子项只以 `FILE_READ_ATTRIBUTES | SYNCHRONIZE` 打开，未请求 `FILE_READ_DATA`；元数据通过相对句柄获取，不对枚举项重新执行路径式 `stat`。
6. 递归目录在枚举与打开之间发生身份变化时拒绝访问。活动目录句柄不共享删除权限，短时阻止移动/删除；共享冲突直接失败，不降级共享模式、不重试。所有已拥有句柄均逐项关闭；关闭失败以 `FileHandleReleaseError` 明确失败，并使调用方丢弃结果。
7. 搜索函数对缺失的 `expected_identity` 失败关闭。普通 V1 搜索原有任务、审计、筛选、深度、分页、取消与持久化合同未被改写。

### V2 身份接线与只读预览

- `PermissionService` 在已有搜索授权领取事务中读取已登记的 `directory_identity_json`，无法解析或缺失即拒绝，并把身份放入一次性搜索许可。
- `TaskService` 将许可中的身份传到 V1 安全搜索原语。
- 私人资料索引的搜索路径在既有授权事务中读取身份并传给同一搜索原语。此处只接线搜索枚举身份；私人资料正文读取的既有路径不在本次修改范围，本报告不声称已修复该路径的 TOCTOU。
- 正式重命名预览使用句柄快照枚举目录名；选中文件通过同一授权根句柄相对打开并核验 FileId。它仍只返回内存预览，五分钟有效期、取消、授权撤销及过期清理合同保留。
- 没有调用 `tasks.prepare_file_rename()`，没有新增重命名授权，没有写入可执行任务或持久化执行计划。

### 成熟实现参考

技术阅读及许可记录继承自 [SUPPLEMENT01 技术调研记录](FINAL_BATCH05_FULL_PRODUCT_INTEGRATION_PHASE02_FIX02_SUPPLEMENT01.md)。记录覆盖 Go `os.Root` 与 Windows `at_windows.go`、Go issue #78131、hcsshim `safeopen.go`、Rust cap-std `Dir`、Microsoft `NtCreateFile` / `OBJECT_ATTRIBUTES` / `FILE_ID_INFO` 文档及 GO-2026-4602。调研记录列明可固定的提交、版本、许可证及页面快照限制。本次没有复制或改编外部源码，没有新增依赖或运行时。

## RED 与 GREEN 证据

### 历史 RED（原始证据保留）

原始证据来自总控提供的 FIX02 历史交付包，原包 SHA-256：`4ECEB19C66DD507DEA0DCD9493754E92B4A481887D844EB076C8A7E9B8E8341D`。交付包保留原 JSON、脚本及完整原包路径索引，不覆盖原件。

- 搜索路径 RED：授权身份 inode 为 `36873221949328723`；到 `os.scandir` 时身份已变为 `106960491150283164`；未授权标记 `secret-only-name.txt` 被枚举并作为搜索命中返回。没有读取正文或修改文件。
- 重命名预览 D2 RED：授权/路径检查时 inode 为 `36591746972618067`；到 `os.scandir` 时身份已变为 `106679016173572508`；未授权标记被枚举。之后的后置检查虽拒绝并清空预览，但无法撤销此前已发生的越界枚举。这证明仅凭 UI 无结果或事后拒绝不足以证明授权安全。

### 当前候选隔离探针

`phase02_fix02_followup_candidate2_probe.py/json` 是最后一次当前候选运行及其原始记录。它包含以下观察：

| 场景 | 实际结果 |
|---|---|
| 正常 703 项隔离目录快照（含嵌套目录） | 703 扫描、703 返回、未截断、无错误；每条身份来自句柄枚举/相对句柄打开 |
| 授权根在打开前被替换 | 安全打开以身份不匹配拒绝，枚举函数未调用 |
| 授权根活动句柄期间尝试移动 | Windows 返回 sharing violation（WinError 32），枚举仍绑定原句柄身份 |
| 子目录在枚举与相对打开之间被替换 | FileId 不一致后拒绝；隔离未授权名称未出现在枚举结果；随后记录的目录状态变化也保持失败关闭 |
| 搜索授权在领取前撤销 | 拒绝许可，枚举次数为 0 |
| 搜索成功后撤权再做预览 | `permission_denied`，无预览、无目录枚举 |
| 预览快照后选中文件身份被替换 | 返回 `stale`、清空预览；没有把替代文件呈现为原文件 |
| 正式只读重命名预览 | 合成记录显示预览可用；搜索任务数不变（保留原合法搜索任务）；rename task、执行 plan 及 SQLite `total_changes` 均未变化；合成文件名与哈希未被产品修改 |
| 128 位 FileId 序列化 | 高 64 位非零的合成身份经 JSON 往返后相等 |
| 注入组件句柄关闭失败 | 被提升为 `FileHandleReleaseError`，不返回成功结果 |
| 句柄账本 | 85 个句柄打开、85 个关闭，全部 CloseHandle 成功 |

原始探针与 JSON 记录包含完整事件顺序、身份、错误及句柄账本。探针不是正式 pytest，也不替代 Antigravity 复审。

### 性能与平台观察

- 环境：Windows `10.0.26300`，Python `3.12.4`（Anaconda 发行），D: 为 NTFS。
- 10,000 个合成空文件：创建约 `3.108s`；安全元数据快照 `0.114626s`，返回及扫描 10,000，未截断、无错误。该单机测量仅为观测值，不作为性能 SLA。
- 在专用隔离目录尝试创建符号链接返回 WinError 1314；尝试创建目录联接返回 Access Denied。没有提权、修改 ACL 或启用开发者模式。真实符号链接和 NTFS 联接验收仍为 `ENV-BLOCKED`。
- 当前系统只验证了成功的 `OBJ_DONT_REPARSE` 正常路径。未在旧版 Windows 验证 `STATUS_INVALID_PARAMETER` 兼容分支，也未验证所有 Windows/文件系统版本。未知系统仍应失败关闭；不宣称 Windows 10/11 全版本兼容。
- 本轮没有真实可复验的重解析点夹具，因此重解析拒绝合同仍须由有条件的 Windows 环境补验。

## 业务、权限及资源边界

- 目录授权身份从许可/授权记录传入底层原语；底层打开的根对象 FileId 必须匹配记录，递归子目录 FileId 必须与父句柄枚举记录一致。
- 删除/重命名分享被短时禁止是当前实现的并发安全策略；用户或其他程序若持有冲突句柄，操作失败关闭。没有长期锁定目录，也没有在共享冲突后弱化安全重试。
- 由于现存 `PermissionService`/目录注册验证仍保留既有路径校验，独立复审应继续检查这些预检查与新句柄枚举之间的整体调用合同。本轮能证明的重点是实际枚举及子项元数据不再通过路径重新解析，且实际枚举句柄身份与授权记录一致；不声称抵御具有完全系统权限的恶意进程。
- 现有 `tests/test_v03b.py` 在第 154、166、170、184、190、206 行有六个直接 `search_directory()` 调用未传入新增必需的授权身份。这些调用在本次新安全合同下会失败关闭。该测试文件不在当前批准的 `test_scopes.json` 范围中；本轮未修改测试或批准范围，需在后续测试准入中决定如何以真实隔离目录身份补齐调用参数。
- 五个 `static_only` 继续锁定。没有运行正式 pytest、EE01 或任何 static_only 范围；没有修改 Pin、批准节点、runner 或安全插件。

## Pin 影响与验证清单

按当前 `test_scopes.json` 逐项比对本轮五个源码文件：18 个 approved 范围、共 231 个节点 Pin 消费这些源码身份。没有同步任何 Pin。受影响范围为：

`skill_core01`、`skill_core02`、`skill_visible_fix01`、`function_closure03`、`function_closure04`、`function_closure05`、`product_realuse02`、`product_realuse02_fix01`、`product_realuse03`、`product_realuse04`、`product_realuse05`、`product_realuse06`、`product_realuse07`、`product_realuse08`、`product_realuse12`、`product_realuse13`、`product_realuse14`、`final_batch01`。

本轮执行的检查仅为：

- 五个获准 Python 源文件的内存编译（通过，不生成 pyc）。
- `git diff --check`（通过）。
- 有范围限定的 Windows 合成目录、身份、撤权、预览、句柄关闭与性能探针（具体结果见上文和随包原始证据）。

正式回归：`NOT RUN`，按施工令未获授权。独立设计审查、旧版 Windows 兼容、真实 reparse fixture 也均未完成。

## 交付目录说明

交付包包括本报告、五文件产品差异补丁、产品与报告身份清单、当前候选探针脚本及原始 JSON、性能与环境阻断记录、历史 RED 原始脚本/JSON、SUPPLEMENT01 技术研究记录和 SHA-256 校验清单。最终 ZIP 摘要另由交付回执提供。

## 停止点

现将候选交 Antigravity PHASE02-REVIEW02 定向独立复审。复审前不运行正式 pytest/EE01、不同步 Pin、不扩展源码范围、不关闭 DEF-08；不解除 FILE-CORE03 LOCKED；不推送、合并或发布。
