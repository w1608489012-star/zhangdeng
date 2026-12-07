# FINAL-BATCH05-PHASE02-DEF10 施工报告

## 结论

DEF-10 的限定页面接线已实施并完成隔离定向验证。结果为 **IMPLEMENTED / WAITING FOR CONTROL REVIEW**。本报告不关闭 DEF-08 或 DEF-09，不调整44项业务完整性评级。

## 工程身份

| 项目 | 身份 |
|---|---|
| 分支 | v2-final-batch05-layout-redesign-implement01 |
| 授权产品基线 | 0ab61576abcff6be464f42321e61ec3a573eeb2f |
| 基线 Tree | 4b01ba05e12b19c21c3388cdb471a18b97436874 |
| 基线 Parent | 4ee3dee9a9524366d18ae215c35046e531b4134a |
| 基线 App Tree | f75d383265950883c44aadef20dd68c6aa288521 |
| 开工时报告 HEAD | f6a3af94ec429458d648553a6d43b79f579fc3a1 |
| 开工时报告 Tree | 9d2e697c39cdc55553862761ae1ec4b87aada5b6 |
| 开工时报告 Parent | 0ab61576abcff6be464f42321e61ec3a573eeb2f |
| DEF-10 产品提交 | f583045f0fdcb8f3d85bebf6d7ee7dd3cc908eab |
| DEF-10 产品 Tree | 9188eee6886c4da102893d78c9cebfd877e2de02 |
| 产品提交 Parent | f6a3af94ec429458d648553a6d43b79f579fc3a1 |
| 产品 App Tree | de66db177856e662508e07dd3b1ed56c48e592e2 |

开工时工作树干净。产品提交仅包含 AutomationPage.qml 与 FeatureCatalog.js 两个获准的 V2 QML/目录文件。

## 原始责任与根因

原合同完整摘录及来源校验见 [DEF10_SOURCE_CONTRACT.md](DEF10_SOURCE_CONTRACT.md)。

- **#33 工作空间计划入口**：基线目录把 automation-workspace-plan 标为 not_wired 并路由至 automation/plan。自动化页面已有真实 runHistory 视图；工作空间确认请求以实际运行记录和 awaiting_confirmation 状态表达，详情中的拒绝动作仍经过原 unresolved 守卫。旧 plan 页签没有绑定该数据。
- **#35 工作流审批入口**：基线目录把 workflow-approval-preview 标为 not_wired 并路由至 workflow-center/preview。该页签承担工作流草稿保存预览语义，不是跨模块待审批面板。现有“工作流”页面已包含 workflowPendingApproval 实际面板。

## 依赖与安全边界

- **DEF-08**：本次未调用或修改文件搜索、重命名预览、安全目录枚举、文件权限或执行 API；本路由不依赖 DEF-08 的未复核安全能力。
- **DEF-09**：本次只复用稳定目录 FeatureCatalog.js 中的 #33/#35 项，不改动另外41个 ID、全目录状态解析、Bridge 或 DEF-09 施工文件。DEF-09 仍为 IMPLEMENTED / REVIEW PENDING。
- 自动化服务在真实装配中可能未连接。main.py 仅在对应实验装配路径创建自动化适配器；无服务时运行视图继续显示“未连接”，不声称为空或可用。
- 工作流待审批面板仍仅在真实 crossModuleEnabled 与 pendingApproval 同时成立时可见。批准/拒绝操作仍要求跨模块能力、存在具体待审批项、unresolved == false 且 runnerBusy == false，其后仍经过原确认合同。本次未启用 workflow-manual-run。
- 页面路由只改变定位，不创建计划、不授权、不审批、不启动工作空间或运行工作流。

## 最小改动

1. FeatureCatalog.js
   - #33 改为 automation/runs 条件入口，说明该页读取真实运行记录，不会授权或启动工作空间。
   - #35 改为 workflow-center/workflows 条件入口，避免将其与草稿保存预览页签混淆。
   - 两个稳定 ID、命令 ID 与目标 ID 保持原值。
2. AutomationPage.qml
   - 旧页面 plan 选择通过既有 selectSection 规范到 runs，避免旧入口落到占位页。
   - 未修改任何服务、业务操作、权限守卫、确认对话框或数据读写逻辑。

## 定向 RED/GREEN 证据

可复现脚本和原始输出见 [def10_route_probe.py](def10_route_probe.py) 与 [def10_route_probe_result.txt](def10_route_probe_result.txt)。

- **RED（授权基线）**：直接从基线 Git 对象读取原始 QML/目录，确认 #33 是 automation/plan/not_wired、#35 是 workflow-center/preview/not_wired，且旧 selectSection("plan") 保留占位状态。
- **GREEN（真实 QML 运行时）**：在隔离 QT_QPA_PLATFORM=offscreen 的 QML 引擎中加载正式 AutomationPage.qml，调用实际 selectSection("plan")，观察返回真且 selectedSection == "runs"；断连提示仍可见。加载正式 WorkflowCenterPage.qml，观察 workflows 路由有效；fallback 无待审批事实且未开放跨模块能力。
- **状态与稳定身份**：使用正式解析器验证43项 ID 集合不变；StableUiFeatureCommandProvider 仍生成43个唯一 route-only 命令，#33/#35 的 ui.feature.<id> 和目标身份保持不变。实际 Bridge 未装配时，两个入口的状态解析为 disconnected，不是“尚未接入”或“当前可用”。
- **安全守卫**：脚本核对自动化运行记录读取来自 runHistory；拒绝动作仅对真实 workspace_confirmation + awaiting_confirmation 详情显示并在未决状态下禁用。工作流待审批面板/批准/拒绝控件继续使用既有跨模块、待审批、UNKNOWN、运行占用条件。
- **验证环境**：Python 3.12.4 环境中的 PySide6/Qt 6.8.3；QML 为 offscreen 隔离加载。没有调用正式 main.py、数据库、用户档案或真实 Bridge。

### 验证边界

没有正式连接数据库或实时业务 Bridge；因此不声称本次实测出现了真实待确认工作空间计划或真实待审批工作流。合成服务事实未被伪装成正式业务数据。Windows 可见窗口、鼠标键盘及真实服务态仍属原生后续验收范围。

未运行正式 pytest、EE01、static_only，也未修改正式测试或 Pin。test_gui_closure04.py 的历史占位合同在本轮未改、未运行；此范围的测试合同适配留待统一独立审查。

## 稳定入口与业务评级

43个稳定 UI ID 总数及命令身份均未变；仅 #33/#35 的定位目标变化。未新增、删除或改写其它入口。

没有调整44项业务完整性账本评级。DEF-09 既有状态、DEF-08 PARTIAL、TOCTOU责任及 FILE-CORE03 锁定均保持原样。

## 累计 Pin 影响（未同步）

详细数据见 [pin_impact.csv](pin_impact.csv)。

- 本次两文件被现有清单引用于 **8个 approved scopes / 128个唯一节点**，合计 **9条文件 Pin 引用**。
- test_scopes.json、runner、approved nodes、Pin值均未修改。
- 所有9条引用在授权产品基线上的文件实际 SHA-256 已与清单 Pin 不一致，故为继承的历史失配；本候选更新了两份实际文件身份，新的候选精确 SHA-256 已列入 CSV，需等待统一 Pin 治理。
- 按既有累计账本继续登记：25个范围/328节点、51个源码文件/207条失配 Pin。该历史汇总未在本次全量重算；本次8范围与之有重叠，不作简单相加。

## DEF-09 归档保全

原 DEF-09 包 D:\codex\handoff\FINAL_BATCH05_PHASE02_DEF09_f6a3af94.zip 的 SHA-256 复算为 3189483bb6b6d1b8bef30be5ec34c884e2174ac66727c67979c22672813dbc9f。原件未覆盖或修改。DEF-09 尚待审的责任和状态均不因本次更新而关闭。

## 交付文件

本地 Git 提交保留本报告、源合同摘录、运行探针、原始输出、Pin影响明细、源码补丁及 SHA-256 清单。Git Bundle、交付 ZIP 与 GIT_RECEIPT.txt 保存在 D:\codex\handoff；交付包记录其精确身份。

