# KNOWLEDGE-CORE02-FIX01 交付报告

日期：2026-11-20  
仓库：`w1608489012-star/zhangdeng`  
施工分支：`v2-knowledge-core02-fix01`  
任务书提交：`7f58a3003c5bddb1d17203fa2530feed83cb8a87`  
产品基线：`e651cb50732f6d5853460d2c317e93c81cadd17b`  
任务书开工核对：分支 ref 起始 HEAD 为 `7f58a3003c5bddb1d17203fa2530feed83cb8a87`，父提交为产品基线，任务书提交树 `84e3482c74b5b6cf36acb5132f6d5444160328b5`。

## 范围与结果

本批只修复已有私人闪记与固定合成目录索引的共享身份、授权复核、确认和未决状态；未新增个人资料功能。测试使用隔离 SQLite、固定合成目录与 V1 `PersonalKnowledgeService`。没有访问真实私人资料、真实目录、系统剪贴板、正式数据库或来源文件，也没有启用可见窗口、联网、真实程序或系统操作。

| 项目 | 结果 | 已验证内容 |
|---|---|---|
| PK02-01 共享私人数据库身份 | **PASS（隔离程序范围）** | 闪记与索引先后及交替使用共用同一受控 owner；首次身份登记、数据库替换、路径身份与固定目录 guard 均有合成数据库复现及回归。没有取消身份检查。 |
| PK02-02 授权与异步结果保护 | **PASS（所测状态）** | 在 worker 已返回、界面发布前改变目录搜索授权或正文同意时，结果被阻止发布；复核绑定对象身份和代次。外部进程的持续授权变化监控未建设。 |
| PK02-03 确认机制 | **PASS（域层与 QML 合约）** | 索引建立/更新、授权与撤权使用与操作及对象绑定的一次性 token；旧 token、过期或权限变化不产生批准写入；QML 回调传递捕获的 token。人工鼠标键盘验收未做。 |
| PK02-04 未知状态与恢复保护 | **PASS（隔离程序范围）** | 未决操作保留目标与类型，切换其他目录不能解除；worker 完成但结果未核验时关闭受阻；资源 close 返回拒绝时保留数据库及临时目录；延迟关闭两条路径都检查清理结果。 |
| PK01 直接相关残余 | **PASS / 已有行为核实** | 删除目标内容变化即使摘要相同也会冲突；清空确认使用完整当前快照，变化时不启动清空 worker。证据未支持需扩大重构。 |

## RED → GREEN 证据

- 依据任务书父提交上的源码复现：15 个定向新案例失败、2 个既有保护案例通过，见 `v2/app/evidence/KNOWLEDGE_CORE02_FIX01_RED_TARGETED.log`。其中共享数据库身份专项在基线失败，准确失败为首次索引后 `_db_identity` 未记录；见 `KNOWLEDGE_CORE02_FIX01_RED_PK02_01_DB_IDENTITY.log`。
- 修复后同一 17 个定向案例为 **17 passed**；基线身份专项修复后为 **1 passed**。见 `KNOWLEDGE_CORE02_FIX01_GREEN_TARGETED.log` 与 `KNOWLEDGE_CORE02_FIX01_GREEN_PK02_01_DB_IDENTITY.log`。
- 对 child-process guard 增加严格 `subprocess.run`/`Popen` 关联检查前，新的 guard 测试因缺少一次性运行票据而失败；修复后 guard 用例 **1 passed**，四个已审阅子进程调用者 **4 passed**，guard 模块 **3 passed**。见对应 `KNOWLEDGE_CORE02_FIX01_CHILD_GUARD_*` 与 `KNOWLEDGE_CORE02_FIX01_SAFETY_TESTS.log`。
- 早期一次全量试跑保留了 **456 passed / 7 skipped / 5 failed** 的原始脱敏记录：4 项是 guard 将标准库 `subprocess.run(capture_output=True)` 规范化参数误判成直接 `Popen`，随后以准确的一次性票据规则修复并覆盖；另 1 项是清空预览线程时延断言在该次环境测量为 112.313 ms。断言未被放宽；独立同规模复测为 1 passed，完整最终全量也通过。原记录见 `KNOWLEDGE_CORE02_FIX01_V2_FULL_RED_GUARD_BLOCKED.log`，性能记录见 `KNOWLEDGE_CORE02_FIX01_PK01_PERFORMANCE.log`。
- 另有一次诊断尝试使用 Anaconda Python 解释器加载虚拟环境中的 PySide6，QML 创建阶段发生原生访问冲突；该次未作为测试通过或失败计入。之后统一用现有 V2 虚拟环境 Python 3.12.4 运行，QML 定向诊断与最终全量通过。环境诊断见 `KNOWLEDGE_CORE02_FIX01_KNOWLEDGE_FULL_ANACONDA_QT_CRASH.log`、`KNOWLEDGE_CORE02_FIX01_QML_VENV_DIAGNOSTIC.log`；没有安装依赖。

## 最小修改

- `v2/app/domain/personal_knowledge_lab.py`：修正目录搜索权限与 V1 `file.search` / `filesystem.search` 事实字段匹配；索引状态读取遇到私库路径或身份安全拒绝时表现为阻断状态，避免以通用错误掩盖拒绝。
- `v2/app/personal_knowledge_bridge.py` 与 `v2/app/qml/pages/PersonalKnowledgePage.qml`：通过窄 Bridge 暴露预览与 token 确认接口；QML 捕获打开时的预览/token、离开标签页时失效上下文，并移除直接调用索引 build/revoke 的按钮通路。 `test_qml_smoke.py` 增加禁用实验模式下的索引页/确认控件装载检查。
- `v2/app/workspace_core_bridge.py`、`v2/app/deferred_device_shutdown.py`：资源关闭回调返回 `False` 时不得继续释放 owner 的数据库与临时目录；常规轮询及有界等待都核实关闭结果。
- `v2/app/evidence/knowledge_core02_test_safety.py`：不再按 Python 片段长度或 offscreen 环境放行子进程。只准许精确审阅过的 argv、代码/脚本 SHA-256、解释器、工作目录、环境、超时、捕获配置与 `shell=False`；`subprocess.run` 与其规范化 `Popen` 调用通过线程局部一次性票据绑定。直接、嵌套、参数变化或未审阅调用仍被拒绝。
- `v2/app/tests/test_personal_knowledge_lab.py`、`v2/app/tests/test_knowledge_core02_safety.py`、`v2/app/tests/test_knowledge_core02_qml_contract.py`：新增并保留共享身份、目录保护、发布前权限复核、token 失效、未知操作目标、close 资源所有权以及 guard 回归。QML token 回调契约测试只读取仓库内 QML 文本。
- `test_file_task_history.py`、`test_product_integration.py`、`test_plan_preview.py`：将已审查的固定 `python -c` 子进程改为可信脚本路径，并把 `shell=False`、timeout 与 UTF-8 输出参数写明；对应固定子进程脚本位于 `v2/app/evidence/knowledge_core02_children/`。这些是收紧任务书要求的测试边界，不改变 V1 业务。
- 未修改 V1 `main`、`src/`、既有 V1 测试或业务服务；没有进行视觉改版。

## 安全清单与回归

依据 `v2/app/evidence/KNOWLEDGE_CORE02_FIX01_TEST_SAFETY_MANIFEST.md`，先审查调用链、枚举、收集，再执行明确白名单。发现旧安全清单标题将其逐项列出的 34 个 V2 模块误计为 33 个；FIX01 增加两个经过静态检查的知识测试模块，最后以 36 个显式模块路径重新收集和执行。四个可能创建 Tk 窗口的测试函数及其七个参数实例始终排除；V1 导航模块只指定执行剩余的 18 个节点 ID。offscreen 只用于程序测试，不被视为桌面安全证明或可见验收。

| 测试范围 | 最终结果 | 证据 |
|---|---:|---|
| 知识域测试 | **57 passed, 1 skipped** | `KNOWLEDGE_CORE02_FIX01_KNOWLEDGE_FULL.log` |
| V2 全量，36 个显式模块 | **472 collected；465 passed, 7 skipped** | `KNOWLEDGE_CORE02_FIX01_V2_FULL_COLLECT_FINAL.log`、`KNOWLEDGE_CORE02_FIX01_V2_FULL.log`、`KNOWLEDGE_CORE02_FIX01_V2_SKIP_REASONS.log` |
| 应用权限安全回归 | **102 passed, 2 skipped** | `KNOWLEDGE_CORE02_FIX01_APP_SECURITY.log` |
| 指定 V1 安全白名单 | **272 passed, 5 skipped** | `KNOWLEDGE_CORE02_FIX01_V1_SAFE.log`；七个 Tk 参数实例没有执行 |
| V09 指定 11 模块 | **50 passed, 30 skipped** | `KNOWLEDGE_CORE02_FIX01_V09_SAFE.log`；保留 V09 既有跳过边界 |
| Python 3.12 `compileall` | **PASS，退出码 0** | `KNOWLEDGE_CORE02_FIX01_COMPILEALL.log` |
| 43 项 UI 稳定 ID | **PASS，1–43 完整且唯一** | `V2_COVERAGE01_43_UI_MATRIX.md` 程序检查 |
| `git diff --check` / `git status` | **BLOCKED** | 导出目录没有 `.git`，原生 Git 工作树命令不可运行；未以 API 或其他办法冒称等效通过。记录见 `KNOWLEDGE_CORE02_FIX01_GIT_DIFF_CHECK.log`。 |

七项 V2 skip 都是 Windows 策略不允许建立合成硬链接/符号链接夹具：应用登记中的 hard-link 与 symlink、设备隔离 guard 的 hard-link/file symlink/directory symlink、文件搜索的 symlink、知识私库的 hard-link。知识域单项 skip 同为 Windows 拒绝合成 hard-link。应用安全两项 skip 同为硬链接和符号链接夹具被 Windows 拒绝。V1 五项 skip：两项当前平台不能临时设置进程时区、两项 Windows 原生行为按既定 SOP 延后、以及一项合成符号链接创建被拒。V09 30 项 skip：既有 POSIX-only 文件/崩溃实验在 Windows 不运行；另外 Windows 上不运行其专用于非 Windows 的负向检查。逐项用例、行号与原因分别保留在 `KNOWLEDGE_CORE02_FIX01_V2_SKIP_REASONS.log`、`KNOWLEDGE_CORE02_FIX01_APP_SECURITY_SKIP_REASONS.log`、`KNOWLEDGE_CORE02_FIX01_V1_SAFE_SKIP_REASONS.log`、`KNOWLEDGE_CORE02_FIX01_V09_SAFE_SKIP_REASONS.log`；没有安装组件或修改系统安全策略来消除 skip。

## 性能观察

最大规模清空样例为 500 条合成笔记、32,768,000 字节。FIX01 复测：准备/快照约 103.976 ms、确认提交约 98.588 ms、worker 清理及回读约 474.005 ms；worker 返回 500 条且 owner-thread 归属为真。同步准备阶段仍会短暂占用 owner 线程。本批没有扩大性能整改，也未放宽原 100 ms 断言；此测量不代表索引最大容量性能或真实 UI 响应。

## MMLR 与未完成责任

- **Model — PASS（限定范围）：** 真实 V1 服务接入固定合成目录与隔离 SQLite；对象身份、授权状态、一次性 token、异步结果及未知恢复状态有回归证据。没有证明任意外部进程竞态或跨进程 CAS。
- **Material — PARTIAL：** 复用已有页面、确认对话框与状态组件，QML 合约测试通过；没有重画页面，也没有人工观感验收。
- **Lighting — PASS（程序性）：** 旧结果阻断、确认操作与目标绑定、未知状态保留、拒绝访问与缓存清理区分有程序测试；人工焦点与文案观感未验。
- **Rendering — NOT_RUN：** 按任务书禁用可见 GUI、桌面控制、截图及 DPI 操作；任何 offscreen QML 结果只算程序测试。

保持范围外事项：真实私人资料/目录、多进程 CAS、任意外部授权变更的持续发现、强制终止后的持久恢复、真实窗口/手工键鼠、索引大容量性能均未验证。V1 保持冻结；V03B 继续 `UNRESOLVED`；FILE-CORE03 继续 `LOCKED`。没有开启 FIX02、技能模板或其他施工模块，也没有合并或发布。

## 源码与远端交付

本次代码修改只涉及以下 V2 源码/测试：

- `v2/app/domain/personal_knowledge_lab.py`
- `v2/app/personal_knowledge_bridge.py`
- `v2/app/qml/pages/PersonalKnowledgePage.qml`
- `v2/app/workspace_core_bridge.py`
- `v2/app/deferred_device_shutdown.py`
- `v2/app/evidence/knowledge_core02_test_safety.py`
- `v2/app/evidence/knowledge_core02_children/non_file_mode_import.py`
- `v2/app/evidence/knowledge_core02_children/file_lab_history_bridge.py`
- `v2/app/evidence/knowledge_core02_children/file_lab_adapter_init.py`
- `v2/app/tests/test_file_task_history.py`
- `v2/app/tests/test_plan_preview.py`
- `v2/app/tests/test_product_integration.py`
- `v2/app/tests/test_qml_smoke.py`
- `v2/app/tests/test_personal_knowledge_lab.py`
- `v2/app/tests/test_knowledge_core02_safety.py`
- `v2/app/tests/test_knowledge_core02_qml_contract.py`

另更新 FIX01 安全清单、此报告、三份覆盖台账及本批脱敏测试证据。最终远端完整 SHA 与 tree SHA 以提交后的 GitHub ref/commit/blob 复核结果为准，并在交付回执中逐项列明；本地导出目录不是原生 Git checkout。

运行文件来源与 SHA-256 列于 `v2/app/evidence/KNOWLEDGE_CORE02_FIX01_SOURCE_PROVENANCE.txt`。基线 V1 `personal_knowledge.py`、`storage.py`、`tasking.py` 的本地 Git blob SHA 与 GitHub 基线 blob SHA 完全一致；V1 冻结未变。
