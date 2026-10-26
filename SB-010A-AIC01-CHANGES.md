# SB-010A-AIC01 差异清单

## 源码

- `src/super_brain/ai_core.py`（新增）：`ac_plan.v1` 严格解码、白名单只读工具、G5 共享会话修订复核、单次计划审批、资源状态复核、步骤结果脱敏和未知/失败停止策略。
- `src/super_brain/ai_core_gui.py`（新增）：按需 AI Core 窗口；分别展示完整发送预览、原始建议、校验计划、已授权计划和实际执行结果；工作线程不访问 Tk，关闭 mailbox 丢弃迟到结果。
- `src/super_brain/app.py`：增加主界面入口、复用唯一 `LocalAIService`、跟踪 AI Core 短时工作线程并纳入安全关停检查。
- `src/super_brain/local_ai.py`：增加易失的 `session_revision`，用于手动 AI 与 AI Core 互相识别启用/停用变化。
- `src/super_brain/local_ai_gui.py`：显示并清理共享 G5 会话变化后的旧模型清单与预览。
- `tests/test_sb010a_aic01.py`（新增 35 项）：协议边界、实际 loopback HTTP 流程、读服务、授权/撤销/重复执行、取消与结果未知、资源未知、隐私与静态执行边界。

## 文档与日志

- `docs/SB-010A-AIC01.md`：协议、架构、安全边界和演示步骤。
- `TEST-RESULTS-SB-010A-AIC01.md`：环境、测试结论及未验证边界。
- `test-results/SB-010A-AIC01-full-suite.txt`：完整全量回归输出。
- `test-results/SB-010A-AIC01-G3-independent.txt`：G3 独立权限回归输出。
- `test-results/SB-010A-AIC01-compile.txt`：编译检查日志（空文件表示无编译错误）。

## 明确未改变

- 父版目录、`pyproject.toml`、`requirements.txt`、数据库 schema、硬件采样频率与现有技能执行路径均未修改。
- 无 SQLite DDL/迁移；无新增网络客户端、第三方依赖、常驻服务、后台模型或系统启动项。
