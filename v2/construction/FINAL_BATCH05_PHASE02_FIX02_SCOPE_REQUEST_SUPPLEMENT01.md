# FINAL-BATCH05-PHASE02-FIX02｜TOCTOU 句柄安全精确范围申请

状态：**等待总控批准；不授权产品施工或测试。**

## 基线

- 分支：`v2-final-batch05-layout-redesign-implement01`
- 申请前产品基线：`6df82de832fc7536103d9de24bfb68449fb1bddd`
- 本次文档提交前 HEAD：`a3818c712256a7bc7236a4d2ae08a6856a820ef6`
- 句柄路线评估：[`FINAL_BATCH05_FULL_PRODUCT_INTEGRATION_PHASE02_FIX02_SUPPLEMENT01.md`](FINAL_BATCH05_FULL_PRODUCT_INTEGRATION_PHASE02_FIX02_SUPPLEMENT01.md)

## 裁决请求

只批准下列两处产品文件变更，并将第一项明确登记为一次冻结 V1 单文件范围例外：

| 文件 | 请求限定 |
|---|---|
| `src/super_brain/file_operations.py` | 新增 Windows 受限目录句柄原语：逐组件相对打开、完整身份核验、从已核验目录句柄枚举；将现有 `search_directory()` 根目录和递归子目录接入该原语，同时保留其筛选、授权、分页、取消、排序和返回合同。不得改动其他 V1 文件。 |
| `v2/app/domain/readonly_file_rename_preview.py` | 复用同一原语完成获准目录的只读名称枚举、冲突预览和身份复核；保持内存结果、撤权丢弃、五分钟有效期、零文件变更、零正文读取、零数据库写入、零执行任务/计划。 |

## 技术护栏

1. 从受信卷根句柄出发，路径规范化后每次仅处理一个组件，以已核验父目录 HANDLE 作为 `RootDirectory`。拒绝 `.`、`..`、分隔符、冒号、设备/UNC 路径以及身份能力未验证的卷种类。
2. 优先逐组件 `NtCreateFile` + `OBJ_DONT_REPARSE`。仅在隔离能力探针确证该标志不受支持时，使用一次一个 basename 的 `FILE_OPEN_REPARSE_POINT` fallback，并从返回 HANDLE 检查 reparse 属性。其他失败不得触发 fallback。
3. 从 HANDLE 取得卷序列号和完整 `FILE_ID_128`；仅在能无损映射既有 `DirectoryIdentity(st_dev, st_ino)` 时继续。高64位非零、文件系统/API 不支持或身份不一致一律 fail-closed，不改 schema、不以名称或时间戳替代。
4. 目录枚举直接使用已核验目录 HANDLE；递归子目录从同一父 HANDLE 相对打开并核对完整 ID。禁止路径式 `scandir/stat/lstat/DirEntry.stat` 作为安全枚举或子项元数据来源。
5. 保留并加强操作前后权限撤销与授权身份核验；结果仅来自已验证句柄。路径绑定或撤权变化时丢弃全部结果。短时持有句柄、正常共享读/写/删除，不以长期锁定用户目录代替身份安全。
6. 对不支持或未知的 Windows 版本、文件系统、句柄信息类、身份格式及错误状态明确拒绝，不回退到路径枚举；所有句柄在取消、拒绝及异常路径均关闭，不自动重试或吞掉 UNKNOWN。

## 明确不在本申请内

不修改 `v2/app/domain/file_search.py`、`src/super_brain/tasking.py`、`v2/app/main.py`、V1 其他文件、SQL/schema、正式测试、Pin、runner、安全插件或批准节点；不引入第三方依赖或新 runtime；不执行真实搜索/目标应用/工作流；不实际重命名文件；不解除 `FILE-CORE03 LOCKED`。

## 原因与阻断说明

已核验 V2 正式搜索委托到冻结 V1 `search_directory()`；独立合成复演确认两条路径都存在检查后再次按路径打开目录的窗口。若不允许改动上述 V1 共享实现，正式搜索风险无法闭合；只修复 V2 预览将留下同类已确认问题。因此请求共同使用单一句柄安全原语，避免预览单边修复。

此前范围申请中“CreateFile3-first”及“不共享 delete 阻止改名”的初步建议被 FIX02-SUPPLEMENT01 取代。新路线优先考虑兼容性更广的逐级句柄相对打开，CreateFile3 仅作为能力备选；目录句柄仅短时持有，允许正常共享行为，安全性来自对象身份与同句柄枚举。

## 获批后门禁

本申请本身不授权测试。实施候选须先经相应安全增量复审及精确 Pin/测试准入，再按获批正式 EE01 路径验证。GREEN 必须证明实际枚举 HANDLE 的身份与授权对象一致，且未授权名称未进入任何枚举缓冲；仅 UI 无泄漏或后置拒绝不构成通过。真实符号链接/junction 按本机能力单独记录；环境不支持时保持 `ENV-BLOCKED`。
