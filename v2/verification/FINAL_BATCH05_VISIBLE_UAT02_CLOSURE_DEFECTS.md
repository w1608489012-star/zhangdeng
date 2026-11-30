# FINAL-BATCH05 VISIBLE-UAT02 CLOSURE 集中缺陷账本

时区：Asia/Shanghai (UTC+8)。继承 RESUME 账本 D-UAT02-01～08、S-UAT02-01～03。本轮只验收、定位、分类，不修改产品源码。不以日志级别代替严重程度。关闭期 TypeError 不与本跑其他 QML TypeError 混为一谈。

## 严重

本轮无新严重项。两会话 WM_CLOSE 后 child/launcher 退出码均为 0，TEMP 均已释放。未再现 0xC0000005。

## 一般（继续 OPEN / 已定位）

| ID | 分类 | 摘要 | 定位 | 说明 |
|---|---|---|---|---|
| D-UAT02-01 | 生命周期 / 既有 OPEN | 关闭期 HomePage TypeError | 既有关闭期档案 | 不在本验收修复。不与 D-UAT02-05/08 混为一谈。 |
| D-UAT02-02 | 生命周期 / 既有 OPEN | 偶发退出 0xC0000005 | 既有档案 | 本轮未再现，继续 OPEN。 |
| D-UAT02-03 | 纯技术债 | ZDButton.qml 信号参数注入已弃用 | `ZDButton.qml:24` `Keys.onPressed: {` 使用未声明的 `event` | Qt 已弃用向处理器注入参数。应用仍可用。不修复。 |
| D-UAT02-04 | 运行期业务错误（无服务时） | AutomationPage 无法将 undefined 赋给 bool | `AutomationPage.qml:814/823`：`visible: root.automationBridge.runDetails && …` | `undefined && x` 结果为 undefined，不能赋给 bool。无 automation lab 时出现。不修复。 |
| D-UAT02-05 | 运行期业务错误 | PersonalKnowledgePage `capturedKind` ReferenceError | `PersonalKnowledgePage.qml:818–904` 在对话框内容里直接写 `capturedKind`，未写 `confirmationDialog.capturedKind` | 打开私人资料确认相关 UI 时求值失败。不修复。与关闭期 TypeError 不同。 |
| D-UAT02-06 | 无服务连接时的页面属性异常 | 设备/窗口/工作流页 undefined 赋值 | 见 RESUME 会话 2 stderr：DeviceTrendsPanel、DeviceLivePanel、WindowSwitchPage、WorkflowCenterPage | 页面仍可打开。本轮无 lab 再次打开同类页时仍可能出现。不修复。 |
| D-UAT02-07 | 生命周期 | App.qml 命令面板关闭路径 commandNav 空引用 | `App.qml` 快捷键与绑定直接使用 `commandNav.paletteOpen` / `resultCount` / `selectedIndex` 等，关闭过程中可能为 null | 属生命周期空引用，不是关闭期那条 HomePage TypeError。不修复。 |
| D-UAT02-08 | 生命周期 | HomePage.qml 对 `enabled` 的空引用 | `HomePage.qml:70/365` 在 `workspaceHistory` 可能为 null 时读 `enabled`；`466` 在 `scenarioInsight` 为 null 时因 `typeof !== undefined` 仍会解引用 | 可选 Bridge 缺少 null 守卫。不修复。 |

## 建议 / 可达性

| ID | 状态 | 摘要 |
|---|---|---|
| S-UAT02-01 | 本轮已核验 | 官方 900×650 下「设备与协同」初始底边 903 超出窗口 860。滚轮 3 步后中心进入可见区，SendInput 真实鼠标点击到达「全部工具」。保留为窗口尺寸下的折线说明，不再作为未验证阻塞。未改显示设置。 |
| S-UAT02-02 | 合同，非缺陷 | 「Enter 不会自动选择第一项」本轮 N-03 再次证实。 |
| S-UAT02-03 | 已说明 | 前轮口袋 `pywinauto.mouse.click` 报 COM「事件无法调用任何订户」。本轮改用 Win32 SendInput 后点击成功。视为工具路径问题，不记产品 FAIL。 |

本轮无新增编号缺陷。上述项均不在本轮修复。
