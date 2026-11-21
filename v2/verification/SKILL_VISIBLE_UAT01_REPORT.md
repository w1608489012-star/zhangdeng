# SKILL-VISIBLE-UAT01 Windows 可见 GUI 验收报告

**结果：BLOCKED（可见桌面验收未能启动）。** 本批没有启动应用，没有进行界面操作，也没有生成截图或隔离数据库事实。未把 offscreen 程序测试当作真实窗口验收。

## 施工身份与来源

- 仓库：`w1608489012-star/zhangdeng`
- 交付分支：`v2-skill-visible-uat01`
- 指定父 Commit：`1f4a938e10eebbc2c4dbe45f750608aa923ca47f`
- 指定父 Tree：`818cbbd80b5228a2c3b8e5c370369b727b90231a`
- 开工核对：`v2-skill-core02` 远端头与指定父 Commit/Tree 一致；验收分支不存在。新分支已从指定父 Commit 创建。
- 本地运行副本：`D:\codex\skill-core02-work-20261121`，没有 `.git`。通过 GitHub API 创建分支和交付本报告；没有声称完成原生 Git clone/fetch 或 `git push`。
- 启动源码身份：本地 `main.py`、`personal_skill_lab.py`、`personal_skill_bridge.py`、`PersonalSkillsPage.qml` 与父 Tree 对应的 Git blob SHA 核对一致。对应 SHA 见 `skill-visible-uat01-evidence/source_identity.json`。
- 报告及证据是本批唯一新增内容；没有修改业务源码。

## 桌面通道与环境

Windows 桌面自动化连接初始化失败。首次 CUA 状态读取及 `@oai/sky` 初始化均返回“写入 kernel assets 失败：系统找不到指定的路径 (os error 3)”。重置运行内核后再次初始化仍报相同错误。失败记录见 `skill-visible-uat01-evidence/desktop_access_attempts.txt`。因此无法取得真实窗口树、截图或输入操作回执。

只读环境信息：

- 隔离 Python：`D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe`；Python 3.12.4、PySide6 6.8.3、shiboken6 6.8.3、Qt 6.8.3。
- `include-system-site-packages=false`。基础解释器位于 Anaconda，但隔离环境未继承系统 site-packages。
- 进程环境中的 `QT_QPA_PLATFORM`、`QT_QUICK_BACKEND`、`QSG_RHI_BACKEND` 均为未设置。
- OS API 返回 `10.0.26300.0`，注册表 `CurrentBuild=26300`、`DisplayVersion=26H2`，但注册表 `ProductName` 为 `Windows 10 Pro`；CIM 查询不可用。因此此环境的产品名称证据不一致，报告不单凭构建号宣称 OS 身份已完全核实。
- 主显示器边界 `1536×864`，工作区 `1536×816`；系统 DPI `96`（100%）。从几何尺寸看 900×650 和 1366×768 均可放入工作区，但没有实际创建窗口，不能据此判定窗口尺寸验收通过。
- 环境快照见 `skill-visible-uat01-evidence/environment_snapshot.json`。

**应用启动命令：** `python -B v2/app/main.py --dev-isolated-db --dev-skill-lab --dev-window-size 900x650` 与 `python -B v2/app/main.py --dev-isolated-db --dev-skill-lab --dev-window-size 1366x768` 均未执行。退出码为 `N/A`，应用 stdout/stderr 为 `N/A`；未创建实验会话、SQLite 或合成资源。

## 逐项验收矩阵

状态含义：`PASS` 已有本批真实证据；`PARTIAL` 仅完成部分要求；`FAIL` 有复现失败；`BLOCKED` 被环境能力阻止；`NOT_RUN` 未执行。

| 项目 | 状态 | 本批证据/说明 |
|---|---|---|
| 基线 Commit/Tree 与新分支起点 | PASS | GitHub API 核对并从精确父 Commit 建分支 |
| 隔离 Python / PySide6 版本 | PASS | 只读运行时核对；未运行应用 |
| Windows 产品版本身份 | PARTIAL | build 26300 / 26H2；ProductName 标为 Windows 10 Pro，CIM 不可用 |
| 显示工作区 / 系统 DPI 读取 | PASS | 1536×816 工作区、96 DPI；这不是实际窗口尺寸证据 |
| 可见桌面通道、真实窗口与截图 | BLOCKED | CUA 与 `@oai/sky` 两次初始化均失败；没有截图 |
| 两种尺寸独立会话启动 | BLOCKED | 启动受桌面通道故障阻止；两个命令均未执行 |
| UAT-01 导航、返回、选择与编辑恢复 | NOT_RUN | 没有可见窗口 |
| UAT-02 工作空间型技能卡创建、编辑、复制、启停 | NOT_RUN | 没有隔离实验会话 |
| UAT-02 预览取消、确认生成及 SQLite 回读 | NOT_RUN | 无数据库操作 |
| UAT-02 删除卡片后配置保留 | NOT_RUN | 未执行删除 |
| UAT-03 设备信息固定步骤、预览、取消与生成 | NOT_RUN | 未执行；无设备采集或工作流运行证据，也不据此宣称通过 |
| UAT-04 审批模板编辑、绑定、显式选择与确认 | NOT_RUN | 未执行；无工作流配置或运行变化证据 |
| 两尺寸下布局、长文字、弹窗、滚动与按钮可达 | BLOCKED | 无窗口截图，实际裁切情况 UNKNOWN |
| Tab / Shift+Tab / Enter / Esc 与焦点恢复 | NOT_RUN | 未向应用发送按键 |
| 取消零副作用、重复确认阻断、权限副作用 | NOT_RUN | 本批没有操作数据库 |
| 正常关闭、进程退出、临时资源清理 | NOT_RUN | 应用未启动 |
| 缺陷观察 | UNKNOWN | 无可见界面，不能推断没有缺陷 |

### MMLR

- **Model — PARTIAL：** 启动源文件与指定父 Tree 身份相符；没有实际业务操作或数据库读取。
- **Material — NOT_RUN：** 技能页和弹窗未能可见检查。
- **Lighting — NOT_RUN：** 状态层级、提示文案、按钮区分及焦点反馈未观察。
- **Rendering — BLOCKED：** 真实窗口自动化通道无法初始化；没有以 offscreen 截图替代。

## 程序回归结果（历史证据，不是本批重跑）

本批未改源码，未运行测试。以下仅引用基线 `1f4a938e10eebbc2c4dbe45f750608aa923ca47f` 内 SKILL-CORE02 报告及其 EE01 证据：

- `skill_core01`：19 PASS、1 SKIP、0 FAIL、0 ERROR；SKIP 为当前账户不能创建 Windows symlink。
- `skill_core02`：21 PASS、0 SKIP、0 FAIL、0 ERROR。
- `efficiency_smoke`：15 PASS、0 SKIP、0 FAIL、0 ERROR。
- 这些是此前程序性/offscreen 回归，不证明本批 Windows 可见 GUI 通过。

## 安全、数据与遗留

- V1 `main`、`src/`、V1 测试未修改；未读取正式数据库或个人文件。
- 没有启动真实应用、工作流或工作流步骤；本批无任何技能卡确认、配置生成、任务、授权或文件操作。
- 因为窗口未启动，操作前后 SQLite、目标配置、运行记录、退出清理均为 `NOT_RUN`，不是“零变化 PASS”。
- 未发现可观察 GUI 缺陷；实际界面缺陷状态为 `UNKNOWN`，不得据此销账。
- V03B 继续 `UNRESOLVED`；FILE-CORE03 继续 `LOCKED`。
- 后续恢复条件：桌面自动化运行时能成功初始化并捕获窗口。恢复后按本任务书分别启动两个尺寸会话并完整重验；不得沿用本报告中的 NOT_RUN 项。
- 最终远端 Commit/Tree SHA 由本报告交付回执记录；本报告不将计划中的 SHA 冒充已知身份。
