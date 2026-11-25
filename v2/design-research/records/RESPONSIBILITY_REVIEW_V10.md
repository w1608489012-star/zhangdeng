# 43项责任设计核对（V0.10）

每项索引导航均由浏览器脚本逐项验证。以下为设计级分类，不是逐项业务验收；代表性样机也可能欠缺子视图、完整操作、数据与异常场景。返回路径、所有权限边界与全部状态未逐项实测。

| ID | 名称 | 候选位置 | 索引导航 | 设计分类 |
|---|---|---|---|---|
| home | 本机工作台 | 工作台 / 首页 | PASS | 代表性界面或交互，未逐项验收 |
| navigation | 导航与功能目录 | 全部工具 / 分类 | PASS | 代表性界面或交互，未逐项验收 |
| quick-commands | 快捷命令 | 全局命令面板 | PASS | 代表性界面或交互，未逐项验收 |
| quick-control | 快捷控制 | 全部工具 / 快捷控制 | PASS | 代表性界面或交互，未逐项验收 |
| workspace-clipboard | 工作空间与剪贴板 | 工作空间 / 工具关联 | PASS | 代表性界面或交互，未逐项验收 |
| workspace-clipboard-text | 剪贴板文本 | 工具库 / 剪贴板 | PASS | 代表性界面或交互，未逐项验收 |
| workspace-favorite-add | 添加常用入口 | 收藏 / 添加弹窗 | PASS | 代表性界面或交互，未逐项验收 |
| workspace-favorites | 常用入口 | 首页 / 收藏管理 | PASS | 代表性界面或交互，未逐项验收 |
| workspace-launch-preview | 工作空间启动前计划 | 空间 / 独立预览 | PASS | 代表性界面或交互，未逐项验收 |
| file-rename-preview | 重命名预览 | 文件 / 受限预览 | PASS | 受限视图/状态提示，需深化 |
| file-task-details | 文件任务详情 | 文件 / 任务详情 | PASS | 受限视图/状态提示，需深化 |
| files | 文件工具 | 文件 / 搜索与定位 | PASS | 代表性界面或交互，未逐项验收 |
| device-profile | 设备档案 | 设备 / 档案 | PASS | 代表性界面或交互，未逐项验收 |
| device-trends | 设备历史趋势 | 设备 / 趋势 | PASS | 代表性界面或交互，未逐项验收 |
| diagnostics | 本地自检与报告 | 设备 / 自检 | PASS | 代表性界面或交互，未逐项验收 |
| health-question-confirmation | 健康问题确认 | 设备 / 确认弹窗 | PASS | 代表性界面或交互，未逐项验收 |
| health-records | 健康记录 | 设备 / 记录 | PASS | 代表性界面或交互，未逐项验收 |
| running-windows | 运行窗口 | 应用 / 窗口 | PASS | 代表性界面或交互，未逐项验收 |
| running-windows-workspaces | 工作空间运行视图 | 窗口 / 空间视图 | PASS | 受限视图/状态提示，需深化 |
| skills-apps-tasks | 技能、应用与任务中心 | 应用 / 管理中心 | PASS | 受限视图/状态提示，需深化 |
| skills-apps-tasks-apps | 应用登记 | 应用 / 登记 | PASS | 代表性界面或交互，未逐项验收 |
| skills-apps-tasks-skills | 通用技能目录 | 资料与技能 / 只读目录 | PASS | 受限视图/状态提示，需深化 |
| skills-apps-tasks-tasks | 任务与权限记录中心 | 应用 / 权限与任务 | PASS | 受限视图/状态提示，需深化 |
| personal-knowledge | 私人闪记与资料库 | 资料 / 闪记 | PASS | 代表性界面或交互，未逐项验收 |
| personal-knowledge-index | 本地文本索引 | 资料 / 索引 | PASS | 代表性界面或交互，未逐项验收 |
| personal-skill-editor | 个人技能卡编辑器 | 技能 / 编辑器 | PASS | 代表性界面或交互，未逐项验收 |
| personal-skill-invocation-preview | 个人技能调用预览 | 技能 / 独立预览 | PASS | 代表性界面或交互，未逐项验收 |
| personal-skills | 个人技能卡 | 资料与技能 / 技能 | PASS | 代表性界面或交互，未逐项验收 |
| automation-rule-editor | 自动化规则编辑器 | 自动化 / 编辑 | PASS | 代表性界面或交互，未逐项验收 |
| automation-rules | 自动化规则中心 | 自动化 / 规则 | PASS | 代表性界面或交互，未逐项验收 |
| automation-rules-activity | 自动化活动记录 | 自动化 / 活动 | PASS | 受限视图/状态提示，需深化 |
| automation-rules-runs | 自动化运行记录 | 自动化 / 运行记录 | PASS | 受限视图/状态提示，需深化 |
| automation-workspace-plan | 规则触发的工作空间计划 | 自动化 / 受限计划 | PASS | 受限视图/状态提示，需深化 |
| workflow | 工作流中心 | 全部工具 / 工作流 | PASS | 代表性界面或交互，未逐项验收 |
| workflow-approval-preview | 工作流审批预览 | 工作流 / 预览 | PASS | 代表性界面或交互，未逐项验收 |
| workflow-editor | 工作流编辑器 | 工作流 / 编辑 | PASS | 代表性界面或交互，未逐项验收 |
| coordination | 任务协调 | 全部工具 / 协调 | PASS | 受限视图/状态提示，需深化 |
| insights | 只读洞察 | 协调 / 洞察 | PASS | 受限视图/状态提示，需深化 |
| proactive-coordination | 主动协调 | 协调 / 主动协调 | PASS | 受限视图/状态提示，需深化 |
| scenario-editor | 情境规则编辑器 | 协调 / 情境编辑 | PASS | 代表性界面或交互，未逐项验收 |
| scenarios | 情境建议目录 | 协调 / 建议目录 | PASS | 受限视图/状态提示，需深化 |
| settings | 设置与状态 | 固定设置入口 | PASS | 代表性界面或交互，未逐项验收 |
| settings-shortcut-editor | 快捷键编辑 | 设置 / 快捷键 | PASS | 代表性界面或交互，未逐项验收 |

仍需补齐：文件任务详情与重命名预览、工作流步骤自由编辑/排序及历史、对象级收藏、跨模块返回路径、全部状态/权限合同。现有来源未接入的功能不得伪造数据或执行。
