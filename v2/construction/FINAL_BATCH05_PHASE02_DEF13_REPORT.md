# FINAL-BATCH05-PHASE02-DEF13 施工报告

## 1. 结论

DEF-13 已按原合同完成最小 QML 接入修正，状态提交为 **IMPLEMENTED / REVIEW PENDING**，等待总控初审及 DEF-14 准入裁决。本报告不调整44项业务评级，不宣布任何历史责任关闭，也不代表 Batch 05 通过。

本轮只修改 `HomePage.qml`、`SettingsPage.qml`、`AllFeaturesPage.qml` 三个产品文件。未修改 V1、Python 后端、正式测试、Pin、`test_scopes.json`、runner、安全插件、数据库 schema 或批准节点。

## 2. 基线与合同来源

- 分支：`v2-final-batch05-layout-redesign-implement01`
- 用户指定产品基线：Commit `3513ca33d6d90553ab151317a101dbf4a56f1697`，Tree `c5468706d995eda8e976bcc6969323e366097657`，App Tree `157acd6843d8dece59155af965553501fcb5cb81`
- 开工时最新文档 HEAD：`042308a8579de430b6023a7ac81e4097a1b60548`；其产品 App Tree 与指定基线一致，工作树洁净。
- 原始责任路线图：`DELIVERABLE_I_DEFECTS_IMPACT_AND_REMEDIATION_ROADMAP.md`，SHA-256 `dcb7bdbbb267feb8daddb105a1d160532da00a6b994e96e6a4f70fe7d187abe1`。
- 同批来源：交付物 A SHA-256 `4b27f38d1f4ff775d9fb0e58889e26e7c34ce715f766f691d2d1c75590be24e5`；B `127edf8b712b55bfc9320123e7cb51dbfc40812ff69be925f5dc453e24847175`；C `da9655055f4948028589df67976578cfe3acb76b59b2c5af9a42c36dcaafac02`。原件副本保存在 `v2/verification/def13/source/`。
- 依赖核验：DEF-08 维持 PARTIAL 且 FILE-CORE03 继续 LOCKED；DEF-13 没有调用文件搜索、重命名预览或文件执行服务。DEF-09 的动态状态映射作为基础继承；DEF-10～12 的业务代码不变。
- DEF-09～12 的既有归档校验结论记录在 `DEF13_ARCHIVE_INTEGRITY.txt`：DEF09 21项、DEF10 9+7项、DEF11 13+10项、DEF12 外层2项及 ZIP 内22项全部通过；DEF12 Bundle 历史可验证，归档 HEAD App Tree 与本轮输入基线一致。原归档和校验清单未回写。

原始 DEF-13 涉及 FUNC-01、FUNC-02、FUNC-03、FUNC-28 与 REQ-01、REQ-03：修复四次元口袋路由、区分首页运行概览和近期任务摘要、让设置状态反映真实服务来源，以及消除 #22 通用技能目录在演示模式的连接假阳性。

## 3. 最小源码差异

### HomePage.qml

- 四次元口袋 `homePocketTools` 保留 objectName、可访问身份及原点击信号，只将路由从 `all` 改为 `device`。依据是 V0.15 冻结原型第四入口 `data-route="device"`，当前按钮文案与图标也描述设备状态；协调摘要仍保留原有独立入口。
- 将运行概览移入近期任务卡，保留 `homeRunSummary` 和 `homeTaskSummary` 两个稳定对象。前者呈现当前已读取记录数量/历史读取状态，后者保留原来的最近任务状态和 UNKNOWN/失败说明，不再重复输出同一摘要。
- 新增 `refreshHomeHistory()`，仅在非 demo 会话、工作空间与历史桥均启用且当前空间身份有效时，调用既有只读 `refreshForWorkspace(selectedId)`。页面完成后通过 `Qt.callLater` 刷新；不会创建任务、写入数据库或启动执行。隔离探针证明空历史状态在刷新后变为当前合成工作空间的一条记录；demo 状态不调用刷新。

### SettingsPage.qml

- “常用入口”描述管理位置和权限边界，状态直接取 `FavoritesBridge.diskStatus`；颜色按 `statusCode` 区分已读取、正常缺省和失败/未知，未创建新的设置开关。
- “历史与审计”说明改为当前会话已接入的只读历史，不再声称只有实验模式可查看；`historyStatus()` 仍按 `fileTaskHistory`、`workspaceHistory` 的真实 `enabled` 状态显示。
- “诊断与日志”明确本页不提供日志导出/清理，自检及健康报告从设备页发起；状态由 `DeviceCore04Bridge.enabled/state` 得出，区分未接入、运行、失败、未知与已接入，不把页面存在当作服务可用。

### AllFeaturesPage.qml

- #22 先核验 `skillCatalog.connected`；断连继续显示断连，缺桥或未知会话显示 UNKNOWN。只有连接成立后才读取 `shell.sessionMode`：demo 显示演示模式，正常连接会话保留原有条件可用语义。没有把可连接等同于可运行。

## 4. RED/GREEN 定向证据

| 责任 | RED（输入基线/原候选） | GREEN（本候选） | 结论边界 |
|---|---|---|---|
| 四次元口袋路由 | 对基线 `3513ca33` 的隔离 Qt QML 按钮执行鼠标点击，实际 `navigate` 值为 `all`。 | 相同窗口和合成数据下点击仍为单次信号，实际路由为 `device`。 | 隔离 Qt 鼠标事件，不是 Windows 原生实机验收。 |
| 首页重复摘要与冷启刷新 | 正式会话合成桥显示两张不同卡片，`homeRunSummary` 与 `homeTaskSummary` 文本完全相同；刷新调用0次。 | 合并到一张卡片；运行记录数量和最近状态文本不同；启动时对合成桥调用一次 `refreshForWorkspace("WS-SYNTH-01")`，观察桥从0条/未选空间变为该空间1条记录。 | 桥为合成替身；未装配正式数据库或真实任务数据。demo 会话刷新调用为0。 |
| 设置页服务状态 | 基线静态证据显示常用入口及诊断状态硬编码为“尚未接入”，历史说明限定实验模式。 | SettingsPage 隔离 QML 探针分别覆盖收藏 loaded/missing/corrupt、工作空间/文件历史接入组合、诊断 disabled/idle/failed；状态文字和语义颜色随桥属性变化，QML 组件加载无错误。 | 只验证页面绑定与合成属性，不等价于正式模式真实服务装配。 |
| 全部工具 #22 | 原始隔离 QML 探针：demo 且 `connected=true` 被误报为 partial；demo 断连为 disconnected。 | demo+connected 显示 demo；demo 断连仍断连；product+connected 保持 partial 条件状态；product 断连仍断连；会话 UNKNOWN 显示 unknown。各场景 QML 加载无错误。 | 隔离合成桥，不执行技能或真实业务动作。 |

原始记录：`DEF13_RED_HOME_QML.json`、`DEF13_GREEN_HOME_QML.json`、`DEF13_RED_BASELINE.json`、`DEF13_RED_SKILL_STATUS_QML.json`、`DEF13_GREEN_SKILL_STATUS_QML.json`、`DEF13_GREEN_SETTINGS_QML.json`。探针脚本位于 `v2/verification/def13/probes/`。

## 5. 自动化锚点与 Pin 影响

按 `test_scopes.json` 对实际修改的三个产品源码文件逐项计算，结果见 `DEF13_PIN_IMPACT.json`：

- 直接引用三文件的 approved 范围：4个（`gui_closure04`、`product_realuse10`、`product_realuse14`、`final_batch01`），这些范围的批准节点数合计54。
- 唯一变化源码文件：3个；这4个范围内共有7条源码 SHA 引用。
- 7条引用在开工输入基线已全部不匹配，候选下仍不匹配；本轮新增 stale 引用为0。候选哈希与每条旧 Pin 均记录在机读账本中。以上是直接受影响范围计数，不是累计全仓失配总数，也不表示这些范围已运行。
- `test_gui_closure04.py` 第1670、1747行仍期待旧路由 `all`。该测试合同与按冻结原型修正后的 `device` 目标冲突，已登记为待集中测试合同治理；本令禁止修改测试，所以保持原样。
- `test_gui_closure01.py` 中 HomePage/AllFeaturesPage 的字面源哈希也不匹配输入基线，属于既有错配，不是 DEF-13 新增。`homeTaskSummary` 与 `taskSummaryText` 业务断言及稳定对象身份保持。
- `test_gui_closure03.py` 的设置页设备状态断言对应的设备服务逻辑、objectName 未修改。

未修改 `test_scopes.json`、`approved_nodes.json`、runner、正式测试及 Pin；未执行正式 pytest、EE01 或5个 static_only 范围。后续 Pin 同步必须在独立授权及测试合同治理下进行。

## 6. 安全、业务与继承责任

- 保持六大导航、43项稳定入口及对象身份；首页导航只改变既有口袋点击目标，不添加执行行为。
- 历史调用限于已选空间的既有只读刷新接口；演示会话明确跳过。运行任务状态文本及已有草稿/UNKNOWN合同未修改。
- #22 的状态仅基于连接事实和会话模式；不会授权、启用或执行通用技能。
- 未访问真实用户库、私人资料、系统剪贴板或真实任务目标。
- DEF-08 继续 PARTIAL；DEF-09～12 均保持 IMPLEMENTED / REVIEW PENDING；不调整44项业务评级。FILE-CORE03 LOCKED、V03B UNRESOLVED、REM-005 MITIGATED、D-UAT02-02 OPEN、N-05 PARTIAL 等原责任保持。

## 7. 运行环境与限制

- 定向探针环境：Python 3.12.4、PySide6 6.8.3、`QT_QPA_PLATFORM=offscreen`。
- 首页探针逻辑视口1366×900；设置页900×650。均使用合成 QObject 桥，不连接正式服务或数据库。
- QML 页面已在探针中实例化；没有进行可见 Windows 鼠标/键盘验收、真实服务装配、真实窗口 DPI、IME、讲述人或用户数据验收。上述项目保持未验证，交由既定独立审查及原生验收路线处理。
- 没有运行正式 pytest、EE01 或 static_only；不以程序化探针替代正式回归或 Windows 原生验收。

## 8. Git 身份与交付状态

产品独立提交：`ec49dc3f3a214e765ec7ad4e696781e9422eb332`

- Tree：`3ebb417453684134d3a26cde0dc7cd9fce1dd296`
- Parent：`042308a8579de430b6023a7ac81e4097a1b60548`
- App Tree：`183f21a44eb147e5e3fb7b12462dc2a3cacdee4a`
- 产品变更文件：`HomePage.qml`、`SettingsPage.qml`、`AllFeaturesPage.qml`

证据提交、Git Bundle、交付 ZIP 及其哈希由后续附加交付回执记录。归档不会推送、合并或发布。施工后停在总控初审，不关闭 DEF-13 或其他责任。
