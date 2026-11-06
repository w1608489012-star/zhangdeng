# 界面覆盖矩阵｜产品代码 642ce369

截图均来自真实 Tk/ttk 程序，产品代码 SHA 为 642ce369793429629a29170f8dd5978396dc5760。截图只证明页面能真实绘制，不代表业务交互已验收。

| 界面 | 本轮截图 | 渲染与交互证据 | 结论 |
|---|---|---|---|
| 主工作台 | home-light-1366x768.png、home-dark-1366x768.png、home-900x650.png | 真实 Tk，双主题，24 路由开关含根窗口退出 | PARTIAL |
| 功能导航 | navigation-light.png | 真实渲染；返回焦点定向测试 | PARTIAL |
| 快捷控制 | quick-control-light.png | 渲染及路由开关 | PARTIAL：回调未逐项操作 |
| 快捷命令 | quick-commands-light.png | 渲染及导航/关闭焦点回归 | PARTIAL：命令筛选跳转待验 |
| 工作空间 | workspace-light.png、workspace-dark.png、workspace-900x650.png | 真实渲染及路由开关 | PARTIAL：创建/授权/启动未实操 |
| 设备趋势 | device-trends-light.png、device-trends-dark.png | 双主题真实渲染 | PARTIAL：真实采样/启停待验 |
| 设备档案 | device-profile-light.png | 真实渲染 | PARTIAL |
| 健康记录 | health-records-light.png | 真实渲染 | PARTIAL：记录保存未操作 |
| 文件工具 | file-tools-light.png、file-tools-dark.png、file-tools-900x650.png、file-tools-bottom-900x650.png、[修复前历史图](screenshots/before-file-tools-5ed9ab2-actual900x650.png) | 当前 SHA 窄窗回归 2 passed；路由开关 | PARTIAL：重命名阻断 |
| 剪贴板 | clipboard-light.png | 真实渲染及路由开关 | PARTIAL：未写剪贴板 |
| 收藏 | favorites-light.png | 真实渲染及路由开关 | PARTIAL |
| 应用登记/权限 | apps-permissions-light.png | 空态渲染 | PARTIAL：未启动外部应用/改授权 |
| 任务/权限审计 | tasks-permissions-audit-light.png | 真实渲染 | PARTIAL：未产生真实审计记录 |
| 技能中心 | skills-light.png | 真实渲染 | PARTIAL：未执行技能 |
| 自动化规则 | automation-rules-light.png | 真实渲染 | PARTIAL：未批准/运行规则 |
| 工作流中心 | workflow-center-light.png、workflow-center-dark.png | 双主题真实渲染 | PARTIAL：批准/取消/恢复待验 |
| 协调提醒 | coordination-light.png | 真实渲染 | PARTIAL |
| 诊断 | diagnostics-light.png | 真实渲染 | PARTIAL：错误案例未操作 |
| 私人资料库 | personal-knowledge-light.png | 空/合成数据真实渲染 | PARTIAL：个人内容未读写 |
| 个人技能模板 | personal-skills-light.png | 真实渲染 | PARTIAL：模板操作未做 |
| 洞察 | insights-light.png | 真实渲染 | PARTIAL |
| 情境建议 | scenario-suggestions-light.png | 真实渲染 | PARTIAL：未采纳建议 |
| 主动协调 | proactive-coordination-light.png | 真实渲染 | PARTIAL |
| 恢复默认确认框 | dialog-reset-confirmation-cancelled.png | 真实确认框；选择“否”退出 | PARTIAL：其他弹窗未逐个覆盖 |

## 窗口大小、主题与 DPI

- 900×650 和 1366×768 是应用客户区几何；当前显示器为 1536×864。
- Windows monitor API 实测系统缩放 125%；Tk scaling 1.3346469622。
- 窄窗覆盖首页、设置、工作空间、文件工具。
- 1920×1080 实际显示模式及 Windows 100%/150% DPI：NOT VERIFIED。
- Tk scaling 的自动模拟不能替代系统 DPI 实测。
- 错误弹窗、授权/危险确认、超时恢复状态未逐个截图：NOT VERIFIED。

## 视觉结论

共享字体、浅深色令牌及控件样式已在真实窗口显示，但部分二级页仍显密集且偏传统 Tk 表格/表单风格。微光 V1.0 的全页一致要求为 **PARTIAL / 未完成**，由产品负责人根据真实截图裁定。