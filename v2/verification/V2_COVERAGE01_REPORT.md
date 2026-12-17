# 掌灯 V2｜COVERAGE01 完整功能与界面覆盖盘点

日期：2026-11-18
仓库：w1608489012-star/zhangdeng
盘点分支：v2-coverage01-inventory
唯一产品基线：v2-file-history01-fix02 @ 2ba056cf0fb28acd9453232a53b20ef39d1e5487
基线 tree：b099661b9dddd6acc4dff50796604a823c6bbbec
盘点类型：只读源码、分支、历史施工报告与验收证据盘点；未施工新业务、未合并其他分支。

## 结论摘要

- 基线 SHA 在开工前通过 GitHub 分支引用和 commit/tree 元数据重新核对，与用户指定值一致，没有漂移。独立盘点分支从该 commit 创建。
- 43 项旧 UI 覆盖矩阵全部逐项保留在 [43 项对照矩阵](V2_COVERAGE01_43_UI_MATRIX.md)。分类为 21 个页面/面板/中心、9 个标签、9 个对话框/预览、4 个独立编辑器；快捷键编辑弹窗保留为“对话框/编辑器”，没有被并入设置页面。
- 基线 V2 具有可运行的四页外壳、工作空间配置/版本保护/命令导航/启动前计划预览/只读工作空间历史，以及文件实验搜索/重命名预览和只读历史。它仍是隔离实验候选，不等于完整 V1 产品，也不等于 43 项覆盖完成。
- 设置中心和三字段跨进程偏好持久化已在 v2-settings-ui01 / v2-settings-pref01 独立分支真实实现；这些提交不在本盘点基线的祖先链中，本报告只引用和盘点，不合并、不复制代码，也不把它描述为基线现状。
- 已有可见窗口证据只覆盖部分流程：UAT02 对合成文件搜索、预览、取消、历史查看，以及计划实验中的工作空间编辑/保存/预览/取消做过真实 Windows 操作；指定 900×650、1366×768、完整键盘焦点、历史详情变化后清除等仍有 NOT_RUN。设置偏好分支有跨进程可见操作，但截图导出 BLOCKED。
- V03B 八项 Windows 原生重命名执行失败保持 UNRESOLVED。V2 没有真实重命名执行入口；不建议在该根因未解且未取得新授权前推进真实文件写入链。
- 不计算“总覆盖百分比”：43 个 UI 单位、跨模块服务、安全链和真实 GUI 验收并非同一统计单位。自动化数量不能替代未施工能力或未完成的可见验收。

## 盘点口径

| 字段 | 本报告使用的含义 |
|---|---|
| 已实现且验证 | 该条目定义的受限范围已有实现，相关自动化/业务检查通过；若要宣称完整 Windows UI 通过，还必须在 GUI 列有真实可见证据。 |
| 已实现待验 | 有实质实现，但该功能的关键测试或真实界面观察仍缺。 |
| 部分实现 | 仅覆盖业务链的子集、实验模式或一部分入口；不能推定完整 V1 功能已迁移。 |
| 未施工 | 盘点基线中没有该功能的 V2 实现。导航字样、占位页或相似的不同功能不算实现。 |
| 候选待裁决 | 研究设想尚未获产品负责人选择，不列为必做或已批准。 |
| 暂缓 | 有明确暂缓意见，除非另行裁定，不进入近期施工队列。 |
| 退役 | 已明确排除当前产品候选范围；不表示要删除 V1 资产。 |
| 阻塞 | 当前由证据或安全条件阻止继续，不把它算作 PASS。 |

MMLR 依《V2_MMLR_CONSTRUCTION_STANDARD.md》定义为：模型（业务结构/身份/状态/权限）、材质（实际页面、微光令牌及组件）、灯光（信息主次、状态反馈、焦点与安全提示）、渲染（目标 Windows 可见窗口、操作、尺寸/键盘、截图与资源释放）。此为软件验收视角，不是 3D 渲染工程。矩阵逐项列证据；offscreen 测试只算程序性证据。

## 决策状态校准：第 12—15 轮

| 事项 | 盘点状态 | 证据与边界 |
|---|---|---|
| V1 已批准功能、安全服务与 43 项 UI 覆盖目标 | 已批准继承基线 | 43 项矩阵自身产品源码 SHA 为 9b911466dc233193dcc819c020838a2a91021dfa；矩阵证明 V1 UI 被实渲染过，不证明所有业务动作都验收完成。V2 的迁移范围应逐条保留，不因四页样机缩减。 |
| “灵活的胖子”及 MMLR 四阶段施工方法 | 当前任务目标/施工方法 | MMLR 标准将其解释为功能丰富但按需呈现、操作轻巧、状态可靠；它不批准某个视觉路线、架构或发布。 |
| 第 14 轮 A/B/C 原型 | 候选待裁决；研究参照获认可 | 第 15 轮明确用户认可的是“研究基准”，不推定选了 A、B、C。 |
| 第 15 轮组合方向 R | 候选待裁决 | 是推荐继续验证的研究方向，不是已签字的视觉/交互方案。 |
| 手动浅/深主题、标准/紧凑密度 | 产品偏好候选已有独立实现 | v2-settings-pref01 独立分支完成 V2 偏好服务与跨进程可见验证；不等于全设置页/43 UI 已迁移。 |
| 常用入口顺序与隐藏、设置搜索、局部恢复 | 候选待裁决 | 第 15 轮建议细化评审；不等于已纳入已批准需求。 |
| 后台驻留 | 暂缓 | 第 15 轮 A01 建议暂缓，仍保持任务保护。 |
| 开屏行为 | 候选待裁决 | 第 15 轮 A02 保持直接首页/静态品牌/短动效开放，需实测时间和资源，不是当前施工要求。 |
| 手动更新及数据回退 | 暂缓/未批准 | 第 15 轮 A07 明确不批准；先要旧库升级、备份和回退证据。 |
| Per-Monitor V2、Shell 扩展、全局热键、透明材质 | 候选待裁决，先做可行性隔离实验 | Windows 能力存在不等于 Tk/Qt 当前工程可直接满足体验或部署要求。 |
| 云依赖、AI 自动执行、无授权全盘搜索、无确认文件修改 | 退役（排除候选） | 第 15 轮明确不纳入；不得因 V2 扩展而重新引入。 |
| 第 12 轮整合、第 13 轮产品候选的具体条目 | UNKNOWN（原始稿不在指定分支树） | 第 15 轮附录引用《掌灯V2_第12轮研究总整合_20261106.docx》与《掌灯V2_第13轮产品方案候选稿_20261106.docx》，但指定基线树不含这两份原稿。只能采用第 15 轮明确复述的结论；不猜写其余研究细节。 |

第 15 轮文件首页写明“研究评审候选／未获产品批准／不构成施工指令”；其 D01—D04 都是待批准问题及未批准的建议默认值。因此“第 15 轮完成”不能被改写为产品方向已批准。

## 验收证据快照

这些数字来自引用提交中的历史报告，不是本次重新执行的测试：

- FIX02 收尾：V2 全量 209 项，208 PASS、1 SKIP、0 FAIL；文件历史领域 30/30、文件搜索领域 16 PASS/1 Windows 符号链接 SKIP、文件历史 QML 1/1、文件搜索 QML 10/10；V1 快捷命令 19/19、V03C 32/32、V04C 31/31；V09 80 项（50 PASS、30 平台跳过）。来源见 FILE_HISTORY01_FIX02_REPORT 的 closure 补验段。
- UAT02 后续可见验收：真实窗口完成合成 FILE-LAB 搜索、重命名预览、V1 取消核验和文件历史搜索/预览详情；另完成工作空间实验的草稿保护、保存、启动前计划及取消。随后独立核对 38 个合成文件的名称/长度/SHA-256/UTC mtime 无差异；只读观察连接前后任务数 2、data_version 1、摘要一致、观察连接 total_changes 0。后续检查仍有 NOT_RUN，且应用连接写计数没有插桩。精确条目见 UAT02 报告。
- Settings PREF01 独立分支：V2 216 项 215 PASS、1 SKIP；三个独立进程在真实 Windows 可见窗口验证主题/密度保存、跨模式读取与恢复默认。截图导出 BLOCKED；尺寸和完整 Shift+Tab/Enter 链 NOT_RUN。
- V03B 诊断：38 项中 25 PASS、8 FAIL、5 SKIP；八项首次失败 API 与 AppContainer 对照证据不足，根因 UNRESOLVED，不改 V1 来消除失败。
- 报告中的离屏 QML/QQuickWindow、HTML 原型和旧 Tk 截图均未折算成当前 V2 真实可见验收。

## 源码与证据引用索引

每个提交均为独立分支 HEAD 或报告明确记录的源码提交。除本盘点分支外均为只读参考，不把它们假定为已合并：

| 分支 | 精确 HEAD / 源码提交 | 主要范围 |
|---|---|---|
| v2-file-history01-fix02 | 2ba056cf0fb28acd9453232a53b20ef39d1e5487 | 本次唯一实现基线、集成工作空间/文件核心与 FIX02。 |
| v2-ui-shell01 | a8e5660edb315783170c17a90dc941b3c0ed1bab；SHELL01 代码提交 c931309a46f72aff8098c63c780c084e3c8a1b0c | Qt Quick/PySide6 外壳、首页、工作空间编辑壳和占位链接。 |
| v2-workspace-core01 | f5816ecf6b2529367888de64b94e49672754e3c8 | WorkspaceService/TaskService/LocalStore 隔离适配、保存/回读/并发保护。 |
| v2-core02-command-nav | 6407e735b6af2d943ab98747d90084349a29046d | Ctrl+K、稳定 ID、工作空间选择/版本复核与返回上下文修复。 |
| v2-core03-plan-preview | b37292e078c00be296c034ba7b0bac38c7a8b252 | WorkspaceService.prepare_launch 真实隔离计划、取消与预检状态。 |
| v2-core04-task-history | ff3c02aaa9d2bcbd4e6f6e42f0d0d398e5d60ec8 | 工作空间只读历史与审计核验。 |
| v2-integration-fix01 | 61fb3ac62e60a92e43bed8d870907274834dc052 | 未解决计划跨工作空间安全守卫、历史只读同步。 |
| v2-product-integration01 | 786460fce1499fa642cadd6c1f8d17b8a7e50bc7 | 模式诚实展示、首页会话状态和工作空间文案层级。 |
| v2-product-integration01-fix01 | e369297096d7e848a0e0e925e22d415b912a6117 | 首页任务/计划完整 ID 关联。 |
| v2-file-core01-readonly-search | b64d2d18c02a56e92a2454fc60a959880f6ea67c；适配器恢复提交 87b467708e1c9ee1d507fd1ad66fc0b68173258a | FILE-LAB 只读搜索、授权复核、取消/异常状态。 |
| v2-file-core02-rename-preview | bcce4efd345c6da5f2679bf88eb43d7f9ee188bb | 合成文件重命名预览、真实 V1 取消、历史状态交接；不执行重命名。 |
| v2-file-history01-readonly-audit | 685235acb210ed1155a7a34757a10959d26f17ef | 参数化有界文件历史读取与归属检查。 |
| v2-file-history01-fix02 | 2ba056cf0fb28acd9453232a53b20ef39d1e5487 | 本基线包含矛盾事件序列核验 FIX02。 |
| v2-settings-ui01 | fd1aaf6472a1329288ad783c9f0da9fdd5ce149b | 设置分类、可见主题/密度与恢复默认；真实窗口使用记录。 |
| v2-settings-pref01 | 09d07edc5750babc847a0b0cf7523176f565efbe；源码主体提交 90dc47c5ff36b6c516f2c735be915c412acb6d52 | V2 独立 preferences.json，跨进程主题/密度及恢复默认。与 FIX02 分支独立。 |
| v2-win11-visible-uat02 | 0c2ba2dc784bc69ab55f6d09e91690a59f045d97 | V2 真实可见窗口部分操作与残余 NOT_RUN；报告中的 UAT 结果应按项目范围读取。 |
| v2-v03b-diagnostic01 | e896493811ad116d59d0fa4d2e10839444d1aa35 | Windows 原生重命名失败的诊断，根因仍 UNRESOLVED。 |
| v2-construction-mmlr-standard01 | 6c77e96a104cd29ed2f2178cbd5e1c947adfde02 | MMLR 施工/验收标准；这是方法文档分支，不是功能合并。 |
| v2-win11-codex-uat01 | b2d0da63225f8b239fcae9349be65c4474d42e4d | 初始 Windows UAT 证据，仅用于历史参照。 |
| v2-upload-20261116 | f241be8140e6c90a4b7ec7af332c0e5a23b33093 | 初始资料上传分支，未据此推断产品功能。 |

## 证据完整性说明

本盘点使用 GitHub 只读接口核对 branch refs、commit/tree 与各报告/文档 blob。曾有更早任务记录 Git 原生 fetch 因 DNS 不能解析 github.com 而 BLOCKED；本任务未用 API 回读冒充 Git 原生 clone/fetch。未下载、构建或发布应用。具体路径和 blob SHA 汇总见以下两份矩阵/台账，并以 GitHub commit 固定版本链接读取。

本报告引用的主要文档：

- 旧 43 UI 矩阵：docs/evidence/zd-ui-unify03-all-pages/COVERAGE-MATRIX.md，blob 7a6e9764d5b827d3d029e264d8379f910b034196；矩阵声明 V1 产品源码 SHA 9b911466dc233193dcc819c020838a2a91021dfa。
- V1 导航图：docs/SB-005E-NAVIGATION.md，blob 8252bd72ad8ad5defbe3a9afd3e353ff4ac83ca5。
- V1 UI 结构/状态资料：docs/SB-009A-UI01-MODULE-MAP.md，blob 50aa07c5df4000f7c8b70c168f5296b5749826c5；docs/SB-009B-UI02.md，blob 0033e63f8c9f588c2cf36ca355cc0e9d2249fdcb；docs/SB-009C-UI03.md，blob 907c6be235fe51871ceb04aa365766841d47ff14。
- V1 情境/建议：docs/SB-006A-SCENARIOS.md，blob e238a3b93815ca349dc695f8a95497c5bfc647c7；docs/SB-006B-ADVICE.md，blob e9bd26f348bd4a7390ff784508a1552631855e72。
- V1 功能关闭/集成快照：docs/evidence/zd-final-integrate01/non-ai-functional-matrix.md，blob 806d51ad03d1ca1c4f68c22bcf95f6afd87be3c4；docs/evidence/zd-final-uat-prep01/non-ai-functional-matrix.md，blob 395ac205ae77561c6dd78691f97f341ab8556558。
- 第 14 轮阅读声明：v2/design/round14/00_请先阅读.txt，blob aebdbbe78bbc4d3dfd2699b1f9043cc97a313055；四页面 A/B/C 原型 HTML blob 8b0acd8f620f6030ef385c4d94f9ad4575f0395b；任务交互实验台 HTML blob 50f4aa3cad0793dec57dd779f0cb241592be70fa。
- 第 15 轮评审候选：v2/docs/掌灯V2_第15轮最终产品方向评审稿_20261108.docx，blob fb420b0b457431253ce04c8f4a488eb300ec5c67。
- MMLR 标准：v2/construction/V2_MMLR_CONSTRUCTION_STANDARD.md，blob e4367b216ea7667cfedf1a53b1fe693333b93967。
- V2 最终 FIX02 与 GUI 状态：v2/construction/FILE_HISTORY01_FIX02_REPORT.md，blob 1f7be8aaee2f43e5ada923e0c45a822221c53856；v2/verification/V2_WIN11_VISIBLE_UAT02_REPORT.md，blob 7772b3bba12f94aa4b9744f3168b0d5ccc9bd9b9。
- 设置持久化只读来源：v2/construction/SETTINGS_PREF01_REPORT.md，blob 9125c7f7c56c03d4062c4141798f4f928ad49cdd（v2-settings-pref01 分支）。

下一步仅是由总控审核本台账与任务链优先级；本盘点不授权功能施工、视觉路线裁决、架构冻结或发布。
