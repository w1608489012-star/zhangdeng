# 集中权限申请：独立隔离 automation-lab / workflow-lab（待批准）

申请对象：产品负责人 / 总控。  
申请人：施工机 `85b0a0b8-8416-4411-9a4e-ec7dcc9a0b47` 上的 FIX02-CLOSURE 复验。  
状态：**待批准。本令令本身不是实验授权，本轮未启动这两个 lab。**

## 申请范围（仅此，一次一个）

1. `--dev-automation-lab`，且必须同时 `--dev-isolated-db --dev-window-size 900x650`。用于核验「已连接服务但无所选运行记录」：打开自动化页、查看空选中态、确认无虚假运行结果或成功回执，然后取消/关闭。
2. `--dev-workflow-lab`，且必须同时 `--dev-isolated-db --dev-window-size 900x650`。用于核验「已连接服务的空预览」及工作空间步骤编辑器（含 `workflowWorkspaceFlowLayout`）布局，只预览/核对与取消。

每个 lab 单独开一次官方隔离窗口，不同时并行，不加第二个 lab。

## 禁止项

- 不实际触发规则，不启停或调度执行。
- 不执行工作流，不批准真实任务，不点确认类「模拟切换 / 保存并执行 / 确认运行」。
- 不加 `--dev-automation-manual-run`、`--dev-automation-schedule`、`--dev-automation-once-schedule`、`--dev-automation-workflow-link`、`--dev-workflow-manual-run`。
- 不加 persistent / user-app / personal-skill 或其它未批准组合。
- 不改系统显示、DPI、分辨率、ACL、WSL，不改 `E:\Projects\zhangdeng`，不写真实 LOCALAPPDATA。
- 隔离目录只落在 `C:\Users\16084\agent-tools\...`。WM_CLOSE 正常关闭，不杀进程。

## 为什么现有已批准 lab 不够

已批准范围仅为：`--dev-device-lab / --dev-file-lab / --dev-window-lab / --dev-app-lab / --dev-knowledge-lab / --dev-skill-lab`，均须配 `--dev-isolated-db`。源码中 `automationLabEnabled` / 工作流隔离配置接入分别绑定 `--dev-automation-lab` / `--dev-workflow-lab`。上轮及本轮在无这两项的官方隔离下，自动化页明确「规则服务未接入」，工作流页明确「当前模式未接入隔离工作流配置」，无法进入「已连接但无所选运行记录」或「已连接服务的空预览」。device/file/window/app/knowledge/skill 均不打开这两条服务连接。本轮未扩权，两项保持待批准。
