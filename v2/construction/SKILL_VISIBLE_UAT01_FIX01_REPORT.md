# SKILL-VISIBLE-UAT01-FIX01 修复与复验报告

**结论：程序性修复与回归通过；最终源码的 Windows 可见界面复验为 BLOCKED。** 本批完成五项最小代码修复，没有把 offscreen 测试冒充真实窗口验收。

## 1. 来源、范围与环境

- 仓库：`w1608489012-star/zhangdeng`
- 施工分支：`v2-skill-visible-uat01-fix01`
- 指定父提交：`d98a3364c6855a1df8eae8a41bb898f8fbd4cce0`
- 指定父 Tree：`32b3a4cee26af22a0a28fd5b57eae3d26a5e1281`
- 开工前核对：远端分支存在，父提交身份匹配任务书。当前本机目录是 GitHub 导出工作目录，没有 `.git` 元数据；因此 Git 原生 checkout 与 `git diff --check` 均为 **BLOCKED**，本批不声称完成原生 fetch/clone。
- 测试环境：隔离虚拟环境，Python 3.12.4、pytest 7.4.4、PySide6 / shiboken6 / Qt 6.8.3；`include-system-site-packages=false`。所有 pytest 收集及运行均通过 EE01 已审核命名入口，运行器启用原有安全插件与精确节点清单。
- EE01 摘要内的 `baseline_sha=50e7e2c20c3f007ee7e25c2bc4f930eda3fcdfe4` 是测试入口自身的历史清单锚点，不是本批源码父提交；本批父身份单独按上方 commit/tree 核对。
- 未修改 V1 `main`、`src/` 或 V1 原有测试；没有接入正式数据、启动真实应用或运行工作流。

## 2. 五项缺陷与修复

| 项目 | 复现和原因 | 最小修复及程序证据 | 状态 |
|---|---|---|---|
| FIX-01 键盘打开预览 | 上一轮真实窗口记录了预览按钮有焦点框但 Return 未打开预览。Qt 键盘事件测试确认焦点目标、按钮启用状态和调用次数。 | Return 与数字键盘 Enter 显式进入和鼠标点击相同的 `openInvocation()`；Space 保留按钮原生点击行为；预览弹窗已打开时提前返回，避免重复触发。三种按键各打开一次、Esc 取消，数据库计数前后相同。 | 程序 PASS；本批真实 GUI 复验 BLOCKED |
| FIX-02 窄窗控件遮挡 | 真实 UAT 已记录 900 宽度下操作区横向不可达。后续自动化 RED 又发现长卡片名可把输入框撑到 3684 px。 | 详情中的输入与选择使用可用宽度，操作按钮独立排布；ScrollView 内容宽度绑定窗口可用宽度，保留垂直滚动。900×650 与 1366×768 的控件边界和长名称/长提示编辑可达性均经 QML 程序检查。 | 程序 PASS；真实 GUI 复验 BLOCKED |
| FIX-03 离页后选择丢失 | 页面重建时仅依赖 QML 页面状态，导致回到技能页后选择合成默认卡。 | 适配层在同一隔离会话内保留当前临时 token 对应的完整 `(card_id, version)`；刷新后重新核验卡片与可用状态。删除、版本变化或权限变化时失效并回退到有效卡片，不持久化原始 ID。 | 程序 PASS；真实 GUI 复验 BLOCKED |
| FIX-04 模板切换输入泄漏 | 卡片类型变化时调用输出名称和工作空间选择仍留在 QML 控件中。 | 绑定选择 token 的变化清空调用名称与不适用的工作空间选择；同卡正常刷新不清除正在编辑的内容。每次预览仍经过适配层完整身份、版本和权限复核。 | 程序 PASS；真实 GUI 复验 BLOCKED |
| FIX-05 选中卡文字对比不足 | 上一轮截图记录深色选中背景与蓝色文字不易读。 | 选中背景和文字改为微光现有语义 token，并用真实加载的 QML 控件 `color` 属性验算对比。`#3F59B4` / `#EDF1FF` 为 5.65:1；普通文字 `#56657A` / `#F7F9FC` 为 5.63:1，在 hover `#F5F7FA` 上为 5.53:1。键盘焦点使用不同颜色及 2px 边框；禁用卡以斜体区分，不降低文字对比度。 | 程序 PASS；真实 GUI 复验 BLOCKED |

对比度按 WCAG 相对亮度公式 `(L较亮 + 0.05) / (L较暗 + 0.05)` 计算；自动化测试直接读取已加载 QML 对象的前景、背景、焦点边框与禁用状态属性，不只读取静态调色板定义。

## 3. RED → GREEN 与回归

RED / GREEN 日志及 EE01 JSON 摘要保存在 `v2/verification/skill-visible-uat01-fix01-evidence/tests/`。日志中的本机工作区和虚拟环境路径已脱敏；精确测试节点、失败断言、退出码和耗时保留。

| EE01 范围 / 阶段 | 节点 | 结果 | 耗时 | 证据 |
|---|---:|---|---:|---|
| `skill_visible_fix01` 初始 RED `20261121T112809732773Z` | 6 | 1 PASS / 5 FAIL，0 ERROR | 5.328 秒 | `red-initial-*` |
| `skill_visible_fix01` 焦点复核 RED `20261121T113213532223Z` | 6 | 4 PASS / 2 FAIL，0 ERROR | 5.625 秒 | `red-focus-reacquire-*` |
| `skill_visible_fix01` 长内容 RED `20261121T114621523709Z` | 6 | 5 PASS / 1 FAIL，0 ERROR | 5.734 秒 | `red-long-content-*` |
| `skill_visible_fix01` 最终 GREEN `20261121T114722077667Z` | 6 | 6 PASS / 0 FAIL / 0 SKIP / 0 ERROR | 5.969 秒 | `green-final-*` |
| `skill_core01` | 20 | 19 PASS / 1 已知 SKIP / 0 FAIL / 0 ERROR | 11.422 秒 | `skill_core01-final-*` |
| `skill_core02` | 21 | 21 PASS / 0 SKIP / 0 FAIL / 0 ERROR | 9.937 秒 | `skill_core02-final-*` |
| `efficiency_smoke` | 15 | 15 PASS / 0 SKIP / 0 FAIL / 0 ERROR | 约 1 秒 | `efficiency-smoke-final-*` |
| `verify skill_visible_fix01` | 6 | 精确节点清单与哈希校验 VERIFIED，退出码 0 | — | `visible-scope-verify-final-*` |

Core01 保留的唯一 SKIP 是当前 Windows 帐户无法创建测试符号链接；该限制原因保留在原运行日志中，其他断言未删除。焦点复核 RED 中的数字键盘 Enter / Space 失败是测试事件循环未在每次按键前重新取得焦点；测试已修正为先确保按钮 `activeFocus`，不将此轮测试夹具问题报告成新的应用缺陷。长内容 RED 真实暴露 ScrollView 内容宽度问题，随后修复并纳入最终 GREEN。

`compileall`：PASS（退出码 0）。本地改动源码的尾随空白检查：0 项。由于无 `.git`，原生 `git diff --check`：BLOCKED。无关的其他 EE01 `static_only` 范围没有被开放或执行；Core01 20 节点、Core02 21 节点和效率 15 节点均保持原数量。

## 4. Windows 可见界面复验

尝试启动命令：

```powershell
python -B v2/app/main.py --dev-isolated-db --dev-skill-lab --dev-window-size 900x650
```

启动时清除了 `QT_QPA_PLATFORM` 与 `QT_QUICK_BACKEND`。解释器解析至已核验隔离环境，实际记录为 Python 3.12.4 / PySide6 6.8.3。Qt 窗口确实显示，标题为“掌灯 V2 · UI施工候选”；CUA 返回的图像约 900×681（含窗口边框），启动参数要求客户区 900×650。该图像对应首页，且发生在最终 ScrollView 宽度修复前；没有进入技能页面，不能用于本批修复视觉通过证明。

点击“全部功能”前，Computer Use 返回原始错误：

```text
verify current window before using captured target: window is minimized; call activate_window, refresh with get_window, then retry get_window_state
```

对同一窗口读取状态再次得到最小化错误。依照限制停止操作，没有反复重置运行时、没有启动 1366 会话。随后一次只读进程查询没有发现 Python 进程，但没有取得窗口关闭后的桌面状态确认。错误原文和启动记录保存在 `computer-use-error.txt` 与 `visible-900-launch-and-cua.json`。截图只曾由 CUA 在交互返回中真实显示，工具未提供将该图像导出至证据目录的能力；没有创建或提交伪截图。

| 可见验收项目 | 状态 | 说明 |
|---|---|---|
| 900×650 最终源码下五项修复 | BLOCKED | 窗口曾可见，但导航前被 CUA 判定为最小化；最终版本的技能页面未操作。 |
| 1366×768 五项修复 | NOT_RUN | 按任务要求不在桌面控制错误后继续启动另一会话。 |
| 实际鼠标、Return、数字键盘 Enter、Space、Esc | BLOCKED | 本轮仅通过 Qt 程序性事件验证；真实窗口没有完成技能页面交互。 |
| 两种尺寸的截图文件、DPI 与最终窗口尺寸 | BLOCKED / NOT_RUN | 无法导出最终源码窗口截图；没有取得 DPI。 |
| 正常关闭后的进程及临时资源核验 | NOT_RUN | 后续进程读取不足以替代窗口关闭与资源释放的独立核验。 |

因此本批的实际可见窗口结论是 **BLOCKED**，不是 PASS。已存在的 UAT01 原始可见失败仍保留；本批程序测试不改写其状态。

## 5. 文件与代码身份

以下为本批修改的源码文件及对应 Git blob SHA-1（`blob <size>\0<content>` 算法）：

| 文件 | Git blob SHA-1 |
|---|---|
| `v2/app/domain/personal_skill_lab.py` | `0d2d873dd9b37b86a2fd33eaf240ee2df3490093` |
| `v2/app/qml/pages/PersonalSkillsPage.qml` | `dfdaa0172380630d87f1e1aab5a68871b4d84049` |
| `v2/app/tests/test_skill_visible_fix01.py` | `65fe776da27a84749dd2fc91b5827e9522060af7` |
| `v2/app/tests/test_skill_core02.py` | `a23d4432cd90d3ae601503df865234782f02ec4e` |
| `v2/tools/test_runner.py` | `84b57cde1b2304cb69a4566939d22f303bfae2ea` |
| `v2/tools/tests/test_test_runner.py` | `34a0a3d27a03b1d4bb8a7ed4ff46e6d1f3db2979` |
| `v2/tools/test_scopes.json` | `d5f7b5e41bfe05a5d8708921b3997428c68d93eb` |
| `v2/tools/approved_nodes.json` | `3eff72ec17db1e18856e64e3bd13cf67e7e0e302` |

新 `skill_visible_fix01` 范围只包含新增测试文件中的 6 个精确节点；EE01 runner、scope catalog、approved inventory 均同步登记。原有 static-only 范围未授权运行。测试及证据的 SHA-256 清单位于 `v2/verification/skill-visible-uat01-fix01-evidence/evidence-sha256.txt`。

## 6. MMLR 与剩余责任

- **Model — PASS（程序性）/ PARTIAL（整体验收）：** 选择、完整身份版本核验、权限变化回退、预览单次调用及取消零配置写入通过隔离 SQLite / QML 程序测试；最终可见任务链未完成。
- **Material — PASS（程序性）/ BLOCKED（可见呈现）：** 两种逻辑窗口尺寸和长内容下的控件宽度可达性、颜色对比程序检查通过；没有最终真实窗口截图。
- **Lighting — PASS（程序性）/ BLOCKED（真实键鼠）：** Enter、数字键盘 Enter、Space 的单次触发及焦点样式区分经 Qt offscreen 事件测试；真实物理键鼠未复验。
- **Rendering — BLOCKED：** CUA 最小化窗口错误阻断真实页面导航和最终源码截图。

下列 UAT 责任继续保持未完成，不因本批自动化结果销账：

- 技能卡删除后已生成配置保留：NOT_RUN。
- 删除操作发生当下的明确确认：NOT_RUN。
- 可见取消瞬间的独立 SQLite 零副作用快照：NOT_RUN。
- 重复确认的真实窗口验证：NOT_RUN。
- 1366×768 截图文件导出：BLOCKED。
- 进程映像路径与关闭后的窗口状态核验：NOT_RUN。
- V03B 原生重命名执行失败：继续 `UNRESOLVED`；FILE-CORE03：继续 `LOCKED`。

## 7. 回退与提交身份

本批未改 V1，修改集中于 V2 技能适配、QML、精确测试范围及证据/报告。若需回退，仅回退本分支相对指定父提交的变更；不得覆盖父分支或其他施工分支。

最终远端 Commit / Tree SHA 由提交后的 GitHub ref 与 tree 回读结果在交付回执中给出。原生 Git checkout 被本机导出目录缺失 `.git` 元数据阻挡；远端更新必须以指定父提交执行 expected-SHA 保护，若分支已漂移则停止，不强推。
