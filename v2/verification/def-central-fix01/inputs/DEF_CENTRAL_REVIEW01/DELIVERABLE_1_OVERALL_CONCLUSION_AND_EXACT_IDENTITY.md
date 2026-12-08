# 交付物 1：总体审查结论与精确受审候选身份

## 一、总体独立审查结论

- **建议裁决**：**`HOLD / CONDITIONAL REMEDIATION REQUIRED`**
- **集成与发布门禁建议**：继续维持 **`INTEGRATION BLOCK / NOT RELEASE READY`**。
- **是否自行关闭任何责任**：**否**。本轮不关闭 DEF-08～14 中任何一项，不调整 44 项业务完整性成熟度账本（维持 `PHASE02-REVIEW03` 权威分布：`A=9, B=17, C=3, D=9, E=2, F=2, G=2`），不解锁 `FILE-CORE03`，不启动 Batch 06。
- **核心依据**：
  1. 候选 Git 身份、提交祖先链、交付 ZIP、Git Bundle、安装包内容与 `6cffd037` 逐字节一致性全部核验通过。
  2. DEF-01～07 无回归；DEF-11、DEF-12、DEF-13 核心修复在真实运行环境下验证有效。
  3. 真实正式模式与合成负向实测暴露出 **2 项 P1 真实产品/安全缺陷**（`DCR01-DEF09-01` 缺失 `preferences.shortcutStatusCode` 致 `#43` 永久 `unknown`；`DCR01-DEF14-01` `data_migration.py` 迁移时未撤销 V1 `file_directory_grants` 致 `enabled=1` 授权穿透至 V2 库）以及 **2 项 P2 产品缺陷/残余**（`DCR01-DEF09-02` 冷启设备历史 3 入口误报 `unknown`；`DCR01-DEF10-01` `WorkflowCenterPage.qml` `preview` 占位页未接线仍输出矛盾文案），须先收口再行关闭与原生验收。

## 二、精确受审身份独立核验（全部 PASS）

原始探针证据：`evidence/01_step1_identity_and_zip.json`。

| 核验项 | 总控期望值 | 独立实测值 | 结论 |
|---|---|---|---|
| Branch | `v2-final-batch05-layout-redesign-implement01` | `v2-final-batch05-layout-redesign-implement01` | PASS |
| Product Commit | `6cffd037a26361293babe69db6530e4969c3015f` | `6cffd037a26361293babe69db6530e4969c3015f` | PASS |
| Evidence HEAD | `1bab50fd90efa363e60cf8144b639e768f0d676d` | `1bab50fd90efa363e60cf8144b639e768f0d676d` | PASS |
| Evidence Tree | `c7da718d5f91ba0b84d6300a86a8ca27f9d32b94` | `c7da718d5f91ba0b84d6300a86a8ca27f9d32b94` | PASS |
| Evidence Parent | `6cffd037a26361293babe69db6530e4969c3015f` | `6cffd037a26361293babe69db6530e4969c3015f` | PASS |
| App Tree (`v2/app`) | `a327906ca06ff0e899db0aeeddd1e961ce31820e` | `a327906ca06ff0e899db0aeeddd1e961ce31820e` | PASS |
| 祖先链（`4ee3dee9` 是否为祖先） | `true` | `true`（共 14 笔增量提交） | PASS |
| 交付 ZIP 路径 | `D:\codex\handoff\FINAL_BATCH05_PHASE02_DEF14.zip` | 存在，298,323,391 字节，38 条目 | PASS |
| 交付 ZIP SHA-256 | `dc54e52d15badacb6b6ed088a8ed374f8bf84368efec3b87a233942e605ac899` | 完全匹配 | PASS |
| 交付 ZIP CRC 与内部清单 | 全部通过 | CRC OK；根 `SHA256SUMS.txt` 37/37 匹配；`v2/verification/def14/SHA256SUMS.txt` 31/31 匹配 | PASS |
| Git Bundle 可恢复性 | `git bundle verify` 退出码 0 | `rc=0`，完整历史，指向 `1bab50fd... refs/heads/v2-final-batch05-layout-redesign-implement01` | PASS |
| 工作树与空白规范 | 洁净 | `git status --porcelain` 为空，`git diff --check` 退出码 0 | PASS |

## 三、`4ee3dee9..1bab50fd` 完整提交链核验（14 笔提交）

| 序号 | Commit | 类型 | 主题 | 变更文件数 |
|---:|---|---|---|---:|
| 1 | `0ab61576` | Product (DEF-09) | `DEF-09 derive feature availability from service facts` | 4 |
| 2 | `f6a3af94` | Evidence (DEF-09) | `Document DEF-09 capability status evidence` | 13 |
| 3 | `f583045f` | Product (DEF-10) | `Wire DEF-10 plan and approval views` | 2 |
| 4 | `2c1b7144` | Evidence (DEF-10) | `Record DEF-10 implementation evidence` | 8 |
| 5 | `47734cd5` | Evidence (DEF-10) | `Finalize DEF-10 evidence checksums` | 2 |
| 6 | `ff1a08c1` | Product (DEF-11) | `fix(v2): decouple window sizing from startup mode` | 1 |
| 7 | `a72633c4` | Evidence (DEF-11) | `docs: archive DEF-11 startup mode fix evidence` | 11 |
| 8 | `fdf24293` | Evidence (DEF-11) | `docs: pin DEF-11 probe to source commit` | 2 |
| 9 | `3513ca33` | Product (DEF-12) | `fix(v2): complete DEF-12 integration details` | 5 |
| 10 | `042308a8` | Evidence (DEF-12) | `docs: archive DEF-12 implementation evidence` | 18 |
| 11 | `ec49dc3f` | Product (DEF-13) | `Implement DEF-13 homepage and service status corrections` | 3 |
| 12 | `6778dcd6` | Evidence (DEF-13) | `Archive DEF-13 implementation evidence` | 25 |
| 13 | `6cffd037` | Product (DEF-14) | `feat(v2): implement DEF-14 usability and package` | 10 |
| 14 | `1bab50fd` | Evidence (DEF-14) | `Archive DEF-14 implementation evidence` | 34 |

## 四、`4ee3dee9..6cffd037` 代码改动边界核验

原始证据：`evidence/02_step2_diff_and_def08_archives.json`。

- **冻结 V1 `src/`**：**0 处修改**。
- **正式测试 `v2/app/tests/`、治理清单 `v2/tools/test_scopes.json`、`approved_nodes.json`、`test_runner.py`、安全插件**：**0 处修改**（仅在 `v2/tools/` 新增 `migrate_profile_gui.py`）。
- **产品源码 `v2/app/`**：共 15 个文件（14 修改 + 1 新增 `ZDDateTimeFilterField.qml`），严格对应 DEF-09～14 批准范围。
- **Windows 打包脚本 `packaging/windows/v2/`**：新增 4 个文件（`build_v2_package.ps1`、`Install-V2.ps1`、`Uninstall-V2.ps1`、`README.md`）。
- **数据库 Schema**：0 处修改。
