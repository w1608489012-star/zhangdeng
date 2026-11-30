# FINAL-BATCH05 实机 GUI 启动阻断诊断（2026-11-30）

时区：Asia/Taipei（UTC+8）。本轮未调用 Computer Use，未点击或操控用户桌面窗口，未推送、未合并、未开 PR、未发布。未宣称 Batch 04 通过或失败，未启动 26 页 / 43 入口视觉验收。

## 结论（给总控）

**根因已确认（启动观察 / 进程身份问题，不是已证实的产品崩溃）。**  
本机用与验收相同的源码和同类隔离启动后，掌灯真实窗口在约 2 秒内出现。产品源码本轮未修改。先前「Computer Use 窗口清单里没有掌灯、日志为空、进程后来退出」不足以证明应用未能创建窗口。

正确的下一动作是：按下面的启动与窗口发现规程重开获准的 Computer Use 可见验收。**Computer Use 能否列出该窗口，本轮未复测**（本轮无 Computer Use 授权）。

## 工作树与身份

- 工作树：`D:\codex\zhangdeng-final-batch03`
- 分支：`v2-final-batch05`（未推送）
- HEAD Commit：`fd4b06fbe44efca8510d76f041b92df8b3d7fdc1`
- Tree：`eeb67476a025470f4f6d6ccec43cbc6f97becc0a`
- 工作区相对该提交仅有未跟踪验收材料：
  - `v2/verification/FINAL_BATCH05_VISIBLE_UAT_REPORT.md`
  - `v2/verification/final-batch05-visible-uat01-evidence/`
- 未改产品业务源码，未新建提交。
- 未触碰 `E:\Projects\zhangdeng`。

## 验收证据实际内容（超出用户粘贴的部分）

`SESSION_EVIDENCE.md` 很短，与报告一致，并补充：

- 偏好根是仓库外的专用临时 `LOCALAPPDATA`；核验时该目录无文件（正常：lab 模式默认不在启动时写入 `preferences.json`）。
- 仅清除子进程的 Qt offscreen/platform 变量；父 shell 未改。
- 最终只读检查时 PID 28308、20644、2808 均已不在。
- 无截图，因为 Computer Use 未返回目标窗口。

运行时目录 `D:\codex\handoff\final-batch05-visible-uat01-runtime`：

- `startup.stdout.log` / `startup.stderr.log` / `startup-visible.stdout.log` / `startup-visible.stderr.log` 均为 **0 字节**（已核验）。
- 残留两个隔离目录，均只含 `isolated-test.sqlite3`（606,208 字节），无 `-wal`/`-shm`：
  - `temp\zhangdeng-v2-workspace-core01-fwr0rnd0`（目录时间 08:03，库内工作空间创建 `2026-11-30T00:03:23+00:00` = 台北时间 08:03:23）
  - `temp\zhangdeng-v2-workspace-core01-_8s3onxb`（08:05，创建 `2026-11-30T00:05:28+00:00` = 台北时间 08:05:28）
- 只读打开两库：模式完整，均有两行合成工作空间（「合成研究工作空间」「合成只读样例」），`skills=9`，无应用目标。说明 **两次 `python.exe` 启动都已跑完 `create_isolated_bridge()`**，不是在导入或 `QGuiApplication` 之前就失败。
- 对应仅有两次库残留，与第一次 `pythonw`（PID 28308、无日志）可能更早退出或不在该 TEMP 下创建目录的情况相符。
- `localappdata` 仍为空。该隔离根位于 `D:\codex\handoff\...`（仓库外，但仍在 `D:\codex` 下）。当前用户对 `D:\codex` 有 Authenticated Users 修改权限；这两次库写入成功，故 **ACL 不是这次启动失败的充分解释**。约束上仍不应把新的隔离目录放在 `D:\codex` 下。

其他回收：

- 指定 PID 的崩溃转储 / WER 归档：未找到 2026-11-29 之后的相关文件。
- Application / System 日志在 2026-11-30 00:00–10:00（台北时间）无 python / Qt / WerFault / 掌灯 命中。
- 本轮开始时无残留掌灯进程。

## 启动路径阅读（该提交）

- `v2/app/main.py` **支持**从仓库根直接运行：`python v2/app/main.py --dev-isolated-db --dev-window-size 900x650` 是合法入口，并不要求必须走官方包装器。
- 官方可见 Windows 启动器是 `v2/verification/final-batch00/launch_real_windows_gui.py`。它同样调用 `v2/app/main.py`，但额外带上 `--dev-workspace-user-app-lab --dev-app-workspace-persistent`，并写入证据 `runtime.jsonl`。未使用这些实验许可，不是本轮窗口缺失的原因。
- `App.qml`：`visible: true`，`title: "掌灯"`，默认 1366×820，`minimumHeight: 650`。`--dev-window-size 900x650` 在 `engine.load` 成功后调整逻辑尺寸。
- 成功启动路径几乎不向 stdout/stderr 打印；空日志不能当成崩溃证据。
- `create_isolated_bridge()` 使用 `tempfile.TemporaryDirectory(prefix="zhangdeng-v2-workspace-core01-")`。正常关闭会 `store.close()` 再 `cleanup()`；被杀掉或未走到关闭协调器时，目录会留下。

Python：

- 历史正式 GUI 解释器：`D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe`
- Win11 UAT：`D:\codex\zhangdeng-v2-win11-uat01\.venv-win11-uat\Scripts\python.exe`
- 两者均为 Python 3.12.4 + PySide6 6.8.3 + pytest 7.4.4（与验收报告一致），`python.exe` SHA-256 相同：`8afe555632efdbf8b01309532efc9389c5d4417fac976f6ee4389c7750772745`。均由 `C:\Users\16084\anaconda3\python.exe` 创建的 venv。
- **关键：`venv\Scripts\python.exe` 会再拉起一个子进程 `python.exe`。Qt 主窗口属于子进程，不属于启动器 PID。**

## 本轮实际跑了什么

隔离目录均在 `C:\Users\16084\agent-tools\batch05-diag\runtime\`，不在 `D:\codex`，也不在真实 `LOCALAPPDATA=C:\Users\16084\AppData\Local`。子进程清除 `QT_QPA_PLATFORM`、`QT_QUICK_BACKEND`、`PYTHONUTF8`，未改系统显示 / DPI / 安全设置，未读写系统剪贴板，未启动外部任务。未删除原验收残留目录。

### 诊断 1（复现验收命令，仅观察启动器 PID）

- 时间：2026-11-30 08:44:54（台北时间）
- 命令：`D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe -u -B D:\codex\zhangdeng-final-batch03\v2\app\main.py --dev-isolated-db --dev-window-size 900x650`
- cwd：工作树根
- 启动器 PID：12280
- 结果：进程在 45 秒内一直存活；对该 PID 的 `EnumWindows` 为 0；stdout/stderr 仍为 0 字节；约 1 秒内已写出隔离库（08:44:55）。因超时终止，退出码 1，临时库残留。
- 局限：当时只枚举了启动器 PID，没有枚举子进程。**这次不能用来证明窗口未创建。**

### 诊断 2（加探测包装，工具失败）

- 时间：08:47:51（台北时间）
- 包装器在 `QGuiApplication`、隔离库、`QQmlApplicationEngine.load` 入口处都留下了时间戳后，监督脚本因 PowerShell 进程树输出的 GBK 解码失败而崩溃，并在约 0.7 秒时把子进程杀掉。不是一次完整复测。

### 诊断 3（纠正后的完整复测；Toolhelp 进程树 + 全局按标题/类名扫窗口）

- 时间：2026-11-30 08:49:45（台北时间）
- 仍是同一解释器、同一工作树、同一标志；仅用只读探测包装器（不改产品源码）记录进度。
- 启动器 PID：`11248`；子进程 `python.exe` PID：`16676`
- **t=2.025 秒**：可见窗口  
  - HWND：`788790`（十进制）  
  - PID：`16676`（子进程，不是 11248）  
  - 标题：`掌灯`  
  - 类名：`Qt683QWindowIcon`  
  - `visible=True`，`iconic=False`  
  - 外框矩形：`[0, 0, 914, 688]`（对逻辑 900×650 的典型 Win32 边框/标题栏尺寸）
- 探测日志：`LEAVE QQmlApplicationEngine.load roots=1`；主线程在 `main.py:948 return app.exec()`。
- 可见窗口稳定 8 秒后，向 HWND `788790` 发送 `WM_CLOSE`（仅关闭本轮自己启动的窗口）。应用探测日志：`app_main.main returned 0`。隔离 TEMP 被正常清空。
- 启动器 PID 的 `Popen` 退出码是 `3221225477`（`0xC0000005`）。这是 **venv 启动器进程** 的码，不能当成 Qt 应用退出码。应用本身在 `app.exec()` 返回了 0。后续 Computer Use / 验收必须等待并核验 **子进程**。
- 关闭瞬间有一条 QML 警告（不构成本次启动阻断，本轮未修）：`HomePage.qml:68 TypeError: Cannot read property 'enabled' of null`。

## 根因对照

| 可能性 | 判断 | 证据 |
|---|---|---|
| 产品崩溃 / 早期 `sys.exit` / QML 初始化失败 | **否定为本次窗口缺失的原因** | 隔离库完整创建；QML `roots=1`；窗口可见；`app.exec()` 返回 0；无崩溃转储或事件日志命中 |
| 启动方法 / 错误 PID / `pythonw` / 隐藏控制台 | **确认** | venv `python.exe` 会生成子进程；窗口在子进程上。只看启动器会看到无主窗口，或只有控制台标题 `python.exe`（与验收第 3 次一致）。`pythonw` 且无日志，无法观察。成功启动本来就可以没有 stdout |
| 窗口已创建但 Computer Use `listWindows()` 未列出 | **可能，本轮未复测 CU** | 本轮用 Shell `EnumWindows` 在 t≈2s 看到了掌灯。验收里 `listWindows()` 两次只有 ChatGPT（132782）和 Edge（67394）。同一桌面的完整枚举还包含 Chrome、Grok Bot、设置等，说明 CU 清单很可能不是完整桌面枚举。是否仍列不出掌灯，必须在下一次获准的 CU 会话里按标题/类名/子 PID 查 |
| 隔离路径 / ACL / sqlite 锁 | **不是启动阻断的充分原因** | 验收库已在 `D:\codex\handoff\...` 成功写入。本轮改到 `agent-tools` 下的隔离根后窗口出现；更决定性的是进程树发现方法。原残留库仍保留，未当锁处理、未删除 |

## 源码是否修改

**没有修改产品源码。** 只补充了启动/观察规程。无需还原补丁。

## 正确启动与发现规程（给下一轮可见验收）

1. Python（两者等价）：  
   `D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe`  
   或 `D:\codex\zhangdeng-v2-win11-uat01\.venv-win11-uat\Scripts\python.exe`
2. cwd：`D:\codex\zhangdeng-final-batch03`
3. 命令（直接入口，已验证足够弹出窗口）：  
   `python.exe -u -B v2\app\main.py --dev-isolated-db --dev-window-size 900x650`  
   不要用 `pythonw.exe` 做诊断。
4. 环境（仅子进程）：设置专用 `LOCALAPPDATA`、`TEMP`、`TMP`（不要放在 `D:\codex`，也不要放在真实 `C:\Users\16084\AppData\Local`）；去掉 `QT_QPA_PLATFORM`、`QT_QUICK_BACKEND`、`PYTHONUTF8`。不要清 `QT_QPA_PLATFORMPLUGINPATH`。
5. 窗口发现：启动后至少等 3 秒，按标题 `掌灯`、类名 `Qt683QWindowIcon`，并枚举 **启动器 PID 的子 python.exe**，不要只用启动器的 `MainWindowHandle`。
6. 官方包装器 `v2/verification/final-batch00/launch_real_windows_gui.py` 可用于带证据记录的启动，但它会打开额外 lab/持久化标志；若验收要保持「无额外执行许可」，继续用上面的直接命令即可，不必改官方启动器。
7. 空的 stdout/stderr 不是失败。结束时用窗口关闭 / `WM_CLOSE`，不要杀进程，否则会再次留下 `zhangdeng-v2-workspace-core01-*`。
8. 不要把启动器退出码 `0xC0000005` 当成应用崩溃。

## 残留 TEMP

- **原验收残留仍保留，未删：**  
  `D:\codex\handoff\final-batch05-visible-uat01-runtime\temp\zhangdeng-v2-workspace-core01-fwr0rnd0`  
  `D:\codex\handoff\final-batch05-visible-uat01-runtime\temp\zhangdeng-v2-workspace-core01-_8s3onxb`  
  删除需用户批准。
- 诊断 1/2 因中途终止，在 `C:\Users\16084\agent-tools\batch05-diag\runtime\temp\` 与 `temp-20261130T084751\` 下也留下了隔离库；诊断 3 正常关闭后其 TEMP 已空。这些不是原验收证据，但也未强制删除。

## 仍阻断或未做的事项

- Computer Use 可见性：未复测。
- 26 项页面责任与 43 项入口实机视觉 / 交互：仍为 NOT_RUN。不能把本轮 HWND 记录当成视觉验收 PASS。
- 1920×1080：当前工作区高度 816，仍无法完整容纳；未改显示设置。
- Batch 04 正式关闭：仍由总控裁决。
- 本轮观察到的 `HomePage.qml:68` 关闭期 TypeError：未作为修复项处理。

## 建议总控告知用户的下一句

启动问题已经定位：应用能在隔离模式下在约 2 秒内打出真实「掌灯」窗口；先前看不到，主要是因为官方 venv 的 `python.exe` 会再开一个子进程，窗口在子进程上，加上 Computer Use 当时的窗口清单不完整。下一步如要继续正式实机验收，请按上述规程重新授权一次 Computer Use，按标题「掌灯」和子进程去找窗口，再做页面与交互检查。不要据此宣布 Batch 04 已通过或失败，也不要启动 Batch 06。原验收残留的两个临时目录仍保留，删除前需你确认。

## 制品位置

- 本机诊断目录：`C:\Users\16084\agent-tools\batch05-diag\`
- 关键日志：`C:\Users\16084\agent-tools\batch05-diag\runtime\logs\diag3-20261130T084945.json`（及其 stdout/stderr/trace）
- 箱子副本：`/workspace/final-batch05-launch-diagnosis-20261130/`
