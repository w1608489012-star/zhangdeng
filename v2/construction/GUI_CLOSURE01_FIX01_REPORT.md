# GUI-CLOSURE01-FIX01 修复报告

## 结论

本批只修复功能目录与 Core01/Core02 之间的技能导航接口回归，并核验 `WinError 32` 清理异常。没有增加业务功能，没有操作桌面控制，没有修改 V1。程序性回归通过；真实 Windows GUI 未执行，仍为 **PARTIAL**。

## 基线与范围

- 分支：`v2-gui-closure01-fix01`
- 父 Commit：`3c3949190ad1d3f45b0b6b678b81703897dfe022`
- 父 Tree：`af4925697286d8e12089aff9c72d362167a0dbf4`
- 基线源码身份与上述父提交一致；工作副本来自 GitHub 导出，没有 `.git` 元数据。因此 EE01 摘要中的 `native_git_checkout` 按实际情况为 **BLOCKED**；本次提交通过 GitHub API 的父 SHA 保护方式写入指定独立分支，没有声称完成 Git 原生检出。
- 改动限于 AllFeatures 页面、App 路由连接、既有 GUI-CLOSURE01 测试节点、EE01 清单哈希锚点、损坏的远端节点清单恢复、证据与本报告。
- Core01、Core02 测试源码及断言未修改。

## RED：缺陷复现

修复前在隔离 Python 3.12.4 / pytest 7.4.4 / PySide6 6.8.3 环境，通过 EE01 命名入口运行：

| 范围 | 收集 | 结果 | 关键失败 |
|---|---:|---|---|
| `skill_core01` | 20 | 18 PASS、1 FAIL、1 SKIP | QML 绑定 `onOpenSkills` 时提示该属性不存在 |
| `skill_core02` | 21 | 19 PASS、2 FAIL | 两个技能页面交互测试均因 `onOpenSkills` 不存在而无法创建 QML 页面 |

Core01 原有 symlink 用例因当前 Windows 账户不能创建测试符号链接而 SKIP；本批保留原断言及跳过原因。RED 日志和 JSON 摘要保存在 `v2/tools/evidence/gui-closure01-fix01/`，文件名前缀为 `ee01-20261122T023023765804Z` 与 `ee01-20261122T023038665353Z`。

## 最小修复与导航契约

1. `AllFeaturesPage.qml` 恢复 `openSkills()` 信号；目录中“个人技能卡”现有按钮恢复标识 `openPersonalSkills`，点击时只发出旧兼容信号，不同时触发通用信号。
2. `App.qml` 将 `openSkills` 接到 `requestNavigate("personal-skills")`。新版通用 `openFeature(route)` 仍接到同一 `requestNavigate(route)`，目录仍保留43项稳定功能 ID 和通用导航。
3. 在原有 GUI-CLOSURE01 节点内增加兼容断言：通用路径只产生一次 `personal-skills` 路由；旧按钮只发出一次 `openSkills`，且不重复发出通用导航；App 两个信号都经过既有 `requestNavigate` 安全守卫。测试节点总数仍为12。
4. 更新 GUI 测试所核验的 QML SHA-256 和 EE01 已批准来源哈希。测试范围、白名单节点、参数化节点数量和执行权限未变；`static_only` 仍不可运行。

## EE01 清单交付完整性修复

检查指定父提交时，GitHub 上 `v2/tools/approved_nodes.json` 的 Blob SHA 为 `38c0dbc2246d18a42538a5bdf7eede3983f4067d`，按 UTF-8 读取报错（字节位置1的 `0xaa` 非法）。本地导出副本的节点清单是合法 UTF-8 JSON，SHA-256 与 `test_scopes.json` 中固定的 `approved_nodes_sha256` 完全一致：`1a5b4e9a42ed695fd3dc036947ff4f9b405169d3044a00a2e02c05f6f59dc6f4`。本批恢复其既定内容，不增删节点、不放宽执行范围；恢复后的远端 Blob SHA 为 `109025d554c0b1664d4a40a92b771c2e78558045`，与本地原始 Git Blob SHA 相同，GitHub Blob 读取成功。

修改 `test_scopes.json` 的 GUI 测试源码指纹后，EE01 首次验证按规则在 `manifest_hash` 预检阶段停止，收集节点数为0、执行状态 `NOT_RUN`。同步更新运行器中固定的 catalog SHA 锚点后，规范化运行器 SHA 保持原值 `34c71ac30f406d872fe59dc9ae5765581adb581ab0297a407103be90cd35b764`；`list`、各范围 `verify` 均正常。这次预检阻断已保存在相应证据中，没有绕过安全入口。

## GREEN：批准范围回归

所有范围均先通过 `verify` 精确收集，再通过原 EE01 `run` 入口执行。Qt 均为 `offscreen` 程序交互，不代表真实 GUI。

| 范围 | 审核节点 | 实际结果 | 运行耗时 | 状态 |
|---|---:|---:|---:|---|
| `gui_closure01` | 12 | 12 PASS，0 FAIL / ERROR / SKIP | 2.719 秒 | PASS |
| `skill_core01` | 20 | 19 PASS，0 FAIL / ERROR，1项既有 symlink SKIP | 12.687 秒 | PASS（含既有 SKIP） |
| `skill_core02` | 21 | 21 PASS，0 FAIL / ERROR / SKIP | 10.359 秒 | PASS |
| `skill_visible_fix01` | 6 | 6 PASS，0 FAIL / ERROR / SKIP | 5.953 秒 | PASS |
| `efficiency_smoke` | 15 | 15 PASS，0 FAIL / ERROR / SKIP | 0.984 秒 | PASS |

合计 74 个审核节点：73 PASS、1项既有 SKIP、0 FAIL、0 ERROR。五个 `static_only` 范围未运行。每个范围的 collection 日志、run 日志及 JSON 摘要（适用文件）均保存在 `v2/tools/evidence/gui-closure01-fix01/`；每份摘要保留精确节点、命令、源码哈希、退出码和计时。

## WinError 32 独立核验

- RED：Core01 与 Core02 QML 创建失败后，pytest 退出清理期间出现 `PermissionError [WinError 32]`，临时目录无法删除。原始异常保持在 RED 日志中，未清理或覆盖原始目录。
- GREEN：修复 QML 组件绑定后重新运行 Core01 与 Core02；两个原始 run 日志均无 `WinError 32`、`PermissionError`、`Exception ignored` 或 traceback。其余三个范围也未出现此类资源清理异常。
- 判断：异常与失败组件创建及其 QML/engine 清理链同时出现，并在组件可正常创建后消失；这提供了本批前后复测证据，但不能据此断言已定位某个特定 Qt 文件句柄。没有删除任何被占用文件，也没有触碰用户系统目录。

## 未完成及安全边界

- 真实 Windows 可见 GUI、鼠标键盘及截图：**NOT_RUN**；Computer Use 按本任务指令未调用。因此真实 GUI 验收继续 **PARTIAL**，不能由 offscreen 结果销账。
- Git 原生远端 clone/fetch：**BLOCKED**；当前运行副本无 `.git` 元数据。远端分支父 SHA 与提交树由 GitHub 接口核验，推送身份以远端分支头为准。
- symlink 创建权限限制：保留 Core01 的原有1项 SKIP，未提权、未改变系统策略。
- V1 `main`、`src/`、原有 V1 测试、正式数据库、正式用户资料：未修改、未访问。
- V03B：继续 **UNRESOLVED**；FILE-CORE03：继续 **LOCKED**。

## 回退

修复分支以父 Commit `3c3949190ad1d3f45b0b6b678b81703897dfe022` / Tree `af4925697286d8e12089aff9c72d362167a0dbf4` 为回退锚点。若需撤销本批，仅在 `v2-gui-closure01-fix01` 上回退本批提交；不改动其他分支、不合并、不发布。最终 Commit 与 Tree SHA 以本批交付消息及该分支远端头为准。
