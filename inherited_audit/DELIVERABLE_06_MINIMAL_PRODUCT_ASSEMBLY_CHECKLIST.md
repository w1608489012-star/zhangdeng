# 交付物 06｜最小完整产品装配施工清单与 `FUNC-15` 范围核对

> **声明**：本轮不修改任何装配文件、不开放正式执行权限；以下为未来在安全整改全部 PASS 后，向总控申请的**最小且有限的装配范围**。

## 一、最小完整产品装配文件清单（保持 43 项稳定入口与 V0.16 蓝天/星夜双主题不变）

| 序号 | 目标文件 | 精确最小改动职责 | 严格边界约束 |
|---|---|---|---|
| 1 | `v2/app/domain/file_organization_bridge.py` | 补齐只读恢复列表/观察详情属性、`confirmRecoveryReview`（`recovery_reviewer` 审计）槽位、双目录授权与技能开关只读查询/受控确认槽位、以及 `prepareClose()` 锁存态披露。 | 严禁暴露路径式写接口或跳过双重确认；默认仍保持 `execution_enabled=False` 直至独立开放令。 |
| 2 | `v2/app/main.py` | 在持久化 `product` / 获批隔离档案装配路径构造 `FileOrganizationStore`（profile-local `file_organize_v1.sqlite3`）、`FileOrganizationPermissions`（接线 `change_callback=executor.notify_authorization_changed`）、`WindowsFileSystem`、`FileOrganizationPlanner`、`FileOrganizationExecutor`（默认 `execution_enabled=False` 直至正式开放令）与 `FileOrganizationBridge`；注册 `setContextProperty("fileOrganization", ...)`；将 `("file-organization", file_organization.prepareClose)` 纳入统一关窗协调列表（第 866–879 行）并在退出时安全执行 `store.checkpoint_and_close()`。 | `demo` 与无关实验会话零构造、零写 sidecar；绝不触碰 V1 `LocalStore` 或 `PermissionService`。 |
| 3 | `v2/app/qml/pages/FilesPage.qml` | 在现有 `files` 页面（不新增第 44 个稳定入口）扩展整理规划卡片：展示 `file.organize` 独立双目录授权状态（源/目标角色与递归范围独立展示）、首次复核表面、最终确认表面（含跨卷“复制并保留来源”风险提示与“取消不回滚”说明）、逐项终态回读表与只读恢复核验/人工确认面板。 | 严格沿用现有 V0.16 蓝天/星夜双主题与双密度；保持 `file-rename-preview` 为只读（`FILE-CORE03 LOCKED`）。 |
| 4 | `v2/app/qml/pages/FeatureCatalog.js`（及如需要的 `shell_bridge.py`） | 仅在**正式产品执行能力开放令**签发时，按真实服务可用性动态更新 `files` 条目能力描述（不新增/删除 43 项稳定 ID，保持 `file-rename-preview` 仍为 `review_pending`/锁定）。 | 隔离施工阶段可暂不改动，防止在未开放前误报“已可用”。 |

## 二、`FUNC-15` 原始范围与跨卷移动剩余责任核对

- **已完成并关闭**：`FUNC-15` 只读扩展名归类建议与只读规划阶段（A 阶段，已于 REVIEW03 收口）。
- **本轮在建（V2.1 首版保守执行范围）**：同卷跨父目录移动（`same_volume_move`）+ 跨卷复制并保留来源（`cross_volume_copy_keep_source`）+ 确认后按句柄相对新建缺失分类子目录。
- **明确保留为后续产品决策/非首版责任**：跨卷“复制后删除来源”不在 V2.1 首版授权内；正式开放前须由产品负责人书面签认接受首版跨卷“复制并保留来源”作为 `FUNC-15` 交付语义（或另行立项审批高风险跨卷删源合同）。`FILE-CORE03`（同父目录批量重命名）继续保持 `LOCKED`，与 `FUNC-15` 严格解耦。
