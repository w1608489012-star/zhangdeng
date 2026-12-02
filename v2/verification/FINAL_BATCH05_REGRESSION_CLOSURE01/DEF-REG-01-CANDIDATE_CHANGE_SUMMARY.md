# DEF-REG-01 候选差异摘要

产品文件：`v2/app/domain/workflow_center_lab.py`

候选提交：`d060eb26f3d7c76c8721fd7a6cb725ae705b2888`

与父提交 `4a1f2638a317c4b7f27cba24556b7bc8f6956508` 相比：43 行新增、7 行删除；仅此一个产品文件变化。

1. 引入 `contextmanager`。
2. 将 TEMP trigger 原先的无条件保护，改为同时要求连接级 `v2_workflow_edit_guard_active()` 为真、且旧行已启用或获授权。
3. 将 V2 的 `update_workflow`、`delete_workflow` 调用置于专用上下文中，以 `finally` 复位活动状态；创建、V1 其它调用和 V1 源码均未变。
4. 对上下文检测到的重入拒绝作为确定无写入处理；V1 的版本/授权/事务与回滚逻辑未修改。

完整且可应用核对的源码差异保存在 Git：
`git show --format=fuller --stat --patch d060eb26f3d7c76c8721fd7a6cb725ae705b2888 -- v2/app/domain/workflow_center_lab.py`

该候选尚未经过 post-change EE01 验证，也未获独立 L3 审查或 source-pin 同步授权，不得视为通过。
