# FINAL-BATCH05-LAYOUT-REDESIGN-MIDGATE-FIX05 报告

## 结论

BLK-C04 与 BLK-C05 的限定整改已完成，隔离 Qt/QML 运行探针在最终候选上为 **PASS**。本报告仅记录本轮两份 QML 文件的修改及对应证据。中间门禁仍为 **MIDGATE / NOT ACCEPTED**，现提交 Antigravity 进行 CLOSURE03 定向增量复验；本报告不代表 NATIVE READY 或整体 GUI 验收通过。

## 工程身份

| 项目 | 身份 |
|---|---|
| 分支 | `v2-final-batch05-layout-redesign-implement01` |
| 开工报告 HEAD | `68e205870303f38eafff01b1d3a80618d30768df` |
| 开工产品源码基线 | `36401a9fbaf61684b34fc20287bc4a975ba3b66b` |
| 开工 App Tree | `742bb8ce20024336ea2985912178b52bb493b928` |
| 产品整改 Commit | `5eeaae6a2d4fc1d4c116035ba4ec54b8e1818c80` |
| 产品 Tree | `aeddd7eceefd721364975dee28ed324baf2585c9` |
| 产品 Parent | `68e205870303f38eafff01b1d3a80618d30768df` |
| 产品 App Tree | `ca2f2f9ab809d4f1a79224ae3ee3168677c774b6` |
| 产品变更范围 | `WorkflowCenterPage.qml`、`ZDTabBar.qml` 两个获准文件 |

开工时确认分支和报告 HEAD 与指令一致，工作树干净，HEAD 的父提交为指定产品基线；产品源码 Tree 与 App Tree 均与指令相符。产品提交只包含授权的两份 QML 源码。未修改 Python、正式测试、Pin、批准节点、后端、V1、main、安全插件或权限配置。

## BLK-C04｜搜索输入空格与 Bridge 同步

### 根因

此前搜索框直接以 Bridge 的规范化 `searchQuery` 作为声明式文本值，而 Bridge 在每次输入时会去除首尾空格。字段每次接收 Bridge 的变化通知后都可能重绘为规范化值，因此用户输入中的空格被清除，连续键入 `Alpha Beta` 会变成 `AlphaBeta`。

### 修复

将当前编辑文本与 Bridge 已接受的筛选条件分开保存。TextField 在编辑时保留输入缓冲；Bridge 仍是实际筛选查询的唯一来源。另记录已接受查询，仅当 Bridge 的查询值确实变化时才用其同步输入框。普通刷新等不改变查询的 `changed` 通知不再覆盖未完成输入。编辑完成时使用 Bridge 接受的规范化值；Bridge 拒绝输入时恢复至接受值；Bridge 外部修改或连接替换时同步；断连状态保持字段不可用。

### RED / GREEN 证据

- CLOSURE02 的独立原始探针已直接复现：输入 `Alpha ` 后再输入 `Beta`，字段成为 `AlphaBeta`，没有匹配项。原始证据为 `reference/CLOSURE02/independent_evidence/closure02_independent_probe.json`。
- 本轮新增边界 RED：输入 `Alpha ` 后仅刷新工作流列表，字段被覆盖为 `Alpha`，随后输入 `Beta` 得到 `AlphaBeta`；记录于 `evidence/run-08-red.log` 与 `evidence/red/fix05-targeted-probe.json`。
- 最终 GREEN：`evidence/run-09-green.log` 与 `evidence/final/fix05-targeted-probe.json` 记录所有搜索场景通过：
  - 连续输入 `Alpha `、`Beta`，编辑框保留中间空格，Bridge 接受 `Alpha Beta`，命中合成工作流“Alpha Beta 巡检”。
  - 普通列表刷新不会清除仍在编辑的尾随空格；连续输入仍正确命中。
  - 多词查询、中文及中英文混合查询均按 Bridge 过滤结果显示。
  - 光标中间插入后位置仅按插入长度移动；删除字符及清空查询结果正确。
  - 首尾空格在编辑结束后规范化为 Bridge 接受值。
  - 120 字符上限及 Bridge 拒绝的超长输入会回到已接受查询。探针临时将输入控件上限设为 121 以使第 121 字符到达 Bridge 拒绝路径；正式 QML 上限仍为 120。
  - 外部 Bridge 查询更新会同步字段；断连时输入控件禁用，重新连接后恢复接受查询。

筛选事实仍由 Bridge 提供；最终隔离数据库中任务数为 0、工作流运行数为 0。没有执行工作流或产生外部副作用。

## BLK-C05｜溢出菜单唯一勾选状态

### 根因与修复

`MenuItem.checkable` 会自行切换勾选状态。再次点击当前项或选择被守卫拒绝的目标时，菜单项的本地切换会与 `currentId` 的事实状态不同步。现在 `onTriggered` 在派发选择前立即将 `checked` 恢复为基于 `root.currentId === modelData.id` 的 `Qt.binding`，使勾选状态始终由真实当前项决定。

### 运行证据

`evidence/final/fix05-targeted-probe.json` 的 C05 结果为 PASS。使用正式 `ZDTabBar.qml` 建立七项隔离控件夹具并记录实际属性、点击/按键结果与信号数：

- 初始仅当前项 tab3 勾选；鼠标选择 tab1、tab5 后各自成为唯一勾选项。
- 再次点击当前 tab5 后仍仅 tab5 勾选，选择事件计数只增加一次。
- 选择回调拒绝 tab1 时，当前项仍为 tab5 且仅 tab5 勾选；回调允许后选择 tab1，实际当前项与唯一勾选同步。
- 键盘 Home、Down、Return 选择 tab2，事件增量为 1；Esc 关闭再打开仍仅 tab2 勾选。
- 外部更新当前 ID 为 tab4 后，仅 tab4 勾选；从溢出切换到直接页签显示、再切回溢出时仍由 tab4 显示唯一勾选。

七项选择项使用控件夹具，允许/拒绝由夹具回调控制，验证组件对守卫拒绝和放行结果的反映；这不是对真实未保存草稿确认弹窗的人工交互验收。生产调用点另行实测：当前 `ZDTabBar` 仅用于 `WorkspaceCorePage.workspaceDetailTabs` 与 `WorkflowCenterPage.workflowSectionTabs`；900×650 下两处三项页签均直接可见、未溢出。工作空间实际页签使用 Space、Return、Enter 在三个非当前项之间切换，按前后实际 `workspaceDetailTab` 和可见性确认均通过；工作流三项页签均可见。其他页面使用的是 Qt 原生 `TabBar`，不受本组件改动影响。

## 验证环境与限制

- Python 3.12.4、PySide6 6.8.3、Qt 6.8.3。
- 使用 `windows` Qt 平台、软件 Quick 后端、隔离 SQLite、合成禁用工作流；窗口实际显示并由 `QQuickWindow.grabWindow()` 保存截图。
- 搜索文本使用投递到活动 `QQuickWindow` 的 Qt `QKeyEvent`，菜单通过 QtTest 鼠标/键盘事件操作。该证据不是实体键盘操作，也不是中文输入法 IME 验收；中文字符经 Unicode Qt 键事件送入文本输入链路。
- 截图逻辑窗口为 900×650；保存图像为 1125×813 像素。该像素比例只描述本次渲染输出，不作为 DPI 合格证据。
- 最终 QML 加载无 Qt/QML 警告；适配器关闭后窗口不可见，隔离会话正常释放。
- 没有运行 EE01、pytest 批准范围或完整回归，也没有使用 Computer Use。该专项不替代 Windows 人工输入法、真实鼠标键盘或总控验收。

## 证据来源与历史归档溯源

- CLOSURE02 报告及 `SHA256SUMS.txt` 的文件身份均保留；原始独立探针、两张溢出菜单失败截图及相关工作空间截图原样复制在 `reference/CLOSURE02/`，对应原校验值可在该目录清单复核。
- 修正后的 FIX03 终版归档：`FINAL_BATCH05_LAYOUT_REDESIGN_MIDGATE_FIX03.zip`，SHA-256：`113f1c9124da3f4ac830201456fea863335fcf9148aff296cca35b0a8382ffbf`。该哈希与归档旁的 `.sha256` 文件一致。
- FIX03 历史截图的来源提交按归档 `PACKAGE-MANIFEST.json` 标注：`screenshots/before/` 为 `3ed91f7553af85eae7dd5dda0e17bae5ed56e0ac`，`screenshots/after/` 为 `e87b357d62f3e7203a1c211db48fc69d28b0d5e7`。本轮截图属于 FIX05 最终候选，不与历史截图混记。

## 状态与后续门禁

| 项目 | 状态 |
|---|---|
| BLK-C04 搜索缓冲与 Bridge 唯一筛选事实 | FIX05 隔离 Qt/QML 探针通过，待 Antigravity CLOSURE03 定向复验 |
| BLK-C05 溢出菜单勾选与生产调用点 | FIX05 隔离 Qt/QML 探针通过，待 Antigravity CLOSURE03 定向复验 |
| 正式测试、Pin、批准节点及 EE01 | 本轮未修改、未运行 |
| 原生人工 GUI / 中文输入法 | 未验证 |
| MIDGATE / NATIVE READY | 仍 NOT ACCEPTED / 未获准 |

本轮完成后停止于中间门禁，等待 Antigravity CLOSURE03 定向增量复验。未推送、合并、发布或迁移其余页面。
