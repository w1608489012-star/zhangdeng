# PRODUCT-REALUSE10 施工报告

## 交付范围与边界

本批在父提交 `a2e99709ad75ae238bd53920c7877233f9aa4b3e`（Tree `844590f418257952a008c8b4ac97fb2abdb07264`）基础上，为分支 `v2-product-realuse10` 完成日常效率工具的隔离实现与程序回归。只改动 V2 应用、测试与 EE01 精确测试清单；V1 `main`、`src/` 和 V1 原有测试未改动。

本批没有运行可见 GUI，没有读取真实系统剪贴板，没有注册全局热键，也没有连接正式业务或私人数据库。可见窗口、真实鼠标键盘、真实剪贴板提供者行为均为 **NOT_RUN**。程序测试使用隔离 Python 环境和 Qt offscreen，不能据此宣称 Windows 可见验收通过。

## 功能实现

### 剪贴板

- 沿用 V1 剪贴板服务；仅用户显式点击“读取”时读取当前文本，不监听变化、不保存历史正文。
- 在内存中显示本次快照；显式复制或二次确认清空时携带快照身份调用 V1 的一致性保护。剪贴板已被其他程序更改时，拒绝对新内容执行旧操作。
- 离页/清除预览会作废操作快照。保留大小限制、非文本、占用及读取失败反馈。
- 本批只用模拟剪贴板测试 CAS、过期快照、复制/清空及重放阻断；真实剪贴板行为 **NOT_RUN**。

### 收藏与常用入口

- 新增 V2 独立 `favorites.json` 存储，位于 `%LOCALAPPDATA%\ZhangdengV2-Lab\` 下；使用有界读取、原子替换和模式版本校验。
- 只保存入口类型、目标稳定身份和显示名称，不保存权限、任务、审计或私人内容。存储与主业务 SQLite、私人资料数据库分离；该功能不授予或扩大目标权限。
- 支持添加、重复项阻止、改名、排序、移除、重启读取及失效目标提示。工作空间和技能目标先由 Python 侧重新核验；QML 只接触临时不透明 token，不接收完整身份 ID。
- 首页与常用入口页面共用此状态。收藏对象失效时不能通过收藏动作恢复其权限或执行资格。

### 快捷命令与应用内快捷键

- Ctrl+K 命令面板继续只负责搜索和导航；已审核命令只能路由到相应页面并经过现有 Shell 导航守卫，不触发应用、文件、技能或工作流业务执行。
- 未审核命令没有导航或业务副作用；不可用状态保留原因提示。
- 设置中心可编辑并显式保存应用内打开/关闭命令面板快捷键；校验冲突、非法格式和保留组合。设置恢复默认只影响界面偏好与快捷键，不清除收藏或业务数据。
- 快捷键偏好保存于 V2 独立偏好目录的 `shortcuts.json`，受有界读取、严格字段校验和原子写入保护。读写失败时显示真实状态，不冒称永久保存成功。
- 不注册系统全局热键；实际 Windows 键盘操作及冲突环境 **NOT_RUN**。

## 数据边界

本批界面偏好和收藏共享专属 V2 本地偏好目录，但文件各自独立。主业务数据库、私人资料库及技能配置继续使用原有隔离边界。本批未新增后台轮询、定时器或常驻线程；剪贴板正文仅保存在当前进程内存，未写入偏好文件、数据库、审计或测试日志。新增偏好读写为用户明确操作触发且有界。未进行系统级 CPU/内存基准测量；测试运行耗时不作为生产性能结论，相关资源实测为 **NOT_RUN**。

## 测试和证据

环境：Python 3.12.4、pytest 7.4.4、PySide6 6.8.3；使用已核验隔离环境，Qt 测试平台为 offscreen，插件自动加载关闭。所有测试均通过 EE01 命名入口和安全插件执行，未直接调用 pytest 任意命令。

| 范围 | 收集节点 | 结果 | 耗时 |
|---|---:|---:|---:|
| `product_realuse10` | 10 | PASS 10，FAIL 0，SKIP 0，ERROR 0 | 1.516 秒 |
| `gui_closure03` | 10 | PASS 10，FAIL 0，SKIP 0，ERROR 0 | 2.000 秒 |
| `gui_closure04` | 13 | PASS 13，FAIL 0，SKIP 0，ERROR 0 | 2.797 秒 |
| `product_realuse09` | 9 | PASS 9，FAIL 0，SKIP 0，ERROR 0 | 2.672 秒 |
| `efficiency_smoke` | 15 | PASS 15，FAIL 0，SKIP 0，ERROR 0 | 0.844 秒 |
| **合计** | **57** | **PASS 57，FAIL 0，SKIP 0，ERROR 0** | **各范围顺序执行，非并行** |

本批新增的 EE01 白名单含 10 个精确测试节点。父清单的 1,282 个节点逐项保留，新总数为 1,292 个。`v2_full`、`knowledge`、`app_security`、`v1_safe`、`v09_safe` 五个 `static_only` 范围的名单未扩权且没有执行；其节点数分别为 479、62、104、277、80。

测试先有真实 RED：专项首轮 7 PASS / 3 FAIL，随后两轮各 9 PASS / 1 FAIL，暴露导航状态反馈和排序后沿用旧列表下标的测试假设。修正桥接反馈及测试按稳定类型识别对象后，专项达到 10/10。相关回归先发现 GUI-03、GUI-04 的旧设置说明与新持久化行为不一致（各有 1 项失败）；更新说明后两范围均通过。期间有一次源码哈希门禁 BLOCKED（0 个测试节点执行）；更新精确清单哈希后 `verify product_realuse10` 成功，随后才执行 GREEN。

主要证据文件：

- 本批首次 RED：`v2/tools/evidence/ee01-20261125T014600495867Z-{collect.log,run.log,summary.json}`
- 哈希门禁拒绝（未执行测试）：`v2/tools/evidence/ee01-20261125T014832542752Z-{preflight.log,summary.json}`
- 专项后续 RED：`v2/tools/evidence/ee01-20261125T015026792547Z-*`、`ee01-20261125T015104733019Z-*`
- 设置说明回归 RED：`v2/tools/evidence/ee01-20261125T015240120660Z-*`、`ee01-20261125T015244076275Z-*`
- GREEN 专项核验与执行：`v2/tools/evidence/ee01-20261125T015446361697Z-*`、`ee01-20261125T015454870086Z-*`
- GREEN 相关回归：`v2/tools/evidence/ee01-20261125T015457852964Z-*`、`ee01-20261125T015501122912Z-*`、`ee01-20261125T015505234730Z-*`、`ee01-20261125T015509668207Z-*`

上述日志中的 Python 路径使用 `<ISOLATED_PYTHON>`，临时测试路径使用 `<TEST_TEMP>`；未包含用户剪贴板或私人资料内容。最终专项摘要记录运行源码 SHA-256、测试清单与运行器哈希。`v2/tools/test_scopes.json` SHA-256：`fd2e3b35f9e63a992015721ef0e30b99e6553b2b36e99bf89d8564956cfa469d`；`v2/tools/approved_nodes.json` SHA-256：`6ca4225ebd9f01bff2b0270b0a0a00f3930258b054fc13aa59cf72b0ef442956`；安全运行器规范化 SHA-256：`b61887a1c867b8ebb13cf24e8fe6255b713983f673ed277e132c44f3f937f5bb`。

`compileall -q v2/app` 通过。相关 V2 Python 源码空白检查未发现行尾空格。原生 `git diff --check` 与 Git 工作树状态检查为 **BLOCKED**：交付工作区没有 `.git` 元数据；之前原生远端获取也因网络 DNS 环境失败。本次远端变更通过 GitHub Git Data API 创建提交和条件更新分支引用，不能称为原生 Git push。

## 改动文件

- `v2/app/domain/settings_preferences.py`
- `v2/app/domain/favorites.py`（新增）
- `v2/app/domain/personal_skill_lab.py`
- `v2/app/personal_skill_bridge.py`
- `v2/app/main.py`
- `v2/app/command_nav_bridge.py`
- `v2/app/clipboard_read_bridge.py`
- `v2/app/qml/App.qml`
- `v2/app/qml/pages/SettingsPage.qml`
- `v2/app/qml/pages/FavoritesPage.qml`
- `v2/app/qml/pages/ClipboardPage.qml`
- `v2/app/qml/pages/FeatureCatalog.js`
- `v2/app/qml/pages/HomePage.qml`
- `v2/app/tests/test_product_realuse10.py`（新增）
- `v2/tools/test_runner.py`
- `v2/tools/test_scopes.json`
- `v2/tools/approved_nodes.json`
- `v2/construction/PRODUCT_REALUSE10_REPORT.md`
- 本报告引用的 EE01 原始证据文件

最终逐文件 Blob 身份可由提交 Tree 核验；报告自身无法包含其所在最终 commit 的 SHA（commit SHA 由包含报告的 Tree 计算产生）。最终分支 HEAD、commit 和 tree 由交付时的 GitHub 远端回读结果提供。

## 状态与遗留

- 剪贴板真实 Windows 操作：**NOT_RUN**。
- 真实鼠标/键盘、两种窗口尺寸、DPI、可见弹窗体验：**NOT_RUN**。
- 系统级热键：不在本批范围；未实现、未注册。
- 剪贴板正文历史：未实现，且本批明确不保存。
- Native Git clone/fetch/status/diff/push：**BLOCKED**；GitHub API 对象提交及分支更新单独报告。
- V1 保持冻结；V03B 仍为 **UNRESOLVED**；FILE-CORE03 仍为 **LOCKED**。

完成后停止本批工作，不合并、不发布、不启动下一批。



