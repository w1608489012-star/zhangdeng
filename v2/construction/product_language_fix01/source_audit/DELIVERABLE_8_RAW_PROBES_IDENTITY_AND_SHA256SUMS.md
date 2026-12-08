# 交付物 8：原始探针、界面证据、精确候选身份与 SHA-256 清单

## 一、精确候选身份与受审仓库无损终检

- **Branch**：`v2-final-batch05-layout-redesign-implement01`
- **Product Commit**：`9d6f9efadc4e5e02592fdd4b50505859f713f877`（Tree `93db55106f6ba692559bb86539a89f0a1d5e1c0b`）
- **Product App Tree (`v2/app`)**：`17f51e248a34fc5b26f5dee6d63010f41efd964a`
- **复审结束瞬间仓库 `HEAD`**：`c500b0dda19ba40af832a15f09e25606546c5c76`（与开工前 `c500b0dda19ba40af832a15f09e25606546c5c76` 完全一致）
- **复审结束瞬间 `HEAD:v2/app`**：`17f51e248a34fc5b26f5dee6d63010f41efd964a`（与 `17f51e248a34fc5b26f5dee6d63010f41efd964a` 完全一致）
- **`git status --porcelain`**：`<CLEAN / EMPTY>`
- **`git diff --check`**：`<CLEAN / EMPTY>`
- **隔离声明**：全部 Qt 6.8.3 动态抓取均在一次性临时 `LOCALAPPDATA`/`APPDATA`/`TEMP` 目录中执行，未接触任何真实用户档案或个人文件；未运行正式 pytest、`EE01`、`static_only`，未修改任何源码、Pin、测试或 schema。

---

## 二、脱敏原始探针与界面抓取证据清单（`evidence/*.json`）

| 证据文件 | 字节数 | SHA-256 | 内容说明 |
|---|---:|---|---|
| `evidence/01_step1_2_baseline_and_inventory.json` | `10,659` | `925aaa8cf04ed8c757abcda4ccd83d654ab1bfaed714f67f213e954992c96cff` | 基线身份、REVIEW03 核验与全仓 196 文件盘点 |
| `evidence/02_step3_4_static_audit_summary_and_def09_75files.json` | `23,414` | `e73887eefa6cd0a29606400aa69a1ee1897fc9845a962a685581baeae5b24fd4` | 全仓静态汇总、分类统计、打包脚本审查与原 DEF-09 75 文件对照 |
| `evidence/03_step3_4_qml_js_hits_detail.json` | `107,638` | `8de8fe09d411777277eec1408245cf4b5884570a5a11966ee0acd1cb7d00ae89` | QML/JS 23 个命中文件全部 238 处逐行明细 |
| `evidence/04_step3_4_v2_python_hits_detail.json` | `451,992` | `d0062c95013457e50623020544a5592fcc6b2e2121bdfc8e39428b1173fdf427` | V2 Python 52 个命中模块全部 1,082 处 AST 明细 |
| `evidence/05_step3_4_v1_backend_hits_detail.json` | `48,371` | `8f42fff051680bdc3fa415208426a3193ab727f856c9accbad722437051769bb` | V1 后端 `src/super_brain/` 30 个命中模块全部 114 处 AST 明细 |
| `evidence/06_step5_qt6_live_formal_and_demo_ui.json` | `137,531` | `e0ea9acc0e9b0d243d44abb5d11f2845243ba91be2a44ba11f48810aa60f66cb` | 真实 Qt 6.8.3 正式/损坏/演示会话 24 页面、42 弹窗、双主题实测抓取 |
| `evidence/07_step5b_migration_wizard_ctrlk_and_nav_live.json` | `6,420` | `962ad12ab1d04ae90bebb510aaebed2607bc7df474993bfbf5da580cc0aa081d` | 真实 Qt 6.8.3 `MigrationDialog` 三态、Ctrl+K、侧边栏/顶栏与自检面板实测 |
| `evidence/08_step6_verified_source_line_anchors.json` | `24,118` | `1267925d7218dee35d573702f53dc45e9946ffbf0bb4032dd22c599269738279` | `9d6f9efa` 精准源码行号锚定表 |

---

## 三、完整归档校验文件

- 归档目录：`D:/codex/handoff/final-batch05-product-language-audit01/`
- 统一哈希清单：`SHA256SUMS.txt`（覆盖全部 9 份 Markdown 交付物 + 1 份 CSV 账本 + 8 份脱敏 JSON 原始探针证据，共 **18 / 18** 文件 100% 校验覆盖）。
