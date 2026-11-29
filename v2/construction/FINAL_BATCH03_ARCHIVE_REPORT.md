# FINAL-BATCH03 正式设计冻结与归档

日期：2026-11-29（Asia/Taipei，UTC+8）

本文为总控批准的 Batch 03 正式归档。总控裁决：GO。Neon 最终独审通过。用户已体验原生可见样板并批准继续施工。正式冻结 V0.15 整体设计方向及统一 GUI 设计合同。本次不宣称全部真实交互、DPI 或产品功能验收通过。授权范围仅限最终归档与远端交付。本文只记录已批准的阶段结论、本机已核验的源码身份、已打开的既有报告与证据，以及后续责任；不增加产品功能，不修改产品业务源码，不重新设计，不制作 V0.16 设计原型，不重跑完整测试矩阵，不追加独立审查，不调用 Computer Use，不合并 main，不创建发布版本，不启动 Batch 04。

下文区分三类事实来源：【总控裁决】仅出现在本次归档令中、未在本树另作独立文件核验的陈述；【Git 核验】为对本机实际 Git 对象与工作树的核验结果；【树上既有文档】为已核验提交树内既有报告、合同与证据中的原文结论，本次未重跑、未改写。

## 一、总控 GO 裁决

2026-11-29，总控作出 GO 裁决，并声明：【总控裁决】

- Neon 最终独审通过。
- 用户已体验原生可见样板并批准继续施工。
- 正式冻结 V0.15 整体设计方向及统一 GUI 设计合同。
- 本次不宣称全部真实交互、DPI 或产品功能验收通过。
- 用户尚未反馈的 BUG 不得标记为已解决。
- 真实 DPI、完整产品功能及长期性能验收继续留后。
- 授权范围仅限最终归档与远端交付；不启动 Batch 04。
- 以下边界保持不变：V1/main 冻结；FILE-CORE03 LOCKED；V03B UNRESOLVED；REM-005 MITIGATED；五个 static_only 保持锁定。

本次归档步骤未重新测试、未追加审查、未调用 Computer Use、未修改产品业务源码。上述独审通过与用户体验批准沿用总控裁决；树上既有报告在写入时尚标明设计未冻结，本文只追加记录本轮正式冻结，不回改历史报告原文。

## 二、核验身份

【Git 核验】

- 仓库：`w1608489012-star/zhangdeng`（https://github.com/w1608489012-star/zhangdeng）
- 目标 GitHub 分支：`v2-final-batch03`
- 本机对象库：`D:\codex\zhangdeng-final-batch00-candidate`（其 `.git` 同时挂有多份工作树）
- 用于核验与写入的工作树：`D:\codex\zhangdeng-final-batch03`（共用上述对象库；归档前干净，且已检出 `v2-final-batch03`）
- 本工作树的 `origin` 指向本地仓 `D:\codex\zhangdeng-final-batch00-rem011-012-acceptance`，不可作为 GitHub 远端。官方远端统一使用 `https://github.com/w1608489012-star/zhangdeng.git`。
- 未使用、未改动：`E:\Projects\zhangdeng`、WSL 树，以及其他已有工作树（含脏工作树 `D:\codex\zhangdeng-final-batch01`，其检出为 `v2-final-batch02`）。

Neon 独审锚点：

- Commit：`f0eb37c793d1bf67844e99720dea620da46e8fd1`
- Tree：`84b0266e254308fe9af07e421c7abb0f715d4876`
- Parent：`828613c2b0b8ac6393f1ddd3c00988b3c3187de8`
- 提交说明：`docs: incorporate classical design contract into v0.15`
- 提交时间：2026-11-29 17:11:42（Asia/Taipei，UTC+8）
- 本机名称：`v2-final-batch03~1`

最终体验准备提交（本归档提交的授权父提交）：

- Commit：`ab5709e031e8cb48aa0aa0a739a76c9af61f0699`
- Tree：`e384e57a7a9a7b21c2ef4f40594c1c3e78ac982e`
- Parent：`f0eb37c793d1bf67844e99720dea620da46e8fd1`（即上述 Neon 独审锚点）
- 提交说明：`fix: restore V0.15 command palette sample clicks`
- 提交时间：2026-11-29 18:30:38（Asia/Taipei，UTC+8）
- 归档前工作树 `HEAD` 即该提交，工作树干净，`HEAD^{tree}` 与指定 Tree 一致。

本归档提交是 `ab5709e0` 的子提交，仅追加本文件 `v2/construction/FINAL_BATCH03_ARCHIVE_REPORT.md`，不修改产品业务源码，也不覆盖 `FINAL_BATCH03_V015_REPORT.md`、`FINAL_BATCH04_RESPONSIBILITY_LEDGER.md`、`FINAL_BATCH02_ARCHIVE_REPORT.md` 或其他历史报告。归档提交的 Commit、Tree 及本文件 SHA-256 由提交后的交付回执与同目录校验文件记录，不把自身哈希写回正文。归档后，体验准备提交 `ab5709e0` / Tree `e384e57a` 以及 Neon 锚点 `f0eb37c7` 仍可从本机历史到达，且内容不变。

## 三、V0.13 至 V0.15 设计演进及用户裁决

【树上既有文档】，并辅以【Git 核验】对象身份。V0.13 决策原文（如 `CURRENT_DECISION`、V13 addendum、`ZD-UI-AUDIT02`）由 V0.14 报告记载为曾在 `v2-ui-design-archive` 阅读，这些独立决策文件本身不在本次核验的 Batch 03 体验准备树中以同名文件出现；下文不编造其条文，只转述本树已有记载。

1. **V0.13 视觉父版。** `v2/construction/FINAL_BATCH03_V015_REPORT.md` 与 `v2/design-research/FINAL_BATCH03_REPORT.md` 均记载：设计父版来自 `v2-ui-design-archive`，V0.13 原型 Blob 为 `b0399623419a71e4ab3047deb07c4a4b8382c549`。本次在体验准备树中核验：`v2/design-research/prototypes/zhangdeng-v2-four-dimensional-v13.html` 的 blob 正是该哈希。V0.14 报告写明曾同时阅读 README、CURRENT_DECISION、V13 addendum 和 ZD-UI-AUDIT02，并写明“视觉方向沿用 V0.13 决策。没有以本批声明设计冻结。”既有记载的已认可方向为“四次元·蓝天与星夜”、蓝白红金、原创灯火标与四向口袋。V0.14 整改账本还记载：设计归档只提供 V0.13 原型和“22 组离线回归通过”的历史说明，未找到可复用的 22 条原始用例定义，故 V0.14 重建具名用例，不冒称复跑原脚本。

2. **V0.14 设计收口。** 工程父版（其后作为 V0.15 起点）为 Commit `e6f7ab54df85aa8ba003eeef6c698d2df2efda15`，Tree `1d1c679fecfc001ee34a6920f5e42a482feaca5c`，说明 `docs: align spike report with final measurements`，时间 2026-11-29 14:36:53（Asia/Taipei，UTC+8）。【树上既有文档】`v2/design-research/FINAL_BATCH03_REPORT.md` 当时状态为 **PARTIAL（设计冻结候选）**。该批交付：完整交互原型 `zhangdeng-v2-four-dimensional-v14.html`、可重复构建/验证工具、原生 Qt Quick Spike、43 项入口映射、正式 GUI 合同候选 `GUI_DESIGN_CONTRACT_V0.14.md`、整改账本（P1×4、P2×6）。程序证据为：Edge headless 原型 **41/41 PASS**；原生 Spike **11/11 PASS**（含 900×650 / 1366×768 与蓝天/星夜、标准/紧凑组合，以及 `QT_SCALE_FACTOR` 100/125/150% 模拟）。真实可见 Qt 窗口、系统 DPI、用户键鼠、弹窗屏幕定位和产品程序启动均为 **NOT_RUN**。V0.14 合同文内状态为“候选，未冻结”，并写明最终冻结须由总控和用户裁决。V0.15 报告明确：V0.14 的原始报告、41/41 HTML 记录、11/11 QML Spike 记录、43 项入口映射和整改账本均保留，未覆盖或改写，不计作 V0.15 重新运行。

3. **V0.15 现代生产力候选。** 【Git 核验】本机历史按 Model → Material → Lighting / 原型 → Rendering 候选交付，再经视觉收口、经典原则补充与 N-03 样板修复：

   | 时间（Asia/Taipei，UTC+8） | Commit | 说明 |
   |---|---|---|
   | 2026-11-29 15:10:18 | `31edc1c2dd0f38f424598d9faee8dc6693a9dde4` | design: model v0.15 product information architecture |
   | 2026-11-29 15:17:57 | `1f6dbedf7d9623095b8ea2471ad70d398075aaf7` | design: add v0.15 tokens and native component library |
   | 2026-11-29 15:31:21 | `08dea62579bb44bbccb51beb1a8ebf94633fea75` | design: add interactive v0.15 product prototype |
   | 2026-11-29 15:59:00 | `2271698e7ca5245ea12880748ac34d8472deceba` | design: deliver v0.15 modern productivity candidate |
   | 2026-11-29 16:01:41 | `dc7bb2d5cbae36673bc6fc7533b13b23e36a7190` | docs: make v0.15 launcher portable |
   | 2026-11-29 16:02:38 | `1553c719f018af74399336df8d82197546ae7306` | docs: align v0.15 lighting acceptance status |
   | 2026-11-29 16:45:23 | `828613c2b0b8ac6393f1ddd3c00988b3c3187de8` | Refine V0.15 lighting and rendering evidence |
   | 2026-11-29 17:11:42 | `f0eb37c793d1bf67844e99720dea620da46e8fd1` | docs: incorporate classical design contract into v0.15 |
   | 2026-11-29 18:30:38 | `ab5709e031e8cb48aa0aa0a739a76c9af61f0699` | fix: restore V0.15 command palette sample clicks |

   【树上既有文档】V0.15 以“四次元·现代生产力”为交互式设计候选；恢复六大主导航（工作台、工作空间、文件、自动化、资料与技能、全部工具），设置独立直达，Ctrl+K 只搜索和定位；保留 26 个正式页面和 43 个稳定 UI ID。视觉方向沿用蓝天/星夜、蓝白红金、原创灯火标和四向口袋。后续 Lighting/Rendering 收口补充延续该方向，背景和卡片以柔和表面色为主，品牌色集中用于主操作、语义状态和局部标记，没有把星夜整体调浅。`V015_CLASSICAL_DESIGN_SUPPLEMENT.md` 在 Neon 锚点纳入 Batch 04 GUI 施工合同，当时文内仍写“不冻结设计”。`FINAL_BATCH03_V015_REPORT.md` 与 `DESIGN_SYSTEM_V0.15.md` 在体验准备树上的状态原文仍为“设计候选已交付，未冻结”。

4. **本轮用户与总控裁决。** 【总控裁决】用户已体验原生可见样板并批准继续施工；正式冻结 V0.15 整体设计方向及统一 GUI 设计合同。被冻结的合同主体为体验准备树中的 V0.15 设计系统、信息架构、43 项入口映射、经典设计原则补充，以及本文第十一节所列 Batch 04 强制继承要求。不再重新制作 V0.16 设计原型。该冻结不把 V0.14/V0.15 报告中的 PARTIAL、NOT_RUN 或离屏证据改写成真实交互、DPI 或产品功能验收通过。

## 四、MMLR 四阶段施工成果

【树上既有文档】来源主要为 `v2/construction/FINAL_BATCH03_V015_REPORT.md`。V0.14 阶段亦按同一 MMLR 框架收口，见 `v2/design-research/FINAL_BATCH03_REPORT.md`。本次未重跑这些检查。

V0.15 四阶段（报告原文）：

| 阶段 | 状态 | 主要产物与结论 |
|---|---|---|
| Model | PASS | `MODEL_V0.15_INFORMATION_ARCHITECTURE.md`、`V015_WIREFRAMES.md`、`V015_BUSINESS_ENTRY_MAP.md`。页面、对象、返回上下文与 43 项责任映射清楚。 |
| Material | PASS | `DESIGN_SYSTEM_V0.15.md`、`V015_REFERENCE_SYNTHESIS.md`、双主题/双密度 token、15 个 QML 模块（含 tokens、原创图形与可复用控件）及 `ICON_ASSET_LICENSES.md`。不依赖外部图标包/字体资源。候选 token、语义组件和原创资源有集中定义。 |
| Lighting | PARTIAL（离线程序检查通过） | `V015_LIGHTING_AND_INTERACTION.md`、可交互独立 HTML 原型；保留授权分层、取消、UNKNOWN、空/失败分离、键盘和焦点合同。逐项真实用户可读性与实机视觉验收仍未完成。 |
| Rendering | PARTIAL | 独立原生 QML 首页、工作空间双栏、命令面板、授权预览弹窗和组件展示；17/17 程序交互、离屏截图矩阵通过。真实可见 Windows 窗口及真实 DPI 未运行。 |

V0.15 报告记载的程序与视觉证据（均为既有记录，不是本归档重跑）：

- 环境：既有 Windows 环境，Python 3.12.4、PySide6/Qt 6.8.3。
- HTML 原型：10/10 交互检查，43 个稳定 ID，12/12 Edge headless 截图。
- 原生 QML：17/17 offscreen 程序交互检查，0 条 QML 警告；含 Return、数字键盘 Enter、Space、Esc、Ctrl+K、下拉键盘、Tab/Shift+Tab、开关/复选框及 10,000 行列表虚拟化（16 个可见 delegate）。
- 截图：HTML 12 张；QML 12 张基础主题/密度/尺寸矩阵、3 张组件/弹窗/列表附加图、2 张 Qt scale-factor 图。均标注为离线捕获或 offscreen，不是可见 Windows 截图。
- 对比：早期候选正文对比 22/22 通过 4.5:1 门槛；视觉整改后 token 对比 26/26 通过普通文本 4.5:1，次级正文 `mutedInk` 在四类主要表面均达到 7:1，最低值为蓝天画布上的 7.182:1。QML 双主题像素复核记载每主题 10 项布局/渲染检查通过；最低实测对比度包括蓝天主按钮悬停态 5.029:1、星夜危险按钮按下态 6.211:1、导航选中/悬停最低实测 11.323:1。此为 token 计算或离屏像素核对，不构成完整 WCAG 认证或实机状态验收。
- 样板首帧约 1.02–1.15 秒；1.0 scale 一次工作集观测为 92,016,640 bytes。仅为本轮样板测量，不外推完整产品或长期性能。
- 125%/150% 是 Qt scale-factor 模拟。真实可见窗口、真实 Windows DPI 100%/125%/150%、用户键鼠、弹窗实机定位：报告原文为 **NOT_RUN**。
- 因只修改设计研究/独立样板，没有变更正式源码或 EE01 哈希，当时未重跑业务 approved 范围；不代表重新验收业务回归。

V0.14 对应 MMLR：Model PASS，Material PASS，Lighting PARTIAL，Rendering PARTIAL；41/41 与 11/11 为该批离线/offscreen 记录，真实窗口同样 NOT_RUN。

本正式冻结不改变上述 PARTIAL 与 NOT_RUN 的技术含义，只冻结已认可的整体设计方向与施工合同，作为 Batch 04 的继承基线。

## 五、现代软件设计参考与经典设计理论融合

【树上既有文档】以 `V015_REFERENCE_SYNTHESIS.md` 与 `V015_CLASSICAL_DESIGN_SUPPLEMENT.md` 为准。这些文件声明：资料用于指导结构、状态和原生组件技术，不复制商标、图标、插画、专有组件或产品界面；书目链接只用于核对书名与作者，不表示引用了原著特定章节、页码或逐字表述；未直接核对的内容不得加引号或归因给作者。本文不新增引用。

现代软件设计参考及对掌灯的转译（摘自参考综合文）：

| 来源 | 可参考原则 | 对掌灯的转译要点 |
|---|---|---|
| Microsoft Fluent 2 与 Design Tokens | 语义 token、跨主题一致性、组件系统 | raw token 与语义 token 分层；双主题共享组件行为。不复制 Fluent 色板、图标、圆角比例或品牌语言。 |
| Windows app design | 清楚、可访问、响应式、符合桌面操作 | 900/1366/1920 布局、鼠标键盘并重、保留 Windows 字体和窗口习惯。不把产品做成默认 WinUI 控件样板。 |
| Apple HIG 设计原则与 Layout | 内容排序、信息层级、简单但不空洞、跨输入方式的一致上下文 | 先突出继续工作和对象详情；导航位置稳定；状态反馈与操作风险匹配。不移植 macOS 菜单栏、交通灯按钮、字体或窗口装饰。 |
| Linear 视觉刷新说明 | 高密度内容保持清晰；弱化抢占注意力的导航 | 主内容优先、导航安静、统一动作位置；控制卡片数量。不照搬其深色产品画面或品牌。 |
| Raycast 搜索栏 | 单一搜索入口、键盘优先、收藏/动作可发现 | Ctrl+K 搜索页面与对象，结果预览身份并定位。不开放任意动作或复制其图形语言。 |
| Qt 6.8 自定义 Controls | 可替换控件外观、复用原模板语义 | 公共 QML 控件继续继承 Qt Controls，集中实现外观。不用 Basic 默认皮肤直接交付，也不从零重造键盘语义。 |
| WCAG 2.2 | 普通文字对比、可见焦点、状态不只靠颜色 | 颜色计算与焦点状态纳入样板脚本；红/黄状态同时带标签。借用检验指标，不宣称掌灯 QML 产品已符合 WCAG。 |

经典设计资料（补充合同列出的公开书目入口）：梁景红《写给大家看的色彩书：设计配色基础（第 2 版）》；Josef Albers, *Interaction of Color*；Robin Williams, *The Non-Designer’s Design Book*；Adam Wathan 与 Steve Schoger, *Refactoring UI*；Jenifer Tidwell、Charles Brewer、Aynne Valencia, *Designing Interfaces*, 3rd ed.；Alan Cooper、Robert Reimann、David Cronin、Christopher Noessel, *About Face: The Essentials of Interaction Design*, 4th ed.。补充合同写明：Robin Williams 出版页列出的四项基本设计原则，与本合同的对比、重复、对齐、亲密性检查相对应；本合同是项目自己的操作转译，不是原文引述。60–30–10 被明确作为项目内部配色检查启发式，不归因于任何一部原著。

原创资产声明：灯火标志和四向“口袋”几何图形由本项目 QML/HTML 原生矢量几何绘制；QML 字体优先使用系统已有 Microsoft YaHei UI / Segoe UI，不把系统字体文件打进包；没有引入第三方图标包、图库或需要再分发许可的资产。

## 六、Neon 独立 GO 结论

【总控裁决】Neon 最终独审通过。本次归档未打开或转写一份独立的 Neon 审稿全文（该全文未作为同名文件出现在体验准备树中），也未追加独审、未重做验收。

【Git 核验】总控指定的 Neon 独审锚点即为 `f0eb37c793d1bf67844e99720dea620da46e8fd1`（见第二节），其内容是将经典设计原则补充纳入 V0.15，不是一份新的审查报告。

【树上既有文档】`v2/construction/FINAL_BATCH04_RESPONSIBILITY_LEDGER.md` 写明：该账本继承 Neon FINAL-BATCH03 独审报告所列七项非阻断责任（N-01 至 N-07），并记录 N-03 样板修复；它在写入时不表示设计冻结，也不代表正式应用已完成对应组件落地。本文只引用该账本已登记的七项，不把“非阻断”解释为这些项已关闭，也不把独审通过解释为真实 DPI、完整产品功能或长期性能验收通过。

## 七、N-03 样板修复及定向 RED/GREEN 证据

【树上既有文档】来源：体验准备提交说明、`FINAL_BATCH03_V015_REPORT.md` 补充节、`FINAL_BATCH04_RESPONSIBILITY_LEDGER.md`，以及证据文件 `v2/design-research/v015/evidence/command-palette-click-fix01/red.json` 与 `green.json`。本次未重跑该检查。

- 缺陷：Ctrl+K 候选项 Repeater 委托使用 `index`，但未将其声明为 required property；鼠标点击产生 `ReferenceError`，不能导航。
- 最小修复：在独立 V0.15 QML 样板中为委托增加 `required property int index`；仍调用现有 `app.navigate(...)`。正式应用 `App.qml` 未修改。
- 范围：仅 V0.15 独立样板；未连接业务服务、数据库或执行接口；未重跑完整矩阵；不是可见 Windows 桌面验收。

定向证据原文要点：

| 项 | RED（`red.json`） | GREEN（`green.json`） |
|---|---|---|
| status | FAIL | PASS |
| phase | red | post-fix |
| 环境 | Python 3.12.4，PySide6 6.8.3，Qt 6.8.3；1366×768，sky，standard；offscreen 鼠标事件 | 同左 |
| Main.qml SHA-256 | `bf9bf9d6e1cd76018d79a2fcb68b4adaafb8556ba780d50eb63240535f2211cc` | `0fe231fd685e69bfc416e19ea8ee7583a251b705cb3cd87b0df6f466741fc520` |
| 工作空间 / 文件 / 个人技能 / 自动化 | 四项均 `pass: false`，实际路由停留 `home`，弹窗未关闭 | 四项均 `pass: true`，分别到达 `workspace` / `files` / `knowledge` / `automation`，弹窗关闭 |
| 警告 | 四次 `Main.qml:587: ReferenceError: index is not defined` | 空列表 |
| 预览计数/弹窗 | `preview_unchanged: true` | `preview_unchanged: true`；预览对话框未打开 |

【Git 核验】该修复对应体验准备提交 `ab5709e031e8cb48aa0aa0a739a76c9af61f0699`，相对 Neon 锚点的差异为样板点击修复及上述证据/说明文件，不是正式产品业务源码变更。N-03 完成范围仅限设计样板，不据此销账其余 N 项，也不把正式应用 Ctrl+K 路径标为已修复。

## 八、N-01 至 N-07 后续责任账本

【树上既有文档】逐项抄录自体验准备树中的 `v2/construction/FINAL_BATCH04_RESPONSIBILITY_LEDGER.md`。该文件在写入时标注“Batch 04 尚未启动”。本归档不改写账本原文，不因设计冻结而将 OPEN 项标为已解决。

| 编号 | 独审发现 | Batch 04 处理要求 | 账本状态（原文） |
|---|---|---|---|
| N-01 | ZDStatusBanner 及权限提示中的 Unicode 勾号在指定系统字体下可能显示缺字方框。 | 正式组件使用项目矢量勾号图标；在双主题及相关状态下核验实渲染。 | OPEN；Batch 04 必须处理 |
| N-02 | 星夜主题输入框占位文字未显式使用次级文字 Token，实渲染对比不足。 | 正式输入框使用语义化占位文字 Token；核验双主题正常、焦点和禁用状态。 | OPEN；Batch 04 必须处理 |
| N-03 | Ctrl+K 候选项委托使用 index，但未将其声明为 required property；鼠标点击产生 ReferenceError，不能导航。 | 为 Repeater 委托声明 required index；维持现有 app.navigate 路由路径，确保候选点击只导航。 | FIXED：仅 V0.15 独立样板；正式应用 App.qml 未受影响 |
| N-04 | 星夜授权弹窗出现 Qt Basic 默认白色标题栏。 | 正式 Dialog 提供符合主题的自定义 header；检查键盘焦点、关闭和双主题可读性。 | OPEN；Batch 04 随行处理 |
| N-05 | 短标签按钮视觉偏心，四次元口袋四向按钮宽度不一致，另有卡片行高及目标序号间距问题。 | 复用公共按钮排版并统一口袋入口几何基准；只在实际影响识别或操作时调整行高、间距。 | OPEN；Batch 04 随行处理 |
| N-06 | design-system/tokens.json 的紧凑控件高度为 32 px，Tokens.qml 为 34 px。 | 正式 Token 单一来源对齐；更新依赖样板及对应校验，避免双值漂移。 | OPEN；Batch 04 随行处理 |
| N-07 | genericPage 对部分路由显示英文内部名称；历史 comparisons 目录仍保留 FIX01 前截图。 | 正式页面替代泛化样板并使用本地化路由标签；保留旧截图为历史记录，在索引中指向当前有效证据。 | OPEN；Batch 04 随行处理 |

账本同时写明：N-01、N-02、N-04 至 N-07 均不因 N-03 样板修复而销项；保留六大导航、43 个稳定 UI ID、26 个页面责任、V0.15 已认可视觉方向和现有样板成果。

【总控裁决】用户尚未反馈的 BUG 不得标记为已解决。除账本已记载的 N-03 独立样板修复外，不得把用户未书面反馈、本树亦无对应关闭证据的缺陷标为已解决。

## 九、统一设计系统、公共组件及 43 项入口映射

【树上既有文档】，路径均相对于体验准备树。

统一设计系统以 `v2/design-research/v015/DESIGN_SYSTEM_V0.15.md` 与 `design-system/tokens.json`、`native-qml/controls/Tokens.qml` 为候选规范。原则包括：内容优先；以细微色面、字重、间距和位置建立层级；保留蓝白红金，红金不代替对错状态色；标准/紧凑只调密度与间距，不把主要文字缩小到难读；动效短而克制；关键状态同时用文字、图形或布局传达。候选语义色包括 Canvas、Rail Surface、Surface、Surface Raised、Ink、Muted Ink、Primary、Brand Red、Brand Gold、Border、Focus；普通文字最低目标 ≥4.5:1，次级正文以 ≥7:1 为优化目标。字体优先 `Microsoft YaHei UI`，回退 `Microsoft YaHei`、`Segoe UI`。本冻结将该设计系统及经典原则补充作为正式 GUI 施工合同，但不把其中“尚未冻结”的历史措辞从原文件中删改。

15 个公共 QML 模块（另有样板壳 `Main.qml`）位于 `v2/design-research/v015/native-qml/controls/`：

`Tokens.qml`、`ZDButton.qml`、`ZDCard.qml`、`ZDCheckBox.qml`、`ZDComboBox.qml`、`ZDEmptyState.qml`、`ZDIcon.qml`、`ZDLampMark.qml`、`ZDNavItem.qml`、`ZDPermissionCard.qml`、`ZDScrollBar.qml`、`ZDStatusBanner.qml`、`ZDSwitch.qml`、`ZDTabButton.qml`、`ZDTextField.qml`。

设计系统要求这些控件保留 Qt Quick Controls 的键盘与辅助技术语义，通过 style delegate 替换外观，不以非语义 `Rectangle` 替代交互控件。选择 Controls Basic 是实现基础，不是视觉结论。组件原型与正式应用主题隔离。

43 项入口映射的权威全文为 `v2/design-research/v015/V015_BUSINESS_ENTRY_MAP.md`。该文件声明：来源是当前 `FeatureCatalog.js` 稳定 ID 与 V0.14 已核对的 Bridge/V1 服务合同；重排发现路径，不改变任何真实功能状态、权限或后端服务；正式页面合计仍为 26；多个 ID 可合法共用页面、页签或弹窗。导航根：工作台、工作空间、文件、自动化、资料与技能、全部工具；设置独立直达；Ctrl+K 是全局定位入口。对象权限、执行结果和服务可用性仍以真实既有服务为准；原型合成状态不会成为业务回执。下表完整抄录 43 个稳定 ID 及其 V0.15 可发现入口，服务合同细节以原文为准：

| UI ID | 稳定 ID | 功能 | V0.15 可发现入口 / 表面 |
|---:|---|---|---|
| 1 | `home` | 本机工作台 | 工作台 → 本机工作台 |
| 2 | `navigation` | 导航与功能目录 | 全部工具 → 目录与分类浏览 |
| 3 | `quick-commands` | 快捷命令 | 全局入口 → Ctrl+K 全局命令面板 |
| 4 | `quick-control` | 快捷控制 | 全部工具 → 快捷控制 |
| 5 | `workspace-clipboard` | 工作空间与剪贴板 | 工作空间 → 空间列表与对象详情 |
| 6 | `workspace-clipboard-text` | 剪贴板文本 | 全部工具 → 剪贴板文本 |
| 7 | `workspace-favorite-add` | 添加常用入口 | 工作台 / 收藏 → 添加常用入口弹窗 |
| 8 | `workspace-favorites` | 常用入口 | 工作台 / 收藏 → 收藏列表 |
| 9 | `workspace-launch-preview` | 工作空间启动前计划 | 工作空间 → 启动计划确认弹窗 |
| 10 | `file-rename-preview` | 重命名预览 | 文件 → 重命名预览弹窗（写入锁定） |
| 11 | `file-task-details` | 文件任务详情 | 文件 → 任务详情抽屉 |
| 12 | `files` | 文件工具 | 文件 → 目录授权、搜索与结果 |
| 13 | `device-profile` | 设备档案 | 全部工具 / 设备 → 设备概览 |
| 14 | `device-trends` | 设备历史趋势 | 全部工具 / 设备 → 趋势页签 |
| 15 | `diagnostics` | 本地自检与报告 | 全部工具 / 设备 → 自检与报告 |
| 16 | `health-question-confirmation` | 健康问题确认 | 全部工具 / 设备 → 健康问题确认弹窗 |
| 17 | `health-records` | 健康记录 | 全部工具 / 设备 → 健康记录页签 |
| 18 | `running-windows` | 运行窗口 | 全部工具 / 应用与窗口 → 运行窗口列表 |
| 19 | `running-windows-workspaces` | 工作空间运行视图 | 工作空间 → 空间内应用运行状态 |
| 20 | `skills-apps-tasks` | 技能、应用与任务中心 | 全部工具 / 应用与窗口 → 应用、技能与任务中心 |
| 21 | `skills-apps-tasks-apps` | 应用登记 | 全部工具 / 应用与窗口 → 应用登记页签 |
| 22 | `skills-apps-tasks-skills` | 通用技能目录 | 资料与技能 → 通用技能目录 |
| 23 | `skills-apps-tasks-tasks` | 任务与权限记录中心 | 全部工具 / 协调 → 任务与权限记录 |
| 24 | `personal-knowledge` | 私人闪记与资料库 | 资料与技能 → 闪记与资料库 |
| 25 | `personal-knowledge-index` | 本地文本索引 | 资料与技能 → 本地文本索引页签 |
| 26 | `personal-skill-editor` | 个人技能卡编辑器 | 资料与技能 → 个人技能编辑器 |
| 27 | `personal-skill-invocation-preview` | 个人技能调用预览 | 资料与技能 → 调用预览弹窗 |
| 28 | `personal-skills` | 个人技能卡 | 资料与技能 → 个人技能列表 |
| 29 | `automation-rule-editor` | 自动化规则编辑器 | 自动化 → 规则编辑器 |
| 30 | `automation-rules` | 自动化规则中心 | 自动化 → 规则页签 |
| 31 | `automation-rules-activity` | 自动化活动记录 | 自动化 → 活动页签 |
| 32 | `automation-rules-runs` | 自动化运行记录 | 自动化 → 运行历史页签 |
| 33 | `automation-workspace-plan` | 规则触发的工作空间计划 | 自动化 → 工作空间待确认计划 |
| 34 | `workflow` | 工作流中心 | 自动化 → 工作流页签 |
| 35 | `workflow-approval-preview` | 工作流审批预览 | 自动化 → 审批预览弹窗 |
| 36 | `workflow-editor` | 工作流编辑器 | 自动化 → 工作流编辑器 |
| 37 | `coordination` | 任务协调 | 全部工具 / 协调 → 任务协调 |
| 38 | `insights` | 只读洞察 | 全部工具 / 协调 → 只读洞察 |
| 39 | `proactive-coordination` | 主动协调 | 全部工具 / 协调 → 主动协调 |
| 40 | `scenario-editor` | 情境规则编辑器 | 全部工具 / 协调 → 情境规则编辑器 |
| 41 | `scenarios` | 情境建议目录 | 全部工具 / 协调 → 情境建议目录 |
| 42 | `settings` | 设置与状态 | 设置（独立入口） → 外观与应用状态 |
| 43 | `settings-shortcut-editor` | 快捷键编辑 | 设置（独立入口） → 快捷键分类 |

导航合同（原文要点）：每个稳定 ID 具有一个主入口和一个语义明确的目标表面；搜索结果可进入真实页面或对象详情，但搜索不会调用执行器、读取剪贴板、打开文件或消耗权限；收藏、快捷命令和返回只定位对象，不复制权限；空结果、读取失败、未授权、目标失效、部分完成和 UNKNOWN 是不同呈现状态。该映射是设计入口映射，不是新的功能能力清单。

## 十、用户体验、未反馈缺陷与留后验收

【总控裁决】

- 用户已体验原生可见样板，并批准继续施工。树上提供的样板启动入口见 `v2/design-research/v015/README_V0.15.md` 与责任账本：在已核验的 Python 3.12.4 / PySide6 6.8.3 环境中，从仓库根目录运行 `python -B .\v2\design-research\v015\native-qml\run_v015_native.py --visible --width 1366 --height 768 --theme sky --density standard`。该程序只展示合成数据，不连接业务数据库或执行真实任务。本次归档未调用 Computer Use，也未代替用户重做可见体验。
- 用户尚未反馈的 BUG 不得标记为已解决。N-01、N-02、N-04、N-05、N-06、N-07 保持 OPEN。N-03 仅在独立样板 FIXED，正式应用 Ctrl+K 路径不得据此销账。
- 本正式冻结不宣称全部真实交互、DPI 或产品功能验收通过。
- 真实 DPI、完整产品功能及长期性能验收继续留后。树上既有报告中的真实可见窗口、真实 Windows DPI 100%/125%/150%、用户键鼠与弹窗实机定位仍为 **NOT_RUN**；样板首帧与工作集数字不得外推为完整产品或长期性能结论。

## 十一、Batch 04 强制继承责任

除既有 Neon 责任账本（第八节）外，总控补充以下用户体验后的正式施工要求。【总控裁决】这些要求属于正式 GUI 施工合同，不再重新制作 V0.16 设计原型。本次不启动 Batch 04，只登记继承责任。

- 四次元口袋四角按钮等宽等高、文字居中、轴线对称。
- 同类按钮、文字基线、图标与状态标签严格对齐。
- 工作空间目标序号、名称、说明和状态采用统一列布局。
- 卡片内容与边缘保持合理距离。
- 优化宽屏空间比例，避免内容过于松散。
- 滚动条保持轻量且易于操作。
- 深色填充不得影响文字辨识度。
- 所有正式页面统一中文用户界面文案。
- 清除正式产品中的样板占位内容及工程测试入口。

上述要求与树上既有的 `V015_CLASSICAL_DESIGN_SUPPLEMENT.md`、N-05（口袋几何与对齐）、N-07（正式页面中文标签、清除泛化样板）方向一致，作为 Batch 04 必须执行的合同条款一并继承。已通过的 V0.15 样板成果与 43 项/26 页责任仍为基线，不授权无边界的视觉重做。

## 十二、保持不变的边界

【总控裁决】与【树上既有文档】一致，本归档后继续有效：

- V1/main 冻结。推送前远端 `main` 为 `1b2fe97f697d04ca09b9af5c2d5e71e4d1da236a`；本归档不合并、不推送 `main`。
- FILE-CORE03 LOCKED。
- V03B UNRESOLVED。
- REM-005 MITIGATED。
- 五个 `static_only` 范围保持锁定。
- 不修改产品业务源码，不重新设计，不重跑完整测试矩阵，不追加独审，不调用 Computer Use，不发布，不启动 Batch 04。

## 十三、远端预推送状态与归档交付说明

【Git 核验】对 `https://github.com/w1608489012-star/zhangdeng.git` 执行 `git ls-remote --heads --tags`（归档提交之前）的相关引用：

| 引用 | SHA |
|---|---|
| `refs/heads/main` | `1b2fe97f697d04ca09b9af5c2d5e71e4d1da236a` |
| `refs/heads/v2-final-batch00` | `8b64d414bd8bf9e124df98cc44cd75b553e0ad2b` |
| `refs/heads/v2-final-batch01` | `9e77fa693f8db57664074bdca56cc73c0a78b58c` |
| `refs/heads/v2-final-batch02` | `8f08b1071736f84e8e106b5af55e44ddc29015cf` |
| `refs/heads/v2-final-track-x01` | `48205b73eb163731ca7ab11ef262bff56e9f5beb` |
| `refs/heads/cloud/final-batch02-rem-completion` | `715b1f8943444944d4032b449a9b837162d510a5` |
| `refs/heads/v2-ui-design-archive` | `29934ce94413cb42eba3566f8e0b7dfff2526a1c` |
| `refs/tags/v0.6.0` | `1b2fe97f697d04ca09b9af5c2d5e71e4d1da236a` |

远端当时不存在 `refs/heads/v2-final-batch03`。本机 `v2-final-batch03` 历史包含完整本机施工链（经本机 Batch 02 归档 `bc4428b410a4f6a18bb34f5a543b5b71e0fa6c57`），与远端 `v2-final-batch02` 快照 `8f08b107` 的提交链不同；因目标分支为新建引用，优先以非强制方式推送本机归档历史，不强推覆盖任何既有交付分支。本机 `v2-final-batch02` 仍为 `25e6dd009ff1c0071e1961bca9cf1ab856270c24`，与远端快照并存、均不移动。完整本机历史另以 Bundle 保存。不上传敏感数据、原始运行日志、官方数据库或凭据。最终远端 Commit / Tree / Parent、源码一致性核验、Bundle 路径与 SHA-256 见提交后的交付回执。
