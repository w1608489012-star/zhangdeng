# PLS-001 至 PLS-006 直接关联逻辑矩阵

| ID | 逻辑责任 | 候选实现 | 证据 / 限制 |
|---|---|---|---|
| PLS-001 | 正式会话状态不得继承演示默认值 | `v2/app/shell_bridge.py` 根据 `session_mode` 初始化正式、演示、临时测试状态 | 静态检查可见三分支；真实会话装配未运行（ENV-BLOCKED） |
| PLS-002 | 关窗文案按正式与临时会话分流 | `v2/app/qml/App.qml` 的 `sessionScopeSummary()`、`displayCloseGuardMessage()` 与关窗提示区分 `product/demo/isolated_*`；守卫代码未改 | 源码差异检查；关窗阻断/草稿路径未运行 |
| PLS-003 | 迁移结果码与隐私告知 | `migrate_profile_gui.py` 对已知状态显式映射，未知状态安全显示“结果待核对”；原始异常写日志；授权停用、任务不恢复、来源不变与完整备份范围可见 | GUI 静态检查；Qt向导和真实隔离迁移未运行；迁移服务逻辑未改 |
| PLS-004 | 设置页重命名预览状态必须来自真实能力 | `SettingsPage.renameStatus()` 读取 `fileRenamePreview.enabled/readOnlyMode`；目录说明同步为已授权只读预览、真实修改未开放 | 源码检查；正式 Bridge 装配未运行 |
| PLS-005 | 结构化事实与用户文案解耦 | 自动化/协调/工作流状态做展示映射；工作流空结果依赖 `listReadSucceeded`、`listReadCount`、`items`、筛选条件及 unresolved，不用状态文案决定事实；状态正则仅用于警示级别 | 源码检查通过；无运行态空结果矩阵证据；Qt6阻断 |
| PLS-006 | Qt6 undefined-to-bool 绑定 | 工作流授权、停用、预览按钮对 `selectedDetail` 使用显式 `Boolean(...)`；审批入口整体转为布尔值 | 源码检查确认3个绑定完成修改；Qt6告警复测未运行 |

所有6项当前均为实现候选，不由本报告自行关闭。
