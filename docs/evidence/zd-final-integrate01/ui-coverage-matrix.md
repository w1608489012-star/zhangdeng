# 界面覆盖矩阵｜产品代码 c5f1d41d

截图为精确产品源码 `c5f1d41d60b110c3a2f350b399b91e76c68c03bd` 下的真实 Tk/ttk 程序窗口。绘制通过只证明该窗口可真实显示，不等于该页面业务操作已验收。此前 `642ce369` 截图仅作修改前参考；`642ce369...ca561e43` 比较结果只有证据文档与焦点测试差异，产品运行代码相同。

## 本轮重点页面

| 页面 | 修改前参考 | 当前真实截图 | 当前评估 |
|---|---|---|---|
| 主工作台 | [浅色旧图](../zd-final-uat-prep01/screenshots/home-light-1366x768.png) | [浅色 1366×768](screenshots/home-light-1366x768.png) · [深色 1366×768](screenshots/home-dark-1366x768.png) · [900×650](screenshots/home-900x650.png) | 两主题和紧凑窗口可绘制；无样本显示等待/未知态。顶部入口和运行概况已核对；空态指标文字仍有重复，属轻微 UX。 |
| 工作空间 | [浅色旧图](../zd-final-uat-prep01/screenshots/workspace-light.png) | [浅色](screenshots/workspace-light.png) · [深色](screenshots/workspace-dark.png) · [900×650](screenshots/workspace-900x650.png) | 选择、配置保存、预览/结果步骤更清楚；选择为空时后续操作禁用。实际授权启动仍未在真实账户操作。 |
| 文件工具 | [浅色旧图](../zd-final-uat-prep01/screenshots/file-tools-light.png) | [浅色](screenshots/file-tools-light.png) · [深色](screenshots/file-tools-dark.png) · [900×650 顶部](screenshots/file-tools-900x650.png) · [900×650 底部](screenshots/file-tools-bottom-900x650.png) | 更多筛选可折叠且保留值；目录授权、结果和重命名预览仍显式可见；滚轮和焦点滚动有回归。Win11 普通标准账户重命名不在本截图证据内。 |
| 工作流中心 | [浅色旧图](../zd-final-uat-prep01/screenshots/workflow-center-light.png) | [浅色](screenshots/workflow-center-light.png) · [深色](screenshots/workflow-center-dark.png) | 配置、待确认、记录的步骤顺序更清晰；服务操作由合成测试覆盖，未执行真实外部流程。 |
| 设置中心 | [浅色旧图](../zd-final-uat-prep01/screenshots/settings-light.png) | [浅色](screenshots/settings-light.png) · [深色](screenshots/settings-dark.png) · [900×650](screenshots/settings-900x650.png) | 分类、说明和设置项留白已改善；偏好读写/主题规则自动化测试通过。不同 Windows DPI 未验证。 |
| 设备趋势 | [浅色旧图](../zd-final-uat-prep01/screenshots/device-trends-light.png) | [浅色](screenshots/device-trends-light.png) · [深色](screenshots/device-trends-dark.png) | 无样本时明确显示“暂无有效采样”，不生成零值指标；真实设备样本未采集。 |

## 全部保留页面

每项至少完成一次精确 SHA 的真实窗口绘制与关闭。普通浅色截图已覆盖以下 24 个次级路由；深色图仅为重点页面，其他页的双主题逐页视觉审查为 PARTIAL。

| 页面/路由 | 真实 Tk 截图 | 绘制 | 单页业务实操 |
|---|---|---:|---:|
| 功能导航 | [navigation-light](screenshots/navigation-light.png) | PASS | PARTIAL |
| 快捷控制 | [quick-control-light](screenshots/quick-control-light.png) | PASS | PARTIAL：未调用系统窗口/应用 |
| 快捷命令 | [quick-commands-light](screenshots/quick-commands-light.png) | PASS | PARTIAL：筛选与路由由自动化覆盖，真实按键路径待 UAT |
| 运行窗口 | [running-windows-light](screenshots/running-windows-light.png) | PASS | PARTIAL：未枚举或切换真实系统窗口 |
| 工作空间（任务/收藏/剪贴板标签） | [workspace](screenshots/workspace-light.png) · [favorites](screenshots/favorites-light.png) · [clipboard](screenshots/clipboard-light.png) | PASS | PARTIAL：服务流程合成验证；未改真实剪贴板 |
| 文件工具 | [file-tools](screenshots/file-tools-light.png) | PASS | PARTIAL：合成搜索授权测试；Win11 重命名待验证 |
| 应用与权限 | [apps-permissions](screenshots/apps-permissions-light.png) | PASS | PARTIAL：未启动外部应用或更改真实授权 |
| 任务与权限审计 | [tasks-permissions-audit](screenshots/tasks-permissions-audit-light.png) | PASS | PARTIAL：合成审计数据 |
| 技能中心 | [skills](screenshots/skills-light.png) | PASS | PARTIAL：未运行技能 |
| 自动化规则 | [automation-rules](screenshots/automation-rules-light.png) | PASS | PARTIAL：审批/取消由合成服务测试覆盖 |
| 协调提醒 | [coordination](screenshots/coordination-light.png) | PASS | PARTIAL：未连接真实提示来源 |
| 诊断 | [diagnostics](screenshots/diagnostics-light.png) | PASS | PARTIAL：仅合成状态 |
| 设备档案 | [device-profile](screenshots/device-profile-light.png) | PASS | PARTIAL：真实硬件初始化被禁用 |
| 健康记录 | [health-records](screenshots/health-records-light.png) | PASS | PARTIAL：真实样本未写入 |
| 私人资料库 | [personal-knowledge](screenshots/personal-knowledge-light.png) | PASS | PARTIAL：自动化只用临时合成资料 |
| 个人技能模板 | [personal-skills](screenshots/personal-skills-light.png) | PASS | PARTIAL：自动化只用临时模板 |
| 洞察 | [insights](screenshots/insights-light.png) | PASS | PARTIAL：没有真实历史数据 |
| 情境建议 | [scenario-suggestions](screenshots/scenario-suggestions-light.png) | PASS | PARTIAL：真实建议来源未开启 |
| 主动协调 | [proactive-coordination](screenshots/proactive-coordination-light.png) | PASS | PARTIAL：真实协调服务未开启 |
| 设置 | [settings-light](screenshots/settings-light.png) | PASS | PARTIAL：真实用户重启保持待验 |
| 工作流中心 | [workflow-center-light](screenshots/workflow-center-light.png) | PASS | PARTIAL：真实外部操作未执行 |
| 代表性确认框 | [恢复默认设置确认（选择否）](screenshots/dialog-reset-confirmation-cancelled.png) | PASS | PASS：合成偏好未改变 |

## 环境与限制

- Windows 11 build 26300；1536×864 显示器；Python 3.12.4 x64；Tk 8.6.14。
- 主窗口实际客户区 1366×768；紧凑页面 900×650；弹窗客户区 478×140。
- 监视器缩放 API 报告 125%，但捕获窗口 DPI API 为 96，Tk scaling 为 1.3346469622。截图不能证明真正 125% 高 DPI 呈现；100%、150%、1920×1080 均 NOT VERIFIED。
- 截图仅来自本进程拥有的窗口客户区。全部配置和数据库指向独立合成临时目录；禁用了硬件采样、系统窗口枚举和外部程序启动。
- 文件哈希与像素尺寸见 [capture-manifest.json](capture-manifest.json) 和 [SHA256SUMS.txt](SHA256SUMS.txt)。

