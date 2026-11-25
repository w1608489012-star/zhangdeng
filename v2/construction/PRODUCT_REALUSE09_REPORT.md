# PRODUCT-REALUSE09｜设备监测与诊断真实使用闭环报告

## 施工身份与结论

- 仓库：`w1608489012-star/zhangdeng`
- 分支：`v2-product-realuse09`
- 父 Commit：`94df6df52c29047e7e8ad207236a66b55b0b7119`
- 父 Tree：`f41628219b21a471b5272f345615601a1a4fc575`
- 施工前从 GitHub 读取分支和 Commit，父 SHA 与 Tree 均匹配。
- 程序性状态：隔离监测/历史专项 **PASS（9/9）**；EE01 效率烟测 **PASS（15/15）**。
- MMLR：Model **PASS（本批覆盖的隔离数据合同）**；Material **PARTIAL（沿用已有界面，本批未做可见检查）**；Lighting **PASS（限额、未知与清理反馈有程序证据）**；Rendering **NOT_RUN（没有真实窗口验收）**。
- 整体真实使用与长时性能结论：**PARTIAL**。本批没有触碰正式数据库或个人资料，没有启动真实 GUI。

## 实际实现

1. 设备实验可以加入已有 REALUSE04 持久应用/工作空间会话，并复用该会话的隔离 SQLite 和资源所有者；设备实验仍由显式 `--dev-device-lab` 开启。默认演示模式不启用采样。现有持久文件目录、私人资料及个人技能接线保持各自原有边界，不把私人资料数据库并入主库。
2. 采样仍由 V1 sampler/monitor/LocalStore 提供。Bridge 保持单一计时器；软件启动时不采样，用户必须显式开始。暂停与恢复复用现有会话。持久应用实验会话中的采样间隔仅保存到该 V2 隔离根下的偏好文件；新建偏好 Store 可重新读取该值。
3. 趋势继续由 V1 `TrendAnalyzer` 负责统计。历史读取有界为最近 12,000 条样本与 10,000 条候选事件；图表最多展示 1,000 点。缺失值、采样空档和截断窗口不会被补成虚假连续数据。
4. 设备档案沿用 V1 来源与时间事实。某项本次未读到而数据库仍有旧值时，展示为历史未核实，不标成本次成功。
5. DEVICE-CORE04 的 V1 `DiagnosticsService`、健康报告与现有健康记录功能接到同一设备实验数据库/隔离输出根；没有另建监测或诊断引擎。健康报告明确标出截断范围、候选事件与人工记录，不输出笔记正文或完整设备事实值。
6. 为长期增长提供旧采样记录的显式预览、取消与确认清理；确认只清除预览所绑定的采样行，不清理档案事实。清理处于 UNKNOWN 时，采样间隔修改继续阻断，直至只读复核。
7. 笔记数量改用有界查询，不对健康笔记做无限制全表计数。QML 采样间隔标签显示真实选项值，不把 300/900/3600 秒误称为固定“每 N 秒”。

实验模式的配置形式为：

```text
--dev-isolated-db --dev-workspace-user-app-lab --dev-app-workspace-persistent --dev-device-lab
```

它表示本地隔离持久实验会话，不表示正式用户数据库。文件目录和知识/技能功能沿用该持久会话已有的独立授权及存储策略；本批没有调用真实文件操作、应用启动或工作流运行。没有执行此命令打开窗口。

## 真实测量与限制

性能记录：`v2/tools/evidence/product-realuse09-performance.json`。环境为 Windows Python 3.12.4、win32；测量在单一进程、隔离 SQLite 中完成。

| 观察项 | 实测 | 说明 |
|---|---:|---|
| 监测启动 | 10.210 ms | 单次调用 |
| 单次只读设备采样 | 7.922 ms | 一条样本；没有把原始设备标识或指标值写入证据 |
| 历史查询 | 7.588 ms | 12,005 条合成样本、10,005 条合成事件，读取受 12,000/10,000 上限约束 |
| 关闭调用 | 0.399 ms | Bridge 停止路径观测，不代表整个应用退出耗时 |
| 工作集 | 开始前 74,940,416 B；开始后 75,190,272 B；采样后/暂停时 75,575,296 B；关闭后 76,148,736 B | 关闭后工作集高于起始值；单次 RSS/工作集受运行时分配和系统缓存影响，不能据此宣称内存已释放，也不足以诊断泄漏 |

计时器停止、采样会话关闭和数据库连接关闭有程序断言；持续数小时运行、长期内存曲线、多个设备/系统环境的性能尚未验证。应用数据库对样本提供人工确认清理，但异常事件和健康记录尚无自动归档/保留策略。这是长期数据治理缺口，不做自动删除。

## RED/GREEN 与测试证据

全部测试只通过 EE01 命名入口。隔离环境：Python 3.12.4、pytest 7.4.4、PySide6 6.8.3；Qt offscreen 仅用于程序性 QML 测试。

- 新增 `product_realuse09` 精确范围 9 个节点。首轮收集通过；首轮运行 8 PASS / 1 FAIL。失败节点 `test_large_history_reads_are_bounded_and_report_limits_are_honest` 中，报告实际用语为“候选事件状态最多统计最近 10000 条事件”，测试误要求另一种“最近最多 10000 条”的子串。生产报告正确说明统计窗口；修正的是测试断言文案，不修改业务结果或放宽数据边界。原始失败日志保留于 `v2/tools/evidence/ee01-20261125T003133258637Z-run.log`。
- 最终 `verify product_realuse09`：9 节点收集成功，见 `ee01-20261125T004132533803Z-collect.log` 和摘要。
- 最终 `run product_realuse09`：9 PASS、0 FAIL、0 ERROR、0 SKIP，执行 2.750 秒；见 `ee01-20261125T004135276252Z-run.log`、摘要。
- `verify efficiency_smoke`：15 节点收集成功，见 `ee01-20261125T004140784988Z-collect.log`。
- `run efficiency_smoke`：15 PASS、0 FAIL、0 ERROR、0 SKIP，执行 0.922 秒；见 `ee01-20261125T004143073325Z-run.log`、摘要。
- `python -m compileall -q v2/app`：PASS。`git diff --check` 与原生 `git status`：BLOCKED，本地导出目录没有 `.git` 元数据；本报告不把 GitHub API 写入称为原生 Git push。
- EE01 摘要中的 `baseline_sha=50e7e2c20c3f007ee7e25c2bc4f930eda3fcdfe4` 是继承测试入口记录的固定工具基线，不是本批 Git HEAD。真实父提交身份由 GitHub 分支/Commit/Tree 读取确认；新范围的源码哈希由 EE01 记录。静态与空白检查摘要见 `v2/tools/evidence/product-realuse09-static-check.json`。

本批只读核验父提交的 GitHub `approved_nodes.json`：27 个原范围、1,273 个节点的每个有序节点数组均与本地继承数组一致；追加 `product_realuse09` 9 个节点，总数 1,282。五项 `static_only`（`v2_full`、`knowledge`、`app_security`、`v1_safe`、`v09_safe`）仍保持锁定且没有运行。逐范围计数/哈希见 `v2/tools/evidence/product-realuse09-node-inheritance.json`。`efficiency_smoke` 的守卫回归保留五项限制。

测试覆盖：模式互斥和持久会话准入、偏好文件跨 Store 回读且不自动采样、显式启停/暂停恢复、隔离样本与人工健康记录的重新读取、设备事实新鲜度、12,005/10,005 大数据夹具限额与脱敏报告、样本清理取消/确认、清理 UNKNOWN 守卫、一次真实只读系统采样及资源观察、QML 标签/截断提示。

## 修改路径

- V2 接线与领域层：`v2/app/main.py`、`v2/app/device_monitor_bridge.py`、`v2/app/device_history_bridge.py`、`v2/app/domain/device_monitor_preferences.py`、`v2/app/domain/device_history.py`、`v2/app/domain/device_history_cleanup.py`、`v2/app/domain/device_core04.py`。
- QML：`v2/app/qml/pages/DeviceLivePanel.qml`、`v2/app/qml/pages/DeviceTrendsPanel.qml`。
- 测试与门禁：`v2/app/tests/test_product_realuse09.py`、`v2/tools/test_runner.py`、`v2/tools/tests/test_test_runner.py`、`v2/tools/test_scopes.json`、`v2/tools/approved_nodes.json`。
- 证据和台账：`v2/tools/evidence/product-realuse09-performance.json`、`v2/tools/evidence/product-realuse09-node-inheritance.json`、`v2/tools/evidence/product-realuse09-static-check.json`、本批 EE01 原始日志/摘要、`v2/verification/V2_COVERAGE01_43_UI_MATRIX.md`、`v2/verification/V2_COVERAGE01_FUNCTION_LEDGER.md`。
- V1 `src/` 与原有 V1 测试未纳入修改。

## 验收矩阵与未完成项

| 项目 | 状态 | 依据/边界 |
|---|---|---|
| V1 监测/档案与隔离会话复用 | PASS（程序性） | V1 sampler、monitor、LocalStore；显式采样与隔离库事实回读 |
| 间隔偏好持久化及默认不采样 | PASS（程序性） | 临时隔离根，新建 Store 回读；无启动自动采样 |
| 趋势有界读取及缺测/空档表达 | PASS（程序性） | 12,000 样本、10,000 事件、≤1,000 图表点合成测试 |
| 健康观察/笔记的持久回读 | PASS（程序性） | 新建 Monitor Bridge 会话后独立 SQLite 查询 |
| 本地诊断及报告在持久会话中的可见操作 | NOT_RUN | 本批没有启动 Qt 可见窗口；DEVICE-CORE04 既有接线被复用，完整可见操作仍待最终 GUI 验收 |
| 长期 DB 增长治理 | PARTIAL | 样本有界清理；事件/健康记录无自动归档，未做自动删改 |
| 性能与资源释放结论 | PARTIAL | 仅单机单次测量；关闭后工作集未回落，不能认定内存已释放 |
| 900×650、1366×768、DPI、鼠标键盘和关闭实机验收 | NOT_RUN | 本批不做可见 GUI 验收；离屏程序结果不抵扣 |
| V03B / FILE-CORE03 | UNRESOLVED / LOCKED | 状态保持不变 |

## Git 交付身份

本地源代码目录为 GitHub 导出副本，没有 `.git`，故原生 Git checkout/status/diff/push 均为 **BLOCKED**。远端分支在施工前为指定父 Commit/Tree。源码、测试、覆盖台账、报告初版及证据提交为 Commit `281d29357a47c6083a482a83aee944e8032bc81e`，Tree `ccb8d1d47c16bc9280bee2807e109aa67afd6530`，父 Commit 为指定基线 `94df6df52c29047e7e8ad207236a66b55b0b7119`。本批通过 GitHub Git Data API 创建提交并按预期父 SHA 更新分支；这不是原生 `git push`。为记录此身份而产生的报告补记提交仅改报告，最终分支 HEAD/Tree 在交付消息中给出。

回退锚点：父 Commit `94df6df52c29047e7e8ad207236a66b55b0b7119`。不合并、不发布。
