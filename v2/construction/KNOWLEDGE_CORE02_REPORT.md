# 掌灯 V2｜KNOWLEDGE-CORE02 交付报告

日期：2026-11-20
仓库：`w1608489012-star/zhangdeng`
施工分支：`v2-knowledge-core02`
产品基线：`16fbb1c0f934aafc0bfd67d333fe0b95b8b3d495`
施工前分支 HEAD：`91ee29174bba46ff96ee39256f4dde7b54f6ab97`，tree `a39b2c31c2cecd063b043f13712dec23f0aa8e8d`。开工前通过 GitHub 分支 API 核实，HEAD 与任务书提交一致，父提交为产品基线；未覆盖或强推既有内容。

## 交付结论

本批在固定合成目录与临时 SQLite 中完成私人闪记提交恢复保护、私人资源关闭保护、最大规模清空测量，以及资料索引页、目录搜索授权和正文索引授权闭环。索引和既有闪记共享同一隔离私库、`PersonalKnowledgeLabAdapter` owner、V1 `PersonalKnowledgeService` 与受控单 worker；没有另建索引数据库或修改 V1。

业务和安全程序测试为 PASS；真实 Windows 可见窗口、键鼠、DPI 与截图均为 **NOT_RUN**。本批不读取真实私人目录/资料，不接正式数据库，不打开来源文件、不联网、不执行应用或文件写操作。

## 前置整改

| 项目 | 结果 | 实现与证据 | 剩余限制 |
|---|---|---|---|
| PK01-01 删除/清空后回读异常恢复锁 | PASS（隔离 SQLite） | `v2/app/domain/personal_knowledge_lab.py` 在可能提交的写入前保留精确意图与基线；删除/清空调用后任何无法核实的读取/摘要异常进入未知锁，保留恢复锚点，禁止后续变更。`KNOWLEDGE_CORE02_PK01_RED.log` 先复现两种提交后回读故障未锁；最终完整模块及专项 GREEN 见后文。 | 只证明应用控制的临时私库状态机；不承诺多进程 CAS。 |
| PK01-02 私库最后关闭入口、未决保护和 worker 资源排空 | 程序性 PASS；真实退出 NOT_RUN | Adapter 的 `prepare_close/close` 检查草稿、未决写入、在途搜索/索引/清空；bridge 轮询异步清空结果；`main.py` 与 `App.qml` 最终退出路径均调用保护；仍由 worker 使用连接时保留资源，正常关闭在事件循环中排空。`KNOWLEDGE_CORE02_PK01_RED.log` 复现关闭绕过，专项日志与全量回归覆盖修复。 | 真实 GUI 退出、强杀进程、操作系统异常关机与可见资源释放未验。 |
| PK01-03 最大规模笔记清空及线程影响 | 已测量并作最小优化；响应风险保留 | 在同一隔离私库用 500 条笔记、每条 65,536 字节（32,768,000 字节）测量；将实际 V1 `clear_notes` 移入受控单 worker，并在 worker 中再次核验快照。完整实测见 `KNOWLEDGE_CORE02_PERSONAL_KNOWLEDGE_FULL.log`。 | 清空预览需要对内容做一致性快照，当前 owner-thread 约 131 ms，heartbeat 延迟约 131 ms；未声称大规模预览无卡顿。后续可再测更慢磁盘与真实可见界面。 |

## 资料索引功能

- **固定来源和身份：** 只提供本实验预定的 `research`、`briefs`、`empty` 合成目录；注册路径、目录身份及允许范围在调用 V1 前复核，并在隔离数据库中保护固定目录映射。覆盖第二 SQLite 连接替换路径、同名身份/路径复用和链接/身份变化拒绝。真实或任意用户路径不可由 QML 输入。
- **两层授权：** 第一层使用 V1 `TaskService.register_file_directory` 登记 `allow_search=true`，并保持 rename/open 权限关闭；第二层通过 V1 `PersonalKnowledgeService` 用户明确同意后才允许读取正文/建立索引。撤回目录授权与撤回正文同意分别处理，均核验 V1 状态和缓存清理。授权收窄后不自动扩大；恢复需重新显式授权。
- **索引与检索：** 在同一私人库中建立/更新索引，用户可取消构建并看到部分完成/取消；搜索只查当前授权目录。异步结果按目标、授权、代次复核，过期结果不发布。变更授权、目录、页面或新查询会清除不再适用的旧结果。
- **内容与隐私：** 继承 V1 支持的 UTF-8 TXT/MD/CSV、1 MiB 单文件、1000 文件、20 MiB 索引正文、深度 4、5000 项目录项、120 字查询、100 条结果和 240 字摘要边界；不支持格式、编码错误、超限与取消按真实服务结果表达。QML 只接收安全相对名和短摘要，不接收完整绝对路径、完整身份、完整正文或原始异常。来源文件只读，构建/搜索不修改来源。测试用合成隐私标记验证正文、查询词、摘要不进入主任务/审计/诊断/普通日志。
- **启用边界：** 仅显式 `--dev-isolated-db --dev-knowledge-lab` 可用；其他模式保持禁用。未接入剪贴板、云端、网络、真实资料迁移、来源打开、AI 或技能模板。

## RED → GREEN 与自动化证据

前置失败复现 `v2/app/evidence/KNOWLEDGE_CORE02_PK01_RED.log` 首段为 **4 failed**：删除/清空提交后回读异常未建立恢复锁、关闭未保护在途 worker、关闭清除了未解决写入锚点。GREEN 由相同回归断言和最终完整模块验证；不得以初始 RED 文件后续其它命令的输出覆盖首段失败事实。

| 运行范围 | 结果 | 证据 |
|---|---|---|
| 私人知识域及 QML 完整定向模块 | **36 passed, 1 skipped** | `KNOWLEDGE_CORE02_PERSONAL_KNOWLEDGE_FULL.log`。包含闪记、PK01、索引、授权、路径替换、来源不变、取消/陈旧结果及 UI 装配。 |
| 双层授权与索引定向 | **8 passed** | `KNOWLEDGE_CORE02_PK01_INDEX_GREEN_TARGETED.log` |
| 生命周期与最大规模测量定向 | **9 passed** | `KNOWLEDGE_CORE02_PK01_LIFECYCLE_GREEN_TARGETED.log` |
| 异步清空及 Bridge 结果回读 | **4 passed** | `KNOWLEDGE_CORE02_PK01_CLEAR_ASYNC_GREEN.log` |
| V2 显式白名单全量 | **437 passed, 7 skipped, 0 failed**；共收集 444 项 | `KNOWLEDGE_CORE02_V2_COLLECT.log`、`KNOWLEDGE_CORE02_V2_FULL.log`。33 个 V2 测试模块名单见安全清单。 |
| 指定 V1 安全回归白名单 | **272 passed, 5 skipped, 0 failed** | `KNOWLEDGE_CORE02_V1_REGRESSION_COLLECT_SAFE.log`、`KNOWLEDGE_CORE02_V1_REGRESSION.log`。包括 13 个审核模块及导航模块仅允许的 18 个节点；从导航模块显式排除 4 个创建 Tk 窗口的测试函数（历史收集为 7 个参数实例）。 |
| V09 专项白名单 | **50 passed, 30 skipped, 0 failed** | `KNOWLEDGE_CORE02_V09_REGRESSION.log`；只运行 manifest 指定的 11 个历史实验模块。30 个 skip 是 POSIX-only 文件/日志实验及非 Windows 专项，不表述为通过。 |

V2 的 7 项 skip 是 Windows 策略不允许创建合成 hard-link/symlink 的夹具（APP、DEVICE、FILE、KNOWLEDGE 测试）；V1 的 5 项是两项进程时区限制、两项延期 Windows 原生行为、一个合成 symlink 受限；V09 的 30 项为 POSIX-only 用例及平台分类。具体 pytest 原因保存在对应日志中。历史 `V03B` 八项仍为 `UNRESOLVED`，本批没有执行真实重命名。

前序任务记录的 V2 基线为 425 PASS/7 SKIP；本批显式相同 33 模块白名单收集 444 项并得到 437 PASS/7 SKIP，新增测试后净增 12 个通过项，skip 数保持 7。此计数与历史应用 102/107 定向范围差异分别核对，不将既有 GUI 未验项目折算为通过。

### 测试安全门与执行来源

遵守 TK-INCIDENT-01：先审阅测试调用链、收集清单，再执行白名单。清单和 fail-fast 插件分别为 `KNOWLEDGE_CORE02_TEST_SAFETY_MANIFEST.md` 与 `knowledge_core02_test_safety.py`。所有 pytest 由 Python 3.12.4、pytest 7.4.4、PySide6 6.8.3 的本机环境执行；设置 `QT_QPA_PLATFORM=offscreen`，不设置 `QT_QUICK_BACKEND` 或 `PYTHONUTF8`。插件阻止 Tk/Toplevel、shell、网络、应用启动与未审查子进程；仅放行已审阅的 Python `-c` 检查及 V09 自有临时目录 probe。Offscreen QML 只作程序性装配/状态检查，不算 Rendering。

V2 白名单 33 模块、V1 13 模块与 18 个允许的导航测试节点、V09 11 模块及完整排除项均可在安全清单和收集日志复核。安全守卫的早期适配诊断记录为 `KNOWLEDGE_CORE02_*_DIAGNOSTIC.log`，不是产品回归结果；最终产品回归采用已修复的 guard 环境并有全量 GREEN 日志。`KNOWLEDGE_CORE02_V2_SUBPROCESS_IMPORT_GREEN.log` 记录此前唯一一个继承环境的子进程导入问题修正后单项通过。

一份早期 Windows shell-guard 调试原文含本机临时路径、环境值、运行时地址及私有诊断标记，因此未上传原文；`KNOWLEDGE_CORE02_V1_REGRESSION_SHELL_GUARD_DIAGNOSTIC.log` 保留了脱敏后的 20 个节点名、共同拦截原因和 exit code 1。该调试失败属于守卫调用 `platform.system` 的兼容问题，未允许 shell 子进程执行；最终 V1 白名单回归结果以其后通过的正式日志为准。

### 性能与资源观测

在当前 Windows/Python 测试环境、固定合成数据、非可见 GUI 条件下：

| 操作 | 观测 | 限制 |
|---|---|---|
| 500 条清空快照/准备 | 约 131.014 ms；owner-thread heartbeat 延迟约 131.043 ms | 可能可感知；当前只把清空执行挪到 worker，准备快照仍同步。 |
| 清空确认提交 | 约 19.301 ms；heartbeat 延迟约 19.373 ms | worker 操作与完成回读约 439.837 ms；结果只有核验后才报告完成。 |
| 固定小型索引夹具 | 6 个合成文件、270 bytes：build 约 618.542 ms；search 约 188.908 ms；索引 4 条且状态 incomplete | 包含预期的非法编码样例，仅是 smoke 夹具，不是 1000 文件/20 MiB 上限压测。 |
| 索引取消 | cancel 请求约 0.006 ms；测试释放 worker 后至 drain 约 76.362 ms | 请求很快不等于实际停止瞬间完成；QML 表达等待/部分结果。 |
| 32 MiB 笔记搜索对照 | worker 约 83.82 ms；Python tracemalloc 峰值约 32,975,839 bytes | 非进程 RSS、非索引内存上界；与文件索引容量无关。 |
| 关闭 | close guard 约 0.013 ms；最终 owner close 约 0.028 ms | 只测本地合成 worker 生命周期，不覆盖 GUI/系统退出路径。 |

汇总自 `KNOWLEDGE_CORE02_PERSONAL_KNOWLEDGE_FULL.log`；不外推为正式产品性能。清空快照 131 ms 是主要残留的线程响应风险。索引容量上限下的构建和内存尚未测满量。

## 应用回归 102 / 107 项范围差异

`KNOWLEDGE_CORE01_APP_REGRESSION.log` 保存 102 passed/2 skipped；历史 `APP_CORE_CLOSURE01_APP01_04_SANITIZED.log` 保存 107 passed/2 skipped。两者计数差异为五个窗口切换 QML 用例，均未出现在 102 项日志：路径刷新与只读工作空间视图、固定替身和审计历史、确认/取消无写入、Esc 取消无事实写入、两种逻辑尺寸程序检查。逐项清单及日志行证据见 `v2/app/evidence/KNOWLEDGE_CORE02_APP_SCOPE_RECONCILIATION.md`。此对照仅解释收集范围，不能冲销任何真实 GUI 未验项目。

## 43 项稳定 UI 与三份覆盖台账

已更新：

- `v2/verification/V2_COVERAGE01_43_UI_MATRIX.md`：稳定 ID 1—43 保留且唯一；#18 更新为闪记与合成索引部分实现；#19 为“已实现待验（只覆盖固定合成资料）”。
- `v2/verification/V2_COVERAGE01_FUNCTION_LEDGER.md`：追加 PK01 前置、索引、安全清单及 MMLR 证据；保留真实窗口 NOT_RUN 和多进程限制。
- `v2/verification/V2_COVERAGE01_GAPS_AND_MMLR_ROADMAP.md`：更新资料索引路线、性能/渲染限制和既有下一阶段责任；不启动个人技能批次。

矩阵来源仍为 43 项原始 ID 对照，不将 #18 完整资料库、#20—22 技能项或其他 UI 责任计作已完成。V03B `UNRESOLVED`，FILE-CORE03 `LOCKED`；此前 UAT、设备/应用遗留状态原样保留。

## MMLR 结论

- **Model — PASS（隔离范围）：** 复用 V1 私人库、TaskService 文件授权和 PersonalKnowledgeService；双层授权分离；严格绑定固定目录和身份；读/写使用一个 owner 与受控 worker；未知写入和关闭有保护。外部任意进程同时换路径的所有竞态没有被证明。
- **Material — PARTIAL：** 同页闪记/索引标签、目录/授权/索引状态与错误反馈已接入并由 offscreen QML 测试。人工界面、视觉路线 A/B/C/R 未验/未裁决。
- **Lighting — PASS（程序状态）：** 无授权、权限变化、建索引、部分、取消、未命中、失效、未知、撤权和缓存清理有分离结果。没有根据自动化结果宣布用户实际看到了这些状态。
- **Rendering — NOT_RUN：** 未获可见桌面授权，本批未启动可见窗口、未控制鼠标键盘、未截图、未测真实 DPI 或窗口尺寸。

## 留存风险与明确未完成

1. #19 只针对固定合成资料；真实私人目录、正式私库、跨重启迁移、云端、剪贴板与来源打开均未实现/未测试。
2. V1 API 无跨进程 expected-version/CAS；受控 owner 外的并发写、V1 读取进行中的恶意路径竞态没有被本批覆盖。无法复核时 adapter 采用 fail-closed。
3. 大规模清空预览的 owner-thread 同步快照约 131 ms 仍可能可见；更慢磁盘、实际 GUI 延迟和最大索引容量性能未验证。
4. 可见窗口、焦点、滚动、900×650 / 1366×768、真实 DPI、正常关闭资源清理 `NOT_RUN`。离屏测试仅为程序性证据。
5. Windows hard-link/symlink 夹具限制造成的 skip 按原状态保留；V03B 八项原生重命名仍 `UNRESOLVED`，FILE-CORE03 仍 `LOCKED`。

## 源码、测试和远端核对

运行环境没有 Git 元数据，因而没有声称完成原生 `git fetch/clone`、`git status` 或 `git diff --check`。本地对已修改文本运行了空白检查，Python `compileall` 与 43 个稳定 ID 检查在本批最终检查中留证。来源、运行模块及 QML 与最终提交对应关系以 `v2/app/evidence/KNOWLEDGE_CORE02_SOURCE_PROVENANCE.txt` 的本地 SHA-256/Git blob 计算和 GitHub 远端 blob 复核为准。

提交从远端任务书 HEAD `91ee29174bba46ff96ee39256f4dde7b54f6ab97` 快进更新；不合并其他分支、不修改 V1、不合并 main、不发布。推送后实际远端 ref、commit tree 与关键 blob 会再次读取核对，**本报告交付所对应的远端完整 SHA 在最终交付回复中列明**。
