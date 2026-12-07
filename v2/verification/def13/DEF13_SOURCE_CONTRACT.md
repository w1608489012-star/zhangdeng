# DEF-13 原始责任合同摘录

## 来源身份

原始全产品路线图：`DELIVERABLE_I_DEFECTS_IMPACT_AND_REMEDIATION_ROADMAP.md`，SHA-256 `dcb7bdbbb267feb8daddb105a1d160532da00a6b994e96e6a4f70fe7d187abe1`。本目录 `source/` 保存与 DEF-12 使用的原件逐字节副本。

原始缺陷行：

> DEF-13 | P2（中等） | 首页四次元口袋跳转错位、重复摘要卡片、设置页过期状态、#22 演示模式假阳性 | HomePage.qml:427,491,575; SettingsPage.qml:562,826,913; AllFeaturesPage.qml:84-85 | 口袋「设备与协同」误跳 all；两张任务卡重复且冷启未刷新；设置页误报常用入口/诊断尚未接入；演示模式 #22 假阳性。 | 修正口袋目标路由、合并/区分首页运行与近期任务摘要、同步设置页真实状态、#22 增加 skillCatalog.connected 判断。

来源映射：`FUNC-01`（工作台总览）、`FUNC-02`（四次元口袋四域入口）、`FUNC-03`（43 个稳定入口状态）、`FUNC-28`（通用技能目录）。相关要求包括 `REQ-01` 工作台及主页信息呈现、`REQ-03` 全部工具真实服务状态。具体验收标准以路线图上述 DEF-13 行及其源矩阵为准；本轮不改变44项业务等级。

## 依赖与约束

- DEF-08 仍 PARTIAL、FILE-CORE03 LOCKED。DEF-13 不调用文件搜索/重命名服务，也不改变锁定能力。
- DEF-09 的 AllFeaturesPage 动态服务状态映射是本轮必须继承的基础。本候选已有 `skillCatalog.connected` 读取；本轮只补充 demo 会话不得被连接的示例桥误标为真实可用的会话语义，不改其他43项映射。
- DEF-10、DEF-11、DEF-12 的产品变更分别涉及自动化/工作流路由、启动参数、工作流和协调服务。本轮不改其实现，仅在 PIN/提交继承中保留。
- 首页任务历史使用既有 `WorkspaceHistoryBridge.refreshForWorkspace()` 只读刷新接口；不新增持久化或任务执行。

## 路由依据

DEF-13 原缺陷明确要求将口袋「设备与协同」从 `all` 改回相应业务页。冻结 V0.15 HTML 原型将该第四入口标记为 `data-route="device"`，且当前入口图标、辅助文字为设备状态与本地洞察。故本轮采用 `device` 为最小修复路由；协调摘要仍由首页独立“打开协调与洞察”入口进入 `coordination`。V0.16 旧验收样例中硬编码 `all` 的断言属于与 DEF-13 冲突的历史测试合同，保留并登记待后续集中治理，不修改正式测试。