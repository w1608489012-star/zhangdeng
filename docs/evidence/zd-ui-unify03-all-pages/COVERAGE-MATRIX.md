# ZD-UI-UNIFY03｜全站覆盖矩阵

产品源码 SHA：9b911466dc233193dcc819c020838a2a91021dfa

| 页面/窗口 | 真实入口/代码位置 | 功能风险 | 覆盖与验收状态 | 浅色 / 深色真实 Tk 图 | 备注 |
|---|---|---|---|---|---|
| 自动化规则编辑器 (automation-rule-editor) | automation_rules_gui.py | 高：未保存/启停 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-dialogs/after/automation-rule-editor-light.png) / [图](screenshots/batch-e-dialogs/after/automation-rule-editor-dark.png) | — |
| 自动化规则中心 (automation-rules) | automation_rules_gui.py | 高：未启停或执行 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-pages/after/automation-rules-light.png) / [图](screenshots/batch-e-pages/after/automation-rules-dark.png) | — |
| 自动化活动记录标签页 (automation-rules-activity) | automation_rules_gui.py Notebook | 低：合成记录 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-tabs/after/automation-rules-activity-light.png) / [图](screenshots/batch-e-tabs/after/automation-rules-activity-dark.png) | — |
| 自动化运行记录标签页 (automation-rules-runs) | automation_rules_gui.py Notebook | 高：合成记录 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-tabs/after/automation-rules-runs-light.png) / [图](screenshots/batch-e-tabs/after/automation-rules-runs-dark.png) | — |
| 自动化工作空间计划 (automation-workspace-plan) | automation_rules_gui.py | 高：只显示 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-dialogs/after/automation-workspace-plan-light.png) / [图](screenshots/batch-e-dialogs/after/automation-workspace-plan-dark.png) | — |
| 任务协调 (coordination) | coordination_gui.py | 中：未触发 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-pages/after/coordination-light.png) / [图](screenshots/batch-e-pages/after/coordination-dark.png) | — |
| 设备档案中心 (device-profile) | app.py → device_profile | 中：合成/未知态 | 已批准基准，保持原样 | [图](screenshots/batch-e-pages/after/device-profile-light.png) / [图](screenshots/batch-e-pages/after/device-profile-dark.png) | — |
| 历史趋势分析 (device-trends) | app.py → device_trends | 低：只读/空态 | 已批准基准，保持原样 | [图](screenshots/batch-e-pages/after/device-trends-light.png) / [图](screenshots/batch-e-pages/after/device-trends-dark.png) | — |
| 本地诊断 (diagnostics) | diagnostics_gui.py | 中：未运行诊断 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-pages/after/diagnostics-light.png) / [图](screenshots/batch-e-pages/after/diagnostics-dark.png) | — |
| 文件重命名预览 (file-rename-preview) | file_gui.py | 高：合成预览 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-dialogs/after/file-rename-preview-light.png) / [图](screenshots/batch-e-dialogs/after/file-rename-preview-dark.png) | 长目标列首屏截断；原生横向滚动可查看，待真实交互复核 |
| 文件任务详情 (file-task-details) | file_gui.py | 高：合成记录 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-dialogs/after/file-task-details-light.png) / [图](screenshots/batch-e-dialogs/after/file-task-details-dark.png) | — |
| 文件工具 (files) | file_gui.py | 高：未授权或执行 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-pages/after/files-light.png) / [图](screenshots/batch-e-pages/after/files-dark.png) | — |
| 健康问题确认弹窗 (health-question-confirmation) | app.py → health_records | 高：仅打开，未确认 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-dialogs/after/health-question-confirmation-light.png) / [图](screenshots/batch-e-dialogs/after/health-question-confirmation-dark.png) | — |
| 故障与健康记录 (health-records) | app.py → health_records | 高：确认未提交 | 已批准基准，保持原样 | [图](screenshots/batch-e-pages/after/health-records-light.png) / [图](screenshots/batch-e-pages/after/health-records-dark.png) | — |
| 主工作台 (home) | app.py / 内嵌首页 | 低：只读概览 | 已批准基准，保持原样 | [图](screenshots/batch-e-home/after/home-light.png) / [图](screenshots/batch-e-home/after/home-dark.png) | — |
| 本地洞察 (insights) | insights_gui.py | 低：只读 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-pages/after/insights-light.png) / [图](screenshots/batch-e-pages/after/insights-dark.png) | — |
| 功能导航 (navigation) | navigation_gui.py | 低：入口导航 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-pages/after/navigation-light.png) / [图](screenshots/batch-e-pages/after/navigation-dark.png) | — |
| 私人资料库 (personal-knowledge) | personal_knowledge_gui.py | 高：仅合成/空态 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-pages/after/personal-knowledge-light.png) / [图](screenshots/batch-e-pages/after/personal-knowledge-dark.png) | — |
| 资料索引标签页 (personal-knowledge-index) | personal_knowledge_gui.py Notebook | 高：合成数据 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-tabs/after/personal-knowledge-index-light.png) / [图](screenshots/batch-e-tabs/after/personal-knowledge-index-dark.png) | — |
| 个人技能模板编辑器 (personal-skill-editor) | personal_skill_templates_gui.py | 高：未生成 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-dialogs/after/personal-skill-editor-light.png) / [图](screenshots/batch-e-dialogs/after/personal-skill-editor-dark.png) | — |
| 个人技能调用预览 (personal-skill-invocation-preview) | personal_skill_templates_gui.py | 高：确认回调未调用 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-dialogs/after/personal-skill-invocation-preview-light.png) / [图](screenshots/batch-e-dialogs/after/personal-skill-invocation-preview-dark.png) | FIX01 覆盖 760×520/650×480 按钮与预览滚动 |
| 个人技能模板 (personal-skills) | personal_skill_templates_gui.py | 高：未生成配置 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-pages/after/personal-skills-light.png) / [图](screenshots/batch-e-pages/after/personal-skills-dark.png) | — |
| 主动协调 (proactive-coordination) | proactive_coordination_gui.py | 中：未触发 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-pages/after/proactive-coordination-light.png) / [图](screenshots/batch-e-pages/after/proactive-coordination-dark.png) | — |
| 快捷命令 (quick-commands) | quick_commands_gui.py | 中：仅显示，未触发 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-pages/after/quick-commands-light.png) / [图](screenshots/batch-e-pages/after/quick-commands-dark.png) | — |
| 快速控制 (quick-control) | quick_control_gui.py | 中：监测按钮未触发 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-pages/after/quick-control-light.png) / [图](screenshots/batch-e-pages/after/quick-control-dark.png) | — |
| 运行窗口与快速切换 (running-windows) | window_gui.py | 高：未切换窗口 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-pages/after/running-windows-light.png) / [图](screenshots/batch-e-pages/after/running-windows-dark.png) | — |
| 运行窗口／工作空间标签页 (running-windows-workspaces) | window_gui.py Notebook | 高：未切换 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-tabs/after/running-windows-workspaces-light.png) / [图](screenshots/batch-e-tabs/after/running-windows-workspaces-dark.png) | — |
| 情境卡编辑器 (scenario-editor) | scenarios_gui.py | 中：未提交 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-dialogs/after/scenario-editor-light.png) / [图](screenshots/batch-e-dialogs/after/scenario-editor-dark.png) | — |
| 情境建议 (scenarios) | scenarios_gui.py | 中：未提交动作 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-pages/after/scenarios-light.png) / [图](screenshots/batch-e-pages/after/scenarios-dark.png) | — |
| 设置与状态 (settings) | settings_gui.py + ui_preferences.py | 低：偏好保存 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-pages/after/settings-light.png) / [图](screenshots/batch-e-pages/after/settings-dark.png) | — |
| 快捷键编辑弹窗 (settings-shortcut-editor) | settings_gui.py | 中：未保存 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-dialogs/after/settings-shortcut-editor-light.png) / [图](screenshots/batch-e-dialogs/after/settings-shortcut-editor-dark.png) | — |
| 技能、应用与任务 (skills-apps-tasks) | app.py / 现有中心路由 | 高：未触发登记或启动 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-pages/after/skills-apps-tasks-light.png) / [图](screenshots/batch-e-pages/after/skills-apps-tasks-dark.png) | — |
| 应用登记标签页 (skills-apps-tasks-apps) | skills/apps/tasks 中心 Notebook | 高：未触发 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-tabs/after/skills-apps-tasks-apps-light.png) / [图](screenshots/batch-e-tabs/after/skills-apps-tasks-apps-dark.png) | — |
| 技能标签页 (skills-apps-tasks-skills) | skills/apps/tasks 中心 Notebook | 中：渲染 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-tabs/after/skills-apps-tasks-skills-light.png) / [图](screenshots/batch-e-tabs/after/skills-apps-tasks-skills-dark.png) | — |
| 任务与权限记录标签页 (skills-apps-tasks-tasks) | skills/apps/tasks 中心 Notebook | 高：仅合成 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-tabs/after/skills-apps-tasks-tasks-light.png) / [图](screenshots/batch-e-tabs/after/skills-apps-tasks-tasks-dark.png) | — |
| 工作流中心 (workflow) | workflow_gui.py | 高：未批准或执行 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-pages/after/workflow-light.png) / [图](screenshots/batch-e-pages/after/workflow-dark.png) | — |
| 工作流审批预览 (workflow-approval-preview) | workflow_gui.py | 高：未批准 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-dialogs/after/workflow-approval-preview-light.png) / [图](screenshots/batch-e-dialogs/after/workflow-approval-preview-dark.png) | — |
| 工作流编辑器 (workflow-editor) | workflow_gui.py | 高：未保存/执行 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-dialogs/after/workflow-editor-light.png) / [图](screenshots/batch-e-dialogs/after/workflow-editor-dark.png) | — |
| 工作空间与剪贴板 (workspace-clipboard) | automation_gui.py | 高：未确认或执行 | 已批准基准，保持原样 | [图](screenshots/batch-e-pages/after/workspace-clipboard-light.png) / [图](screenshots/batch-e-pages/after/workspace-clipboard-dark.png) | — |
| 剪贴板文本标签页 (workspace-clipboard-text) | automation_gui.py Notebook | 高：未读写剪贴板 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-tabs/after/workspace-clipboard-text-light.png) / [图](screenshots/batch-e-tabs/after/workspace-clipboard-text-dark.png) | — |
| 添加常用入口 (workspace-favorite-add) | automation_gui.py | 中：未提交 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-dialogs/after/workspace-favorite-add-light.png) / [图](screenshots/batch-e-dialogs/after/workspace-favorite-add-dark.png) | — |
| 常用入口标签页 (workspace-favorites) | automation_gui.py Notebook | 中：渲染 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-tabs/after/workspace-favorites-light.png) / [图](screenshots/batch-e-tabs/after/workspace-favorites-dark.png) | — |
| 工作空间启动预览 (workspace-launch-preview) | automation_gui.py | 高：未确认 | 统一样式已应用并实渲染；总视觉审核待定 | [图](screenshots/batch-e-dialogs/after/workspace-launch-preview-light.png) / [图](screenshots/batch-e-dialogs/after/workspace-launch-preview-dark.png) | — |

## 未逐一截图的系统原生对话框
静态扫描为 messagebox 236、simpledialog 6、filedialog 4，共 **246 个调用点**。它们由 Tk/Windows 原生对话框实现，不属于上述自定义 Toplevel；本轮未逐个触发业务分支，标记 **PARTIAL / NOT CAPTURED individually**。真实主题表现、长文换行和返回焦点待人工交互审查。

“统一样式已应用并实渲染”不等于产品负责人逐页视觉签字。截图只证实真实 Tk 渲染；未执行危险按钮、确认或提交。