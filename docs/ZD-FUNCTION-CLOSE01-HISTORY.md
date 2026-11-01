# ZD-FUNCTION-CLOSE01 历史问题总台账

审计日期：2026-11-01  
产品核查起点：Draft PR #20 `zd-ui-close01`，head `66ead9ccc66184459ae74de2d7f72d560f79cde4`  
PR #20 基线：Draft PR #17 候审源码 `c55790e914362d89966de2eec4c458ac1ca5d475`  
main 快照：`7a2b3a65ca3356068c3436a48209ac055558ec97`（仅用于识别历史，不作为本次产品基线）

本台账把 Issue、Draft PR、交接单、FIX 记录、历史 Windows Actions 和用户实机记录按“证据适用的提交”归档。旧版或旧候审包的 PASS 不自动转为 PR #20 的实机 PASS。Issue / PR 的 GitHub 状态不在本轮更改。

## 历史问题与当前判定

| 历史问题 / 记录 | 类型 | PR #20 / 本候选判定 | 证据与适用范围 |
|---|---|---|---|
| Issue #2：连续监测时 `sqlite3.Row` 作为属性读取，采样后处理抛 `AttributeError` | 功能缺陷 | **已修复；当前候选继承** | PR #3 将上一采样行一次转成 `dict`；PR #14 纳入该修复。Windows Server 2022 / Python 3.13.17 的 PR #14 对照 run `41029466092` 与 PR #17 定向 run `41059262241` 覆盖监测。历史 9 项 FIX02 还覆盖暂停恢复、供电变化、异常隔离。PR #20 未改监测服务。不是当前目标机新版本 UAT。 [Issue #2](https://github.com/w1608489012-star/zhangdeng/issues/2) [PR #3](https://github.com/w1608489012-star/zhangdeng/pull/3) [PR #14 run](https://github.com/w1608489012-star/zhangdeng/actions/runs/41029466092) |
| PR #13：AI 清理后空闲退出可能继续轮询，无法正常关闭 | 可靠性缺陷 | **已修复；当前候选继承** | 修复等待 Future / 自动化线程结束后再关闭 controller 与 root。PR #13 有 4 项回归；PR #14、#17 定向 Windows 对照覆盖。PR #20 自身关闭流程定向回归也通过。 [PR #13](https://github.com/w1608489012-star/zhangdeng/pull/13) [PR #17 run](https://github.com/w1608489012-star/zhangdeng/actions/runs/41059262241) |
| PR #15/#16：Windows 短长路径身份、目录授权、撤权并发、安全重命名 | 安全 / 可靠性 | **文件操作候选修复通过 NTFS CI；目标机与其他文件系统未验证** | PR #16 在 Windows Server 2022 / Python 3.13.17 的 `41048672561` 对照中，原候选 9 失败、修复候选 119/119 通过；验证目标不覆盖、撤权、目录身份、重解析点、硬链接和大小写敏感目录。PR #17 定向 Windows 测试 `41059262241` 再次通过。权限检查和句柄锚定仍由原服务负责。本轮不改该授权/重命名实现。 [PR #15](https://github.com/w1608489012-star/zhangdeng/pull/15) [PR #16](https://github.com/w1608489012-star/zhangdeng/pull/16) [PR #16 run](https://github.com/w1608489012-star/zhangdeng/actions/runs/41048672561) |
| Issue #19：设置页主题控件点击后被刷新重建；密度、恢复默认反馈不清 | 功能 / UX 阻断 | **代码缺陷已修复；目标机复验 UNKNOWN** | 根因是 Toplevel 的 `FocusIn` 绑定接收子控件事件，刷新重绘销毁刚获得焦点的控件。PR #20 仅对真正的窗口焦点刷新并避免破坏性重绘，设置保存失败及成功/重置结果显示为持续状态。定向测试覆盖主题、密度、重置和持久化；当前本机回归复跑包含这些测试。历史 Codex Windows Tk 组件复现及修复验证不是 `Zhangdeng-UAT` 实机结果。 [PR #20 审查记录](https://github.com/w1608489012-star/zhangdeng/blob/66ead9ccc66184459ae74de2d7f72d560f79cde4/docs/ZD-UI-CLOSE01-REVIEW.md) |
| Issue #19：搜索等待→重试成功后丢失 generation；撤权/取消失败后任务不可追踪；关窗竞态 | 可靠性 / 安全状态呈现 | **已修复；定向回归通过** | PR #20 FIX01/FIX02 保存并校验原 generation；旧代次不重跑；取消失败保留 task ID、禁用执行重试、允许再次取消并提示状态未知；Future 已完成后关窗的竞态也覆盖。没有改权限服务、数据库或授权边界。当前回归集通过。跨窗口撤权后其他窗口旧结果是否全部清除仍为 UNKNOWN。 |
| Issue #19：工作空间目标数显示、“0 项”、草稿及剪贴板反馈弱 | UX / 根因未全证实 | **显示与反馈已修；真实数据根因 UNKNOWN** | 当前列表按 `WorkspaceService.list_workspaces()` 的目标数显示“启动目标”；合成两目标测试覆盖计数。新建草稿、复制和剪贴板写回结果给出持续反馈。未读取用户数据库，不能断言历史“0 项”由 UI 而非数据造成。 |
| Issue #19：窗口服务 `RUNNER~1` / `runneradmin` 路径别名导致已运行工作空间应用显示 `not_found` | 功能缺陷（状态误报） | **PR #20 原版可复现；本候选增加只读身份匹配修复** | 原版 `match_workspace_windows()` 只比较 `normcase/normpath` 字符串。对合成的 8.3 短路径和长路径，PR #20 原版返回 `not_found`。本修复仅在 Windows 对字符串不等的路径调用 `os.path.samefile()`；确认为同一文件时标记 `present`，路径身份无法读取时降为 `unknown`。这是状态展示，不授予窗口切换权限；`WindowIdentity`、用户确认、一次性授权、执行前复核均未改。新增两个合成分支测试和一个本机真实 Windows 临时 NTFS 8.3 别名测试，均通过。当前 Draft PR 的 GitHub Windows 全量测试待运行。 |
| PR #17 全量 Windows 回归遗留：3 个工作空间/工作流路径别名断言 | 测试 / 功能边界待确认 | **UNKNOWN，未改写断言** | PR #17 Windows Server 2022 run `41057482577` 报告 `test_workspace_executes_sequentially_and_separates_request_from_running_confirmation`、`test_approval_pauses_releases_worker_and_resumes_through_workspace_service`、`test_disable_after_launch_commit_point_allows_current_step_and_blocks_summary` 有 Runner 短长路径差异。没有证据证明这些是应用操作失败或纯测试字符串误差；未改流程、路径授权或断言，不能按 PASS 结案。 |
| PR #17 Windows 全量回归中的 4 个 `fork` 用例与 1 个 Linux-only 预检用例 | 平台覆盖缺口 | **Windows 用例不适用；对应 Windows 行为仍 UNKNOWN** | 4 个工作流测试依赖 Windows 不提供的 `fork`，Linux 专属预检用例也不能作为 Windows 功能结果。没有因平台限制删除或跳过这些历史用例；Windows 进程恢复/并发语义未由等价的 Windows 专项测试覆盖。 [PR #17 Windows 回归](https://github.com/w1608489012-star/zhangdeng/pull/17) |
| G6B 小屏布局 / PyInstaller Tcl/Tk 资源 | 可靠性 / 显示兼容 | **源代码和模拟边界测试已固化；目标 DPI UNKNOWN** | `docs/G6B-WIN01-FIX01.md` 记录按钮移到底栏、窗口按 Tk 坐标缩放、构建版本固定 PyInstaller 6.22.3；同一文档明确模拟几何不等于实机缩放。PR #17 候审包在 2026-11-01 目标 Windows 11 标准账户启动并正常退出只适用于 SHA `c55790e…`。PR #20 当前 UI 的 100%/125%/150% DPI 截断、焦点和键盘仍未实测。 |
| SQLite v12、私人资料库 v3、旧收藏/偏好兼容 | 数据可靠性 | **静态差分与合成迁移有证据；真实数据未接触** | PR #13/14/17 保留 schema v12 与私人库 v3；旧 AI 收藏保持为不可用记录，旧 AI 偏好不再读取但不删除。PR #20 没有改 schema、数据路径、迁移代码或权限服务。本批未打开、迁移、清理或覆盖个人数据库。不能把静态兼容冒充真实数据迁移实测。 |
| Issue #6/#7/#9、PR #12：AI/模型连接、模型列表无反馈、真实本机推理 | 功能路线已退役 | **已因去 AI 产品决策退役** | PR #13 移除 AI 模块与入口；当前 PR #20 防复活回归通过。Issue #6/#7/#9 及 PR #12 保持历史记录，不再属于产品待修项。PR #12 的候选修复没有成为当前产品实现。 |
| Issue #10、PR #8/#11：OpenClaw 接入 / 部署 | 功能路线已退役 | **已因去 AI 产品决策退役** | OpenClaw POC 和部署评估均未构成真实集成或部署；不安装、不接入。历史 PR 保留以供追溯，不纳入封版缺陷。 |
| PR #4/#5：Qt 壳及按钮标签 | 技术路线已替代 | **已退役；Tk 是当前界面路线** | Issue #19 已明确不接 Qt。两份 Qt Draft 未合入当前候选，Qt 标签问题不再是掌灯当前功能缺陷。 |
| PR #18：隔离启动辅助脚本、PowerShell 5.1、归档清单兼容 | 候审工具可靠性 | **辅助工具修复通过；不等同于产品验收** | PR #18 FIX02 修复 `+` 文件名清单解析，FIX03 修复 Windows PowerShell 5.1 记录写入并保留原始错误。合成回归为 28/0；真实归档 Artifact 已由总控校验。PR #17 候审包的真实目标机启动证据不自动适用于 PR #20。 |

## Windows 候选对照的纠正记录

- PR #21 初始 Windows 定向 run [41303281292](https://github.com/w1608489012-star/zhangdeng/actions/runs/41303281292) 暴露旧快捷命令测试仍要求已移入侧栏的旧标签。测试已按当前导航入口断言并继续检查 Ctrl+K 绑定；未改产品权限或路由行为。
- 随后定向 run [41303663036](https://github.com/w1608489012-star/zhangdeng/actions/runs/41303663036) 使用 Windows Server 2022 / Python 3.13.17：候选 119 通过、1 项失败；该失败与基线相同（文件 worker 锁超时，WinError 32），114 个共有用例中新增失败为 0。
- 全量 run [41303663038](https://github.com/w1608489012-star/zhangdeng/actions/runs/41303663038) 的基线为 673 通过 / 55 失败 / 5 跳过，候选为 635 / 9 / 5，共有 606 个非 AI 用例。它识别出一项候选新增失败：工作空间目标文件不存在时 samefile 抛 FileNotFoundError 被过度归为 unknown，而完整窗口清单下原契约要求 not_found。
- 当前候选把 FileNotFoundError 作为非匹配，保留权限等其他身份读取错误为 unknown，并新增针对测试。该修复不参与切窗授权。以上为修复前证据；修复后以 PR #21 最新 head 的 Windows Actions 对照为准，历史失败不得因此视为 PASS。
## 本次验证记录

- 当前 Codex Windows 会话，Python 3.12.4、pytest 7.4.4；账户不是目标机 `Zhangdeng-UAT`。未读取本机正式数据、未运行正式应用或候审 EXE。
- PR #20 原版路径别名逻辑的合成复现结果：短路径/长路径身份相同但结果为 `not_found`。
- 修复候选：Windows TEMP 下创建并自动清理合成文件；调用真实 `GetShortPathNameW` 得到 8.3 路径，核对 `Path.samefile` 为同一对象，再调用窗口匹配；从未启动该文件。另测试匹配成功和身份查询失败分别返回 `present` 与 `unknown`。
- `python -m compileall -q src tests`：通过。
- `python -m pytest -q -rs`（本隔离工作副本可用的全部测试）：**76 passed, 1 skipped**。跳过项为 `tests/test_sb009b_ui02.py:60` 的 POSIX FIFO 专属检查。
- 此本机运行不是 GitHub Windows 2022 全量对照，也不是 `Zhangdeng-UAT` 标准账户验收。PR #20 当前 head 此前没有 GitHub Actions run；后续当前候选 Windows 全量结果以新 Draft PR 的 Actions 记录为准。

## 剩余风险与封版建议

1. PR #17 全量 Windows 测试报告的 3 个路径别名用例尚未确认是测试期望差异还是工作流业务问题；路径授权、启动和工作流执行不可放宽。
2. 4 个 `fork` 测试没有 Windows 等价覆盖；Linux-only 预检用例不能证明 Windows 行为。
3. PR #20 当前界面的目标机真实焦点/键盘、主题操作和 100%/125%/150% DPI 仍为 UNKNOWN。PR #17 上一次实机启动/退出不能证明新界面通过。
4. 历史用户工作空间“0 项”的真实数据原因和跨窗口撤权后旧搜索结果清理仍 UNKNOWN；未访问个人数据库，也不安排用户重做已完成流程。
5. PR #16 的文件安全底层已在 NTFS CI 覆盖；非 NTFS 文件系统与真实用户数据迁移未测。

建议冻结新增功能并保留本候选 Draft。由于路径别名工作流用例和目标机 UI 验收仍有 UNKNOWN，**当前不建议宣布功能封版 PASS**。待 Windows 全量比较和最小差分目标机 UI 门禁由总控审核后，再裁定能否封版。没有合并 main、发布或生成 EXE。

