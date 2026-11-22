# GUI-CLOSURE03 施工与验证报告

## 1. 身份、范围与结论

- 仓库：`w1608489012-star/zhangdeng`
- 分支：`v2-gui-closure03`
- 指定父 Commit：`f1f53daeebaa57ca021f02af6691ec2abb1aaf64`
- 指定父 Tree：`ea3b4b4b4b0de5729d7c8b2438845c49b6976c30`
- 本地测试来源：与上述父提交关键文件 Blob 身份相符的 GitHub 导出源码；导出目录没有 `.git`，原生 Git 工作树检查为 **BLOCKED**。测试报告中的 EE01 锁定基线 `50e7e2c20c3f007ee7e25c2bc4f930eda3fcdfe4` 是继承的测试入口基线，不是本任务父提交。
- 本批只涉及私人资料、个人技能、设置/快捷键编辑器，以及 EE01 精确测试入口。未修改 V1 `main`、`src/` 或 V1 原有测试。
- 真实 Windows 可见 GUI、DPI、鼠标键盘、实际关闭与截图：**NOT_RUN**。本批没有调用桌面控制，也没有用 offscreen 结果代替真机验收。
- 最终远端 Commit / Tree：由推送后的分支 ref 与 GitHub Commit API 实读确认，并在交付记录中给出。报告所处 Git 树的自身 SHA 不能作为文件内容预先写入该文件。

## 2. 七项稳定 UI 责任映射

| 稳定 ID | 责任 | 页面/入口 | 本批结论 |
|---|---|---|---|
| #18 | 私人资料库 | `PersonalKnowledgePage.qml` 的闪记与资料索引 | 继承现有隔离闪记与固定合成资料子链；本批核查草稿/预览/授权/取消/未知状态及长内容布局。完整资料接入仍未实现，**部分实现**。 |
| #19 | 私人资料索引 | `PersonalKnowledgePage.qml` 的资料索引标签 | 只覆盖既有固定合成目录和双层授权，不扩大目录或格式；QML 结构及两个程序尺寸布局检查通过。真实私人资料、可见窗口仍未验，**已实现待验（受限实验子集）**。 |
| #20 | 个人技能模板编辑器 | `PersonalSkillsPage.qml` 编辑弹窗 | 保留工作空间型及两种固定工作流模板的 V1 schema、版本和权限保护；本批重跑 Core01/Core02/技能 FIX01 程序回归，**既有受限子集已验证，真实 GUI NOT_RUN**。 |
| #21 | 个人技能调用预览 | `PersonalSkillsPage.qml` 调用预览与确认弹窗 | 保持一次性预览、取消/确认、UNKNOWN、仅生成隔离配置而不运行目标；程序回归通过，真实 GUI **NOT_RUN**。 |
| #22 | 个人技能页面 | 现有功能目录路由至 `PersonalSkillsPage.qml` | 继承既有卡片、编辑、状态和安全路径；不新增通用技能中心。**受限技能卡子集已验证；可见 GUI NOT_RUN**。 |
| #30 | 设置与状态 | `SettingsPage.qml` | 占位页替换为真实分类、外观控制、实验模式状态、安全说明及确认恢复默认。V2 白名单偏好服务已接入，**本会话及隔离偏好能力程序性通过**；未迁移的 V1 设置仍未实现。 |
| #31 | 快捷键编辑器 | 设置中心“快捷键”分类 | 提供 Ctrl+K / Esc 草稿、格式与重复冲突校验、取消恢复；无键盘钩子、全局热键注册或持久化，**界面草稿部分实现，系统快捷键保存未实现**。 |

#34 通用技能中心仍留待 GUI-04，不以个人技能卡冒领。

## 3. 设置分支差异与选择性继承

开工前只读核对了：

- `v2-settings-ui01` @ `fd1aaf6472a1329288ad783c9f0da9fdd5ce149b`：真实设置分类页、`SettingsRow.qml`、微光 Palette 主题/密度令牌、当前会话切换与设置 QML 测试。
- `v2-settings-pref01` @ `09d07edc5750babc847a0b0cf7523176f565efbe`：独立 `settings_preferences.py`、启动时加载及持久化接线、损坏/非法/超限/不可写与失败恢复测试；仅使用 V2 专属偏好文件。

只选择性移植了设置页、行组件、共享 Palette、偏好服务及必要的窄 App/main 接线；没有整文件覆盖当前 `App.qml`、主桥接层、测试入口或安全配置。EE01 原节点范围与五个 `static_only` 范围均未开放。

偏好服务默认目录为 Windows 当前用户 `%LOCALAPPDATA%\\ZhangdengV2-Lab\\preferences.json`，只允许 `schema_version`、`theme`、`density`。测试通过注入 pytest 临时目录；没有写入本机真实偏好文件。保存失败时保留当前会话主题/密度并明确显示未保存；损坏、版本不支持、非法字段、超限或不可读均安全回退并报告状态。恢复默认仅保存浅色/标准，不清理业务数据。

设置状态来自当前 shell/bridge 模式。快捷键仅是草稿和冲突检查；不会改 Windows 设置、注册系统热键或宣称已经保存。文件、工作空间、设备和应用状态文案分别根据实际模式及对应 bridge 展示，不创建业务任务、计划、搜索、授权或执行副作用。

## 4. 页面检查及修改

### 私人资料

`PersonalKnowledgePage.qml` 沿用既有完整隔离业务链，本批没有改动其业务源码。新增定向 QML 检查覆盖闪记/资料索引切换入口、搜索、选择、编辑、预览/确认、保存/删除/清空确认、索引/正文授权、取消和 UNKNOWN 状态标识；程序布局检查覆盖 900×650 与 1366×768 的列表和正文面板边界，以及长正文滚动组件。测试使用无资料的禁用 bridge，不连接正式私人资料。

### 个人技能

`PersonalSkillsPage.qml` 沿用 Core01、Core02 与 GUI 可见 FIX01 形成的安全实现，本批没有改动其业务源码。新增定向检查确认技能列表、编辑、固定模板、目标排序/绑定以及一次性预览确认/取消入口仍存在。随后重跑 Core01、Core02 和技能 FIX01 的完整获准节点。没有通用脚本执行、真实工作流运行或应用启动入口。

### 设置与快捷键

原占位组件改为分类设置页，包含主题、密度、功能接入状态、权限/安全说明、保存反馈与恢复默认确认。主题和密度修改通过 Python 偏好服务显式保存；Palette 仅提供共享令牌，不自行写文件。新增快捷键草稿分类，检查格式、相同组合冲突、取消恢复及“未注册/未保存”的准确说明。普通设置导航不写偏好。

## 5. RED→GREEN 与回归

所有测试通过现有 EE01 命名入口执行，环境为隔离 Python 3.12.4、pytest 7.4.4、PySide6 6.8.3；Qt 测试使用 offscreen。

### 本批 RED

- 首轮真实缺口：`20261122T055753593263Z`，原 7 节点中 3 PASS、4 FAIL。QML 仍是设置占位组件，设置分类/偏好服务接线缺失。原始 collect/run/summary 日志保留在 `v2/tools/evidence/`。
- GUI-01 回归源身份失败：`20261122T061050110417Z`，11 PASS、1 FAIL。唯一失败是既有来源哈希测试仍固定比较父版 `App.qml`；本批对该测试的哈希期望更新为经审查的当前文件 SHA `f3283f75313fe1df4c353fe218b9d0115088101b9f22abd3522266a0d1726341`。未删节点、未降级行为断言。
- 期间测试夹具适配曾有 2 项 RED（`20261122T060438205268Z`）；原因是测试把 Repeater 动态 objectName 当作静态声明，并未遍历 QQuick 子项。修正对象查找与动态绑定检查后，最终 10 节点通过。原始日志仍保留。

### 最终批准范围结果

| 范围 | verify 收集节点 | 最终 run | 运行 ID |
|---|---:|---|---|
| gui_closure01 | 12 | 12 PASS | `20261122T061932334475Z` |
| gui_closure02 | 15 | 15 PASS | `20261122T061939206678Z` |
| skill_core01 | 20 | 19 PASS / 1 原有 SKIP | `20261122T061958361798Z` |
| skill_core02 | 21 | 21 PASS | `20261122T062014352377Z` |
| skill_visible_fix01 | 6 | 6 PASS | `20261122T062027928084Z` |
| efficiency_smoke | 15 | 15 PASS | `20261122T062037460715Z` |
| gui_closure03 | 10 | 10 PASS | `20261122T062042280772Z` |

合计 99 个节点：98 PASS、1 SKIP、0 FAIL、0 ERROR。Core01 唯一跳过原因是当前 Windows 账户不允许创建测试 symlink；该原有断言保留。每项均先 verify 再 run。五个 `static_only`（v2_full、knowledge、app_security、v1_safe、v09_safe）未运行且仍保持静态门禁。

最终关键日志包括各运行 ID 对应的 `-collect.log`、`-run.log`、`-summary.json`，以及 verify 的 collect/summary。报告保留明确 RED 及最终 GREEN 的原始证据文件。EE01 摘要均记录原生 Git 检查：导出源码无 `.git`，所以为 BLOCKED，不冒称原生检出。

额外检查：`compileall -q v2/app v2/tools` 退出码 0；本次修改的源码/配置 UTF-8 解码和行尾空白扫描通过。由于导出目录没有 Git 元数据，标准 `git diff --check` 不可用。对比扫描发现保留的 pytest RED 原始日志中含测试源码空白行的行尾空格；该证据未改写，生产源码与配置没有行尾空白或多余文件尾空行。测试工作树与父版文件对比未发现 V1 `src/`、`main` 或旧测试变更。

## 6. EE01 完整性

- GUI-03 新增 10 个精确节点，verify/run 均核对完整节点集合和源码哈希。
- `approved_nodes.json` 为 UTF-8 JSON；本地 SHA-256：`61508d040eeacd59fd7f4b7c30ee18bfaae72144525edb1738ce93299b086562`。
- `test_scopes.json` SHA-256：`62c9a521cb63e45ee809da876121eb2f574dce71096b62d98fc5613d7320ea74`；`test_runner.py` canonical SHA-256：`98dc4795888e98cc438687270d74a675114ff76100e7bd40b8062364836be4ec`。
- 原 GUI-01/02、Core01/02、技能 FIX01、效率范围节点数保持 12/15/20/21/6/15。只更新了本批实际变化源码的哈希；没有改变五个静态范围的执行属性。
- 推送后从 GitHub 重新读取清单，独立核对 UTF-8、JSON、完整节点集合和 SHA-256。

## 7. MMLR 与遗留

- **Model — PARTIAL/PASS（分范围）：** 偏好采用 V2 专属白名单和失败回退；私人资料及技能仍使用既有隔离服务与授权状态。正式全设置服务未迁移。
- **Material — PASS（程序性）：** 复用微光 Palette、SettingsRow、既有页面结构；两种窗口逻辑尺寸的 offscreen 布局检查通过。
- **Lighting — PASS（程序性）：** 保存失败、模式隔离、安全边界、冲突、取消、未知/未接入状态有明确提示。
- **Rendering — NOT_RUN：** 无真实 Windows 可见窗口、DPI、鼠标键盘、屏幕截图、关闭释放验收。

保留未完成：快捷键持久化和全局注册、全设置服务迁移、真实私人资料访问、通用技能中心 #34、上述页面的真实窗口交互，以及 GUI-05 汇总的可见验收。V03B 仍为 **UNRESOLVED**；FILE-CORE03 仍为 **LOCKED**。不合并、不发布、不启动 GUI-04。

## 8. 变更路径

- `v2/app/domain/settings_preferences.py`
- `v2/app/qml/components/SettingsRow.qml`
- `v2/app/qml/pages/SettingsPage.qml`
- `v2/app/qml/theme/Palette.qml`
- `v2/app/qml/App.qml`
- `v2/app/main.py`
- `v2/app/tests/test_gui_closure03.py`
- `v2/app/tests/test_gui_closure01.py`
- `v2/app/tests/test_skill_visible_fix01.py`
- `v2/tools/test_runner.py`
- `v2/tools/tests/test_test_runner.py`
- `v2/tools/test_scopes.json`
- `v2/tools/approved_nodes.json`
- `v2/tools/evidence/` 中本报告列出的 RED、verify 与最终 run 原始证据。

回退锚点为指定父提交 `f1f53daeebaa57ca021f02af6691ec2abb1aaf64`。