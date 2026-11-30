# FINAL-BATCH05-STARTUP-DIAG01-FOLLOWUP 核查报告

日期：2026-11-30（Asia/Taipei，UTC+8）

## 能力结论（总控补充授权）

**本 Bot 不能完成完整的 Windows 原生交互式 GUI 验收，因此不能接替并关闭 FINAL-BATCH05-VISIBLE-UAT02，也不得宣称完整 GUI UAT PASS。**

理由（事实）：

- 本执行器对用户电脑只有 Shell / 文件读写，没有针对「笔墨书香的电脑」桌面的 Computer Use 或键鼠注入通道。
- 系统内 Computer Use 只驱动箱子桌面，看不到也无法操作该 Windows 会话中的掌灯窗口。
- 本轮可以合法做到的是：按已验证规程启动隔离应用、用 Toolhelp / EnumWindows 观察进程树与窗口、用 `PrintWindow` 捕获本轮自己启动的 HWND 截图、发送 `WM_CLOSE` 做正常关闭、分别记录启动器与子进程退出状态、读取日志与隔离目录释放结果。
- 本轮**没有**点击页面、没有键盘导航、没有打开弹窗、没有核验 26 项页面责任或 43 项入口的真实交互结果。

因此只验收已取得有效证据的部分：启动可重复性、窗口发现、正常关闭、退出码、关闭期 TypeError、隔离资源释放。UAT02 的页面矩阵仍全部 NOT_RUN。

## 事实 / 推断 / 未核实

下文用「事实」「推断」「未核实」区分。技术结论不超出本轮观测与已归档材料。

## Git 与源码身份（事实）

工作树：`D:\codex\zhangdeng-final-batch03`，分支 `v2-final-batch05`（未推送）。

本轮开始时 HEAD 已不再是 DIAG01 归档，而是 Codex 随后的文档提交：

| 提交 | 完整 SHA | Tree | Parent | 说明 | 时间（+08:00） |
|---|---|---|---|---|---|
| 产品源码锚点 | `fd4b06fbe44efca8510d76f041b92df8b3d7fdc1` | `eeb67476a025470f4f6d6ccec43cbc6f97becc0a` | （既有） | 指定产品源码 | 早于文档归档 |
| DIAG01 归档 | `a9a1e7d394b45ad4f0285b8473e304282d0c639b` | `f248d5b29866586182ffb2363641d4c2211c56ef` | `fd4b06fb…` | `docs: archive FINAL-BATCH05 startup diagnosis` | 2026-11-30 09:06:11 |
| Codex UAT02 归档 | `dcafff39abad7a1934174a5cb48ec121f9146d82` | `d53733c68518246955e7cdafddbd5b502b4845bf` | `a9a1e7d3…` | `docs: record visible UAT02 blocked result` | 2026-11-30 09:17:44 |

`git diff fd4b06fb HEAD -- v2/app src` 为空。自产品锚点以来仅新增 `v2/construction/` 与 `v2/verification/` 文档证据。产品业务源码未改。DIAG01 归档未被覆盖。本工作区在本轮开始时干净。

Codex UAT02 提交文件：

- `v2/verification/FINAL_BATCH05_VISIBLE_UAT02_REPORT.md`
- `v2/verification/final-batch05-visible-uat02-evidence/SESSION_EVIDENCE.md`
- `v2/verification/final-batch05-visible-uat02-evidence/SHA256SUMS.txt`

未触碰 `E:\Projects\zhangdeng`。

## Codex VISIBLE-UAT02 归档要点（事实，摘自其报告）

总体 BLOCKED；页面验收未开始。指定产品源码仍为 `fd4b06fb`。

- 约 09:04 有一次未按规程的预备启动（TEMP 在 `D:\codex`，多清了 Qt 变量），已排除在验收外；残留 `D:\codex\handoff\final-batch05-visible-uat02-runtime\temp\zhangdeng-v2-workspace-core01-2b_v88jn\isolated-test.sqlite3`（606,208 字节）仍在，本轮未删。
- 约 09:10 的有效启动使用官方解释器与 `v2/app/main.py --dev-isolated-db --dev-window-size 900x650`，隔离根在 `C:\Users\16084\agent-tools\batch05-uat02-runtime`，只清除三个指定 Qt/Python 变量，等待 4 秒。启动器 PID `17148` 当时仍存活，其 `MainWindowHandle=0xB09DA`、标题为 Python 可执行路径，被正确判定不是掌灯窗口。stdout/stderr 各 0 字节，未捕获退出码。
- 首次进程快照脚本因 PowerShell 未定义 `ZDNativeSnapshot` 类型而无效；随后 Toolhelp 已找不到启动器或子进程；按标题「掌灯」的 EnumWindows 无窗口。Computer Use `listWindows()` 也无「掌灯」。
- 有效运行残留 `…\temp\zhangdeng-v2-workspace-core01-eej1us_l\isolated-test.sqlite3`（606,208 字节）仍在，说明至少已跑完隔离库创建。资源释放被其报告判为 BLOCKED。HomePage TypeError 在该轮为 NOT_RUN。

## 环境对照

| 项目 | Bot DIAG01 / 本轮 FOLLOWUP（事实） | Codex UAT02（事实，按其归档） | 结论 |
|---|---|---|---|
| 产品源码 | `fd4b06fb` / tree `eeb67476` | 同 | 相同 |
| 解释器 | `D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe`（3.12.4，PySide6 6.8.3） | 同路径与版本 | 相同 |
| 启动命令 | `python.exe -u -B` + 直接入口或等价包装器调用同一 `main.py` 标志 | `python.exe -u -B v2/app/main.py --dev-isolated-db --dev-window-size 900x650` | 实质相同 |
| 父子进程 | 官方 venv `python.exe` 再拉起子 `python.exe`；Qt 窗口属于子进程 | 启动器 PID 17148 有控制台 HWND；未在进程仍存活时成功枚举子进程 | 关系相同，观测完整度不同 |
| 桌面会话 | 本轮监督器、启动器、子进程均为 Session 10 | 能读到启动器 MainWindowHandle，说明至少在交互会话中；其归档未写会话号 | 未核实 Codex 是否同为 Session 10；**不能**用会话不同解释其失败 |
| 隔离根 | `C:\Users\16084\agent-tools\batch05-followup\runtime-runN-*`（不在 `D:\codex` 或真实 LocalAppData） | 有效运行同样在 `agent-tools\batch05-uat02-runtime` | 有效运行一致 |
| 进程监督 | 持续 Toolhelp + 按标题/类名/子 PID 枚举，至少等到窗口出现再 `WM_CLOSE` | 先等 4 秒；第一次快照脚本失败；再次快照时进程已消失 | **主要差异** |
| 生命周期 | 本轮三次均 `WM_CLOSE`，子进程日志 `app_main.main returned 0`，隔离 TEMP 被清空 | 进程随后消失，无退出码，隔离库残留 | 监督与收尾不同 |

推断（非直接目击 Codex 当次窗口）：UAT02 有效启动已写出与本轮相同体量的隔离库，说明应用已越过 `create_isolated_bridge()`。其第一次进程树脚本失败，留下观测空窗；待可用快照时进程已不在。这足以解释「Bot 能看到窗口、Codex 看不到且进程随后消失」，但**不能核实** Codex 那 4 秒内子进程上是否已经出现过「掌灯」窗口。未核实其进程消失是监督进程退出带走子树、被外部结束，还是启动器异常退出。

## 本轮有限复测（事实）

规程：官方 venv `python.exe -u` 运行 agent-tools 中的只读探测包装器（不改产品源码），包装器再调用 `v2/app/main.py --dev-isolated-db --dev-window-size 900x650`。隔离根在 `C:\Users\16084\agent-tools\batch05-followup\runtime-runN-*`。只清除子进程 `QT_QPA_PLATFORM`、`QT_QUICK_BACKEND`、`PYTHONUTF8`。按标题「掌灯」和子 PID 发现窗口，稳定约 6 秒后向该 HWND 发送 `WM_CLOSE`，不杀进程。用 `PrintWindow` 捕获本轮自己启动的窗口。共 3 次。

| 次 | 时间 | 启动器 PID | 子 PID | 会话 | 首次可见 | HWND | 外框 | 截图 | 子进程日志 | 启动器/Popen 退出码 | 子进程 GetExitCode | 隔离 TEMP |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 09:39:39 | 19536 | 24148 | 10 | 1.010 s | 1313238 | 914×688 | 成功 | `app_main.main returned 0`（09:39:46） | 0 | unknown（进程已回收） | 已释放（目录空） |
| 2 | 09:40:07 | 16976 | 5180 | 10 | 1.014 s | 3475734 | 914×688 | 成功 | `app_main.main returned 0`（09:40:15） | `3221225477 (0xC0000005)` | `3221225477 (0xC0000005)` | 已释放（目录空） |
| 3 | 09:40:19 | 21676 | 10124 | 10 | 1.011 s | 526686 | 914×688 | 成功 | `app_main.main returned 0`（09:40:26） | 0 | unknown（进程已回收） | 已释放（目录空） |

三次窗口类名均为 `Qt683QWindowIcon`，标题均为「掌灯」，`visible=True`。启动可重复。截图方法为同会话 `PrintWindow(PW_RENDERFULLCONTENT)`，不是交互验收 PASS。

第 1、3 次总耗时约 27 秒，是监督脚本在子进程已被回收、`GetExitCodeProcess` 返回空时仍等待 20 秒造成的测量问题，不是应用悬挂：日志显示 `WM_CLOSE` 与 `app_main.main returned 0` 在同一秒。

## `0xC0000005` 的真实来源

事实：

- 三次子进程包装器都在关闭瞬间写下 `app_main.main returned 0`，然后 `wrapper process exiting`。
- 三次隔离 TemporaryDirectory 均已清空，包括出现 `0xC0000005` 的第 2 次。
- 第 1、3 次启动器与 `Popen` 退出码为 0。第 2 次启动器、子进程查询与 `Popen` 均为 `3221225477 (0xC0000005)`，且发生在日志已经返回 0 之后。
- 因此 `0xC0000005` **不是** `app.exec()` / 业务主循环失败的退出码，也不能单独当成「应用未正常关闭」。

推断：该码出现在官方 venv `python.exe` 父子进程链的退出收尾阶段，且不稳定（3 次中 1 次）。它可能来自启动器存根、子解释器进程对象销毁或两者随后的访问违例；本轮没有调试器回溯，不能指定到某一个 native 栈帧。

未核实：精确 faulting module；Codex UAT02 进程消失是否就是同一种退出码（其未捕获退出码）。

责任状态：来源已缩小到「应用返回 0 之后的解释器/启动器收尾」，不再当作未区分的产品崩溃。若总控仍要 native 栈，需另开有调试器的调查，不是本轮产品源码修复项。

## HomePage.qml 关闭期 TypeError

事实：三次 `WM_CLOSE` 后、`app_main.main returned 0` 前后，Qt 日志都出现一批 `TypeError: Cannot read property '…' of null`。不是偶发。

本轮首先出现的是 `HomePage.qml:70`（`workspaceHistory.enabled`），并同时或紧接着出现：

- `HomePage.qml:365`（绑定 `text: workspaceHistory.enabled ? …`）
- `HomePage.qml:466`（`scenarioInsight.enabled`，尽管写了 `typeof scenarioInsight !== "undefined"`）
- 第 2 次还出现 `HomePage.qml:68`（`workspaceCore.enabled`）
- 以及 `App.qml` 多处：`paletteOpen`、`enabled`、`resultCount`、`results`、`selectedIndex`、`catalogNotice`、`status`、`query` 等

DIAG01 记录的 `:68` 属于同一类关闭期绑定问题，不是单独一行。这些 TypeError 出现在窗口已进入关闭、上下文对象已被置空之后，**未阻止**本次 `app.exec()` 返回 0，也未阻止隔离目录清理。

最小修复方案（只提案，本轮不改源码）：在 `HomePage.qml` 的 `taskSummary()` 以及直接绑定中，先判断 `workspaceCore` / `workspaceHistory` / `scenarioInsight` 非空再读属性；`typeof x !== "undefined"` 不能挡住 QML 上下文属性变成 `null`（`typeof null === "object"`）。`App.qml` 中命令面板等关闭路径应对 `commandNav` 等对象做同样的空值判断。须由总控批准后再改产品源码。

## 正常关闭后的隔离资源释放

事实：本轮三次新创建的 `runtime-runN-*\temp` 在 `WM_CLOSE` 后均为空，不再留下 `zhangdeng-v2-workspace-core01-*`。结论：在本轮这种正常关窗路径下，隔离资源释放通过。

既有历史残留（UAT01 / DIAG01 / UAT02 预备与有效运行）全部仍在，本轮未删除。UAT02 有效运行留下的 sqlite 仍然只能说明那次没有走到本轮这种正常关闭路径。

## Computer Use 交接与产品负责人最小验收方案

评估结果：**不能**采用「Bot 先启动并维持窗口，再交给获准 Computer Use 会话继续验收」。

事实：Computer Use 只能驱动箱子桌面，不能看到或操作用户 Windows 电脑上的掌灯窗口。即使本 Bot 把窗口留在 Session 10，箱子上的 Computer Use 也无法接续键鼠与页面验收。

建议由产品负责人（或将来真正拥有该 Windows 桌面控制权的获准执行者）在本机交互会话中按下列最小方案完成真实 GUI 验收：

1. 工作树 `D:\codex\zhangdeng-final-batch03`，产品源码仍以 `fd4b06fb` 为准。
2. 使用官方 venv `python.exe -u -B v2\app\main.py --dev-isolated-db --dev-window-size 900x650`；隔离 `LOCALAPPDATA`/`TEMP`/`TMP` 放在 `C:\Users\16084\agent-tools\` 下新目录，不要放在 `D:\codex` 或真实 LocalAppData；只清除三个指定变量。不要用 `pythonw` 做诊断。
3. 启动后至少等 3 秒；按标题「掌灯」、类名 `Qt683QWindowIcon` 和**子** `python.exe` PID 找窗口，不要只用启动器 `MainWindowHandle`。
4. 由负责人在该真实窗口上完成页面导航、键鼠、弹窗与业务状态核验，按页面分组保存截图与记录。
5. 结束时关闭窗口，不要杀进程。启动器随后若出现 `0xC0000005`，先核对本轮结论：须同时记录子进程是否已返回 0、隔离目录是否已释放，不能直接判应用崩溃。
6. 不要把箱子 Computer Use 或仅有 Shell 的 Bot 观测当成完整 UAT PASS。

## 本轮已验收 / 未验收

已取得有效证据：启动可重复；窗口发现规程有效；`WM_CLOSE` 正常关闭；应用日志返回 0；隔离 TEMP 释放；关闭期 TypeError 复现；`0xC0000005` 发生在返回 0 之后且不稳定。

未验收：26 项页面责任、43 项入口、主题/密度、键鼠焦点、弹窗、DPI、1920×1080、真实业务操作结果。不得把本轮截图当作页面 PASS。

## 残留目录（未删除）

- `D:\codex\handoff\final-batch05-visible-uat01-runtime\temp\zhangdeng-v2-workspace-core01-fwr0rnd0`
- `D:\codex\handoff\final-batch05-visible-uat01-runtime\temp\zhangdeng-v2-workspace-core01-_8s3onxb`
- `D:\codex\handoff\final-batch05-visible-uat02-runtime\temp\zhangdeng-v2-workspace-core01-2b_v88jn`
- `C:\Users\16084\agent-tools\batch05-uat02-runtime\temp\zhangdeng-v2-workspace-core01-eej1us_l`
- 以及既有 agent-tools 诊断残留。本轮新 run 目录因验证释放已被清空 TEMP，脚本与截图仍保留在 `C:\Users\16084\agent-tools\batch05-followup\`。

## 剩余 OPEN 项（交总控）

| 编号 | 责任 | 状态 |
|---|---|---|
| FU-R01 | 完整交互式 VISIBLE-UAT02（26/43、键鼠、弹窗、主题密度） | OPEN；本 Bot 无桌面交互能力，须由产品负责人或拥有该 Windows 桌面控制权的获准执行者完成 |
| FU-R02 | 关闭期 QML TypeError（HomePage.qml:68/70/365/466 及 App.qml 多处） | OPEN；已复现并给出最小修复提案，未改源码 |
| FU-R03 | venv 进程链在 `app.exec()` 返回 0 之后偶发 `0xC0000005` 的 native 栈 | OPEN；已排除「应用主循环崩溃」；若需精确模块须另开调试调查 |
| FU-R04 | Codex UAT02 当次进程消失的直接原因 | OPEN；现有证据支持观测/监督空窗，但不能还原其 4 秒内是否已有窗口 |

禁止：合并 main、推送、发布、启动 Batch 06、宣布 Batch 04 关闭、宣布 Batch 05 UAT 通过。

## 哈希

正式报告冻结后的 SHA-256 与 DIAG 证据哈希见同目录证据中的 `SHA256SUMS.txt`。
