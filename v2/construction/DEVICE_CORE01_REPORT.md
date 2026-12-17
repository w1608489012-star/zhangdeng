# DEVICE-CORE01｜设备监测与设备档案首切片报告

## 施工范围与基线

- 仓库：`w1608489012-star/zhangdeng`
- 远端施工分支：`v2-device-core01`
- 产品基线：`d52fa5b0758174f4b343fe1fa7cd9a82b98c43d2`
- 任务书提交/本轮代码父提交：`c41344a1b1b07a9156c205ff720867fea93f96c3`
- 最终远端提交完整 SHA：随本报告提交后的交付消息报告；报告不能包含其自身 Git 对象 SHA。

本批新增 V2 设备监测适配层和可见页面，复用 V1 `sampler`、`MonitorController`、`DeviceProfileService`、`LocalStore` 与 `MonitorConfig`。没有修改 V1 `main`、`src/` 或 V1 测试。运行参数是 `--dev-isolated-db --dev-device-lab`；该模式不自动采集，采样与档案刷新均需用户显式触发，数据只写入会话临时 SQLite。

本地 Git 原生 `fetch/clone` 因 `github.com` 域名解析失败未完成。任务书、基线代码和当前远端分支经已连接的 GitHub API 读取；本批远端树以 `c41344a1…` 为基树提交。最终提交只包含本报告列出的设备功能、测试、证据和覆盖台账，不包含隔离副本中相对于较旧本地 HEAD 的其他文件差异。**这不等于原生远端 clone 验证通过。**

## 实际完成范围

1. 新增 `DeviceMonitorSession`，用一个 V1 `LocalStore` 连接承载采样和设备档案；由 V1 `MonitorController` 管理开始、暂停、采样记录和生命周期。只有显式操作后才创建 session、打开隔离数据库或读取硬件。
2. 新增应用级 `DeviceMonitorBridge`，复用单个前台 `QTimer`，默认每 10 秒一次；暂停时停止采样，恢复时复用同一计时器和 session。异常时停止定时器并保留明确错误，缺失指标显示“不可用/未知”，不补零。
3. 新增“设备与档案”QML 页面：监测状态、CPU/内存/供电、采样时间、不可用原因、采样次数与耗时；设备档案只读显示自动来源和记录时间，并排除人工目标型号。首页可查看当前设备状态并进入设备页。
4. 新增 `--dev-device-lab` 参数，要求 `--dev-isolated-db`，与文件实验及计划实验互斥。默认演示及其它会话没有硬件采样器调用。
5. 更新 43 项 UI 矩阵、跨模块功能台账和缺口路线图。矩阵第 7 项及首页第 15 项反映本批增量；趋势、健康记录和健康确认仍保持未施工。

## RED → GREEN 与自动化验证

| 项目 | 结果 | 证据 |
|---|---|---|
| RED：在任务书基线 `c41344a1…` 的原始 `main.py` 上执行新增模式测试 | 2 项按预期失败，错误为 `resolve_session_mode() got an unexpected keyword argument 'device_lab'`；另 1 项既有模式检查通过 | [10-red-baseline-mode.log](../verification/device_core01/evidence/10-red-baseline-mode.log) |
| GREEN：设备模式、session/采样生命周期与 Qt 页面定向测试 | 10 passed | [11-green-targeted.log](../verification/device_core01/evidence/11-green-targeted.log) |
| V2 全量 | 222 passed，1 skipped（Windows 符号链接策略跳过） | [12-v2-full-final.log](../verification/device_core01/evidence/12-v2-full-final.log) |
| 相关 V1 回归 | 107 passed，覆盖 V1 快捷命令、V03C/V04C、设备族及监测轮询相关测试 | [16-v1-regressions.log](../verification/device_core01/evidence/16-v1-regressions.log) |
| `compileall` | PASS | [14-static-checks-final.log](../verification/device_core01/evidence/14-static-checks-final.log) |
| taskbook 相关文件的 `git diff --check` | PASS；完整本地差异检查另见限制说明 | [14-static-checks-final.log](../verification/device_core01/evidence/14-static-checks-final.log) |

本地测试解释器为现有 Python 3.12.4 / PySide6 6.8.3 venv。该 venv 没有 pytest；没有安装依赖。回归通过给解释器加入机器上既有 pytest 路径完成。完整工作区来自较旧本地 HEAD，且包含用于还原远端基线的源文件覆盖；全量 `git diff --check` 曾报告这些非本批覆盖文件的 EOF 空行。它们没有进入本批远端提交；本批文件的定向检查通过。

可复现命令见 [17-test-commands.md](../verification/device_core01/evidence/17-test-commands.md)。

## Windows 可见操作记录

### 环境与窗口

- 实际可见窗口标题：`掌灯 V2 · UI施工候选`；启动参数：`--dev-isolated-db --dev-device-lab`。
- 运行时没有设置 `QT_QPA_PLATFORM=offscreen`、`QT_QUICK_BACKEND=software` 或 `PYTHONUTF8`。真实窗口截图由 Windows 桌面捕获；离屏 QML 测试只计为程序性测试。
- 主显示器读数：1536×864；系统 DPI：96（100%）。没有更改系统 DPI。
- 页面默认 QML 窗口设定为 1366×820；截图边界为 1368×851（含窗口边框）。该尺寸为实际可见窗口记录，不是指定验收尺寸。
- V1 平台来源在档案中报告操作系统为 Windows 11；Windows 注册表 `ProductName` 报告 `Windows 10 Pro`、版本标签 `26H2`、构建 `26300.9818`。CIM 查询受当前命令环境限制而失败。两种系统标识没有在本批进一步裁定，故操作系统版本来源标记为 **PARTIAL**，不把冲突证据隐藏。

### 可见操作状态

| 操作 | 状态 | 事实记录 |
|---|---|---|
| 窗口启动、首页显示、进入设备页 | PASS | 捕获首页、设备页和侧栏“设备监测实验”状态；默认未采样。 |
| 显式开始 | PASS | 状态进入等待首个样本，约 10 秒后取得本机只读样本。 |
| 实际采样 | PASS | 当前实验会话累计写入 7 条样本；最终暂停显示最近样本时间。CPU、内存、物理内存、供电来自 V1 sampler。样本执行耗时观测约 6.2–17.2 ms。 |
| 暂停及停止新增 | PASS | 暂停后页面明确提示不会继续新增样本；程序性生命周期测试同时核对数据库行数不增长。 |
| 恢复 | PASS | 同一会话恢复后样本数增加，暂停再次停止计数；应用桥只有一个计时器，单元测试确认恢复未创建第二个 timer。 |
| 刷新设备档案 | PASS | 实际读取并保存 6 项自动来源事实，来源与 UTC 时间随记录显示；再次刷新无变化时报告保留既有记录。报告不记录机器型号或原始事实值。 |
| 首页状态联动及返回设备页 | PASS | 首页摘要显示暂停状态、最近采样时间及 CPU/内存概要，并提供设备页入口。 |
| 正常关闭与隔离资源清理 | PASS | 点击窗口关闭后目标窗口消失；前台运行会话退出码 0；工作空间临时目录前缀未留下目录。 |
| 900×650 可见窗口 | BLOCKED | 当前桌面控制接口没有可靠的原生窗口尺寸设置方法；尝试边框拖动/系统菜单未能形成可验证的目标尺寸截图。 |
| 1366×768 可见窗口 | BLOCKED | 同上；没有把离屏测试或截图缩放作为可见验收。 |
| 应用进程 CPU/RSS 实测 | BLOCKED | 采样耗时可见；本机命令会话无法枚举 CUA 桌面进程，`tasklist` 查询失败。未把全机 CPU/内存读数误报为应用进程占用。 |
| CPU 频率指标 | PARTIAL | V1 sampler 返回不可用，状态码 `0xC0000BC8`；原因未确认，界面保持“不可用”，不猜测、不填值。 |

截图只包含实验应用画面。`01`–`08` 见 [截图清单](../verification/device_core01/evidence/SCREENSHOT_MANIFEST.md)。包含真实系统样本的截图记录动态 CPU/内存读数；设备制造商和型号事实没有放入报告或截图附件。

## MMLR 结果

- **Model — PASS（本批范围）**：设备数据由 V1 sampler 与 MonitorController 产生；隔离 LocalStore 保存采样和自动档案；开始、暂停、恢复、关闭生命周期与未知/异常状态有自动化覆盖。真实 CPU 频率不可用已保留。
- **Material — PARTIAL**：设备页使用现有浅色令牌、`SectionCard`、`StatusNotice` 和共享布局；真实窗口默认尺寸可读。900×650 与 1366×768 没有可见证据，窄窗适配仍待验证。
- **Lighting — PASS（本批状态反馈范围）**：等待、监测、暂停、异常、来源、时间及不可用状态清晰区分；首页状态摘要与设备页一致。未把 CPU 采样当健康诊断。
- **Rendering — PARTIAL**：确实打开了 Windows 桌面可见窗口并完成首页/设备页、开始/暂停/恢复、档案刷新和关闭；两种任务书目标尺寸及应用进程资源读数 BLOCKED。

## 安全边界与未完成项

- 设备数据仅通过显式本机只读 API 读取；业务落点为临时隔离 SQLite。未使用个人文件、正式数据库、网络、程序启动、诊断、真实文件操作或重命名。
- 没有修改或合并 V1。V03B 八项原生执行失败继续为 `UNRESOLVED`；FILE-CORE03 继续 `LOCKED`。UAT03/UAT04 未完成项目仍保留原状态；独立 SETTINGS-PREF01 分支未合并。
- 本批没有实现趋势分析、故障/健康记录、健康确认、后台驻留或系统级权限；首页不把这些能力标记为已启用。
- 真实可见窗口验收是一个尺寸的 PARTIAL 结果，不表示完整页面产品验收。指定尺寸、键盘焦点全链路及完整健康功能尚待后续授权任务。

## 证据文件

- RED/GREEN、V2/V1 回归、静态检查和环境限制：`v2/verification/device_core01/evidence/`。
- 可见窗口截图及截图 SHA-256：`v2/verification/device_core01/evidence/`。
- 本轮修改的 43 UI 覆盖矩阵、跨模块功能台账、缺口与路线图：`v2/verification/V2_COVERAGE01_43_UI_MATRIX.md`、`v2/verification/V2_COVERAGE01_FUNCTION_LEDGER.md`、`v2/verification/V2_COVERAGE01_GAPS_AND_MMLR_ROADMAP.md`。
