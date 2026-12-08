# 交付物 8：脱敏原始探针日志索引与 SHA256SUMS 说明

## 一、脱敏与格式合规声明

- 本归档目录下全部 `.md`、`.json`、`SHA256SUMS.txt` 文件均经过统一自动化脱敏与完整性复核：
  - **编码与换行**：100% 纯 UTF-8（无 BOM）、100% 纯 LF（零 CRLF）。
  - **隐私脱敏**：所有宿主用户目录路径统一替换为 `<USER_HOME>`，所有宿主用户标识与提交作者句柄统一替换为 `<REDACTED_ID>` / `<REDACTED_AUTHOR>`；零真实用户资料访问记录。
  - **JSON 有效性**：全部 `evidence/*.json` 均通过 `json.loads()` 严格解析校验。
  - **受审仓库只读保护**：全部实测均在 `tempfile.TemporaryDirectory()` 独立临时 `LOCALAPPDATA`/`APPDATA`/`TEMP` 与独立合成工作目录中运行并自动销毁；受审仓库 `D:\codex\zhangdeng-final-batch05-layout-redesign-implement01` 在审查前后保持 100% 字节级未变。

## 二、脱敏实测探针证据清单（`evidence/`）

| 证据文件 | 大小（字节） | SHA-256 |
|---|---:|---|
| `evidence/01_step1_identity_and_zip.json` | 37018 | `51555997494be26bf4cad033dcf3638b5750f5add3705c5ecc06ea3bd623820f` |
| `evidence/02_step2_diff_and_def08_archives.json` | 25680 | `e2f86ec8b7f2bb6f91aa295c3f52e300b791848a8b0ca1d5c09237cc8738f615` |
| `evidence/03_step2_native01_archives_summary.json` | 49524 | `9f682e952610fe4065f47735e5c10079b76fd8ce169a673b43b6ace52099b001` |
| `evidence/04_probe_a_real_formal_demo_cli.json` | 256967 | `9692d9438d7562b3070bbfdec4b2af77a3294b5d7de4209c009d7c85611f475c` |
| `evidence/05_probe_b_def14_installer_date_weekday.json` | 6944 | `dd54ad808b3d9dbdaee8cf2343708a7f8810d0dfc788c657272b7f378063c8c1` |
| `evidence/06_probe_c_dir_workflow_migration_lifecycle.json` | 2587 | `0b202ccded8caedd99d12e57fda0ad9444e46ad5717a8c2e35ac20d85fc85c54` |
| `evidence/07_probe_d_migration_grants_dynamic_qml.json` | 1986 | `baa3bce941353880f6618c250275bfcb56979e492032a5ca6656530170821717` |
| `evidence/08_probe_e_def08_junction_def12_def13.json` | 1214 | `7069be22d9a5f25e357655044893e40de6bac922b465635b23e6e6cdad74470f` |
| `evidence/09_step8_cumulative_pins_and_contracts.json` | 23356 | `9e094e7671662d7c12825640b9358afcf499568418f21b5e0106f4be394dd979` |

### 各证据文件覆盖范围

1. `evidence/01_step1_identity_and_zip.json`：候选 Git 分支/Commit/Tree/Parent/App Tree/祖先链、交付 ZIP（`dc54e52d...`）CRC 与 37/37 + 31/31 摘要、`git bundle verify` 与工作树洁净核验。
2. `evidence/02_step2_diff_and_def08_archives.json`：`4ee3dee9..6cffd037` 全量源码变更分域统计、与 DEF-01～08 文件重叠清单及历史 handoff 目录索引。
3. `evidence/03_step2_native01_archives_summary.json`：`PHASE02_NATIVE01`、`REVIEW_FIX01`、`REVIEW_FIX01_GO` 三份官方历史 ZIP 摘要核验与核心报告提取。
4. `evidence/04_probe_a_real_formal_demo_cli.json`：真实 `v2/app/main.py` 6 组 CLI 模式（`[]`、`--dev-window-size 1366x768`、`--demo-shell`、`--demo-shell --dev-window-size 900x650`、`--dev-isolated-db --dev-window-size 900x650`、`--demo-shell --dev-isolated-db`）下 27 桥属性元对象审计、43 入口真实状态矩阵、首页/设置/自动化/工作流页面实测与 QML 运行时警告捕获。
5. `evidence/05_probe_b_def14_installer_date_weekday.json`：安装包 `ZhangdengV2-Setup.zip` 13/13 文件与 `6cffd037` 逐字节校验、`ZDDateTimeFilterField` 边界与 `clearValue()` 残留复现、`AutomationPage` 星期选择、DEF-08 倒置日期与越权撤权阻断。
6. `evidence/06_probe_c_dir_workflow_migration_lifecycle.json`：DEF-14 目录型工作流授权/撤权/复权/NTFS Junction 根替换阻断/零任务写入、合成 V1→V2 完整迁移成功与重复迁移拒覆盖、DEF-12 `SessionLifecycleCoordinator` 顺序关闭门与零 closer 验证。
7. `evidence/07_probe_d_migration_grants_dynamic_qml.json`：DEF-14/FUNC-41 迁移后 `file_directory_grants (enabled=1) = 2` 穿透实证、DEF-12 `WorkspaceAssociationBridge` 过滤与拒写 `route`、`AllFeaturesPage` 动态属性变更与 `#22` 四态矩阵。
8. `evidence/08_probe_e_def08_junction_def12_def13.json`：DEF-08 `search_directory()` 在 `6cffd037` 实测真实 NTFS Junction 拦截（`doc_a.txt` 命中、`skipped_links=1`、`secret_leaked=false`）、DEF-12 跨模块步骤摘要与中文条件 6 场景、DEF-13 `SettingsPage` `blocked` 边界复现。
9. `evidence/09_step8_cumulative_pins_and_contracts.json`：4 项治理锚点、29/380 与 25/328、53 文件/211 条失配 Pin（及 `4ee3dee9` 51/207 精确增量）、5 `static_only`/1,002 节点、11 条 `@v09`、`test_v03b.py` 6 处调用与 `v2/app/tests/` 全量合同冲突行号扫描。

## 三、整包校验清单

完整归档（执行摘要 + 8 份交付物 + 9 份脱敏 JSON，共 18 个文件）的 100% SHA-256 摘要见同目录 `SHA256SUMS.txt`。
