# SB-010D-AIC04 候审提交

施工批次：SB-010D-AIC04｜长期协作与个人化（显式授权版）
基线：SB-010C-AIC03，SQLite schema v12
总控结论：待总控独立复验；Cloud 不声明 PASS。

## 基线与工程隔离

- 输入包：`ZhangDeng_AIC04_Cloud_Package.zip`，SHA-256 `df02608ed329c6b210d2074a0079882e4628a41ec88e2921e1b988df3cbd6093`。
- 包内父版 ZIP SHA-256 `30384f0c659494c5b945c72c6e73420ff7f160c6d5fdc33ac1fa17400040eb90`，与 AIC04 交接清单及 AIC03 PASS 基线一致。
- AIC03 父版全量基线为 693 passed，记录见 `test-results/SB-010C-AIC03-parent-baseline.txt`。
- AIC04 在独立目录 `super-brain-aic04` 施工，未覆盖 AIC03。基线文件差异为：修改 `README.md`、`src/super_brain/ai_core.py`、`src/super_brain/ai_core_gui.py`、`src/super_brain/app.py`；新增 `src/super_brain/ai_personalization.py`、AIC04 专项测试和 AIC04 文档 / 测试记录。`requirements.txt`、`pyproject.toml`、数据库 schema / 迁移模块未修改。

| 相对 AIC03 基线的文件 | 变更 | 用途 |
|---|---|---|
| `src/super_brain/ai_personalization.py` | 新增 | G3/G4 个人资料白名单与有效性指纹；偏好 / 反馈严格 JSON 存储 |
| `src/super_brain/ai_core.py` | 修改 | 预览、发送、审批、执行边界绑定个人资料和偏好状态 |
| `src/super_brain/ai_core_gui.py` | 修改 | 手动选择、完整预览、清除、偏好管理和显式反馈 |
| `src/super_brain/app.py` | 修改 | AI Core 打开时按需注入已有 G3/G4 服务 |
| `tests/test_sb010d_aic04_personalization.py` | 新增 | AIC04 隐私、失效复核、数据文件和 Tk 条件测试 |
| `README.md` | 修改 | 增加 AIC04 使用和边界说明 |
| `docs/SB-010D-AIC04.md` | 新增 | 数据流、白名单、审批边界与手工演示说明 |
| `SUBMISSION-SB-010D-AIC04.md`、`TEST-RESULTS-SB-010D-AIC04.md` | 新增 | 候审材料及结果 |
| `test-results/SB-010D-AIC04-*.txt` | 新增 | 全量、定向、专项、编译与导入观测记录 |

## 实现摘要

- 每次请求默认不带个人资料；用户可以逐次选择最多一条 G3 闪记和两张通过 G4 当前状态校验的技能卡。完整发送预览由原 AI Core GUI 展示；本批未改原 `SYSTEM_INSTRUCTION_V2`、ac_plan 协议、工具白名单、步骤限制和批准链。
- 闪记正文限 2 KiB UTF-8，超限直接拒绝。技能卡发给模型的字段只有名称、类型、说明及固定有效状态；路径、程序名、ID、卡片绑定、权限或工作流定义不进入提示词。
- 资料被写成严格校验的 JSON 引用数据并有固定不可信边界。仅在内存保留有效性哈希；在预览、发送、模型响应、审批和只读步骤边界重新核验笔记 / 技能卡 / 目标权限与会话。过期数据使旧预览或审批失效。
- 用户可以修改简洁度与只读优先说明偏好，主动留下“有用 / 不适合”有限反馈；偏好和反馈保存在独立有界 JSON。没有自由文本理由，没有自动反馈，反馈不改变权限、提醒、审批或训练模型。
- 主业务 SQLite 仍为 v12，G3 私人库仍为 v3；无新增运行依赖、网络端点、后台服务或线程。

详细数据流、限制和演示见 `docs/SB-010D-AIC04.md`。

## 测试与交付

- AIC03 父版完整基线：693 passed。
- AIC04 新增专项：27 passed、1 skipped（真实 Tk GUI 用例因环境缺少显示服务器跳过）。
- AIC01 / AIC02 / G3 / G4 + AIC04 核心回归：129 passed、1 skipped。
- 当前完整测试集：720 passed、1 skipped。
- 源码 ZIP 解包后再次全量测试：720 passed、1 skipped；解包编译与 CRC 检查通过。
- `compileall`：通过。
- 新模块导入参考：28.023 ms；线程增量 0，未导入 `sqlite3`，未初始化数据库。该单次测量不能代表 Windows 目标机性能。
- 全量原始日志见 `test-results/SB-010D-AIC04-full-suite.txt`、`test-results/SB-010D-AIC04-unpacked-full-suite.txt`；专项、关键回归和编译记录分别见同目录 `*-focused.txt`、`*-core-regression.txt`、`*-compile.txt`。

完整源码包与 SHA-256 以本提交 ZIP 及其旁置校验文件为准。解包测试与 CRC 核验结果见 `TEST-RESULTS-SB-010D-AIC04.md`。

## 已知限制

- 当前 Linux 环境没有 `DISPLAY` 或 Xvfb，真实 Tk 选择 / 预览 / 清理 / 偏好交互未运行；对应自动化 UI 用例有真实显示环境时才执行。
- 未在 Windows 11、HP 光影精灵 6 Pro 或真实本机模型服务上验证；未完成断网实机、目标机器性能、安装包或 Windows 构建验收。
- 用户选中的提示注入内容明确按不可信引用数据传递；自然语言提示边界不是密码学隔离。模型建议仍须既有严格协议校验和用户逐次审批。
- Python 无法保证物理擦除不可变字符串或另一个本机模型服务进程已接收的数据；发送后取消时依照原 G5 规则报告未知，不自动重试。
- 未实施 AIC03 可选 P2 加分项，未启动 AIC05。

本批施工到此停止，交总控独立复验。
