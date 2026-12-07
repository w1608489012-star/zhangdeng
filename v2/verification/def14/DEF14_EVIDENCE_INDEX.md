# DEF-14 证据索引

产品候选：`6cffd037a26361293babe69db6530e4969c3015f`。每个证据的 SHA-256 见同目录 `SHA256SUMS.txt`。

| 责任/材料 | 证据 | 范围及限制 |
|---|---|---|
| 原始路线图与业务映射 | `DEF14_SOURCE_CONTRACT.md`、`source/`、`evidence/DEF14_SOURCE_INTEGRITY.csv` | A/B/C/I 副本与原件逐字节一致；路线图原件 SHA 见合同。 |
| 文件日期条件 | `qml-input-probe.json`、`date-filter-component.png`、`files-page-date-integration-probe.json`、`files-page-date-900.png`、`files-page-date-1366.png` | 实际 FilesPage QML + 合成 Bridge + Qt 键鼠事件；offscreen，不是桌面 UAT。 |
| 星期选择 | `qml-input-probe.json`、`automation-weekday-controls.png` | 正式 AutomationPage 控件及合成 Bridge；不启动调度或任务。 |
| 目录型工作流 | `workflow-directory-probe.json` | 合成目录和隔离服务；验证授权、撤销与重新授权，不运行工作流。DEF-08 安全责任仍开放。 |
| 迁移 GUI | `migration-gui-probe.json`、`migration-wizard-preview.png`、`migration-wizard-confirmation.png` | Qt Widgets offscreen + Fake service；不访问文件。 |
| 迁移服务 | `migration-service-synthetic-probe.json` | 真实 `ProfileMigrationService` + 临时合成 V1 SQLite；确认/取消结果均已核对；临时目录自动清理。不是 GUI 到服务端到端原生验收。 |
| Windows 安装包 | `evidence/DEF14_PACKAGE_VERIFICATION.json` | ZIP CRC 与入口静态检查；未安装、启动或签名。完整安装包由最终交付 ZIP 单独携带。 |
| 源码差异 | `evidence/DEF14_SOURCE_DIFF.patch` | `6778dcd` 到 DEF-14 产品提交的完整差异。 |
| 直接 Pin 影响 | `evidence/DEF14_PIN_IMPACT.csv`、`DEF14_PIN_IMPACT_SUMMARY.json` | 对 10 个变更文件的直接 Pin 消费者分析。 |
| 累计 Pin 影响 | `evidence/DEF14_CUMULATIVE_PIN_LEDGER.csv`、`DEF14_CUMULATIVE_PIN_SUMMARY.json`、`probes/cumulative_pin_impact_probe.py` | 对 29 个 approved 范围只读复算；排除 5 个 `static_only`，不运行测试、不更新 Pin。 |
| 复现脚本 | `probes/` | 合成/离屏探针脚本；运行结果保存在对应 JSON，脚本不代表正式批准测试。 |

全部屏幕图均为隔离 Qt 渲染证据；没有将其标为真实 Windows 鼠标、键盘、IME、安装、启动或 DPI 验收。
