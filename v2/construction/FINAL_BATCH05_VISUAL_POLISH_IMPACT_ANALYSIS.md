# FINAL-BATCH05-VISUAL-POLISH-IMPLEMENTATION01
## L3 变更影响分析（施工前）

### 基线

- 分支：`v2-final-batch05-visual-polish-implement01`
- 父 Commit：`c4ec436de67a4ff0b40eb5628b5c6078f8fa311f`
- 父 Tree：`5734687ded31b3fb2ab8de3b47faf4bd11200558`
- App Tree：`ced0340a062f6df14cc7be3356212202d4db2d46`
- CLOSURE04 合格回归基线：29 个批准范围、380 节点、378 PASS、2 个既有 SKIP、0 FAIL、0 ERROR；此为父版本证据，不代表视觉候选已通过。
- 视觉审计包：`FINAL_BATCH05_VISUAL_POLISH_AUDIT01.zip`，SHA-256 `8fff657d9a09126152d870fe33d2bc339bbfc7cd4b4f02da21c521e850d465fe`。
- 原生证据来源：UAT03、UAT04、UAT05 的归档报告、截图和 SHA256SUMS；审计包 A-E 文档与桌面副本哈希已核对一致。

### 变更对象与 L3 理由

本批会修改共享 QML 控件及其调用页面。`gui_closure04` 钉定 43 个正式 QML 文件，是共享组件的最广影响面；另外 20 个批准范围对 `App.qml`、页面和组件有精确源码 Pin。按钮、弹窗、输入、页签、复选框、下拉框、文本尺寸或路由附近布局的变化可能同时影响焦点、键盘语义、禁用状态、危险操作辨识、草稿守卫、对象导航及无障碍名称，因此按 L3 处理。不同于业务核心，本批不触碰数据库、权限服务、运行器、调度器、V1 或安全插件。

### 数据库/业务合同使用方及不变项

视觉变更可能接触的业务表面包括工作空间配置与运行、自动化规则及计划、工作流编辑/审批、私人资料索引、设备诊断/健康记录、应用启动预览、文件搜索与重命名预览、收藏、剪贴板及命令导航。只调整表示与可达性；不得改变 Bridge 调用顺序、数据绑定身份、许可判断、任务创建、审批确认、写入、清空、启动、取消或 UNKNOWN 恢复行为。

始终保留：V0.15 双主题、双密度、六大导航、火焰标与四次元口袋；43 个稳定 UI ID、26 项页面责任；V1 冻结、FILE-CORE03 LOCKED、V03B UNRESOLVED、五个 static_only 锁、工作流编辑/运行许可分离、B2 事务与 ABA 保护、草稿/关闭守卫、Ctrl+K 仅搜索和导航、剪贴板显式操作及快照复核、所有权限/审批/失败/UNKNOWN 提示。

### 关联批准范围（按父版 `test_scopes.json` 的实际源码 Pin 消费映射）

以下 21 个批准范围的 Pin 涉及本批页面或公共组件；完整 29 范围回归门禁另按总控令执行：

| 范围 | 被钉定 QML |
|---|---|
| `gui_closure04` | 全部正式页面和 15 个公共组件（43 个 QML 文件） |
| `function_closure01` | AutomationPage |
| `function_closure02`、`function_closure03` | App、WorkflowCenterPage |
| `function_closure04`、`function_closure05` | App、AutomationPage |
| `product_realuse01` | App、WorkspaceCorePage |
| `product_realuse02` | AppsPage、WorkspaceCorePage |
| `product_realuse03`、`product_realuse04` | WorkspaceCorePage |
| `product_realuse05` | WindowSwitchPage、WorkspaceCorePage |
| `product_realuse06` | FilesPage |
| `product_realuse07` | ClipboardPage、PersonalKnowledgePage |
| `product_realuse08` | PersonalSkillsPage |
| `product_realuse09` | DeviceLivePanel、DeviceSelfCheckPanel、DeviceTrendsPanel |
| `product_realuse10` | App、AppsPage、ClipboardPage、FavoritesPage、HomePage、QuickControlPage、SettingsPage |
| `product_realuse11` | AutomationPage |
| `product_realuse12` | WorkflowCenterPage |
| `product_realuse13` | AutomationPage、WorkflowCenterPage |
| `product_realuse14` | App、CoordinationPage、DevicePage、HomePage、WorkflowCenterPage |
| `final_batch01` | App、ClipboardPage、SettingsPage、SkillsCatalogPage |

### 施工前核验与方案约束

- 已核实审计包 A-E 和 UAT03/04/05 报告、原生截图目录；抽查的截图在对应 SHA256SUMS 中匹配。
- P3 动效建议 `SC-10` 延期，不扩大范围。
- `VP-PG-01C` 任何改变首页纵向布局/四次元口袋构图的提案均延期；本批只做获批 4A 的对齐、比例及留白修复。
- 全部 276 项小字号审计项须按正文、说明、元数据、状态和紧凑表格角色分类，不机械缩放；紧凑模式不得压小文字。
- 代码提交按依赖分波保存；源码变更后不在 Pin 未获准前运行 EE01。最终由 Antigravity 限定/集中复审，随后申请/使用获准精确 Pin，再执行关联范围与 29/380 回归。

### 状态

施工前影响分析已完成。源码整改、候选 QML 渲染、全量 Pin 复算及回归仍待后续工作；不得将本文件误读为实施或验收通过证明。
