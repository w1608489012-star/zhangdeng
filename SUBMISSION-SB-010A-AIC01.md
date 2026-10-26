# SB-010A-AIC01 候审提交

## 变更

- 新增 `src/super_brain/ai_core.py`：固定 `ac_plan.v1` 解析、只读工具白名单、共享 G5 会话校验、一次性计划审批、逐步资源复核和确定性结果汇总。
- 新增 `src/super_brain/ai_core_gui.py`：按需 Tk 窗口，分开展示完整发送预览、原始模型建议、校验后计划、一次性已授权计划和实际结果；后台单次工作线程、取消与关闭结果隔离。
- 修改 `src/super_brain/app.py`：主界面增加入口，手动 AI 与 AI Core 使用同一 `LocalAIService`，App 关停跟踪并等待 AI Core 工作线程安全结束。
- 修改 `src/super_brain/local_ai.py` 与 `local_ai_gui.py`：增加易失会话修订号并同步共享状态；不改变 G5 loopback 网络边界与现有互斥/资源规则。
- 新增 `tests/test_sb010a_aic01.py`，35 项专项回归；新增 `docs/SB-010A-AIC01.md` 与测试日志。

## 数据与依赖

- SQLite 主库 schema v12 不变，私人资料库 schema v3 不变；没有新增表、字段、日志或持久化提示/回答。
- `pyproject.toml`、`requirements.txt` 未增加运行依赖；未安装或启动模型、OpenClaw、服务或系统计划任务。
- 未触及其他工程、用户文件或 Windows 系统设置。

## 未验证事项与限制

- 当前环境是 Linux；Windows 11 GUI、目标机器硬件采样、DPI、真实剪贴板（本批未涉及）、真实本机推理服务和性能均未验证。
- HTTP 测试服务只在测试过程中绑定 `127.0.0.1`，响应由测试固定提供；没有连接任何真实模型或互联网服务。
- 本批仅允许两个只读工具，不具备文件、应用、工作流或系统操作能力，也不是 AI 沙箱或通用自主智能体。
- 有关实际窗口可用性和 Tk 线程清理的开发环境 GUI smoke test 因缺少显示服务器未运行；代码的关闭 mailbox、工作线程跟踪与 headless 逻辑测试已覆盖，仍需总控决定后续是否安排图形环境复验。

## 交付状态

差异路径及逐文件说明见 `SB-010A-AIC01-CHANGES.md`。本次提交完整源码 ZIP 与独立 SHA-256 sidecar；已停止扩展，没有启动 AI-CORE-02 或其他批次。测试结论是开发环境自检结果，不替代总控独立验收。
