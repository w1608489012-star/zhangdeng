# 掌灯 V2｜APP-CORE-CLOSURE01 收口报告

日期：2026-11-20
分支：`v2-app-core-closure01`
产品基线：`568e50c72fa58965fe0060734eeb5d605a1fc04e`
任务书提交：`d7cece711980e1c08ad717b8f2d90d59bbe75af0`
任务书基线树：`fc66bb564767dec70f71e176e0edd45c82d3ace3`

## 结论

本批授权范围内的应用登记、启动前预览、固定替身执行和固定窗口切换隔离链完成有限收口。指定缺陷均有基线失败复现及修复后程序测试。测试只使用临时隔离 SQLite、合成目标与固定 Python 替身；没有启动真实程序、扫描/操作真实窗口、访问正式数据库或个人文件。

**本报告不代表真实 GUI 验收。** 任务书明确禁止本批恢复桌面控制或启动可见窗口；Rendering、真实窗口、DPI、人工焦点和外观检查均为 `NOT_RUN`。V03B 八项原生重命名失败仍 `UNRESOLVED`，FILE-CORE03 仍 `LOCKED`。V1 保持冻结，没有合并、发布或架构冻结。

## 基线与来源

GitHub API 在施工开始前核实 `v2-app-core-closure01` 指向任务书提交 `d7cece711980e1c08ad717b8f2d90d59bbe75af0`，其父提交为产品基线，树为 `fc66bb564767dec70f71e176e0edd45c82d3ace3`。推送前再次以 GitHub 分支接口核对，仍在同一 SHA，无漂移。

测试从本机独立干净内容快照运行：`独立干净内容快照（Windows 本地目录）`。最终全量日志中的 `PROVENANCE` 记录逐个列出实际导入的 V1/V2 Python 模块、测试文件、绝对来源和 SHA-256；92 个可读模块均来自该快照。测试结束后已对照施工工作副本，`v2/app` 源码和测试文件逐项 SHA-256 相同。独立 V09 测试来自正确的 V09 实验工程干净副本，未误用根级 V1/V2 回归集合。

`src/` 的 71 个源文件及根目录 `tests/` 的 57 个源文件，与产品基线快照逐项 SHA-256 一致，`APP_CORE_CLOSURE01_V1_FREEZE_CHECK.log` 记为 `PASS`。V1 没有改动。

## 缺陷整改

| 项目 | 状态 | 复现与最小修复 | GREEN 证据 / 边界 |
|---|---|---|---|
| BUG-01 连续窗口切换累计锁定 | PASS | 基线下连续独立成功切换在第二次操作无法确认，复现为固定替身累计调用数被误当成本次调用数。核验改用每次操作前后计数增量，并继续绑定准确任务、完整窗口身份、请求和唯一确认令牌；没有重置累计计数规避重放。 | 三次独立合法切换（同一窗口重复两次后切换不同窗口）、不同令牌/任务、逐次增量 `1,1,1`；成功→V1 门拒绝→成功；旧令牌重放无新增任务或替身调用。见连续切换 RED 与 closure GREEN 日志。 |
| BUG-02 V1 窗口执行门拒绝契约 | PASS | 按 V1 `WindowSwitchService` 实际合同识别 `failed/denied`、执行尝试时间、门拒绝事件及 `execution_gate/denied` 审计；只在精确链成立且本次替身调用增量为零时确认拒绝，其他矛盾继续 `UNKNOWN`。 | 覆盖首次拒绝及成功后的拒绝，两个拒绝均无固定替身调用、无错误恢复锁；恢复技能后新的独立操作可继续。使用真实 V1 任务/权限链，未用 mock 取代 V1 门。 |
| BUG-03a 应用模拟执行明确门拒绝 | PASS | 仅当准确任务的 V1 消费后门拒绝已终止、任务/事件/审计完整一致且替身调用为零，报告已拒绝而非未知；不将其描述为真实启动。 | 定向 RED→GREEN；核对 DB 任务状态、V1 audit 和 substitute call 数；后续独立模拟操作可取消。 |
| BUG-03b 预览异常/取消失败孤儿任务 | PASS | 任务创建前分配并保留本次任务锚点。异常后只读复核准确任务；假取消、取消异常、读回异常或未终止状态都保留恢复锁，不猜最新任务、不丢证据。 | 覆盖 prepare 写入后异常、取消未验证、取消抛错、准确任务读取失败及窗口关闭复核。见基线 RED 和 21 项 GREEN。 |
| 结果写入异常时 running 状态未锁定 | PASS | `verified=True` 不再替代终态核验。`finish_local_operation` 提交前异常并仍为 `running` 时保留精确任务恢复锁；提交后通知异常则需只读回读完整结果事实。 | 独立连接读任务状态、恢复能力、审计缺失情况；不重试替身、不补造结果。 |
| BUG-04 完整身份/快照/审计顺序 | PASS | 窗口任务读回使用有界只读事务快照，绑定完整身份摘要、准确 task ID、V1 request/auth、目标、事件与审计顺序及详细事实；不能唯一归属则降级未知。 | 错误完整身份 RED→GREEN；现有任务重放、取消、授权及工作空间关联回归保留。 |
| BUG-05 第二连接修改路径竞态 | PASS | 普通应用实验与执行实验均在首次 V1 路径读取前安装并核验数据库触发器；完整校验触发器定义、合成目标行、路径与身份白名单。加入目标主键不可变规则。核验失败时拒绝开放服务，不回退到无保护读取。 | 第二 SQLite 连接尝试把目标路径换到合成范围外哨兵时，在 V1 inspect 前获 `IntegrityError`，哨兵未被检查；错误触发器定义被拒绝；同身份再次授权仍可用。测试只创建合成哨兵，不触碰个人文件。 |
| BUG-06 原模拟场景与 UNKNOWN 核验 | PASS | 核验结果类别时保留并检查本次原始合法模拟场景，不把合法 `success` 请求改写为伪造 `unknown` 请求；未知结果仍锁定，不称成功。 | 合成替身抛错后场景仍为原值，结果分类为 unknown；伪造/非法场景继续拒绝。 |
| BUG-07 离页取消结果 | PASS | 离页清理必须同时得到已验证、终态已取消、未尝试执行的准确结果。仅有 `status=cancelled` 不足以解除锁。 | 注入矛盾取消事实（未验证且已尝试）后，准确任务仍处于恢复锁；未创建额外任务。 |
| UI-01 确认令牌轮换及再打开 | PASS（程序性） | 离屏 PySide6/QML 真实装载页面后轮换确认令牌、改变提示并再次打开；确认事件绑定当前令牌，旧事件不能作用于新预览。`pageLoader.onLoaded` 同步应用/窗口页生命周期。 | `test_app_execution_route_and_rotated_confirmation_reopen_with_current_token` 通过。仅是 offscreen QML，不是可见窗口验收。 |
| HYG-01 指定小型问题 | PASS（程序性） | 清除重复历史通知定义；截断/部分枚举提示由真实 bridge notice 驱动；窗口历史只使用用户可读状态；应用页面加载/离页同步 lifecycle；窗口关闭核验后 bridge 发出状态变更。 | 收口测试及 APP01—04/QML 回归通过；不属于全站视觉整改。 |
| EVID-01 计数、源码来源和 43 UI ID | PASS | 纠正 APP04 实际定向测试计数为 36（原报告写 37，额外 runtime-import 测试属于全量日志）；APP03/04 非门禁集合维持 804 项历史结果，未缩减或重新归因。三个覆盖台账已更新。 | 最终导入来源/哈希记录 92 个模块；43 个稳定 UI ID 与基线顺序和唯一性均通过；V1 source/test 哈希相同。 |
| PERF-01 / RISK-01 | 延期 | 按任务书留待集成性能和正式系统权限开放前安全验收。 | 本批未试图解决或销账。 |

## RED → GREEN 证据

1. 基线快照上的 19 项原始 closure 回归：`14 failed, 5 passed`，退出码 `1`。其中包括窗口重复切换、拒绝/未知混淆、模拟取消、应用目标路径、恢复锁与离页取消问题。完整脱敏日志保留于 `APP_CORE_CLOSURE01_RED_BASELINE_SANITIZED.log`。
2. 新增的“三次独立成功切换”测试在同一基线快照上失败于第二次切换（累计计数使独立操作被锁定）；修复后作为 21 项 closure GREEN 的一部分通过。
3. 新增的“首次 V1 门拒绝后可继续操作”测试在基线快照上返回 `unknown`，无法正确核验真实 V1 明确拒绝；修复后在首次拒绝以及成功后拒绝两个场景均通过。
4. 修复后 closure 专项最终日志：21 passed。早先一次 21 项运行因回归测试末尾把已更新的计数器再次加 3 而有 1 failed、20 passed；这是测试断言本身错误，不是应用行为失败。修正为与起始计数比较后，最终 21 项日志全通过。早期失败日志仍保留。APP01—04 与 closure 定向回归再次覆盖同一代码树。

各测试使用本地临时 SQLite、合成目标及固定替身。基线 RED 是从 GitHub 已核实的任务书提交代码中取出原 APP/V2 源码，再叠加同一新增回归测试；没有修改 V1 代码或放松断言。

## 测试与构建结果

| 验证 | 结果 | 说明 |
|---|---|---|
| closure RED 基线 | 14 FAIL / 5 PASS，exit 1 | 19 项旧 closure 用例；另有两条新增指定用例分别保存 RED。 |
| closure GREEN | 21 PASS，exit 0 | 完整新增收口专项。 |
| APP01—04 + closure 定向 | 107 PASS / 2 SKIP，exit 0（共 109 项） | 两项仅因当前 Windows 策略拒绝合成硬链接/符号链接夹具而 skip。 |
| V2 全量 | 401 PASS / 6 SKIP，exit 0（共 407 项） | 较原 380 PASS/6 SKIP 基线净增 21 个收口测试；6 个 skip 为受限 Windows 硬链接/符号链接夹具，不隐去。 |
| 指定 V1 相关 13 个模块 | 244 PASS / 6 SKIP，exit 0（共 250 项） | 与既有 245 PASS/5 SKIP 记录相比，本次为 244/6。6 项跳过分别为 2 项 Tk 导航测试（运行环境找不到可用 tk.tcl）、2 项时区适用性测试及 2 项延期 Windows 原生行为测试；未安装或修补 Tk。V1 源码与测试 SHA 无变化。 |
| 正确 V09 专项干净副本 | 50 PASS / 30 SKIP，exit 0（共 80 项） | 30 项标明仅 POSIX 或非 Windows 的实验在 Windows skip。 |
| `compileall v2/app` | PASS，exit 0 | 使用 Python 3.12.4。 |
| 43 项稳定 UI ID | PASS | 43 个，唯一，顺序 1–43，与基线一致。 |
| V1 冻结核对 | PASS | 71 个 V1 `src/` 源文件和 57 个根测试文件均与基线 SHA-256 一致。 |
| 改动空白检查 | PASS | 变更 Python/QML/Markdown 文件的 UTF-8 解码、尾随空白与冲突标记检查通过，日志另存。 |
| `git diff --check` | BLOCKED | 当前工作副本无 `.git` 元数据，不能诚实声称运行成功；使用逐文件等效空白检查并保留日志。 |
| 可见 GUI/截图/真实 Windows 窗口 | NOT_RUN | 任务书禁止启动。Offscreen QML 测试不作 GUI 通过证据。 |

校准事项：此前已归档 APP03/04 非门禁集合为 `804 项（22 FAIL / 767 PASS / 15 SKIP）`，原因未归因，本轮不修改其断言、不将其计入当前 V2 407 项结果。一次误指定到 V1/V2 根级测试目录的 804 项诊断在发现目录不匹配后于约 19% 中断，未完成、未计数；无退出码回执。其脱敏片段和说明与正式 V09 结果分开保存。正式 V09 只采用正确实验工程干净副本的 80 项结果。

## MMLR 状态

| 层 | 状态 | 结论 |
|---|---|---|
| Model | PASS（隔离程序范围） | 任务/授权/窗口身份、SQLite 触发器、事件和审计快照及恢复锁按任务书测试；正式库、任意外部进程及真实系统尚未验证。 |
| Material | PARTIAL | 修复现有应用页、路由与确认弹窗的数据绑定，没有改版或冻结视觉路线；未进行可见外观评审。 |
| Lighting | PARTIAL | 门拒绝、未尝试取消、未知与恢复阻断有准确程序性反馈；人工层级、焦点可见性与实际可读性未检查。 |
| Rendering | NOT_RUN | 未启动可见窗口；未检查 900×650/1366×768、DPI、键盘、鼠标、帧率或截图。Offscreen QML 仅作为程序测试。 |

## 三份覆盖台账与历史责任

本批更新：

- `v2/verification/V2_COVERAGE01_43_UI_MATRIX.md`：43 项稳定 ID 不变；#32、#33、#35 改为本批准确状态与数字。
- `v2/verification/V2_COVERAGE01_FUNCTION_LEDGER.md`：加入 APP-CORE-CLOSURE01 真实实现范围；将 APP04 定向数量校准为 36。
- `v2/verification/V2_COVERAGE01_GAPS_AND_MMLR_ROADMAP.md`：加入有限收口结果及未覆盖边界；保留历史未归因问题。

PERF-01、RISK-01、真实程序启动、真实窗口操作、正式数据库、多进程边界、UAT 的 GUI 未完成项及既有 AUDIT-01/02 责任保持原状态；本批不安排后续施工。

## 变更范围与远端交付

允许的改动仅涉及 V2 应用/窗口领域适配、必要 QML/Bridge 生命周期、V2 隔离测试、三份覆盖台账、报告与脱敏证据。`src/`、V1 `main`、根测试文件不变。没有增加业务模块，没有修改 V1。

GitHub API 已核实远端分支基线与树，并使用预期旧 SHA 更新同一独立分支；未强推、未合并 main、未发布。最终分支完整 SHA 和新 tree/blob 校验结果以本次交付回执为准。本报告通过同一提交上传；因此报告自身的 commit SHA 由 GitHub branch head/commit 元数据给出，并在交付消息中一并列明。

**交付停止点：** 本报告所列隔离范围完成后停止，等待总控审核；不启动 CLOSURE02、个人资料库、独立审计或下一模块。

## 收口证据索引

完整脱敏运行日志位于 v2/verification/evidence/，包括：

- APP_CORE_CLOSURE01_RED_BASELINE_SANITIZED.log、RED_CONTINUOUS_SWITCH_SANITIZED.log、RED_FIRST_GATE_DENIAL_SANITIZED.log：基线失败复现。
- APP_CORE_CLOSURE01_GREEN_FINAL_SANITIZED.log：21 项收口专项最终通过。GREEN_CONTINUOUS_SWITCH_SANITIZED.log 保留一轮失败的测试断言错误，已在 RED→GREEN 章节说明并已修正。
- APP_CORE_CLOSURE01_APP01_04_SANITIZED.log：APP01—04 定向回归。
- APP_CORE_CLOSURE01_V2_FULL_SANITIZED.log：V2 全量运行及跳过原因。
- APP_CORE_CLOSURE01_V1_RELATED_SANITIZED.log、APP_CORE_CLOSURE01_V09_SANITIZED.log：V1/V09 指定回归。
- APP_CORE_CLOSURE01_SOURCE_PROVENANCE_SANITIZED.log：实际加载源码/测试路径与 SHA-256。
- APP_CORE_CLOSURE01_COMPILEALL_SANITIZED.log、APP_CORE_CLOSURE01_WHITESPACE_CHECK.log、APP_CORE_CLOSURE01_GIT_DIFF_CHECK_BLOCKED.log、APP_CORE_CLOSURE01_SOURCE_SNAPSHOT_CHECK.log、APP_CORE_CLOSURE01_UI_ID_CHECK.log、APP_CORE_CLOSURE01_V1_FREEZE_CHECK.log、APP_CORE_CLOSURE01_SANITIZED_PATH_AUDIT.log：构建、空白、来源、稳定 ID、日志脱敏与 V1 冻结核验。
- APP_CORE_CLOSURE01_WRONG_SCOPE_DIAGNOSTIC_PARTIAL_SANITIZED.log：一次选错根目录后中断的诊断片段；没有退出码，不计作测试结果。

日志保留测试名、断言、失败/跳过原因与退出状态；已隐藏本机绝对路径和用户目录。原始日志只保存在本机工作区，不纳入交付。
