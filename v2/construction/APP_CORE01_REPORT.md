# APP-CORE01｜应用登记与权限管理施工报告

日期：2026-11-19；仓库：`w1608489012-star/zhangdeng`；施工分支：`v2-app-core01`；任务书：`v2/construction/APP_CORE01_TASK_20261119.md` @ `8240e7a5c8f96bafd5b2ea35fd73c3f34748ab15`；产品基线：`fbbda61f404092098375270feca1ce9abe6ec092`；任务书提交父项为产品基线，tree 为 `d0d774a5ee3b2ccf0bcd482b442deee0d259b347`。

状态摘要：隔离应用登记/目标授权程序功能已完成；人工可见 GUI 未获许可，状态 `NOT_RUN`。本报告只覆盖 APP-CORE01，不启动 APP-CORE02。

## 1. 分支、基线与源码完整性

- 开工时从 GitHub API 读取 `refs/heads/v2-app-core01`，实际 HEAD 为任务书提交 `8240e7a5c8f96bafd5b2ea35fd73c3f34748ab15`，父项为指定产品基线；无漂移。
- 当前执行目录是从已核对的产品基线 API 源码快照建立的隔离工作副本，不冒充 Git 原生 clone/fetch。此前环境中的原生 Git 检出受本地进程/凭据通道限制；本批未重复失败操作。GitHub API branch、commit、tree、任务文件均已实读。
- 远端交付使用任务书提交的远端 tree 作为基树，以非强制、带预期 SHA 校验的分支更新提交本批文件；推送后将重新读取 ref、commit/tree 和全部新增/修改文件 blob。实现源码提交和包含报告/覆盖台账的最终文档提交均记录在交付消息；本报告提交后的最终 ref SHA 以交付消息中的 GitHub 回读值为准（Git commit 无法把自己的最终 SHA 内嵌到自身 blob）。
- 本地源码与合成夹具均在本地 Windows 11 隔离副本及临时数据库运行。V1 `main`、`src/` 和 V1 原测试均未修改；无正式数据库、用户目录、网络业务、系统应用扫描、文件选择器、启动器或外部进程调用。

## 2. 实际完成的功能

新增独立应用领域适配器、Qt Bridge 和“应用与权限”页面；没有向 ShellBridge 堆叠应用代理属性。新增显式 `--dev-app-lab`，必须同时指定 `--dev-isolated-db`，并与工作空间计划、文件及设备实验互斥。默认演示及其他会话使用禁用 Bridge，不读取或变更应用状态。

实验只在 V2 隔离根内生成四个不可运行的标记 `.exe`：两个同名不同目录目标、一个不同名目标、一个预置已登记且停用目标。固定相对位置区分同名项目，界面和 QML 不接收宿主绝对路径、完整目标 ID、文件身份原值或审计 JSON。

复用 V1 `ApplicationRegistry`/`inspect_executable`、`TaskService.register_application()`、`TaskService.set_application_enabled()`、`PermissionService.check_application_launch()`、`SkillRegistry` 与共享 `LocalStore`；新适配器不创建新业务 schema、不拥有或关闭共享 LocalStore。V1 登记契约会同时启用目标并写入 `app.launch / application.launch` grant，因此页面将该副作用放在只读预览中明确说明，用户确认后才调用 V1 服务。取消、仅浏览、刷新不产生业务写入。停用与重新启用也各有独立确认，并从隔离库核对目标、grant 和精确审计记录；未创建启动任务。

状态分开呈现：登记状态、目标 grant、全局 `app.launch` 技能状态、文件身份核验、V1 只读权限门结果及本批实际启动锁。没有展示可触发的批准、启动、窗口激活或外部程序入口。权限检查通过也不代表应用可执行。

身份和确认边界包括：固定白名单与隔离根逐级检查；拒绝路径越界、非 `.exe`、非普通文件、重解析点/符号链接、硬链接与身份变化；Windows 通过只读句柄检查文件身份并持有到 V1 身份检查/授权操作结束。确认 token 绑定目标、操作、页面代次及目标/grant/技能/audit 状态指纹，有效期 120 秒；刷新、离页、身份替换、外部状态变化、过期或重复确认会使旧 token 失效。授权事实矛盾、缺失、重复目标不会被“重新登记”静默修复；本轮新增守卫拒绝在目标/grant 不一致时生成登记预览。

登记/撤权/启用的写入结果使用操作前后数据库事实、任务数量、精确授权审计核验。预提交失败确认无变化；V1 提交后通知异常时以读回证明已提交且禁止重试；结果不确定时不自动重试。相关历史最多显示最近 20 条，SQL 绑定目标/技能/权限/操作并限制在最近 1000 个 audit ID，界面不展示路径、完整 ID、原始异常或 `details_json`。

## 3. RED → GREEN 与缺陷处理

1. 新增应用实验模式 RED：`test_app_lab_has_a_separate_explicit_isolated_session_mode` 在实现前失败，错误为 `resolve_session_mode()` 不接受 `app_lab`。加入互斥模式、CLI 参数及独立 Bridge 后通过。
2. 全量回归先发现默认 `main` 导入路径会因顶层应用 Bridge 导入 V1 适配器而触发未连接 `super_brain`。将 adapter 类型依赖移至 `TYPE_CHECKING`，隔离默认导入，后续 V2 全量通过。
3. 状态审查新增授权矛盾 RED：在合成库中构造 `target.enabled=False`、`grant.enabled=True`，断言“重新登记预览”必须拒绝。修复前 `prepare_action(..., "register")` 返回 `True`；加入冲突守卫后同一测试 GREEN。RED/GREEN 日志为 `v2/verification/evidence/APP_CORE01_RED_permission_conflict.log` 与 `APP_CORE01_GREEN_permission_conflict.log`。
4. 一次既有文件搜索 QML 点击用例出现一次未选中第二项的时序失败；该用例单独立即重跑通过，随后串行 V2 全量复跑通过。两次首轮失败均保留日志，不更改文件搜索测试或行为来掩盖结果。

## 4. 自动化与程序性验收

环境：Windows 11 10.0.26300；Python 3.12.4；PySide6 6.8.3。测试使用现有 `.venv-win11-uat`，没有安装依赖、系统级工具或提权。

| 检查 | 实际结果 | 证据 |
|---|---:|---|
| V2 基线（DEVICE-CORE-CLOSURE01 报告记录） | 292 PASS / 4 SKIP | `v2/construction/DEVICE_CORE_CLOSURE01_REPORT.md`；基线证据未改写 |
| APP-CORE01 定向 | 17 PASS / 2 SKIP | `APP_CORE01_TARGETED_FINAL.log` |
| V2 全量最终串行复跑 | 309 PASS / 6 SKIP，132.56 秒，exit 0 | `APP_CORE01_V2_FULL_FINAL2.log`、`APP_CORE01_V2_FULL_FINAL2_EXIT.txt` |
| 相关 V1 回归（13 个指定模块） | 242 PASS / 1 SKIP，42.16 秒，exit 0 | `APP_CORE01_V1_RELATED_FINAL_UTF8.log`；首次捕获的 241/2 与差异原因见 `APP_CORE01_V1_RELATED_ATTEMPTS.txt` |
| V09 回归 | 50 PASS / 30 SKIP，0.211 秒，exit 0 | `APP_CORE01_V09_FINAL.log`；跳过项为既有 POSIX-only 文件/崩溃实验及本机不适用检查 |
| Python 编译 | `compileall -q v2/app` exit 0 | `APP_CORE01_COMPILEALL.log` |
| 改动空白检查 | `git diff --cached --check` exit 0 | `APP_CORE01_DIFF_CHECK_FINAL.log` |
| 43 UI 稳定 ID | 保持 43 项且 ID 唯一，编号 1–43 未变 | 最终台账核验记录在 `APP_CORE01_UI_ID_CHECK.log` |

V2 六项 skip 分别为合成硬链接/符号链接夹具两项、设备文件硬链接/符号链接/目录符号链接三项及 FILE-LAB 符号链接夹具一项；当前 Windows 策略拒绝创建相应夹具。适配器遇链接仍 fail-closed；但这不能抵扣真实链接样本验收。V1 本批最终的一项 skip 是真实 Tk 窗口用例，当前 Python 安装缺少 `auto.tcl`；首轮另有 Tk 脚本缺失而多跳过一项，见差异记录。V09 的 30 项 skip 与 POSIX-only 条件一致。

APP 定向覆盖：默认禁用与互斥模式、合成同名区分、目标/权限读取及脱敏、取消零写入、V1 登记/撤权/启用及审计、过期与身份替换、外部 grant/skill 状态漂移、权限矛盾阻断、预提交失败和提交后通知异常、重复确认、旧文件身份下安全撤权、离页 token 失效、App.qml 离屏装配/两种逻辑尺寸属性、关闭清理及无启动/批准/任务创建。自动化证据只能证明隔离程序路径，不是可见 GUI 验收。

## 5. MMLR 与人工 GUI 状态

- **Model：PASS（隔离程序范围）。** V1 事实服务复用、完整合成身份/目标授权绑定、状态矛盾阻断、事务后读回、有限审计查询和默认模式隔离均有自动化证据。两种链接夹具受 Windows 策略限制而 `SKIP`，所以链接防护没有真实对应链接样本覆盖。
- **Material：PARTIAL。** 新页面复用微光令牌和公共布局，加入同名位置、状态详情、有限历史和确认弹窗。QML 引擎成功装载并可在离屏测试设置 900×650/1366×768 的逻辑尺寸；没有观察真实屏幕的裁切、DPI 或布局质量。
- **Lighting：PARTIAL。** 自动化核对副作用提示、确认/取消、冲突/未知与执行锁文案；真实鼠标、键盘焦点、按钮层级和用户理解尚未观察。
- **Rendering：NOT_RUN（当前用户授权边界）。** 用户先前中止桌面控制；本轮未启动真实可见窗口、未截取真实窗口截图、未测屏幕 DPI/物理显示器尺寸/窗口关闭的真实进程退出。`QT_QPA_PLATFORM=offscreen` 及 QML 自动化不算可见验收。截图清单：本轮无截图。

若后续由用户自行进行隔离手动检查，可在仓库根目录使用现有虚拟环境运行：

```powershell
$repo = (Resolve-Path .).Path
$python = "D:\codex\zhangdeng-v2-win11-uat01\.venv-win11-uat\Scripts\python.exe"
$env:PYTHONPATH = "$repo\src;$repo\v2\app"
& $python "$repo\v2\app\main.py" --dev-isolated-db --dev-app-lab --dev-window-size 900x650
```

再以 `1366x768` 替换尺寸重开另一临时会话。核对首页/应用与权限页面、两个同名合成目标位置、登记预览后取消的零写入、显式登记后的目标 grant 与 V1 只读检查、停用/启用确认、历史内容及退出。不要尝试启动样例目标或打开真实应用。

## 6. 覆盖台账、长期责任与变更路径

更新但不重编号的文件：

- `v2/verification/V2_COVERAGE01_43_UI_MATRIX.md`：仅更新稳定 ID 32/33 的应用子集和 ID 35 的应用授权历史子集；仍恰好 43 行。通用技能/应用/任务中心仍为部分实现。
- `v2/verification/V2_COVERAGE01_FUNCTION_LEDGER.md`：增加本批 V1 复用、安全状态、自动化证据及未完成边界。
- `v2/verification/V2_COVERAGE01_GAPS_AND_MMLR_ROADMAP.md`：更新应用登记覆盖及 MMLR/后续缺口，不授权下一批。

本批源码/测试：

- 新增 `v2/app/domain/application_catalog.py`、`v2/app/application_catalog_bridge.py`、`v2/app/qml/pages/AppsPage.qml`、`v2/app/tests/test_app_core01.py`。
- 修改 `v2/app/main.py`、`v2/app/shell_bridge.py`、`v2/app/qml/App.qml`。
- 测试与 RED/GREEN 证据位于 `v2/verification/evidence/APP_CORE01_*.log`、对应 exit 记录及尝试汇总；绝对临时工作区和 Python 安装路径已脱敏。
- V1 文件无差异：不修改 V1 `main`、`src/`、V1 tests；无数据库迁移或正式数据接入。

长期事项保持原状态：设备体系安全与集成治理、AUDIT-01 CD-05/PR-01~04/DG-01、UAT03/04 未完成界面检查均未销账；V03B 八项原生重命名失败 `UNRESOLVED`；FILE-CORE03 `LOCKED`。A/B/C/R 视觉方向未裁决。

## 7. 远端提交与残余风险

实现源码、测试与测试证据提交：`d16c28f9b5a47c2b6fe8c1bfa71a83f78ec8d490`（tree `e00127c9ca5351ca0a84f557ba0fb7eb7d6fbc2b`，父项为任务书提交）。GitHub API 已回读确认该提交成为分支 HEAD。三份覆盖台账、本报告和最终 diff-check 记录将作为该源码提交的后续文档提交推送；其完整 SHA 将在最终分支 ref 回读后由交付消息报告。未强推、未合并、未发布。远端回读结果中若缺少任何核心源码 blob，交付即不完整并应停止宣称完成。

残余风险：当前未有可见窗口验收；Windows 下真实重解析点/链接夹具未能创建；V1 文件 identity 本身不是签名或恶意软件信任证明；`app.launch` 技能能力仍由 V1 目录维护且本批不提供技能编辑；目标 grant 与应用登记是 V1 同一登记副作用，但实际启动始终锁定；本批有限审计不是通用任务/权限历史。V2 仍处于候选阶段，不冻结正式架构。

交付后停止，等待总控审核；不进入 APP-CORE02、不合并、不发布、不启动 V3。
