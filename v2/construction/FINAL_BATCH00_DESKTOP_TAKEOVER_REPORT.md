# FINAL-BATCH00｜Windows 桌面端接管与回归差异诊断报告

**状态：WIP / NOT_ACCEPTED。** 本地成果已保全；本报告不构成最终验收或正式基线。

## 1. 身份与保全

- 冻结基线：Commit `bc38633f04dc4c76b530eed1d5a4fdab6b43fa43`，Tree `2090f989c436e0f9578a01e55443cd0324c93e46`。
- 候选分支：`v2-final-batch00-wip-not-accepted`。
- WIP 施工提交：Commit `b4bac5c574ff2e690483aa3cad0555fed9a0ade3`，Tree `4de672916cef5108f3b3a8fd95f7a5b52af136b6`，Parent `bc38633f04dc4c76b530eed1d5a4fdab6b43fa43`。
- 原 `v2-final-batch00` 分支保留在冻结基线；本轮未推送、未改 main、未合并。
- 独立基线工作树位于 `D:\codex\zhangdeng-final-batch00-bc38633-baseline`，HEAD 与指定 Commit/Tree 一致。原始 EE01 输出仍留在两工作树各自的 `v2/tools/evidence/`；本仓库证据目录内另保留脱敏对照副本及当前截图。
- `approved_nodes.json` 与基线逐字节未变。清单共 1,334 个节点、28 个 approved 范围共 332 个执行节点、5 个 `static_only` 范围。范围 ID、执行等级、文件及期望节点数均未改变；源哈希仅为本次涉及的两个范围更新。稳定 43 项 UI 身份未改动，已批准的 GUI-01 覆盖测试在既有回归中通过。

## 2. 桌面端接管实测

- 900×650 修复版启动由官方启动器记录：`qt_platform=windows`、`window_visible=true`、`visible_window_gate=PASS`，运行号 `20261126T121522Z-ff83799c`。证据：`v2/construction/evidence/final-batch00-20261126/postfix-window-launch-runtime.jsonl`。这是原生 Qt 窗口启动证据，不是 Computer Use 的鼠标/键盘验收。
- Computer Use 随后返回“用户按下物理 Escape 并停止 Computer Use”。遵照停止要求，本轮没有再调用该通道。修复后的窗口未完成控件树读取、导航/弹窗操作或截图；实机交互验收仍为 **BLOCKED / NOT_RUN**。
- 只读 `Get-Process` 查询：启动时记录的 PID `21552` 当前不存在；指定隔离 Python 解释器的进程数为 0。`Get-CimInstance Win32_Process` 被客户端拒绝访问。没有扩大枚举、关闭或强制终止任何程序。
- 初次使用 D:\ 隔离目录时，应用 ACL 校验拒绝打开，因为其继承 ACL 允许其他用户写入。没有改 ACL 或系统设置。之后使用获准的专用隔离目录，启动门禁通过；Computer Use 中断后没有核实该测试目录清理状态，故保留待核验。

## 3. 任务 A：情境草稿导航保护

**根因已确认。** 持久化模式初始化时，`FileRenamePreviewBridge.__init__()` 通过 `ShellBridge.set_navigation_guard()` 替换导航守卫，覆盖了 `main.py` 为 `ScenarioInsightBridge.dirty` 安装的草稿保护。文件工具实验能力未启用时，文件桥接守卫允许离页，因此情境页 dirty 时仍可跳转。

修复是将该调用改为 `add_navigation_guard()`，让守卫组合执行。真实窗口探针直接记录到 `bridge_dirty=true` 后 `current_page` 从 `coordination` 变为 `home`，且 `dialog_visible=false`，证明原缺陷影响真实导航；记录见 `pre-fix-navigation-runtime-probe.jsonl`。定向 RED `ee01-20261126T115349041247Z` 复现 `shell.navigate("coordination")` 返回 `True`；GREEN `ee01-20261126T115502513169Z` 的 `product_realuse14` 为 6/6 PASS，并断言既有 false 守卫仍阻断、发出 `navigationBlocked` 且页面不切换。

**边界：** 修复后的真实页面守卫、弹窗接收和返回流程未能由 Computer Use 复验，不能把程序测试升级为可见 GUI PASS。

## 4. 任务 B：受控保存失败

使用隔离 `workspace.sqlite3` 与合成情境卡 `94444c672eae45c995764a49e89aed31`。测试只在该卡上暂时设置 `BEFORE UPDATE ON scenario_cards` 的注入触发器，使 SQLite 明确拒绝保存；触发器随后移除并独立核验不存在。

真实 UI 显示受控保存错误，保留编辑草稿与 dirty 状态。独立数据库确认失败后仍为 v1、旧顺序和单条创建审计，没有误报成功；移除触发器后由用户显式保存，数据库变为 v2，重新打开后读回新顺序。该任务链 **PASS（真实可见操作及隔离数据库核验）**。截图：`controlled-save-failure.jpg`、`scenario-save-recovered.jpg`、`scenario-reopened-v2.jpg`。

## 5. 任务 C：入口顺序与 ComboBox 弹层

此前真实窗口中使用两个合成入口“设备档案中心”“设备监测主界面”，完成调整顺序、保存、独立 SQLite 核对和重新打开核对；保存版本为 v2，次序一致。此项实际排序链 **PASS**。

真实截图 `target-selector-popup.jpg` 记录修复前弹层脱离选择框并覆盖主要区域。原因是 Qt Quick Controls 弹层的视觉坐标属于 Overlay，而原控件未将 Popup 明确挂到该视觉宿主。修复将 Popup 挂到 `Overlay.overlay`，打开后以宿主坐标计算锚点，优先选择可容纳的一侧并限制高度与横向范围。定向 Qt 回归通过真实 QML 组件打开弹层，验证弹层边界在宿主内、与控件边缘相距不超过 3 逻辑像素；`product_realuse14` 6/6 PASS。

修复后的实际窗口截图及鼠标复验未取得，弹层实机最终外观仍 **NOT_RUN**。

## 6. 三个回归异常：冻结基线对照

相同隔离解释器与运行配置：Python 3.12.4、pytest 7.4.4、PySide6 6.8.3、Qt offscreen，均通过 EE01 `verify` 后 `run`。三组的完整 `source_hashes` 映射、收集节点数、退出码、失败数量和失败节点集合在冻结基线与候选间逐项相同。

| 范围 | 基线结果 | 候选结果 | 对照判断 |
|---|---|---|---|
| `function_closure03` | 12 PASS / 8 FAIL / 1 ERROR，exit 1 | 12 PASS / 8 FAIL / 1 ERROR，exit 1 | 节点集合、计数、源码哈希完全相同 |
| `function_closure04` | 8 PASS / 10 FAIL / 8 ERROR，exit 1 | 8 PASS / 10 FAIL / 8 ERROR，exit 1 | 节点集合、计数、源码哈希完全相同 |
| `function_closure05` | 11 PASS / 4 FAIL / 4 ERROR，exit 1 | 11 PASS / 4 FAIL / 4 ERROR，exit 1 | 节点集合、计数、源码哈希完全相同 |

原始脱敏日志、collection 日志与摘要：

- `v2/construction/evidence/final-batch00-20261126/regression-comparison/baseline-bc38633/`
- `v2/construction/evidence/final-batch00-20261126/regression-comparison/candidate-wip/`

观察到的共同失败签名：

- FC03：V1 runner/协调队列保持 `queued`（`latest_decision=lifecycle_sync`），测试预期完成或资源阻断；另有 `FileNotFoundError`、等待运行步骤未被到达。teardown 的 `prepare_close()` 拒绝关闭，且出现 Windows `WinError 32` 文件占用。
- FC04：`claim_next` 报 `FileNotFoundError`，若干调用断言为 false、队列仍为 queued；fixture 的 `continue_queued_run()` 无法解除，产生 8 项 teardown ERROR。
- FC05：调度结果为 `UNKNOWN`，诊断 `FileNotFoundError`，测试预期 completed；适配器因结果无法确认而拒绝关闭，隔离资源按安全合同保留。

三个测试模块都通过 `create_isolated_bridge()` 使用 `TemporaryDirectory` 与真实 V1 `LocalStore`；FC05 另建非 daemon 调度 worker。失败栈与清理反馈显示未完成的 worker/SQLite/锁资源核验。没有手动删除测试数据库、清理锁文件或重试执行。基线复现相同现象，因此归类 **A：冻结基线已失败，未证明本轮源码改动引入回归**。但“队列为何未推进、锁/SQLite 句柄为何未在 fixture 关闭前释放”的底层根因仍 **UNKNOWN**，不能仅据此归咎环境或测试装配。

## 7. 本轮完整差异与检查

产品和工程文件差异：

- `v2/app/file_rename_preview_bridge.py`：导航守卫由替换改为组合。
- `v2/app/qml/pages/CoordinationPage.qml`：ComboBox Popup Overlay 锚定与边界布局。
- `v2/app/tests/test_product_realuse14.py`：加入 QML Popup 几何和导航守卫组合定向验证。
- `v2/tools/test_scopes.json`：更新受影响源哈希；范围结构、执行许可与节点数不变。
- `v2/tools/test_runner.py`：同步清单内容摘要锚点。
- `v2/tools/evidence/product-realuse09-performance.json` 与 `v2/verification/product-realuse01-evidence/real-launch-facts.json`：由本轮已批准测试更新的实测证据数据。
- `v2/construction/evidence/final-batch00-20261126/`：截图、脱敏探针、修复前后日志和回归对照。
- `v2/tools/evidence/ee01-20261126T*-summary.json`：本轮安全入口生成的摘要。

`product_realuse14` RED→GREEN：QML harness 的导入路径初次错误及一次坐标参照对象错误均已在测试装配中修正；有效产品 RED 是守卫被覆盖导致 `navigate()` 返回 true；最终该范围 6/6 PASS。`product_realuse06` 7 PASS、1 SKIP（Windows symlink 创建需要修改系统策略，保留原 SKIP）。效率烟测 15/15 PASS。之前针对候选的 28 范围回归为 25 个 exit 0、上述三个范围 exit 1；本轮按指令未再次重复28范围。此前总控提供的冻结基线 330 PASS、2 SKIP 是历史记录，非本轮复跑结果。

`compileall v2/app` PASS。普通 `git diff --check` 将改动 CRLF 行尾的 CR 字节报作 trailing whitespace；使用 `git -c core.whitespace=cr-at-eol diff --check` PASS。没有为消除该提示而批量改换行。

## 8. 遗留与裁决点

1. 修复后的 Computer Use 实机交互、截图、弹窗确认及正常退出：**BLOCKED / NOT_RUN**（物理 Escape 停止桌面通道）。
2. 三个工作流范围在冻结基线与候选均有相同 FAIL/ERROR；根因仍未定性，保持 UNKNOWN，不扩大修复。
3. 本轮应用窗口的 900×650 原生可见门禁通过，但未完成实机交互验收；不宣称整体桌面验收 PASS。
4. 新建的专用隔离目录在中断后未做清理核验，未尝试清除。
5. 原限制继续：V1/main 冻结、FILE-CORE03 LOCKED、V03B UNRESOLVED、REM-005 MITIGATED。

回退锚点为父 Commit `bc38633f04dc4c76b530eed1d5a4fdab6b43fa43`。如总控拒收，使用新建 revert 提交回退 WIP；不 reset、clean 或强推。
