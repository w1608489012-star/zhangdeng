# FINAL-BATCH05 DEF 系列集中独审交接索引

## 使用说明

本索引只指向已有原始报告、源码差异和验证证据，不重跑历史验收，不替代 Antigravity 独立审查，也不调整总控裁决。当前最终候选为 DEF-14 产品提交 `6cffd037a26361293babe69db6530e4969c3015f`，归档 HEAD、Tree、App Tree、Bundle 与交付 ZIP 身份见同包 `GIT_RECEIPT.md`。

## DEF-01～07：总控已关闭

| 责任 | 当前裁决 | 主要证据入口 |
|---|---|---|
| DEF-01 持久化工作空间身份与恢复 | CLOSED | `v2/construction/FINAL_BATCH05_FULL_PRODUCT_INTEGRATION_FIX01_REPORT.md`、`FIX02_REPORT.md`、`FIX03_REPORT.md`、`FIX04_REPORT.md`；后续快照/初始化责任在 `FINAL_BATCH05_FULL_PRODUCT_INTEGRATION_PHASE02_FIX01_REPORT.md`、`PHASE02_FIX02_REPORT.md` 及 Phase02 附加证据。 |
| DEF-02 多工作空间启动预览 | CLOSED（仅该缺陷合同） | `v2/construction/FINAL_BATCH05_FULL_PRODUCT_INTEGRATION_PHASE02_FIX01_REPORT.md`、`PHASE02_FIX02_REPORT.md`。 |
| DEF-03 文件定位权与私人资料搜索权分离 | CLOSED | `v2/construction/FINAL_BATCH05_FULL_PRODUCT_INTEGRATION_FIX02_REPORT.md`、`FIX03_REPORT.md`、`FIX04_REPORT.md`。 |
| DEF-04 剪贴板 Bridge 可用状态 | CLOSED | 同上，重点 `FIX02_REPORT.md` 与 `FIX03_REPORT.md`。 |
| DEF-05 任务/权限记录完整性 | CLOSED（审计快照等后续分支责任以其专项报告状态为准） | `v2/construction/FINAL_BATCH05_FULL_PRODUCT_INTEGRATION_FIX03_REPORT.md`、`FIX04_REPORT.md`、`FINAL_BATCH05_FULL_PRODUCT_INTEGRATION_PHASE02_FIX01_REPORT.md`、`PHASE02_FIX02_REPORT.md`。 |
| DEF-06 设备采样间隔 | CLOSED | `v2/construction/FINAL_BATCH05_FULL_PRODUCT_INTEGRATION_PHASE02_FIX01_REPORT.md`、`PHASE02_FIX02_REPORT.md`。 |
| DEF-07 设备监测关闭 Qt 调用合同 | CLOSED | 同上。 |

上述关闭仅限对应合同；不等同于整体验收或发布准入。历史报告中的测试/Pin 数字需结合各报告日期及计数口径阅读。

## DEF-08：PARTIAL 挂账

原实现、已验证候选与限制见：

- `v2/construction/FINAL_BATCH05_FULL_PRODUCT_INTEGRATION_PHASE02_FIX02_SUPPLEMENT01.md`
- `v2/construction/FINAL_BATCH05_FULL_PRODUCT_INTEGRATION_PHASE02_FIX02_REPORT.md`
- 最早只读重命名预览报告：`v2/construction/FINAL_BATCH05_FULL_PRODUCT_INTEGRATION_PHASE02_FIX01_REPORT.md`

FIX02/FIX03 的完整原始安全包和原生复验材料仍由总控指定的外置 handoff 归档保存；本索引不复制、改写或替代这些历史原件。当前仓库没有把它们包装成 DEF-14 新证据。

仍保留：`DEF-08-TOCTOU01`、`DEF-08-SEARCH-TOCTOU01`、`OBS-PK-TOCTOU01`、`OBS-HANDLE-RELEASE01`、`OBS-PRECHECK-STAT01`；真实文件/目录符号链接 ENV-BLOCKED，旧版 Windows 兼容实机 UNVERIFIED。`FILE-CORE03 LOCKED`。DEF-14 没有关闭或修改这些责任。

## DEF-09～14：逐项交付与待审责任

| 责任 | 状态 | 产品提交 / 源码差异 | 原始合同、定向证据与待审事项 |
|---|---|---|---|
| DEF-09 43 项入口真实状态 | IMPLEMENTED / REVIEW PENDING | 产品 Commit `0ab61576abcff6be464f42321e61ec3a573eeb2f`；报告 `v2/construction/FINAL_BATCH05_PHASE02_DEF09_REPORT.md`，其中列出两文件差异及状态映射。 | 原合同摘录 `v2/construction/DEF09_CONTRACT_EXTRACT.md`；证据见 DEF09 报告和相邻 `DEF09_TEST_CONTRACT_DEPENDENCIES.md`。待统一独审：与旧 GUI 断言/Pin 的合同冲突、正式服务态与 Windows 原生入口验收。DEF-08 保持 PARTIAL。 |
| DEF-10 自动化计划与工作流审批页接线 | IMPLEMENTED / REVIEW PENDING | 产品 Commit `f583045f0fdcb8f3d85bebf6d7ee7dd3cc908eab`；报告/差异在 `v2/construction/def10_evidence/`。 | 合同 `DEF10_SOURCE_CONTRACT.md`；验证 `def10_route_probe.py`、`def10_route_probe_result.txt`。未证明真实待确认计划/审批数据接入；真实 Bridge、可见 Windows 鼠标键盘及旧测试合同仍待集中复核。 |
| DEF-11 `--dev-window-size` 启动模式陷阱 | IMPLEMENTED / REVIEW PENDING | 产品 Commit `ff1a08c13ad13d33563a3ec2c11375074c077a72`；仅改 `v2/app/main.py`。 | 报告 `v2/construction/def11_evidence/FINAL_BATCH05_PHASE02_DEF11_REPORT.md`；合同 `DEF11_SOURCE_CONTRACT.md`；参数探针及 Pin 账本在同目录。函数级模拟通过，不是正式程序 Windows 原生启动验收。DEF09/10 ZIP 与 Bundle 核验见 `DEF09_DEF10_ARCHIVE_VERIFICATION.md`。 |
| DEF-12 工作流摘要/收藏关联/场景关闭/中文条件 | IMPLEMENTED / REVIEW PENDING | 产品 Commit `3513ca33d6d90553ab151317a101dbf4a56f1697`；五个 V2 文件差异。 | `v2/construction/FINAL_BATCH05_PHASE02_DEF12_REPORT.md`、`v2/verification/def12/DEF12_SOURCE_CONTRACT.md`、`DEF12_SOURCE_DIFF.patch`、RED/GREEN 探针。离屏合成服务，不是正式数据库/Windows 原生验证。 |
| DEF-13 首页口袋/摘要/设置状态/#22 | IMPLEMENTED / REVIEW PENDING | 产品 Commit `ec49dc3f3a214e765ec7ad4e696781e9422eb332`；三份 QML 差异。 | `v2/construction/FINAL_BATCH05_PHASE02_DEF13_REPORT.md`、`v2/verification/def13/DEF13_SOURCE_CONTRACT.md`、`evidence/` 下探针和 Pin 影响。未做真实服务装配与可见 Windows UI 验收。 |
| DEF-14 文件日期/星期、目录工作流、安装与迁移 GUI | IMPLEMENTED / REVIEW PENDING | 产品 Commit `6cffd037a26361293babe69db6530e4969c3015f`；10 个产品/打包文件，差异见 DEF14 报告与 `evidence/DEF14_SOURCE_DIFF.patch`。 | 合同 `v2/verification/def14/DEF14_SOURCE_CONTRACT.md`；探针/截图与包见 `v2/verification/def14/` 和最终 ZIP。没有真实工作流运行；安装包未安装/启动，真实迁移档案未读。 |

DEF-08 维持 PARTIAL；DEF-09～13 继续等待集中独审；DEF-14 仅为候选。无一项在本索引中被宣布关闭。

## 测试合同与 Pin 治理

- 批准基线：29 个 approved scopes / 380 nodes；5 个 `static_only` 范围继续锁定。
- 本轮对 29 个 `execution=approved` 范围/380 节点做只读复算：目前 25 个范围/328 节点受 211 条失配源码 Pin 引用影响，涉及 53 个唯一源码文件。与 DEF-14 开工基线相比，新失配为 0、修复为 0。5 个 `static_only` 范围/1002 节点被排除，未执行。历史较早报告中的 51 文件/207 引用为旧时点数据；本次复算账本优先，见 DEF14 的 cumulative Pin CSV/JSON。
- DEF-14 直接复算：10 个产品/打包文件中 3 个被当前批准清单哈希引用；12 条直接引用覆盖 10 个去重范围/163 节点。12 条引用施工前已全部 stale；本轮新增 stale 引用为 0。其余 7 个改动文件在清单中没有 Pin。见 `v2/verification/def14/evidence/DEF14_PIN_IMPACT.csv` 与摘要。
- 本轮未修改正式测试、`test_scopes.json`、`approved_nodes.json`、runner、安全插件或批准节点；未同步 Pin，未跑正式 pytest、EE01 或 static_only。
- 历史 GUI 合同迁移、缺 Pin 文件、外部 `@v09` Pin 来源未验证等责任继续登记在既有测试治理报告，不因本轮样板/合成探针变为通过。

## 安全与管理继承

保持 `FILE-CORE03 LOCKED`、`V03B UNRESOLVED`、`REM-005 MITIGATED`、`D-UAT02-02 OPEN`、`N-05 PARTIAL`、`LAT-02 PARTIAL` 及其它历史状态。没有修改 V1 源码；DEF-08 原有 V1 限定例外的历史差异仅作为挂账证据，不视为解冻。

全产品工程语言专项由 Antigravity 后续独立开展；不以 DEF-14 新文案完成标记替代该专项。
