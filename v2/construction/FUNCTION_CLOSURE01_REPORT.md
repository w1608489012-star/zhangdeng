# FUNCTION-CLOSURE01 施工报告

## 交付状态

**程序性施工：PASS；真实 Windows 可见 GUI：NOT_RUN；原生 Git 检出：BLOCKED。**

- 仓库：`w1608489012-star/zhangdeng`
- 目标分支：`v2-function-closure01`
- 核准父提交：`20a19e6fb91e368ec4fc9cfefbbfe961f74ed3c5`
- 核准父 Tree：`48b644bc734bf92f57332af06505dddf893425e7`
- 开工时远端分支头与上述父提交、Tree 完全一致。
- 工作区是 GitHub 导出的源码目录，没有 `.git`。EE01 摘要均如实记为 `native_git_checkout: BLOCKED`；没有声称原生 clone、fetch 或本机 Git push 成功。远端分支交付通过 GitHub Git Data API 以父提交保护方式建立提交并推进 ref，随后再从远端回读。

## 本批范围及实现

本批只把自动化规则配置接入 V2 的显式隔离实验模式，不创建规则运行器、调度器或执行消费者。

- 新增 `--dev-automation-lab`，必须与 `--dev-isolated-db` 同时使用，并与其他实验模式互斥。普通演示模式不创建 `AutomationRuleService`，也不读取正式规则。
- `v2/app/domain/automation_rule_lab.py` 复用 V1 `AutomationRuleService` 与共享 `LocalStore`/`TaskService`；没有另建规则数据库、解析器或版本体系。只接受 V1 校验过的固定定义：手动触发、`record_event` 本地记录、固定并发策略；不接受自由条件、表达式、脚本或调度定义。
- V1 隔离数据库的自动化总开关默认值为开。适配器在新隔离库内通过 V1 接口显式关闭它并回读确认，之后才开放规则配置写入；无法证明关闭时初始化失败。该操作只发生在本次隔离数据库。
- 创建、修改、软删除都经过一次性、绑定操作/对象/版本/当前数据库事实的确认令牌。取消、旧令牌、重复令牌和被替换的确认不产生规则或审计写入。内容不变时不创建新版本。
- 每次成功写入后独立读取规则、版本、禁用状态、授权状态和对应 V1 审计事实，并确认运行/工作空间/工作流表计数没有变化。软删除保留 V1 历史，不显示成保存成功。
- 若写入前后读取无法证明结果，则进入 UNKNOWN，阻断新写入；只读复核可以恢复，不重试原写入。关闭时若 UNKNOWN 尚未解决则拒绝关闭隔离资源。
- 新增窄 `AutomationRuleBridge` 与自动化页面的隔离配置面板。确认摘要展示名称、说明、固定规则定义与版本变化；活动、运行历史、触发计划仍准确显示未接入。页面在普通模式中保留既有临时草稿行为。

## RED → GREEN 与事实依据

先在 EE01 中登记11个精确节点。首次执行确实以 RED 揭示了隔离实验选项和 V2 领域适配器尚未实现；保留原始日志。其后实现迭代中的失败也全部保留，没有减少节点：`092011627042Z` 为0通过/2失败/9错误；`092722868983Z` 为2/9；`092813146844Z` 为4/7/1错误；`092911123488Z`、`093004677418Z`、`093141853279Z` 各为10/1。每轮当时的失败节点和异常均在对应原始日志中。QML确认交互与模式参数收敛后，`093221724872Z` 与加入预览摘要断言后的 `093912305533Z` 均11/11通过。最后在软删除交互中新增回归，`094752396063Z` 得到10通过、1失败，确认成功反馈错误地写成“已保存”；修复后 `094822020136Z` 同一11节点全绿。

最终专项：Python 3.12.4 / pytest 7.4.4 / PySide6 6.8.3，EE01 `function_closure01` 11项 PASS、0 FAIL、0 ERROR、0 SKIP，退出码0。测试通过真实 V1 服务和每例临时 SQLite 断言：

1. 新建记录在 `automation_rules` 中存在，版本1、`enabled=0`、`authorized_version=NULL`；`automation_settings.enabled=0`；创建审计事件真实存在。
2. 新建第二个 `LocalStore`/`AutomationRuleService` 实例回读同一配置。
3. 更新从 v1 变为 v2；旧版本更新被 V1 拒绝；无变化保存不新增版本或审计。
4. 删除为软删除，版本递增、历史保留、活动列表不再列出；结果复核后选择也被清除。
5. 取消、旧确认、重复确认与确认替换均无额外配置或审计副作用。
6. 非法字段在数据库写入前拒绝。
7. V1 事务拒绝后独立事实回读确认没有提交；回读失败则进入 UNKNOWN，重放阻断，只读核验恢复，无重复记录。
8. 规则运行、活动、运行事件、工作空间运行、工作流运行计数始终为0。
9. QML offscreen 鼠标交互成功：点击预览后数据库尚无规则，确认摘要包含本次名称、说明、固定定义和版本，再明确确认后只有一条禁用规则。该项是程序性交互，不是真实桌面验收。

## 安全清单与回归

父清单中的13个既有范围、合计1,114个批准节点逐项与本地清单比较，节点序列完全相同；新增 `function_closure01` 11节点，当前总数1,125。五个 `static_only` 执行限制没有开放。V09 和 V1 的专用来源/脚本保护未放宽。V1 六个相关源码 Git Blob 与父 Tree 相同，详细身份核对见 `v2/tools/evidence/function-closure01-baseline-integrity.json`。所有 pytest 均仅经 EE01 命名入口执行，带安全插件、固定锁定配置和确切节点清单。

| 范围 | 最新验证/执行证据 | 结果 |
|---|---|---|
| `function_closure01` | verify `20261122T094816303701Z`；run `20261122T094822020136Z` | 11 PASS |
| `gui_closure04` | verify `20261122T093942149635Z`；run `20261122T093947672637Z` | 13 PASS，覆盖原自动化页的草稿/布局合同 |
| `efficiency_smoke` | verify `20261122T095230086864Z`；run `20261122T095236326697Z` | 15 PASS |
| `skill_core01` | verify `20261122T094140261763Z`；run `20261122T094117620775Z` | 19 PASS、1项既有 Windows symlink 限制 SKIP |
| `skill_core02` | verify `20261122T094153685901Z`；run `20261122T094159399749Z` | 21 PASS |

共79项 PASS、1项既有 SKIP。设备、应用、知识全量、V1 指定回归、V09 等其他范围未额外执行；受 EE01 `static_only` 门禁限制的范围继续只做静态保留，不能因为新增范围而获得执行许可。`v2/app` 的 `compileall -q -f` 返回0。由于无 `.git`，原生 `git diff --check` 为 BLOCKED；没有把编译或其他检查冒称为它。

最终回归之外，FUNCTION 专项完整保留开发期所有 RED、校验阻断与 GREEN 原始摘要和日志；关键节点如下：首次代码缺失 RED `20261122T092011627042Z`；软删除反馈 RED `20261122T094752396063Z`；最终 GREEN `20261122T094822020136Z`。哈希预检阻断分别为 `20261122T091918409038Z` 与 `20261122T093839832677Z`，均在测试执行前停止并在修正清单后重新验证。运行索引见 `v2/tools/evidence/function-closure01-evidence-index.json`，原始脱敏日志与摘要位于 `v2/tools/evidence/`。

## MMLR 与未完成项

- **Model — PASS（程序验证范围）：** V1 服务、共享隔离数据库、规则 ID/版本、禁用状态、软删除与审计回读由真实 SQLite 事实验证。
- **Material — PARTIAL：** 复用现有自动化页面和微光组件；QML 组件在 offscreen 加载并操作通过。尚无真实 Windows 截图和人工视觉验收。
- **Lighting — PASS（程序状态反馈范围）：** 禁用、未授权、未接入、取消、冲突、保存失败、UNKNOWN 和只读复核有准确状态；规则活动/运行/计划未伪造。
- **Rendering — NOT_RUN：** 本批未启动真实可见窗口；offscreen 测试不等于 Windows GUI 验收。

没有测试正式数据库、真实用户规则、系统通知、文件操作、应用启动或工作流执行。不能从本批结果推定自动化规则运行能力已完成。

## 修改范围与回退

源码/测试/清单改动限定为 V2 自动化规则适配、Bridge、隔离入口、自动化页、EE01 新精确范围及相关测试。V1 `main`、`src/` 和 V1 原有测试无改动；自动化调度、执行消费者和规则全局启用能力未增加。主要文件：

- `v2/app/domain/automation_rule_lab.py`
- `v2/app/automation_rule_bridge.py`
- `v2/app/main.py`
- `v2/app/shell_bridge.py`
- `v2/app/qml/pages/AutomationPage.qml`
- `v2/app/tests/test_function_closure01.py`
- `v2/tools/test_runner.py`、`v2/tools/test_scopes.json`、`v2/tools/approved_nodes.json`、`v2/tools/tests/test_test_runner.py`
- 本报告及所列测试证据

回退锚点为父提交 `20a19e6fb91e368ec4fc9cfefbbfe961f74ed3c5` / Tree `48b644bc734bf92f57332af06505dddf893425e7`。不合并、不发布；若总控要求回退，只需在本施工分支以父提交为内容恢复，不改动其他分支。

最终远端提交与 Tree 在提交后通过 GitHub 分支回读核验，并在交付消息列出；本报告不自引用自身所在提交的哈希。

既有风险状态不变：V03B **UNRESOLVED**；FILE-CORE03 **LOCKED**。本批完成后停止，不启动 FUNCTION-CLOSURE02。
