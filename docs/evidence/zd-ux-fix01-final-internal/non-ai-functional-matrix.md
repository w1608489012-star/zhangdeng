# PR #35｜保留的非 AI 功能内部验收矩阵

**被测产品代码：** `5ed9ab2ea1f173cd6ce1e2db099764628d6b2edc`  
**测试环境：** Windows Codex desktop / Python 3.12.4 / Tk 8.6.14  
**测试数据：** 独立临时目录、合成文件和合成数据库；没有读取正式用户数据。  
**状态口径：** 自动化通过不等于目标用户实机通过。FAIL 表示本轮观察到实际失败；UNKNOWN 表示没有可靠证据，不升级为 PASS。

| 功能 | 覆盖入口、正常及边界路径 | 授权、数据与关闭检查 | 状态 | 剩余验证 |
|---|---|---|---|---|
| 主工作台、导航、快捷命令 | 真实 Tk 首页/快捷命令截图；关键词过滤、路由、Escape、关闭后焦点恢复；测试见 `test_sb005b_quick_commands.py`、`test_sb005e_navigation.py`、`test_zd_ux_fix01_visual_hierarchy.py` | 只验证现有路由；未触发外部程序或危险动作 | PARTIAL | 截图来源不是最终 SHA；目标账户键盘和窗口管理器体验 UNKNOWN |
| 快捷控制、窗口与应用管理 | 入口复用、页面状态及相关 UI/服务自动化；相关回归见 `test_sb005c_fix01.py`、`test_ui_v21_integrate01.py` | 外部应用未启动；没有真实窗口切换或系统控制 | PARTIAL | 目标 Windows 11 上的真实窗口与外部应用流程未测 |
| 工作空间及目标预览 | 合成工作空间、预览取消、版本变更和过期目标路径；见 `test_workflow.py`、`test_sb006c_g1.py`、`test_sb007c_g4_personal_skill_templates.py` | 授权/取消/过期版本路径为合成测试；没有启动实际程序或目录 | PARTIAL | 目标账户下真实确认界面和外部目标启动未测 |
| 设备监测、设备档案、健康记录 | 轮询、首次/连续采样、暂停恢复、陈旧与未知证据；健康记录页面和按钮布局真实 Tk 检查；见 `test_g6b_win01_fix02_monitor_poll.py`、`test_sb006a_scenarios.py`、`test_sb007a_g2.py`、`test_v04c.py` | 失败和未知状态以合成证据验证；没有采集或写入真实设备数据 | PARTIAL | 真机监测启停、真实硬件样本和人工健康记录未测 |
| 文件搜索、预览与授权撤销 | 搜索/预览、授权状态复核、取消与重放保护；见 `test_v03a.py`、`test_v03b.py`、`test_v03c.py`、`test_sb007b_g3_personal_knowledge.py` | 拒绝/撤权测试保留；本轮真实合成文件未被覆盖或删除 | PARTIAL | 只代表相应自动化路径；没有真实用户目录操作 |
| 文件重命名 | 预览确认、单文件、并发、撤权等待及恢复路径 | 7 项执行用例返回 `WinError 6: invalid handle`；源文件存在、目标文件不存在，操作未报告成功 | **FAIL / BLOCKER** | 原生句柄错误根因未知。必须由总控决定下一步诊断；不得放宽路径、身份或授权检查 |
| 技能中心、应用登记、任务/权限审计 | 空态、列表与审计聚合；页面截图和状态测试；诊断聚合见 `test_sb005d_diagnostics.py` | 没有登记、启动外部应用或做真实授权更改 | PARTIAL | 用户真实登记项和具体权限交互未测 |
| 自动化规则、工作流与审批 | 工作流中心浅/深主题 Tk 截图；空态到合成工作流切换；版本变更、审批拒绝、取消及过期计划见 `test_workflow.py`、`test_sb006a_scenarios.py`、`test_sb006c_g1.py` | 没有批准或运行真实工作流；所有业务项为合成数据 | PARTIAL | 目标账户下真实审批、执行及异常恢复未测 |
| 协调提醒、异常与历史 | stale/unknown evidence、重复告警、撤权后旧建议失效、失败降级；见 `test_sb006a_scenarios.py`、`test_sb006b_fix01.py`、`test_sb006b_fix02.py`、`test_sb006b_fix03.py`、`test_sb007a_g2.py` | 只读隔离数据库；未发出外部通知或触发自动动作 | PARTIAL | 未用用户真实历史或设备证据 |
| 私人资料库与个人技能模板 | 懒加载、搜索/保存边界、撤权清缓存、旧格式迁移、模板版本与原子写入；见 `test_sb007b_g3_personal_knowledge.py`、`test_sb007c_g4_personal_skill_templates.py` | 合成私人资料与临时数据库；未读取个人内容或用户数据库 | PARTIAL | 实际个人资料迁移与用户数据留存未做 |
| 设置、主题、密度和偏好 | 浅/深主题实际 Tk 检查、偏好 schema/加载回退和焦点回归；见 `test_zd_ui_s1_theme.py`、`test_zd_ux_fix01_visual_hierarchy.py` | 使用临时配置；没有更改 Windows 显示设置 | PARTIAL | 当前截图捕获源不是精确候选 SHA；目标账户和实际 100%/150% DPI UNKNOWN |
| 诊断、数据兼容、恢复与退出 | 只读诊断、损坏/锁定降级、取消、迁移回滚、单实例、正常关闭和 worker 回收；见 `test_sb005d_diagnostics.py`、`test_v04c.py`、`test_lifecycle.py`、`test_shutdown.py`、`test_single_instance.py` | 全部用合成数据库/锁；没有对正式数据库执行迁移、修复或清理 | PASS（自动化范围） | 真机应用退出、正式用户数据库回退未实测 |
| 已退役 AI / OpenClaw | 不属于当前保留产品范围 | 没有恢复模块、模型服务或入口 | NOT IN SCOPE | 无 |

## 总结

- UI 定向候选副本：218 passed / 5 skipped / 0 failed。
- 全量本机候选副本：722 passed / 17 skipped / **7 failed**。
- 故障集中在原生文件重命名执行，当前安全失败而且没有修改文件；根因仍未知。
- 精确候选 SHA 的 GitHub Windows CI 未运行；旧 SHA 结果不能替代。
- 因重命名阻断和 Windows CI、截图源、目标 UAT 等 UNKNOWN，本次不满足完整内部验收 PASS。
