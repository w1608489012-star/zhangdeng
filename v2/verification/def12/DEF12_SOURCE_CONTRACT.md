# DEF-12 原始责任合同与来源追溯

## 来源身份

原始文件：`D:\codex\handoff\final-batch05-full-product-integration-audit01\DELIVERABLE_I_DEFECTS_IMPACT_AND_REMEDIATION_ROADMAP.md`

随交付归档的逐字副本：`source/DELIVERABLE_I_DEFECTS_IMPACT_AND_REMEDIATION_ROADMAP.md`

SHA-256：`dcb7bdbbb267feb8daddb105a1d160532da00a6b994e96e6a4f70fe7d187abe1`

DEF-12 原始位置：路线图第 56 行；关联摘要见第 18 行。以下为原文，不以本摘要代替：

> DEF-12 | P2（中等） | 工作流列表步骤摘要误标、工作空间关联 `route` 必败、协调页缺关窗检查与 JSON 原样渲染 | `workflow_center_lab.py:668`; `workspace_associations.py:24,251`; `main.py:858`; `CoordinationPage.qml:1039` | 跨模块工作流摘要显示「不可编辑步骤」；下拉可选 `route` 收藏但保存必败；情境卡草稿切页后不被关窗门拦截；条件原样输出 `JSON.stringify`。 | 分别修正查表属性、过滤下拉选项、注册 `scenarioInsight.prepareClose` 至 `lifecycle.add_check`、格式化中文条件标签。

## 需求与业务责任映射

以下原始矩阵以副本随本交付，文件 SHA-256 见各文件本身的来源账本。

- `DELIVERABLE_A_REQUIREMENTS_TRACEABILITY_MATRIX.csv` 中 REQ-05 包含工作空间关联收藏责任，并指出 route 收藏出现在下拉但保存失败。
- `DELIVERABLE_B_PRODUCT_COMPLETENESS_LEDGER.csv` 中 FUNC-06 为工作空间关联（收藏、剪贴板转换预设、快捷入口）；FUNC-31 为工作流配置；FUNC-35 为情境卡规则；FUNC-40 为统一生命周期关闭门。
- `DELIVERABLE_C_FORMAL_MODE_SERVICE_WIRING_MATRIX.md` 用于核对正式装配和隔离实验装配的服务边界。本轮未据此宣称真实服务装配通过。

DEF-12 原始合同没有单独列出一个独立 FUNC ID；上述四个 FUNC 与 REQ-05 是实际相关责任，不扩展为 DEF-13 或其它功能范围。

## 依赖关系核查

| 责任 | 与 DEF-08～11 的关系 | 结论 |
|---|---|---|
| 工作流步骤摘要 | 只读列表展示 `ALLOWED_STEP_TYPES` 与 `CROSS_MODULE_STEP_TYPES`；不调用运行、审批或文件服务 | 不依赖 DEF-08 的文件安全能力；不改变 DEF-10 的页面路由/待审批面板或 DEF-11 启动参数 |
| 工作空间收藏候选 | 复用现有 FavoritesStore 项目，只在 WorkspaceAssociationBridge 的候选读取表面筛选 | 不修改路由收藏存储、路由服务或 DEF-09 43 项状态目录；不开放收藏 route 关联，也不改 schema |
| 情境草稿关窗门 | ScenarioInsightBridge 的现有 dirty 标记接入 SessionLifecycleCoordinator | 依赖已有 DEF-11 main.py 启动装配；保留其窗口尺寸行为，只增加一个关闭预检，不调用 DEF-08/09/10 服务 |
| 情境条件展示 | 只格式化已有固定条件字段和值 | 不改变条件求值、规则启停、建议、审批、导航、授权或执行 |

## 原始追溯文件哈希

| 文件 | SHA-256 |
|---|---|
| `DELIVERABLE_A_REQUIREMENTS_TRACEABILITY_MATRIX.csv` | `4b27f38d1f4ff775d9fb0e58889e26e7c34ce715f766f691d2d1c75590be24e5` |
| `DELIVERABLE_B_PRODUCT_COMPLETENESS_LEDGER.csv` | `127edf8b712b55bfc9320123e7cb51dbfc40812ff69be925f5dc453e24847175` |
| `DELIVERABLE_C_FORMAL_MODE_SERVICE_WIRING_MATRIX.md` | `da9655055f4948028589df67976578cfe3acb76b59b2c5af9a42c36dcaafac02` |

