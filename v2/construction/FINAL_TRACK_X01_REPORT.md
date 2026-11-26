# 《掌灯 V2》FINAL-TRACK-X01 独立技术攻坚报告

- 报告写成时间：2026-11-26 13:34 Asia/Shanghai（UTC+8）
- 授权：总控于 2026-11-26 13:06 Asia/Shanghai（UTC+8）批准提前启动，不再等待 Batch 00 完成或对其验收。
- 工作机器：笔墨书香的电脑，machineId `85b0a0b8-8416-4411-9a4e-ec7dcc9a0b47`
- 独立施工目录：`D:\codex\zhangdeng-track-x01`
- 独立分支：`v2-final-track-x01`
- 本报告同字节副本：`/workspace/final-track-x01/FINAL_TRACK_X01_REPORT.md`（SHA-256 见提交后的 `v2/construction/track-x01-evidence/FINAL_TRACK_X01_REPORT.sha256` 与 `FINAL_TRACK_X01_GIT_IDENTITY.json`）

两项攻坚分别判定。HWND（REM-006）已在本标准交互桌面完成复现、归因，并在 V2 合同内完成合法修复与 EE01 专项验收。V03B（REM-005）已完成标准桌面 API trace 与 RootDirectory 对照；历史 `NTSTATUS 0xC0000008` 在本环境未复现，RootDirectory 非空**不是**本环境失败的充分原因。按授权要求，V03B 继续保持 UNRESOLVED，FILE-CORE03 继续保持 LOCKED，等待总控裁决。未修改 V1 源码。

---

## 1. 授权与范围

本次只负责：

1. 攻坚 A / REM-006：HWND 窗口管理技术阻断（优先）
2. 攻坚 B / REM-005：V03B 原生文件重命名技术阻断

未开展 Batch 01，未重跑 Batch 00 的 28 个范围，五个 static_only 范围（app_security、knowledge、v09_safe、v1_safe、v2_full）保持锁定。未修改 WSL 主仓、Batch 00 验收仓、FIX01 待交付成果、现有验收证据及旧 Bundle。可只读参考 Batch 00 证据。未访问用户正式数据，未提权，未关闭沙箱，未改 `.wslconfig` 或 ACL。未合并到主线，未发布，未 force push，未推 main。

---

## 2. 施工身份与诊断条件核验

未覆盖、未清理已有独立目录。施工前与交付前均核验如下，当前条件仍然满足。

| 项 | 核验结果 |
| --- | --- |
| 独立 `.git` | `D:\codex\zhangdeng-track-x01\.git`，未混用 `D:\codex\zhangdeng-v2-realuse14-fix01`、Batch 00 仓、WSL 主仓、`E:\Projects\zhangdeng` |
| 基线分支 / Commit / Tree | 起点与基线一致：分支历史上来自 `v2-product-realuse14-fix01`，Commit `b0fd819fcf17b450e22f37f4c3d9d46eb2b8408b`，Tree `8185443da4bb967ade64423c5f6afc6f1af3b4bf` |
| 独立分支 | `v2-final-track-x01`（施工起点工作树干净；随后仅在本分支提交诊断与 V2 合法修复） |
| `core.autocrlf` | 仓库级 `false`（全程保持） |
| origin | `https://github.com/w1608489012-star/zhangdeng.git` |
| Git | `E:\Git\cmd\git.exe`；`GCM_INTERACTIVE=never`，`GIT_TERMINAL_PROMPT=0` |
| Python | `D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe`（Python 3.12.4，pytest 7.4.4，PySide6 6.8.3，shiboken6 6.8.3；venv prefix 上述路径，base `C:\Users\16084\anaconda3`） |
| 交互桌面 | 当前进程在 `WinSta0\Default`，会话 6（与控制台会话一致） |
| 令牌 | 普通用户 `笔墨书香的电脑\唐梦雨`（SID 尾缀 `-1001`，配置目录 `C:\Users\16084`）；完整性 `S-1-16-8192`（Medium Mandatory Level）；`elevated=false`；`AppContainer=false`；`IsTokenRestricted=false`；`BUILTIN\Administrators` 为 *Group used for deny only* |
| 官方预检脚本 | `D:\codex\FINAL_TRACK_X01_READONLY_PREFLIGHT.ps1`，SHA-256 `2F07F8C41B4FE8C34E483E78AA6BE1B3A8B43B1C83E8ECD5A4BDD46208BB421B`（与任务给定值一致，已审阅为只读）。该脚本因嵌入的 Python 单行语句叠加 `$ErrorActionPreference=Stop` 连续失败两次，按「同一失败最多重试一次」停止第三次执行。等效 Win32/Python 检查已完成，结论如上。脚本将 `AdminGroupMember=true` 视为管理员，忽略 deny-only，属于假阳性，不以该字段否定「非管理员、非提权」。 |
| 权限推定 | 不以 ChatGPT 沙箱「完整访问」推定 Bot 权限；不以历史错误检查 `token_is_restricted=True` 将本令牌当作受限令牌。`IsTokenRestricted` 实测为 false。 |

V1 诊断基线 blob（`git rev-parse HEAD:path`，与 tracer `EXPECTED_BLOBS` 及基线 commit 一致，V1 未被修改）：

- `src/super_brain/file_operations.py` = `ede31e80300b7c4e62bc92016a5c2e67aee431c0`
- `tests/test_v03b.py` = `ad7904a349e5156cd197039a69c3c3195646dbe5`

---

## 3. 攻坚 A / REM-006：HWND 窗口管理

### 3.1 实际复现

在标准交互桌面使用无害合成测试窗口做对照诊断，证据为 `hwnd_cross_process_diag.py` / `.json`（开始于 2026-11-26 13:15:42 +0800 Asia/Shanghai（UTC+8），结束于 13:15:47）。覆盖项与结果：

| 对照项 | 实测结果 |
| --- | --- |
| 进程 PID/TID 与窗口归属 | 合成窗口与 Qt `windows` 子进程窗口的 HWND 由**解释器子进程**拥有，而不是 venv `Scripts\python.exe` 启动器（`Popen.pid`）。`GetWindowThreadProcessId`（已设置 argtypes 与未设置的对照）返回同一子 PID。 |
| 父子进程 Session ID | 宿主与子进程均为会话 6，同会话。 |
| 进程令牌及完整性 | 宿主：中等完整性 `S-1-16-8192`，非 AppContainer，`IsTokenRestricted=false`。子进程与宿主同桌面。 |
| Window Station / Desktop | 宿主与子进程均为 `WinSta0\Default`。 |
| Qt 窗口原生 HWND | `QT_QPA_PLATFORM=windows` 的子进程与同进程（官方启动器模型）均可得到真实 HWND，且 `IsWindow=true`、可见。 |
| EnumWindows | 按**窗口所属 PID**（解释器子进程）可枚举到目标 HWND；按**启动器 PID** 枚举结果为空。 |
| GetWindowThreadProcessId | 返回解释器子进程 PID，与 EnumWindows 归属一致。未设置 argtypes 的裸调用在本对照中仍得到同一 PID，但属次要风险，不是本次空枚举的主因。 |
| Qt offscreen 与真实 windows 差异 | offscreen 对照 HWND=1，`IsWindow=false`。**不得作为真实桌面验收。** |
| 外部工具是否误用启动器 PID | **是。** 官方 fixture 与按 `Popen.pid` 过滤的外部枚举都会漏掉真实窗口。窗口实际存在且可被同一桌面的 EnumWindows 看到，只是过滤 PID 错误。 |

官方 REALUSE05 fixture 在诊断脚本中被记录为 `FAIL_ATTRIBUTION`：窗口存在，但若用启动器 PID 归属则会判失败。这与 PRODUCT-REALUSE05 历史「HWND 无法归属到子 PID」而跳过的现象一致。历史跳过文案「宿主与 fixture 不共享桌面」在本环境属于误判：父、子进程共享 `WinSta0\Default`，不必引入桌面隔离才能解释症状。

补充进程树探针（2026-11-26 13:17:41 +0800 Asia/Shanghai（UTC+8））：`Popen` PID 24608 为 venv 启动器，解释器子进程 10420 才是脚本与 HWND 所有者；另有 `conhost.exe` 子进程。`pythonw.exe` 同理（venv 启动器 → Anaconda 基座 `pythonw.exe`）。

### 3.2 归因

根因（已用合成窗口与官方 fixture 对照证实，不是仅凭文档推断）：

1. Anaconda/venv 的 `Scripts\python.exe` / `pythonw.exe` 是启动器。`subprocess.Popen` 的 PID 是启动器，真正执行代码并拥有 HWND 的是子进程，映像为 `C:\Users\16084\anaconda3\python.exe` 或 `pythonw.exe`。
2. 测试原先用 `Popen.pid` 做 HWND 归属与 EnumWindows 过滤，因此「窗口存在却枚举不到」。
3. 修正 PID 后，V2 后端 `RegisteredApplicationWindowBackend.refresh` 仍可能看到 0 个窗口：已注册路径是 venv 启动器映像，窗口所有者映像是 Anaconda 基座解释器，路径不相等。这是第二层缺陷。

未绕过 Windows 前台限制，未扩大窗口隐私与授权范围。未修改官方 fixture `product_realuse05_window.py`（安全插件哈希钉死为 `449b80a473e5b05e9a716c05a3eab91e6c2c1b79dcee0d7f675b8ba4f0c663ae`）。未修改 V1 窗口实现。

### 3.3 最新 GUI 枚举异常是否与历史问题相关

只读参考 Batch 00 证据（未修改）：官方启动器报告 `qt_platform=windows`、`window_visible=true`、标题「掌灯 V2 · UI施工候选」、尺寸 1366×768；外部 EnumWindows 取图驱动 `windows_seen=[]`，约 60 秒后结束仍在运行的进程。

**相关，但机制需分开陈述，不得把两次失败直接当成同一代码路径的同一根因：**

- 现象同类：启动器侧认为窗口已可见，外部按某个 PID 做 EnumWindows 过滤后为空。
- 本机对照已证明：按启动器/`Popen.pid` 过滤会得到空列表，按窗口所属 PID 则可枚举。这足以解释「窗口实际存在却不能被外部枚举」。
- Batch 00 官方启动器 `launch_real_windows_gui.py` 是**进程内** `import main.py`。若取图驱动使用的是「启动该启动器脚本的 `Popen.pid`」，而该启动器同样经 venv `Scripts\python.exe` 拉起，则过滤 PID 仍是启动器而非拥有 Qt HWND 的解释器子进程。这与 REALUSE05 的启动器 PID 误用是**同一类错误**。
- 若取图驱动精确附着到「已经是解释器的那个进程」，则进程内模型下按该 PID 应能枚举到窗口（本诊断的 `qt_inprocess` 为 PASS）。因此 Batch 00 空枚举是否百分之百就是这一处 PID 错误，仍取决于其驱动 `list_windows(proc.pid)` 是否包含子孙进程。根据只读线索，注释曾声称包含子进程，实现并未包含。本次**未修改** Batch 00 驱动或验收仓；建议总控在 Batch 00 侧按子孙 PID / 正确窗口进程过滤做一次只读复核，而不要把本分支的 V2 修复自动算作 Batch 00 已验收。

EE01 运行器仍会给 pytest 子进程强制 `QT_QPA_PLATFORM=offscreen`。REALUSE05 的 fixture 窗口是原始 Win32，位于 `WinSta0\Default`，**不能**用这次 EE01 通过替代官方可见 GUI 截图验收。

### 3.4 修复结果（仅 V2 合同）

已提交的 V2 修复（均在 `v2-final-track-x01`）：

1. `v2/app/tests/test_product_realuse05.py`（SHA-256 `a97d95740be4f9e25b253c7de8aa5216f8785281514079000f209406184673a2`）：通过进程树解析 fixture 窗口所有者 PID（`_process_parent_map` / `_descendant_pids` / `_fixture_owner_pid`），不再用 `Popen.pid`。预览文案断言改为产品实际用语（「确认后」「系统拒绝时如实反馈」「不绕过限制」）；任务标识取隔离 SQLite 而非隐私安全的 `history["task_id"]`；审计动作按集合比较。这些是测试断言修正，不是放宽产品合同。
2. `v2/app/domain/registered_application_windows.py`（SHA-256 `c1dcda69d3005c23999f73005f84b6ad7f926dbfeca3d9ad99f3b4334e2d058f`）：将「已注册启动器的子孙进程」纳入窗口映射；WindowIdentity 记录实际映像路径以便与 V1 匹配，仅当祖先映像匹配已注册启动器时才绑定目标。
3. `v2/tools/test_scopes.json`（CRLF 保持）目录哈希更新为 `9a2de54496683868a7b2915765dbac6bca6529b440399316f0b6d9fc10ecf084`；`v2/tools/test_runner.py` 仅更新 `EXPECTED_CATALOG_SHA256`，runner 规范哈希仍为 `24d494819f158b2cf1c6a063b08028109f04c8c44e21d4a5a02535efd976ea62`。

EE01 `product_realuse05` 正式通过：run id `20261126T052910166292Z`，7 passed / 0 failed / 0 skipped / 0 error，执行 4.297 秒（记录于 2026-11-26 13:29:33 +0800 Asia/Shanghai（UTC+8））。中间态：PID 修复后为 4 通过 / 3 失败（后端映像路径，run `20261126T052212981876Z`）；后端修复后余下测试断言问题，随后一并通过。

### 3.5 专项验收目标（实测）

| 验收目标 | 结果 | 说明 |
| --- | --- | --- |
| 正确枚举真实窗口 | 通过 | 按所有者 PID 枚举成功；合成窗口与 REALUSE05 7/7 |
| 正确区分同名应用实例 | 通过 | `distinguish_two_instances=PASS` |
| 窗口身份及归属核验 | 通过 | 修复后归属到解释器子 PID / 注册启动器的子孙 |
| 最小化与恢复 | 通过 | REALUSE05 节点，未使用 AttachThreadInput 绕过 |
| 真实前台切换 | 通过 | 仅在已确认所有权的合成窗口与产品节点上实测，未绕过前台限制 |
| 工作空间与运行窗口关联 | 通过 | 后端映射修复后 refresh 可见窗口并完成关联节点 |
| 窗口关闭后旧预览失效 | 通过 | REALUSE05 对应节点 |
| Windows 拒绝操作时诚实反馈 | 通过 | 产品预览/反馈文案与审计集合断言已对齐合同用语 |
| UNKNOWN 状态只读核验 | 通过 | REALUSE05 对应节点 |
| Qt offscreen 当作真实桌面 | 未作为验收、显式排除 | offscreen HWND 无效；EE01 宿主 offscreen 不等于官方可见 GUI 截图 |

HWND / REM-006 在本标准桌面的技术阻断已解除（V2 范围内）。Batch 00 官方取图驱动的空枚举需由 Batch 00 侧按上述机制复核，不在本次修复范围内。

---

## 4. 攻坚 B / REM-005：V03B 原生重命名

保持原诊断边界。未运行 FILE-CORE03，未解锁 static_only `v1_safe`，未修改 `src/super_brain/file_operations.py` 或 `tests/test_v03b.py`。诊断在独立临时 NTFS 目录与合成文件上进行。

### 4.1 实际 API trace

官方只读包装器 `v2/construction/diagnostics/v03b_api_trace.py` 在 blob 门禁通过后执行。包装 CreateFileW、GetFileInformationByHandle、DuplicateHandle、open_osfhandle、fstat、NtSetInformationFile，转发原返回值；日志不含路径、句柄值与身份信息。

| 运行 | 时间（Asia/Shanghai UTC+8） | 结果 | 证据 SHA-256 |
| --- | --- | --- | --- |
| `test_rename_rules_preserve_extensions_and_preview_matches_result` | 2026-11-26 13:30 左右 | 1 成功 / 0 失败，62 条事件 | `70B68C02997F0431583C9828B76208C976D23B5AB251E83DFF048820DE16085E` |
| `test_concurrent_repeated_request_claims_only_once` | 同上 | 1 成功 / 0 失败，26 条事件 | `811A800595717C0E994ED2358140722D431099197A48A6261CE19488AB6C874E` |
| `--all`（38 项） | 同上，约 11 秒 | run=38，successes=36，failures=0，errors=0，skipped=2，575 条事件 | `D4E9A706DDEA628EE240D9116425854A8B62A6718FCF083AE8D8C7523C928572` |

`NtSetInformationFile` 在全量 trace 中共 10 次，全部：

- `ntstatus` = `0x00000000`
- `io_status_block_status` = `0x00000000`
- `file_information_class` = 10（FileRenameInformation）
- `root_directory_matches_opened_parent` = true
- `source_handle_matches_opened_source` = true
- `replace_if_exists` = false

历史失败点（第一次 `NtSetInformationFile` 返回 `0xC0000008` / WinError 6）**在本标准桌面未复现**。先前 CreateFileW / GetFileInformationByHandle 同样成功，与历史「前面的句柄 API 成功、只在 NtSet 失败」不同：这里 NtSet 也成功。

独立复跑 unittest 矩阵（`PYTHONPATH=src`，非 EE01）：38 run，0 fail，0 error，2 skip，`wasSuccessful=true`。跳过项与重命名无关：

- `test_directory_registration_refuses_files_roots_unc_and_reparse_points` — `this platform cannot create test symlinks`
- `test_search_skips_symbolic_links_and_rejects_directory_escape` — 同上

跳过原因是本普通用户令牌不具备稳定创建测试符号链接的条件（非管理员、未提权），不是 RootDirectory 契约问题。

### 4.2 RootDirectory 对照实验

独立脚本（不导入、不修改 V1）按 V1 `_windows_rename_by_handle` 复刻访问掩码、共享模式、`FILE_RENAME_INFORMATION` 布局与 `NtSetInformationFile` 调用，在 `C:\Users\16084\AppData\Local\Temp`（NTFS）下使用 `tempfile.TemporaryDirectory` 与合成文件。时间：2026-11-26 13:30:53 +0800 Asia/Shanghai（UTC+8）。

| 模式 | RootDirectory | 文件名形态 | NTSTATUS | 结果 |
| --- | --- | --- | --- | --- |
| `v1_root_parent_relative_name`（现行 V1 风格） | 已打开的父目录句柄 | 相对名（目标 `name`） | `0x00000000` | 成功，源消失、目标存在 |
| `doc_root_null_relative_name` | NULL | 相对名 | `0x00000000` | 成功，源消失、目标存在 |
| `doc_root_null_full_path` | NULL | 完整路径 | `0xC0000033`（STATUS_OBJECT_NAME_INVALID），WinError 123 | 失败，源仍在 |

判定：`root_directory_nonnull_is_sufficient_cause = false`。预定确认标准是「V1 风格在本桌面以 `0xC0000008` 失败，且某一 NULL-root 变体成功」。实测 V1 风格成功，故**不能**把 RootDirectory 非空认定为历史 `0xC0000008` 的充分原因，也不得仅依据微软文档下此结论。

补充观察（不是本次失败的根因证明）：

- 现行 V1 在同目录重命名时把 `RootDirectory` 设为父目录句柄，与部分文档「同目录重命名应使用 NULL RootDirectory」的表述不一致；这仍是代码与文档的契约差异，但在本标准桌面上该调用是成功的。
- V1 注释提到 Win32 `SetFileInformationByHandle` 会拒绝非空 RootDirectory，因而改走 `NtSetInformationFile`。本次未扩展到 SetFileInformationByHandle 对照，因为授权重点是 NtSet 与 RootDirectory。
- 历史诊断环境曾是 AppContainer；本环境明确非 AppContainer、中等完整性、非提权。更合理的工作假设是：`0xC0000008`（STATUS_INVALID_HANDLE / 无效句柄）与历史受限环境中的句柄/对象有效性有关，而不是「非空 RootDirectory 在标准桌面必然失败」。该假设**尚未**在 AppContainer 中复测，本次按红线不降低安全保护、不进入历史沙箱去制造对照。

### 4.3 状态与是否需要改 V1

- V03B：**继续 UNRESOLVED**（总控未另行裁决前不得关闭）。
- FILE-CORE03：**继续 LOCKED**。
- 不提交「必须立即修改 V1」的实施，因为本标准桌面不需要改 V1 才能让 36 个可执行用例通过。
- 可选授权（见第 6 节）：若总控希望代码与文档对齐，可将同目录重命名改为 `RootDirectory=NULL` + 相对名；这是防御性一致化，不是本环境的缺陷修复。在总控批准之前不得修改 V1。

---

## 5. 已通过及未通过的专项测试

**已通过**

- HWND 跨进程对照：按子 PID 枚举、同名实例区分、同会话同桌面、Qt windows 子进程与进程内窗口、最小化/恢复/前台（在已确认所有权的窗口上）。
- EE01 `product_realuse05`：7/7 PASS，run `20261126T052910166292Z`。
- V03B tracer 两项点名用例及 `--all`：36 成功，0 失败，0 错误。
- RootDirectory 对照：V1 风格与 NULL+相对名均成功。

**未通过 / 显式排除 / 仍待他处复核**

- 诊断脚本中官方 fixture 在**修复前**按启动器 PID 归属为 `FAIL_ATTRIBUTION`（用于复现，不是交付后的产品失败）。
- 按启动器 PID 的 EnumWindows 过滤为空（预期失败，用于证明根因）。
- Qt offscreen 对照：不是验收，保持排除。
- V03B 两项符号链接用例：跳过（平台无法创建测试符号链接）。
- RootDirectory=NULL + 完整路径：失败 `0xC0000033`（对照用例，不是 V1 当前行为）。
- Batch 00 官方取图 `windows_seen=[]`：本次未改、未重跑；机制同类，验收仍归 Batch 00。
- 历史 AppContainer 下的 `0xC0000008`：本次未在该环境复现，不能宣布历史根因已关闭。

---

## 6. 需要额外授权的事项

1. **V03B / FILE-CORE03 裁决**：是否根据本标准桌面 36/38（2 skip）与 RootDirectory 对照结果，将 REM-005 改为已缓解/有条件关闭，或仍要求在 AppContainer / 历史受限环境补做对照。在裁决前保持 UNRESOLVED 与 LOCKED。
2. **可选 V1 修改**（非本环境必需）：`src/super_brain/file_operations.py` 中 `_windows_rename_by_handle` 将同目录重命名的 `FILE_RENAME_INFORMATION.RootDirectory` 改为 NULL，`FileName` 继续使用相对名。最小方案仅此一点，不得夹带其他文件操作行为变化。未获授权不得实施。
3. **Batch 00 取图驱动**：建议授权 Batch 00 维护方（非本分支）复核并在其验收仓修正「按启动器 PID 而非窗口所属 PID / 子孙 PID 过滤」；本次无权修改该仓。
4. **符号链接用例**：若要求那 2 个 skip 转为通过，需要另行授权在不扩大权限模型的前提下如何创建测试重解析点（不得为了测试而提权或关闭安全保护）。
5. **官方预检脚本**：`AdminGroupMember` 将 deny-only 管理员组成员视为管理员，建议授权修订预检判定；本次未改该脚本。
6. 不申请：解锁五个 static_only 范围、重跑 Batch 00 的 28 个范围、开展 Batch 01、合并主线、发布、force push、修改 WSL 主仓或用户正式数据。

---

## 7. 剩余阻断及明确关闭标准

| 项 | 当前 | 关闭标准 |
| --- | --- | --- |
| REM-006 HWND（本 Track X / V2 合同） | 本标准桌面已修复并 7/7 通过 | 总控确认可接受本次 V2 修复与证据即可关闭本分支项。不以 EE01 offscreen 宿主替代官方可见 GUI 截图。 |
| Batch 00 外部取图空枚举 | 仍待 Batch 00 侧复核 | 在官方可见 GUI 流程中，按窗口所属 PID 或子孙 PID 枚举到目标窗口并完成取图，或给出与启动器 PID 无关的其它根因证据。 |
| REM-005 V03B | UNRESOLVED | 总控书面裁决。建议关闭条件之一：接受「标准桌面已通过、历史 `0xC0000008` 不能用 RootDirectory 非空充分解释，且不在本次降低安全保护的前提下补测 AppContainer」。若总控要求补测受限环境，需另发授权并明确环境边界。 |
| FILE-CORE03 | LOCKED | 仅在总控明确解锁后进入。 |
| 两项符号链接 skip | 未通过（跳过） | 不作为 V03B 重命名关闭的前置条件，除非总控另行要求。 |

---

## 8. 原生 Git 身份

基线（本分支第一枚 Track X 提交的父提交）：

- Commit：`b0fd819fcf17b450e22f37f4c3d9d46eb2b8408b`
- Tree：`8185443da4bb967ade64423c5f6afc6f1af3b4bf`

本报告写入仓库之前，已在 `v2-final-track-x01` 上的提交（均为原生 Git，非 force）：

| Commit | Tree | Parent | 说明 |
| --- | --- | --- | --- |
| `927a37caf8394dbcada97e86b71ce2630061ec9f` | `c01e47f64016715e7dba81c9d7080c1403386e4d` | `b0fd819fcf17b450e22f37f4c3d9d46eb2b8408b` | HWND 对照诊断证据 |
| `31420983bb067747d0e3ee2a22dc6ef3f77b42be` | `797d15088e53526492adcba488b63549e224efd6` | `927a37caf8394dbcada97e86b71ce2630061ec9f` | 测试按解释器子 PID 归属 HWND |
| `acdef348ec9893b9dd6acec2fd1d4e6fca8493a4` | `073665daf246cb70bcc774ef8891bfa026c83792` | `31420983bb067747d0e3ee2a22dc6ef3f77b42be` | 后端映射 venv 启动器子孙窗口；REALUSE05 7/7 证据 |

本报告与 V03B 证据的提交身份在入仓后写入 `v2/construction/track-x01-evidence/FINAL_TRACK_X01_GIT_IDENTITY.json`，不回改本报告正文，以保持报告字节与 SHA-256 稳定。

远端：施工期间 origin 无 `v2-final-track-x01`。允许非强制推送该独立分支；结果见身份文件。若推送失败，保留本地提交与证据，不做 force。

---

## 9. 原始证据路径与 SHA-256

根目录：`D:\codex\zhangdeng-track-x01\v2\construction\track-x01-evidence\`

| 相对路径 | 字节 | SHA-256 |
| --- | --- | --- |
| `hwnd_cross_process_diag.py` | 32951 | `AB458931DF0572C55E4322D930BBB74837ECB6643E284D40F021B72CE9E49272` |
| `hwnd_cross_process_diag.json` | 30601 | `212C3D48B04718AECD8DBDA7B48FE4F7B85D0FC0D590BAF1FE11BA3F77BF69BF` |
| `venv_python_launcher_pid_probe.json` | 868 | `6E8EDCDD559BF9A8BC76FE29BC6621AF096AE2FF5CF267E7777AF1E1E3A01B3B` |
| `realuse05-ee01-after-pid-fix.json` | 925 | `3CBFD69C7ED06E7347114359D480F5D7FD54A4F5E3736567322CD1F8345D756F` |
| `realuse05-ee01-final-pass.json` | 579 | `6C7FE903ADC1463E8FCB618C1065AEADA07B834B235837CBDB7EC9B8D127D985` |
| `ee01-20261126T052133753853Z-run.log` | 9465 | `15DC2A375B0EB5C875F9C7709D90BD11D513BAEAED551CB044B98C8CC64F959F` |
| `ee01-20261126T052212981876Z-run.log` | 6276 | `6DCBFFF1DF64731955294F10320634DC89B9E258C69606EB81F751D49F231162` |
| `ee01-20261126T052641433735Z-run.log` | 3539 | `9BE3256FC6AAB640304040701A7925DBED26BF6B1C31D6F28F21CFB51987B6A0` |
| `ee01-20261126T052837347011Z-run.log` | 4397 | `2BC8FCA5EBFEBA1AB0E75A20877193B71264233B8CE875DA7FBFDC68020F94AB` |
| `ee01-20261126T052910166292Z-run.log` | 100 | `6904B8D8FEE67ABC1E3278E7D810A5082258BA2097FBDA6CDB7A654182DD419F` |
| `ee01-20261126T052910166292Z-summary.json` | 5539 | `950CE6972B57B1CCA10F4E2C69E85F6D9E6F6DB1082DDA0D2FBD0B35FE525519` |
| `v03b_rootdirectory_contrast.py` | 8467 | `E81FDF301A3DF6AF6D1BA68A1096425719B806D400136E704C7DF49EC195CF3E` |
| `v03b_rootdirectory_contrast.json` | 1801 | `76D4AAA46B986F8F56D1F5C592C3CBDD0B57B95FE21A6CE449B8C2BEC9016DEC` |
| `v03b-trace-rename-rules.jsonl` | 10302 | `70B68C02997F0431583C9828B76208C976D23B5AB251E83DFF048820DE16085E` |
| `v03b-trace-concurrent.jsonl` | 4104 | `811A800595717C0E994ED2358140722D431099197A48A6261CE19488AB6C874E` |
| `v03b-trace-all.jsonl` | 95946 | `D4E9A706DDEA628EE240D9116425854A8B62A6718FCF083AE8D8C7523C928572` |
| `v03b-unittest-matrix.json` | 418 | `46376B7DC3D1BFACB0AD7EA10BA983C5920412A8C0621E074518EA44DDC979BC` |

只读参考（未修改、不纳入本分支哈希清单）：`D:\codex\handoff\final-batch00-evidence\`，以及盒子 `/workspace/final-batch00-acceptance/runtime-attempt2-visible-gate-pass.jsonl`、`official-wsl-gui-verify.json`、`FINAL_BATCH00_PARALLEL_TASKS_STATUS.md`。

---

## 10. 结束状态

施工已按授权完成两项攻坚的诊断与（仅 V2 范围的）合法修复。本报告提交后停止，等待总控裁决。不承诺后续交付时间。
