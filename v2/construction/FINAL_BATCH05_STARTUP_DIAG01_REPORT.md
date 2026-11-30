# FINAL-BATCH05-STARTUP-DIAG01 本地归档报告

日期：2026-11-30（Asia/Taipei，UTC+8）

## 归档性质（总控裁决）

本提交是 **FINAL-BATCH05-STARTUP-DIAG01 本地文档与脱敏证据归档**。依据总控 2026-11-30 约 09:01（Asia/Taipei）收口令：

- 不修改产品 / 业务源码。
- 仅归档，不重复全量回归，不推送、不合并、不发布。
- **不是** Batch 04 最终关闭裁决。
- **不是** Batch 05 实机视觉验收 PASS；Batch 05 实机验收继续保留。
- **未启动** Batch 06。
- 未调用 Computer Use，未修复 `HomePage.qml`，未把启动器退出码 `0xC0000005` 当作已查清；这三项登记为剩余责任（OPEN）。
- 不删除原有隔离临时目录及诊断残留。

下列技术结论全部来自此前已验收的启动诊断，本归档不发明新的技术发现。

## 事实来源区分

| 类别 | 内容 |
|---|---|
| 总控裁决 | 接受启动诊断并授权本地归档；禁止改产品源码、推送、合并、发布、关闭 Batch 04、宣布 Batch 05 视觉验收通过、启动 Batch 06、删除残留目录。三项剩余责任保持 OPEN。 |
| Git 已核验 | 归档工作树 `D:\codex\zhangdeng-final-batch03`，分支 `v2-final-batch05`（未推送）。归档前提交 / Parent 为 `fd4b06fbe44efca8510d76f041b92df8b3d7fdc1`，Tree 为 `eeb67476a025470f4f6d6ccec43cbc6f97becc0a`。归档前工作区相对该提交仅有未跟踪验收报告与会话证据，无产品源码差异。 |
| 此前已诊断事实 | 启动器 PID 与实际 Qt 窗口所属子进程的关系、复测窗口身份、正确启动及窗口发现规程、三项待办现象、DIAGNOSIS.md 哈希，以及残留目录不得删除的核验，均摘自已保全的 `DIAGNOSIS.md`，不在本归档中重新推导。 |

## 工作树身份（Git 已核验，归档前）

- 工作树：`D:\codex\zhangdeng-final-batch03`
- 分支：`v2-final-batch05`（未推送）
- Parent / 归档前 HEAD：`fd4b06fbe44efca8510d76f041b92df8b3d7fdc1`
- 归档前 Tree：`eeb67476a025470f4f6d6ccec43cbc6f97becc0a`
- 归档前未跟踪、现一并保全的上一轮实机材料：
  - `v2/verification/FINAL_BATCH05_VISIBLE_UAT_REPORT.md`
  - `v2/verification/final-batch05-visible-uat01-evidence/SESSION_EVIDENCE.md`
- 未触碰 `E:\Projects\zhangdeng`。未改其他无关工作树。

## 启动器 PID 与子进程窗口关系（此前已诊断）

官方 / Anaconda venv 的 `python.exe` 会再拉起一个子进程 `python.exe`。真实 Qt 主窗口属于**子进程**，不属于启动器 PID。只观察启动器的 `MainWindowHandle` 或该 PID 的窗口清单，会误判为「没有掌灯窗口」，或只看到控制台标题 `python.exe`。

已确认的复测身份（诊断 3，2026-11-30 08:49:45 Asia/Taipei）：

- 启动器 PID：`11248`
- 拥有实际 Qt 窗口的子进程 PID：`16676`
- HWND：`788790`
- 标题：`掌灯`
- 类名：`Qt683QWindowIcon`
- 外框：`[0, 0, 914, 688]`（对应逻辑 900×650 的典型 Win32 边框尺寸）
- 首次可见：约 2.025 秒
- QML 根对象数：1；主线程随后处于 `app.exec()`
- 向该 HWND 发送 `WM_CLOSE` 后，应用探测日志为 `app_main.main returned 0`；启动器 `Popen` 退出码 `3221225477`（`0xC0000005`）不能当成应用崩溃码

直接入口 `v2/app/main.py --dev-isolated-db --dev-window-size 900x650` 在该提交上受支持；空的 stdout/stderr 不足以证明启动失败。

## 下一轮实机验收应使用的启动与窗口发现规程（此前已诊断）

1. cwd：`D:\codex\zhangdeng-final-batch03`（本工作树）。
2. Python（两者 `python.exe` 哈希相同，任选其一）：  
   `D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe`  
   或 `D:\codex\zhangdeng-v2-win11-uat01\.venv-win11-uat\Scripts\python.exe`
3. 命令：  
   `python.exe -u -B v2\app\main.py --dev-isolated-db --dev-window-size 900x650`  
   诊断不要使用 `pythonw.exe`。
4. 仅子进程环境：设置专用 `LOCALAPPDATA`、`TEMP`、`TMP`（不得位于 `D:\codex`，也不得位于真实 `C:\Users\16084\AppData\Local`）；只清除 `QT_QPA_PLATFORM`、`QT_QUICK_BACKEND`、`PYTHONUTF8`。不要清除 `QT_QPA_PLATFORMPLUGINPATH`。
5. 启动后至少等待 3 秒，按标题「掌灯」、类名 `Qt683QWindowIcon`，并枚举启动器 PID 的子 `python.exe` 来发现窗口；不要只用启动器的 `MainWindowHandle`。
6. 结束时关闭窗口，不要杀进程，以免再次留下 `zhangdeng-v2-workspace-core01-*`。
7. 官方包装器 `v2/verification/final-batch00/launch_real_windows_gui.py` 可用于带证据记录的启动，但会附加额外 lab / 持久化标志；若验收要保持「无额外执行许可」，继续用上面的直接命令即可。

Computer Use 可见性必须以获准的新一轮会话，按标题 / 类名 / 子 PID 复测；不得把本归档中的 HWND 记录当作视觉验收 PASS。

## 剩余责任账本（OPEN，未修复）

| 编号 | 责任 | 状态 | 说明 |
|---|---|---|---|
| DIAG01-R01 | Computer Use 窗口识别待复测 | OPEN | 本诊断轮次未调用 Computer Use。此前 `listWindows()` 仅返回 ChatGPT 与 Edge，而完整桌面枚举还包含其他窗口。须在下一次获准会话中按标题「掌灯」、类名与子 PID 查找。 |
| DIAG01-R02 | 启动器退出码 `0xC0000005` 待查 | OPEN | 诊断 3 中应用 `app.exec()` 返回 0，但 venv 启动器 PID 的 `Popen` 退出码为 `3221225477`（`0xC0000005`）。未在本归档中调查或修复。后续核验应等待并记录子进程退出码，不得把启动器码直接当成应用崩溃。 |
| DIAG01-R03 | `HomePage.qml:68` 关闭期 TypeError 待修 | OPEN | 关闭瞬间出现 `TypeError: Cannot read property 'enabled' of null`。不构成本次启动阻断，本归档未修。 |

以上三项均不得标记为已解决。

## 残留目录（未删除，归档时仍在）

原验收残留（未删）：

- `D:\codex\handoff\final-batch05-visible-uat01-runtime\temp\zhangdeng-v2-workspace-core01-fwr0rnd0`
- `D:\codex\handoff\final-batch05-visible-uat01-runtime\temp\zhangdeng-v2-workspace-core01-_8s3onxb`

诊断中途终止残留（未删）：

- `C:\Users\16084\agent-tools\batch05-diag\runtime\temp\zhangdeng-v2-workspace-core01-ohl9stuo`
- `C:\Users\16084\agent-tools\batch05-diag\runtime\temp-20261130T084751\zhangdeng-v2-workspace-core01-w6hxdak7`

上述目录中的 `isolated-test.sqlite3` **未**纳入本 Git 提交。删除需另获用户批准。

## 保全文件清单

本归档提交只含文档与脱敏证据，不含产品业务源码、不含隔离数据库、不含完整 TEMP 树。

正式报告与诊断副本：

- `v2/construction/FINAL_BATCH05_STARTUP_DIAG01_REPORT.md`（本文件）
- `v2/construction/final-batch05-startup-diag01-evidence/DIAGNOSIS.md`（与诊断原文一致的副本）
- `v2/construction/final-batch05-startup-diag01-evidence/SHA256SUMS.txt`

上一轮实机验收报告与会话证据（保持原路径，不覆盖改写）：

- `v2/verification/FINAL_BATCH05_VISIBLE_UAT_REPORT.md`
- `v2/verification/final-batch05-visible-uat01-evidence/SESSION_EVIDENCE.md`

脱敏诊断日志（已扫描，无令牌 / 密码 / 密钥样式命中）：

- `v2/construction/final-batch05-startup-diag01-evidence/sanitized-diag-logs/diag-20261130T084454.json`
- `v2/construction/final-batch05-startup-diag01-evidence/sanitized-diag-logs/diag3-20261130T084945.json`
- `v2/construction/final-batch05-startup-diag01-evidence/sanitized-diag-logs/diag3-20261130T084945.stdout.txt`
- `v2/construction/final-batch05-startup-diag01-evidence/sanitized-diag-logs/diag3-20261130T084945.stderr.txt`
- `v2/construction/final-batch05-startup-diag01-evidence/sanitized-diag-logs/diag3-20261130T084945.trace.txt`

## 哈希

- 已保全 `DIAGNOSIS.md` 的 SHA-256（副本与箱子原文复核一致，字节未改）：  
  `4778e1e2ea444e7f64861302d7858285ea7aaa576d38424fe899f850f1937aa0`
- 本正式归档报告冻结后的 SHA-256 记录在：  
  `v2/construction/final-batch05-startup-diag01-evidence/SHA256SUMS.txt`

## 边界确认

- 无产品源码编辑。
- 无远程推送。
- 未删除任何既有隔离或诊断残留目录。
- 未调用 Computer Use。
- 未启动 Batch 06。
- 未关闭 Batch 04。
- Batch 05 实机验收仍保留，本归档不是视觉验收 PASS。
