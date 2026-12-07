# FINAL-BATCH05-PHASE02-DEF12 施工报告

状态：**候选已实施，等待总控初审**。本报告不关闭 DEF-12，不调整44项业务评级，不代表 DEF-08、DEF-09～11、集成门禁或 Batch 05 关闭。

## 1. Git 身份与基线

| 项目 | 身份 |
|---|---|
| 分支 | `v2-final-batch05-layout-redesign-implement01` |
| 原始 DEF-12 产品基线 | `ff1a08c13ad13d33563a3ec2c11375074c077a72` |
| 该基线 Tree / Parent / App Tree | `ef1960ee0e6a512d26fca83ce8304f69c2a3cb81` / `47734cd5ca8cd8ec450af5ed5d402712563eaab7` / `2ada96a0ff3aba0b93b924641853ef3e85f0dbe4` |
| 开工时证据 HEAD | `fdf2429309c28fb23e2ce6d8a1b5a1818c0e2379` |
| 开工时 Tree / Parent / App Tree | `4e195df422673074bee9a077bca0d4d57831130a` / `a72633c4625d4029c453dcb9b6d4f2e873fe3abf` / `2ada96a0ff3aba0b93b924641853ef3e85f0dbe4` |
| DEF-12 产品提交 | `3513ca33d6d90553ab151317a101dbf4a56f1697` |
| 产品 Tree / Parent / App Tree | `c5468706d995eda8e976bcc6969323e366097657` / `fdf2429309c28fb23e2ce6d8a1b5a1818c0e2379` / `157acd6843d8dece59155af965553501fcb5cb81` |

产品提交只改5个获准的 V2 产品文件。DEF-11 之后只含证据的提交与 DEF-11 产品 App Tree 一致；开工时工作树洁净。V1 `src/`、正式测试、test scopes、approved nodes、runner、安全插件及 schema 相对 DEF-12 基线均未改动。

## 2. 原始责任合同及业务映射

完整 DEF-12 原始合同、原始路线图及追溯矩阵副本见 `v2/verification/def12/`。路线图原件 SHA-256 为 `dcb7bdbbb267feb8daddb105a1d160532da00a6b994e96e6a4f70fe7d187abe1`；摘录见 [DEF12_SOURCE_CONTRACT.md](../verification/def12/DEF12_SOURCE_CONTRACT.md)。

原责任逐项对应 FUNC-31（工作流定义）、FUNC-06 / REQ-05（工作空间关联）、FUNC-35（情境规则）及 FUNC-40（统一关闭门）。没有为 DEF-12 虚构新的业务功能或 FUNC 编号。

## 3. 根因与最小整改

| 责任 | 根因 | 实施 |
|---|---|---|
| 工作流步骤摘要误标 | `_public_item()` 只查本地 `ALLOWED_STEP_TYPES`；已支持的跨模块步骤命中默认“不可编辑步骤” | 仅合并本地及跨模块显示名称；未知类型明确显示“未知步骤类型”。`_definition_is_supported()`、可编辑资格、权限及运行路径不变 |
| 工作空间 route 收藏候选必败 | 全局收藏允许 `route`，但关联层 `_FAVORITE_KINDS` 明确不允许 route；候选读取没有应用该集合 | `favoriteOptions` 只展示关联层接受的 workspace/skill/application/directory；保留全局 route 收藏与关联写入校验，不改 schema 或后端合同 |
| 情境草稿缺统一关窗检查 | `ScenarioInsightBridge` 有 `dirty`，但没有 `prepareClose` slot，且 `main.py` 的生命周期检查未登记该 Bridge | 添加返回 `not _draft_dirty` 的只读关闭预检，按原 dirty 状态拒绝；在自动化最终关闭门之前登记。失败时不清草稿、不关闭服务、不写入数据 |
| 情境条件显示原始 JSON | 情境卡标签直接调用 `JSON.stringify` | QML 按固定字段显示中文标签与值；空条件显示“未附加条件”；未知字段以数量提示需核查；未知值与非对象数据显示需核查/无法核实，不输出原始对象或内部值 |

`App.qml` 已有的情境草稿导航/关窗确认对话框及 `install_scenario_navigation_guard` 保持原样；用户继续编辑或明确取消/保存后仍按原路径处理。新增生命周期门是后备保护，不代替既有确认交互。

## 4. RED / GREEN 定向证据

可复现脚本和原始输出见 `v2/verification/def12/probes/` 与 `evidence/`。

| 场景 | 基线 RED | 候选 GREEN |
|---|---|---|
| 跨模块步骤摘要 | `workspace_check`、`approval` 被显示为“不可编辑步骤”，尽管隔离模型探针将定义标为 supported | 显示“核对工作空间、等待人工审批”；本地步骤仍显示既有名称；未知步骤标为未知 |
| 收藏关联 | route 出现在工作空间关联下拉，调用保存返回 false，内存 SQLite 无关联行 | 下拉仅含4种后端合法类型；route 仍被拒绝且不写库；合法合成 workspace 收藏在内存 SQLite 成功保存 |
| 草稿关闭门 | 基线 Bridge 无 `prepareClose`，main 未登记场景检查；生命周期在 dirty=true 时允许关闭并调用 shutdown | Bridge slot 在 dirty=true 时拒绝；协调器停在 scenario-insight，草稿保持 dirty、Bridge 未关闭、closer 未运行；状态显式清洁后正常关闭 |
| 条件摘要 | 可见绑定输出 `条件：{"power_state":"plugged_in",...}` | QML 实际运行返回中文固定字段标签；覆盖组合、空值、错误枚举、未知字段、数组及 null |

基线脚本从 Git 对象 `ff1a08c1` 读取原文件执行/核对；候选脚本在当前代码运行。完整观察值分别保存在 `DEF12_RED_BASELINE_REPLAY.txt`、`DEF12_GREEN_SYNTHETIC_QT.json`。

## 5. 验证边界

- Python 3.12.4、PySide6 6.8.3；使用 `QT_QPA_PLATFORM=offscreen` 的 `QQuickView` 加载正式 `CoordinationPage.qml`，逻辑窗口 900×650。QML 运行时错误为0，真实条件格式函数按输入逐项核对。
- 使用合成步骤对象、合成 FavoritesStore 和仅存在于内存的 SQLite；未打开正式用户数据库或个人资料。
- `py_compile` 与 `git diff --check` 均 PASS。
- 未启动正式 `main.py`、真实正式服务装配、可见 Windows 产品窗口或外部程序；未做原生鼠标键盘验收。上述项目不得据本证据标为已通过。
- 未运行正式 pytest、EE01 或 static_only；未修改正式测试或批准节点。

## 6. DEF-08～11依赖及责任继承

- DEF-08 的文件搜索/重命名安全实现没有被调用、修改或开放；仍 `PARTIAL`，FILE-CORE03 仍 `LOCKED`。
- DEF-09 的43项目录和状态映射未改；仍 `IMPLEMENTED / REVIEW PENDING`。
- DEF-10 的 #33/#35 路由和待审批面板未改；未开放 manual-run。
- DEF-11 的窗口尺寸参数与 Product profile 逻辑保留；`main.py` 仅在生命周期检查元组内新增一项。
- 不修改44项业务评级、V1、数据库 schema、权限、安全锁或历史责任。

## 7. 累计 Pin 影响（未同步）

机读明细及可复算脚本见 `DEF12_PIN_IMPACT.csv`、`pin_impact_probe.py`。

- 5个变更源码文件共有 **32条直接 Pin 引用**，覆盖 **23个批准范围 / 316个预期节点**；范围名详见汇总文件。该数是目录引用并集，不表示测试执行或通过。
- workflow、main、CoordinationPage、scenario bridge 的相应 Pin 在开工基线已失配；workspace associations 的2条 Pin 原先匹配，但对应两个范围也早已存在 main.py Pin 失配。按唯一范围/节点与既有累计账本去重后，本轮累计范围和节点增量为 **0**。
- `test_scopes.json`、`approved_nodes.json`、`test_runner.py` 与安全插件均未修改。Pin 未同步。`approved_nodes.json` SHA-256：`3e306f1ee43da05e596c4662dd1fef5c0404dcfd3cabd34602a95072ea9f8268`；`test_scopes.json` SHA-256：`fb5a49b909c8ac23bf196bde632c493f133283cd0c03f108f320149923500073`；`test_runner.py` SHA-256：`624afeccbeee4b5454bff12c5c8653b0195b4eb429e4f8100fdd4050f397ea2a`。

## 8. 文件清单与剩余责任

产品差异：

- `v2/app/domain/workflow_center_lab.py`
- `v2/app/domain/workspace_associations.py`
- `v2/app/main.py`
- `v2/app/scenario_insight_bridge.py`
- `v2/app/qml/pages/CoordinationPage.qml`

验证及源档：`v2/verification/def12/`。累计状态账本、44项评级和 DEF-09～11 原证据均保留。

Windows 原生实机和正式服务装配仍待后续集中验收；当前候选交由总控初审，不自行关闭 DEF-12。DEF-08～11 状态、FILE-CORE03 LOCKED、V03B UNRESOLVED、N-05 PARTIAL、D-UAT02-02 OPEN 及其他既有责任保持不变。

