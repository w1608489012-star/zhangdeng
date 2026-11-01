# ZD-UI-CLOSE01 审查与验收记录

## 基线与边界

- 唯一产品基线：PR #17 分支 zd-noai-candidate01，提交 c55790e914362d89966de2eec4c458ac1ca5d475。
- 本候选分支：zd-ui-close01；Draft PR 目标为 zd-noai-candidate01。
- 未从 main 重建产品源码；未修改 PR #17、PR #18、Issue #9 或既有用户数据。
- 未运行正式《掌灯》实例、候审 EXE、自动化、文件技能或数据库。

## 结果摘要

| 检查项 | 结果 | 证据 / 限制 |
|---|---|---|
| 旧 AI 专用模块、入口与依赖 | PASS | 防复活测试核对五个模块、设置/导航/快速命令、用户界面残留和运行依赖清单。 |
| 非 AI 路由保留 | PASS | 主窗仍通过“全部功能”进入现有功能导航，Ctrl+K 仍打开快速命令；既有业务服务与路由未改。 |
| Tk 主窗整合 | PASS（本机合成预览） | 删除重复快捷入口与右侧窄栏，改为导航侧栏和单一双列状态工作区。截图仅含合成设备状态。 |
| 主题与密度应用 | PASS（定向测试） | 保存回调期间不再同步销毁设置控件；自定义样式随浅/深主题更新，快速控制子窗仍由原刷新入口更新。 |
| 数据库兼容 | PASS（静态范围） | 未修改数据库路径、迁移、schema、单实例标识或数据模型；没有打开任何真实数据库。 |
| SchedulingWait 搜索重试及撤销追踪 | PASS（定向回归） | 等待请求携带原 generation；过时代次不再重新提交；撤销失败保留任务 ID、禁用执行重试并显示状态未知。 |
| Windows 11 目标机 100% / 125% / 150% DPI | UNKNOWN | 当前 Codex Windows 桌面捕获了一个合成 Tk 窗口。几何纯函数覆盖常见逻辑屏幕尺寸；未更改系统缩放，也未声称完成目标机 DPI UAT。 |
| GitHub Windows CI | UNKNOWN | 现有全量基线工作流只对目标分支 main 的 PR 触发，而本 PR 必须以候选分支为 base；没有运行或伪报 Windows Actions 结果。 |

## 定点 UX 整改

1. **重复入口与层级**：旧窗口在侧栏和中央卡片重复提供相同功能入口，右侧固定宽度状态栏挤压主区。新主窗只保留“全部功能、情境建议、快速命令”导航；设置和快速控制留在顶栏。设备、提醒、本地运行概况、情境协调和最近异常记录组成单一工作区。19 个已接入路由继续由原功能导航和 Ctrl+K 提供。
2. **主题切换**：原设置控件处理主题事件时调用保存回调；主窗回调同步刷新设置窗口，可能在事件尚未返回时销毁并重建活动的下拉框。现在主窗只应用 Tk 样式、Logo 和快速控制刷新；设置窗口在自己的回调返回后按既有逻辑刷新。自定义主窗样式使用主题对应的前景、背景和弱化文字颜色。
3. **工作空间计数与反馈**：列表标签将“项目”改为“启动目标”，直接显示 WorkspaceService.list_workspaces() 返回的持久化目标数量；新建草稿和复制操作显示持续状态。两目标合成用例验证列表显示“2 个启动目标”。未读取用户工作空间数据库，因此“已有数据却显示 0”的目标机记录是否由其他数据原因造成仍为 UNKNOWN。
4. **剪贴板反馈**：原成功/失败结果刚写入状态栏，预览清理就覆盖成通用“预览已清除”。现在先清理正文，再显示最终写回成功、失败或状态未知；不保存正文，也不改变用户确认及写回前复核。
5. **授权撤销后的搜索结果**：目录登记、目录停用/恢复、权限切换或搜索目录切换后，清除旧结果与路径映射；活动搜索收到取消信号，迟到结果按 generation 丢弃。SchedulingWait 请求保存原 generation；恢复调度前先与当前 generation 对照，成功重试后恢复同一 generation。旧代次会先取消而不重跑。没有改变权限判定、搜索范围或审计链。
6. **授权弹窗数量**：登记目录时仍逐项询问搜索、重命名和打开目录权限。三项授权保持独立、默认拒绝，不合并为一个宽泛同意。
7. **品牌**：清理代码中面向用户的旧产品名弹窗、授权说明和报告标题；将新自动化规则默认提醒标题更新为“掌灯提醒”。已保存的用户自定义标题不迁移、不改写。

## 自动化测试

- 本机 Codex Windows 环境：Python 3.12.4、pytest 7.4.4；不是目标机和 PR #17 固定 Python 3.13.17 Runner。
- 命令：python -m compileall -q src tests
- 命令：python -m pytest -q tests/test_noai_retirement.py tests/test_sb009a_ui01.py tests/test_sb009b_ui02.py tests/test_sb009c_ui03.py tests/test_ui_close01_regressions.py
- PR #20 初始提交 b5ea88b 的原定向集：61 passed，1 skipped。
- FIX01 更新后命令：`$env:PYTHONPATH='src'; python -m pytest -q tests/test_noai_retirement.py tests/test_sb009a_ui01.py tests/test_sb009b_ui02.py tests/test_sb009c_ui03.py tests/test_ui_close01_regressions.py`
- FIX01/FIX02 当前结果：编译通过；67 passed，1 skipped。覆盖 SchedulingWait→retry_waiting→成功展示、撤权后旧代次拒绝，以及取消失败时保留任务 ID、禁止执行重试、再次取消和关闭窗口时保留可见状态。
- 该结果来自当前 Codex Windows Python 环境，不代表 GitHub Windows Runner 或目标机 UAT。
- 真实目标机 UI、各 DPI 截断/焦点键盘、用户数据中的工作空间计数：UNKNOWN。
- 跨窗口撤权后的旧结果清理范围：UNKNOWN；本 FIX01 只验证文件窗口自身的等待/重试及目录授权变化状态机。
- 窗口服务 RUNNER~1 / runneradmin 路径别名 not_found 风险保持未修改，另立修复任务处理。

## 截图说明

- docs/evidence/zd-ui-close01-before.jpg：PR #17 锁定基线的真实 Tk 窗口，数据全部为合成值。
- docs/evidence/zd-ui-close01-after.jpg：本分支候选的真实 Tk 窗口，使用相同预览脚本和合成值。
- 截图只用于主窗结构对照，不表示真实用户数据、完整业务流程或目标机 DPI 验收。

## 数据与回退

- 本轮没有执行数据库迁移或写入；schema v12、私人资料库 v3、既有数据目录和单实例机制保持候选基线语义。
- AI 收藏、历史和偏好文件没有读取、迁移或删除。
- 继续使用 PR #17 候审包时不受影响。若本 Draft PR 不接受，保持 PR #17 候审版本，不合并本分支即可回退。

## FIX01：SchedulingWait 重试与取消失败追踪

- 等待队列记录增加搜索 generation。`retry_waiting()` 在提交之前核对 generation 与当前结果代次；匹配时将原代次恢复到重试 Future，确保正常结果能显示；过时请求不会冒充新搜索。
- 目录/授权改变时若取消等待任务失败，保留原请求与 task ID，禁用“重试执行”、保留“再次取消”，并明确显示取消状态未知。Future 后续返回 SchedulingWait 且其代次已过期时也使用同一追踪方式。
- 用户尝试关闭文件窗口而排队任务取消失败时，窗口保持打开以显示 task ID 与未知状态；任务计划列表会刷新。正常取消仍按原流程关闭窗口。
- FIX02 补覆盖 Future 已完成并返回 SchedulingWait 后，关闭动作同步进入 `_poll()` 的竞态；当前 generation 与已失效 generation 两支在取消失败时都保留窗口、任务 ID 和“状态未知”提示。
- 补充合成回归，不调用真实目录、数据库或授权服务；未改变 `TaskService`、权限判定或 schema。
- 目标 Windows GitHub Actions 仍为 UNKNOWN；当前 CI 工作流不能在此 PR 的候选 base 上按既有规则触发。

