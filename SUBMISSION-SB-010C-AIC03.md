# SB-010C-AIC03 候审提交

施工批次：SB-010C-AIC03｜主动协调与低打扰服务  
基线：SB-010B-AIC02，SQLite schema v12  
总控结论：未作判断；提交总控独立复验。

## 基线与工程隔离

- 输入包：`ZhangDeng_AIC03_Cloud_Package.zip`，SHA-256 `cafd62569ed0eb3bbd0bd13dd14df58d95a35a29a59d2bf797f379e7d41a3616`。
- 包内 AIC02 父版 SHA-256：`45146c0b6e2be9b520f7a574401ae30ecc14fbd20876ae839e5ea793f32c89b5`，与施工令基线匹配。
- 修改在独立目录 `super-brain-aic03` 完成；此前 AIC02 工程未覆盖。
- 父版基线全套 664 项已先行通过，结果保存在 `test-results/SB-010C-AIC03-parent-baseline.txt`。

## 实现摘要

- 新增 `src/super_brain/proactive_coordination.py`：有限候选聚合、严格 JSON 偏好 / 状态白名单、哈希去重账本、暂停 / 勿扰、来源订阅和路由复核。
- 新增 `src/super_brain/proactive_coordination_gui.py`：用户主动打开的只读收件箱，显示最多 10 条候选与最多 20 条历史。
- 集成主界面最多 3 条通用摘要，接入现有场景展示校验、自动化运行回调、工作流 Future 完成回调和已有执行器。没有添加轮询线程、计时器、采样器或系统通知。
- 扩展 `WorkflowService.latest_attention_event_time()` 使用实际 schema v12 中的 `workflow_events`，并增加摘要路由选择接口。
- 自动化摘要读取不包含标题、正文或 payload；确认活动会清除旧待关注状态。情境路由在后台重新读取当前建议、证据、卡片版本及持久化抑制状态。
- 持久配置最多 64 KiB / 128 项账本；损坏配置、硬链接和符号链接均安全拒绝。SQLite schema 仍为 v12。

完整架构和限制见 `docs/SB-010C-AIC03.md`。专项、历史回归、全套结果和执行环境见 `TEST-RESULTS-SB-010C-AIC03.md`。

## 交付文件

- 完整源码归档：`SB-010C-AIC03-Cloud.zip`
- SHA-256 清单：`SB-010C-AIC03-Cloud.zip.sha256`
- 全量测试日志：`test-results/SB-010C-AIC03-full-suite.txt`
- 专项测试：`tests/test_sb010c_aic03_proactive_coordination.py`
- 文档：`docs/SB-010C-AIC03.md`

归档 SHA-256：以交付 ZIP 旁的 `SB-010C-AIC03-Cloud.zip.sha256` 校验文件为准。

## 已知限制

- 每个用户开启的工作流 / 自动化来源每次仅读最近 30 条摘要；候选最多 10 条，首页最多 3 条；账本最多 128 项。
- 工作流 / 自动化订阅默认关闭；无 Toast、声音、系统级主动通知。关闭期间不运行，也不补发。
- 原始路由 ID 仅短暂留在服务内存。协调状态文件不保存名称、ID、路径或用户正文。
- 本开发环境为 Linux，无 GUI display 或 Windows 11；真实 Tk、Win32 行为、断网目标机、目标硬件和性能尚未测试，也未进行 Windows 打包。

本批施工至此停止，交总控复验；未启动 AIC04。
