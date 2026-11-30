# FINAL-BATCH05-FIX02-CLOSURE 报告

时间：Asia/Shanghai（UTC+8）。本轮只做有限补验、证据归档及体验评审准备。不修改产品源码，不重复全量 GUI 验收，不增加功能，不推送、不合并、不发布、不启动 Batch06。不关闭 FIX02 或 Batch04。不自行把 N-05 / N-06 标 PASS。N-01 已由总控正式 PASS，累计 GUI 矩阵 74/76；N-05、N-06 保持 PARTIAL。

上轮完整交付 zip `FINAL_BATCH05_FIX02_FINALIZE_NATIVE.zip` SHA-256 `4ad5ed8c6eb9f7e0ed0ca666f0188d9181adc33c04d5d70780cd9f39643d837e`：**总控已独立核验其中 172 项文件哈希及大小，全部一致。本轮不再重验该 zip**，仅在此回执记一笔。本轮新 zip 不得与该哈希混用。

---

## 1. 开工身份（已核验）

现场 `E:\Git\cmd\git.exe`，工作树 `D:\codex\zhangdeng-final-batch03`，分支 `v2-final-batch05`（仅本地、无上游、未推送）。

| 项 | 值 |
|---|---|
| 最新回执 HEAD | `4d345186b3aa144c6836e092ac3933a6b6d1dc8b` |
| Tree | `c73404fe921aa54abbfc6a41c3c0b97a2bdaa28a` |
| Parent | `3f2b898594bb08ad4102b935b83be6fd342ec7a2` |
| 说明 | `docs: fill FINALIZE native retest archive receipt` |
| 原生复验内容归档 | `3f2b898594bb08ad4102b935b83be6fd342ec7a2`（与令文一致） |
| 产品源码锚点 | `89f7ab4bd10a17157bb8c6d763dfe83121967b17` |
| 产品 Tree | `970ff0fb358092a8b6ba60e6fe623d7a267e4bfc` |
| `HEAD:v2/app` | `182405629efa18f15f9c39ee26eddeff9392fd73` |
| `89f7ab4:v2/app` | `182405629efa18f15f9c39ee26eddeff9392fd73`（相同） |
| 最后改动 `v2/app` 的提交 | 正是 `89f7ab4…`，`fix: close final batch05 GUI residuals` |
| 工作树 `v2/app` | 干净 |
| 未跟踪 | 仅既有 `v2/tools/evidence/ee01-*.json`（不删除、不提交） |

回执 HEAD 与上轮记录完全一致。不得把文档回执 `4d34518…` 当成产品锚点。HEAD 不是开工父提交 `82c8d8ef…`，不是更早 FIX02 `30a02ef…`，也不是 FIX01 `15106f88…`。

---

## 2. 两个缺证场景：权限申请与现状（待批准，未演练）

建议仅申请独立隔离的 `--dev-automation-lab` 与 `--dev-workflow-lab`。**本令令不是实验授权，本轮未启动这两个 lab。** 完整简明申请见同目录 `LAB_PERMISSION_REQUEST.md`，要点如下，请总控/产品负责人批准后再执行。

- 范围：每个 lab 只能配 `--dev-isolated-db --dev-window-size 900x650`，一次一个官方隔离窗口；只打开/查看/取消。
- 禁止：不实际触发规则，不执行工作流，不批准真实任务；不加 manual-run / schedule / workflow-link / persistent / user-app / personal-skill。
- 现有已批准 lab（device/file/window/app/knowledge/skill）不足以进入「已连接」态：源码中自动化/工作流服务接入分别绑定上述两个未批准标志。无这两项时页面明确「规则服务未接入」「当前模式未接入隔离工作流配置」。
- 现状：**待批准**。本轮其他 4/5/6 项已先完成，不等实验批准。

---

## 3. CLOSE.json、nv_runner、退出码追溯，以及知识草稿守卫补证

### 3.1 父子进程「句柄相同」

上轮 CLOSE.json 中 `child.handle` 与 `launcher.handle` 数字经常相同（例如 close-cycle 均为 432，skills-close 均为 784），但 `child.pid` 与 `launcher.pid` 始终不同。

取证代码在 `uat_runner.wait_pid`：对**该 PID** 调用 `OpenProcess`，`WaitForSingleObject`，若 `WAIT_OBJECT_0` 再 `GetExitCodeProcess`，然后 **`CloseHandle`**，并把已经关闭的 HANDLE 整数值写入 JSON。接着再对另一个 PID 走同一函数，句柄槽常被复用，于是归档数字撞车。这是取证进程句柄表复用，不是两个记录指向同一进程。

本轮改为**先同时打开**两个 PID 的句柄再等待。结果：

| 会话（Asia/Shanghai） | 同时打开时 child handle | launcher handle | 是否相同 | 退出码归属 |
|---|---|---|---|---|
| N-06 第一次 18:47:24（pid 11956 / 7416） | 1396 | 1400 | 否 | 子进程 0，启动器 0，均为 `WAIT_OBJECT_0` + `GetExitCodeProcess` |
| N-06 第二次 18:48:50 之后（pid 24732 / 27504） | 1256 | 832 | 否 | 子进程 0，启动器 0 |
| 知识守卫首次 WM_CLOSE 18:50 段（pid 20032 / 22948） | 1396 | 1392 | 否 | 当时均为 `WAIT_TIMEOUT`(258)，无退出码（窗口因守卫仍在） |
| 知识守卫最终等待 18:51:09 | 1428 | 0（已无法 OpenProcess，last_error=87，`already_gone`） | 否 | **子进程（Qt 窗口所属 python）退出码 0 / 0x0**；启动器在最终采样时已消失，**没有**再取得启动器退出码，不补造 |

结论：上轮「句柄数字相同」不能否定退出码来自对应 PID。退出码只在 `wait==WAIT_OBJECT_0` 时，对当时为该 PID 打开的句柄调用 `GetExitCodeProcess` 才有效。HANDLE 数字不是可追溯的进程身份，追溯应看 PID + wait 名 + exit_code。本轮同时打开时句柄确实不同，印证复用说。

### 3.2 `No module named 'nv_runner'`

出现在上轮几乎所有 CLOSE.json 的 `pre_guard.error`。原因是编排脚本 `run_session.py` 写了 `import nv_runner`，而 `nv_runner.py` 只在 `batch05-fix02-native-verify\scripts\`，不在本轮 finalize-native 脚本目录，也未加入 `sys.path`。这是**取证工具导入遗漏**，不是产品模块缺失，不影响 WM_CLOSE 与 `wait_pid` 收获。`handle_close_guards` 因此没跑，未保存守卫改由会话脚本点「放弃草稿并关闭」。本轮脚本不再依赖该导入。不修改产品源码。

### 3.3 上轮知识微会话（不重建、不伪造）

`knowledge-micro-20261130T182430-CLOSE.json` 在 18:25:07 对首次 WM_CLOSE 收获：pid 17416 / 3796，wait=258，无 `exit_code`，`temp_released=false`，随后有 `second_action` 点击「放弃草稿并关闭」，但**没有第二次 `wait_pid`**。不得事后编造该次退出码。

本轮只检查遗留隔离目录（未删除）：`C:\Users\16084\agent-tools\batch05-fix02-finalize-native\runtime-knowledge-20261130T182430`。`temp` 目录仍在，**文件已空**；`temp` 目录 mtime 为 **2026-11-30 18:25:44**（收获后约 37 秒）。这只能说明 TEMP 后来已释放，不能当作当时 CLOSE.json 的退出码。`RUNNING.json` 仍留在目录中，不清理历史隔离。

### 3.4 本轮可重现的知识守卫补证（已批准 `--dev-knowledge-lab`）

官方入口：`D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe -u -B v2\app\main.py --dev-isolated-db --dev-window-size 900x650 --dev-knowledge-lab`。隔离：`C:\Users\16084\agent-tools\batch05-fix02-closure\runtime-knowledge-20261130T185017`。启动器 pid 22948，子进程 pid 20032，标题「掌灯」，类 `Qt683QWindowIcon`。

- 新建闪记并以 ASCII 写入标题后出现「草稿尚未保存；不会自动写入私人资料库。」
- 首次 WM_CLOSE：两边 `WAIT_TIMEOUT`，窗口仍在，TEMP 未释放；对话框「继续编辑 / 放弃草稿并关闭」。证据：`knowledge-guard/guard-after-first-wm-close.png` SHA-256 `ef8155f70ea6b5246015bc17712eace2322153cd8f2a5a1e89404a87c937c464`。
- 点「继续编辑」后窗口保持，再 WM_CLOSE，点「放弃草稿并关闭」（隔离丢弃，未真实保存）。
- **最终等待**：子进程 20032 `WAIT_OBJECT_0`，**退出码 0 / 0x0**，无 0xC0000005；`windows_after=[]`；TEMP `temp_files=[]`，**`temp_released=true`**（18:51:09）。启动器 22948 在最终采样时已消失，未取得其退出码，如实记录。
- 会话：`evidence/knowledge-guard/session-knowledge-guard.json`。

D-UAT02-02：本轮 N-06 两次与知识守卫最终子进程退出均为 0，**未复现** 0xC0000005，仍标跟踪 / OPEN，不得标已修复。

---

## 4. N-05 体验评审准备（保持 PARTIAL）

详见 `N05_EXPERIENCE_REVIEW_BRIEF.md`。本轮未重拍、未改系统显示。继承上轮宽屏实拍：

- 四次元口袋：`n05-home-pockets-wide.png` SHA-256 `f1df670f6139382ad1d27e200856c8223e33210a7be1fa791fb74c5f316c1661`
- 工作空间目标：`n05-workspace-targets-wide.png` SHA-256 `a0be0a2c1f9313ed7d3781496e4f0b96043c1aaf0809d2fd07f1d2fb03335a5f`

待评局限：900×650 目标行在折页下；只读模式无独立序号/操作列；宽屏是临时 `1366x768` 启动参数（物理 1726×1007），须与默认 900×650（物理约 1143×860）区分。不自行 PASS。

N-01 已正式 PASS，N-02/03/04/07 不重开。N-04 局限（自绘标题深色、系统标题栏仍浅色）继续继承。

---

## 5. N-06 密度核实与测量（不自行 PASS，保持由总控裁决；本轮已见到密度真正切换）

未改系统显示 / DPI / 分辨率。DPI `GetDpiForWindow=120`。官方窗口 `--dev-window-size 900x650`，物理 `1143×860`。口径：UIA BoundingRectangle 与 PrintWindow 一致，记为物理像素；逻辑 = 物理 × 96 / 120。QML `implicitHeight` 无法经 UIA 读取，对照 Theme token：`controlHeight` 标准 40 / 紧凑 32；`navHeight` 标准 40 / 紧凑 34；分类钮 `Layout.preferredHeight` 标准 38 / 紧凑 34。「恢复默认…」源码 `Layout.preferredHeight: 32`（**不随密度变**）。

上轮脚本只认 `settingsDensityRow` 的 UIA 名称，而该 objectName 在 UIA 树中匹配不到（本轮 `found=false`），「当前值 / 本次窗口」写在子 Label 上。这是上轮误判「仍为标准」的重要原因之一，不代表产品未切换。本轮改以可见文案为准。

**标准（已确认「当前值：标准」「本次窗口：浅色 / 标准」）**

截图 `n06/n06-standard.png`（第二次合格会话，2026-11-30 18:48:50 起）SHA-256 `af99c95975581b7f51d8ede8872074786078e08c3c9bb08ccdba0e727d65b64f`。

| 控件 | UIA 宽×高（物理） | 逻辑高 | Token / 源码 |
|---|---|---|---|
| restoreSettingsButton「恢复默认…」 | 192×40 | 32.0 | 固定 preferredHeight 32 |
| themeLight / themeDark | 108×40 / 107×40 | 32.0 | controlHeight 40；钮 preferredHeight 32 |
| densityStandard / densityCompact | 108×40 / 108×40 | 32.0 | 同上 |
| nav_home / nav_settings | 197×50 / 197×50 | 40.0 | navHeight 40 |
| settingsCategorySearch | 185×50 | 40.0 | — |
| settingsAppearanceCategory | 185×47 | 37.6 | preferredHeight 38 |

**真实鼠标点击「紧凑」后密度已应用**（不得用仍显示标准的图当紧凑证据；本轮紧凑图可见「当前值：紧凑」「本次窗口：浅色 / 紧凑」，「紧凑」钮为选中态，分类栏露出更多项）。截图 `n06/n06-compact.png` SHA-256 `2a5b9f23de455705b79b0ae2296aeb73fd4a114bb16919e5aa2022127363664e`。

| 控件 | UIA 宽×高（物理） | 逻辑高 | Token / 源码 |
|---|---|---|---|
| restoreSettingsButton「恢复默认…」 | 222×40 | 32.0 | 高度仍 40 物理 / 32 逻辑（源码固定 32） |
| themeLight / themeDark | 118×35 / 117×35 | 28.0 | 钮 preferredHeight 28；token controlHeight 32 |
| densityStandard / densityCompact | 120×35 / 120×35 | 28.0 | 同上 |
| nav_home / nav_settings | 207×42 / 207×42 | 33.6 | navHeight 34 |
| settingsCategorySearch | 167×40 | 32.0 | — |
| settingsAppearanceCategory | 167×42 | 33.6 | preferredHeight 34 |

补充：第一次会话（18:46:56）真实鼠标点击后 UIA 文案已是「当前值：紧凑 / 本次窗口：浅色 / 紧凑」，截图原文件名 `n06-compact-unconfirmed.png` SHA-256 `f4a673d7d46fba1be2f9baa6ac216f37c96dd961cbf416120b05f6737926e162`（脚本当时误判，图面已确认；第二次另交正式 `n06-compact.png` 与完整测量表）。第一次会话关闭收获同时打开句柄 1396≠1400，子进程与启动器退出码均为 0。

口径张力（交总控，不自行 PASS）：标准按钮 40 物理 = 32 逻辑，与 token 40 不一致、更接近紧凑 token；紧凑按钮 35 物理 = 28 逻辑，与 token 32 不完全一致、与钮 `preferredHeight` 28 一致。导航标准 50/40 对齐 token 40；紧凑 42/33.6 对齐 token 34。恢复默认在两种密度下高度均为 40 物理。本轮测量与上轮 NATIVE-VERIFY 紧凑 35/42 相符。测量 JSON：`evidence/n06/session-n06-pass2.json`。两次 N-06 子进程退出码 0，TEMP 已释放，无窗口残留。

---

## 6. 最终回归与发布门禁账本

见同目录 `RELEASE_GATE_LEDGER.md`。不得用旧 PASS 或 VERIFIED 替代新源码执行证据，不得绕过安全插件，本轮不跑完整 29 范围。

- **gui_closure04**：FINALIZE 之后已有真实执行 GREEN `20261130T091258268081Z` PASS 21/21；VERIFY `20261130T091755301616Z` 为 NOT_RUN，不是 PASS。
- **function_closure02、product_realuse06/10、gui_closure02/03、product_realuse09**：最近真实执行均在 FINALIZE `89f7ab4…` **之前**，源码已变，**缺 FINALIZE 后真实执行**，留待统一发布前回归。
- **final_batch01**：**仍 BLOCKED**（KNOWLEDGE-CORE02-FIX01 安全插件），保留至发布门禁，不得绕过。

---

## 7. 剩余责任清单

- FIX02、Batch04 **尚未正式关闭**；累计 GUI 矩阵 74/76；N-05、N-06 保持 PARTIAL，等待总控视觉/体验裁决与关闭裁决。不启动 Batch06。
- Automation / Workflow「已连接」原生空态：**待批准** lab，本轮未演练。
- D-UAT02-02 偶发 0xC0000005 继续跟踪（本轮未复现 ≠ 已修复）。
- final_batch01 安全插件 BLOCKED，保留至发布门禁，不得绕过。
- FILE-CORE03 保持 LOCKED；V03B 保持 UNRESOLVED；五个 static_only 保持锁定。
- function_closure02、product_realuse06/10、gui_closure02/03、product_realuse09 留待统一发布前回归。
- 上轮知识微会话的历史退出码仍缺失（不补造）；本轮已用新的守卫会话补齐可取得的子进程退出码 0 与 TEMP 释放。启动器在最终采样时已消失，其最终退出码仍缺，不补造。
- 不修改 V1，不增加功能，不施工快捷键管理中心。历史隔离目录未删除。

---

## 8. 本轮报告归档

产品锚点仍为第 1 节 `89f7ab4bd10a17157bb8c6d763dfe83121967b17`，不得与本轮文档归档提交混淆。本轮未改产品源码。`v2/app` 树仍为 `182405629efa18f15f9c39ee26eddeff9392fd73`。为避免把文件自身 SHA-256 写入正文造成循环，**报告 SHA-256 以同目录 `SHA256SUMS.txt` 首行及向总控汇报为准**（回执提交后重算）。

- 报告文件：`FINAL_BATCH05_FIX02_CLOSURE_REPORT.md`
  - 工作树：`v2/construction/FINAL_BATCH05_FIX02_CLOSURE_REPORT.md`
  - 证据与账本：`v2/verification/FINAL_BATCH05_FIX02_CLOSURE/`
- 归档内容提交（含未回填占位的初版报告与证据）：
  - Commit：`0b59fcc03e69e27e7716bacd83fd305e16576a62`
  - Tree：`23971116935ab7b4b9f4893edbc78de33625bd33`
  - Parent：`4d345186b3aa144c6836e092ac3933a6b6d1dc8b`（上轮 FINALIZE-NATIVE 回执）
  - 说明：`docs: archive final-batch05 FIX02 CLOSURE report and evidence`
- 回执提交：在上述内容提交之后，仅更新本第 8 节与 `SHA256SUMS.txt`；其 Commit / Tree / Parent 见该提交本身及向总控汇报。
- 完整交付 zip：`/workspace/FINAL_BATCH05_FIX02_CLOSURE.zip`（含正式报告 + 证据/账本/测量，**不含脚本**）。仓库 `.gitignore` 忽略 `*.zip`，故 zip 只放盒、agent-tools 与 handoff，不入库。不得与上轮 FINALIZE zip `4ad5ed8c6eb9f7e0ed0ca666f0188d9181adc33c04d5d70780cd9f39643d837e` 混用哈希。
- 副本：盒 `/workspace/final-batch05-fix02-closure/`（含 `pack/` 解包）；`C:\Users\16084\agent-tools\batch05-fix02-closure\`（含 `pack/` 与 zip）；`D:\codex\handoff\final-batch05-fix02-closure\`。
- 工作树在归档后仅保留既有未跟踪 `v2/tools/evidence/ee01-*.json`（不删除、不提交）。分支 `v2-final-batch05` 仅本地、未推送。
