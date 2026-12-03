# FINAL-BATCH05-VISUAL-POLISH-IMPLEMENTATION01
## V0.15 视觉与交互品质精修候选报告

状态：**WIP / NOT ACCEPTED / NOT QUALIFIED**。本地施工候选已保存；本报告不代表独立复审、Pin 准入、EE01 回归或 Batch04/05 关闭。

## 1. 基线与候选身份

- 分支：`v2-final-batch05-visual-polish-implement01`
- 合格父版：`c4ec436de67a4ff0b40eb5628b5c6078f8fa311f`
- 父 Tree：`5734687ded31b3fb2ab8de3b47faf4bd11200558`
- 父 App Tree：`ced0340a062f6df14cc7be3356212202d4db2d46`
- 本轮产品源码提交：`343c478417f37751d16598c03cb882ee644fc0a4`
- 产品源码 Tree：`ba9098fb76686b6e65e83570c317e70ce7f14540`
- Parent：`cb9fb9957054152414d22426250c2fb31c66b5c4`
- App Tree：`94cd3be8ed6b660a1736c0fd26fd67f6d37c1d5f`
- 本轮自合格父版累计差异：39 个 QML/JS 文件（38 QML、1 JS）。源代码改动分布在公共组件、外壳、页面和主题；本次新增报告/账本另在文档提交中归档。
- CLOSURE04 的 378 PASS、2 个既有 SKIP、0 FAIL、0 ERROR 是父版本证据，不是本候选的回归结果。

分支早期保留的影响分析与 WIP handoff 文档没有覆盖或替代；本报告是本轮视觉施工状态的更新记录。

## 2. MMLR 施工记录

### Model｜结构核对

保留六大导航、独立设置入口、26 项页面责任、43 个稳定 UI ID、V0.15 视觉主题、火焰标及四次元口袋。按审计的 28 项页面缺陷建立逐项处置账本，见 `FINAL_BATCH05_VISUAL_POLISH_CLOSURE_LEDGER.csv`。未新增业务能力、页面路由、权限或执行动作。

### Material｜公共材质

正式 QML 改动触及 15 个既有公共组件/主题模块，包括按钮、对话框 footer、输入、页签、导航、复选框、下拉、空态、滚动条和 SettingsRow。新增的 `ZDDialogFooter`、`ZDTabBar`、`ZDTextArea` 沿用现有 V0.15 Token；没有以 Qt 默认控件换色替代已定设计体系。图标/Logo 资源未更换。

### Lighting｜信息层次

集中修整标题/模式提示重复、危险操作层级、窄列按钮、页签边界、输入边框、空结果提示、页面网格与小字号。保留必要隔离、权限、审批、失败、UNKNOWN 和取消提示。没有改数据库、Bridge 调用、权限校验、任务派发、审批、持久化或执行逻辑。`SC-10` 减少动画/`reducedMotion` 为 P3，按授权暂缓。

### Rendering｜实机观察

已对候选执行实际 Windows 窗口观察；结果与静态证据分开记录：

- Python 3.12.4、PySide6 6.8.3；通过 `--dev-isolated-db` 启动合成隔离会话。外观偏好经进程级 `LOCALAPPDATA` 重定向至 `D:\codex\handoff\final-batch05-visual-polish-implementation01\isolated-localappdata`。未触碰用户偏好文件。
- `1366x768`、蓝天/标准：实际观察首页、工作空间、设置；并在同一隔离应用会话查看自动化、文件与 Ctrl+K 入口。四次元口袋及四向入口可见，工作空间目标身份/版本/草稿状态及危险描边可见；主题页重复 badge 隐藏后，顶栏全局模式提示和详细安全 notice 保留。
- `900x650`、蓝天/标准：实际观察首页和设置。首屏下方内容需要滚动；滚动后口袋四向入口和设备状态卡可达。
- `900x650`、星夜/紧凑：通过设置页切换后实际回读为“深色 / 紧凑”，并观察设置、工作空间列表和删除确认框。四个工作空间操作按钮保持同列，删除为危险描边；确认框 footer 有留白。点按“保留”取消确认，未删除合成工作空间。
- 使用的窗口均为掌灯自身窗口。未操作其他应用、剪贴板、个人文件、真实应用或外部任务。未改变系统分辨率、DPI、安全设置。所有窗口均正常关闭。
- **截图归档限制：**Computer Use 实机画面在本会话中实际呈现并供观察，但没有可用接口将原始截图安全导出到本地证据目录；因此本提交不伪称含 PNG。旧 UAT 截图只作历史基线，不作为精修后证据。

## 3. 公共组件问题处置

| 项目 | 状态 | 处理与证据 |
|---|---|---|
| SC-01 对话框 | FIXED | 公共 Dialog 统一 padding/header；49 个带操作区 footer 使用 `ZDDialogFooter`。其余 9 个对话框未检出 `footer:`，并非遗漏 footer 的弹窗。窄窗危险确认框实机观察通过。未实拍全部 58 个弹窗。 |
| SC-02 危险操作 | FIXED | 列表删除/清空及放弃动作采用危险描边；安全继续/保留动作优先。仅打开并取消合成删除确认，没有触发删除。 |
| SC-03 按钮 | FIXED | 标签居中、受限宽度裁切/省略、禁用边界和按下态；保留 Button 键盘/Accessible 合同及现有可视状态检查钩子。 |
| SC-04 多行输入 | FIXED | 将原审计所列 17 处裸 `TextArea` 收敛至 `ZDTextArea`。 |
| SC-05 字号 | PARTIAL | 冻结父版可复现 275 个含 9/10/11px 的 `font.pixelSize` 声明位点；原审计正文写 276。原角色表 264 行，补充表增加缺失的 11 行，共覆盖可复现的 275 位点；两处条件字号分别包含 10/11 两个值，故有 277 个数值字面量。当前 QML 中 9–11px 硬编码为 0。多出的“第 276 个声明”未在父版源码中定位，保留计数差异，不虚构分类。 |
| SC-06 页签/复选框 | FIXED | 页签统一公共轨道与选中态；加强复选框边界。真实观察设置选中态，深色所有状态对比仍需量化。 |
| SC-07 侧栏/快捷提示 | FIXED | Sidebar 使用 `ZDNavItem`，快捷键提示读取偏好值；详细 session notice 保留。 |
| SC-08 空态/下拉/滚动条 | FIXED | 已接入公共空态及滚动条/下拉提示组件；未连接服务的页面继续显示真实不可用状态，不伪造空业务结果。 |
| SC-09 重复 badge/文案 | FIXED | 隐藏 Sidebar、Settings、Workspace 页内重复短 badge；保留顶栏唯一全局模式徽标及详细安全提示。修正面向用户的 V1 字样误替换。 |
| SC-10 动效 | DEFERRED | P3，按授权不新增动效或 reduced-motion 行为。 |

## 4. 页面账本摘要

审计 28 项：26 项标为 `FIXED`、`VP-PG-01C` 标为 `DEFERRED`（保留获批首页纵向结构/口袋布局）、`VP-PG-11A` 标为 `UNVERIFIED`（本轮未启动设备实验 Bridge）。每一项的源文件、处置、实机证据及限制见 `FINAL_BATCH05_VISUAL_POLISH_CLOSURE_LEDGER.csv`。状态表示本轮源码处理情况，不等同于整批视觉验收通过。

N-01 至 N-07 的既有历史裁决未被改写；N-05/N-06 原保留责任及其他既有问题仍按原账本状态处理。

## 5. 定向核验与未执行范围

| 核验 | 结果 |
|---|---|
| PySide6 `QQmlComponent` 解析 | **38/38 个变更 QML 文件通过**，Python 3.12.4 / PySide6 6.8.3、offscreen 解析；这是语法/组件装配证据，不是可见 GUI 替代品。 |
| `git diff --check` | **PASS**（源码提交前检查）。 |
| 稳定字符串 `objectName` | 父版 936 个唯一值，本候选 945 个；删除 0，新增 9。 |
| 小字号直接硬编码扫描 | 当前 9–11px 结果为 0；父版计数差异如 SC-05 所述。 |
| 受保护路径差异 | `main.py`、安全插件、V1 `src/`、`approved_nodes.json`、`test_scopes.json`、`test_runner.py` 未修改。 |
| EE01 / pytest / 29 范围回归 | **NOT RUN**。L3 候选须先经 Antigravity 最终差异复审及总控精确 Pin 授权；父版回归 PASS 不得转记到候选。 |
| 真实 DPI / 125% 与 1920×1080 原生窗口 | **UNVERIFIED / NOT RUN**。本轮未查询或改变 Windows DPI，也未把缩放或 offscreen 结果冒充实机证据。 |
| 对比度数值 | **NOT MEASURED**。实机截图作定性观察，不据此声明 4.5:1 或 7:1 通过。 |
| 10,000 行性能回归 | 沿用 V0.15 历史证据，本轮未重复运行。 |

本轮没有同步 Pin、执行 EE01、修改测试、安全插件或批准节点。

## 6. 影响范围与安全边界

相对 `c4ec436`，正式 QML/JS 差异为 38 个 QML 文件和 1 个 JS 文件。按父版 `test_scopes.json` 的 Pin 消费关系，预期复审范围包括：`gui_closure04`、`function_closure01`–`function_closure05`、`product_realuse01`–`product_realuse14`、`final_batch01`（共 21 个范围；精确逐文件 Pin 仍须在独立审查后复算）。不得据此自动执行任何范围。

不变项：V1/main 冻结；FILE-CORE03 LOCKED；V03B UNRESOLVED；REM-005 MITIGATED；五个 `static_only` 锁定；B2 事务/ABA、工作流编辑与运行权限分离、草稿守卫、Ctrl+K 非执行定位及剪贴板显式操作合同保持原状。

## 7. 尚未关闭的交付责任

1. 当前会话的实机截图没有 PNG 归档，不能满足独立复审所需的可下载前后证据包。
2. SC-05 原审计 276 与精确源码枚举 275 的一项差异尚未定位。
3. 所有页面状态、悬停/按下/焦点/禁用颜色对比未全覆盖；对比度未量化。
4. 真实 125% DPI、1920×1080、所有页面的双主题/双密度实机矩阵未完成；设备首次状态未验证。
5. Antigravity 最终差异复审、精确 Pin 同步和 EE01 关联/全量回归待后续授权。
6. `SC-10` P3 依授权暂缓；原有 `D-UAT02-02`、N-05、FILE-CORE03、V03B 等责任不变。

建议后续顺序：对本提交做 Antigravity 一次性 L3 复审；复审通过并获 Pin 准入后，按批准范围执行回归；再由获授权的原生验收方将本候选截图及 125%/1920 限制逐项归档。当前候选不得标记 GO、QUALIFIED 或正式视觉验收通过。

## 8. 相关提交及文档

本报告随后的本地文档提交在 Git 回执中单独记录。包含本报告的文档提交不改变上述产品 App Tree。源码提交与文档提交的完整 Commit、Tree、Parent、App Tree 及文件 SHA-256 以最终本地 Git 回执为准。
