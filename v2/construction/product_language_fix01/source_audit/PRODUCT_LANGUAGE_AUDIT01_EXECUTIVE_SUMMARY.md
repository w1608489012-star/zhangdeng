# FINAL-BATCH05-PRODUCT-LANGUAGE-AUDIT01 执行摘要

- **专项编号**：`FINAL-BATCH05-PRODUCT-LANGUAGE-AUDIT01`（总控全产品工程语言专项排查令，独立于 DEF 系列，不使用 DEF-15 编号）
- **执行方**：Google Antigravity（只读独立排查，零修改产品源码/测试/Pin/schema）
- **精确审查基线**：
  - Branch：`v2-final-batch05-layout-redesign-implement01`
  - Product Commit：`9d6f9efadc4e5e02592fdd4b50505859f713f877`（Tree `93db55106f6ba692559bb86539a89f0a1d5e1c0b`）
  - Product App Tree (`v2/app`)：`17f51e248a34fc5b26f5dee6d63010f41efd964a`
  - Evidence HEAD：`c500b0dda19ba40af832a15f09e25606546c5c76`（工作树洁净，`REVIEW03` 归档 `15/15` 及 `SHA256SUMS.txt` SHA-256 `1e6f42d3...` 匹配）

---

## 一、核心排查发现速览

本专项突破原 DEF-09 的 75 文件范围，采用 **全仓静态/AST 数据流扫描（196 个源码与打包文件）+ 真实 PySide6 6.8.3 / Qt 6.8.3 隔离正式装配实测（24 个路由/子面板 + 42 个弹窗对象 + 蓝天/星夜双主题 + `MigrationWizard.exe` 图形界面）** 相结合的方法，得出以下核心结论：

1. **全产品排查覆盖规模**：
   - QML/JS 界面层：**57** 个文件（命中 **23** 个文件、**238** 处）；
   - V2 Python 产品层：**71** 个模块（命中 **52** 个模块、**1,082** 处）；
   - V1 后端服务层（`src/super_brain/`）：**63** 个模块（命中 **30** 个模块、**114** 处）；
   - Windows 打包/安装/卸载及独立迁移向导：**5** 个文件（`Install-V2.ps1`、`Uninstall-V2.ps1`、`build_v2_package.ps1`、`README.md`、`v2/tools/migrate_profile_gui.py`）。
2. **归并去重后的完整工程语言问题账本（共 `22` 项根因责任，不拆分注水）**：
   - **P1 高危：`13` 项**（`PLA-001`～`PLA-013`）—— 含正式模式关窗误报“退出时清理本次隔离数据库”、正式冷启动状态误报“仅合成数据与内存状态”、`FILE-CORE03`/`REALUSE04`/`DEF-14 候选`/`本批` 内部编号直出、剪贴板页残留“请勿在验收时读取真实私人内容”、独立迁移向导直出原始码 `migrated` 且缺失“授权归零+备份含私人资料”明示、Windows 安装/卸载全英文交互、以及设备/工作空间/应用/运行窗口/自动化/工作流/设置 7 大核心模块普遍泄露“隔离实验 / 临时隔离数据库 / 合成窗口 / `record_event` / `unknown` / `not_started`”。
   - **P2 中危：`8` 项**（`PLA-014`～`PLA-021`）—— 含个人技能卡、通用技能目录（`V1 SkillRegistry`）、协调与洞察（原始 `JSON.stringify` 与 `UTC`）、全部工具与 Ctrl+K（`UNKNOWN` / 过时“仅实验”描述）、开发容量单位（`64 KiB UTF-8`、`1,000,000 字节`、`0 至 6`）、设备图表 `UTC`、跨页面术语不统一及 V1 后端异常穿透。
   - **P3 低危：`1` 项**（`PLA-022`）—— 兜底占位页与未连接回退文案，同时明确划定原 `ENG-023` 真实实验/演示模式显式标识为**必须保留红线**。
3. **独立剥离的产品逻辑与安全语义问题（`6` 项：`PLS-001`～`PLS-006`，严禁仅改文字掩盖）**：
   - `PLS-001`：`ShellBridge` 初始化状态未按 `session_mode` 分流；
   - `PLS-002`：`App.qml` 与多个 `*_lab.py` 适配器把临时隔离库关闭逻辑直接复用到正式持久化会话；
   - `PLS-003`：`MigrationDialog` 缺失安全/隐私显式告知项与结果状态枚举映射；
   - `PLS-004`：`SettingsPage` 与 `FeatureCatalog.js` 硬编码过时能力描述（未反映 DEF-08 正式只读重命名预览与正式工作空间启动计划）；
   - `PLS-005`：自动化动作（`record_event`）、关窗状态（`unknown` / `not_started`）及情境条件（`JSON.stringify`）缺少结构化中文映射层；
   - `PLS-006`：`WorkflowCenterPage.qml` 549/557/565/657/664 行原有 Qt6 `undefined -> bool` 绑定告警。
4. **原 DEF-09 75 文件追溯结论**：
   - 原 24 个 QML/JS 文件中仅 **1** 个（`QuickControlPage.qml`）已归零、**23** 个仍有工程语言残留（其中 `AllFeaturesPage.qml` / `FeatureCatalog.js` 的 43 项状态分类逻辑已于 DEF-09 + CENTRAL-FIX01 闭环，但文字说明仍有残余）；原 51 个 Python 模块中 **1** 个（`application_catalog_bridge.py`）归零、**50** 个仍有残留。
   - 本专项还额外覆盖了原 75 文件之外的 **33** 个 QML/JS 组件、**20** 个 V2 Python 模块、**63** 个 V1 后端模块及 **5** 个安装/迁移交付文件。
5. **未发现新的重大安全绕过缺陷**（已发现的均为文案误导、告知缺失与状态/模式分流问题，均已完整保全证据并纳入账本与 `PLS-001`～`PLS-006`）。

---

## 二、8 项集中交付物索引

1. `DELIVERABLE_1_FULL_PRODUCT_LANGUAGE_AUDIT_REPORT.md` — 全产品工程语言排查总报告
2. `DELIVERABLE_2_26PAGES_AND_43ENTRIES_COVERAGE_MATRIX.md` — 26 页面及 43 入口覆盖矩阵
3. `DELIVERABLE_3_COMPLETE_ENGINEERING_LANGUAGE_LEDGER.md`（附 `.csv`） — 完整工程语言问题账本（`PLA-001`～`PLA-022`）
4. `DELIVERABLE_4_DEF09_75FILES_MIGRATION_AND_COVERAGE_MATRIX.md` — 原 DEF-09 语言责任迁移与覆盖矩阵（全 75 文件逐项追踪）
5. `DELIVERABLE_5_PRODUCT_UNIFIED_GLOSSARY.md` — 产品统一术语词汇表
6. `DELIVERABLE_6_INDEPENDENT_PRODUCT_LOGIC_AND_SAFETY_ISSUES.md` — 独立产品逻辑及安全问题清单（`PLS-001`～`PLS-006`）
7. `DELIVERABLE_7_CODEX_REMEDIATION_EXECUTION_GUIDE.md` — 可供 Codex 集中施工的整改建议与验收门槛
8. `DELIVERABLE_8_RAW_PROBES_IDENTITY_AND_SHA256SUMS.md` — 原始探针、界面证据、精确候选身份与 SHA-256 清单
