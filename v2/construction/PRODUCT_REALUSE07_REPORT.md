# PRODUCT-REALUSE07｜私人资料库真实使用闭环报告

## 交付身份

- 仓库：`w1608489012-star/zhangdeng`
- 分支：`v2-product-realuse07`
- 施工父提交：`06124785d6bf6403076cb096e0bc421927c2b12d`
- 父 Tree：`db56cb76110ef1f4ee5d53f6ed469823c79778c8`
- 源码、测试与 RED/GREEN 证据提交：`b5ac0158371f2a0fc07276b8c8e5280c7665cb74`。
- 实现提交 Tree：`280c7519ba7018ce817298dd306626d206735333`。
- 本地目录没有 `.git` 元数据：原生 Git checkout、`git diff --check` 与 `git push` 均为 **BLOCKED**。交付通过 GitHub API 创建提交和新分支；这不记作原生 Git push。

## 实际实现

1. **持久闪记**：在独立的 V2 私人资料数据库中复用 V1 `PersonalKnowledgeService`，支持新建、编辑、列表、搜索、单条删除和跨会话回读。笔记数据库与 REALUSE04 主业务 SQLite 分开；数据库懒创建并沿用现有路径、身份及完整性预检。默认演示模式不会加载私人数据。
2. **合用持久会话**：明确组合 `--dev-isolated-db --dev-workspace-user-app-lab --dev-app-workspace-persistent --dev-knowledge-lab` 时，私人资料页面加入 REALUSE04 持久应用/工作空间会话。目录登记与文件搜索复用 REALUSE06 注册表，不创建第三套目录权限服务。单独的 `--dev-knowledge-lab` 仍为互斥隔离模式；不与文件、设备、技能等其他实验模式混用。
3. **双层授权**：第一层为 REALUSE06 文件工具目录搜索授权；第二层为私人资料正文读取同意。搜索许可不会自动同意读取正文。索引仅在用户确认后通过 V1 服务手动建立/更新，取消结果保留 V1 的部分完成语义；搜索、重建、撤权和关闭均遵循现有异步与操作状态保护。
4. **身份与旧结果隔离**：发布搜索结果前复核目录身份、两层权限、授权周期和操作代次。目录替换、权限变化、离页或过期任务会隐藏并丢弃旧结果。QML 在持久模式中只呈现已登记目录及其摘要，不接收完整规范路径。
5. **撤权和缓存**：私人页面提供确认后的目录搜索撤权，并调用 V1 `disable_indexing()` 清理正文缓存，再独立读取权限与缓存行数核验。正文撤权也调用 V1 清理。若用户在文件工具中单独撤销第一层权限，旧正文立即不可访问；缓存可能仍保留，页面准确说明需执行明确清理，不能把“访问已阻止”说成“缓存已删除”。
6. **资源生命周期**：索引和搜索使用既有异步执行器及独立 V1 操作连接；关闭会排空已提交的有限工作并释放授权观察句柄。UNKNOWN 保留原操作锚点、阻断后续写入/正文展示并拒绝关闭，只有真实只读回读相符后才能解锁。

## RED → GREEN 与回归

使用已核验隔离环境：Python 3.12.4、pytest 7.4.4、PySide6 6.8.3；Qt 测试为 offscreen。所有资料和 SQLite 均由临时夹具创建。

| 范围 | 最终结果 | 原始证据 |
|---|---|---|
| `product_realuse07` | **PASS**：14/14，0 失败、0 错误、0 跳过；执行 13.656 秒 | `ee01-20261124T111239296389Z-collect.log`、`ee01-20261124T111241084718Z-run.log`、对应 summary |
| `product_realuse04` | **PASS**：9/9；执行 51.593 秒 | `ee01-20261124T110229710599Z-collect.log`、`ee01-20261124T110231367718Z-run.log`、summary |
| `product_realuse06` | **PASS**：7 通过、1 SKIP、0 失败/错误；执行 5.156 秒 | `ee01-20261124T110329947899Z-collect.log`、`ee01-20261124T110331640843Z-run.log`、summary |
| V2 静态语法/JSON 解析 | **PASS**：5 个 Python 文件 AST 解析、3 个 JSON 解析 | 本地检查输出；不是 pytest 节点 |
| Windows 可见 GUI | **NOT_RUN** | 本批只执行 offscreen QML 程序检查 |
| 原生 Git 检出及 `git diff --check` | **BLOCKED** | 导出目录无 `.git` 元数据 |

REALUSE06 的 1 项 SKIP 是 Windows 符号链接创建受系统策略限制；未提权、未改系统策略，也未删除相关断言。五个 `static_only` 范围均未执行。

主要原始证据文件均随实现提交保存于 `v2/tools/evidence/`：首轮 RED `ee01-20261124T103011172621Z-*`，关闭清理 RED `104313501869Z-*`，中间 GREEN `105004498174Z-*`，清单收集阻断 `105641269294Z-*`，断言不匹配 RED `110057152941Z-*`，最终专项核验/执行 `111239296389Z-*` 与 `111241084718Z-*`，REALUSE04 回归 `110229710599Z-*`、`110231367718Z-*` 及复核 `111459959597Z-*`，REALUSE06 回归 `110329947899Z-*`、`110331640843Z-*` 及复核 `111501827395Z-*`。

迭代记录：早期专项曾记录 **5 FAIL/2 ERROR**（`103011172621`）及 **10 PASS/3 teardown ERROR**（`104313501869`）。复核确认后修复了授权撤销后旧 `bodyAuthorized` 显示、异步任务排空和测试辅助 SQLite 连接显式关闭问题，没有忽略清理异常。测试清单曾登记但未实现一项节点（`105641269294`，收集阶段 BLOCKED）；随后补上独立测试并在 QML 文件哈希纳入白名单后重验。`110057152941` 的 **11 PASS/1 FAIL** 是测试期望短语与实际精确回读状态文案不一致；根据真实状态修正断言，不改业务状态。最终以完整 14 节点收集和执行结果为准。

专项事实覆盖：新建/编辑/确认删除及新会话回读；便笺搜索返回匹配摘要；搜索许可与正文同意独立；正文检索/刷新/取消；目录身份替换和结果过期阻断；目录撤权后权限与 V1 私有缓存回读为零；损坏私人数据库被拒绝且原字节保留；来源合成文件操作前后 SHA-256、大小和修改时间一致；私人正文标记未出现在主业务 SQLite 中；两类 UNKNOWN 均阻止重复写入和关闭，并通过对应只读回读恢复。

## EE01 节点与安全清单

- 父清单 25 个范围、**1,250** 个批准节点；逐项比较证明所有既有范围的节点数组原样保留。
- 新增唯一 `product_realuse07` 执行范围，14 个精确测试节点；总数 **1,264**。
- `v2_full`、`knowledge`、`app_security`、`v1_safe`、`v09_safe` 的节点数组和 `static_only` 状态均未变化，未执行。
- 新增专项清单固定了适配器、Bridge、主入口、QML、V1 只读服务及权限/存储源码哈希；目录和业务状态依赖 REALUSE04/06 已有服务。
- 节点继承核对：`v2/tools/evidence/product-realuse07-node-inheritance.json`。
- 代码提交后从 GitHub 分支回读 `approved_nodes.json`：UTF-8 JSON 成功解析，文件 155,636 字节，Blob SHA `c47535d7cd05b452f6bc611c0c7da4022afa1c55`；26 范围、1,264 节点，新增 14 节点，父范围节点数组逐项完全一致。五个 `static_only` 范围及状态均与父提交相同。

## MMLR 与边界

- **Model｜PARTIAL**：真实 V1 服务、两套隔离 SQLite、目录/权限身份、缓存事实和 UNKNOWN 只读恢复均通过程序验证；没有接入正式用户数据。
- **Material｜PARTIAL**：沿用既有 QML 微光组件，offscreen 组件加载通过；没有真实窗口视觉验收。
- **Lighting｜PARTIAL**：许可拒绝、撤权、过期结果、取消和 UNKNOWN 状态均有程序状态检查；键鼠可读性未进行人工验收。
- **Rendering｜NOT_RUN**：Windows 可见窗口、DPI、实际文件选择器操作及人工体验均未执行，不以 offscreen 代替。

未做性能基准，不据自动化耗时推断用户操作性能。真实个人目录、正文、网络和正式数据库均未访问。新模式仍为显式 `--dev-*` 实验会话，不宣称已具备正式日常使用授权。历史 HWND 问题继续暂缓；GUI-02 既有断言不一致不在本批扩大修复。

V03B 仍为 **UNRESOLVED**；FILE-CORE03 仍为 **LOCKED**。V1 源码及原有测试未修改。

## 变更路径

- `v2/app/main.py`
- `v2/app/domain/personal_knowledge_lab.py`
- `v2/app/personal_knowledge_bridge.py`
- `v2/app/qml/pages/PersonalKnowledgePage.qml`
- `v2/app/tests/test_product_realuse07.py`
- `v2/tools/test_runner.py`
- `v2/tools/test_scopes.json`
- `v2/tools/approved_nodes.json`
- `v2/tools/evidence/product-realuse07-node-inheritance.json`
- 本报告及表格引用的脱敏 EE01 RED/GREEN 日志与 JSON 摘要

报告记录的功能/测试提交 SHA 与 Tree 将在实现提交完成后回填。回退锚点为父提交 `06124785d6bf6403076cb096e0bc421927c2b12d`；仅回退本分支，不影响其他分支。
