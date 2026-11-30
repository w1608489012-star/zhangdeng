# FINAL-BATCH05-FIX02-LABS-NATIVE 报告

时间：Asia/Shanghai（UTC+8）。本轮是用户（总控/产品负责人）通过 widget「批准这两个独立隔离实验，按申请范围执行」（t1026s4799）给出的**有限授权**：按 `LAB_PERMISSION_REQUEST.md` 的申请范围，在施工机上用官方原生 GUI 各开一次独立隔离窗口，核验 Automation「已连接但无所选运行记录」与 Workflow「已连接空预览」及工作空间步骤编辑器结构。只打开/查看/取消。

本轮**不是** FIX02 / Batch04 / Batch05 关闭，也不是 Batch06，不自行宣布 PASS 或批次关闭。不修改产品源码，不推送、不合并、不发布、不开 PR，不重跑 N-05/N-06 完整视觉验收，不重验上轮 FINALIZE zip，不跑完整 29 范围回归，不改系统显示/DPI/安全/ACL。

上轮 CLOSURE 完整交付 zip `FINAL_BATCH05_FIX02_CLOSURE.zip` SHA-256 `1853334bb5dc0efdeafbd43cece313e3faa0199c97731e4f6d44b8a76f5163e7`、FINALIZE zip SHA-256 `4ad5ed8c6eb9f7e0ed0ca666f0188d9181adc33c04d5d70780cd9f39643d837e`：本轮新 zip 不得与二者混用。本轮不再重验这两份 zip。

---

## 1. 开工身份（已核验，不以文档回执为产品锚点）

现场 `E:\Git\cmd\git.exe`，工作树 `D:\codex\zhangdeng-final-batch03`，分支 `v2-final-batch05`（仅本地、无上游、未推送）。施工机 `85b0a0b8-8416-4411-9a4e-ec7dcc9a0b47`。未使用机器 `8eb7de2b-016f-4fa5-bc4a-011acb2c896e`。

开工时（执行 lab 前及本轮收工写报告前再次读取）现场身份如下，与上轮 CLOSURE 回执一致：

| 项 | 值 |
|---|---|
| 上轮 CLOSURE 回执 HEAD | `fff912b4255b5e2bf092563110f9c32783374485` |
| Tree | `0a6f74893ce0a6aed5a1dd6d5d17c4abc6485dc7` |
| Parent | `0b59fcc03e69e27e7716bacd83fd305e16576a62` |
| 说明 | `docs: fill FINALIZE CLOSURE archive receipt` |
| 产品源码锚点 | `89f7ab4bd10a17157bb8c6d763dfe83121967b17` |
| 产品 Tree | `970ff0fb358092a8b6ba60e6fe623d7a267e4bfc` |
| `HEAD:v2/app` | `182405629efa18f15f9c39ee26eddeff9392fd73` |
| `89f7ab4:v2/app` | `182405629efa18f15f9c39ee26eddeff9392fd73`（相同） |
| 工作树 `v2/app` | 干净（本轮未改产品源码） |
| 未跟踪 | 仅既有 `v2/tools/evidence/ee01-*.json`（不删除、不提交） |

不得把文档回执 `fff912b…` 当成产品锚点。产品锚点仍是 `89f7ab4…`。

---

## 2. 授权与官方方法（未放大）

- 批准范围仅两个 lab 标志：`--dev-automation-lab` 与 `--dev-workflow-lab`。各自单独搭配 `--dev-isolated-db --dev-window-size 900x650`。一次只开一个官方隔离窗口；先 automation，WM_CLOSE 并确认退出且无第二窗口后，再 workflow。
- 禁止并实际未使用：`--dev-manual-run` / `--dev-schedule` / `--dev-workflow-link` / `--dev-persistent` / `--dev-user-app` / `--dev-personal-skill`，以及 `--dev-automation-manual-run`、`--dev-automation-schedule`、`--dev-automation-once-schedule`、`--dev-automation-workflow-link`、`--dev-workflow-manual-run` 或任何等价组合。
- 官方启动：`D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe -u -B v2\app\main.py`（不用 pythonw，不手拼启动器）。Qt 窗口属于官方 python 子进程，标题「掌灯」，类 `Qt683QWindowIcon`。
- 隔离目录均在 `C:\Users\16084\agent-tools\batch05-fix02-labs-native\runtime-*`，未落在 `D:\codex` 或真实 `LOCALAPPDATA`。历史隔离目录（含本轮第一次未进页的 automation runtime）均未删除。
- 自动化只用 `C:\Users\16084\agent-tools\batch05-poc01-venv\`（pywinauto 0.6.9）。未安装 1.0.0b1 或 WinApp CLI。截图为 PrintWindow(`PW_RENDERFULLCONTENT`)。结束用 WM_CLOSE，不用 kill。
- CLOSE 取证：同时打开子进程与启动器两个句柄；HANDLE 数字不是进程身份；退出码只在 `WAIT_OBJECT_0` 时对应该 PID 的 `GetExitCodeProcess`。本轮三次会话退出码均可取得，无需补造。
- DPI 120。官方 900×650 的物理窗口三次均为 1143×860（含边框）；逻辑尺寸 914.4×688。未改系统显示。

---

## 3. Automation lab

### 3.1 第一次会话（未能进入自动化页，不得作为目标场景证据）

- 时间：启动 `2026-11-30 19:49:21`，WM_CLOSE `2026-11-30 19:49:56`。
- 隔离：`C:\Users\16084\agent-tools\batch05-fix02-labs-native\runtime-automation-20261130T194921`。
- argv 仅官方 python + `--dev-isolated-db --dev-window-size 900x650 --dev-automation-lab`。
- 启动器 PID 16860，子进程 PID 13740，hwnd 3344776，标题「掌灯」，类 `Qt683QWindowIcon`，物理 1143×860。
- 脚本按历史 id 调用 `featureAction_automation`，结果 `not_found`，停留在「全部工具 / 全部功能」。截图可见「自动化规则隔离实验」横幅及「不会调度、触发规则、创建运行记录」说明，但**不是**自动化中心页。该图 SHA-256 `2692bcefd453a820853693c1b2e33b38e7e84ea61d0a8680c6cdd50b2a100254`，归档于 `automation/first-session-catalog-only/all-tools-catalog.png`。
- 原因：lab 开启后目录叶子 id 为 `featureAction_automation-rules` / `featureAction_automation-rules-runs` 等，侧栏为 `nav_automation`，并不存在 `featureAction_automation`。第一次脚本把「未见规则服务未接入」误标为 `CONNECTED_NO_SELECTED_RUN`，该分类作废。
- CLOSE：子进程与启动器退出码均为 0（`WAIT_OBJECT_0`）；同时打开时句柄 1440 ≠ 1424；`temp_released=true`；`windows_after=[]`；未见 0xC0000005。隔离目录保留。

### 3.2 第二次会话（进入自动化页后的真实观察）

在确认无残留「掌灯」窗口后，于 `2026-11-30 19:51:07` 再次只开 `--dev-automation-lab`（另加且仅加 `--dev-isolated-db --dev-window-size 900x650`）。隔离：`...\runtime-automation-20261130T195107`。启动器 PID 22132，子进程 PID 8824，hwnd 3606344，物理 1143×860。

先转储目录/导航 id，再通过侧栏 `nav_automation`（可见名「自动化」）进入页面。未点击「刷新规则 / 新建禁用规则 / 刷新历史」，未点击任何运行记录项，未触发规则、未手动跑一次。

**规则中心（已接入）：**

- 截图 `automation/automation-center-connected.png` SHA-256 `d6dc9bba900d8482d2b7debe54ec9a2084dfc2f0f6efe4556b218d7a8f6474be`。
- 页面标题区「自动化 / 自动化规则」，右上「自动化规则隔离实验」。未见「自动化规则服务未接入」，`automationServiceNotice` 未出现。
- 可见文案：「隔离规则配置已接入。自动化总开关及规则保持关闭；这里只保存受限配置，不调度、不触发、不发送通知、不执行工作流或启动应用。」「当前没有已保存规则；空列表来自隔离数据库回读。」「隔离自动化总开关：已关闭」「隔离规则服务已接入；所有规则保持禁用，自动化总开关保持关闭。」
- 对象：`automationLabNotice` 可见；`automationTab_rules/editor/activity/runs/plan` 均可见。`automationCenterPage` 这一精确 objectName 未找到（滚动容器为 `automationPageScroll`），以页面对象与文案判定已进入自动化页。

**运行历史（已连接但无所选运行记录）：**

- 通过 `automationTab_runs`（「运行历史」）切换，截图 `automation/automation-runs-no-selection.png` SHA-256 `2d18e1cb8d32c8992d1dbf045372ca896a896b00f1b5bbbd991c233c2d43c906`。
- 可见「只读展示 V1 隔离 SQLite 的手动运行、事件与本地活动；查看历史不会再次触发。」（`automationHistorySourceNotice`）。
- 未见运行历史条目（`automationRunHistoryItem_*` 计数 0），未见 `automationLocalRunHistory` 详情面板，未见「选择一条本地运行记录查看详情。」（该文案仅在有 `runDetails` 时出现；空选中时详情面板隐藏，这与 QML 合约一致）。未见 `automationRunsUnavailable`「运行历史来源未接入」，未见 decline 确认框。可见「刷新历史」按钮，**未点击**。
- 实际状态即为目标场景「已连接但无所选运行记录」：服务已接入，历史为空且无选中项。未为刷场景而触发规则或手动运行。

### 3.3 Automation CLOSE

`automation/automation-20261130T195107-CLOSE.json`，时间 `2026-11-30 19:52:53`。WM_CLOSE。子进程 PID 8824 退出码 0，启动器 PID 22132 退出码 0，二者均为 `WAIT_OBJECT_0`。同时打开时句柄 1252 ≠ 1008。`temp_released=true`（temp 目录存在但文件列表空）。`windows_after=[]`。`access_violation=false`。

---

## 4. Workflow lab

确认无第二窗口后，于 `2026-11-30 19:53:46` 只开 `--dev-workflow-lab`（另加且仅加 `--dev-isolated-db --dev-window-size 900x650`）。隔离：`...\runtime-workflow-20261130T195346`。启动器 PID 24416，子进程 PID 27660，hwnd 4458282，物理 1143×860。侧栏无 `nav_workflow`；经全部工具目录对 `featureAction_workflow` 做 UIA Invoke 进入工作流中心（该目录项当时在折页下方，`visible=false`，未使用会拒绝完全离屏点击的 click_rec）。

未点击「新建工作流 / 刷新 / 预览并保存当前草稿 / 预览并保存 / 添加步骤 / 使用 V1 校验 / 取消草稿」，未载入离线示例（「设备健康巡查」「健康巡查并记录本地跟进」），未执行工作流，未批准真实任务，未保存。

**已接入的工作流中心：**

- 截图 `workflow/workflow-connected-page.png` SHA-256 `e98093e8a03f52256abf51769d17492c1e659b9df8bb4bcac3ff4f4907f4fbc4`。
- 未见「当前模式未接入隔离工作流配置；不会读取正式工作流数据。」
- `workflowServiceNotice` 可见：「仅管理隔离数据库中的工作流定义。保存后的配置仍停用且未经授权；当前未开放授权、调度或运行。」
- 「已读取 0 条隔离工作流配置；全部保持停用。」出现在状态条与列表空态。侧栏脚注「工作流配置隔离实验 / 临时工作流配置 · 禁用 · 不执行」。未启用 manual-run 或 persistent 文案。

**已连接空预览（保存预览页，未打开预览对话框）：**

- 切换 `workflowTab_preview`（「保存预览」），截图 `workflow/workflow-empty-preview.png` SHA-256 `8108dc703c8897ac0a311ba7dbf8e2ec582d28dde43cc8cb7cb620dc44696e39`。
- 可见「审批与执行未开放。保存仅生成停用、未经授权的工作流配置；不能启动或运行步骤。」仍显示「已读取 0 条隔离工作流配置」。
- 「预览并保存当前草稿」按钮可见且可用（`showWorkflowDraftPreview`），**未点击**。未见 `workflowDraftPreviewDialog` / `workflowPreviewName` / `confirmWorkflowSave`。因隔离库默认 0 条配置，预览页即为空态；未为造场景而执行或链接真实工作流。

**编辑配置页（步骤编辑器结构；工作空间流布局未出现）：**

- 切换 `workflowTab_editor`（「编辑配置」），截图 `workflow/workflow-step-editor.png` SHA-256 `7dbf1a4f64acd176c77ffa2fb6a0636a3c4c9480a19200e55dd44bf2b4bbf334`。
- 可见结构：工作流名称（`workflowDraftName`）、说明（`workflowDraftDescription`）、「V1 内置离线示例」区（按钮未点）、步骤下拉 `workflowDraftStepChoice`（显示「设备状态摘要」，未添加）、`添加步骤`（未点）、「使用 V1 校验 / 预览并保存 / 取消草稿」（均未点）。状态仍为「已读取 0 条隔离工作流配置；全部保持停用。」
- 页面文案写明：「当前允许 V1 已定义的本地摘要与本地活动步骤；提醒仅写入隔离数据库，不发送系统通知。**工作空间步骤仍需持久会话和独立权限。**」
- `workflowWorkspaceFlowEditor`、`workflowWorkspaceFlowLayout`、`workflowWorkspaceChoice`、`workflowWorkspaceApprovalPrompt` **均未找到**。按申请范围禁止 `--dev-persistent` / `--dev-user-app` / `--dev-personal-skill`，本轮不放大标志去引出该布局。只记录：已进入编辑配置页并拍到步骤编辑区；专用「工作空间步骤编辑器」布局在本授权范围内未出现。

### 4.1 Workflow CLOSE

`workflow/workflow-20261130T195346-CLOSE.json`，时间 `2026-11-30 19:54:35`。WM_CLOSE。子进程 PID 27660 退出码 0，启动器 PID 24416 退出码 0，均为 `WAIT_OBJECT_0`。同时打开时句柄 1292 ≠ 1280。`temp_released=true`。`windows_after=[]`。`access_violation=false`。关闭过程中未出现需取消的草稿/预览对话框。

---

## 5. 日志异常与 D-UAT02-02

三次会话启动器 stdout/stderr 均为 0 字节。CLOSE 与 session JSON 中 `stderr_errors`、`close_period_typeerrors` 为空，`access_violation=false`。隔离 `local` 下仅有 Windows Caches；TEMP 已释放。对会话时间窗内本轮隔离目录、工作树 logs、以及真实 LocalAppData 下名称含 Zhang/掌灯 的目录做了检索，未见 TypeError / undefined-to-bool / anchors-Layout / QQuickAnchors 或 0xC0000005 实记。真实 LocalAppData 的 Zhangdeng 相关目录在该时间窗内无被本轮会话写入的产品日志。

**本轮未再见** TypeError / undefined-to-bool / anchors-Layout 警告。

D-UAT02-02：本轮三次官方窗口均正常退出码 0，**未遇到** 0xC0000005。未复现 ≠ 已修复，该缺陷仍 **OPEN / 跟踪**。

---

## 6. 本轮不做、也未做的事项

- 不改产品源码；`v2/app` 仍停在 `89f7ab4…` / 树 `182405629efa18f15f9c39ee26eddeff9392fd73`。
- 不推送、不合并、不发布、不开 PR、不启动 Batch06，不宣布 FIX02 / Batch04 / Batch05 关闭。
- 不改 `E:\Projects\zhangdeng`，不改系统/D:\codex ACL，不改 WSL mount，不 force-push，不推 main。
- 不重跑 N-05/N-06 完整视觉验收，不自行 PASS；N-05、N-06 保持 PARTIAL（以总控已有裁决为准）。不重验上轮 FINALIZE zip。不跑完整 29 范围回归。
- 不删除历史隔离目录。不安装 WinApp CLI / pywinauto 1.0.0b1。不用 Offscreen Qt 充当真实 GUI 验收。

---

## 7. 剩余责任清单

- FIX02、Batch04 **尚未正式关闭**；累计 GUI 矩阵仍以总控已公布的 74/76 为准；N-05、N-06 保持 PARTIAL，等待总控视觉/体验裁决与关闭裁决。不启动 Batch06。
- 本轮已在批准范围内完成两个独立隔离实验的原生查看，但**不把本轮观察自行标为批次 UAT PASS 或缺陷关闭**。
- Workflow 专用「工作空间步骤编辑器」布局（`workflowWorkspaceFlowLayout` 等）在禁止 persistent/user-app/personal-skill 的范围内未出现；若总控需要该结构，须另行授权，不得在本轮范围内补开标志。
- D-UAT02-02 偶发 0xC0000005 继续跟踪（本轮未复现 ≠ 已修复）。
- final_batch01 安全插件 BLOCKED，保留至发布门禁，不得绕过。
- FILE-CORE03 保持 LOCKED；V03B 保持 UNRESOLVED；五个 static_only 保持锁定。
- function_closure02、product_realuse06/10、gui_closure02/03、product_realuse09 留待统一发布前回归。
- 不修改 V1，不增加功能，不施工快捷键管理中心。历史隔离目录未删除。既有未跟踪 `ee01-*.json` 不提交、不删除。

---

## 8. 本轮报告归档

产品锚点仍为第 1 节 `89f7ab4bd10a17157bb8c6d763dfe83121967b17`，不得与本轮文档归档提交混淆。本轮未改产品源码。`v2/app` 树仍为 `182405629efa18f15f9c39ee26eddeff9392fd73`。为避免把文件自身 SHA-256 写入正文造成循环，**报告 SHA-256 以同目录 `SHA256SUMS.txt` 首行及向总控汇报为准**（回执提交后重算）。

- 报告文件：`FINAL_BATCH05_FIX02_LABS_NATIVE_REPORT.md`
  - 工作树：`v2/construction/FINAL_BATCH05_FIX02_LABS_NATIVE_REPORT.md`
  - 证据：`v2/verification/FINAL_BATCH05_FIX02_LABS_NATIVE/`
- 归档内容提交（含未回填占位的初版报告与证据）：
  - Commit：`ea307677f3027138cf74cf9706ff71d09ec040e8`
  - Tree：`5fe6475f2ed7038735873d7dbce7f9d049011373`
  - Parent：`fff912b4255b5e2bf092563110f9c32783374485`（上轮 CLOSURE 回执）
  - 说明：`docs: archive final-batch05 FIX02 labs native report and evidence`
- 回执提交：在上述内容提交之后，仅更新本第 8 节与 `SHA256SUMS.txt`，并将日志检索说明放到不会被仓库 `logs/` 忽略规则丢掉的 `LOG_SCAN.txt`；其 Commit / Tree / Parent 见该提交本身及向总控汇报。
- 完整交付 zip：`/workspace/FINAL_BATCH05_FIX02_LABS_NATIVE.zip`（含正式报告 + 证据/测量，**不含脚本**，不嵌套上轮 zip）。仓库 `.gitignore` 忽略 `*.zip`，故 zip 只放盒、agent-tools 与 handoff，不入库。不得与上轮 CLOSURE zip `1853334bb5dc0efdeafbd43cece313e3faa0199c97731e4f6d44b8a76f5163e7` 或 FINALIZE zip `4ad5ed8c6eb9f7e0ed0ca666f0188d9181adc33c04d5d70780cd9f39643d837e` 混用哈希。
- 副本：盒 `/workspace/final-batch05-fix02-labs-native/`（含 `pack/`）；`C:\Users\16084\agent-tools\batch05-fix02-labs-native\`；`D:\codex\handoff\final-batch05-fix02-labs-native\`。
- 工作树在归档后仅保留既有未跟踪 `v2/tools/evidence/ee01-*.json`（不删除、不提交）。分支 `v2-final-batch05` 仅本地、未推送。
