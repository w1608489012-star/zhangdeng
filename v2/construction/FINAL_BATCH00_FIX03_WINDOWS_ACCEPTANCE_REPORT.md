# FINAL-BATCH00-FIX03 Windows 原生定向修复与最终验收报告

- 授权：t976u / pt976u
- 报告生成时间：2026-11-26 17:55:00 +0800 Asia/Taipei（UTC+8）
- 最终裁决（本执行方）：**关闭门禁未全部满足。不宣布 Batch 00 通过。未推送远端。等待总控最终裁决。**
- 本报告区分三类证据：修复前证据、修复后测试、干净工作树验收证据。

---

## 1. 身份

| 项 | 值 |
| --- | --- |
| 基线 Commit | `df7f3c73900d78ca354f4a47b3720de4c9d11bae` |
| 基线 Tree | `64b80ccee7615f5cec26efc449e6cae8ee250383` |
| 修复 Commit（本地，未推送） | `bc38633f04dc4c76b530eed1d5a4fdab6b43fa43` |
| 修复 Tree | `2090f989c436e0f9578a01e55443cd0324c93e46` |
| Parent | `df7f3c73900d78ca354f4a47b3720de4c9d11bae` |
| 分支 | `v2-final-batch00` |
| 修复工作树 | `D:\codex\zhangdeng-final-batch00-fix03` |
| 干净验收工作树 | `D:\codex\zhangdeng-final-batch00-fix03-acceptance` |
| 作者/提交时间 | 2026-11-26 17:21:54 +0800 Asia/Taipei（UTC+8） |
| `core.autocrlf` | 两仓均为 `false`（仓库级，首次检出前设置） |
| Python / pytest / PySide6 | `D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe`（3.12.4 / 7.4.4 / 6.8.3） |
| 锁定 EE01 runner | 工作树内 `v2/tools/test_runner.py`（canonical hash 保持 `24d494819f158b2cf1c6a063b08028109f04c8c44e21d4a5a02535efd976ea62`） |
| 官方包装器 / 汇总器 / 启动器 | 验收仓 `v2/verification/final-batch00/` 内官方文件，未改启动器源码 |

FIX02 验收仓 `D:\codex\zhangdeng-final-batch00-fix02`、其证据、历史 handoff、ENV01、Track X、`E:\Projects\zhangdeng`、WSL `~/projects/zhangdeng` 均未改写。未改 `D:\codex` ACL，未改系统符号链接策略，未解锁 FILE-CORE03，未开展 Batch 01，未发布，未推 main。

---

## 2. 缺陷定性

**二者都有：测试装配缺陷 + 产品 QML 安全缺陷。** 不是单纯的断言文案问题。

装配链：测试 fixture `_window` → `QQmlApplicationEngine.setContextProperty("scenarioInsight", …)` → QML `CoordinationPage`。

1. **测试装配缺陷（主因之一）**  
   `v2/app/tests/test_gui_closure04.py` 的 `_window` 构造了官方 `ScenarioInsightBridge(None)`，但没有在引擎上保留 Python 引用。PySide6 的 `setContextProperty` 不负责延长 Python 对象寿命（与 `v2/app/main.py` 第 722 行附近不同：`main()` 在进程期内持有 `scenario_insight`）。对象被回收后，QML 侧 `scenarioInsight` 变为 `null`。`beginNewScenario` 在更新「尚未保存」文案之前调用 `scenarioInsight.setDraftDirty`，于是在默认「情境服务未接入；页面草稿不会保存到本地服务。」处中断。这不是产品 `main()` 的同类寿命缺陷。

2. **产品 QML 安全缺陷（主因之二）**  
   `v2/app/qml/pages/CoordinationPage.qml` 多处直接读取/调用 `scenarioInsight.*`，在情境服务未接入或上下文属性为 null 时出现属性读取与 `setDraftDirty` TypeError。即使装配修好，状态 B（官方禁用桥）仍需要空安全保护，且不得伪造本地保存成功。

依据文件与调用点：`test_gui_closure04.py`（`_window` / `setContextProperty`）、`v2/app/main.py`（`setContextProperty("scenarioInsight", scenario_insight)` 且持有引用）、`v2/app/scenario_insight_bridge.py`（官方 `ScenarioInsightBridge(None)` 安全空快照）、`CoordinationPage.qml`（`beginNewScenario`、`saveScenario` 及未守护绑定）。

---

## 3. 定向修复改了哪些文件

仅修复工作树提交，共 4 个文件，185 insertions / 71 deletions。未改 V1/main，未改无关业务源码，未删除或跳过批准节点。

| 文件 | 作用 |
| --- | --- |
| `v2/app/qml/pages/CoordinationPage.qml` | 增加 `hasScenarioInsight` / `scenarioServiceEnabled` / 只读快照与列表守护、`markDraftDirty`、`unconnectedDraftStatus`。未接入时明确提示且拒绝保存；接入时草稿初始化、编辑「尚未保存」、职责隔离仍走原合同。`newScenarioCard` 允许在未接入时创建本机草稿。最终 SHA-256 `a8cd57a89f11aed4b9d4acc9779894ec0b0a33527fd754ab6e0d8818738976de`（37623 字节）。 |
| `v2/app/tests/test_gui_closure04.py` | `_window` 将官方上下文对象保留在 `engine._retained_context_objects`，默认桥 parent 到 engine。状态 B 使用官方 `ScenarioInsightBridge(None)`（不是空壳/假服务）。状态 A 使用隔离目录中的真实 `ScenarioInsightLabAdapter`。补充 `_simulate_quick_text_edit`（PySide6 6.8 的 `QTest.keyClicks` 不能作用于 `QQuickItem`）与 `_qml_list`（`QJSValue.toVariant()`）。最终 SHA-256 `4ce6b97c3d06f9cff41f20c3c5b8c9cfa3ccc1674e80d4ba6be29143c02577b5`（22389 字节）。 |
| `v2/tools/test_scopes.json` | 仅校准被本修复合法影响的 pin：`gui_closure04` 测试文件 pin，以及 `product_realuse14` 的 `CoordinationPage.qml` pin。目录 SHA-256 `f4d0612712f55a584c5c0285a12ecbe18e90d31ab5f1b480fb359921a2b225e1`。保留 CRLF。 |
| `v2/tools/test_runner.py` | **只**更新 `EXPECTED_CATALOG_SHA256` 与新目录一致。runner 逻辑 / canonical hash **未改**，仍为 `24d494819f158b2cf1c6a063b08028109f04c8c44e21d4a5a02535efd976ea62`。 |

完整源码差异：`D:\codex\handoff\final-batch00-fix03\evidence\05-fix03-source.diff`（40333 字节，SHA-256 `39359b962de4e1a8690dda76657b2e67fe03cfd18fbc91de4a173481065ac8dc`）。

---

## 4. A/B 两种真实状态验证

均在锁定 EE01 runner 的实际 `gui_closure04` 运行中覆盖，不以 `py_compile` 替代。

**状态 A（情境服务已接入）**：真实隔离 `ScenarioInsightLabAdapter` + `create_persistent_app_workspace_bridge`。断言：草稿正常初始化；编辑后显示「尚未保存」；草稿修改状态真实生效；不可用证据与情境草稿职责隔离；保存与导航保护符合原合同。通过。

**状态 B（情境服务未接入）**：官方 `ScenarioInsightBridge(None)`，非空壳。断言：明确提示服务不可用；不伪造本地保存成功；无 null 属性读取或方法调用 TypeError；不允许未经授权的保存。通过。

---

## 5. 修复前证据（只读）

1. FIX02 主证据（未改原件）：  
   `D:\codex\zhangdeng-final-batch00-fix02\v2\tools\evidence\ee01-20261126T085432780042Z-run.log`  
   7043 字节，SHA-256 `3a6204fd1df4d75c435575efe29e7068d3fcfec9bda25cf84c84e8d5b1d91c3c`（与授权声明一致）。  
   节点：`v2/app/tests/test_gui_closure04.py::test_coordination_separates_unavailable_evidence_from_scenario_draft`。期望 `scenarioDraftStatus` 含「尚未保存」，实际「情境服务未接入；页面草稿不会保存到本地服务。」；QML 多处读 null；`setDraftDirty` 调用对象为 null。

2. FIX03 修复工作树复现（同一提交基线、锁定 EE01 runner）：  
   `D:\codex\handoff\final-batch00-fix03\evidence\repro\ee01-20261126T091226143780Z-run.log`  
   2833 字节，SHA-256 `2393ad63a7b38021706d695478f0c5398fbeb2c523eba256ade1df3df17f1d2b`。  
   同一节点、同一类断言失败。本条日志较短，未完整重印 captured-stderr 中的 TypeError 块，但诊断与主证据同类。

---

## 6. 修复后测试（修复工作树，提交前）

锁定 EE01 runner 运行 `gui_closure04` 全部 13 个节点：

- 日志：`D:\codex\handoff\final-batch00-fix03\evidence\post-fix-gui-closure04\ee01-20261126T092054188982Z-run.log`
- 101 字节，SHA-256 `ce5d1e024bf28a1a62ab8cd5988171bf34e508cf3daba875bb806e6dc6310fc0`
- 结果：**13 passed in 2.13s**，日志中 TypeError 计数为 0。
- 时间：约 2026-11-26 17:20:54 Asia/Taipei（UTC+8），run_id `20261126T092054188982Z`。

本地提交信息写明了原因、装配/QML/测试改动及 A/B 验证。未 force，未在此步推送。

---

## 7. 干净工作树验收证据（Commit `bc38633f…`）

验收仓于 2026-11-26 17:22:32 Asia/Taipei（UTC+8）从修复仓 fetch/checkout 上述提交，`core.autocrlf=false`，fsck 0。验收时该仓是干净检出；随后官方 28 范围运行产生了未提交的 `ee01-*.summary.json` 及两份 runner/事实 JSON 修改，**没有写回修复提交，也没有改业务源码**。权威结论不以这些缓存文件代替 `*.result.json`。

### 7.1 28 个批准范围（锁定 EE01 + 官方包装器）

- 时间：2026-11-26 17:25:13–17:34:55 Asia/Taipei（UTC+8）
- 结果目录：`D:\codex\handoff\final-batch00-fix03\evidence\wrap\bc38633f04dc4c76b530eed1d5a4fdab6b43fa43\`
- 汇总：`D:\codex\handoff\final-batch00-fix03\evidence\07-28scopes-summary.json`（3012 字节，SHA-256 `4c2ab6e02445890311ac6c950d2f411eb93573959ea342d27f9d59c01020ae91`）
- 包装器退出码 0
- **28 / 28 范围 PASS**（权威以 utf-8-sig 的 `*.result.json` / runner JSON 为准）
- 节点：**330 passed + 2 skipped = 332**，0 failed
- `gui_closure04`：**13/13 PASS**（本轮新提交，不用 `17adea81` 或 `df7f3c73` 的旧 PASS）
- `product_realuse05`：**7/7 PASS**
- `product_realuse14`：PASS（已使用本修复合法校准的 `CoordinationPage.qml` pin）

符号链接 SKIP（如实记录，未改系统策略，不写成已验证安全能力）：

- `product_realuse06`：Windows symlink creation is unavailable without changing system policy
- `skill_core01`：the current Windows account cannot create test symlinks

### 7.2 库存 / 批准节点 / static_only / 43 个稳定 UI ID

- 官方 catalog + `approved_nodes.json` + `test_runner.py --list`：33 个范围 = 28 approved + **5 个 static_only 保持锁定不执行**；库存节点 **1334**；批准节点 **332**。证据：`evidence/aux-gates/08-inventory.json`（SHA-256 `2b0ab19fdcc35765944a570ff45c2b95c5e909485ec5ba1646d25d94e132dde5`）。
- 43 个稳定 UI ID：以验收仓 `v2/app/qml/pages/FeatureCatalog.js` 为来源，在当前提交上重新计数：**43 个 id，全部唯一，无重复**。清单：`home`, `navigation`, `quick-commands`, `quick-control`, `workspace-clipboard`, `workspace-clipboard-text`, `workspace-favorite-add`, `workspace-favorites`, `workspace-launch-preview`, `file-rename-preview`, `file-task-details`, `files`, `device-profile`, `device-trends`, `diagnostics`, `health-question-confirmation`, `health-records`, `running-windows`, `running-windows-workspaces`, `skills-apps-tasks`, `skills-apps-tasks-apps`, `skills-apps-tasks-skills`, `skills-apps-tasks-tasks`, `personal-knowledge`, `personal-knowledge-index`, `personal-skill-editor`, `personal-skill-invocation-preview`, `personal-skills`, `automation-rule-editor`, `automation-rules`, `automation-rules-activity`, `automation-rules-runs`, `automation-workspace-plan`, `workflow`, `workflow-approval-preview`, `workflow-editor`, `coordination`, `insights`, `proactive-coordination`, `scenario-editor`, `scenarios`, `settings`, `settings-shortcut-editor`。

### 7.3 BOM 汇总器与官方启动器预检

- 官方 `windows_acceptance_summary.py`：有 BOM / 无 BOM 均可汇总，非法 JSON 仍为 ERROR。证据：`evidence/aux-gates/09-summary-bom.json`（SHA-256 `ee76f5a40d14f9cadc0b6cd51877dca768cb1828d0649c66d8930c5a18454697`）。
- 官方 `launch_real_windows_gui.py` 语法/参数/路径预检通过。接受的用户私有目录示例：`C:\Users\16084\Documents\FINAL-BATCH00-FIX03-evidence` 与 `C:\Users\16084\FINAL-BATCH00-FIX03-isolated`（不在 `D:\codex` 下，也不落在真实 `LOCALAPPDATA` 之内）。预检拒绝 `C:\Users\16084\AppData\Local\FINAL-BATCH00-FIX03-isolated-should-reject`。证据：`evidence/aux-gates/10-launcher-preflight.json`（SHA-256 `eadc909915576441d2b3d316660705b91bf84b8f406653f5a907ae503eee3920`）。未手工拼接或修改启动器源码。

### 7.4 v09_safe 外部来源 pin（未验证，不记为通过）

`v09_safe` 为 static_only，expected_node_count 80，本轮**未执行**。`source_sha256`（11 个 `@v09/tests/…`）与 `trusted_script_sha256`（`crash_worker`, `ntfs_probe`）仅作为目录声明记录，**本轮未对外部来源做独立核验，不记为通过**。

### 7.5 历史保留

- REM-005 MITIGATED
- V03B UNRESOLVED
- FILE-CORE03 LOCKED（未擅自解锁）

---

## 8. REM-011 / REM-012（干净工作树，官方启动器）

### 8.1 方法

- 官方启动器：验收仓 `v2/verification/final-batch00/launch_real_windows_gui.py`
- 正式参数：`--evidence-dir`、`--isolated-local-app-data`、`--window-size`（仅 `1366x768` / `900x650`）
- 启动器自身清除 `QT_QPA_PLATFORM` 后走 Windows 原生默认；`runtime.jsonl` 记录 `qt_platform=windows`、`window_visible=true`、`visible_window_gate=PASS`。两档尺寸的逻辑尺寸分别为 `[1366,768]` 与 `[900,650]`。
- 用户私有隔离目录（新建、空目录，不在 `D:\codex`、不在真实 LOCALAPPDATA 下），例如：  
  `C:\Users\16084\FINAL-BATCH00-FIX03-isolated-1366-20261126T174914`  
  `C:\Users\16084\FINAL-BATCH00-FIX03-isolated-900-20261126T174915`（实际以各轮时间戳为准）
- 官方证据目录：`C:\Users\16084\Documents\FINAL-BATCH00-FIX03-evidence\`
- 取图：已验证的 PID 进程树 + `PrintWindow`，只拍目标窗口「掌灯 V2 · UI施工候选」。不是 EE01 offscreen，不复用旧截图，未触碰真实 `ZhangdengV2-Lab` 数据（仅写入上述隔离目录内的 `ZhangdengV2-Lab\product-realuse04`）。
- 权威本轮结果：`D:\codex\handoff\final-batch00-fix03\evidence\rem-011-012-r4\`  
  `REM-011-012-RESULT.json` 55413 字节，SHA-256 `6b4d913c6b19eef7a637c10c15f07644bb0a842802eeb9a2789a83fa7c0f1615`  
  时间：2026-11-26 17:49:14–17:51:11 Asia/Taipei（UTC+8）  
  操作日志：`operations.jsonl`；截图：`screenshots\`（19 张，全部非空白）。  
  先前 r1（UIA `IntPtr` 转换失败）与 r2/r3（AutomationId 前缀与草稿输入未触发 QML `textEdited`）保留为排障证据，**不以之为通过依据**。

两轮窗口均在启动器进程树内：Popen 为锁定 venv `python.exe`，可见窗口属主为子进程（本次映像名为 `C:\Users\16084\anaconda3\python.exe`，与 Track X 已验证现象同类），`owner_is_descendant=true`。

### 8.2 已取得的真实交互证据

- **REM-011 尺寸与主页面**：Home 与「全部功能」在 1366×768 与 900×650 均有非空白目标窗口截图。设置页模式标签读取为「本机应用工作空间持久化实验」。全部功能标题读取为「全部功能」，可见多条 `featureRow_*` / `featureStatus_*`。
- **文件工具**：成功打开「本地文件搜索」，并能独立定位搜索输入（`fileSearchKeywordInput`）与历史刷新（`fileTaskHistoryRefreshButton` /「刷新历史」）。`PrintWindow` 截图可见搜索范围、授权按钮与「搜索文件（只读）」。
- **REM-012 部分路径**：可打开协调与洞察 → 情境卡 → 新建情境卡。初始状态文案为「新情境卡草稿；尚未保存，也不会触发建议。」（服务已接入时的初始化文案，与未接入前缀不同）。之后成功保存一张情境卡，截图与 UIA 树可见 `FIX03已保存情境卡……。保存情境卡阿FIX · v1`、入口「设备监测主界面」、规则状态启用。取消后再打开，「不应保留的改动」未出现在卡片标题中。隔离目录内出现 `ZhangdengV2-Lab\product-realuse04\workspace.sqlite3`（618496 字节）及 `scenario-insight\config.ini`，证明写入发生在用户私有隔离树，而非真实 Lab 目录。

### 8.3 未关闭的 REM 阻断（因此不能记 REM 通过）

本轮 REM 总评：**PARTIAL**，不得记为 REM-011/012 完整通过。

1. **未保存导航保护未在真实 GUI 中观察到（精确位置）**  
   在编辑器仍可见已改名称/说明、且已添加入口的情况下，UIA 调用侧栏「⌂  工作台」后，窗口实际回到「本机工作台」，**没有出现**标题为「情境卡草稿尚未保存」或按钮「继续编辑」的对话框。截图：`rem-011-012-r4\screenshots\10-nav-guard-1366x768.bmp`。  
   对应产品路径：`shell_bridge.py` 的 `navigate()` + `main.py` 中 `add_navigation_guard(lambda: not (bridge.currentPage == "coordination" and scenario_insight.dirty))` + `App.qml` `handleCoordinationNavigationBlocked`。自动化输入同时使用了 UIA ValuePattern 与 SendKeys，名称被 IME/重复输入污染为「FIX03验收情境卡……验收情境卡阿FIX」；当时 `scenarioDraftStatus` 被覆盖为「同一目标不能重复添加。」（第二次添加入口，因未能从下拉框选出第二个不同目标）。**不能排除是自动输入未把 `scenarioInsight.dirty` 置位，也不能在本轮把该导航保护记为已验证通过。** 测试状态 A 的导航保护已由 EE01 节点覆盖，但不能替代本次真实 GUI 证据。

2. **文件「安全重命名预览」未在本轮会话中显现**  
   `FilesPage.qml` 中 `fileRenamePreviewCard` 的 `visible: fileSearch.renameCapabilityEnabled`。本轮隔离会话下 UIA 树找不到 `fileRenameGenerateButton` /「生成重命名预览」。PageDown / ScrollPattern 未能滚动 QML Flickable，截图 03 与 03b 仍停在搜索区。历史控件可被 UIA 定位，但未得到独立的目标窗口截图把「搜索 / 重命名 / 历史」三块同时或分别完整展示。按 UAT「分别检查」要求，本项未关闭。

3. **受控保存失败路径未独立执行**  
   驱动最初只搜索 `*.db` / `*.sqlite`，漏了实际文件 `workspace.sqlite3`，故当时 `isolated_db_candidates` 为空、未实施 SQLite 触发器或等效受控失败。发现该路径是在会话结束之后，**未再对运行中的 GUI 做一次受控失败**。不得补记为已验证。不扩大对隔离数据库的事后改写。

4. **两个入口与顺序调整未完整完成**  
   只稳定加入一个入口「设备监测主界面」；下拉展开后未解析到可点的第二个 ListItem；「下移」按钮 `enabled=false`（仅一项时符合产品逻辑）。

先前 r1–r3 的失败位置：r1 为 PowerShell `[IntPtr]$env:REM_HWND` 在 Windows PowerShell 5.1 中不能从字符串转换；r2 起 AutomationId 实际为 `QGuiApplication.appWindow.<objectName>` 前缀，精确匹配失败（已在 r3/r4 用后缀匹配修复）。这些是验收驱动问题，不是产品回归依据。

---

## 9. 关闭门禁对照与推送

| 门禁 | 状态 |
| --- | --- |
| 修复前先复现同一节点/同类断言 | 满足 |
| 缺陷定性落到文件与调用点 | 满足（装配 + 产品 QML 安全） |
| A/B 两种真实状态 | 满足（EE01 gui_closure04） |
| 修复后 gui_closure04 13/13，TypeError 消失 | 满足 |
| 合法 pin 校准并记录 | 满足 |
| 本地非强制提交，记录 Commit/Tree/Parent 与完整 diff | 满足 |
| 干净工作树 28 批准范围全 PASS（新提交） | 满足（330+2=332） |
| 1334 库存 / 332 批准 / 5 个 static_only 锁定 | 满足 |
| 43 个稳定 UI ID 唯一且存在 | 满足 |
| product_realuse05 7/7 | 满足 |
| BOM 汇总器与启动器预检 | 满足 |
| 符号链接 SKIP 如实记录 | 满足 |
| v09_safe 外部 pin 独立记为未验证 | 满足 |
| 历史保留 REM-005 / V03B / FILE-CORE03 | 满足 |
| REM-011/012 完整真实 GUI 交互、导航保护、重命名分区、受控保存失败 | **未满足**（见第 8.3 节） |
| 非强制推送 `v2-final-batch00` 并核验远端 | **未执行**（因上一门禁未关闭） |

**最终裁决：不通过关闭，不宣布 Batch 00 通过，不推远端。** 修复提交仅存在于本机两个工作树，HEAD 均为 `bc38633f04dc4c76b530eed1d5a4fdab6b43fa43`。V1/main 冻结。等待总控裁决。

本报告写入验收仓 `v2/construction/` 仅为交付副本，**不提交进 `bc38633`，以免改变已验收提交的 Tree。**

---

## 10. 证据索引（SHA-256）

| 证据 | 字节 | SHA-256 |
| --- | ---: | --- |
| FIX02 主失败日志（只读） | 7043 | `3a6204fd1df4d75c435575efe29e7068d3fcfec9bda25cf84c84e8d5b1d91c3c` |
| FIX03 复现日志 | 2833 | `2393ad63a7b38021706d695478f0c5398fbeb2c523eba256ade1df3df17f1d2b` |
| 修复后 gui_closure04 13/13 日志 | 101 | `ce5d1e024bf28a1a62ab8cd5988171bf34e508cf3daba875bb806e6dc6310fc0` |
| 完整源码差异 `05-fix03-source.diff` | 40333 | `39359b962de4e1a8690dda76657b2e67fe03cfd18fbc91de4a173481065ac8dc` |
| 提交身份 `05-fix03-commit-identity.json` | 531 | `09d3eacc9843dfdb028cd7f4399f4666e79baf0e8a87fe779b8f911cb2ad92df` |
| 验收仓恢复身份 `06-acceptance-restore-identity.json` | 607 | `372c93f677c8ae4718da86f0de68d57ce54fc427d06720a71cc7ada81ed1ee1e` |
| 28 范围汇总 `07-28scopes-summary.json` | 3012 | `4c2ab6e02445890311ac6c950d2f411eb93573959ea342d27f9d59c01020ae91` |
| 库存核验 `08-inventory.json` | 3970 | `2b0ab19fdcc35765944a570ff45c2b95c5e909485ec5ba1646d25d94e132dde5` |
| BOM 汇总回归 `09-summary-bom.json` | 1177 | `ee76f5a40d14f9cadc0b6cd51877dca768cb1828d0649c66d8930c5a18454697` |
| 启动器预检 `10-launcher-preflight.json` | 1398 | `eadc909915576441d2b3d316660705b91bf84b8f406653f5a907ae503eee3920` |
| REM r4 结果 `REM-011-012-RESULT.json` | 55413 | `6b4d913c6b19eef7a637c10c15f07644bb0a842802eeb9a2789a83fa7c0f1615` |

交接目录：

- `D:\codex\handoff\final-batch00-fix03\`（报告 + SHA-256 sidecar + 关键证据 + 完整源码差异）
- 盒子 `/workspace/final-batch00-fix03/`（同期副本）

---

## 11. 向总控汇报摘要

- 缺陷定性：装配缺陷 + 产品 QML 安全缺陷。
- 改动文件：`CoordinationPage.qml`、`test_gui_closure04.py`、`test_scopes.json`（两处合法 pin）、`test_runner.py`（仅 catalog 期望哈希）。
- A/B：EE01 实测均通过。
- gui_closure04：修复后与干净验收树均为 13/13。
- 新 Commit/Tree：`bc38633f04dc4c76b530eed1d5a4fdab6b43fa43` / `2090f989c436e0f9578a01e55443cd0324c93e46`。
- 28 范围权威计数：28 PASS，330 passed + 2 symlink SKIP = 332。
- REM-011/012：PARTIAL。官方启动器、可见 windows 平台窗口、PID 树 PrintWindow、Home/全部功能双尺寸、设置模式、文件搜索、情境卡保存与再打开已取证；**导航保护未观察到、重命名分区未显现、受控保存失败未执行**。
- 最终裁决：关闭门禁未全部满足，不宣布 Batch 00 通过。
- 是否推送：否。无远端新身份。
- 剩余阻断与证据：见第 8.3 节与 `D:\codex\handoff\final-batch00-fix03\evidence\rem-011-012-r4\`。
