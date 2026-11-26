# FINAL-BATCH00 阶段施工报告

**状态：PARTIAL（WSL 阶段施工完成；完整门禁待 Windows 原生回归及远端核验）**

## 身份与基线

- 仓库：`w1608489012-star/zhangdeng`；origin 为 `https://github.com/w1608489012-star/zhangdeng.git`。
- WSL 工作目录：`/home/zduser/projects/zhangdeng`（Linux 原生文件系统）。
- 分支：`v2-final-batch00`。
- 父提交：`b0fd819fcf17b450e22f37f4c3d9d46eb2b8408b`；父 Tree：`8185443da4bb967ade64423c5f6afc6f1af3b4bf`。
- 当前 `HEAD` 仍为指定父提交；源码、证据与报告已暂存，但尚未提交。Git 未配置提交作者身份，提交被拒绝；未借用历史作者信息。

## REM-009｜EE01 一致性

### 34 处已复现漂移及最小处置

基线源码中以下 14 个 blob 均以 `0a 0d 0a` 结束；相应旧 pin 匹配删除最后两个污染字节 `0d 0a` 后的 SHA-256。仅移除这两个尾部字节，没有批量重写换行。表中“匹配范围”对应已复现的 27 条旧 scope pin 差异。

| 文件 | 基线 blob SHA-256 | 修复后 SHA-256 | 匹配范围 |
|---|---|---|---|
| `v2/app/clipboard_read_bridge.py` | `b17d4dc3d913ddc8f98ea844efe3f136575bb6f7cf3c9e76e5157b0ba868ce74` | `a7bde7ded5286bb7762502f295f6cdbeb91f60970df3c3b497c34a5cfaebf96a` | `gui_closure04`, `product_realuse10` |
| `v2/app/command_nav_bridge.py` | `c01ccabc862e47a89a627b7799d80b4cd8669911a19b40014d1ee052d2d8c252` | `4338e9a2acc71e0d867301e9d894f4be5271f13f0cbbd1c3764d9f35a87099c1` | `product_realuse01`, `product_realuse10` |
| `v2/app/domain/favorites.py` | `6ea415cb5f46594cf73e4febb5048cac3f96dfcdfcb3c979bda62c87d0e2bb20` | `29f783626f1334473e921e4740f7ca478f774db00fc5362634f0b67e66f68b92` | `product_realuse10` |
| `v2/app/domain/file_search.py` | `d1163b8a67569cf37f4fa89607bb465544d2b2afe88e6be4221bbcd9ab775b55` | `618affde3fff532e50ff9393f784e433e5d75642eef7826aa58c9ef31babdc5b` | `product_realuse06`, `product_realuse07` |
| `v2/app/domain/file_task_history.py` | `d50d8bb0dc9861010a6dad035710cc8fe9480fb82b7c76217f3bc3af58975af7` | `74fa7f29549972f972c82e946b08a3807fd14328d84c3b824206ee1a7cd5b8ec` | `product_realuse06` |
| `v2/app/domain/persistent_file_directories.py` | `60686bcda738ad984cc3c5da3b7359753d74bf118cfba86d609ffd66ed0585e7` | `133e56d0efc408dec1196309a788d85c29fcb90a5a77de72c1b516be482e71f1` | `product_realuse06`, `product_realuse07` |
| `v2/app/domain/personal_skill_lab.py` | `cd278f554977d21e172947e8f78c0e40257158ccdc1297515cc69600eb1e28e0` | `77d60a02d9ae21341842ca93c1c616c24230ec6e6e507862a221a5eddf926e47` | `skill_core01`, `skill_core02`, `skill_visible_fix01`, `product_realuse08`, `product_realuse10` |
| `v2/app/domain/settings_preferences.py` | `aae17a1d6d589980e7fc1a93004c4601efd201f01459fd7ee6d47d4fbd22df82` | `f1f238ee68a1d7491e8852c39578acd1dc2c98eeefe8a409b3a5ddb36a2f43df` | `product_realuse10` |
| `v2/app/file_search_bridge.py` | `5e00cbb69f844d96a248c55ccf79983640451b3cc0f7701467a4f749d28dd267` | `7ee10fa2919629a934fba392c7bed13f43a1775de3715400db150463d1fccc92` | `product_realuse06`, `product_realuse07` |
| `v2/app/personal_skill_bridge.py` | `7539f1bc08ba362f1e134867ee57912528df23833c2165e571faeb7fe8336f0f` | `64afa0084a532c26230a7cfabb3dd7c94bd11eebbe0c1e4cb0b7991684e5faf1` | `skill_core01`, `skill_core02`, `skill_visible_fix01`, `product_realuse08`, `product_realuse10` |
| `v2/app/qml/pages/ClipboardPage.qml` | `8088c1bf05b2853c358c547d44066db9ea5234d6e517420a6f72f49e5c96c8cb` | `6b86bb87a8e116fc7a88b256ee10304a5aee5ea6535972a193d699c3111a75d5` | `product_realuse10` |
| `v2/app/qml/pages/FavoritesPage.qml` | `71840f3dfbfc7b9462bf95eba7a8d4b3fc584cd03db7953e39b514fd733a01e8` | `fe6efc1cb000b14b270ec5deeaca28b0231e5e1ddd06c18930a28f0aece0a8a2` | `product_realuse10` |
| `v2/app/qml/pages/SettingsPage.qml` | `88e1d48e5231851d8aea9b2a5e9bd94e479d20bc11db81d583dc8af8b732412f` | `5f7973ee9c7fa88dcec18cd77f8226a6da8517a0628450e3b5f39028a79d77c3` | `product_realuse10` |
| `v2/app/tests/test_product_realuse06.py` | `779f52fb316471e62e2186e703eb5762ea0dc5b74a7a7b8fff05e0d157a977bb` | `1e42f3995d324f62c50333a5ed4bfd6dd5226ab54c3773d9bbe53140ba7460a4` | `product_realuse06` |

尾部污染涉及 11 个范围，合计 27 条 pin。另有 7 条 `ShellBridge` 旧 pin（同一文件在 7 个范围中）从 `a56236be819c030df1ab1e64d435c08ab52abfd77cf4d3b8b01a2da8149317ae` 校准为当前字节 `89083c5c73dcffefb7e77a04903a3918113efc8ca4ce7c41d2619517e19b699d`。审阅确认它只增加受限模式识别/权威状态标签及桥接能力呈现，不授予权限或执行能力。总计 34 条指定漂移已复现。

此外，`function_closure02` 的 `command_nav_bridge.py` 有一条相关历史 pin，从 `c01ccabc862e47a89a627b7799d80b4cd8669911a19b40014d1ee052d2d8c252` 校准至 `4338e9a2acc71e0d867301e9d894f4be5271f13f0cbbd1c3764d9f35a87099c1`。固定路由白名单和阻断后仅恢复存储动作的逻辑经审阅未发现权限/执行扩张。

为本批修改后的 GUI 回归源码和 QML 更新了对应 scope source pins。Catalog 与 runner 锚点保持一致：runner canonical SHA-256 `24d494819f158b2cf1c6a063b08028109f04c8c44e21d4a5a02535efd976ea62`；approved node 清单未改。完整明细见 [`ee01-final-batch00-drift-manifest.json`](../tools/evidence/ee01-final-batch00-drift-manifest.json)。

### EE01 完整性与门禁

- **PASS**：33 个 scope 身份可由 `python3 v2/tools/test_runner.py list` 读取；28 个 approved、5 个 `static_only`。
- **PASS**：approved node 清单仍为 1,334 个节点；未新增执行授权节点。
- **PASS**：43 个稳定 FeatureCatalog ID 唯一且未删除/重命名。
- **PASS**：所有现存 scope 源码 pins 已核对；runner 使用规范化 canonical 锚点。
- **PASS**：5 个 static-only（`v2_full`、`knowledge`、`app_security`、`v1_safe`、`v09_safe`）均未实跑。`v09_safe` 的外部 `@v09/` 源码不在当前仓库。
- **BLOCKED**：28 个 approved scope 的完整回归未执行。WSL 缺少 pytest、PySide6，应用要求 `PySide6==6.8.3`；锁定 runner 还要求 pytest 7.4.4，并包含 Windows `SYSTEMROOT`/平台前置条件。不得用未锁定直接 pytest 代替 runner。
- **NOT_RUN**：未运行 GUI、Win32、HWND、NTFS 重命名、ACL、Windows 安装/打包及 Windows 性能验收。无功能 RED/GREEN 测试结论；pin 漂移的复现与字节修复是静态证据。

## REM-011｜状态与能力文案

- Settings 使用 `shell.modeLabel`/`shell.modeNotice` 作为模式权威来源；计划、搜索、重命名、历史、设备状态各按真实 service/bridge 能力独立呈现。隔离/演示、只读、锁定状态有明确区分。
- Home 与 AllFeatures 将搜索、重命名和历史能力拆开。持久搜索可用不再被重命名锁定连带误报；FILE-CORE03 写入/重命名锁保持锁定。
- FeatureCatalog 保留 43 个稳定 ID，校准剪贴板、自动化、工作流、情境建议/协调及持久文件搜索描述，避免把隔离能力说成正式可执行能力。
- 扩展了既有 GUI 测试节点断言。由于 PySide6 不可用，当前没有可报告的运行时 GREEN。

## REM-012｜情境卡草稿保护

- 名称、说明、条件类型/值、目标增删及排序都同步草稿脏状态。初始化、已保存卡片回填和取消流程使用 tracking suppression，避免虚假 dirty。
- 取消会重置字段并清除脏状态；保存失败保留脏状态。既有 GUI 节点增加字段编辑、排序和失败保护交互覆盖；切页/关闭保护的既有守卫断言仍保留。
- **BLOCKED**：Qt 交互测试未能在 WSL 执行；需在 Windows 原生验收仓库验证切页、关闭、取消离开及真实保存失败路径。未增加新的 pytest 节点。

## 依赖与平台检查

- `v2/app/requirements.txt` 仅声明 `PySide6==6.8.3`；仓库根 `requirements.txt` 表示标准库运行时，不构成 V2 GUI 环境声明。`requirements-test.txt` 为 pytest 8.4.2，但锁定 EE01 runner 要求 pytest 7.4.4。
- 当前系统 Python 3.12 缺少 ensurepip/venv 支持，未安装系统包或 Python 依赖。后续最小方案：经正常授权安装 Ubuntu 对应 `python3.12-venv`，创建独立 venv 后按锁定 runner 要求安装 pytest 7.4.4 与 PySide6 6.8.3；是否仍可满足 Qt 平台依赖需再验证。
- WSL 当前代理 `127.0.0.1:7897` 不可达；sandbox 限制了网络/socket 诊断，无法判定为 WSL 网络模式、Windows 代理监听或沙箱的单一原因。未改代理/防火墙配置。GitHub fetch 与真实推送未验证。

## 实际静态检查

- **PASS**：`python3 -m compileall -q v2/app`。
- **PASS**：`python3 v2/tools/test_runner.py list`。
- **PASS**：catalog source pin 完整性核验、33 scope / 1,334 节点数量核验、43 ID 唯一性核验。
- **PASS**：原始 `git diff --check` 经 CRLF 文件规则 `core.whitespace=cr-at-eol` 复核通过；未改 catalog 换行策略。
- **NOT_RUN**：批准 pytest scope 全量执行。

## 双环境交接与退出条件

- Windows 来源仓库及审查目录保持只读；初始来源工作树存在未提交修改，本轮未清理、覆盖或 reset。
- **BLOCKED**：本地 Git 提交需要用户确认 `user.name` / `user.email`；确认后只对该仓库设置身份，再创建施工提交并生成 Bundle。Bundle 需验证 SHA-256、分支 tip Commit、Tree 和父提交。GitHub push / fetch 由 Windows 原生环境执行；dry-run 若执行也不代表真实推送成功。
- Windows 验收仓库接收 Bundle 后，核验提交、Tree、父提交和 bundle 完整性，再运行所有适用 Windows 回归。28 个批准范围无未解决 FAIL/ERROR 后，方可关闭平台门禁；5 个 static_only 始终不运行。
- 尚存阻断：提交作者身份确认、本地提交与 Bundle、Windows 原生回归、Qt GUI 验收、Windows 原生 fetch/非强制 push、网络/依赖环境确认。阶段状态保持 **PARTIAL**，不合并、不发布、不开展 Batch 1。
