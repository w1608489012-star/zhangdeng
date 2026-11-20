# KNOWLEDGE-CORE02-FIX01-CLOSURE01 收尾报告

日期：2026-11-20  
仓库：`w1608489012-star/zhangdeng`  
分支：`v2-knowledge-core02-fix01`  
施工基线：`0cd763b560df256445af2ee8a3f57f65d5a19517`（开工时 GitHub API 比较结果：`identical`）

## 结果

| 项目 | 结果 | 证据与范围 |
|---|---|---|
| C01：第一层目录权限调整与正文同意 | **PASS** | 真实 V1 `register_file_directory()` / `index_status()` 与隔离 SQLite。收窄后 consent 行保留、递归范围归零、超范围嵌套缓存清零；V1 将状态回读为 `incomplete`，仍有正文同意，不再进入未知锁。重新扩展不会复活旧递归同意；显式重新同意后可恢复递归范围；重复登记后 V1 再收窄范围和清理嵌套缓存，操作保持已核验。 |
| C02：授权周期与异步搜索发布 | **PASS** | V1 worker 已返回真实合成命中后，测试在 owner 发布前撤销同意、清缓存并重新同意。SQLite 实际回读为 consent `never`、缓存 0 行；旧 Future 被拒绝，结果列表为空且正文授权关闭。另验证缓存计数相同的撤销/重新同意也使旧确认失效，V1 `enable_indexing()` 未被旧 token 调用。 |
| C03：旧确认不干扰新确认 | **PASS** | 确认 A 取消并替换为 B 后，迟到的 A 确认及取消均无业务副作用；B 保留并可准确消费一次。 |
| 未知状态恢复保护 | **PASS** | 原对象锁、未核验 worker 关闭保护、仅经确认的缓存清理重试共 3 项定向回归通过。 |
| QML 程序交互 | **PASS（offscreen）** | 真实 QML/Bridge 捕获并提交确认令牌，覆盖目录范围调整、授权周期变化时丢弃旧结果、迟到对话框回调保留 B。此项是程序性 offscreen 证据，不是 Windows 可见窗口验收。 |
| Windows 可见 GUI | **NOT_RUN** | 本任务明确禁止可见窗口和桌面操作；未截图、未进行人工交互验收。 |

## 最小修复

1. `v2/app/domain/personal_knowledge_lab.py::_index_facts()` 现在将实际 V1 搜索授权、递归权限、正文 consent 行、目录身份、同意范围和嵌套缓存一起回读。有效范围被 V1 收窄且缓存清理完成时，保留的正文同意被如实显示；身份不符、范围越权或缓存超界仍 fail-closed。
2. 搜索与待确认操作在短窗口内持有只读 SQLite 连接并观察 `PRAGMA data_version`。搜索发布前再次核对变更计数和授权事实；授权数据库在 worker 返回后发生任何提交时，旧命中不发布。确认 A/B 也受同样的变化观察。观察连接不建立长事务、不改变数据库 schema；这不是任意多进程 CAS 或持续监控保证。
3. `_consume_index_intent()` 对不匹配的旧 token 或错误操作类型不再清除当前 intent；只对当前 token 自身过期、对象改变或授权事实变化执行失效清理。
4. 未修改 V1 `main`、`src/` 或原有 V1 测试。基线三份 V1 源文件的本地 Git blob 与远端基线一致：`personal_knowledge.py` `a9b897943f7c4699488f6b73b3b0540796e7a756`、`storage.py` `f2059fb42f237fe77f6dd24306159af946e91c25`、`tasking.py` `90cfd8ab2158d5683dde5030ac4d72e812446816`。

## RED → GREEN 与回归

- 7 项 C01–C03 域及 QML 测试先在修复前 7/7 失败，分别复现正文同意误入未知、旧搜索结果发布、授权周期无法区分、旧 token 清除新 token，以及对应的 QML 状态问题。修复后对最终源码重跑：**7 passed / 0 failed，14.60s**。
- 知识域：**62 collected；61 passed、1 skipped，36.50s**。
- V2 全量：按安全清单明确列出的 36 个测试模块，**479 collected；472 passed、7 skipped，229.85s**。
- 应用体系安全回归：**104 collected；102 passed、2 skipped，59.85s**。
- V1 安全白名单：**277 collected；272 passed、5 skipped，45.12s**。
- V09 指定 11 个模块：**80 collected；50 passed、30 skipped，0.48s**。
- 未知状态专项：**3 passed / 0 failed**；`python -m compileall -q v2/app`：**PASS**。
- 43 项稳定 UI ID 核对：**43 行、43 唯一，精确为 1–43，PASS**。三个覆盖台账仅更新 #18/#19 证据与计数，没有增加、删除或重编号责任。
- 修改源码与台账整文件空白检查：**PASS**。`git diff --check`：**BLOCKED**，因为当前导出工作目录没有 `.git`；未将手工空白检查冒称为 Git diff 检查。

跳过原因保持原样：V2 中 Windows 策略/环境不允许合成硬链接或符号链接；知识模块有 1 项硬链接夹具不可用；应用安全有 2 项合成链接夹具被策略拒绝；V1 包含时区设置、链接创建限制及明确延期的 Windows 原生 API 项；V09 的 POSIX-only 文件/崩溃实验按既有平台契约跳过。详细历史原因见 `KNOWLEDGE_CORE02_FIX01_V2_SKIP_REASONS.log`、`KNOWLEDGE_CORE02_FIX01_APP_SECURITY_SKIP_REASONS.log`、`KNOWLEDGE_CORE02_FIX01_V1_SAFE_SKIP_REASONS.log`、`KNOWLEDGE_CORE02_FIX01_V09_SAFE_SKIP_REASONS.log`。

## 安全清单与异常证据

所有最终测试均经 `knowledge_core02_test_safety`、offscreen Qt 与显式节点/模块白名单执行，仅使用固定合成目录、临时隔离 SQLite 和 V1 真实服务；未访问真实私人资料、正式数据库、剪贴板、网络或任意外部目录。

保留的真实执行记录包括：

- 最终 RED/GREEN：`v2/app/evidence/KNOWLEDGE_CORE02_FIX01_CLOSURE01_RED_UTF8.log`、`KNOWLEDGE_CORE02_FIX01_CLOSURE01_GREEN.log` 及相应 collection 日志。
- 定向未知状态、知识域、V2 全量、应用安全、V1 白名单、V09 和 compileall 日志：同目录下的 `KNOWLEDGE_CORE02_FIX01_CLOSURE01_*` 文件。
- 一次 QML 构建 worker smoke 尝试停在 Windows `ctypes.WinDLL("kernel32")` 路径身份检查处；证据保存在 `KNOWLEDGE_CORE02_FIX01_CLOSURE01_QML_C01_DIAGNOSTIC_FAIL2.log`。V1 未修改。该 QML 用例改为通过真实 V1 服务同步准备合成索引，再由真实 QML 对话框覆盖本批授权回调；域测试和 V2 全量另行覆盖适配器构建路径。
- V1 首次白名单执行误带入了原安全清单明确排除的 7 个 Tk 节点。安全插件在 `tk.Tk()` 创建前阻止全部 7 项，未出现可见窗口；证据保留于 `KNOWLEDGE_CORE02_FIX01_CLOSURE01_V1_SCOPE_BLOCKED_ATTEMPT.log`。随后只运行排除四个指定 Tk 函数后的 277 个节点，结果如上。
- 首次正确范围的 collection 工作目录错误、恢复专项拼写错误均只在收集阶段失败，没有测试被执行；对应日志保留供审查。

## MMLR 与剩余边界

- **Model：PASS（隔离范围）**——V1 consent 与权限、缓存事实相互核对，授权周期和 token 身份有只读变更证据；不证明任意外部进程并发的 CAS。
- **Material：PARTIAL**——沿用现有 QML 页面及对话框，不重设计；有 offscreen 程序交互证据，没有人工视觉验收。
- **Lighting：PASS（程序证据）**——未知范围、授权变化、旧结果拒绝及旧回调隔离均有测试。
- **Rendering：NOT_RUN**——没有启动可见窗口、截图、鼠标键盘操作或 DPI 测量。

仍未验证：正式私人资料、生产数据库、任意多进程写入/CAS、异常强制结束后的持久恢复、可见 GUI 交互。V03B 继续 `UNRESOLVED`，FILE-CORE03 继续 `LOCKED`。不合并、不发布、不进入 FIX02 或新功能批次。

## 远端交付身份

基线分支在开工时与指定 SHA 一致。当前环境导出目录不是原生 Git checkout；`git diff --check` 因无 `.git` 已明确标为 BLOCKED。源码、报告、台账及测试证据通过已授权 GitHub 接口提交到原独立分支。远端提交完整 SHA 与 tree SHA 在最终推送并重新读取 ref/commit 后由交付回执列明；Git commit/tree 无法在其自身所含报告中无循环地记录自身哈希。
