# FINAL-BATCH05-VISIBLE-UAT02-FINAL-CHECK 集中整改交接账本

时区：Asia/Shanghai (UTC+8)  
范围：D-UAT02-01 至 D-UAT02-12。本轮不修改产品源码。  
不以日志级别代替严重程度。关闭期 TypeError 单独归类，不与其他运行期 TypeError 混为一谈。

分类约定：

- **生命周期**：窗口关闭或可选 Bridge 变为 null 后的空引用。  
- **运行期业务错误**：页面仍打开时的绑定/求值错误，可能影响控件或 AutomationId。  
- **技术债**：已弃用信号参数等，不一定阻断功能。  
- **视觉问题**：本编号账本 01–12 无单独视觉缺陷号；五项 N 项仍待总控视觉裁决。

---

## D-UAT02-01 关闭期 HomePage TypeError（生命周期，既有 OPEN）

- **源码位置**：`v2/app/qml/pages/HomePage.qml`（关闭期既有档案；与 D-UAT02-08 的运行期 `enabled` 空引用分开登记）。  
- **复现条件**：正式窗口 WM_CLOSE 或关闭过程中，Home 相关绑定在对象已拆除后仍被求值。  
- **实际功能影响**：发生在关闭过程，不阻断本轮打开/预览取证。父子进程仍以退出码 0 结束。  
- **最小修复建议**：对可选 Bridge / 页面属性做 null 守卫，或在销毁顺序上先断开绑定再拆对象。  
- **对应回归责任**：关闭路径；工作台 page 打开回归时需同时观察关闭期日志。  
- **本轮**：仍 OPEN。不与 D-UAT02-09–12 或 App.qml 关闭期条目混记。

## D-UAT02-02 偶发退出访问冲突 0xC0000005（生命周期，既有 OPEN）

- **源码位置**：未在本轮定位到单一 QML/Python 行（既有档案）。  
- **复现条件**：历史会话偶发；本轮全部正式会话（设备 pass1–3、技能 pass1–3）child / launcher 退出码均为 0，未再现。  
- **实际功能影响**：再现时可能异常退出。本轮未发生。  
- **最小修复建议**：保留关闭路径崩溃转储与退出码监控；定位后修复悬挂回调或已销毁 QObject 访问。  
- **对应回归责任**：所有正式会话的 WM_CLOSE 与退出码核验。  
- **本轮**：继续 OPEN，未再现。

## D-UAT02-03 ZDButton 信号参数「event」未声明（技术债）

- **源码位置**：`v2/app/qml/components/ZDButton.qml:24`（约）。日志：`Parameter "event" is not declared`。  
- **复现条件**：使用 ZDButton 的页面加载或按键转发时。  
- **实际功能影响**：Qt 信号参数注入已弃用警告/错误；本轮未见其单独阻断打开或预览。不因日志级别判轻或判重。  
- **最小修复建议**：按当前 Qt 信号约定声明 `event` 参数，或改为无参/显式函数处理器，去掉隐式参数注入。  
- **对应回归责任**：通用按钮交互（含对话框上的 ZDButton）。  
- **本轮**：仍开放，未修。

## D-UAT02-04 AutomationPage undefined 赋给 bool（运行期业务错误）

- **源码位置**：`v2/app/qml/pages/AutomationPage.qml` 约 `:814` / `:823`。  
- **复现条件**：打开自动化页时。  
- **实际功能影响**：绑定告警；页面仍可打开。本轮未重跑自动化 lab（该项 LAB01 已 PASS 打开/查看）。  
- **最小修复建议**：给相关属性提供确定的 bool 默认值，避免把 undefined 赋给 bool。  
- **对应回归责任**：自动化相关 page / UI 打开责任。  
- **本轮**：仍开放，未修。

## D-UAT02-05 PersonalKnowledgePage `capturedKind` ReferenceError（运行期业务错误）

- **源码位置**：`v2/app/qml/pages/PersonalKnowledgePage.qml:818–904`，对话框内容直接写 `capturedKind`，未写 `confirmationDialog.capturedKind`。  
- **复现条件**：打开私人资料确认相关 UI 时求值失败。  
- **实际功能影响**：确认相关绑定失败。本轮未重跑 knowledge lab，五个 static_only 仍锁定。  
- **最小修复建议**：改为限定在对话框对象上的 `capturedKind`（或等价 id 限定）。  
- **对应回归责任**：私人资料确认/预览类 UI（非真实资料访问）。  
- **本轮**：仍开放，未修。与关闭期 TypeError 不同。

## D-UAT02-06 无对应 lab 时设备/窗口/工作流页 undefined 赋值（运行期业务错误）

- **源码位置**：DeviceTrendsPanel、DeviceLivePanel、WindowSwitchPage、WorkflowCenterPage（见 RESUME 会话 stderr）。  
- **复现条件**：官方 isolated-db 未加对应 lab 仍打开这些页时。  
- **实际功能影响**：页面标题仍可到达；空态绑定告警。LAB01 在 lab 上下文把更具体的复现拆到 D-UAT02-09–12，不合并关闭。  
- **最小修复建议**：空历史/无 lab 时为模型提供空对象或显式默认值。  
- **对应回归责任**：设备/窗口/工作流页打开。  
- **本轮**：仍开放，未修。

## D-UAT02-07 App.qml 命令面板路径 commandNav 空引用（生命周期）

- **源码位置**：`v2/app/qml/App.qml` 快捷键与绑定直接使用 `commandNav.paletteOpen` / `resultCount` / `selectedIndex` / `catalogNotice` / `query` / `status` / `enabled` 等。  
- **复现条件**：RESUME 中见于 Ctrl+K 关闭路径；本轮及 LAB01 在 WM_CLOSE 后 stderr 再次出现同类 `of null`。  
- **实际功能影响**：关闭或面板拆除过程中的 TypeError。不阻断本轮预览/取消取证。退出码仍为 0。  
- **最小修复建议**：所有 `commandNav.*` 读取加 null 守卫，或在拆卸前先断开绑定。  
- **对应回归责任**：命令面板（N-03 已验收的合同不在本轮重做）；关闭路径。  
- **本轮**：仍开放。WM_CLOSE 后同类条目归「关闭期错误」，不另开新号，也不并入 D-UAT02-09–12。

## D-UAT02-08 HomePage.qml 对 `enabled` 的空引用（运行期 / 可选 Bridge）

- **源码位置**：`v2/app/qml/pages/HomePage.qml:70/365` 在 `workspaceHistory` 可能为 null 时读 `enabled`；`:466` 在 `scenarioInsight` 为 null 时因 `typeof !== undefined` 仍会解引用。  
- **复现条件**：回到工作台/口袋阶段，可选 Bridge 未接入或已拆除。  
- **实际功能影响**：工作台仍可显示；日志中出现 TypeError。  
- **最小修复建议**：`workspaceHistory && workspaceHistory.enabled` 形式的真正 null 守卫；修正 `scenarioInsight` 判断。  
- **对应回归责任**：工作台 / 口袋打开。  
- **本轮**：仍开放，未修。与 D-UAT02-01 关闭期 HomePage 条目分开。

## D-UAT02-09 DeviceTrendsPanel 空历史绑定（运行期业务错误，LAB01 新观察）

- **源码位置**：`v2/app/qml/pages/DeviceTrendsPanel.qml:399` TypeError：Cannot read property `cutoffUtc` of undefined；`:93` / `:101` Unable to assign undefined。  
- **复现条件**：`--dev-device-lab` 打开设备页/历史趋势（0 条采样）时。本轮设备会话 stderr 再次出现。  
- **实际功能影响**：趋势分节仍可打开；不阻断健康确认对话框取证。  
- **最小修复建议**：空历史时为 cutoff 与相关属性提供默认对象/空值。  
- **对应回归责任**：page-10 / 历史趋势打开（LAB01 已作打开/查看 PASS）。
- **本轮**：再次观察到，不修复。不是关闭期错误。

## D-UAT02-10 DeviceSelfCheckPanel join / PyObjectWrapper（运行期业务错误，LAB01 新观察）

- **源码位置**：`v2/app/qml/pages/DeviceSelfCheckPanel.qml:73` / `:79` TypeError：Property `join` of object `QVariant(PySide::PyObjectWrapper, …)` is not a function。  
- **复现条件**：设备自检相关状态更新；本轮设备会话进入设备页时再次出现。  
- **实际功能影响**：自检页仍可展示；不阻断健康记录路径。  
- **最小修复建议**：Python 侧把需 `join` 的值转成真正的 JS/字符串数组，或 QML 侧对非数组做防护。  
- **对应回归责任**：设备自检打开/查看。  
- **本轮**：再次观察到，不修复。不是关闭期错误。

## D-UAT02-11 DeviceLivePanel 赋值 undefined（运行期业务错误，LAB01 新观察）

- **源码位置**：`v2/app/qml/pages/DeviceLivePanel.qml:130` Unable to assign `[undefined]` to QString。  
- **复现条件**：`--dev-device-lab` 加载监测页。本轮再次出现。  
- **实际功能影响**：监测页仍可显示「尚未开始」占位；本轮未启动持续监测。  
- **最小修复建议**：为该 QString 属性提供空字符串默认值。  
- **对应回归责任**：设备监测页打开（未授权持续监测）。  
- **本轮**：再次观察到，不修复。不是关闭期错误。

## D-UAT02-12 WindowSwitchPage `index` 未定义（运行期业务错误，LAB01 新观察）

- **源码位置**：`v2/app/qml/pages/WindowSwitchPage.qml:150` ReferenceError：`index is not defined`；`:337` / `:338` Unable to assign undefined to QString。  
- **复现条件**：`--dev-window-lab` 打开运行窗口页、刷新合成列表时。本轮未重跑窗口 lab。  
- **实际功能影响**：`runtimeWorkspace_*` AutomationId 未能按 index 生成，UIA 定位工作空间行失败；截图中「工作空间运行视图」与合成工作空间 A/B 仍可见。未执行真实窗口切换。  
- **最小修复建议**：在生成 AutomationId / 文本的委托中提供 `index`（或改用 `model.index` / required property）。  
- **对应回归责任**：运行窗口 / 工作空间视图打开（LAB01 已作打开/查看 PASS）。  
- **本轮**：继承，未重测，未修。

---

## 关闭期错误（单独归类，不开新缺陷号）

本轮设备与技能会话 WM_CLOSE 后，stderr 再次出现：

- `App.qml`：`commandNav` 相关 `paletteOpen` / `enabled` / `resultCount` / `results` / `selectedIndex` / `catalogNotice` / `query` / `status` / `currentPage` / `modeLabel` of null。  
- 对应页面在拆除后的空引用，例如 `Device*Panel`、`AllFeaturesPage`、`PersonalSkillsPage.qml`（`writable` / `enabled` / `workspaceChoices` / `targetChoices` / `setPageActive` of null）。

这与既有关闭期 TypeError 同类，不与 D-UAT02-09–12 混记，也不因为日志条数多而另判严重级。本轮所有正式会话父子进程退出码均为 0，TEMP 已释放。

## 本轮未新增编号缺陷

- 取证输入中，pywinauto `send_keys` 会吞掉连字符后的字符（标题显示为 `FINAL--HECK--YNTHETIC--BS`）。这是自动化输入工具问题，不是产品缺陷；技能输出名因避开连字符而完整。  
- 设备 Tab 的 UIA Invoke 不能切换 StackLayout、目录 `featureAction_personal-skills` 在未滚动的「全部工具」树中可能找不到：属取证方法事实，本轮改用真实鼠标 / `nav_personal-skills`，不新开缺陷号。  
- 未把快捷键管理中心缺口写入本账本新号；缺口仍只在 LAB01 附加快捷键核查报告中，暂不施工。

## FIX02 勘误记录

原交接账本将 D-UAT02-09 的历史趋势页码写为 page-11；本次依据正式页面映射更正为 page-10。此处只更正责任页码，不改变原缺陷描述、复现记录或其历史状态。
