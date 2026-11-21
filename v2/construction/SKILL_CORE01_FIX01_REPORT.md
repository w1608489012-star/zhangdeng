# SKILL-CORE01-FIX01 修复报告

日期：2026-11-21
仓库：`w1608489012-star/zhangdeng`
修复分支：`v2-skill-core01-fix01`
精确父提交：`3194f44857b7b22065acdf02263e84c2413f1984`
父 Tree：`692d827a56fc9dffe59d9cfd5c356b84d87364a1`

## 结论

FIX01 范围内的代码与测试修复已完成。最终获准测试通过；唯一跳过项为当前 Windows 账户不能创建测试 symlink。原始失败日志保留，未修改 V1。没有运行可见 GUI，也未运行 SKILL-CORE02。

本地测试目录为 GitHub 导出的源码目录，没有 `.git` 元数据。远端分支基线由 GitHub API 核对；不把该导出目录称为 Git 原生检出。本报告在实现提交之后作为报告定稿提交；实现提交与 Tree 身份记录如下。报告定稿提交及最终分支 HEAD 的完整身份由交付回复提供，避免将包含报告自身的提交 SHA 嵌入报告造成循环引用。

## 修复内容与证据

1. **QML 解析与委托索引**：将复制按钮的多语句 `onClicked` 写成合法代码块。offscreen 运行随后暴露委托引用 `index` 但未声明 required property 的运行错误；在目标顺序列表和目标摘要 Repeater 增加 `required property int index`。最终 QML 用例确认组件创建、目标重排及完整交互完成，且断言不存在 `ReferenceError: index is not defined`。
2. **隔离模式调用契约**：互斥模式测试明确传入 `plan_lab=False`，保留所有互斥断言；桥接测试使用公开属性 `targetChoices`。没有放宽 `resolve_session_mode()`。
3. **UNKNOWN 重放**：在未决状态下重放原确认明确断言 `SkillLabError` 安全阻断；工作空间行数不再增加，新业务写入被拒。随后只通过原操作的独立只读核验解除 UNKNOWN，SQLite 行数保持为首次提交后增加的一行，任务、运行与工作流计数不变。
4. **损坏配置与 Bridge 状态**：超限／不可信路径的读取异常现在使适配器转为 `blocked`、清除可见令牌并禁止写入；原配置字节与超限文件长度保持不变。恢复原合法配置并显式刷新后恢复 `ready`。Bridge 异常显示安全的通用状态，不包含本机路径；成功刷新后恢复真实适配器状态。
5. **未知操作生命周期**：两个相关测试先断言未核验时关闭被拒且临时目录和 SQLite 保留，再执行独立只读核验，最后正常关闭并确认临时根目录被清理。QML 测试 teardown 使用 `finally` 确保窗口、引擎、隔离资源和临时目录按序清理。最终运行没有 teardown ERROR 或 `WinError 32`。

关键隔离 SQLite 断言使用表 `workspaces`、`tasks`、`workspace_runs`、`workflow_runs`、`workflows` 的计数。UNKNOWN 首次提交仅增加一个工作空间；重放和拒绝写入均不增加行；只读恢复也不产生额外业务副作用。QML 确认生成的只是隔离工作空间配置，`workspace_runs` 保持 0；取消预览前后业务计数相同。

## 测试证据

环境沿用已核验隔离环境：Python 3.12.4、pytest 7.4.4、PySide6 / Qt 6.8.3，Qt `offscreen`。每次运行均通过 EE01 命名入口，未直接调用 pytest；Python 路径指向 `D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe`。未重新安装依赖。

| 范围 | 最终证据 | 结果 |
|---|---|---|
| `verify skill_core01` | `ee01-20261121T064425812883Z` | 20 节点核验通过；execution `NOT_RUN`；退出码 0 |
| `run skill_core01` | `ee01-20261121T064433166449Z` | 20 节点：19 PASS、0 FAIL、0 ERROR、1 SKIP；退出码 0；执行 11.719 秒 |
| `run efficiency_smoke` | `ee01-20261121T064452627387Z` | 15 PASS、0 FAIL、0 ERROR、0 SKIP；退出码 0；执行 0.937 秒 |
| 基线原始 RED | `ee01-20261121T050718108101Z` | 15 PASS、4 FAIL、1 SKIP、2 teardown ERROR；原文件未覆盖，SHA-256 `e140817d660da77459f9520822f57fcafaae22fad98e53f23f755601204d095e` |

唯一 SKIP 是 `test_corrupt_or_symlinked_config_fails_closed_without_overwrite` 中的 symlink 分支，因当前账户无法创建 symlink。该测试的损坏配置拒绝读取断言已实际执行；未提权、未改变系统策略，也未删除有效断言。所有修复期间生成的 125 份脱敏集合、运行、预检日志及 JSON 摘要均保留在 `v2/tools/evidence/`；扫描未发现 Windows 用户目录或工作区绝对路径。

QML 交互仅为 offscreen 程序性测试，不代表真实 Windows 可见 GUI 验收。可见 GUI：`NOT_RUN`。原生 Git checkout：`BLOCKED`（导出目录缺少 `.git`）。`compileall` 与 `git diff --check`：`NOT_RUN`；本任务没有将其作为测试结果宣称通过。

## 安全清单、矩阵与范围

- `skill_core01` 仍收集 20 个完整节点，`approved_nodes.json` 和安全守卫未放宽；只更新了实际修改 Python 文件的 SHA-256 与 catalog pin。参数化数量和精确节点未变。
- QML 文件不纳入 EE01 的 Python 源码 pin；其实际 SHA 记录在 `SKILL_CORE01_SOURCE_HASHES.json`。
- 43 项稳定 UI 责任矩阵无需修改；本修复没有扩展产品覆盖声明。
- 未修改 V1 `main`、`src/` 或 V1 测试；未访问正式数据、真实用户资料或执行真实程序。
- V03B 继续 `UNRESOLVED`；FILE-CORE03 继续 `LOCKED`；Windows 可见 GUI 继续 `NOT_RUN`。

## 变更路径

- `v2/app/qml/pages/PersonalSkillsPage.qml`
- `v2/app/tests/test_skill_core01.py`
- `v2/app/domain/personal_skill_lab.py`
- `v2/app/personal_skill_bridge.py`
- `v2/app/evidence/SKILL_CORE01_SOURCE_HASHES.json`
- `v2/tools/test_scopes.json`
- `v2/tools/test_runner.py`
- `v2/tools/evidence/ee01-20261121T06*`（125 份本轮脱敏证据文件）
- `v2/construction/SKILL_CORE01_FIX01_REPORT.md`

## 远端身份

- 实现提交 SHA：`efe0b16f1f8a4c312f863802be76dcf59465801a`
- 实现 Tree SHA：`ae0815315f04600edb50f459ea2aaf5524a16de6`
- 报告最终化提交与分支 HEAD：将在交付回复中提供。

不合并、不发布；完成本报告后停止，交总控审核。