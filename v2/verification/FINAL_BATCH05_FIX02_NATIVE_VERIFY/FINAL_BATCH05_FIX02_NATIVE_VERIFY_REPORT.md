# FINAL_BATCH05_FIX02_NATIVE_VERIFY_REPORT

- 令号：FINAL-BATCH05-FIX02-NATIVE-VERIFY（t1022u / pt1022u）
- 机器：`85b0a0b8-8416-4411-9a4e-ec7dcc9a0b47`（笔墨书香的电脑）
- 时区：Asia/Shanghai（UTC+8）
- 复验日期：2026-11-30
- 性质：只复验，不改产品源码；不关闭 FIX02、Batch04 或 Batch05；不宣布整批最终 PASS
- 总控已裁决：CONDITIONAL GO；D-UAT02-02 保持 OPEN。本报告不自行改写该裁决。

## 1. 门禁 0：FIX02 提交身份

在工作树 `D:\codex\zhangdeng-final-batch03`、分支 `v2-final-batch05`（仅本地、未推送）用原生 git `E:\Git\cmd\git.exe` 核验，**不是**以已知父提交冒充修复版本。

| 项 | 值 |
|---|---|
| FIX02 Commit | `30a02ef25e614ea59a9baff8540b88e9ddf94064` |
| Tree | `fb3be33411744c421ec9e44610213a5a2a3ad65f` |
| Parent | `098967bb420d850a37cee26e1714c490ffcb9a6c` |
| 父 Tree（已知） | `0a33d6d22ce672a6493acd90ef649e8dfcf70ebc` |
| 提交说明 | Fix Batch 05 GUI binding and lifecycle defects |
| AuthorDate / CommitDate | 2026-11-30 15:41:30 +0800 |
| HEAD 是否等于已知父提交 | 否（HEAD_EQ_KNOWN_PARENT=False） |
| Tree 是否等于已知父 Tree | 否（TREE_EQ_KNOWN_PARENT_TREE=False） |

正式 FIX02 报告：`v2/construction/FINAL_BATCH05_FIX02_REPORT.md`  
工作树与 HEAD blob 一致的 SHA-256：`cd19dcb0f2d5ad498c3d915e64188037da572c71e75cbb4febfe10fd620f65e5`  
FIX02 修订后 HANDOFF_DEFECTS SHA-256：`cf35a2fb3087e07f021077b2efec82bbfc9856e2199ae2d811b656164ab5d225`（与正式报告记载一致）

核验方法：`git rev-parse HEAD/^{tree}/HEAD^`、`git log -15`、`git show --stat --name-status`、独立计算报告 SHA-256，并与已知父提交 `098967bb…` / 父 Tree `0a33d6d2…` 对照。HEAD 不是父提交，产品 `v2/app` 相对父提交有实质差异（17 个 app 文件等）。门禁 0 **通过**，随后才启动 GUI。

12 项缺陷定义以 FIX02 正式报告为准；D-UAT02-09 页号勘误为 page-10。盒上早期 Batch00 / UIUX 同名 FIX02 材料未混用。

本轮未改 `v2/app`。跟踪树在开工时相对 HEAD 干净；`v2/tools/evidence/ee01-*.json` 的既有未跟踪文件未删除、未纳入本轮归档提交。

## 2. 12 项缺陷逐项复验矩阵

正式入口：`D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe -u -B v2\app\main.py --dev-isolated-db --dev-window-size 900x650`，至多一个已批准 lab。窗口标题「掌灯」，类 `Qt683QWindowIcon`，属于官方 python 子进程。隔离目录均在 `C:\Users\16084\agent-tools\batch05-fix02-native-verify\runtime-*`。截图为 PrintWindow(PW_RENDERFULLCONTENT)。关闭用 WM_CLOSE，不杀进程。物理窗口约 1143×860，DPI=120（125%）。

| 编号 | 结果 | 一句证据 |
|---|---|---|
| D-UAT02-01 | 通过（关闭守卫有效）；关闭期 TypeError 仍有残留 | 正常关闭工作台/业务页后父子进程退出码 0、TEMP 释放。私人资料未保存草稿时，导航与 WM_CLOSE 均被守卫拦住：标题仍为「私人资料」，页面与导航仍在；点「继续编辑」后仍在该页；随后点「放弃草稿并关闭」才以退出码 0 结束。个人技能页一次关闭日志出现 App.qml `shell.currentPage/modeLabel/sidebarModeNotice` 为 null 的关闭期 TypeError（子进程仍为 0），不得称为关闭期问题已彻底消失。 |
| D-UAT02-02 | **仍 OPEN**（本轮未复现） | 本轮有限次、有代表性的正式启闭均未出现 0xC0000005。按令不得自行标记已修复，即使本轮表现较好也保持 OPEN。 |
| D-UAT02-03 | 部分通过 | 「恢复默认…」在 Enter / Space / UIA Invoke 下均只打开一次对话框并取消。第一次鼠标点击命中按钮但当时未观察到对话框。无服务自动化页未找到 `enabled=false` 的可测禁用按钮，禁用不可激活未形成完整原生证据。 |
| D-UAT02-04 | 部分通过（残留绑定错误） | 无服务自动化页明确显示「自动化规则服务未接入…不启停或触发执行」「自动化规则列表尚未连接」，无成功回执。同时 stderr 仍有 `AutomationPage.qml:847` 与 `:856`「Unable to assign [undefined] to bool」（`visible` 绑定在 `runDetails` 为 undefined 时）。 |
| D-UAT02-05 | 通过 | 在 `--dev-knowledge-lab` 打开闪记，预览保存后弹出「保存前核对」，主按钮为「确认保存」，推断 `capturedKind=save`；已取消，未确认写入。PNG：`d05-confirmation-dialog.png`。自动化把正文打进标题栏是 typist/离屏输入局限，不是产品缺陷依据。 |
| D-UAT02-06 | 部分通过（残留绑定错误） | 无服务：设备「当前模式未启用」「当前会话未启用设备采样」；流程「当前模式未接入隔离工作流配置；不会读取正式工作流数据」；自动化未接入文案见 D-04。已连接 lab：设备为「隔离设备实验」，窗口为「合成窗口 · 固定替身 · 不操作真实桌面」。打开流程中心时另有 `WorkflowCenterPage.qml:889/898/904` undefined-to-bool。 |
| D-UAT02-07 | 通过（面板）；关闭期残留见 D-01 | Ctrl+K 后 `commandSearchInput` 可见，Esc 后关闭。命令面板打开期间无新的命令路由 TypeError。关闭期 `App.qml` currentPage 为 null 的记录见 D-01，不与运行期 TypeError 混记。 |
| D-UAT02-08 | 通过 | 工作台 `homeCoordinationSummary` 文本为「当前会话没有连接本地情境与协调状态；没有生成健康结论。」无 TypeError。该控件在官方 900×650 窗口中位于折页之下（top≈1945px，visible=false），需滚动才能看见，但不属于伪造默认业务值。 |
| D-UAT02-09 | 通过 | 设备 lab 历史趋势（page-10）显示「暂无样本；没有伪造趋势或用 0 填补缺失。」以及「历史只读刷新完成：0 条采样、0 条健康记录」。无 cutoffUtc 崩溃，stderr 无该页 TypeError。未点击开始监测。 |
| D-UAT02-10 | 通过 | 只读点击「开始自检」后状态「已完成」，结果文字「结果：未知 · 生成于 2026-11-30T08:09:47+00:00 · 数据库状态 只读可用 · 表 48/48」（对应 Asia/Shanghai 16:09:47）。未见 `.join()` TypeError。未保存诊断包，未确认健康报告。 |
| D-UAT02-11 | 通过 | 设备 lab 实时页：模式「隔离设备实验」，状态「尚未开始」，文案「开始监测后约每 10 秒采样一次」，偏好标签「仅本次临时实验生效，退出后不保留」，「尚无采样」「本次样本 0 条」。未点「开始监测」，无伪造样本。无服务会话则显示「当前模式未启用」。 |
| D-UAT02-12 | 部分通过（预览对话框未打开） | 刷新后 AutomationId `runtimeWorkspace_0/1` 与 `syntheticWindow_0..3` 唯一且无重复；第二次刷新后集合不变，截图 SHA 与第一次刷新相同。列表与安全声明正确，未执行真实窗口切换。第一次选中的是「只读不可操作」行，「生成切换预览」为 disabled，确认对话框未打开。 |

FIX01 导航回归（在 FIX02 提交上复验，而非停留在旧提交 `15106f88…`）：侧栏 `nav_home/workspace/files/settings` 标题依次为 工作台→工作空间→文件→设置→工作台，未退化。

## 3. N-01 / N-04 / N-05 / N-06 实际 PNG 与测量

**不得自行标 PASS。** N-02 已获总控 PASS，本轮不再开案。N-03、N-07 继承此前正式实机验收证据，见本节末；不得把 N-03 已取得的正式实机证据误记为仅有设计样板验证。

产品外观只有「浅色 / 深色」两个主题按钮，没有单独的「星夜」选项。本轮将「星夜主题」按深色主题的自绘视觉语言取证。

物理窗口 1143×860，DPI=120（125%）。UIA 高度如下；是否为逻辑像素由总控裁断。Token：`controlHeight` 标准 40 / 紧凑 32，`navHeight` 标准 40 / 紧凑 34。

### N-01 状态勾号、矢量图标、双主题

| 文件 | 盒路径（pack） | SHA-256 | 字节 |
|---|---|---|---|
| n01-home-light.png | `pack/N-01/n01-home-light.png` | `b9399eb8979086cec4a878773fd5ca41eeea6fdf9fd461f0d8065b3717995d34` | 144366 |
| n01-home-dark-icons.png | `pack/N-01/n01-home-dark-icons.png` | `b1169ead70af9b5110399f3766f9eb15430d4b0058cc164f0eb3344f8650dcb0` | 146172 |
| n01-settings-light-icons.png | `pack/N-01/n01-settings-light-icons.png` | `3cc3d23add18c5bd5cae73f2868db628f2c0198db1cf642e03ab130af2d935f3` | 201562 |
| n01-settings-dark-icons.png | `pack/N-01/n01-settings-dark-icons.png` | `824d2379a7a6f694a39e931bdd4b2e7b565b9f7d3f9bc1a5eb4a849b6c592081` | 202690 |

取证：浅色/深色工作台与设置页的侧栏矢量图标、主题按钮实际选中态。局限：未单独裁出独立「勾号」字形；900×650 下部分状态条在折页下。

### N-04 星夜/深色自绘弹窗标题栏

| 文件 | SHA-256 | 字节 |
|---|---|---|
| n04-settings-dark.png | `092b7eb4648294d1a1acd827a5a3885bff8603c132ac0a4d64114e05aa4b8941` | 202703 |
| n04-restore-dark-starry-titlebar.png | `0fd3acbad006832808708781b91b6391bf992bf20bd68841886a7d722b01cf89` | 197060 |

深色主题下打开「恢复默认界面设置？」自绘弹窗（已取消，未确认恢复）。PNG 实测 1143×860：

- 自绘弹窗标题带（约 x=300–860, y=200–250）：主色 `#1C232D`，邻区 `#202E3A`
- 弹窗面板主色：`#192A3A` / `#202E3A`，浅色正文约 `#EAF4FC`
- 主窗口系统标题栏仍为浅色约 `#F4F3F1`（OS chrome，不是产品弹窗）

局限：第一次基线会话未能打开该弹窗；补测会话已拍到正式深色弹窗。颜色采样窗口为 PNG 像素框，不是单独的 UIA「标题栏」控件。

### N-05 工作空间目标列、卡片、宽屏口袋对齐

| 文件 | SHA-256 | 字节 |
|---|---|---|
| n05-home-pockets.png（同 n01-home-light） | `b9399eb8979086cec4a878773fd5ca41eeea6fdf9fd461f0d8065b3717995d34` | 144366 |
| n05-workspace-page.png | `407de61563278f2ddcd719ac314f11ee80bcfeef4211f106a8a6a17bf07003dc` | 119811 |
| n05-workspace-scrolled.png | `dfd3d92024f3f749deafbeec4c1be2f7feabaf844ee1934a693d80b8507afd74` | 147333 |

取证：官方 900×650 下工作台「四次元口袋」与工作空间页滚动后的卡片/列。局限：正式窗口不是宽屏，宽屏口袋对齐只能在该约束下观察；部分目标列/「编辑当前空间」仍可能被折页裁切。

### N-06 标准与紧凑实际高度

| 文件 | SHA-256 | 字节 |
|---|---|---|
| n06-light-standard.png（同 n01-settings-light-icons） | `3cc3d23add18c5bd5cae73f2868db628f2c0198db1cf642e03ab130af2d935f3` | 201562 |
| n06-dark-compact.png | `84a877403f66350718fe69de98842a476a550447c21179e5f9f94481a1e3dd1d` | 223473 |
| n06-dark-standard.png | `f1cb619048da693109f2d55164a1dad99a1324a3bea3519e866fd4d6d4cee757` | 202670 |

UIA 实测高度（px）：

| 控件 | 浅色标准 | 深色紧凑 | 深色标准 |
|---|---|---|---|
| themeLightButton / themeDarkButton | 40 | 35 | 40 |
| densityStandardButton / densityCompactButton | 40 | 35 | 40 |
| restoreSettingsButton | 40 | **40（未随紧凑缩小）** | 40 |
| topSearchButton | 50 | 40 | 50 |
| nav_home / nav_settings | 50 | 42 | 50 |

局限：紧凑下主题/密度按钮为 35 而非 Token 32；导航为 42 而非 34；恢复默认按钮在紧凑下仍为 40。是否算合格由总控按 Token 与 DPI 口径裁断。

### N-03 / N-07 继承

N-03、N-07 **继承此前正式实机验收证据**，不是「仅有设计样板验证」。正式实机来源为 VISIBLE-UAT02-FINAL-CHECK 及更早 LAB01/RESUME 实机窗口取证（FINAL-CHECK 正式报告 SHA-256：`f6a4458ae3da6ed6a2fbe90555bdc3ad3534aa810dfd0f400d7df4d7632d60ad`）。FIX02 报告中若出现「独立样板修复」类表述，不得覆盖本项继承要求。N-02 保持总控 PASS，本轮不重开。

## 4. 启闭轮次、退出码、TEMP、0xC0000005

时间均为 Asia/Shanghai（UTC+8）。子进程为官方 python 子进程（窗口所属）。关闭方式：WM_CLOSE；知识页未保存草稿时第一次 WM_CLOSE 被守卫拒绝，记录后在隔离库内选择「放弃草稿并关闭」，再得到退出码 0。未杀进程。

| 会话 | 大约时间 | lab | 子进程退出 | TEMP 释放 | 0xC0000005 | 备注 |
|---|---|---|---|---|---|---|
| base-20261130T155957 | 15:59:57–16:02:00 | 无（isolated-db） | 0 | 是 | 否 | 运行期 AutomationPage undefined-to-bool |
| base-20261130T160433 | 16:04:33–16:06:31 | 无 | 0 | 是 | 否 | 同上 |
| device-20261130T160916 | 16:09:16–16:09:53 | device | 0 | 是 | 否 | stderr 干净 |
| window-20261130T161046 | 16:10:46–16:11:11 | window | 0 | 是 | 否 | 第一轮列表 |
| window-20261130T161257 | 16:12:57–16:13:24 | window | 0 | 是 | 否 | 第二次刷新稳定 |
| knowledge-20261130T161351 | 16:13:51–16:14:16 | knowledge | 0 | 是 | 否 | 误入个人技能页；关闭期 App.qml TypeError |
| knowledge-20261130T161611 | 16:16:11–16:17:58 | knowledge | 第一次 WM_CLOSE 超时（wait=258）；放弃草稿后 0 | 放弃后释放 | 否 | 关闭守卫有效 |
| pages-20261130T161944 | 16:19:44–16:19:54 | 无 | 0 | 是 | 否 | 驱动 attach 配置错误，窗口仍正常关闭 |
| pages-20261130T162028 | 16:20:28–16:21:07 | 无 | 0 | 是 | 否 | N-04 与无服务页；Automation/Workflow undefined-to-bool |
| knowledge-20261130T162224 | 16:22:24–16:24:16 | knowledge | 第一次 WM_CLOSE 超时；放弃草稿后 0 | 放弃后释放 | 否 | capturedKind 通过；守卫有效 |
| close-cycle-20261130T162503 | 16:25:03–16:25:15 | 无 | 0 | 是 | 否 | 短启闭 |

**0xC0000005：本轮未复现。** 不得标记该缺陷已修复。D-UAT02-02 仍 OPEN。未安装额外调试工具。

启动器进程在写出 RUNNING.json 后 `os._exit(0)`，部分会话记录 launcher 已退出或退出码 0。隔离目录均在 `C:\Users\16084\agent-tools\...`，未写入 `D:\codex` 或真实 LocalAppData。未删除历史隔离目录。

运行期与关闭期日志：各 `SESSION-*.json`、`*CLOSE.json`、`knowledge/finish-close.json`，以及隔离目录 `launcher-stderr.txt`。已打包入 `FINAL_BATCH05_FIX02_NATIVE_VERIFY_PACK.zip`。

## 5. 8 个受影响 approved 范围

本轮**未重跑** EE01，也未跑完整 29 范围。下列结果来自 FIX02 证据目录中既有 offscreen 运行/校验记录（Python 3.12.4 / pytest 7.4.4 / PySide6 6.8.3，qt offscreen）。离屏结果不能代替本轮原生窗口结论。

| 范围 | 关键运行 | 结果 |
|---|---|---|
| function_closure02 | RUN `20261130T071326562927Z` | **PASS 17/17**，exit 0。后续 VERIFY `20261130T072737708646Z` 仅为 pin/catalog，execution_status=NOT_RUN。 |
| product_realuse06 | RUN `20261130T071334911934Z` | **PASS 8 + 1 既有 SKIP**，exit 0。SKIP：`test_product_realuse06.py:407`「Windows symlink creation is unavailable without changing system policy」。VERIFY `20261130T072737719226Z` 为 NOT_RUN。 |
| product_realuse10 | RUN `20261130T071342238913Z` | **PASS 13/13**，exit 0。VERIFY `20261130T072737822540Z` 为 NOT_RUN。 |
| gui_closure02 | 最终 GREEN（FIX02 INDEX / 报告） | 15/15。VERIFY `20261130T072737766692Z`。 |
| gui_closure03 | 最终 GREEN | 10/10。VERIFY `20261130T072737857579Z`。 |
| gui_closure04 | 最终 GREEN | 21/21。VERIFY `20261130T072737736020Z`。 |
| product_realuse09 | 最终 GREEN | 10/10。VERIFY `20261130T072737734799Z`。 |
| final_batch01 | RUN `20261130T064815587282Z` | **保持 BLOCKED**。10 passed / 1 failed。失败节点：`test_final_batch01.py::test_normal_launch_selects_persistent_product_profile_without_enabling_unsafe_background_actions`。原因：`KNOWLEDGE-CORE02-FIX01 guard blocked an unreviewed child process`（`knowledge_core02_test_safety.py`）。后续 VERIFY `20261130T072737823528Z` 状态 VERIFIED 但 execution_status=NOT_RUN，不是一次成功重跑。未找到可在不绕过安全插件、不扩大批准范围的前提下走通的既有批准路径。保持 BLOCKED，不绕过插件。 |

## 6. 复验报告归档身份

内容归档提交（报告正文 + VISUAL_SHA256.json，不含被 gitignore 排除的 zip）：

| 项 | 值 |
|---|---|
| Commit | `e2d50fcb971e0f14d2b05148843f991ec1f8357c` |
| Tree | `8ef57c1a31c9b626708129a1ed6d118066c7d96c` |
| Parent | `30a02ef25e614ea59a9baff8540b88e9ddf94064`（FIX02 修复提交） |
| 分支 | `v2-final-batch05`（仅本地，本轮未推送） |
| 该提交中报告 SHA-256 | `79ad40d2238b70ae9d89181e083d74c15802c683a386384db81319503b1029e1` |
| 该提交中报告 git blob | `45ab2705685f033b5098ff19e7a05fdbe3ab26c7` |
| AuthorDate | 2026-11-30 16:28:38 +0800 |

本回填会使报告文件 SHA 变化；回填提交号见同目录 `RECEIPT.md`。

路径：

- 盒：`/workspace/final-batch05-fix02-native-verify/`
- 施工机：`C:\Users\16084\agent-tools\batch05-fix02-native-verify\`
- 交接：`D:\codex\handoff\final-batch05-fix02-native-verify\`
- 工作树：`D:\codex\zhangdeng-final-batch03\v2\verification\FINAL_BATCH05_FIX02_NATIVE_VERIFY\`

证据包 zip（仓库忽略，已放在上述盒/施工机/交接目录，未纳入 git）：`FINAL_BATCH05_FIX02_NATIVE_VERIFY_PACK.zip`  
zip SHA-256：`ed99214e4d4cf561312a8890a96e3ef70c77be1fc7e0fd0055893bcbd4afacaa`

工作树跟踪文件在回填提交后应干净；仍有既有未跟踪 `v2/tools/evidence/ee01-*.json`，未删除、未提交。产品源码 `v2/app` 相对 FIX02 提交无改动。未推送。

## 7. 剩余风险与未完成责任

1. **D-UAT02-02 仍 OPEN。** 本轮未复现 0xC0000005，不得关闭。
2. **残留 QML 绑定错误（源码仍在，本轮不改）：** `AutomationPage.qml:847/856`、`WorkflowCenterPage.qml:889/898/904` undefined-to-bool；部分关闭路径 `App.qml:1271–1309` `shell` 已空仍读 `currentPage/modeLabel/sidebarModeNotice`。
3. **D-UAT02-03 禁用控件、鼠标首次打开对话框** 的原生证据不完整。
4. **D-UAT02-12 预览确认框** 因选中不可操作行未打开；列表/ID 稳定性已取证，预览对话框内容未拍到。
5. **N-01/04/05/06 交实际 PNG 与测量，不自行 PASS。** 紧凑高度与 Token 不完全吻合；官方窗口非宽屏；N-04 系统标题栏仍为浅色。
6. **final_batch01 安全插件 BLOCKED** 保持原记录，无已批准绕行路径。
7. **完整 29 范围最终回归** 留待统一发布前执行，本轮未跑。
8. 五个 static_only 与 FILE-CORE03 仍锁定。未施工快捷键管理中心，未改 V1，未推送、未合并、未发布，未启动 Batch06。
9. 总体仍为总控的 **CONDITIONAL GO**。不关闭 FIX02、Batch04 或 Batch05，不宣布整批最终 PASS。等待总控最终裁决。

## 附录：关键 PNG 路径（施工机 pack）

根目录：`C:\Users\16084\agent-tools\batch05-fix02-native-verify\pack\`  
完整 SHA 见同目录 `VISUAL_SHA256.json` 与本报告第 3 节。
