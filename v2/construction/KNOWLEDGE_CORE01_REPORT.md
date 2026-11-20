# 掌灯 V2｜KNOWLEDGE-CORE01 施工报告

日期：2026-11-20
分支：`v2-knowledge-core01`
产品基线：`a20c71b6bf315877deae673d47a990a6f467c898`
施工任务书：`47e759195a9318644aac69e7d036e883a4cdbea1`
最终远端提交：完整 SHA 在本轮交付摘要中回报；本报告与源码、证据位于同一最终远端 tree。

## 结论

**PARTIAL（隔离程序性功能完成，真实可见界面验收未运行）。** 本批交付真实接入 V1 `PersonalKnowledgeService` 的私人闪记流程：笔记浏览、新建、搜索、编辑草稿、保存预览和明确确认、保存后回读、单条删除与清空确认。该范围只在显式 `--dev-isolated-db --dev-knowledge-lab` 下开放；未施工目录索引、剪贴板导入、个人技能模板、AI、网络或正式资料迁移。

远端任务书分支开工时 HEAD 为 `47e759195a9318644aac69e7d036e883a4cdbea1`，父提交为产品基线，任务树符合任务书指定 tree。未发现基线漂移。工作目录是无 `.git` 元数据的隔离源码快照；通过已连接 GitHub 能力提交对象及安全更新分支引用，不声称进行了原生 Git clone/fetch/push。

## 实际实现

- `v2/app/domain/personal_knowledge_lab.py`：独立领域适配器，复用 V1 `PersonalKnowledgeService` 与其数据契约。临时 owner 中的 `app-data/knowledge/personal-knowledge.sqlite3` 独立于主实验数据库；通过首次明确操作才创建私库。其他模式不会装配或读取私库，知识实验模式与其余实验模式互斥。
- `v2/app/personal_knowledge_bridge.py`：窄 Qt Bridge；不向 QML 暴露数据库路径或 V1 完整笔记 ID。QML 持有不透明会话 token，身份映射留在 Python。
- `v2/app/qml/pages/PersonalKnowledgePage.qml` 与 `AllFeaturesPage.qml`：闪记实际页面和入口。笔记内容按用户选择在页面显示，按纯文本呈现；输入/列表受 V1 上限约束。预览与确认不写入；保存后重新读取并核对目标身份、字段及数量变化。删除和清空均有绑定准确对象/集合的确认。
- `v2/app/domain/workspace_state.py`、`shell_bridge.py`、`main.py`、`qml/App.qml`：接入显式知识实验模式及可选 Bridge。无知识 Bridge 的其他模式不会因 QML 访问缺少上下文属性而崩溃。
- `v2/app/tests/test_personal_knowledge_lab.py`：覆盖隔离、模式互斥、草稿和确认、保存与回读、删除/清空、身份漂移、隐私哨兵、错误与关闭生命周期等。

V1 的 `save_note` 没有跨进程 expected-version/CAS 接口。V2 以单 owner、串行操作、完整基线快照、一次性短期 token、过期身份拒绝和提交后回读保护**本实验会话内**的操作；这不构成对不受控外部进程并发写入的原子保证，正式多进程写入仍未开放。对已观察到的漂移采取 fail closed，不自动重试写入或复活已删除 ID。

笔记正文、标题、标签、来源和搜索词不会写入主任务、权限审计、诊断或普通日志；不会读取系统剪贴板、来源文件或其他目录，不做索引。测试与报告只使用合成内容。应用层删除不承诺磁盘加密或法证擦除。正常关闭会等待有界搜索工作并清理临时 owner；异常进程终止后的临时目录回收未保证。

## RED → GREEN

1. **旧笔记 ID 复活。** RED 使用临时隔离 SQLite 调用原 V1 服务：删除笔记后，以原 ID 再次 `save_note` 会插回该 ID。该行为证明 V2 编辑链必须拒绝已删除身份；适配器新增完整基线校验后，同类 V2 回归通过。证据：`v2/app/evidence/KNOWLEDGE_CORE01_RED_STALE_ID_RAW.log`、`KNOWLEDGE_CORE01_GREEN_STALE_ID.log`、复现脚本 `KNOWLEDGE_CORE01_RED_STALE_ID_REPRO.py`。
2. **删除预览 Bridge 参数不匹配。** RED 静态/元对象契约测试复现 QML 调用 `prepareDelete()` 无参数，而 Bridge 原槽声明一个字符串参数。改为零参槽并校验 Qt 注册后，定向测试通过。证据：`KNOWLEDGE_CORE01_RED_BRIDGE_SLOT.log`、`KNOWLEDGE_CORE01_GREEN_TARGETED.log`。
3. **可选 QML 上下文。** 初始全量诊断发现未启用知识实验模式的 QML 测试访问了不存在的 `personalKnowledge` 属性。修正为安全可选 Bridge 引用并保护导航/关闭回调，QML 回归和最终 V2 全量通过。首次混合运行环境诊断不计入验收，说明见 `KNOWLEDGE_CORE01_RED_QML_CONTEXT.log`。

## 验证结果

运行环境：已有 Windows Python 3.12.4 / PySide6 6.8.3；未安装依赖。自动化 Qt/QML 检查使用 `QT_QPA_PLATFORM=offscreen`；这只证明程序性行为，不是可见窗口验收。最终运行源码为本报告同一隔离工作树中的文件；SHA-256 清单在 `KNOWLEDGE_CORE01_SOURCE_PROVENANCE.log`。脱敏完整输出在 `v2/app/evidence/`。

| 检查 | 结果 | 说明 |
|---|---|---|
| 闪记定向 | **PASS** — 24 passed, 1 skipped | 唯一跳过是受 Windows 策略限制的合成硬链接夹具。 |
| QML 回归 | **PASS** — 39 passed | Offscreen 程序性装配与交互检查。 |
| APP-CORE01—04 及 closure 定向 | **PASS** — 102 passed, 2 skipped | 合成链接夹具创建受系统策略限制。 |
| V2 全量 | **PASS** — 425 passed, 7 skipped | 3:03；7 项是合成硬链接/符号链接或目录链接夹具受 Windows 策略限制，逐项见 `KNOWLEDGE_CORE01_V2_FULL.log`。 |
| V1 私人资料库相关 | **PASS** — 33 passed, 1 skipped | 唯一跳过：当前运行环境不允许创建合成符号链接。未运行真实剪贴板或目录扫描。 |
| 指定 V1 相关安全回归 | **PASS（限定子集）** — 239 passed, 4 skipped, 7 deselected | 排除了会创建 Tk 窗口的测试项；4 项跳过为 2 项平台不支持临时进程时区、2 项延期 Windows 原生行为。完整排除范围见下文。 |
| V09 专项 | **PASS** — 50 passed, 30 skipped | 跳过项是 POSIX 专用实验与非 Windows 专用检查；逐项见日志。 |
| Python `compileall` | **PASS** | `v2/app` 编译成功。 |
| 43 个稳定 UI ID | **PASS** | 数量 43、唯一、顺序 1–43；未删除或重编号。 |
| V1 冻结核对 | **PASS** | 基线对照：63 个 `src/**/*.py` 与 53 个根级 V1 测试文件均无差异。 |
| 原生 `git diff --check` | **BLOCKED** | 工作树没有 `.git` 元数据，Git 返回 “Not a git repository”；没有声称原生命令通过。另有显式文件空白检查记录。 |
| 可见 Windows GUI、人工键鼠、截图 | **NOT_RUN** | 任务要求未经用户明确授权不得启动；offscreen 结果不抵扣。MMLR Rendering 未验收。 |

### 不纳入验收计数的诊断记录

- 曾运行一次未过滤的指定 V1 回归命令，其中 Tk 窗口测试短暂创建了临时可见窗口。该运行**不作为安全回归或 GUI 验收证据**；测试结束时窗口关闭，未改变系统 DPI。随后安全重跑排除会创建窗口的 4 个测试函数（共 7 个用例），结果为上表 239/4/7。完整排除运行记录保存在 `KNOWLEDGE_CORE01_V1_TK_INCIDENT_EXCLUDED.log`。本批后续没有启动桌面控制或可见样机。
- 一次 QML 诊断混用了运行时组件，且一次测试调用漏传 `plan_lab=False`；均已记录并排除，使用现有 Venv Python 完成最终复跑。证据：`KNOWLEDGE_CORE01_TARGETED_HARNESS_ADJUSTMENT.log`。
- V09 早期尝试使用了错误测试目录，未收集测试；最终结果只采用任务书指定 V09 隔离工程的 50/30 记录。证据：`KNOWLEDGE_CORE01_V09_WRONG_PATH.log`。

### 性能与关闭观察

合成上限测量为 500 条笔记、每条 65,536 字节正文，共 32,768,000 字节；工作线程搜索耗时 81.43 ms，Python `tracemalloc` 峰值 32,977,415 字节。结果只代表该合成输入及本机本次运行，不代表真实硬件或 GUI 响应保证。关闭期间等待在途搜索的定向生命周期测试通过；异常进程退出后临时目录可能残留，后续需独立设计回收策略。

## MMLR 状态

- **Model — 程序性 PASS / 外部并发 PARTIAL：** 复用真实 V1 服务与独立临时 SQLite，验证身份、保存回读、草稿与确认、错误闭锁、隐私隔离及关闭等待。没有跨进程 CAS 能力。
- **Material — PARTIAL：** 接入现有微光 QML 页面和公共主题/布局；offscreen QML 回归通过。未进行人工视觉、DPI、窄窗口或键盘体验检查。
- **Lighting — 程序性 PARTIAL：** 页面具备空、错误、预览、保存、删除和清空状态；程序测试覆盖令牌与对象绑定。真实信息层级与焦点可见性未人工验收。
- **Rendering — NOT_RUN：** 没有获授权启动真实可见窗口，没有截图；逻辑窗口尺寸或 offscreen 测试均不作为可见渲染证据。

## 覆盖台账与保留责任

本提交更新：

- `v2/verification/V2_COVERAGE01_43_UI_MATRIX.md`：保留 43 个稳定 ID；#18 标记为仅闪记子链的部分实现，并注明 GUI 未验收。
- `v2/verification/V2_COVERAGE01_FUNCTION_LEDGER.md`：记录隔离闪记实现、测试与未完成责任。
- `v2/verification/V2_COVERAGE01_GAPS_AND_MMLR_ROADMAP.md`：记录 MMLR 与后续边界，不把程序测试等同可见验收。

V03B 八项原生重命名失败仍为 `UNRESOLVED`，FILE-CORE03 仍为 `LOCKED`；应用体系封板与设备、文件、设置及 UI 的既有遗留责任不销账。本批不修改 V1、不合并、不发布、不立项下一批。

## 本次交付文件

- 新增功能：`v2/app/domain/personal_knowledge_lab.py`、`v2/app/personal_knowledge_bridge.py`、`v2/app/qml/pages/AllFeaturesPage.qml`、`v2/app/qml/pages/PersonalKnowledgePage.qml`。
- 集成修改：`v2/app/domain/workspace_state.py`、`v2/app/shell_bridge.py`、`v2/app/main.py`、`v2/app/qml/App.qml`。
- 自动化与证据：`v2/app/tests/test_personal_knowledge_lab.py`、`v2/app/evidence/KNOWLEDGE_CORE01_*`（不含未脱敏原始全量日志）。
- 覆盖与报告：本报告及以上三份 `v2/verification/V2_COVERAGE01_*` 台账。
- 环境与来源证据：`KNOWLEDGE_CORE01_SOURCE_PROVENANCE.log`、`KNOWLEDGE_CORE01_WHITESPACE_CHECK.log`；原始全量输出仅本地保留，提交脱敏版 `KNOWLEDGE_CORE01_V2_FULL.log`。

最终提交 SHA、tree SHA、关键 blob SHA 及远端复核结果：提交后补记。
