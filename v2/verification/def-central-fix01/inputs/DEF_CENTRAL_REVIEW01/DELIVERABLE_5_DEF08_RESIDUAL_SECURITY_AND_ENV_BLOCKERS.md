# 交付物 5：DEF-08 剩余安全责任、历史归档复核与环境阻断清单

## 一、DEF-08 总体独立判断

- **裁决建议**：**继续维持 `DEF-08 = PARTIAL / NOT CLOSED`**，**`FILE-CORE03 = LOCKED`**。
- **候选 `6cffd037` 防回归结论**：`4ee3dee9..6cffd037` 期间未触及 `src/super_brain/file_operations.py`、`src/super_brain/personal_knowledge.py`、`src/super_brain/permissions.py`、`v2/app/domain/file_search.py`、`v2/app/domain/readonly_file_rename_preview.py` 或 `v2/app/file_rename_preview_bridge.py`；仅 DEF-14 修改了 `FilesPage.qml` 的修改时间筛选输入控件。
- **候选 `6cffd037` 隔离实测确认**：
  - 真实 NTFS Directory Junction 置于已授权目录内时，`search_directory()` 仅返回合法文件 `doc_a.txt`，`skipped_links=1`，`secret_leaked=false`，`errors=[]`（`evidence/08_probe_e_def08_junction_def12_def13.json`）。
  - 越权倒置时间筛选（`modifiedAfter > modifiedBefore`）被 `FileSearchAdapter.start_search()` 拒绝（`搜索条件无效：修改时间起点不能晚于终点；未提交任务。`）；目录撤销 `filesystem.search` 后，`start_search()` 立即拒绝执行，刷新后 `canSearch=false`（`evidence/05_probe_b_def14_installer_date_weekday.json`）。
  - DEF-14 新增的目录型工作流快照同样实测拦截“授权目录根被替换为真实 NTFS Junction”（`root_replaced_by_junction_blocked=true`，`evidence/06_probe_c_dir_workflow_migration_lifecycle.json`）。

## 二、历史官方归档独立核验（NATIVE01 / REVIEW-FIX01 / REVIEW-FIX01-GO / REVIEW03）

原始核验证据：`evidence/03_step2_native01_archives_summary.json`。

| 归档包 | 大小（字节） | 实测 SHA-256（与 sidecar 匹配） | 核验要点与采信边界 |
|---|---:|---|---|
| `FINAL_BATCH05_FULL_PRODUCT_INTEGRATION_PHASE02_NATIVE01.zip` | 2,335,422 | `aed150d482eddab9c7c06133e4f24792eed9dcb7a7d238ad5bb24f0fa8f57ea7`（MATCH） | 首次确认 7/7 真实 symlink `ENV-BLOCKED`、旧版 Windows `UNVERIFIED`、NTFS 固定盘 PASS；但其 GUI PASS、主题 8 格截图及撤权格存在探针规则缺陷，**已被 `REVIEW-FIX01` 纠偏，不得原样采信为 GUI PASS**。 |
| `FINAL_BATCH05_FULL_PRODUCT_INTEGRATION_PHASE02_NATIVE01_REVIEW_FIX01.zip` | 1,803,683 | `6fb7d3e95160a56628ca8dff58080c8f340a89728332be8e0b7fcd2dc8373458`（MATCH） | **权威纠偏**：① Task A 查明 `1366x768_light_standard` 撤权格原 PASS 为探针漏门禁 + refresh 前残留显示态，定向复测产品撤权拒绝正常（`PARTIAL`）；② Task B 查明原 8 截图仅 3 哈希因未赋值 `Theme.Palette`，校准后 8 截图 8 哈希（`PASS 校准`）；③ Task C 严格分离 Qt GUI 与 API 补位，确认纯 GUI 多选与生成预览尚未证明（`PARTIAL`）。 |
| `FINAL_BATCH05_FULL_PRODUCT_INTEGRATION_PHASE02_NATIVE01_REVIEW_FIX01_GO.zip` | 1,845,433 | `b3d62b441b165e93ea78e99ffb1109088cde71b806e26ac2dbcffa74a00dbb25`（MATCH） | 逐字节保全 `REVIEW-FIX01` 与 `REVIEW03`（`0b9a7295...`）归档，汇总剩余 `ENV-BLOCKED / UNVERIFIED` 清单；维持 `DEF-08 = PARTIAL / NOT CLOSED`。 |

## 三、DEF-08 全部安全与观察项责任台账

| 责任 ID | 当前状态 | 性质 | 说明与关闭前提 |
|---|---|---|---|
| `DEF-08-TOCTOU01` | **OPEN（条件性通过）** | 安全边界 | Win11/NTFS 下 NTFS Junction 4/4 通过；仍待具备 `SeCreateSymbolicLinkPrivilege` 环境实测真实 file/dir symlink 7 场景与旧版 Windows 兼容。 |
| `DEF-08-SEARCH-TOCTOU01` | **OPEN（条件性通过）** | 安全边界 | 句柄安全目录枚举在 Win11/NTFS 与 `6cffd037` 上均无回归；待 symlink 与旧版 Windows 实机补验。 |
| `OBS-PK-TOCTOU01` | **OPEN（条件性通过）** | 安全边界 | 元句柄（零 `FILE_READ_DATA`）+ `OpenFileById(ExtendedFileIdType)` 已在 `REVIEW03` 通过 Win11/NTFS 验证；待 symlink 与旧版 Windows 实机补验后关闭。 |
| `OBS-HANDLE-RELEASE01` | **已由总控关闭** | 历史已闭环 | `REVIEW03` 建议关闭并经 `NATIVE01` `DELIVERABLE_7` 确认总控已正式关闭（注：`DEF_SERIES_CENTRAL_REVIEW_INDEX.md:31` 文案仍误列为保留，见 `DCR01-DOC-01`）。 |
| `OBS-PRECHECK-STAT01` | **OPEN（P3 观察）** | 极窄边界 | `validate_authorized_directory()` 存在极窄根目录元数据 `stat()` 窗口，后续 `DirectoryIdentity` 比对阻断，零子项枚举、零正文读取；待后续句柄化预检收口。 |
| `OBS-LATCH-UX01` | **OPEN（P3 观察）** | 提示文案 | 句柄失效锁存文案优化，保留至第三阶段产品语言专项。 |
| `FILE-CORE03` | **LOCKED（长期硬锁）** | 安全红线 | 正式模式无任何真实批量重命名执行入口；本轮保持锁定，严禁解锁。 |
| 私人资料外部程序打开原件 | **保留 OS 信任边界** | 边界声明 | 路径核验不保证外部关联程序最终打开对象身份；本轮未启动任何外部关联程序。 |
| 真实文件/目录符号链接（7 场景） | **`ENV-BLOCKED`** | 环境阻断 | 非提权宿主无 `SeCreateSymbolicLinkPrivilege`；禁止提权、改 ACL 或开启开发者模式。 |
| 旧版 Windows（1809/1903/22H2） | **`UNVERIFIED`** | 缺失实机 | 无合法旧版实机/VM；禁止以合成错误模拟替代实机 PASS。 |
| ReFS / FAT32 / exFAT / 移动盘 | **`ENV-BLOCKED / UNVERIFIED`** | 缺失卷 | 宿主仅见 NTFS 固定盘；禁止格式化。 |
| 纯 GUI 多选与生成重命名预览 | **`UNVERIFIED`** | 证据缺口 | `REVIEW-FIX01` Task C 明确 API 补位不计 GUI 成功，待可见 Windows UIA/物理操作补验。 |
