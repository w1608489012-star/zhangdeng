# 《掌灯 V2》FINAL-TRACK-X01-FIX01 窗口身份安全收口报告

- 报告写成时间：2026-11-26 14:18 Asia/Shanghai（UTC+8）
- 授权：总控 t967u；用户 t968u 要求排队，本工作线在面试作战室归档结束后立即开工。
- 工作机器：笔墨书香的电脑，machineId `85b0a0b8-8416-4411-9a4e-ec7dcc9a0b47`
- 独立施工目录：`D:\codex\zhangdeng-track-x01`
- 独立分支：`v2-final-track-x01`
- 指定父提交（开工前已核验 HEAD 一致，未 reset、未改写历史）：`c910c9ff72e52afa3b48891ece42d11f64e7b688`
- 本报告同字节副本：`/workspace/final-track-x01/FINAL_TRACK_X01_FIX01_REPORT.md`（SHA-256 见 `v2/construction/track-x01-evidence/FINAL_TRACK_X01_FIX01_REPORT.sha256`）

本轮只做必要的安全收口与验收工具修复，不重复已接受的完整 HWND / V03B 诊断，不修改 V1，不解锁 FILE-CORE03，不重跑 38 项 V03B，不开展 Batch 01，不重跑 Batch 00 的 28 个范围，不跑五个 static_only。

---

## 1. HWND 授权风险是否实际复现

**是，已在合成进程上实际复现，随后被 PID 作用域修复关闭。**

总控回读 `_target_for_registered_descendant()` 按映像路径寻找所有同路径进程再检查祖先关系。实测确认该路径级查找会把「同映像但无关」的窗口绑定到另一进程的登记权限，并允许对其执行前台切换。

隔离反例（登记的是临时目录中的 venv 启动器副本，无关进程直接使用 Anaconda `python.exe`，二者映像相同、无登记祖先关系）：

| 用例 | 修复前 | 修复后 |
| --- | --- | --- |
| `_target_for_path(无关进程映像)` | 绑定到登记目标 101（风险复现） | 返回 `None` |
| `target_for_identity(无关窗口)` | 绑定到登记目标 101（风险复现） | 返回 `None` |
| `activate_window(无关窗口)` | **成功**，`foreground_confirmed`（风险复现） | 拒绝：`stale_window_identity`，说明「无法确认该窗口进程与已登记应用之间的有效祖先关系，已拒绝操作」 |
| `target_for_identity` / `_target_for_process`（已登记启动器的合法子孙） | 正确绑定 101 | 仍正确绑定 101 |
| `_target_for_process(..., process_created=0)`（身份过期 / PID 复用） | （修复前无该 API） | 返回 `None` |
| `enumerate_windows` 是否列出无关窗口 | 否（快照阶段的祖先过滤已排除） | 否；合法子孙窗口仍列出 |
| 祖先进程退出后的孤儿子进程 | 本环境终止启动器时子进程一并退出，未能观察到仍存活的孤儿；存活时实现为失败关闭 | 同左；过期创建时间已被拒绝 |

另有一次共享 venv 的对照：若把测试进程自身使用的同一 venv `Scripts\python.exe` 登记为应用，则测试工具树下的其他同映像解释器也会被路径查找绑定。这是「登记了被广泛复用的启动器映像」时的实际混淆面，不是用户真实应用。证据：`hwnd-binding-counterexample-before-isolated.json`、`hwnd-binding-counterexample-before-shared-venv.json`、`hwnd-binding-counterexample-after.json`。

未访问或操作用户真实应用。未新增 EE01 正式批准节点。

---

## 2. 修复内容及安全边界

仅修改 V2：`v2/app/domain/registered_application_windows.py`（SHA-256 `04c566efc4c896eb563d1146753e63a66087df288d7ebab6b2028f18a1bc4210`）。未改 V1 `src/super_brain/windowing.py`。

安全边界：

1. 窗口绑定到**具体窗口所属 PID** 以及 `_process_identity` 得到的映像路径与 `process_created`，而不是全局同映像路径。
2. `_target_for_path` 只做已登记启动器的 exact/samefile，**不再**附加子孙。
3. 新 API `_target_for_process(pid, path, created)`：先核对活进程身份与创建时间，再核对该 PID 是否本身即已登记映像，否则只沿**这一条**祖先链寻找仍存活的已登记启动器。其他同映像 PID 不被咨询。
4. 祖先进程退出、PID 复用（创建时间不符）、树中出现空洞、或出现歧义 target_id 时失败关闭，拒绝操作并给出诚实说明。
5. `enumerate_windows`、`target_for_identity`、`activate_window` 在操作前重新核验窗口身份、实际归属，并保留原有应用文件指纹与 pin 复核。
6. 不扩大枚举与操作授权范围：无关同映像进程既不被枚举，也不能被激活。合法 venv 子孙的识别、最小化/恢复与前台切换能力保留（由 V1 在身份复核通过后执行，不绕过前台限制）。

EE01 目录哈希更新为 `1a1e3719adbe0945ac4e4e04bde7b79dc11137a5d1a1d2c5ff2573f13d1f979f`；`test_runner.py` 仅更新 `EXPECTED_CATALOG_SHA256`，规范哈希仍为 `24d494819f158b2cf1c6a063b08028109f04c8c44e21d4a5a02535efd976ea62`。`test_scopes.json` 保持 CRLF。

---

## 3. 正向与反例测试结果

- 正向：隔离登记启动器的子孙窗口可枚举、可按身份绑定；REALUSE05 七节点回归通过（见第 4 节）。
- 反例：同映像无关进程路径绑定与激活，修复前成功、修复后拒绝；伪造 `process_created` 被拒绝；枚举不列出无关窗口。
- 祖先进程退出后的「仍存活孤儿」在本启动器模型下未独立存活（终止启动器后子进程亦退出）。实现仍按失败关闭编写，此项观察不作为「已实测孤儿仍存活」的通过证据。

---

## 4. REALUSE05 实际回归结果

EE01 `product_realuse05`：run id `20261126T061404369285Z`（对应 2026-11-26 14:14:04 Asia/Shanghai UTC+8 附近）。

- verify：VERIFIED，7 个节点
- run：PASS，7 passed / 0 failed / 0 skipped / 0 error，执行 3.984 秒

Runner 仍强制 pytest 子进程 `QT_QPA_PLATFORM=offscreen`；fixture 窗口为 `WinSta0\Default` 上的真实 Win32 窗口。本次通过是修复后的回归，不能替代官方可见 GUI 截图验收。

---

## 5. Batch 00 取图工具实际验证结果

只改验收工具副本，未修改 Batch 00 业务源码，未在 `D:\codex\zhangdeng-final-batch00-acceptance` 做 Git 提交，未改 WSL 主仓、FIX01 待交付成果或旧 Bundle，未向 `D:\codex\handoff\` 写回。未重跑 28 个批准范围。

修复后的工具：`v2/construction/track-x01-evidence/batch00-capture-fix/drive_official_wsl_gui_pidtree.py`（SHA-256 `3AA8EBEC54AA2BA9F48FE5463FE08C8D7EF6E5513E42BB6AD0F77CDBEE5281CB`）。

相对官方 `drive_official_wsl_gui.py` 的界限：官方脚本注释写「also windows of children」，实现却只按 `list_windows(proc.pid)` 精确匹配 `Popen.pid`。新工具按启动器进程树枚举，并核验标题、可见性、尺寸、所属 PID 是否在树内、映像与创建时间；截图只用 `PrintWindow`（目标窗口客户区/窗口内容，不用屏幕 DC BitBlt，以免采入无关桌面）。证据只写在 Track X 证据目录。

启动方式：官方入口 `C:\Users\16084\AppData\Local\final-batch00-official-gui\v2\verification\final-batch00\launch_real_windows_gui.py`（`--dev-isolated-db`，run-scoped `LOCALAPPDATA`）。工作目录为证据目录下的隔离 `launch-cwd`。未触用户正式 `ZhangdengV2-Lab` 业务数据。

实测（2026-11-26 14:17 左右 Asia/Shanghai UTC+8）：**PASS**。

| 项 | 结果 |
| --- | --- |
| 窗口标题 | 掌灯 V2 · UI施工候选 |
| 可见 / 尺寸 | true，1381×806 |
| `Popen.pid`（启动器） | 13948，映像为 venv 启动器路径树中的 python |
| 窗口所属 PID | 15496，映像 `C:\Users\16084\anaconda3\python.exe` |
| 归属 | `owner_is_popen=false`，`owner_is_descendant=true` |
| 枚举 | 按进程树找到目标窗口（若只按 `Popen.pid` 会再次漏掉） |
| 截图 | 两张 PrintWindow BMP 非空白 |
| 无害点击 / 按键 | 已执行，随后 WM_CLOSE，启动器 exit=0 |

这证实验收工具在修复过滤后可用，也印证历史 `windows_seen=[]` 与启动器 PID 过滤一致。 **不代表未来 WSL FIX01 Bundle 已通过完整 REM-011/012 验收。**

截图哈希：

- `01-official-open-printwindow.bmp`（4452398 字节）`288DAF4EC139A695E5E217E66FCEFF2347534B0AEB101B4B2260222D0A8B5B5D`
- `02-official-after-operate-printwindow.bmp`（4452398 字节）`AD54DD11A404611F232542F35F2FDABC4413BF08ED87257397DB1C93CDB285F7`

只读 `git status` 显示 Batch 00 验收仓本身已有既有脏文件与未跟踪 EE01 摘要（时间早于本轮），本轮未提交、未修改那些文件。

---

## 6. 预检工具修复与实测

原脚本 `D:\codex\FINAL_TRACK_X01_READONLY_PREFLIGHT.ps1` 开工时 SHA-256 为 `2F07F8C41B4FE8C34E483E78AA6BE1B3A8B43B1C83E8ECD5A4BDD46208BB421B`（已把原件字节归档为证据 `FINAL_TRACK_X01_READONLY_PREFLIGHT.ps1.orig`）。仅修改该诊断工具，未改系统权限。

修复：

- 区分：管理员 SID 是否出现在令牌中、是否 *deny-only*、是否 enabled、`CheckTokenMembership` 意义上的有效管理员权限、`TokenElevation` / `TokenElevationType`、AppContainer、完整性级别。`IsTokenRestricted` 单独记录，不再把 deny-only 或该位误当成「受限令牌即非标准桌面」。
- 遗留字段 `admin_group_member` 仅在「组存在且 enabled、且非 deny-only、且 CheckTokenMembership 为真」时为 true。UAC 过滤令牌现为 **false**。
- Python 探针改为标准输入馈入（避免 `-c` 引号问题），并在探测期间将 `$ErrorActionPreference` 设为 Continue，避免把原生 stderr 当成终止错误。

最终脚本 SHA-256：`95228359851E4D0EA8E0C416D7FC587445CC4B6EBF170975A610CDB26900F8DB`（10325 字节）。实测一次成功（2026-11-26 14:16 左右 Asia/Shanghai UTC+8）：

- `elevated=false`，`elevation_type=3`（Limited）
- `appcontainer=false`，`restricted_token=false`
- `integrity=medium`，`integrity_sid=S-1-16-8192`
- `admin_sid_present=true`，`admin_group_used_for_deny_only=true`，`admin_group_enabled=false`，`admin_effective=false`，`admin_group_member=false`
- `window_station=WinSta0`，`desktop=Default`，会话 6 与控制台会话一致
- Python 3.12.4，venv 活动，pytest 7.4.4，PySide6 / shiboken6 6.8.3，`python_probe_error=null`
- `tests_run=false`，`files_written=false`

中间曾出现 `CheckTokenMembership` 不能直接用于进程令牌、以及缺少 `TOKEN_DUPLICATE` 的失败；已改为先 `DuplicateToken` 再检查，并在失败时保留组属性字段。最终实测完整通过。

---

## 7. V03B 状态及保留责任

按总控本轮裁决，不再重复诊断：

- 本标准桌面技术阻断：**MITIGATED**
- 历史根因（含历史 AppContainer 下 `NTSTATUS 0xC0000008`）：**UNRESOLVED**
- FILE-CORE03：**LOCKED**
- 不修改 V1 RootDirectory
- 不重跑已通过的 38 项诊断
- 两个符号链接 SKIP 保留到专项文件安全验收；不为获得通过而提权或修改系统安全策略

---

## 8. 原生 Git 身份

开工父提交：

- Commit：`c910c9ff72e52afa3b48891ece42d11f64e7b688`
- Tree（开工时）：`d1b5f818bace246e026fc10743091f64c75b4b57`

本报告入仓前已有本轮提交：

| Commit | Tree | Parent | 说明 |
| --- | --- | --- | --- |
| `77f3cd6199d2c4138c33b1712ddb7b61f0e45c3b` | `dced540558f6b3bea706afdb8a9045c16f14be18` | `c910c9ff72e52afa3b48891ece42d11f64e7b688` | 按窗口所属 PID 与存活祖先绑定；反例与 REALUSE05 回归证据 |

本报告、预检与取图证据的提交身份在入仓后写入 `v2/construction/track-x01-evidence/FINAL_TRACK_X01_FIX01_GIT_IDENTITY.json`，不回改本报告正文。允许非强制推送独立 `v2-final-track-x01`。不推 main，不 force，不合并主线。

---

## 9. 原始证据路径

根目录：`D:\codex\zhangdeng-track-x01\v2\construction\track-x01-evidence\`

| 相对路径 | 字节 | SHA-256 |
| --- | --- | --- |
| `hwnd_binding_counterexample.py` | 15223 | `C3B925B28EE10D900B4D5996866D41F825F47C7E330294DCD7D41B6D01390875` |
| `hwnd-binding-counterexample-before-isolated.json` | 2738 | `DFB059AC69070DF51FC2B5C6CF9FD25E7C12A245BB7B9075DE9D25F6793CC562` |
| `hwnd-binding-counterexample-after.json` | 2834 | `0E53BF4FF577000A1FBF2701BDA1E67504A48AF89D195896EB9CC9B15BDDD27F` |
| `realuse05-ee01-fix01-pass.json` | 636 | `074B56AC4380137682C43F327E9CB92C61E4F22BC3B688456F844283F89EF914` |
| `ee01-20261126T061404369285Z-summary.json` | 5539 | `5BC83F71282E416AACD6A8E7FD7AB024AB2C88616BBF954AC8535BF8681C8722` |
| `FINAL_TRACK_X01_READONLY_PREFLIGHT.ps1.orig` | 6494 | `2F07F8C41B4FE8C34E483E78AA6BE1B3A8B43B1C83E8ECD5A4BDD46208BB421B` |
| `FINAL_TRACK_X01_READONLY_PREFLIGHT.ps1` | 10325 | `95228359851E4D0EA8E0C416D7FC587445CC4B6EBF170975A610CDB26900F8DB` |
| `preflight-fix01-run.json` | 3892 | `CD71897E2E01AE2E1A2C9F4EF9CC7CD6DF3B7B0F630C7A26E02CD1211BE61167` |
| `batch00-capture-fix/drive_official_wsl_gui_pidtree.py` | 15638 | `3AA8EBEC54AA2BA9F48FE5463FE08C8D7EF6E5513E42BB6AD0F77CDBEE5281CB` |
| `batch00-capture-fix/official-gui-pidtree-verify.json` | 3247 | `2A5F103CE374F43B32133996CD871DD1D448B422A8F259CE724EDD7883272CE2` |
| `batch00-capture-fix/screenshots/01-official-open-printwindow.bmp` | 4452398 | `288DAF4EC139A695E5E217E66FCEFF2347534B0AEB101B4B2260222D0A8B5B5D` |
| `batch00-capture-fix/screenshots/02-official-after-operate-printwindow.bmp` | 4452398 | `AD54DD11A404611F232542F35F2FDABC4413BF08ED87257397DB1C93CDB285F7` |

源码：`v2/app/domain/registered_application_windows.py` SHA-256 `04c566efc4c896eb563d1146753e63a66087df288d7ebab6b2028f18a1bc4210`。预检已安装回 `D:\codex\FINAL_TRACK_X01_READONLY_PREFLIGHT.ps1`，哈希与上表一致。

---

## 10. 结束状态

三项已授权任务已完成。完成后停止，等待总控裁决。不承诺后续交付时间。
