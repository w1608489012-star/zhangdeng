# FINAL-BATCH05-FIX02-FINALIZE-NATIVE 复验报告

- 令牌：t1024u / pt1024u（FINAL-BATCH05-FIX02-FINALIZE-NATIVE）
- 性质：只复验，不修改产品源码；不关闭 FIX02、Batch04 或 Batch05；不宣布整批最终 PASS
- 时间口径：Asia/Shanghai（UTC+8）
- 施工机：85b0a0b8-8416-4411-9a4e-ec7dcc9a0b47（笔墨书香的电脑）。未使用 8eb7de2b-…
- 工作树：`D:\codex\zhangdeng-final-batch03`，分支 `v2-final-batch05`（仅本地、未推送）
- 正式入口：`D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe -u -B v2\app\main.py --dev-isolated-db --dev-window-size 900x650`（宽屏取证临时改用启动参数 `1366x768`，不改系统显示/DPI）
- 隔离根：`C:\Users\16084\agent-tools\batch05-fix02-finalize-native\`（未写入 `D:\codex` 或真实 LOCALAPPDATA）
- 自动化：已批准隔离 venv `C:\Users\16084\agent-tools\batch05-poc01-venv\`（pywinauto 0.6.9）
- 截图：PrintWindow(PW_RENDERFULLCONTENT)。关闭：WM_CLOSE，不杀进程

本报告不自行将 N-01 / N-05 / N-06 标为 PASS，交总控视觉裁决。累计 GUI 矩阵仍按总控口径 73/76 理解，等待 FIX02 及 Batch04 正式关闭裁决。

---

## 1. 门禁 0（已通过，非 BLOCKED）

在工作树上核验到 Codex FIX02-FINALIZE 最新本地提交，不是开工父提交，也不是更早 FIX02 / FIX01 锚点。

| 项 | 值 |
|---|---|
| FINALIZE Commit | `89f7ab4bd10a17157bb8c6d763dfe83121967b17` |
| Tree | `970ff0fb358092a8b6ba60e6fe623d7a267e4bfc` |
| Parent | `82c8d8ef5f968842b401110cb316c5815d1c0482`（恰为已知开工父提交） |
| 父 Tree | `715f8bebed418e3cfa6950fd3798884e7a655403` |
| 作者日期 | 2026-11-30 17:24:37 +0800 |
| 说明 | fix: close final batch05 GUI residuals |
| HEAD 是否等于开工父提交 `82c8d8ef…` | 否 |
| Tree 是否等于父 Tree `715f8be…` | 否 |
| HEAD 是否为 FIX02 `30a02ef25e614ea59a9baff8540b88e9ddf94064` | 否 |
| HEAD 是否为 FIX01 `15106f88…` | 否 |

正式 FINALIZE 报告：

- 路径：`v2/construction/FINAL_BATCH05_FIX02_FINALIZE_REPORT.md`
- SHA-256：`32eb61dd3086efd5908643ac3e2d6e6ecbd59949990e3dc3d3a94ff0d852b47f`（工作树文件与 HEAD blob 一致）

相对开工父提交的产品/测试变更（19 文件）：`v2/app/qml/App.qml`、`v2/app/qml/pages/AutomationPage.qml`、`v2/app/qml/pages/WorkflowCenterPage.qml`，以及 `test_gui_closure04.py`、`test_runner.py` 与 `test_scopes.json` 的 pin 同步、正式报告与 `v2/verification/FINAL_BATCH05_FIX02_FINALIZE/` 证据。approved_nodes.json SHA 仍为 `3e306f1ee43da05e596c4662dd1fef5c0404dcfd3cabd34602a95072ea9f8268`。

源码意图摘要（以正式 FINALIZE 报告为准，本轮只复验）：

- App.qml：关闭期统一 `shellAvailable` / `shellUiCurrentPage` / `shellUiModeLabel` / `shellUiSidebarModeNotice`；shell 不可读时暂缓关闭；获准关闭后停止装载页面。
- AutomationPage.qml：将原 847/856 一带的 `visible` 改为显式 `Boolean(...)`。
- WorkflowCenterPage.qml：版本差异三处 `visible` 改为显式 `Boolean(...)`；工作空间步骤编辑器去掉左右 anchors，改 `Layout.fillWidth`，稳定 `objectName: workflowWorkspaceFlowLayout`。

EE01（FINALIZE 离屏，非本轮原生 PASS）：gui_closure04 RED 17P/4F → mid 20P/1F → GREEN `20261130T091258268081Z` **21/21 PASS**；随后 VERIFY `20261130T091755301616Z` 为 VERIFIED 且 `execution_status=NOT_RUN`，不得写成多一次 PASS。

---

## 2. 残留缺陷原生复验

正式默认窗口物理矩形约 1143×860，GetDpiForWindow=120（125%）。未改系统显示设置。

### A. App.qml（关闭期 shell 空引用、关闭守卫、未保存保护、卸载）

- **正常启动与关闭**：多轮官方隔离启闭成功，见第 4 节。
- **关闭期 shell 空引用**：本轮从「个人技能」页 WM_CLOSE（skills-close，2026-11-30 17:57:33–17:57:45）子进程退出码 0，收获日志中 **没有** `Cannot read property 'currentPage/modeLabel/sidebarModeNotice' of null`，也没有其他 TypeError。上轮 NATIVE-VERIFY 在同一路径见到的关闭期 TypeError，本轮未再出现。证据：该会话 isolation `runtime-base-20261130T175734` 的 harvest `close_period_typeerrors=[]`、`stderr_errors=[]`。
- **关闭守卫 / 未保存保护**：在已批准 `--dev-knowledge-lab` 下，新建闪记草稿并以 ASCII 写入标题后出现「草稿尚未保存；不会自动写入私人资料库。」导航离开被拒绝，页面仍为「私人资料」，对话框为「继续编辑 / 放弃并离开」。点「继续编辑」后窗口与页面仍可用。随后 WM_CLOSE 同样被拒绝，按钮变为「继续编辑 / 放弃草稿并关闭」，窗口仍在、标题仍为「私人资料」。再次「继续编辑」后页面仍保持可用。编排器最终在隔离库中点「放弃草稿并关闭」正常结束，未执行真实保存。证据 PNG：`knowledge-micro/a-after-nav-ascii.png`、`a-after-wm-close.png`、`a-usable.png`。孤立 `--dev-isolated-db` 无知识实验时，产品提示「当前模式未接入私人闪记；不会读取或创建私人资料库」，空标题无法形成脏草稿，不能用来否定守卫。
- **获准关闭后卸载**：守卫拒绝时窗口保持；获准「放弃草稿并关闭」后窗口消失（`windows_after=[]`），无残留第二窗口。launcher-stderr 在已收获的关闭日志中无 TypeError。
- 结论：A 的关闭期 shell 空引用本轮未复现；未保存守卫在知识实验中保持有效，未见退化。不自行宣布整项最终 PASS。

### B. AutomationPage

- **服务未连接**：官方隔离无 automation lab（该标志不在本轮已批准 lab 名单，未扩权）。页面标题「自动化」，明确文案「自动化规则服务未接入。此页不保存规则、不申请权限、不启停或触发执行；当前规则仅作为可校验、可取消的页面草稿。」「没有读取规则服务，因此不能推断规则列表为空。」
- **已连接但无所选运行记录**：`automationLabEnabled` 依赖 `--dev-automation-lab`，不在已批准 lab 中，本轮 **未扩权启动**，该项保持「未在批准环境下完整连真实服务演练」。未连接时 `automationDeclineWorkspaceConfirmation` 与 `automationRunActivityDetails` 均不可见，未见虚假运行结果或成功回执。
- **undefined-to-bool**：本轮运行期与关闭期收获日志中 **没有** 原 `AutomationPage.qml:847/856` 或其它 undefined-to-bool 警告。
- 证据：`pages/b-automation-unconnected.png`（SHA-256 `3c7a35b6e117b47c050a340d65fb40508f37e862fb920efec88f87356b037b96`）。

### C. WorkflowCenterPage

- 通过全部工具目录 **UIA Invoke** `featureAction_workflow` 打开，标题「工作流」。未连接文案：「当前模式未接入隔离工作流配置；不会读取正式工作流数据 / 正式配置。」
- 编辑配置区可见：名称、说明、步骤下拉（「设备状态摘要」）、「添加步骤」、「预览并保存」、「取消草稿」、「使用 V1 校验」。证据：`followup/c-workflow-editor.png`（SHA-256 `7768be1b396e02414ecee062f266e8577bcc5ef0154bc96ed4d54dd74ccd8bfe`）。
- 特定对象 `workflowWorkspaceFlowLayout` / `workflowWorkspaceChoice` 在无 `--dev-workflow-lab` 的 UIA 树中未出现。该 lab 不在已批准名单，未扩权。「已连接服务的空预览」同样未在批准环境下连真实工作流服务演练。
- 本轮日志 **没有** 原 `WorkflowCenterPage.qml:889/898/904` undefined-to-bool，也没有 anchors 与 Layout 冲突警告。

### D. 继承待补交互

**D-UAT02-03**

- **真实鼠标激活「恢复默认」**：在设置「外观与操作」中将 `restoreSettingsButton` 滚入窗口中部（rect top=518，窗口底约 860），真实鼠标单击 (982, 538)。出现「保留当前设置」与「确认恢复默认」（未点确认）。随后点击「保留当前设置」取消。证据：`pages/d03-before-mouse.png`、`d03-after-mouse-1.png`、`d03-after-cancel.png`。
- **禁用控件不得激活**：用 UIA Invoke 打开被 900×650 分类栏裁切的「协调与提醒」（单击会被夹在窗口底边，无法切类）。`settingsPauseSuggestions`（暂停建议更新）与 `settingsDoNotDisturb`（免打扰）均为 `enabled=false`。真实鼠标与 UIA Invoke 后名称与启用状态不变。证据：`knowledge-micro/d03-disabled-settingsPauseSuggestions.png`（SHA-256 `c51cdd6a8b236d103ca3c26569426c80de05f2dae1cb9109db529834f7fac1d9`）。

**D-UAT02-12**

- 窗口 lab 第二次刷新后 AutomationId 稳定：`runtimeWorkspace_0/1`、`syntheticWindow_0..3`。
- 跳过 `syntheticWindow_0`（「Editor.exe · 合成窗口 · 只读不可操作」），选中 `syntheticWindow_1`（「最小化 · 合成研究工作空间 A · 可预览」）。「生成切换预览」启用。预览对话框出现：摘要「Editor.exe · 合成窗口 · 研究文档」，文案「纯内存预览已生成；取消不会创建任务或写入审计。」按钮「取消 / 确认模拟切换」。点击 **取消**，对话框消失，列表仍在，任务历史仍为「尚无窗口切换任务记录。」**未点击确认，未执行真实窗口切换。**
- 证据：`window/d12-preview.png` SHA-256 `7a63dbfa33f65a9f08899d8e94d74e623c25fbfc3a623a6964090d3e1f65059e`；`window/d12-after-cancel.png` SHA-256 `776790ae1dd1ac040d816c0331528a4ac75816acfd66d827d69e91047ffcc418`（两者不同）。

**D-UAT02-02（必须继续跟踪）**

- 本轮有限次官方启闭 **未复现** 0xC0000005。**未复现不等于已修复，本项仍标跟踪 / OPEN**，不标已修复，未扩调试工具。见第 4 节。

若仍出现的产品运行问题：本轮收获日志中无新的 TypeError / undefined-to-bool / anchors-Layout 警告。未改源码。

---

## 3. N-01 / N-05 / N-06（交实际 PNG 与测量，不自行 PASS）

### N-01 勾选状态实拍（ZDCheckBox + ZDIcon 矢量勾）

在已批准 `--dev-knowledge-lab` 的「本地资料索引」页，勾选「包含子目录」（对象名 `knowledgeIndexRecursiveScope`）。源码实现为共享 `ZDCheckBox.qml` 内 `ZDIcon { name: "check" }`。浅色与深色（星夜视觉）均有窗口实拍与勾号单裁。

| 文件 | SHA-256 | 像素 |
|---|---|---|
| `knowledge/n01-checkbox-checked-light.png` | `37ca9b11800742ceb286c67fbbe76e8538ce6c24240b369ec229a247602eadd1` | 全窗口 |
| `knowledge/n01-checkbox-checked-light-crop.png` | `e8c00bfee87912a31472f9d12641d29a5a10e42400c210151e646343637a8ed5` | 157×52 |
| `knowledge/n01-checkbox-checked-light-glyph.png` | `4c9fc6792bc185f58da6ae0de3f4ccefd1f9448a4cc6da0ec161345f250e8d8f` | 29×29 |
| `knowledge/n01-checkbox-checked-dark.png` | `ce4650a295138ed55749af6c3b0cce6a03b577cf0c8329f39b36e6cc5e217109` | 全窗口 |
| `knowledge/n01-checkbox-checked-dark-crop.png` | `9c72296a6c4e74a6acbbb3e42f5e97ff9ea2b3fd999f4e2dfdd53db75948e982` | 157×52 |
| `knowledge/n01-checkbox-checked-dark-glyph.png` | `535b1bb7dc6e66e5dffe2ef62c4b51b7cfaf91c500adc633bce0ae07a8926b8b` | 29×29 |

局限：孤立 db 无知识 lab 时索引页明确「当前模式不会登记目录或读取文件」，勾选框不出现；深色界面下系统标题栏仍为浅色（与 N-04 局限一致）。不自行 PASS。

### N-05 目标列表、宽屏与四次元口袋

正式默认窗口仍是 `--dev-window-size 900x650`。宽屏取证仅临时加大启动参数为 `1366x768`，系统显示仍为逻辑 1536×864 / 物理约 1920×1080、DPI 120，未改系统设置。

宽屏实际窗口：GetWindowRect 物理 **1726×1007**（含边框；若按物理折算逻辑约 1380.8×805.6），必须与 900×650（物理约 1143×860）分开归档。

- **900×650 窗口 lab**：工作空间列表可见（合成只读样例、合成研究工作空间、合成研究工作空间 A/B）。只读样例「没有已登记目标」。选择有数据的空间后，UIA 见到 `coreTargetName_application_1=Editor`、`coreTargetIdentity_application_1=application · 编号 1`、`coreTargetState_application_1=可用`，但目标行当时在 y≈1387，位于 860 高度窗口下方，900×650 截图未露出目标行。
- **1366×768 + 窗口 lab**：同一目标行滚入视口。截图可见「合成研究工作空间 A」，「已登记目标（只读）」为 Editor / application · 编号 1 / 可用。证据：`window-wide/n05-workspace-targets-wide.png` SHA-256 `a0be0a2c1f9313ed7d3781496e4f0b96043c1aaf0809d2fd07f1d2fb03335a5f`。只读模式下未见单独的「序号」对象或「操作」升降/删除按钮（`userApplicationLabEnabled` 为假；用户应用 lab 不在本轮批准范围）。
- **四次元口袋（1366×768，孤立 db）**：口袋十字排列可见——上「工作空间」、左「资料与技能」、右「自动化与工作流」、下「设备与协同」，中心标志。各口袋 UIA 约 182×70。证据：`wide/n05-home-pockets-wide.png` SHA-256 `f1df670f6139382ad1d27e200856c8223e33210a7be1fa791fb74c5f316c1661`（与该会话 `00-wide-start` 相同，因启动已在工作台）。

不自行 PASS。

### N-06 统一口径测量

- DPI：GetDpiForWindow=**120**（scale 1.25）。测量进程已 `SetProcessDpiAwareness(2)`。
- 官方窗口参数 900×650；物理 GetWindowRect **1143×860**。
- UIA BoundingRectangle 与 PrintWindow 裁剪高度一致：按钮外框约 40 px、导航约 50 px，故本轮将 UIA 记为 **物理像素**。逻辑 = 物理 × 96 / 120。
- QML implicitHeight **无法经 UIA 运行时读取**，表中为 Theme token：`controlHeight` 标准 40 / 紧凑 32；`navHeight` 标准 40 / 紧凑 34。分类钮源码 `Layout.preferredHeight` 标准 38 / 紧凑 34。
- 控件外框：UIA 矩形；内容区域未另探子文本框（除导航标签可见）。TopBar 搜索在设置页未暴露为 `commandSearchInput`。

**标准密度**（截图 `pages/n06-standard.png` SHA-256 `487a4ce7cc1b7eeea681b4218cf51e78c1b1b78becb307f10b026c4db28868a9`；界面写明「当前值：标准」）：

| 控件 | UIA 宽×高（物理） | 逻辑高（uia×96/dpi） | 若把 UIA 当逻辑则物理高 | PNG 裁高（含 pad 2） | Token implicitHeight |
|---|---|---|---|---|---|
| restoreSettingsButton「恢复默认…」 | 192×40 | 32.0 | 50.0 | 44 | 40 |
| themeLightButton「浅色」 | 108×40 | 32.0 | 50.0 | 44 | 40 |
| themeDarkButton「深色」 | 107×40 | 32.0 | 50.0 | 44 | 40 |
| densityStandardButton「标准」 | 108×40 | 32.0 | 50.0 | 44 | 40 |
| densityCompactButton「紧凑」 | 108×40 | 32.0 | 50.0 | 44 | 40 |
| nav_home「工作台」 | 197×50 | 40.0 | 62.5 | 54 | 40 |
| nav_settings「设置与状态」 | 197×50 | 40.0 | 62.5 | 54 | 40 |
| settingsCategorySearch | 185×50 | 40.0 | 62.5 | 54 | 40 |
| settingsAppearanceCategory | 185×47 | 37.6 | 58.75 | 51 | 38（preferredHeight） |

口径张力（交总控）：导航 50 物理 ≈ 40 逻辑，与 `navHeight` token 40 一致；标准按钮 40 物理 ≈ 32 逻辑，与 `controlHeight` token 40 **不一致**（更接近紧凑 token 32）。上轮 NATIVE-VERIFY 在同一 DPI 下曾记标准按钮 UIA 高 40、紧凑 35、导航标准 50 / 紧凑 42、恢复默认紧凑仍 40。

**紧凑密度**：本轮点击「紧凑」后，用于对照的截图 `pages/n06-compact.png` 已滚离主题/密度区，且页面状态仍写「本次窗口：浅色 / 标准」。不能把该组 UIA 数字当作已生效的紧凑重测。上轮紧凑 35/42 不得直接改写为本轮新测。不自行 PASS。

### 继承视觉项

- **N-02**：保持总控 PASS。
- **N-03、N-07**：继承 FINAL-CHECK 正式实机证据（报告 SHA-256 `f6a4458ae3da6ed6a2fbe90555bdc3ad3534aa810dfd0f400d7df4d7632d60ad`），不是仅有设计样板。
- **N-04**：本令未要求重开。继承上轮星夜自绘弹窗标题栏截图 `n04-restore-dark-starry-titlebar.png` SHA-256 `0fd3acbad006832808708781b91b6391bf992bf20bd68841886a7d722b01cf89`（自绘标题约 `#1C232D`，面板约 `#192A3A`）。局限：自绘标题为深色，**系统标题栏仍为浅色**。本轮深色 N-01 实拍同样可见浅色系统标题栏。

---

## 4. 启闭轮次、退出码、TEMP、0xC0000005

| 会话（Asia/Shanghai） | 启动 | 子进程 | 退出 | AV | TEMP 释放 | 窗口残留 |
|---|---|---|---|---|---|---|
| close-cycle 17:56:50 | 孤立 db 900×650 | pid 21536 | 0 / 0x0 | 否 | 是 | 无 |
| close-cycle 17:57:16 | 孤立 db 900×650 | pid 4556 | 0 / 0x0 | 否 | 是 | 无 |
| skills-close 17:57:33（个人技能关闭） | 孤立 db 900×650 | pid 10040 | 0 / 0x0 | 否 | 是 | 无 |
| pages 17:58:20 | 中途误对未脏页面 WM_CLOSE，编排器见到 hwnd 已消失，本轮退出码未二次收获 | — | 未记正式码 | 未见 AV | — | 无 |
| probe 18:01:37 | 孤立 db | pid 628 | 0 / 0x0 | 否 | 是 | 无 |
| pages2 18:03:23 | 孤立 db 900×650 | pid 21288 | 0 / 0x0 | 否 | 是 | 无 |
| window 18:06:22 | 窗口 lab | pid 16292 | 0 / 0x0 | 否 | 是 | 无 |
| window 18:08:38（可预览路径） | 窗口 lab | pid 17412 | 0 / 0x0 | 否 | 是 | 无 |
| file 18:10:05 | 文件 lab | pid 372 | 0 / 0x0 | 否 | 是 | 无 |
| wide 18:12:30 | 孤立 db 1366×768 | pid 18404 | 0 / 0x0 | 否 | 是 | 无 |
| window-wide 18:13:13 | 窗口 lab 1366×768 | pid 13208 | 0 / 0x0 | 否 | 是 | 无 |
| followup 18:15:13 | 孤立 db | pid 16928 | 0 / 0x0 | 否 | 是 | 无 |
| followup2 18:19:18 | 孤立 db | pid 5380 | 0 / 0x0 | 否 | 是 | 无 |
| knowledge-followup 18:21:45 | 知识 lab | pid 19104 | 0 / 0x0 | 否 | 是 | 无 |
| knowledge-micro 18:24:30 | 知识 lab，未保存守卫 | pid 17416 | 首次 WM_CLOSE wait=258（窗口仍在，符合守卫）；随后点「放弃草稿并关闭」，`windows_after=[]`。正式二次退出码未在 CLOSE.json 写下（收获时进程尚未退出）。TEMP 在守卫仍打开时尚未释放（隔离合成源与 sqlite 仍在，**未删除历史隔离目录**）。 | 否 | 收获时为否 | 最终无 |

**0xC0000005：本轮未复现，D-UAT02-02 仍跟踪 / OPEN，不得标已修复。**

无知识守卫的会话 TEMP 均已释放。知识微会话的残留是守卫期收获快照，不清理。

---

## 5. 八个受影响 approved 范围

不以 VERIFIED 代替 PASS，本轮未重跑完整 29 范围。

| 范围 | 本轮之后的实际执行状态 | 仍缺的证据 |
|---|---|---|
| gui_closure04 | FINALIZE 之后有真实执行 GREEN `20261130T091258268081Z` **PASS 21/21**。随后 VERIFY `20261130T091755301616Z` 为 VERIFIED / **NOT_RUN**，不是又一次 PASS。 | 无新的执行缺口；VERIFY 不得写成 PASS |
| function_closure02 | 上轮记录 PASS 17/17，但是 **FINALIZE 之前** 的执行。本范围含工作流关闭/草稿路径，而 FINALIZE 改了 App.qml 与 WorkflowCenterPage.qml。 | FINALIZE 之后缺一次真实执行；不得把旧 PASS 或 pin VERIFY 当作本轮后 PASS |
| product_realuse06 | 上轮 PASS 8 + 1 既有 symlink SKIP，为 FINALIZE 之前执行 | 若范围覆盖上述 QML，存在执行证据缺口 |
| product_realuse10 | 上轮 PASS 13/13，为 FINALIZE 之前执行 | 同上，可能缺口 |
| gui_closure02 | 维持 FIX02 期 GREEN 记录，未在 FINALIZE 后重跑 | 源码已变，缺 FINALIZE 后真实执行 |
| gui_closure03 | 同上 | 同上 |
| product_realuse09 | 同上 | 同上 |
| final_batch01 | **仍为 BLOCKED**（KNOWLEDGE-CORE02-FIX01 安全插件），保留至发布门禁 | 不得以本轮复验解除 |

---

## 6. 本轮复验报告归档

产品锚点仍为第 1 节 FINALIZE Commit `89f7ab4bd10a17157bb8c6d763dfe83121967b17` / Tree `970ff0fb358092a8b6ba60e6fe623d7a267e4bfc` / Parent `82c8d8ef5f968842b401110cb316c5815d1c0482`，不得与本轮报告归档提交混淆。本轮未改产品源码。

为避免把文件自身 SHA-256 写入正文造成循环，**报告 SHA-256 以同目录 `SHA256SUMS.txt` 首行及向总控汇报为准**（回执提交后重算）。

- 报告文件：`FINAL_BATCH05_FIX02_FINALIZE_NATIVE_REPORT.md`
  - 工作树：`v2/construction/FINAL_BATCH05_FIX02_FINALIZE_NATIVE_REPORT.md`
  - 工作树证据副本：`v2/verification/FINAL_BATCH05_FIX02_FINALIZE_NATIVE/`
- 归档内容提交（含未回填占位的初版报告与全部图片/测量/日志）：
  - Commit：`3f2b898594bb08ad4102b935b83be6fd342ec7a2`
  - Tree：`65b5758e2e3c63ddd6e0fc3286fb4c7552c83093`
  - Parent：`89f7ab4bd10a17157bb8c6d763dfe83121967b17`（即 FINALIZE 产品提交，证明本轮只追加文档/证据）
  - 说明：`docs: archive final-batch05 FIX02 FINALIZE native retest`
- 回执提交：在上述内容提交之后，仅更新本第 6 节与 `SHA256SUMS.txt`；其 Commit / Tree / Parent 见该提交本身及向总控汇报，不在此预先填写未产生的哈希。
- 完整交付 zip：`/workspace/FINAL_BATCH05_FIX02_FINALIZE_NATIVE.zip`（含正式报告 + 全部图片/日志/测量，**不含脚本**）。仓库 `.gitignore` 忽略 `*.zip`，故 zip 只放在盒、agent-tools 与 handoff，不入库。此哈希不得与已归档官方 pack zip（上轮 NATIVE-VERIFY pack SHA-256 `ed99214e4d4cf561312a8890a96e3ef70c77be1fc7e0fd0055893bcbd4afacaa`）混用。
- 副本目录：
  - 盒 `/workspace/final-batch05-fix02-finalize-native/`（含 `pack/` 解包）
  - `C:\Users\16084\agent-tools\batch05-fix02-finalize-native\`（含 `pack/` 与 zip）
  - `D:\codex\handoff\final-batch05-fix02-finalize-native\`
- 工作树在归档提交后仅保留既有未跟踪 `v2/tools/evidence/ee01-*.json`（不删除、不提交）。分支 `v2-final-batch05` 仅本地、未推送。

---

## 7. 剩余责任清单

- **FIX02 / Batch04 / Batch05 均未关闭**；累计 GUI 矩阵仍按 73/76 理解；等待总控裁决。不启动 Batch06，不推送、不合并、不发布。
- **D-UAT02-02** 偶发 0xC0000005 继续跟踪（本轮未复现 ≠ 已修复）。
- **final_batch01** 安全插件 BLOCKED，保留至发布门禁。
- **FILE-CORE03** 保持 LOCKED。
- **V03B** 保持 UNRESOLVED。
- **五个 static_only** 保持锁定。
- **N-01 / N-05 / N-06** 已交实拍与测量，不自行 PASS，请总控视觉裁决。N-05：900×650 目标行曾在折页下；宽屏 1366×768 露出目标，但只读模式无独立「序号/操作」列。N-06：紧凑模式本轮未取得「当前值：紧凑」的合格对照截图。
- **B/C 已连接空状态**：需 `--dev-automation-lab` / `--dev-workflow-lab`，不在本轮已批准 lab 名单，未扩权，保持未完整连真实服务演练。
- function_closure02、product_realuse06/10、gui_closure02/03、product_realuse09：FINALIZE 后缺真实执行证据；不得用 VERIFY/NOT_RUN 充 PASS。
- 不修改 V1，不增加功能，不施工快捷键管理中心。历史隔离目录未删除。

---

## 附录：本轮使用的已批准 lab

一次一个，且始终 `--dev-isolated-db`：无 lab；`--dev-window-lab`（D-12 / N-05）；`--dev-file-lab`（检索页观察，勾选框仅在 persistent 模式出现，未扩 persistent）；`--dev-knowledge-lab`（N-01、A 守卫、D-03 禁用）。未使用 automation/workflow/user-app/persistent 组合，未解除 static_only / FILE-CORE03，未改系统 ACL / WSL / `E:\Projects\zhangdeng`。
