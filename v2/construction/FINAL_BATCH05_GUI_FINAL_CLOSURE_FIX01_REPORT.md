# FINAL-BATCH05-GUI-FINAL-CLOSURE-FIX01 报告

## 结论

已修复工作空间编辑页的未保存草稿导航与关闭保护缺口。程序级隔离测试验证了普通侧栏导航、Ctrl+K、明确放弃、继续编辑、正常关闭，以及现有关闭安全门仍能先行阻断。修复没有自动保存草稿，也没有在其他守卫拒绝时先销毁草稿。

修复前的 RED 证明脏草稿可以未经确认离开编辑页面；它没有证明已保存数据库内容发生丢失。修复后的 GREEN 覆盖该入口并核对隔离 SQLite 事实不变。测试为 Qt offscreen 程序交互，不是 Windows 可见 GUI 验收。

## 基线与来源身份

| 项目 | 核验值 |
|---|---|
| 分支 | `v2-final-batch05` |
| 本轮父 Commit（DIAG01 最新提交） | `60151262698b4be11dd2f2d313e66d7a469ceffa` |
| 父 Tree | `2f930cd5835476bfaf814cd7f13d2e5999804554` |
| 父 Parent | `e8ea56da1fbf9f307ecce70d146f55662d614c57` |
| DIAG01 报告 SHA-256 | `f8d8223c2edd472f80662daa6801761e8390b892f49ff8acdbd6f6fed91af004` |

开工时在指定分支核对了 HEAD、Tree、Parent、DIAG01 报告哈希及受跟踪工作树。工作树的实际 HEAD 是 DIAG01 提交，不是其父提交；132 个历史未跟踪 EE01 摘要当时保留。本轮没有清理、覆盖或改写这些既有记录。批准节点清单逐字节与父提交相同，SHA-256 为 `3e306f1ee43da05e596c4662dd1fef5c0404dcfd3cabd34602a95072ea9f8268`。本次读取到 1,382 个库存节点、380 个获准节点、34 个范围；五个 `static_only` 范围保持不变。

## 根因与 RED 证据

工作空间说明输入通过 `WorkspaceCorePage.qml` 的文本编辑事件更新 `WorkspaceCoreBridge` 草稿，领域编辑器据此报告 `dirty=True`。但主 Shell 导航门此前没有注册工作空间 dirty 检查；页面路由改变时没有弹出草稿保护。因此侧栏与复用 Shell 的命令导航都可离开编辑面。该观察表示编辑面保护缺失，不等同于证明 SQLite 已发生数据丢失。

另一个实际阻碍来自 QML 到 Python 的显式离页预检：`ShellBridge.prepare_navigation()` 和 `navigate_prepared()` 未声明 Qt Slot，QML 无法可靠调用确认后的预检/提交路径。修复为可调用 Slot，并保证一次性放弃授权在预检失败时撤销。

修复前 EE01 RED：`gui_closure04`，Run ID `20261201T065632924010Z`，21 个节点中 20 PASS、1 FAIL。失败节点 `test_new_routes_are_registered_and_existing_navigation_guards_remain` 实际点击“文件”侧栏后观察到当前页从 `workspace` 变为 `files`，而工作空间草稿仍 dirty。此证据证明未确认离开；不证明保存数据丢失。原始日志、摘要及收集日志见本报告同目录的 `FINAL_BATCH05_GUI_FINAL_CLOSURE_FIX01_EVIDENCE`。

## 最小修复

1. `WorkspaceCoreBridge.install_navigation_guard()` 将工作空间 dirty 状态注册到统一 `ShellBridge` 导航守卫，并提供显式的一次性放弃许可；主装配在现有执行与直接启动安全守卫之后安装它。
2. `App.qml` 对工作空间离页及关窗显示“继续编辑 / 放弃草稿并离开或关闭”。普通导航、Ctrl+K 和快捷命令同页目标切换进入相应检查。
3. 放弃前先运行原有导航预检；只有预检通过，才调用现有 `discardAndReload()`。读回未能确认草稿清除时，留在原页并保留草稿。
4. 关窗时继续执行原有任务、UNKNOWN 与资源安全检查。若任一检查拒绝，工作空间草稿仍保留，用户处理阻断后需再次明确确认。
5. 增加只读 `WorkspaceExecutionBridge.navigationBlocked` 状态，避免工作空间草稿对话框遮蔽既有执行阻断反馈。

改动文件：

- `v2/app/main.py`
- `v2/app/qml/App.qml`
- `v2/app/shell_bridge.py`
- `v2/app/workspace_core_bridge.py`
- `v2/app/workspace_execution_bridge.py`
- `v2/app/tests/test_gui_closure04.py`（在既有批准测试节点内扩展）
- `v2/tools/test_scopes.json`
- `v2/tools/test_runner.py`

## GREEN 与安全核验

扩展的既有 Qt 测试以隔离 SQLite 和合成工作空间验证：

- 用户输入后确实形成 dirty 草稿；侧栏导航及 Ctrl+K 导航均被阻断，选择“继续编辑”保留页面、输入和数据库事实。
- 用户明确选择放弃后，仅当原 Shell 预检通过才离开；重新载入保存版本，SQLite 表记录数量及已保存说明不变。
- 干净草稿可正常导航和关闭。
- 脏草稿关闭会显示选择；取消后窗口与草稿保留。
- 另一个关闭守卫拒绝时，即使用户已选择放弃，草稿仍保留；解除阻断后再次明确确认才可关闭。

| EE01 范围 | Verify | Run | 结果 |
|---|---|---|---|
| `gui_closure04` | VERIFIED，21 节点 | 21 PASS | PASS |
| `gui_closure03` | VERIFIED，10 节点 | 10 PASS | PASS |
| `function_closure02` | VERIFIED，17 节点 | 17 PASS | PASS |
| `final_batch01` | VERIFIED，11 节点 | 10 PASS、1 FAIL | 未全通过；既有安全插件阻断子进程测试 |

`final_batch01` 的失败节点是 `test_normal_launch_selects_persistent_product_profile_without_enabling_unsafe_background_actions`。原始 traceback 显示 `knowledge_core02_test_safety.py` 拒绝测试尝试启动未审查子进程。未绕过插件、未改写断言或扩大许可；该范围应在后续验收门禁中保留为 BLOCKED/待处理，不属于本轮草稿守卫 GREEN。

EE01 节点清单未增删或改写。相较父提交，仅同步了原本已登记源文件的 SHA-256 pin：25 个范围的源码 pin 有变化；剥除 `source_sha256` 后，所有范围配置完全相同，执行权限、测试命令、路径、参数及静态锁均未改变。`test_runner.py` 的目录哈希锚点同步到新清单。源码、测试清单和报告的 whitespace 检查通过；证据目录中的 pytest 原始 `.log` 按原字节保留，其中 pytest traceback/空白输出有少量行尾空格，未为通过检查而改写原始证据。

## 原生 Windows 复验 SOP（交 Grok Bot）

本轮没有启动正式窗口，也没有使用 Computer Use。以下复验只应在 Bot 获准的隔离桌面中，以合成数据执行；不要选用真实工作空间、应用、目录或个人资料。

### C-01 草稿守卫

使用已核验 Python 环境，从仓库根目录启动：

```powershell
& 'D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe' -u -B v2/app/main.py --dev-isolated-db --dev-window-size 900x650
```

1. 只选用隔离数据库中的合成工作空间；若无记录，仅在隔离库中新建合成项。
2. 编辑说明并确认 UI 显示未保存状态。
3. 点击侧栏其他页面，确认提示出现；选择继续编辑，确认文本和 dirty 状态仍在。
4. 按 Ctrl+K 搜索并选择“文件”入口，确认相同提示；继续编辑后确认仍在工作空间。
5. 再次通过 Ctrl+K 离开；先继续编辑，再重做并明确选择放弃。确认才导航，随后重新打开合成工作空间，核对已保存说明未变化。
6. 编辑另一条合成草稿，关闭窗口；取消后窗口和文本保留。重新选择放弃后，确认正常关闭。
7. 如任何已有 UNKNOWN、执行、资源或任务守卫阻止离开/关闭，记录其实际提示；不得先清草稿、跳过守卫或运行外部目标。

### N-05 工作空间目标列表

独立启动隔离用户应用编辑实验：

```powershell
& 'D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe' -u -B v2/app/main.py --dev-isolated-db --dev-workspace-user-app-lab --dev-window-size 900x650
```

只在隔离实验库观察合成目标列表的序号、名称、说明、状态与操作列。不得授予启动权限、生成启动确认、启动合成程序或选择真实目标。历史诊断报告记载的固定合成目标 SHA-256 为 `db374c2e6db8c372bd6393be5fad02c7dede91be960f17c4f61d1b5488540907`；使用前由 Bot 对当前文件重新核验身份。

### 工作流专用工作空间编辑器

仅在 Bot 对此既有手动运行实验许可确认有效后，以一次性隔离 `LOCALAPPDATA` 替身目录启动并观察编辑器显隐：

```text
--dev-isolated-db --dev-workflow-lab --dev-workflow-manual-run --dev-workspace-user-app-lab --dev-app-workspace-persistent --dev-window-size 900x650
```

`--dev-workflow-manual-run` 开放经明确确认的隔离 V1 手动运行路径；本次只看编辑器，不触发授权、运行、恢复或外部目标。若 Bot 当前许可不覆盖该模式，不启动，记为 BLOCKED。

### 两项文案复验

- 工作流页面：在隔离服务连接且工作流列表为空时，顶端 `workflowCenterStatus` 可见时，确认列表区的同义 `workflowListUnavailable` 不重复显示；UNKNOWN、错误、未授权和读取失败仍须由原独立状态呈现。
- 设置页面：检查“恢复默认”说明与确认框范围一致，明确覆盖主题、内容密度和掌灯应用内快捷键，不触发恢复操作；确认不声称会清除业务数据。

原生复验应保存脱敏截图、录屏或结构化操作记录，并明确记录 Windows 环境与窗口尺寸。offscreen 结果不得代替原生结果。本轮报告和离屏证据不能将上述事项标为 PASS。

## 边界与剩余事项

- 原生 Windows 可见复验：NOT RUN，交由 Grok Bot 按上述 SOP 执行。
- N-05、工作流专用编辑器显隐及两项文案的原生复验：待 Bot 补证。
- `final_batch01` 子进程测试：被既有 EE01 安全插件阻断，未绕过。
- V1/main 未修改；未推送、合并、发布或启动 Batch06。
- FILE-CORE03 继续 LOCKED；V03B 继续 UNRESOLVED；五个 `static_only` 范围保持锁定；V0.15 视觉与四次元口袋未改动。

回退锚点为 DIAG01 最新提交 `60151262698b4be11dd2f2d313e66d7a469ceffa`。若回退，仅回退本轮源码、测试与 pin 同步提交；不要清理其他未跟踪 EE01 历史证据。

最终 Commit、Tree、Parent、报告 SHA-256 由本地提交回执记录；本报告不预填未来提交身份。
