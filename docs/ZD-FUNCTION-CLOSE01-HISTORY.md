# ZD-FUNCTION-CLOSE01 历史问题总台账

审计日期：2026-11-01  
产品核查起点：Draft PR #20 `zd-ui-close01`，head `66ead9ccc66184459ae74de2d7f72d560f79cde4`  
PR #20 基线：Draft PR #17 候审源码 `c55790e914362d89966de2eec4c458ac1ca5d475`  
main 快照：`7a2b3a65ca3356068c3436a48209ac055558ec97`（仅用于识别历史，不作为本次产品基线）

本台账把 Issue、Draft PR、交接单、FIX 记录、历史 Windows Actions 和用户实机记录按“证据适用的提交”归档。旧版或旧候审包的 PASS 不自动转为 PR #20 的实机 PASS。Issue / PR 的 GitHub 状态不在本轮更改。

## 历史问题与当前判定

| 历史问题 / 记录 | 类型 | PR #21 FIX01 / 当前候选判定 | 证据与适用范围 |
|---|---|---|---|
| Issue #2：连续监测时 `sqlite3.Row` 作为属性读取，采样后处理抛 `AttributeError` | 功能缺陷 | **已修复；当前候选继承** | PR #3 将上一采样行一次转成 `dict`；PR #14 纳入该修复。Windows Server 2022 / Python 3.13.17 的 PR #14 对照 run `41029466092` 与 PR #17 定向 run `41059262241` 覆盖监测。历史 9 项 FIX02 还覆盖暂停恢复、供电变化、异常隔离。PR #20 未改监测服务。不是当前目标机新版本 UAT。 [Issue #2](https://github.com/w1608489012-star/zhangdeng/issues/2) [PR #3](https://github.com/w1608489012-star/zhangdeng/pull/3) [PR #14 run](https://github.com/w1608489012-star/zhangdeng/actions/runs/41029466092) |
| PR #13：AI 清理后空闲退出可能继续轮询，无法正常关闭 | 可靠性缺陷 | **已修复；当前候选继承** | 修复等待 Future / 自动化线程结束后再关闭 controller 与 root。PR #13 有 4 项回归；PR #14、#17 定向 Windows 对照覆盖。PR #20 自身关闭流程定向回归也通过。 [PR #13](https://github.com/w1608489012-star/zhangdeng/pull/13) [PR #17 run](https://github.com/w1608489012-star/zhangdeng/actions/runs/41059262241) |
| PR #15/#16：Windows 短长路径身份、目录授权、撤权并发、安全重命名 | 安全 / 可靠性 | **文件操作候选修复通过 NTFS CI；目标机与其他文件系统未验证** | PR #16 在 Windows Server 2022 / Python 3.13.17 的 `41048672561` 对照中，原候选 9 失败、修复候选 119/119 通过；验证目标不覆盖、撤权、目录身份、重解析点、硬链接和大小写敏感目录。PR #17 定向 Windows 测试 `41059262241` 再次通过。权限检查和句柄锚定仍由原服务负责。本轮不改该授权/重命名实现。 [PR #15](https://github.com/w1608489012-star/zhangdeng/pull/15) [PR #16](https://github.com/w1608489012-star/zhangdeng/pull/16) [PR #16 run](https://github.com/w1608489012-star/zhangdeng/actions/runs/41048672561) |
| Issue #19：设置页主题控件点击后被刷新重建；密度、恢复默认反馈不清 | 功能 / UX 阻断 | **代码缺陷已修复；目标机复验 UNKNOWN** | 根因是 Toplevel 的 `FocusIn` 绑定接收子控件事件，刷新重绘销毁刚获得焦点的控件。PR #20 仅对真正的窗口焦点刷新并避免破坏性重绘，设置保存失败及成功/重置结果显示为持续状态。定向测试覆盖主题、密度、重置和持久化；当前本机回归复跑包含这些测试。历史 Codex Windows Tk 组件复现及修复验证不是 `Zhangdeng-UAT` 实机结果。 [PR #20 审查记录](https://github.com/w1608489012-star/zhangdeng/blob/66ead9ccc66184459ae74de2d7f72d560f79cde4/docs/ZD-UI-CLOSE01-REVIEW.md) |
| Issue #19：搜索等待→重试成功后丢失 generation；撤权/取消失败后任务不可追踪；关窗竞态 | 可靠性 / 安全状态呈现 | **已修复；定向回归通过** | PR #20 FIX01/FIX02 保存并校验原 generation；旧代次不重跑；取消失败保留 task ID、禁用执行重试、允许再次取消并提示状态未知；Future 已完成后关窗的竞态也覆盖。没有改权限服务、数据库或授权边界。当前回归集通过。跨窗口撤权后其他窗口旧结果是否全部清除仍为 UNKNOWN。 |
| Issue #19：工作空间目标数显示、“0 项”、草稿及剪贴板反馈弱 | UX / 根因未全证实 | **显示与反馈已修；真实数据根因 UNKNOWN** | 当前列表按 `WorkspaceService.list_workspaces()` 的目标数显示“启动目标”；合成两目标测试覆盖计数。新建草稿、复制和剪贴板写回结果给出持续反馈。未读取用户数据库，不能断言历史“0 项”由 UI 而非数据造成。 |
| Issue #19：窗口服务 RUNNER~1 / runneradmin 路径别名导致已运行工作空间应用显示 not_found | 功能缺陷（状态误报） | **状态展示已修复并经 Windows CI 验证；切窗安全边界未改** | PR #21 仅在只读 match_workspace_windows() 中对字符串不同的 Windows 路径做 samefile 匹配；身份查询不可靠仍显示 unknown，缺失目标按 not_found 处理。相对 PR #20，WindowsWindowBackend 类之后代码逐字节相同，window_service.py 完全相同；用户确认、一次性授权和两次执行前身份复核不变。CI 报告见 [FIX01 Windows 报告](WINDOWS-FUNCTION-CLOSE01-FIX01-REPORT.md)。 |
| PR #17 Windows 全量回归遗留的 3 个工作空间/工作流路径断言 | 测试表示差异（非业务失败） | **PR #21 FIX01 已修正断言并通过 Windows 候选全量** | 3 个用例改为 Path.samefile 验证同一实际文件，同时保留目标数量、启动顺序、调用数、工作流状态及运行确认断言。CI 日志显示 Runner 长短路径文本表示为 RUNNER~1 / runneradmin。没有修改业务流程、授权或断言强度。全量 run 41307400067：候选 644 passed / 0 failed / 6 skipped。 |
| PR #17 Windows 全量回归中的 4 个 fork 用例与 1 个 Linux-only 预检用例 | 平台等效覆盖 | **4 个用例已用 spawn 在 Windows 实际验证；Linux-only 用例保留并按平台标记** | 4 个 workflow 用例仍验证异常退出转人工复核、防重复动作、撤权后不重排及并发单次执行；Windows 候选全量全部通过。Linux-only 测试只在非 Linux 平台跳过，Linux 上继续执行。Windows 全量报告见 FIX01 报告。 |
| G6B 小屏布局 / PyInstaller Tcl/Tk 资源 | 可靠性 / 显示兼容 | **源代码和模拟边界测试已固化；目标 DPI UNKNOWN** | `docs/G6B-WIN01-FIX01.md` 记录按钮移到底栏、窗口按 Tk 坐标缩放、构建版本固定 PyInstaller 6.22.3；同一文档明确模拟几何不等于实机缩放。PR #17 候审包在 2026-11-01 目标 Windows 11 标准账户启动并正常退出只适用于 SHA `c55790e…`。PR #20 当前 UI 的 100%/125%/150% DPI 截断、焦点和键盘仍未实测。 |
| SQLite v12、私人资料库 v3、旧收藏/偏好兼容 | 数据可靠性 | **静态差分与合成迁移有证据；真实数据未接触** | PR #13/14/17 保留 schema v12 与私人库 v3；旧 AI 收藏保持为不可用记录，旧 AI 偏好不再读取但不删除。PR #20 没有改 schema、数据路径、迁移代码或权限服务。本批未打开、迁移、清理或覆盖个人数据库。不能把静态兼容冒充真实数据迁移实测。 |
| Issue #6/#7/#9、PR #12：AI/模型连接、模型列表无反馈、真实本机推理 | 功能路线已退役 | **已因去 AI 产品决策退役** | PR #13 移除 AI 模块与入口；当前 PR #20 防复活回归通过。Issue #6/#7/#9 及 PR #12 保持历史记录，不再属于产品待修项。PR #12 的候选修复没有成为当前产品实现。 |
| Issue #10、PR #8/#11：OpenClaw 接入 / 部署 | 功能路线已退役 | **已因去 AI 产品决策退役** | OpenClaw POC 和部署评估均未构成真实集成或部署；不安装、不接入。历史 PR 保留以供追溯，不纳入封版缺陷。 |
| PR #4/#5：Qt 壳及按钮标签 | 技术路线已替代 | **已退役；Tk 是当前界面路线** | Issue #19 已明确不接 Qt。两份 Qt Draft 未合入当前候选，Qt 标签问题不再是掌灯当前功能缺陷。 |
| PR #18：隔离启动辅助脚本、PowerShell 5.1、归档清单兼容 | 候审工具可靠性 | **辅助工具修复通过；不等同于产品验收** | PR #18 FIX02 修复 `+` 文件名清单解析，FIX03 修复 Windows PowerShell 5.1 记录写入并保留原始错误。合成回归为 28/0；真实归档 Artifact 已由总控校验。PR #17 候审包的真实目标机启动证据不自动适用于 PR #20。 |


## 初始候选验证记录（历史）

- 先前 PR #21 run 41303281292 修正旧快捷命令测试入口；run 41303663036 的定向测试及 run 41303663038 的全量测试属于 FIX01 前历史证据。其 8 项 Windows 失败已由本次修复处理，不能再作为当前状态。
- PR #21 初始路径状态修复的本地 compileall、77 passed / 1 POSIX-only skip 及旧 Actions 结果，仅适用于当时提交；不是 FIX01 最新 Windows 证据。
- 本轮没有重做文件搜索、剪贴板、应用登记或普通工作流验收。

## FUNCTION-CLOSE01-FIX01 最终 Windows 证据

- **代码/测试 SHA**：a75ef0d14e2cfb8171cd619b6f276bea0040e028；**完整 Windows 对照**：[run 41307400067](https://github.com/w1608489012-star/zhangdeng/actions/runs/41307400067)。Windows Server 2022 / Python 3.13.17；两侧编译通过。
- main 基线 733 项：673 passed / 55 failed / 5 skipped。PR #21 候选 650 项：**644 passed / 0 failed / 6 skipped**；候选独有 44 项全通过。
- 606 个共有非 AI 用例：基线 54 项失败，候选 0 项失败；新增失败 0，54 项基线失败在候选通过。完整对照 job 最终为 failure，因为工作流仍把基线 pytest 非零作为失败条件；比较器退出码 0、候选 pytest 退出码 0。报告与跳过分类见 [FIX01 Windows 报告](WINDOWS-FUNCTION-CLOSE01-FIX01-REPORT.md)。
- 窗口状态与授权边界代码核对、同步 UI 性能限制及目标机差分验收见报告。此结果不是 Zhangdeng-UAT 实机验收。

## 未解决的产品风险与最少目标机验收

1. PR #21 当前 Tk 界面的焦点/键盘及 100%/125%/150% DPI 未在 Zhangdeng-UAT 实机复验；PR #17 旧候审包的启动退出证据不能替代当前 SHA。
2. 工作空间匹配由界面按钮同步执行，复杂度随应用目标数 × 可见窗口数增长；日常小规模使用未见明显阻塞证据，但高数量或慢路径尚无目标机时延测量。
3. 用户工作空间“0 项”的真实数据原因、跨窗口撤权后旧搜索结果清理、非 NTFS 文件系统和真实用户数据库迁移仍为 UNKNOWN。未访问真实数据库，也不重复已通过的搜索、剪贴板、应用登记和普通工作流验收。

## PR #17 / #20 / #21 安全合并顺序

1. 先审核并处理 PR #17（base main）。
2. PR #17 合入后，将 PR #20 的 base 从 zd-noai-candidate01 调整为 main，重新核对差分和检查，再审核/合并 PR #20。
3. PR #21 head 是 PR #20 head 的后代（当前比较为 8 commits ahead、0 behind）。PR #20 合入后确认 PR #21 差分只剩自身提交，并在新 main 基线重新验收；目标机差分验收及独立审核完成后才考虑合并 PR #21。

PR #17/#20/#21 的 GitHub 状态本轮未改变。PR #21 保持 Draft；**本台账不宣布功能封版 PASS**。
