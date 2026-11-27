# FINAL-BATCH00｜候选窗口识别定向收口报告

## 结论

**总体状态：PARTIAL。** V2 的最小过滤修复和 `product_realuse05` 七个批准节点均已通过。由于当前交接目录没有独立原始 Win32 探针文件，且本次复测桌面未再次出现该输入指示器窗口，原探针事实只能引用现有候选报告，留待独立验收方复核。不得据本次程序通过宣称完成了当前桌面的 UAC Input Indicator 实时复现。

## 基线与交付身份

- 原候选分支：`v2-final-batch00-candidate`，仍指向 `3a06a4f2f089f867d56dd4f570d4fa2bc0d2f488`，Tree `2cde6854d54d3514ded6c5aa348b13cbf0e84ea9`，保持未修改。
- 独立修复分支：`v2-final-batch00-window-identity-fix`。
- 源码修复提交：`ec559e8a7366e84de56606fe5c5b742ae4405585`。
- 源码修复 Tree：`ff2d9c696be343871d46d8c4dd0b8887b8e55773`。
- 父提交：`3a06a4f2f089f867d56dd4f570d4fa2bc0d2f488`。
- 最终报告作为后续独立文档提交；本报告不自引用其所在提交号。最终分支 HEAD/Tree 由交付回执记录。

## 原失败与根因证据

**历史失败：PASS（证据完整）。** EE01 原始回归记录 `20261127T024301325993Z` 收集 7 个节点，5 PASS、2 FAIL、0 SKIP、0 ERROR。两个失败与本任务指定节点一致：

- `test_window_search_workspace_identity_preview_and_v1_switch_are_real`：枚举列表按应用名选出的第一项并非被最小化的受控窗口，实际 `minimized=False`。
- `test_workspace_runtime_status_is_bound_to_full_registered_target_identity`：窗口数实际为 3，断言允许值为 0 或 2。

现有候选报告在 `D:\codex\handoff\final-batch00-clean-candidate\FINAL_BATCH00_CLEAN_CANDIDATE_REPORT.md` 第124—130行记录了只读 Win32 探针观察：可见顶层窗口类名为 `UAC Input Indicator`、`UAC_InputIndicatorOverlayWnd`；前者标题为空、非最小化，报告记载其 PID 与受控 Fixture A 相同。旧枚举仅检查可见性、拥有者、工具窗样式和 cloaked 状态，因此会把同 PID 注入的输入法辅助窗当成已登记应用主窗口。

**证据限制：PARTIAL。** `D:\codex\handoff\final-batch00-clean-candidate\` 下没有该原始探针 JSON/日志；目前可核对的是上述报告文本及经脱敏的 EE01 原始失败日志。本轮没有重新扫描桌面或调用 Computer Use。新的定向运行中受控 HWND 集合与预期一致，但本次会话未观察到输入指示器，因此没有把新运行冒充为该浮窗的实时复现。

## 最小修复

只修改 V2 `RegisteredApplicationWindowBackend`：在读取窗口标题之前读取类名，并仅忽略两个已观察到的精确系统类名（大小写不敏感）。不按标题是否为空过滤，因此普通已登记应用的无标题窗口仍可进入列表。

固定测试节点现会核对枚举 HWND 集合恰好等于两个受控 fixture HWND；并将 Fixture B 的标题仅在身份复核通过后清空，确认无标题应用窗口仍被列出。原来的实际窗口切换、最小化状态、任务及审计断言仍执行。另直接验证两个系统类命中、普通 fixture 类不命中。

未改 V1、`WindowIdentity`、进程身份/祖先链、PID、创建时间、授权或激活合同；未过滤所有空标题窗口；未放宽测试插件或进程启动白名单。

## 回归与清单

隔离环境：Python 3.12.4、pytest 7.4.4、PySide6 6.8.3。窗口 fixture 通过 Win32 创建真实受控 HWND；EE01 的 Qt 环境仍按其合同使用 offscreen，因此本结果不代表 Windows 可见 GUI 验收。

- `verify product_realuse05`：**PASS**，收集 7 个完整节点，0 变更许可。
- `run product_realuse05`：**PASS**，7 PASS、0 FAIL、0 SKIP、0 ERROR，退出码 0，执行约 4.42 秒。
- 强化断言覆盖空标题合法窗口、精确受控 HWND 集及已有实际切换链。
- `approved_nodes.json` SHA-256 仍为 `654b6680e058cbcd992aee8cccb8dd726f590db7ec89fada30a7347913d0b7c8`，工作树无差异；批准节点及节点总数未增删。
- 仅更新 `product_realuse05` 的两个受影响源码 SHA-256 pin；重算 `test_scopes.json` SHA-256 锚点。runner canonical SHA-256 仍为 `24d494819f158b2cf1c6a063b08028109f04c8c44e21d4a5a02535efd976ea62`，安全插件 SHA-256 未变。
- CRLF-aware `git diff --check`：PASS。仅运行了批准的 `product_realuse05`，未重跑 28 范围。

## 修改文件

1. `v2/app/domain/registered_application_windows.py`：精确系统窗口类过滤。
2. `v2/app/tests/test_product_realuse05.py`：强化既有节点，不增加节点。
3. `v2/tools/test_scopes.json`：只更新本范围受影响源码 pin。
4. `v2/tools/test_runner.py`：更新目录文件哈希锚点；规范 runner 哈希保持原值。

V1 源码、main、批准节点 JSON、安全插件、窗口操作权限均未修改。未调用 Computer Use、未推送、未改 main、未解锁 FILE-CORE03、未启动 Batch 01。

## 外置证据

脱敏原始与新运行证据归档于：

`D:\codex\handoff\final-batch00-clean-candidate\window-identity-closeout\`

- `historical-red/`：原 5 PASS / 2 FAIL 的 EE01 日志与摘要。
- `intermediate/`：施工过程中安全守卫拒绝变更后的子进程启动方式，以及一次错误的测试预期；均已修正，未更改安全守卫或产品范围。
- `green/`：本轮 7 节点 verify/run 的完整日志和 JSON 摘要。

该归档另有索引与 SHA-256 清单。原候选报告仍保留在证据目录根部，未覆盖。

## 验收状态与回退

- 修复实现及定向回归：**PASS**。
- 原始探针独立复核：**PARTIAL / 等待独立验收方**。
- 当前桌面浮窗实时再现：**NOT_RUN**（本轮未扫描桌面；本次运行未出现该现象）。
- Windows 可见 GUI：**NOT_RUN**。
- 独立验收前，修复分支保持候选状态，不推送。
- 回退锚点：父提交 `3a06a4f2f089f867d56dd4f570d4fa2bc0d2f488`。若总控拒绝此候选，可在该独立修复分支对 `ec559e8a7366e84de56606fe5c5b742ae4405585` 执行 `git revert`；不需移动或改写原候选分支历史。
