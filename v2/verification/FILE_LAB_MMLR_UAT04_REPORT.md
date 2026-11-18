# FILE-LAB-MMLR-UAT04 Windows 可见任务链验收报告

## 结论摘要

- 产品基线：`57171a95779f7b779047dc07831b4af10d1df1f3`
- 任务书：`324826dcf4e9024eda7e3e817ec925f5f3111c93`
- 分支：`v2-file-lab-mmlr-uat04`
- 本批仅使用临时隔离 SQLite 和合成目录；没有访问正式用户目录、正式数据库，没有实际重命名、授权执行或启动被管理的外部应用。
- 已在两个真实可见 Qt Quick 窗口中完成文件实验任务链。900×650 运行的首页截图早于首页说明修正；1366×768 首页截图在修正后。最后的空详情 QML 文案修正是在两次可见操作后完成，只有自动化 QML 回归验证，修正后可见窗口重拍为 `NOT_RUN`。
- Windows 桌面可见运行已证实；当前系统身份无法独立确认为 Windows 11：注册表报告 `Windows 10 Pro`、`26H2`、build `26300.9818`，CIM 查询被环境拒绝。不得把系统身份标记为已完全核实。

## 范围与真实启动

使用已有 `.venv-win11-uat`（Python 3.12.4、PySide6 6.8.3、Qt 6.8.3），通过 PowerShell 启动可见窗口采集器；采集器调用真实 `v2/app/main.py` 主程序，不采用 offscreen。启动器清除 `QT_QPA_PLATFORM`、`QT_QUICK_BACKEND` 和 `PYTHONUTF8`，并将临时根目录置于证据目录内。

```powershell
$env:UAT_LABEL = '900x650'
$env:UAT_WINDOW_SIZE = '900x650'
& 'D:\codex\zhangdeng-v2-win11-uat01\.venv-win11-uat\Scripts\python.exe' 'v2\verification\file-lab-mmlr-uat04-evidence\launch_file_lab_uat.py'
```

第二次运行将两个环境变量改为 `1366x768`，使用同一解释器和启动器。启动器为实际应用传入的参数是：

```text
v2/app/main.py --dev-isolated-db --dev-file-lab
```

物理桌面指标：屏幕 API 报告 1920×1080；窗口 DPI 为 120（125% 缩放）。Qt 逻辑尺寸分别是 900×650、1366×768；Win32 `GetClientRect` 读到 1125×813、1708×960（受 125% 缩放影响）。这些 Win32 数据是客户区测量值，不等于指定 Qt 逻辑尺寸或截图外框尺寸。物理显示器面板分辨率 `UNKNOWN`。

## 可见任务链结果

| 验收点 | 900×650 | 1366×768 | 说明 |
|---|---|---|---|
| 启动首页、进入文件工具 | PASS | PASS | 有真实窗口截图与运行事件 |
| 选择合成授权目录并搜索 | PASS | PASS | 5 个文件扫描，4 个匹配；无拒绝、受限或错误 |
| 选择文件、预览及冲突检查 | PASS | PASS | 两项选择；`alpha.txt` 与已有目标冲突，`beta.md` 可预览；冲突 1、未纳入 1、计划项 1 |
| 显式取消并核验 | PASS | PASS | 调用现有 V1 预览取消与核验接口；计划为已取消，条目未尝试；没有执行重命名 |
| 搜索与取消任务历史详情 | PASS | PASS | 分别选择搜索任务与已取消预览任务，任务/计划状态与数量有对应证据 |
| 修改条件、关闭详情、切页再返回 | PASS | PASS | 搜索条件变更后旧详情清除；切到首页并返回文件页后无旧详情残留 |
| 两种尺寸下滚动与关键操作可达 | PARTIAL | PASS | 窄窗口需纵向滚动；截图可达主要区域。未形成逐控件覆盖的完整可达性清单 |
| 文件名称、大小、SHA-256、修改时间前后核对 | PASS | PASS | 每次 38 个合成文件，完整文件事实 JSON 前后相同 |
| 历史浏览不写库 | PARTIAL | PARTIAL | 900 共 20 次、19 次独立 SQLite 快照相同；1366 共 21 次、20 次相同。各有一次 `clear_selection` 快照与其他连接写入重叠，涉及任务事件、协调决策及权限审计，应用连接 `total_changes` 保持 68→68。无法仅凭该重叠观察断言该操作写库或完全只读；其余稳定读取相同 |
| 正常关闭、进程与临时资源释放 | PASS | PASS | 两次进程退出码 0；隔离数据库、合成目录和根临时目录均确认移除 |
| Windows 11 系统身份独立确认 | PARTIAL | PARTIAL | 注册表 ProductName 与 build 信息不一致表述，CIM 查询 BLOCKED；真实可见 Windows 桌面操作本身已完成 |

合成文件与独立 SQLite 计数明细见证据目录中的 `file-facts-*-before/after.json`、`database-facts-*-after-actions.json`、`runtime-events-*.jsonl` 和 `integrity-summary.json`。每个可见会话最终数据库计数：tasks=2、task_events=9、file_operation_plans=1、file_operation_items=1、permission_audit=22。历史列表查看本身未创建新的历史任务；独立快照有上述一次并发重叠，故保持 PARTIAL。

## 键盘、焦点和交互

- Tab、Shift+Tab：PASS（焦点环及 Qt `activeFocusItemChanged` 事件可见/可记录）。该证据描述 Qt Quick 焦点，不代表 Windows 原生焦点树。
- 在文件搜索输入框按 Enter 执行搜索：PASS。
- Ctrl+K 打开命令导航、Esc 关闭并返回来源焦点：PASS。
- Ctrl+K 在 FILE-LAB 搜索“合成”并选择结果：NOT_RUN（此模式没有匹配结果，未发生选择）；返回后焦点恢复有记录。
- 对导航项按 Space 可激活；按 Enter 未激活：PARTIAL，作为键盘一致性缺口保留，不扩大为未经验证的系统键盘结论。
- 鼠标和滚动：PASS（任务链中实际使用）。

## 本批最小修正与 RED→GREEN

1. 首页“文件工具”说明在 FILE-LAB 功能启用时原先仍说“尚未接入”。`HomePage.qml` 现只在 `isolated_filelab` 且 `fileSearch.enabled` 时显示“临时实验可用”；演示、工作空间、计划实验或 bridge 未启用时仍显示“尚未接入”。跨模式测试覆盖 8 组组合。`RED-home-entry.log`、`GREEN-home-entry-final.log` 保存修复前后结果。1366 首页截图为修复后，900 首页截图为修复前。
2. 可见运行控制台发现文件历史空详情的 `Label.text` 将 `undefined` 赋给 `QString`。新增 Qt QML 警告回归测试复现，再把空详情绑定改为安全空字符串。`RED-empty-history-detail.log`、`GREEN-empty-history-detail.log` 保存 RED/GREEN。该修正后的完整可见窗口重跑 `NOT_RUN`；自动化 QML 测试通过，之前的可见控制台警告作为修复前证据保留。

本轮未改变页面布局、配色路线或文件权限；未开放重命名执行。本地 Git checkout 元数据仍停在 FILE-HISTORY01 分支，但通过远端 tree/blob 核对确认 51 个 V2 Python/QML/JSON 源文件中，除本批授权的 4 个改动外，其余 47 个内容与任务书远端树一致（按 GitHub 源码 blob 规范化 Windows 换行复核）。另 6 个工作树文件与旧本地索引不同，但其规范化内容逐一匹配任务书基线 blob，已经存在于远端父树，未作为本批文件重复提交。详见 `source-baseline-match.txt`。V1 未改。

## MMLR 四层验收

- **Model — PASS（受限范围）**：使用 V1 授权复核、搜索、重命名预览、取消核验与任务历史；对象与任务关联可追溯；无真实执行。历史只读判断受一次独立快照并发写入重叠，故该子项为 PARTIAL。
- **Material — PARTIAL**：两个尺寸完成可见任务链，主要内容可达，900×650 需要滚动；未改变视觉路线。Qt 逻辑尺寸与 DPI 缩放后的 Win32 客户区区别已经记录。
- **Lighting — PARTIAL**：冲突、取消、未尝试和历史状态有明确反馈，改变条件与切页清除了旧详情。键盘导航项 Enter 未激活；空详情警告修复后没有重拍可见窗口。
- **Rendering — PARTIAL**：有真实可见窗口、截图、DPI、Qt 焦点与进程/临时资源记录；Windows 11 身份未独立确认，且空详情修复后可见重验 `NOT_RUN`。

## 自动化与回归

| 检查 | 结果 |
|---|---|
| V2 全量 `unittest` | 213 项：212 PASS，1 SKIP，退出码 0；既有 195 项基线未减少 |
| 文件相关 V2 定向测试 | 80 项：79 PASS，1 SKIP，退出码 0 |
| V1 快捷命令回归 | 19/19 PASS |
| V1 V03C 回归 | 32/32 PASS |
| V1 V04C 回归 | 31/31 PASS |
| V09 回归 | 80 项：50 PASS，30 平台 SKIP，退出码 0 |
| `compileall -q v2/app` | PASS，退出码 0 |
| 本批四个授权文件 `git diff --check` | PASS，退出码 0 |
| 整个旧工作区 `git diff --check` | FAIL（本地索引仍基于旧分支；与远端基线内容比较时 4 个既有 V2 文件报告 EOF 空行，详见 `diff-check-worktree-aligned-final.log`。本批四文件检查 PASS，且远端对比仅有授权内容差异） |

V1/V09 首次日志中存在模块路径配置错误的尝试，后续使用正确模块根目录重新运行并取得上表结果。原始失败日志保留，不能用其冒充产品缺陷或通过结果。自动化环境使用 `unittest`；未安装依赖。

## 证据索引

目录：`v2/verification/file-lab-mmlr-uat04-evidence/`

- `SCREENSHOT_MANIFEST.md`：22 张真实应用截图的内容说明、JPEG 像素尺寸、字节数和 SHA-256。
- `screenshot-900x650-*.jpg`、`screenshot-1366x768-*.jpg`：两种窗口尺寸的首页、文件工具、搜索、选中文件、冲突预览、取消、历史详情及清除详情状态；另有键盘焦点截图。截图只取实验应用画面。
- `runtime-events-900x650.jsonl`、`runtime-events-1366x768.jsonl`、`runtime-events-keyboard.jsonl`：实际启动参数、窗口/DPI、Qt 焦点、交互摘要、数据库观察、资源清理和退出码。
- `file-facts-*`：合成目录前后文件事实；`database-facts-*` 与 `integrity-summary.json`：SQLite 独立观察及汇总。
- `console-1366x768.log`、`console-keyboard.log`：空详情绑定修正前的真实可见窗口日志；`console-900x650.log` 为空日志。
- `RED-*.log` / `GREEN-*.log`：两个最小修正的失败复现与修复后证据。
- `v2-full-aligned-final.log`、`file-targeted-final.log`、`v1-final-*.log`、`v09-final.log`、`compileall-aligned-final.log`、`diff-check-intended-aligned-final.log`、`diff-check-worktree-aligned-final.log`、`source-baseline-match.txt`：最终回归与源码基线证据。
- 日志已脱敏本机工作目录与 Python 用户目录。隐私复核摘要在 `privacy-scan.txt`。

## 遗留状态与边界

| 项目 | 状态 |
|---|---|
| 真实文件重命名、真实目录与用户数据库 | NOT_RUN（本批禁止） |
| Ctrl+K 结果选择与完整搜索返回焦点流程 | NOT_RUN / PARTIAL（FILE-LAB 中无匹配项；不借用其他实验模式测试结果） |
| 导航项 Enter 激活一致性 | PARTIAL（Space 可用，Enter 未激活） |
| 空详情绑定修正后的真实可见窗口复验 | NOT_RUN |
| Windows 11 系统身份独立确认 | PARTIAL / UNKNOWN |
| 历史浏览完全只读的独立数据库证明 | PARTIAL（一次快照与其他连接写入重叠） |
| V03B 八项原生重命名执行失败 | UNRESOLVED，保持不变 |
| FILE-CORE03 | LOCKED，保持不变 |
| UAT03 遗留交互项目 | 仍按既有报告独立保留；本批未重复或替代验收 |
| Git 原生远端 fetch/clone | BLOCKED（已知该环境对 `github.com` DNS 解析失败；本批分支/对象经 GitHub API 校验与更新。API 对象验证不等价于 Git 原生干净检出） |

没有合并、发布、提权、安装系统工具或开始后续批次。本报告和证据只描述本批实际执行范围，不构成 V2 全产品验收或架构裁决。

> 本文件不可能自引用包含自身的最终 Git commit SHA；本批源代码/证据提交 SHA 与更新报告的最终远端 HEAD SHA 将在交付回复中分别列出。远端提交链必须以 GitHub API 读取结果为准。