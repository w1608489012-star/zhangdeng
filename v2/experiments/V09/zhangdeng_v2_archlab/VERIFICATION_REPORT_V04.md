# 《掌灯》V2｜V04 持久化审计与硬退出恢复实验报告

**日期：2026-11-09**  
**性质：独立技术研究；非正式产品实现；未批准架构；未修改 V1 / GitHub / 用户数据。**

## 1. 本轮解决的问题

V03 已在 Linux/POSIX 临时目录真实执行过实验性文件重命名，但仅使用内存 `audit` 列表：如果执行进程异常退出，内存审计无法供新进程确认各项目的执行结果。这是关键的恢复语义缺口。

V04 新增 `tools/durable_journal_spike.py`，在**自动创建且带随机标记的 POSIX 临时目录**内使用 SQLite 创建实验性持久化审计：

- 计划生成、摘要绑定、审批、运行和逐项开始/结束都有数据库提交点；
- 在真实文件副作用前，先以 SQLite `BEGIN IMMEDIATE` 写入并提交 `item_started`；
- 执行结果经确认后，才在同一事务内持久化 `succeeded` / `failed` / `unknown` 与审计事件；
- 如果某项结果 `unknown`，状态机立即转 `stopping_unknown`，禁止启动后续项；
- 进程异常退出后，新进程重新打开 SQLite，原已记录成功的项目保留为 `succeeded`，有 `started` 但没有终结结果的项目保守标为 `unknown`，尚未启动的项目标为 `not_attempted`；
- 恢复流程**只更新审计，不执行文件命令、不重复申请授权、不自动重试**；恢复重复调用不新增多余事件；
- 两个连接不能重复把同一审批计划领取为正在运行。

这不是数据库与文件系统之间的原子事务。SQLite 记录 `started` 与实际文件修改之间依然有故障窗口；正因如此，状态必须保守地保持 `unknown`。

## 2. 实际运行证据

当前运行环境：Linux x86_64，Python 3.13，Node 22，Chromium / Playwright。**没有 Windows、PySide6、.NET SDK、Rust/Cargo。**

| 项目 | V04 实测 | 证据文件 |
|---|---|---|
| Python自动测试 | **47/47 PASS**（V03：30） | `evidence/python_unittest_v04.log` |
| Python/TypeScript合同 | **14/14语义相同** | `evidence/cross_language_parity_v04.log` |
| Chromium 前端回归 | PASS，且没有页面异常 | `evidence/browser_frontend_v04.log` |
| TypeScript测试桩类型检查 | PASS | `evidence/typescript_typecheck_stub_v04.log` |
| POSIX硬退出SQLite恢复 | 三场景按预期 | `evidence/posix_durable_journal_v04.json` |
| SQLite `integrity_check` | 三场景均为 `ok` | 同上 |
| Qt Quick原生GUI | **NOT RUN** | 当前缺PySide6/桌面会话 |
| WinUI 3 C# GUI与合同编译 | **NOT RUN** | 当前缺Windows/.NET |
| Tauri Rust/WebView2原生运行 | **NOT RUN** | 当前缺Rust/Cargo/Windows |
| Windows 11 / NTFS / junction | **NOT RUN** | 不可把POSIX实验当作Windows验收 |
| V1 schema v12迁移与真实业务 | **NOT RUN** | 没有读取V1数据 |

## 3. 三个真实进程硬退出实验

`tools/run_durable_journal_demo.py` 在实验程序自建的 `TemporaryDirectory` 内生成两份合成文件。子进程先写SQLite，随后在不同阶段调用 `os._exit`，**跳过常规的上下文退出**；父进程重新打开同一个 SQLite 文件，读取和恢复审计状态。这是实际进程退出测试，不是仅用内存布尔值模拟。

| 场景 | 子进程终止位置 | 磁盘观察 | 新进程恢复的逐项结果 |
|---|---|---|---|
| before_link | SQLite记`started`，尚未创建新文件名 | 源存在，目标不存在 | `unknown / not_attempted` |
| post_link | 已创建目标硬链接，尚未删除旧名 | 源和目标同时存在 | `unknown / not_attempted` |
| after_result | 已删除旧名，已提交成功审计 | 源不存在，目标存在 | `succeeded / not_attempted` |

第三个场景的计划汇总为 `interrupted`（第一项已持久记录成功、后续未执行）。它与用户主动请求取消所产生的 `cancelled` **严格区分**；不表示事务回滚。

所有演示根目录均由脚本随机创建、带秘密标记，退出后通过 `TemporaryDirectory` 清理。脚本不接受用户传入正式目录，不接触V1数据库和代码。

## 4. 本轮发现及修复的状态机问题

第一版实验状态机只禁止了“前项尚未开始/完成时启动下一项”，没有禁止“前项已写入 `unknown` 时启动下一项”。因此它可能错误地继续执行。

V04 在 `finish_item(...,'unknown')` 的事务里同时将计划置为 `stopping_unknown`，后续 `start_item` 将拒绝操作。新增专门测试覆盖，并在 `finalize` 时把后续未开始项标为 `not_attempted`。

## 5. 安全边界和仍需修正的设计

- **不是正式文件执行器。** SQLite 审计与V03的POSIX硬链接实验只在测试脚本中组合；未接Qt、WinUI、Tauri GUI，也未与V1 `TaskService` / `PermissionService` 集成。
- **不是Windows安全验证。** NTFS文件身份、重解析点、junction、ACL、云占位符、跨卷操作、不覆盖句柄语义、共享模式等均未验证。
- **不是任意时间的跨系统原子性保证。** SQLite `synchronous=FULL`提高数据库提交持久性，但不能让外部文件系统操作进入同一SQLite事务；硬件断电和磁盘损坏并未测试。
- **不是授权安全边界。** 临时目录秘密标记用于防止误操作，不能对抗恶意本地进程或被攻破的操作系统进程。
- **不是安全自动恢复。** 当前仅依据日志保守分类，不能替用户决策是否手动重试或撤销。生产级复核必须同时检查文件系统身份及用户授权，保持Unknown不自动重放。
- **恢复语义仍需进一步审查。** V04已区分系统异常 `interrupted` 与用户主动取消 `cancelled`。但生产版仍需设计重启后的文件身份复核与人工补救流程，不应仅依赖数据库日志。
- **尚未进行抗恶意竞争攻击审查**。仅有测试自建目录、单进程或SQLite争用串行化验证。
- **三套候选界面仍然只处理合成内存数据。** 本轮不把实验文件引擎直接接到GUI，以免产生未经许可的真实文件操作入口。

## 6. Windows 11 原生验收门槛（下一步实际阻塞）

需要用户可控的 Windows 11 图形环境及所需SDK，通过相同版本源代码完成：

1. 只读预检 `tools/windows_archlab_preflight.ps1`；先记录Windows、PowerShell、.NET、PySide6、Rust/Cargo、Node情况，不自动安装依赖。
2. 编译并实际打开Qt Quick、WinUI 3、Tauri三套原生桌面GUI；每个项目分别留构建日志、窗口截图、运行时错误。
3. 在干净且完全隔离的Windows临时目录中，针对将来设计的 **Windows专用** 文件执行器测试：预览后文件身份变化、ACL拒绝、目标冲突、junction/reparse、并发替换、进程硬终止及状态复核。
4. 再做100/125/150/200% DPI、多屏、键盘焦点、内存、启动及断网部署对照。
5. 在所有安全门通过之前，不得启动正式V2重写或更改V1；任何失败样本应保留具体环境和可复现步骤。

当前判定：**V04独立POSIX审计实验 PASS；Windows 11原生验证 NOT RUN；架构裁决与正式V2施工 NO-GO。**

## 7. 复现方法

环境有Python 3.13、Node、TypeScript CLI、Playwright/Chromium时：

```bash
cd zhangdeng_v2_archlab
bash tools/run_local_validation_v04.sh
```

只运行本轮最关键的SQLite/硬退出测试（Linux/POSIX）：

```bash
python -m unittest tests.test_durable_journal_spike -v
python -m tools.run_durable_journal_demo
```

`evidence/posix_durable_journal_v04.json` 已提供三个场景的脱敏、可核对结果。Windows上上述 POSIX测试会跳过或标记不适用，**不得**据此判断Windows通过。

**停工声明：仅改变独立实验室副本和交付报告；没有使用真实用户文件、没有修改GitHub、没有创建分支/PR、没有修改V1数据库、没有打包/发布掌灯应用。**
