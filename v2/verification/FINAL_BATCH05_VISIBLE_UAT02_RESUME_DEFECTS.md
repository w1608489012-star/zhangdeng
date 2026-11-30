# FINAL-BATCH05 VISIBLE-UAT02 恢复验收缺陷账本

时区：Asia/Shanghai (UTC+8)。验收期间不修改产品源码。本账本集中登记，不边验收边修复。

关闭期既有 OPEN 项继续保留，不在本账本中关闭。

## 严重

（本跑次新发现无严重项。页面均可由侧栏、快捷键或「全部工具」`featureAction_*` 打开至期望中文标题。两次正式会话 WM_CLOSE 后 child/launcher 退出码均为 0，TEMP 均已释放。）

## 一般

| ID | 摘要 | 证据 | 说明 |
|---|---|---|---|
| D-UAT02-01 | 关闭期 HomePage TypeError（既有 OPEN） | 既有 FIX01 / 关闭期档案 | 不在本验收修复，不与下列新日志混为一谈。本次两份 launcher stderr 未把该关闭期条目当作已关闭。 |
| D-UAT02-02 | 偶发退出访问冲突 0xC0000005（既有 OPEN） | 既有档案 | 本次两会话退出码均为 0，未再现。继续 OPEN。 |
| D-UAT02-03 | ZDButton.qml 信号参数注入已弃用 | launcher-stderr-session1.txt / session2.txt | `Parameter "event" is not declared`。日志级，不修复。 |
| D-UAT02-04 | AutomationPage.qml 无法将 undefined 赋给 bool（约 814/823 行） | 两份 stderr | 打开自动化页时出现。不修复。 |
| D-UAT02-05 | PersonalKnowledgePage.qml `capturedKind` ReferenceError（约 818–904 行） | 两份 stderr | 打开私人资料页时出现。不修复。 |
| D-UAT02-06 | 无 device/window/workflow lab 时打开对应页的 QML undefined 赋值 | launcher-stderr-session2.txt | DeviceTrendsPanel `cutoffUtc`、DeviceLivePanel QString、WindowSwitchPage QString、WorkflowCenterPage bool / anchors-in-layout。页面标题仍正确到达。不修复。 |
| D-UAT02-07 | App.qml 命令面板关闭过程中 commandNav 空引用 TypeError | 两份 stderr | `paletteOpen` / `enabled` / `resultCount` / `results` / `selectedIndex` / `catalogNotice` / `query` / `status` of null。发生在 Ctrl+K 关闭路径，不修复。 |
| D-UAT02-08 | HomePage.qml 对 `enabled` 的空引用 TypeError（约 70/365/466 行） | launcher-stderr-session2.txt | 补充会话回到工作台/口袋阶段出现。与口袋自动化不稳定一并记录，不作为否定人工复验的依据，不修复。 |

## 建议

| ID | 摘要 | 证据 | 说明 |
|---|---|---|---|
| S-UAT02-01 | 官方 900×650 下「设备与协同」口袋部分位于折线以下 | supplement / group-A fold 记录：rect [498,833,680,903]，窗口底边 860 | 真实鼠标中心点需滚动才能点到。未改显示设置。UIA 目录入口可到达「全部工具」。 |
| S-UAT02-02 | 命令面板 Enter 不会自动选择第一项 | 补充检索摘要：「找到 2 项；尚未选择，Enter 不会自动选择第一项。」 | 这是合同，不是缺陷。主跑若在未选择时按 Enter，会停在工作台。自动化必须先方向键/Invoke 候选。 |
| S-UAT02-03 | 本跑次口袋 `real_mouse` 出现 COM「事件无法调用任何订户」 | group-A 与 supplement-catalog 的 pocket JSON | 不记产品 FAIL。FIX01 人工复验已声明四次元口袋通过。自动化方法在本工具链上不稳定。 |

## 明确不是缺陷

- 官方 isolated-db 不加 labs 时，全部工具中多数条目显示「当前会话未连接」，但「打开页面」仍会导航。这是能力状态，不是导航断裂。
- 未打开的 lab/编辑器/审批/索引等嵌套表面记为 NOT_RUN，不是 FAIL。
- 视觉 N 项未自动打 PASS，不是产品失败。
