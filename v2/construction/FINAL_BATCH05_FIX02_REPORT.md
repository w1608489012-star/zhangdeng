# FINAL-BATCH05-FIX02 报告

## 结论

本地集中整改候选已完成定向修复与复核，提交在 `v2-final-batch05`。本轮没有调用 Computer Use、启动正式掌灯窗口、修改 V1、推送远端或运行完整 29 范围回归。Qt 检查均为批准 EE01 入口下的 offscreen 程序测试，不能替代 Grok 后续执行的 Windows 原生实机复验。

父提交：`098967bb420d850a37cee26e1714c490ffcb9a6c`

父 Tree：`0a33d6d22ce672a6493acd90ef649e8dfcf70ebc`

工作分支：`v2-final-batch05`
回退锚点：本报告父提交 `098967bb420d850a37cee26e1714c490ffcb9a6c`；上游验收源码锚点仍为 `15106f881a3452e6116258b9f405c562fa689402`。

## 12 项缺陷处理

| ID | 处理状态 | 根因及处理 |
|---|---|---|
| D-UAT02-01 | 已修，待原生复验 | Home 页可选 Bridge 在窗口关闭/页面拆卸期间仍被绑定读取。为可选能力提供明确安全回退，并在关闭守卫通过后先解除页面和导航连接，再结束 QML 页面生命周期。offscreen 关闭路径测试核对无 QML 错误；Windows 原生关闭复验交后续执行。 |
| D-UAT02-02 | OPEN，未修 | 历史偶发 `0xC0000005` 没有 native 栈或等价根因证据，本轮也未启动正式应用。不能将未复现写成已修复，保留原始退出冲突责任。 |
| D-UAT02-03 | 已修，待原生复验 | ZDButton 使用了未显式声明的信号处理器 `event` 参数。改为显式函数参数，并保留鼠标、Return、数字键盘 Enter、Space、Tab/焦点和 Accessible 激活语义；定向测试验证每种激活只触发一次。 |
| D-UAT02-04 | 已修，待原生复验 | Automation 页面把可选 Bridge 的 `undefined` 绑定到 bool。未连接时改用禁用且不执行的明确回退值，并用连接状态判定 lab 能力；不产生成功回执。 |
| D-UAT02-05 | 已修，待原生复验 | 确认对话框从错误作用域读取 `capturedKind`。绑定改为明确引用 `confirmationDialog.capturedKind`；专项测试保留 Bridge 强引用并检查对话框渲染及 QML 警告。 |
| D-UAT02-06 | 已修，待原生复验 | 无对应实验服务时，设备、窗口、工作流页面访问了未接入对象或不确定值。统一使用明确不可用状态/禁用操作的页面回退，已连接服务仍走原 Bridge；不扩展执行许可。 |
| D-UAT02-07 | 已修，待原生复验 | App 的命令面板快捷键和状态绑定在对象拆除时继续访问 `commandNav`。增加可选对象安全绑定，并在关闭守卫确认后断开导航及命令连接。关闭期间不能继续路由或触发操作。 |
| D-UAT02-08 | 已修，待原生复验 | Home 页用 `typeof` 判断代替了真实 null 检查，且可能读取空 `workspaceHistory` 的 `enabled`。改为显式对象存在性检查和安全默认状态。 |
| D-UAT02-09 | 已修；账本勘误 | 趋势页在空历史下读取不存在的 `cutoffUtc` 并向类型化属性赋 `undefined`。为无历史、无清理服务提供独立空状态及禁用清理路径。历史责任页码从旧交接中的 page-11 更正为 page-10；原历史值未被静默覆盖，文件追加了 FIX02 勘误说明。 |
| D-UAT02-10 | 已修，待原生复验 | QML 对 PySide `PyObjectWrapper` 返回值调用 JavaScript `.join()`。Python Bridge 保持原业务 tuple 合同，另提供供 QML 展示的字符串属性；设备自检测试验证文字内容和无服务状态。 |
| D-UAT02-11 | 已修，待原生复验 | 实时设备页把未连接时的 `undefined` 赋给 QString。提供来自偏好服务的明确间隔标签；无服务时显示不可用说明，不伪造采样值。 |
| D-UAT02-12 | 已修，待原生复验 | 窗口列表 delegate 依赖隐式 `index`，缺少模型项时还向 QString 绑定未定义值。声明 `required property int index`，使用稳定字符串对象名，并为预览文字提供确定值。 |

“已修”表示对应源码和程序性回归完成；每项仍需由 Grok 在正式 Windows 窗口中完成原生复验。D-UAT02-02 不属于已修项。

## 直接验证与回归

### RED / GREEN

- `gui_closure02` RED `20261130T064720926716Z`：14 PASS、1 FAIL，缺少窗口 delegate 的必需 `index`；GREEN `20261130T070436988539Z`：15/15 PASS。
- `gui_closure03` 初始探针 `20261130T064742739161Z` 命中测试源码块标记假设；后续 `20261130T070810204406Z` 暴露测试夹具未持有 Python Bridge 强引用。修正夹具后 GREEN `20261130T070855266951Z`：10/10 PASS。
- `gui_closure04` RED `20261130T064753171701Z`：18 PASS、3 FAIL，暴露可选 Bridge 的空引用/bool 绑定。最终强化错误捕获后 GREEN `20261130T072711489570Z`：21/21 PASS、0 FAIL、0 ERROR。
- `product_realuse09` RED `20261130T064806304592Z`：9 PASS、1 FAIL，暴露未连接设备服务的类型化绑定；另一次 `20261130T070925494788Z` 是测试仍期待旧源码表达式。GREEN `20261130T071026095968Z`：10/10 PASS。
- `final_batch01` `20261130T064815587282Z`：10 项完成、1 项被现有 KNOWLEDGE-CORE02-FIX01 安全插件拒绝，因为子进程不在已审查调用路径内。未绕过门禁；记为 BLOCKED，而非本轮产品缺陷或 PASS。

### 最终源码 Pin 校验

按批准的 EE01 runner 对受影响的 8 个 approved 范围执行最终 `verify`，均为 `VERIFIED`：

| 范围 | 节点 | VERIFY 运行 ID |
|---|---:|---|
| `final_batch01` | 11 | `20261130T072737823528Z` |
| `function_closure02` | 17 | `20261130T072737708646Z` |
| `product_realuse06` | 9 | `20261130T072737719226Z` |
| `product_realuse10` | 13 | `20261130T072737822540Z` |
| `gui_closure02` | 15 | `20261130T072737766692Z` |
| `gui_closure03` | 10 | `20261130T072737857579Z` |
| `gui_closure04` | 21 | `20261130T072737736020Z` |
| `product_realuse09` | 10 | `20261130T072737734799Z` |

没有运行完整 29 范围，不执行任何 `static_only` 范围。批准节点身份和数量未增删；本轮只同步受影响源码 pin 与目录摘要哈希。当前清单为 1,382 个库存节点、34 个命名范围（29 approved、5 static_only）。

既有 Windows symlink 创建限制的 `product_realuse06` 1 项 SKIP 仍按原记录保留；不改变系统策略以消除该 SKIP。

## 测试合同及安全边界

- 解释器/组件：Python 3.12.4、pytest 7.4.4、PySide6 6.8.3。
- Qt 页面检查使用 offscreen；没有真实窗口、DPI 或人工可见交互证据。
- 所有测试经现有 EE01 精确批准入口执行；5 个 `static_only` 范围保持锁定。
- `test_scopes.json` 与 `test_runner.py` 只更新实际受影响的源码/目录哈希；没有改变批准节点、runner 的安全插件命令参数或执行范围。
- 未修改 V1 `src/`、`main`、权限门禁、FILE-CORE03 或外部执行许可。
- runner 原始日志副本按字节保留；其中 runner 输出本身有少量行尾空格，不能为消除 Git whitespace 提示而改写证据。源码、测试清单和报告不引入尾随空格。

## FINAL-CHECK ZIP 与证据差异核对

桌面 ZIP `FINAL_BATCH05_VISIBLE_UAT02_FINAL_CHECK.zip` 以只读方式核查，SHA-256：`c257cf0b133ed5515ff569b7eaca47334749647f2a97b49f436837c0d0381b7c`。原 Git 归档 73 项清单与 Git 中对应内容一致。ZIP 是不完整且发生同名路径扁平化的副本：17 张视觉 PNG 与其视觉清单 17/17 匹配；另有 5 张 ZIP 平面路径截图哈希不同，但逐一匹配 Git 中 `device-pass1` / `skill-pass2` 的同名历史副本；没有证据表明原始 Git 证据被覆盖或损坏。其余缺少的条目为 ZIP 未收录，不据此删除或改写原始归档。

完整 `SHA256SUMS` 的 ZIP 副本与当前 Git 文件相同。回执引用的旧完整清单哈希对应回执提交之前的父版本；后续提交将回执自身加入清单，因此当前文件哈希变化有提交顺序依据。历史 checksum 不回写。

交接账本 D-UAT02-09 的页码修正已作为显式勘误保留。修正后文件 SHA-256：`cf35a2fb3087e07f021077b2efec82bbfc9856e2199ae2d811b656164ab5d225`。

## 随行观察与保留责任

- 添加常用入口按钮内边距和宽屏四次元口袋布局仅作源码/既有冻结合同核查；未发现需在 FIX02 中追加的实质性改动。本轮没有重新生成或审查视觉截图。
- `product-realuse09-performance.json` 由隔离性能测试刷新，数据只代表此次受控样本，不用于推断长期运行表现。
- D-UAT02-02 访问冲突仍 OPEN；需要后续在授权的原生环境捕获退出码及 native 栈或等价证据后再归因。
- N-02 为总控已裁定 PASS；N-01、N-04、N-05、N-06 仍待补证。N-03 独立样板修复状态继承既有验收，不由本轮替代正式原生验证；N-07 按既有账本状态保留。
- Grok 后续负责 Windows 原生窗口复验。不得把本报告中的 offscreen PASS 描述为真实桌面验收。

## 变更范围

产品代码：`v2/app/domain/device_core04.py`、`v2/app/qml/App.qml`、`v2/app/qml/components/ZDButton.qml`、`v2/app/qml/pages/AutomationPage.qml`、`DeviceLivePanel.qml`、`DevicePage.qml`、`DeviceSelfCheckPanel.qml`、`DeviceTrendsPanel.qml`、`HomePage.qml`、`PersonalKnowledgePage.qml`、`WindowSwitchPage.qml`、`WorkflowCenterPage.qml`。

测试及 Pin：`v2/app/tests/test_device_core02_qml.py`、`test_gui_closure02.py`、`test_gui_closure03.py`、`test_gui_closure04.py`、`test_product_realuse09.py`、`v2/tools/test_runner.py`、`v2/tools/test_scopes.json`。

证据及记录：`v2/tools/evidence/product-realuse09-performance.json`、`v2/verification/FINAL_BATCH05_VISIBLE_UAT02_FINAL_CHECK_HANDOFF_DEFECTS.md`、`v2/verification/FINAL_BATCH05_FIX02_EVIDENCE/`、本报告。

最终 Commit、Tree、Parent 与本报告 SHA-256 以本地提交回执为准。候选仅在本机提交；不推送、不合并、不发布。
