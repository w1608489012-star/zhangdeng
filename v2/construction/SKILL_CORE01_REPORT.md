# SKILL-CORE01 施工报告

## 交付身份

- 仓库：`w1608489012-star/zhangdeng`
- 分支：`v2-skill-core01`
- 指定父提交：`768267506f4b35d9f3bd28f44542ddae615ece7a`
- 指定父 Tree：`379033dc6354c7206fc9f0d366629c1897b3d8f9`
- 施工范围：隔离模式下的工作空间型个人技能卡；不包含工作流技能、真实启动和正式个人数据。
- 本文档状态：功能源码与测试已准备；依赖缺失使运行时验收未执行。完整远端 SHA/Tree 在推送后回填到交付消息及本文件的交付核对附录。

## 完成范围

新增技能卡领域适配器、窄 Qt Bridge 和 QML 页面。入口 `--dev-skill-lab` 必须与 `--dev-isolated-db` 同时使用，且与其他实验模式互斥。默认模式只提供禁用状态，不初始化 V1 技能服务或读取正式配置。实验数据、SQLite 与技能模板 JSON 均归属同一个新建临时根目录。

页面及适配层覆盖工作空间型卡片的查看、创建、编辑名称/说明/目标顺序、复制、启用/停用和删除；展示真实服务计算的目标可用状态及不可用原因。调用预览使用一次性不透明令牌，绑定完整卡片版本、目标身份及权限事实。取消、重复和过期回调由领域层拒绝；页面离开会清除待确认预览。明确确认只调用 V1 工作空间配置生成路径，不启动工作空间或目标。确认后的独立只读回读核对数据库中新配置版本、目标和相关计数；回读不明时进入 `UNKNOWN`、保留操作对象并封锁新写入，不自动重试。

固定合成目标只存在于本轮临时根目录。适配层将稳定 ID 和路径留在 Python；QML 接收临时显示令牌及脱敏摘要。配置读取仍由 V1 `PersonalSkillTemplateService` / `PersonalSkillTemplateStore` 处理，以保留其 schema、100 张卡、30 个目标、1 MiB 上限、版本校验和原子保存机制。工作流模板不展示、不调用。没有加入任意代码、插件、剪贴板、目录扫描、外部启动或执行消费能力。

具体实现路径：

- `v2/app/domain/personal_skill_lab.py`
- `v2/app/personal_skill_bridge.py`
- `v2/app/qml/pages/PersonalSkillsPage.qml`
- `v2/app/main.py`、`v2/app/shell_bridge.py`、`v2/app/domain/workspace_state.py`
- `v2/app/qml/App.qml`、`v2/app/qml/components/Sidebar.qml`、`v2/app/qml/pages/AllFeaturesPage.qml`
- `v2/app/tests/test_skill_core01.py`

## 基线与 RED/GREEN 证据

GitHub API 只读读取了指定父提交及递归 Tree。基线中没有本报告所列的技能适配器、Bridge、QML 页面和技能专项测试；路由、实验启动参数及功能导航也尚不存在。证据保存在 `v2/app/evidence/SKILL_CORE01_BASELINE_ABSENCE.log`。原始任务书 Markdown 在指定父 Tree 中也不存在；本批施工范围依据本任务指令执行。

因此基线差异是**静态缺项反证**，不是已执行失败的测试。新建专项含 19 个业务/QML测试节点及 1 个安全入口策略节点，共 20 个精确白名单节点、2 个测试文件、0 个参数化节点。覆盖隔离入口、服务接线、CRUD/版本冲突/旧选择、权限与目标变化、预览取消/重放/离页、配置损坏与写入异常、未知结果保护、确认后 SQLite 回读，以及 offscreen QML 操作。详见 `v2/app/evidence/SKILL_CORE01_TEST_SOURCE_AUDIT.log` 和 `v2/tools/approved_nodes.json`。

本环境 Python 3.12.4 与 pytest 7.4.4 可发现，但没有 PySide6 6.8.3、仓库虚拟环境或现成 Anaconda 环境。没有安装依赖。EE01 清单、源码哈希与安全插件预检均通过，随后在 pytest 收集前因缺少 PySide6 阻止：

| EE01 操作 | 结果 | 证据 |
|---|---|---|
| `list` | PASS；识别 `skill_core01` 20 节点、`efficiency_smoke` 15 节点；其余五个既有范围仍为 `static_only` | `v2/app/evidence/SKILL_CORE01_SCOPE_LIST.log`、`v2/tools/test_scopes.json` |
| `verify skill_core01` | BLOCKED；`dependency_missing`，0 节点收集、0 执行 | `v2/tools/evidence/ee01-20261121T025637277187Z-{summary.json,preflight.log}` |
| `run skill_core01` | BLOCKED；运行状态 `NOT_RUN`，0 节点收集、0 执行，runner 退出码 2（命令进程退出码 1） | `v2/tools/evidence/ee01-20261121T025642538659Z-{summary.json,preflight.log}` |
| `run efficiency_smoke` | BLOCKED；既有获准范围同样在收集前因依赖缺失停止，非测试失败 | `v2/tools/evidence/ee01-20261121T025647004544Z-{summary.json,preflight.log}` |

没有测试节点通过、失败或跳过：三次实际运行均未收集测试，不能据此声称 RED→GREEN 或业务回归通过。完整预检原因见 `v2/app/evidence/SKILL_CORE01_RUNTIME_BLOCKED.log`。V2 全量、V1 和 V09 测试没有执行；其授权状态没有因新范围而改变。V1 相关代码通过源码阅读用于设计复用，但不构成运行回归证据。

## 静态与结构检查

- `python -m compileall -q v2/app v2/tools`：PASS；日志 `v2/app/evidence/SKILL_CORE01_COMPILEALL.log`。
- 改动文本 UTF-8/AST/尾随空白扫描：PASS；`v2/app/evidence/SKILL_CORE01_STATIC_CHECKS.log`、`SKILL_CORE01_WHITESPACE_CHECK.log`。
- 稳定 UI ID：PASS；与指定父版对比仍为 43 个唯一 ID、顺序和值完全一致。更新 #20、#21、#22；#34 仍未完成、未冒领。证据 `v2/app/evidence/SKILL_CORE01_UI_ID_CHECK.log`。
- `git diff --check` / 原生 Git 状态：BLOCKED；当前源目录是无 `.git` 元数据的导出目录。没有将自定义空白扫描称作原生 Git 检查。该限制记录在 `v2/app/evidence/SKILL_CORE01_STATIC_CHECKS.log`。

## EE01 安全入口与成本

新增命名范围 `skill_core01`，清单限定为上述两个文件的 20 个完整节点。来源文件和运行时依赖通过固定哈希及现有 `knowledge_core02_test_safety.py` 二次守卫校验；没有 pytest 参数透传。四个禁用 Tk 函数签名及七个参数化 V1 Tk 节点仍被排除。旧 `efficiency_smoke` 维持原 15 个节点，因同一个策略测试文件增加一项，本地白名单按新文件哈希更新；V2 全量、知识域、应用安全、V1 指定范围和 V09 仍只做静态范围声明，未获本批执行授权。

新维护项为一份 20 节点清单、一个批准范围声明、一个入口策略测试和一份执行证据摘要/原始日志对。没有新增依赖、并行平台或 CI 基础设施。没有同机前后性能对照，不能声称节省时间或 Token。完整 V2 执行、并行化和性能优化均未实施。

## MMLR 与验收矩阵

| 层 | 状态 | 证据与限制 |
|---|---|---|
| Model | PARTIAL | 已实现真实 V1 服务接线、隔离身份及版本/权限校验路径；业务专项未能运行，SQLite 结果尚未被实测确认。 |
| Material | PARTIAL | 已使用现有微光组件与导航；QML offscreen 测试因 PySide6 缺失未运行，视觉协调未验收。 |
| Lighting | PARTIAL | 页面代码包含权限、启停、预览/确认/取消和 UNKNOWN 的状态说明；程序交互测试未运行。 |
| Rendering | NOT_RUN | 本批明确不授权可见 Windows GUI；没有窗口截图、鼠标/键盘或 DPI 验收。 |

| 功能组 | 状态 |
|---|---|
| 隔离入口、默认模式不读正式技能配置 | 已实现待验 |
| 工作空间卡片查看、CRUD、复制、启停、版本与目标校验 | 已实现待验 |
| 一次性调用预览、取消及配置生成 | 已实现待验；需要运行确认 V1 真实事实 |
| 配置生成后独立回读、未知结果保护 | 已实现待验；异常注入测试未执行 |
| 工作流模板及任何真实执行能力 | 未施工（按范围禁止） |
| 可见 Windows GUI | NOT_RUN（本批未授权） |

## 覆盖台账

更新了三份既有台账，并以 43 个稳定 UI ID 原序维护：

- `v2/verification/V2_COVERAGE01_43_UI_MATRIX.md`：#20 技能模板管理待验；#21 调用预览与生成隔离配置待验/部分；#22 工作空间型技能卡待验/部分。
- `v2/verification/V2_COVERAGE01_FUNCTION_LEDGER.md`：记录当前分支功能、依据和未运行证据。
- `v2/verification/V2_COVERAGE01_GAPS_AND_MMLR_ROADMAP.md`：保留后续真实运行及 MMLR 责任。

#34 通用技能管理仍未施工，不因本批工作空间型技能卡页面而宣称完成。台账及分类说明沿用“实现待验/部分实现”状态，没有把代码存在等同于验收通过。

## 安全边界与遗留

- 未修改 V1 `main`、`src/` 或原有测试。
- 未使用正式数据库、真实技能配置、私人文件、剪贴板或网络业务。
- 未调用应用/工作流/目录启动、授权消费、真实文件执行或桌面接口；仅源码静态检查，业务运行未执行。
- 临时 SQLite、合成目标及模板文件仅在显式实验模式下创建，正常关闭由同一资源所有者回收；本项运行生命周期未实测。
- V03B 八项原生重命名失败仍为 `UNRESOLVED`；FILE-CORE03 仍为 `LOCKED`。
- 最大遗留：因缺少既有 PySide6 6.8.3 环境，20 项测试、V2/V1/V09 回归、offscreen 程序交互和实际 SQLite 业务链都为 `NOT_RUN/BLOCKED`。需要在已批准的 Windows Python 3.12/PySide6 环境中经同一 EE01 入口复验后，才能将本批功能标为验证通过。

## 交付核对

本报告按指定父提交准备。工作区没有 `.git`，因此不能提供原生 Git commit/status/diff，也未把 API 导出的源目录冒充 Git 检出。推送后的完整 commit/tree SHA、分支读回结果、变更路径及 V1 路径范围，将在本次交付消息中报告。
