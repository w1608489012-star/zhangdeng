# FINAL-BATCH00 正式归档与阶段收口

## 裁决与源码身份

本归档依据总控于 2026-11-27 作出的“批准带遗留项收口”裁决。本文记录验收结果与后续责任，不增加产品功能，也不重跑测试。

- 仓库：`w1608489012-star/zhangdeng`
- 正式产品源码提交：`ec559e8a7366e84de56606fe5c5b742ae4405585`
- 正式产品源码 Tree：`ff2d9c696be343871d46d8c4dd0b8887b8e55773`
- 产品提交父级：`3a06a4f2f089f867d56dd4f570d4fa2bc0d2f488`
- 归档文档：本文件；文档所在归档提交与产品源码提交分开记录。文档提交 SHA 由本文件提交后的 Git 回执记录。
- 目标 GitHub 分支：`v2-final-batch00`

产品源码提交和 Tree 已在本机仓库核对一致，工作树在归档前干净。本文仅为文档归档，不改变上述产品源码提交及 Tree。

## 最终验收裁决

以下状态沿用总控裁决及既有报告，未在本次重复执行：

- 官方范围：28/28 PASS。
- 批准测试节点：330 PASS、2 SKIP、0 FAIL。
- 窗口识别独立复核：GO。
- REM-011：接受。
- REM-012：部分通过；下列剩余责任转入后续阶段。

保留既有两项符号链接 SKIP，不将其改写为通过。`v09_safe` 外部来源仍未验证。历史报告、WIP 分支和原始验收证据继续保留。

## 遗留责任登记

### 转入 Batch 01

1. 放弃草稿并关闭后的进程退出验证。
2. 保存成功后的正常导航验证。
3. 导航守卫去重、注销，以及快捷命令重复调用问题。

### 转入正式 GUI 施工与验收阶段

1. 两种窗口尺寸下的下拉弹层实际选择。
2. 非关键视觉与交互优化。
3. 验收驱动准确性改进。

上述事项未完成，不计入本批 PASS。

## 证据与历史保全

保留原始 WIP 与候选分支，不重写历史、不删除工作树或外置证据。既有报告与日志继续作为本归档的佐证：

- `v2/construction/FINAL_BATCH00_REPORT.md`
- `v2/construction/FINAL_BATCH00_FIX01_REPORT.md`
- `v2/construction/FINAL_BATCH00_FIX02_REPORT.md`
- `v2/construction/FINAL_BATCH00_WINDOW_IDENTITY_REPORT.md`
- 外置验收归档：`D:\codex\handoff\final-batch00-clean-candidate\`
- 窗口身份专项证据：`D:\codex\handoff\final-batch00-clean-candidate\window-identity-closeout\`

窗口身份专项自身保留其报告所述边界：定向 7 节点 PASS；实时浮窗复现及 Windows 可见 GUI 未执行。总控的“窗口识别独审 GO”是独立裁决，不把该专项未执行的实机项目改写为已测试。

## GitHub 交付核验

本次通过已连接的 GitHub 读取接口核验了仓库 `w1608489012-star/zhangdeng`：仓库可访问，当前连接报告具备 push 权限；查询时目标分支不存在，指定产品提交也尚未出现在该远端。该结论基于 GitHub 读取结果，不以本机 `origin` 推断远端状态。

本机 `origin` 指向另一条本地验收仓路径，不是 GitHub。对 GitHub URL 的原生 Git 非强制推送尝试因本环境无法解析 `github.com` 而失败，未创建或移动任何远端 ref。因此远端交付状态为 **BLOCKED / NOT_DELIVERED**；不能宣称 GitHub 已收到源码。

待执行的唯一外部交付动作：由可访问 GitHub 的 Bot 将本地 `v2-final-batch00` 分支推送至同名 GitHub 分支，随后从 GitHub 重新读取并核验产品提交 `ec559e8a7366e84de56606fe5c5b742ae4405585`、Tree `ff2d9c696be343871d46d8c4dd0b8887b8e55773` 及归档文档提交身份。不得强推或覆盖其他 ref。若归档文档提交也需同时发布，应一并推送该分支的文档后继提交，并分别核对源码基线和文档提交。

## 保持边界

- V1/main 冻结。
- `FILE-CORE03`：LOCKED。
- `V03B`：UNRESOLVED。
- `REM-005`：MITIGATED。
- 五个 `static_only` 范围继续锁定。
- 不启动 FIX04、Batch 01、额外独审或发布。

本归档完成后，FINAL-BATCH00 进入带上述遗留项的收口状态，等待 Batch 01 正式施工令。