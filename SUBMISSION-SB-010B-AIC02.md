# SB-010B-AIC02 交付说明

**状态：** Cloud 开发与自检完成，提交总控独立复验；此报告不代表总控 PASS。

## 基线与范围

- 唯一父版：SB-010A-AIC01 完整源码，SHA-256 `3d2c41efe9b177b7e039c24d00e8b56d912e14db456484e6b668868430ed2c82`。
- 施工包 SHA-256：`928acc89148e3e4c08d6bfc73170aa684930ed9952eb89d5bddffaf070aad7bc`。
- 数据库保持 schema v12；没有新增数据库迁移、运行依赖或网络端点。
- 修改范围限于 AI Core 与既有 WorkflowService/WorkflowRunner 交接；没有启动 AIC03。

## 实现摘要

- 在 `ai_core.py` 增加与原 `ac_plan.v1` 并存的 `ac_plan.v2`。新协议仅接受固定白名单中的只读工具和“交接至用户已选工作流”工具，最多五步；拒绝重复键、未知字段、未知工具、重复步骤 ID、多个或非末尾交接步骤，以及模型控制的运行目标参数。原 v1 路径保留。
- 用户先从本地已启用且已授权的列表选择工作流。计划请求不会自动附加工作流名称、ID、定义、应用路径或授权细节。能力目录只公开审核过的固定技能元数据。
- 候选计划绑定工作流 ID、版本、定义与授权指纹。失效复核覆盖停用/重新启用、工作流或技能状态变化、目标变化及应用/目录授权撤销与重新授予；重审失败时不继续交接。
- AI 计划的单次批准只允许执行计划中的只读步骤并请求交接，不会调用 `WorkflowService`。用户还必须在原工作流中心再次检查完整定义并确认；随后仍走原 `start_run(trigger="manual", user_confirmed=True, expected_version=...)`、`WorkflowRunner`、原工作流审批和底层权限路径。
- 原工作流中心返回的真实 run ID 与数据库状态用于显示。排队、审批中、完成、取消、失败及待复核不会混报；未确定的外部操作结果不会由本层重试。关闭 AI Core 窗口不会重启已授权任务。

## 文件变更

- 修改：`src/super_brain/ai_core.py`、`ai_core_gui.py`、`app.py`、`workflow.py`、`workflow_gui.py`。
- 新增：`tests/test_sb010b_aic02_workflow_handoff.py`（16 项）、`docs/SB-010B-AIC02.md`。
- 新增本批测试、编译及父版基线日志，见 `test-results/SB-010B-AIC02-*.txt`。
- 三份 requirements 文件逐字节未变；schema 仍为 12。没有添加 Shell、脚本、任意插件或文件写入能力。

## 自检结果

- 父版施工前完整回归：648 passed。
- 当前完整回归：664 passed（父版 648 项 + 本批 16 项）。
- AIC01 专项回归：35 passed。
- AIC02 专项回归：16 passed。
- `python -m compileall -q src/super_brain tests`：通过。
- pytest 使用本地 loopback HTTP fixture；测试仅绑定 `127.0.0.1`，没有连接外部网络。
- AIC02 集成测试使用隔离 SQLite 与临时 `.exe` 占位目标，运行现有工作流服务至真实 `awaiting_approval` 检查点；没有启动该占位程序。

## 执行环境与未验证事项

- Python 3.12.14、pytest 8.4.2、Linux x86_64。
- 环境没有图形显示服务，也没有 `xvfb-run`。尝试的 Tk GUI smoke test 因 `TclError: no display name and no $DISPLAY environment variable` 无法启动。
- 没有连接真实模型；本地 HTTP fixture 仅验证已有客户端和协议流程，不代表模型质量验证。
- Windows 11 GUI、实际 Windows 应用启动、目标硬件、断网实机、安装包与性能仍未验证。临时 `.exe` 文件不能证明 Windows 启动行为。

## 操作演示

1. 在既有工作流中心创建并启用示例只读检查工作流，使用隔离测试目录和测试应用目标。
2. 打开 AI Core，先选择工作流，输入目标并预览完整发送内容。
3. 请求只读检查加 `workflow.selected.handoff` 的计划；核对步骤、工作流版本和可能的应用启动边界。
4. 单次批准计划后，确认 AI Core 只显示 `awaiting_handoff`，尚未创建 workflow run。
5. 进入原工作流中心，复核完整工作流定义并再次确认。
6. 回到 AI Core 查看真实 run ID 和运行状态；如果抵达原审批检查点，仍在原工作流审批界面完成处理。

本批到此停止，等待总控复验；不启动 AIC03。
