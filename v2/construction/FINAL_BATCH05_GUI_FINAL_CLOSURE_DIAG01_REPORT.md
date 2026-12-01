# FINAL-BATCH05-GUI-FINAL-CLOSURE-DIAG01 报告

## 结论

- 已完成三项责任的源码定位，并提供隔离、可重复的 Bot 复验步骤。
- 已修复工作流连接态的重复状态提示及设置恢复说明；未改动业务行为、权限、页面路由或执行守卫。
- `gui_closure03` 定向回归 10/10 PASS；`gui_closure04` 定向回归 21/21 PASS。均为 Qt offscreen 程序测试，不是 Windows 可见验收。
- 76 项唯一矩阵更新为 75 PASS、1 PARTIAL、0 FAIL、0 BLOCKED。N-05 仍为 PARTIAL；新定位的工作空间草稿导航/关闭保护缺口 C-01 单独登记为 OPEN，不用旧矩阵状态掩盖。
- 本轮未调用 Computer Use、未启动掌灯窗口、未访问正式数据库、真实文件或真实剪贴板。

## 基线及工作树

| 项目 | 身份 |
|---|---|
| 分支 | `v2-final-batch05` |
| 本轮父提交 | `e8ea56da1fbf9f307ecce70d146f55662d614c57` |
| 父 Tree | `b4e7c36510deeefc5876a5a214a4a034218e6e69` |
| 父的 Parent | `1fb0d76ae1951453235ad68d65a81d3df6be0702` |
| 原产品 App Tree | `1fe41c9a32509cfdfbd88f99f3394ce413c9904c` |

开工时已核验上述 Git 对象，受跟踪工作树干净。另有 132 个历史 EE01 未跟踪证据条目；均未删除、覆盖或重命名。本轮生成的 9 份 EE01 摘要与对应日志另行归档。产品源码改动仅限 `SettingsPage.qml` 和 `WorkflowCenterPage.qml`；新增一条既有批准测试范围内的断言，没有增加或删除批准节点。

## A. N-05：工作空间目标列表

**实际实现位置**

- `v2/app/qml/pages/WorkspaceCorePage.qml:401-403`：列表数据源在编辑实验中使用 `draftItems`，否则显示只读 `items`。
- `WorkspaceCorePage.qml:417-418`：独立序号仅在 `userApplicationLabEnabled` 下显示。
- `WorkspaceCorePage.qml:465-466`：上移、下移、移除等操作列由同一状态控制。
- `v2/app/workspace_core_bridge.py:158-160`：`userApplicationLabEnabled` 取决于编辑器和用户应用隔离 fixture 均存在。
- `v2/app/main.py:262-263, 436-438`：`--dev-workspace-user-app-lab` 要求 `--dev-isolated-db`，并向 Bridge 注入该 fixture。

因此 `--dev-window-lab` 是只读窗口列表用途，不会开启可编辑的工作空间目标顺序列表；`--dev-workspace-execution-lab` 使用固定执行 fixture，也不是本列表的可编辑模式。目标排序/移除控件属于用户应用隔离编辑模式。

**最小安全复验**

```powershell
& 'D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe' -u -B v2/app/main.py --dev-isolated-db --dev-workspace-user-app-lab --dev-window-size 900x650
```

使用程序新建的隔离 SQLite 与合成工作空间；如需看到可编辑目标行，可仅在临时实验库中登记仓库固定合成文件 `v2/app/evidence/test_targets/workspace_launch_smoke.exe`（SHA-256：`db374c2e6db8c372bd6393be5fad02c7dede91be960f17f4c61d1b5488540907`）。验证序号、操作列及顺序即可；不要授予启动权限、生成启动预览、确认或启动该程序。此步骤没有访问正式用户数据的必要。

本轮仅定位源码，没有进行可见窗口复验；N-05 继续 PARTIAL，等待 Bot 的原生窗口证据。

## B. 工作流专用工作空间步骤编辑器

- `v2/app/qml/pages/WorkflowCenterPage.qml:649-650`：`workflowWorkspaceFlowEditor.visible` 绑定 `workflowBridge.crossModuleEnabled`。
- `v2/app/domain/workflow_center_lab.py`：`crossModuleEnabled` 只有在工作流跨模块模式和手动运行许可同时有效时才为真。
- `v2/app/main.py:377-379, 537-539`：持久会话依赖 `--dev-workflow-lab`、`--dev-workspace-user-app-lab`、`--dev-app-workspace-persistent`；跨模块编辑器还要求 `--dev-workflow-manual-run`。
- `main.py:304-305, 365-367`：现有 CLI 对这些依赖有显式约束。

所以仅启用 workflow-lab、user-app-lab、persistent 仍看不到专用编辑器，根因是少了 `--dev-workflow-manual-run`。本轮没有增加许可或更改条件。

若后续只核对编辑器显隐，需在一次性 `LOCALAPPDATA` 替身目录中启动，并满足以下既有实验条件：

```text
--dev-isolated-db --dev-workflow-lab --dev-workflow-manual-run --dev-workspace-user-app-lab --dev-app-workspace-persistent --dev-window-size 900x650
```

**许可影响：**`--dev-workflow-manual-run` 不会自动运行工作流，但使经明确确认的 V1 手动运行路径可用；持久会话写入专属 V2 数据目录。查看编辑器只需观察，不应点击授权、运行或恢复执行控件。若 Bot 当前授权不包含这项既有手动运行能力，须先获得明确批准再启动该组合；不要以普通配置模式冒充跨模块编辑器验收。本轮未启动此模式，也未写入持久配置。

## C. 工作空间说明草稿与安全守卫

- `v2/app/qml/pages/WorkspaceCorePage.qml:386-393`：说明输入框为可编辑 `ZDTextField`，用户文本事件连接 `workspaceCore.editDescription(text)`。
- `v2/app/workspace_core_bridge.py:218-221`：Bridge 将编辑传给领域编辑器并发送变更通知。
- `v2/app/domain/workspace_core.py:525, 641`：`dirty` 比较草稿与已保存快照；说明编辑会更新草稿。
- `WorkspaceCorePage.qml:366, 567-580`：界面显示未保存状态，预览受 dirty/stale 约束。
- `v2/app/main.py:491-495, 769-774`：统一 Shell 导航守卫检查工作空间执行适配器的 `navigation_blocked`，没有检查 WorkspaceCore 的 `dirty`。
- `v2/app/qml/App.qml:598` 关闭路径调用执行侧 `prepareClose()`；执行侧关闭检查并不代表编辑器草稿已保存。

**缺陷结论 C-01：OPEN。** 输入框本身可编辑、dirty 计算也存在，问题不在于自动化键盘输入失败或模式下禁用，而是 workspace dirty 没有接入统一离页与关窗守卫。普通导航、快捷命令离页及窗口关闭可能丢弃这份未保存的工作空间说明。未运行可见交互，结论来自真实业务绑定与守卫源码路径核查。

最小建议：将 `workspaceCore.dirty` 纳入统一导航守卫；在守卫阻断时提供继续编辑/明确放弃的处理；窗口关闭复用相同草稿决策。不得静默放弃，也不得因本修复扩大 persistent 模式。此建议未施工，须由后续授权决定。

**可稳定形成草稿的隔离复验路径：**以 `--dev-isolated-db --dev-window-size 900x650` 启动新隔离会话，选择启用的合成工作空间，聚焦 `coreWorkspaceDescriptionInput`，全选并键入无个人信息的测试标记；确认 `coreDirtyState` 显示草稿未保存。该模式不要求 persistent 权限。若原生复验要继续检查离页/关闭行为，只在此一次性合成数据库中操作并记录是否弹出守卫；不要在真实或持久用户工作空间中试验。因当前守卫缺失，关闭会丢弃的只是临时测试草稿，报告必须把它登记为 FAIL/缺陷观察，而不是误称保护通过。

## 文案轻量整改

### 工作流重复状态

`WorkflowCenterPage.qml` 顶部 `workflowCenterStatus` 与空列表区域 `workflowListUnavailable` 在连接且无工作流时会展示相同的 `workflowBridge.status`。现增加对顶部提示的 `id` 引用；顶部状态可见时隐藏重复的列表提示。顶部提示原有可见条件、文本及 warning 判断不变，因此 UNKNOWN、错误、未授权、读取失败等桥接状态仍由原状态提示呈现。没有把失败映射为空态，也没有删除错误反馈。

在既有 `gui_closure04` 测试 `test_workflow_draft_order_preview_and_cancel_are_local_only` 中补充断言：服务连接、列表为空且全局状态已显示时，局部重复提示隐藏、两处文案来源仍一致。依据原代码，修复前两提示的可见条件可能同时成立；本轮没有单独运行修复前测试，因此不声称取得了历史 RED 日志。修改后批准测试通过，作为 GREEN 证据。

### 设置恢复说明

原说明只说恢复主题及密度，与真实恢复范围不符。`SettingsPreferenceService.restoreDefaults()` 会恢复浅色/标准密度，并调用 `saveShortcuts()` 恢复应用内打开/关闭快捷键默认值；未注册系统级热键。确认框的业务数据保护范围不变。现将行内说明改为“恢复主题、内容密度及掌灯应用内快捷键默认值；保存与影响范围见确认框。”确认流程和恢复行为均未改动。

## 测试与 EE01

使用既有隔离 Python 3.12.4、pytest 7.4.4、PySide6 6.8.3 和 EE01 安全入口。最终结果：

| 范围 | Verify | Run | 结果 |
|---|---:|---:|---|
| `gui_closure03` | VERIFIED，10 节点，未执行 | 10 PASS，0 FAIL/ERROR/SKIP | PASS |
| `gui_closure04` | VERIFIED，21 节点，未执行 | 21 PASS，0 FAIL/ERROR/SKIP | PASS |

GUI-03/04 是本轮受影响页面与测试的最小批准范围。测试为 Qt offscreen 程序检查，不是实际 Windows GUI 验收；未执行 29 范围全回归。最终摘要分别为 `ee01-20261201T061748465121Z-summary.json` 和 `ee01-20261201T061758244287Z-summary.json`，收集日志与运行日志位于 `v2/verification/FINAL_BATCH05_GUI_FINAL_CLOSURE_DIAG01_EVIDENCE/ee01/`。相关原始摘要仍保留在 `v2/tools/evidence/`。

`approved_nodes.json` SHA-256 保持 `3e306f1ee43da05e596c4662dd1fef5c0404dcfd3cabd34602a95072ea9f8268`；未增删节点。`test_scopes.json` 仅更新被本轮改动的三个源码哈希 Pin；`test_runner.py` 的 catalog 哈希同步到 `d74c1a789873e82554d38fd01873d0e7b8d158ee88cf18c47e84e3785075d9f5`。安全插件 SHA、runner canonical SHA、批准范围、命令限制和五个 `static_only`（`v2_full`、`knowledge`、`app_security`、`v1_safe`、`v09_safe`）均未改变。

准备阶段曾使用默认 Python 触发依赖预检失败，随后改用项目指定隔离 Python；另一次清单哈希预检失败发生在 runner pin 尚未同步时。同步后两个范围均完成 verify 和 run。失败预检摘要及日志也保留于证据目录，不计入测试 FAIL。

## GUI 矩阵与限制

新增文件 `v2/verification/FINAL_BATCH05_GUI_FINAL_CLOSURE_DIAG01_76_MATRIX.md` 包含 76 个唯一责任行：26 页面、43 稳定 UI ID、7 项 N 责任。当前累计为 75 PASS、N-05 PARTIAL；C-01 是本轮另行定位、尚未修复的安全体验缺口，不用修改历史裁决来隐藏它。

本轮未验：真实 Windows 可见窗口、鼠标键盘交互、N-05 的原生目标列表操作、工作流手动运行模式显隐、DPI、1920×1080。既有 1920×1080 原生条件限制、D-UAT02-02、`final_batch01` BLOCKED、V03B UNRESOLVED 均继续保留。FILE-CORE03 与五项 `static_only` 继续锁定；V1/main 未修改。没有推送、合并、发布或启动 Batch06。

## 本轮变更与最终身份

本轮文件：

- `v2/app/qml/pages/SettingsPage.qml`（说明文案）
- `v2/app/qml/pages/WorkflowCenterPage.qml`（消除重复状态）
- `v2/app/tests/test_gui_closure04.py`（既有节点加精确断言）
- `v2/tools/test_scopes.json`、`v2/tools/test_runner.py`（同步哈希 Pin）
- 本报告、Bot SOP、76 项矩阵及 EE01 证据归档

Git 最终 Commit / Tree / Parent 与本报告 SHA-256 在本文件提交后由交付回执列明。回退锚点为父提交 `e8ea56da1fbf9f307ecce70d146f55662d614c57`；回退时应整组回退本轮产品文案、测试及 Pin 同步，不触碰历史未跟踪证据。
