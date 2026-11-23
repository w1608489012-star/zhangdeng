# FUNCTION-CLOSURE04 施工报告

## 交付状态

| 项目 | 结果 |
|---|---|
| FC04 隔离手动触发闭环 | 程序性验证 PASS；仅限合成数据和临时 SQLite |
| FC01 / FC02 / FC03 回归 | PASS |
| EE01 效率烟测 | PASS |
| skill_core01 补充回归 | 19 PASS、1 SKIP（Windows symlink 权限限制） |
| Windows 可见 GUI | NOT_RUN；本批只执行 offscreen 程序交互 |
| 原生 Git 检出、status、diff --check、push | BLOCKED；工作目录没有 `.git` 元数据 |
| 发布、合并、真实数据库或外部执行 | 未进行 |

## 基线与来源核验

- 仓库：`w1608489012-star/zhangdeng`
- 目标分支：`v2-function-closure04`
- 指定父 Commit：`2bb88b851f8a84d7faabceed54defc610ea8afed`
- 指定父 Tree：`090776320a18762aa28a4961f870fa8b5a99d2d9`
- GitHub 提交记录与给定父 Commit 一致；目标分支创建前不存在。本工作目录是无 `.git` 的源码导出目录，不能进行原生 Git fetch、status、diff 或 push。交付通过 GitHub API 以指定父 Commit 为父对象建立独立分支和提交；这不称为原生 Git push。
- EE01 摘要中的 `baseline_sha=50e7e2c20c3f007ee7e25c2bc4f930eda3fcdfe4` 是测试入口内固定的历史基准值，不代表本次导出目录的当前 HEAD。当前施工源头按 GitHub 父 Commit/Tree 核验；本地无 Git 元数据，无法从工作区计算 HEAD。
- 从父 Commit 读取并逐字节核对 V1 的 `automation_rules.py`、`automation.py`、`tasking.py`、`storage.py`、`permissions.py`、`worker_lock.py`、`coordination.py`、`trends.py`、`skills.py`，九个文件的 Git blob SHA 均与父提交相同。本批没有修改 V1 `src/`、main 或原有 V1 测试。

## 实际完成的功能

新增显式组合许可 `--dev-isolated-db --dev-automation-lab --dev-automation-manual-run`。三项必须同时满足；与其他实验模式互斥。普通模式和原 FC01 配置模式继续不创建执行能力，也不启动 `AutomationRuleRuntime`、调度器、定时器或后台消费者。

沿用 FC01 规则配置适配器，在本次临时隔离 SQLite 内实现手动动作编辑、全局自动化开关与单条规则的分开确认、手动执行预览及第二次确认。仅允许 V1 校验的 `manual` 触发器和 `record_event`、`diagnostic_summary` 两类动作。其他动作在保存校验和运行派发边界均被拒绝。

执行仍调用 V1 `AutomationRuleService` 的 `request_manual_run()`、`claim_next()`、`begin_action()`、`execute_action()`、`run()`、`list_runs()`、`run_events()`、`activities()` 及 V1 `CoordinationService` / `WorkerFileLock` 合同。V2 窄适配器将派发锁定到本次确认的完整规则 ID、版本和定义；V1 返回领取快照后、动作派发前再次核验实时总开关、规则授权、版本、触发证据、动作范围及锁所有权。

创建、更新和软删除继续通过 V1 服务及隔离事务处理。历史详情从 SQLite 读取，浏览历史不新增运行、事件或活动。页面文案区分请求、等待准入、执行中、完成、失败、跳过、取消和 UNKNOWN；诊断摘要明确说明其来自本地隔离历史，不是正式设备诊断。

确认一次 `record_event` 后，独立 `LocalStore`/V1 服务回读到唯一运行：`source_kind/trigger_kind=manual`、规则版本与预览相符，事件依次为 `manual_run_requested`、`run_claimed`、`action_started`、`action_completed`，并有同一 `run_id` 的 `record_event` 活动。隔离事实显示本次 automation run 与 activity 各增加一条，`workflow_runs`、`workspace_runs` 不增加。测试没有伪造完成状态或直接写入完成记录。

## 状态保护与恢复

- 预览取消、过期和令牌重放均不会创建运行。
- 总开关与单条规则授权分开；停用或版本变化会使旧确认失效。V1 停用合同对排队运行的处理经回读验证。
- V1 协调队列因较高优先级隔离诊断任务拒绝领取时，运行保持 `queued`，UI 状态为等待准入，无活动且不显示成功。独立测试首次运行即通过；未更改全局协调器设置。
- WorkerFileLock 被占用时显示等待准入；释放锁后仅经显式继续动作继续 V1 领取。该锁等待与协调队列优先级拒绝分别测试。
- V1 已提交运行但调用方丢失返回 ID 时，适配器进入 UNKNOWN，阻止新确认和关闭；只读快照通过唯一新增运行、规则版本/动作、协调队列、事件及计数联合识别后恢复原 ID，不重新请求或派发。
- 活动已提交但响应丢失时，只读复核恢复原活动且不会再次调用动作。歧义候选、读取失败、派发对象变化均保留 UNKNOWN 或安全拒绝。
- 页面离开和窗口关闭检查已接入 Shell/App 安全入口；未保存草稿、确认预览、活动运行和 UNKNOWN 不能通过普通路由或 Ctrl+K 绕过。

## RED → GREEN 与回归证据

以下日志由 EE01 命名入口生成。原始日志和 JSON 摘要均保存在 `v2/tools/evidence/`，环境路径已脱敏。

| 阶段 | 范围与结果 | 证据 |
|---|---|---|
| FC04 RED | `function_closure04`：16 PASS、1 FAIL、1 ERROR。派发边界被并发改变后，运行未能核验终止为 skipped，且 teardown 报告 WinError 32。 | `ee01-20261123T043445700916Z-{collect,run,summary}.log/json` |
| FC04 GREEN（中间） | 修复 V1 拒绝/安全终止回读与资源清理后：17/17 PASS，无新增清理警告。 | `ee01-20261123T043702972666Z-{collect,run,summary}.log/json` |
| FC04 最终 | 最终 18 节点精确清单通过核验；运行 18 PASS、0 FAIL/ERROR/SKIP。含协调队列拒绝补充节点。 | verify `ee01-20261123T052104850755Z-{collect,summary}.log/json`；run `ee01-20261123T052618205074Z-{collect,run,summary}.log/json` |
| FC01 teardown RED | `function_closure01`：12 PASS、2 teardown ERROR。无效/被拒绝保存后测试夹具遗留脏草稿，关闭保护拒绝隐式丢弃，产生 WinError 32。 | verify `ee01-20261123T045442751268Z-{collect,summary}.log/json`；run `ee01-20261123T045443969505Z-{collect,run,summary}.log/json` |
| FC01 GREEN | 只修测试夹具：通过既有 `cancel_draft()` 显式丢弃临时测试草稿后关闭；未改产品关闭合同或原断言。12/12 PASS，无错误、无 WinError 32。 | verify `ee01-20261123T052106922181Z-{collect,summary}.log/json`；run `ee01-20261123T052627223640Z-{collect,run,summary}.log/json` |
| FC02 | 17/17 PASS。 | verify `ee01-20261123T052108915007Z-{collect,summary}.log/json`；run `ee01-20261123T052633400298Z-{collect,run,summary}.log/json` |
| FC03 | 20/20 PASS。 | verify `ee01-20261123T052111116799Z-{collect,summary}.log/json`；run `ee01-20261123T052642481616Z-{collect,run,summary}.log/json` |
| 效率烟测 | 15/15 PASS。 | verify `ee01-20261123T052113232802Z-{collect,summary}.log/json`；run `ee01-20261123T052653152871Z-{collect,run,summary}.log/json` |
| SKILL-CORE01 补充回归 | 20 节点：19 PASS、1 SKIP；唯一跳过为当前 Windows 账号不能创建测试符号链接，未更改 symlink 断言。 | verify `ee01-20261123T052115249235Z-{collect,summary}.log/json`；run `ee01-20261123T052656301413Z-{collect,run,summary}.log/json` |

新增协调优先级测试先按精确节点扩展：V1 当前已有等待准入逻辑，因此该测试首次运行即 PASS；没有为了声称 RED 而伪造失败。FC04 的真实 RED/GREEN 证据来自派发安全与恢复链。

最终交付复核时，未显式继承 EE01 的隔离 `TEMP/TMP` 的命令会把测试临时目录放入 Windows AppContainer 路径；FC04 与 FC03 随后出现运行停留 queued、锁文件父目录不可用和 WinError 32 teardown。三次失败尝试及摘要/收集日志已保留（`052134736450`、`052155116366`、`052452489470`）。在 PowerShell 命令显式设置本批 `ee01-temp` 后重新执行，表内最终回归全部通过；没有清理被占用目录，也未更改产品逻辑。

最终五个施工/回归范围合计 82 节点全部 PASS（FC04 18、FC01 12、FC02 17、FC03 20、效率烟测 15）。附加 skill_core01 20 节点为 19 PASS、1 个原有环境 SKIP。

## EE01 清单与工程检查

- 父清单 1,163 个节点按原 scope 身份及顺序保留；本批只增加 `function_closure04` 18 个精确节点，当前总数 1,181。`skill_core01` 原20节点、`skill_core02` 原21节点及既有范围节点身份未删减。修正后的远端比较只有20行新增、0行删除。
- 首次 API 交付的大清单 Blob 编码异常，原始失败提交保留，并通过后续纠正提交恢复。纠正后的远端 `approved_nodes.json` 已重新读取：146,239字符、UTF-8 解码及 JSON 解析成功；旧 scope 数组逐项顺序一致，新 scope 精确18节点，Blob SHA 为 `a13a45530374a89a130b5366ee0cdd2fc20dc1cc`。`test_runner.py` 与 `test_scopes.json` 的原有 CRLF 换行亦已恢复并重新按 EE01 入口核验。
- 五个 `static_only` 范围 `v2_full`、`knowledge`、`app_security`、`v1_safe`、`v09_safe` 保持静态状态，本批未执行。
- `approved_nodes.json`、`test_scopes.json`、runner 与范围源码哈希经过 EE01 `verify` 核验；最终测试日志记录 Python 3.12.4、pytest 7.4.4、PySide6 6.8.3、Qt offscreen、插件自动加载关闭。
- `compileall`：PASS（全体 `v2/app` Python 源码）。修改文件的 UTF-8/JSON 与空白扫描：PASS。真实 `git diff --check`：BLOCKED（无 `.git`）。
- 所选 RED/GREEN 与回归证据检查未发现未脱敏 Windows 用户/工作区绝对路径。

## 修改文件

- `v2/app/domain/automation_rule_lab.py`
- `v2/app/domain/automation_manual_execution.py`（新增）
- `v2/app/automation_rule_bridge.py`
- `v2/app/main.py`
- `v2/app/shell_bridge.py`
- `v2/app/qml/App.qml`
- `v2/app/qml/pages/AutomationPage.qml`
- `v2/app/tests/test_function_closure04.py`（新增，18 个精确节点）
- `v2/app/tests/test_function_closure01.py`（测试 teardown 通过显式取消草稿清理；节点与业务断言不变）
- `v2/tools/test_runner.py`
- `v2/tools/test_scopes.json`
- `v2/tools/approved_nodes.json`
- `v2/tools/evidence/`：本报告列出的原始 RED/GREEN、回归日志与摘要，包括隔离临时目录修正前的三次失败尝试
- `v2/construction/FUNCTION_CLOSURE04_REPORT.md`

## MMLR 与限制

- **Model：PASS（程序性）**：实际 V1 服务、隔离 SQLite、协调准入、运行事件和活动相互校验；无虚构完成事实。
- **Material：PARTIAL**：复用现有 Automation 页面与设计令牌，只补必要接线和状态；没有真实窗口视觉验收。
- **Lighting：PASS（程序性）**：授权、手动触发、排队、拒绝、成功和 UNKNOWN 的语义分开；键盘/弹窗只有 offscreen 程序交互证据。
- **Rendering：NOT_RUN**：没有真实 Windows 可见窗口、DPI、鼠标或键盘验收。

仍未实现或未验证：计划/事件自动触发、通知、工作流启动、外部操作、后台运行消费者、真实 GUI、原生 Git checkout/push。V03B 仍为 `UNRESOLVED`，FILE-CORE03 仍为 `LOCKED`。没有系统级修改、提权或正式数据访问；业务执行测试未联网，GitHub API 仅用于读取指定基线和交付独立分支。

回退锚点为父 Commit `2bb88b851f8a84d7faabceed54defc610ea8afed` / Tree `090776320a18762aa28a4961f870fa8b5a99d2d9`。首次交付的安全清单 Blob 问题已由后续纠正提交修复。最终远端 Commit 与 Tree 以本报告提交完成后 GitHub 独立分支 HEAD 的交付回执为准；该导出目录无法进行原生 Git 计算。
