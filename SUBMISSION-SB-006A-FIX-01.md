# SB-006A-FIX-01 候审提交

已按定点整改范围修复场景建议复核及 v10→v11 场景 schema 保护，schema 仍为 v11。

交付文件：

- 完整源码：`SB-006A-FIX-01-source.zip`
- SHA-256：`SB-006A-FIX-01-source.zip.sha256`
- 整改说明：`SB-006A-FIX-01.md`
- 测试报告：`TEST-RESULTS-SB-006A-FIX-01.md`
- 总控提供的独立脚本、红灯基线及复验输出：`test-results/SB-006A-FIX-01-*`

本地 pytest 全量 340 项通过，编译与 CLI 导入检查通过。总控独立脚本的第一项通过；第二项的迁移拒绝断言通过，但其最后的 `foreign_key_check` 对它自己创建的无主键外键父表报 `foreign key mismatch`。此结果已如实记录，等待总控裁定，不宣称本轮验收 PASS。

未开展 Windows 实机测试；未启动 SB-006B；未扩大功能范围。本轮施工停止，等待总控独立复验。

源码 ZIP 已通过完整性检查及解包后复测（340 项通过）；最终归档 SHA-256 以 ZIP 同目录 sidecar 为准。
