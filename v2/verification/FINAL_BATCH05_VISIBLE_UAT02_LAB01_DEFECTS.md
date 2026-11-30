# FINAL-BATCH05-VISIBLE-UAT02-LAB01 缺陷账本

时区：Asia/Shanghai (UTC+8)  
本轮不修改产品源码。关闭期 TypeError 不与其他运行期 TypeError 混为一谈。

## 继承缺陷（仍开放，不在本轮修复）

继续继承 D-UAT02-01 至 D-UAT02-08。位置与原账本一致，其中包括但不限于：

- ZDButton 相关未声明符号 / 事件问题（D-UAT02 既有项）。
- AutomationPage、PersonalKnowledgePage、HomePage、App.qml 等既有 TypeError / 空对象问题。
- 关闭期 TypeError（窗口关闭后 commandNav / 各页 bridge 变为 null）保持 OPEN，单独归类。

S-UAT02-01（900×650 下「设备与协同」初始低于折页）已在 CLOSURE 用真实滚轮验证可达，本轮不再重做验收。

## 本轮新观察到的运行期错误

编号自 D-UAT02-09 起，仅作账本记录，不视为本轮必须整改项（未经授权改源码）。

### D-UAT02-09 DeviceTrendsPanel 空历史绑定

- 位置：`v2/app/qml/pages/DeviceTrendsPanel.qml:399` TypeError：Cannot read property `cutoffUtc` of undefined；`:93` / `:101` Unable to assign undefined。
- 场景：`--dev-device-lab` 打开「历史趋势」并只读刷新（0 条采样）时出现。
- 功能影响：趋势分节仍可打开，空态与「暂无有效数据」可见；不阻断打开/查看取证。
- 不是关闭期错误。

### D-UAT02-10 DeviceSelfCheckPanel join / PyObjectWrapper

- 位置：`DeviceSelfCheckPanel.qml:73` / `:79` TypeError：Property `join` of object `QVariant(PySide::PyObjectWrapper, …)` is not a function。
- 场景：设备自检运行与预览状态更新期间（自检结果仍显示「已完成」）。
- 功能影响：只读自检可完成并展示条目；不阻断打开/查看。预览诊断包按钮文案为「选择位置并创建诊断包…」，本轮未成功写出诊断包。

### D-UAT02-11 DeviceLivePanel 赋值 undefined

- 位置：`DeviceLivePanel.qml:130` Unable to assign `[undefined]` to QString。
- 场景：设备监测页在 lab 下加载。
- 功能影响：监测页仍可显示「尚未开始」与指标占位；本轮未启动持续监测。

### D-UAT02-12 WindowSwitchPage index 未定义

- 位置：`WindowSwitchPage.qml:150` ReferenceError：`index is not defined`；`:337` / `:338` Unable to assign undefined to QString。
- 场景：`--dev-window-lab` 打开运行窗口页、刷新合成列表时。
- 功能影响：`runtimeWorkspace_` AutomationId 未能按 index 生成，UIA 定位工作空间行失败；但截图中「工作空间运行视图」与合成工作空间 A/B 仍可见。未执行真实窗口切换。

## 关闭期错误（单独归类）

各 lab 会话 WM_CLOSE 后，stderr 再次出现 App.qml（paletteOpen / commandNav）以及对应页面（FilesPage、AppsPage、PersonalKnowledgePage、Device*Panel 等）的 `Cannot read property '…' of null`。这与既有关闭期 TypeError 同类，不与上面 D-UAT02-09–12 混记。父子进程退出码均为 0，TEMP 已释放。

## 操作备忘（非产品缺陷）

- 设备 Tab 的 UIA Invoke 不能切换 StackLayout，需真实鼠标。这是取证方法事实，不单独开缺陷号。
- 文件/应用关键表面位于 900×650 折页下，需滚轮后取证。
- 第一轮曾点击「选择位置并创建诊断包…」；事后状态为尚未生成诊断包，隔离树无包文件。不把它写成保存成功，也不扩大为 FAIL。
