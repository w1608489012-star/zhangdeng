# FINAL-BATCH05-GUI-AUTOMATION-POC01 报告

日期：2026-11-30（Asia/Taipei，UTC+8）

本任务是 Batch05 内部技术可行性验证，不是新施工批次，不是 FIX01，不是 26/43 全量验收，不是 Batch 06。

## 结论先行

**最小真实任务闭环未完整通过。** 在获准的独立 venv 中安装了 pywinauto 0.6.9（UIA backend）。对仅本轮启动的隔离掌灯窗口：可以稳定发现窗口、读取控件树、定位「工作空间」导航按钮、采集截图、用真实键盘 Tab 移动焦点，并正常关闭且释放隔离目录。

但是：

- 语义 UIA `Invoke()` 调用成功，只出现焦点框，**页面仍停在「工作台」**；
- 真实鼠标 `click_input()`（SendInput）调用成功，截图与 Invoke 后相同，**仍未切换页面**；
- 焦点已在 `nav_workspace` 上时发送真实键盘 Enter，**仍未切换页面**。

因此不能把本轮结果写成完整 GUI 导航验收 PASS，也 **不建议现在用该方法替代 Computer Use 或人工页面验收**。未安装 1.0.0b1，未安装 WinApp CLI，未改产品源码。

## 工具来源、版本与许可证（事实）

| 项 | 值 |
|---|---|
| 官方项目 | https://github.com/pywinauto/pywinauto |
| 文档 | https://pywinauto.readthedocs.io/ |
| 安装版本 | **0.6.9**（本机 `pip show` 与 `pywinauto.__version__` 一致） |
| 许可证 | **BSD 3-clause**（`pip show License`、wheel METADATA、发行包 `LICENSE` 均为 BSD 3-clause 文本） |
| 安装位置 | `C:\Users\16084\agent-tools\batch05-poc01-venv\` |
| 创建解释器 | `C:\Users\16084\anaconda3\python.exe`（3.12.4） |
| 实际依赖 | `comtypes==1.5.0`，`pywin32==312`，`six==1.17.0` |
| 使用 backend | `backend="uia"` |

官方掌灯 venv **未被修改**：

- `D:\codex\skill-core01-validation01-env01\venv`：`find_spec('pywinauto')` 为 MISSING，`pip show pywinauto` 为 Package(s) not found。
- `D:\codex\zhangdeng-v2-win11-uat01\.venv-win11-uat`：同样 MISSING / not found。

## 环境与权限（沿用 Phase 1，并经本轮复验）

- 机器：笔墨书香的电脑，用户 `唐梦雨`，配置目录 `C:\Users\16084`。
- 交互控制台 Session **10**，完整性 **Medium**，未提权。
- Windows UI Automation 可用。Bot、启动器、掌灯子进程同属 Session 10。
- 应用始终用官方 venv `D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe` 启动；自动化脚本跑在 poc venv。
- 入口：`v2/app/main.py --dev-isolated-db --dev-window-size 900x650`（经包装器按脚本方式加载，以便记录 Qt 日志；argv 已核验包含上述标志）。隔离根在 `C:\Users\16084\agent-tools\batch05-poc01\runtime-loop-*`，不在 `D:\codex` 或真实 LocalAppData。只清除三个指定变量。

## Git 基线（归档前已核验）

工作树 `D:\codex\zhangdeng-final-batch03`，分支 `v2-final-batch05`（未推送，干净）。

- HEAD `2e5081b6f96f04f3c4a323bf3bd9803d47245b65`
- 产品锚点仍为 `fd4b06fbe44efca8510d76f041b92df8b3d7fdc1` / tree `eeb67476a025470f4f6d6ccec43cbc6f97becc0a`
- `git diff fd4b06fb HEAD -- v2/app src` 为空。本轮未改产品源码。

已阅读树内 DIAG01 与 FOLLOWUP 报告后再测试。

## 最小闭环结果

共两次正式闭环（第二次只修正探测与 DPI，并补做 Enter 激活；不是更换工具）。操作范围仅本轮隔离掌灯窗口。

### 第一次（2026-11-30 10:07:22 Asia/Taipei）

证据目录：`loop-evidence-20261130T100722`。

| 步骤 | 结果 | 证据类型（不得窜改） |
|---|---|---|
| A 启动并取得窗口 | PASS。标题「掌灯」，类名 `Qt683QWindowIcon`，子 PID 10460，HWND 788568 | Win32 EnumWindows + Toolhelp |
| B 首页截图 | PASS。`B-home.png` / `B-home.bmp`。页面标题为「工作台」，侧栏「工作台」为当前项 | 静态截图（PrintWindow） |
| C 识别「工作空间」导航 | PASS。UIA Button，`name=工作空间`，`automation_id=QGuiApplication.appWindow.nav_workspace`，class `ZDButton_QMLTYPE_*`，enabled/visible，矩形约 `[28,195,225,245]`，位于侧栏 | UIA 属性读取 |
| D 点击 | 调用成功但无导航效果。先 `Invoke()`，再 `click_input()` | 语义 UIA Invoke；真实鼠标 SendInput |
| E 核验切换到工作空间 | **未切换**。`currentPageTitle` 仍为「工作台」 | UIA 重读 + 静态截图 |
| F 切换后截图与状态 | PARTIAL。保存了尝试后截图：仍在工作台，但「工作空间」出现焦点框。与 B 的哈希不同，与「已进入工作空间」不符 | 静态截图 + UIA 树 |
| G 无副作用键盘 | 第一次因把 HWND=0 误判为「焦点不在本窗口」而跳过 Tab | 未发送按键 |
| H 正常关闭 | PASS。启动器与子进程退出码均为 0；`temp` 已空；关闭期 TypeError 再现；`app_main SystemExit 0`（第二次核到） | WM_CLOSE + 退出码 + 目录检查 + Qt 日志 |

QML 中该按钮已有 `objectName: "nav_" + route`、`accessibleLabel: label`、`Accessible.name`。Qt 把 AutomationId 写成带前缀的 `QGuiApplication.appWindow.nav_workspace`，仍稳定可定位。

### 第二次（2026-11-30 10:10:22 Asia/Taipei）

证据目录：`loop-evidence-20261130T101022`。自动化进程已设 Per-Monitor DPI 感知。窗口矩形改为与截图一致的 `1143×860`（约 900×650 加窗框后的 125% 物理像素）。`currentPageTitle` 按 id 后缀匹配。

顺序与结果：

1. `Invoke()` 成功 → 标题仍为「工作台」。
2. `SetForegroundWindow` + `click_input()` 成功 → 截图哈希与 Enter 后、最终 F 完全相同，标题仍为「工作台」。
3. UIA 焦点已在 `nav_workspace`（判定已修正）时发送真实键盘 **Enter**（产品 `ZDButton` 对 Enter/Return 有 `clicked()` 处理）→ 仍未切换。
4. 真实键盘 **Tab**：焦点从 `nav_workspace`「工作空间」移到 `nav_files`「文件」，仍留在本应用内，页面仍为「工作台」。`G-after-tab.png` 可见「文件」焦点框。这是无副作用焦点移动，不是页面验收 PASS。
5. `WM_CLOSE`：启动器 0、子进程 0，隔离 `temp` 已空，`SystemExit 0`，关闭期 TypeError 21 条（同类问题，不是本轮修复范围）。

推断（非直接 native 栈证明）：UIA 焦点 / Accessible 焦点框与 Qt `activeFocus` / `onClicked` 未打通。`Invoke` 与 Enter 未能触发 `Sidebar.qml` 中 `onClicked: root.navigate(route)`。`click_input` 至少没有产生可观测的页面切换；第二次中它甚至没有在 Invoke 焦点状态之上再改变像素。未再做第三次点击实验，以免无限循环。未安装第二套工具。

未使用、也不得把下列类型互相冒充：Qt 内部合成事件（本轮没有使用）；完整页面切换（未发生）。

## 能力矩阵

| 能力 | 判定 | 实际证据与限制 |
|---|---|---|
| 窗口发现 | PASS | 两次均在约 1–2 秒内按标题/类名/子 PID 找到窗口 |
| 控件树读取 | PASS | 约 69 个节点，64 个有 name 与 automation_id，framework=Qt |
| 稳定控件定位 | PASS | 侧栏按钮可用 `…nav_workspace` + name「工作空间」+ Button 稳定找到。须匹配后缀，不能只写短名 `nav_workspace`。同类还可定位 `currentPageTitle`、`nav_home`、`nav_files` |
| 语义调用 | PARTIAL | `Invoke()` 不抛错，可造成焦点框；**不能**驱动页面导航 |
| 鼠标操作 | PARTIAL | 已发出真实鼠标 SendInput；**不能**证明击中并激活了导航。第二次鼠标后图像与 Invoke 后一致 |
| 键盘操作 | PARTIAL | Tab 可在侧栏按钮间移动焦点（有截图与 UIA 焦点前后对比）。Enter 未能激活导航 |
| 页面切换核验 | PASS（能力本身） | 可用 `currentPageTitle`、页面文案和截图判定是否离开工作台。本轮判定结果为「未切换」 |
| 截图采集 | PASS | 仅对该 HWND 做 PrintWindow，不是交互 PASS |
| 正常关闭 | PASS | `WM_CLOSE`，双方退出码 0，日志 `SystemExit 0`。关闭期 TypeError 仍 OPEN，但不阻止返回 0 |
| 隔离资源释放 | PASS | 本轮新建 `runtime-loop-*\temp` 关闭后为空。未删除历史残留 |

## 已确认的技术阻断

1. **导航激活阻断（最小闭环 E）**：能定位「工作空间」按钮，三种获准操作（UIA Invoke、真实鼠标、真实键盘 Enter）均未能把页面从工作台切到工作空间。
2. **AutomationId 带 Qt 前缀**：稳定，但测试查询必须按后缀或全名，不能假设等于 QML `objectName`。
3. **QML 子控件 HWND 常为 0**：不能用「有无 HWND」判断焦点是否属于掌灯。
4. 未评估（也不安装）pywinauto 1.0.0b1 的实验性 qt6 backend，或 WinApp CLI。

## 长期自动化验收建议（只建议，不改源码、不改正式测试体系）

- **26 项页面责任 / 43 项入口**：以目前激活能力，**不能**覆盖。识别与截图、启动关闭可以支撑冒烟，不能替代真实页面验收。
- **长期重复运行**：启动、发现窗口、读树、截图、Tab 焦点、正常关闭已较适合重复跑。导航类用例要等激活路径打通后再谈稳定性。
- **建议由总控考虑（不要本轮实施）** 为导航按钮补充或核实 QML `Accessible.onPressAction`（或等价把 UIA Invoke / 可访问焦点与 `clicked()` / `navigate()` 接通），并在文档中写明 AutomationId 的 Qt 前缀规则。不在本轮修改产品源码。
- **独立 GUI 自动化层**：可以先做「启动—树—截图—关闭」观察层，与现有 EE01 回归分工（EE01 继续业务/非 GUI 回归，GUI 层只做窗口级冒烟）。等激活打通后再考虑导航用例。
- **仍需真实人工体验**：视觉层级、主题与密度、键鼠手感、弹窗、以及所有未打通的页面切换与业务操作。
- **是否替代 Computer Use 验收**：**不建议现在替代。** 本方法在本机交互会话中优于箱子桌面 Computer Use（能看到并读取真正的掌灯窗口），可作为互补观察手段；在导航激活打通并经过总控认可之前，不能替代 Computer Use 计划中的交互验收，更不能替代产品负责人的真实 GUI 验收。

## 残留与边界

未删除既有 UAT/DIAG 隔离残留。本轮新建运行时目录在关闭后已清空 TEMP，证据与脚本保留在 `C:\Users\16084\agent-tools\batch05-poc01\`。未合并 main、未推送、未发布、未启动 Batch 06，未宣称 Batch 05 UAT 通过。

## 哈希

正式报告冻结后的 SHA-256 见同批证据中的 `SHA256SUMS.txt`。
