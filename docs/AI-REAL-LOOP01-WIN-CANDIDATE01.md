# AI-REAL-LOOP01-WIN-CANDIDATE01｜Windows 模型清单候审包

状态：候审构建，不是安装包；未签名、未合并、未正式发布。此前生成的候审包已作废，不得运行。基准 PR #12 的实际 head 在施工开始时为 973d7cb81824ddf6decf16f788ca303ce3a17b59。本补正只更改候审入口、构建包装、隔离启动器和专项测试；正式版入口与默认数据路径不变。

## 双重隔离门

**PASS（候审专属入口）**：Windows 候审 EXE 使用 candidate/guarded_entry.py 构建，不使用正式版 run_super_brain.py 入口。入口先校验启动标记、实际 EXE 所在包目录、进程级 LOCALAPPDATA/APPDATA/TEMP/TMP、原本地数据目录重叠以及候审目录的符号链接/目录联接，再导入 super_brain.app。检查失败返回退出码 78；生产 UI、配置读取和数据库连接均未导入或初始化。

**PASS（直接启动拒绝）**：Windows CI 清除启动标记后直接启动包内 SuperBrain.exe，要求退出码 78，并确认默认 SuperBrain 目录和包内候审数据目录均未创建。入口在应用模块导入之前拒绝该启动。

**PASS（有效启动器）**：Run-Candidate.ps1 创建 package-local candidate-data 子目录，使用进程级环境变量设置候审目录和启动标记，然后启动同一候审 EXE。候审 EXE 会再次独立校验包路径、环境变量和原 SuperBrain 数据目录不重叠；目录联接/符号链接任一处存在即拒绝。启动器完成创建进程后恢复自身进程环境，TEMP 与 TMP 分别恢复各自保存值。

## 数据路径与单实例

Windows 正式入口在 src/super_brain/app.py:3675-3694 获取 default_data_dir()；Windows 默认目录由 src/super_brain/config.py:65-75 从进程 LOCALAPPDATA 派生。配置、主 SQLite 数据库、界面偏好、个人知识库、个人技能模板、主动协作偏好及 AI 协作偏好均由同一 data_dir 派生。

候审包保留固定单实例互斥量 Local\SuperBrain.V01.SingleInstance，不更改锁名、不绕过锁。目标机验收须先正常关闭原实例；遇到实例冲突就停止，不结束旧进程。

## Windows 验证

最终专项 Windows CI 应包括：

1. 现有模型清单/AI Core 回归和新候审入口隔离单测。
2. 无启动标记直接启动候审 EXE：退出码 78；默认个人数据目录与候审数据目录均不创建。
3. 通过候审启动器启动：候审进程保持活动，并只在 package-local candidate-data 下写入 config.ini 与 super-brain.sqlite3。
4. 打包 onedir、逐文件 SHA-256、ZIP/EXE SHA-256 和完整构建身份记录。

真实 LM Studio 请求不在 Runner 执行；模拟 HTTP fixtures 不代表目标机模型清单测试。

## PASS / UNKNOWN 门禁

- 候审 EXE 直接启动拒绝与早期隔离验证：由本次 Windows CI 记录。
- 正常候审启动的隔离目录写入：由本次 Windows CI 记录。
- 目标电脑真实 127.0.0.1:1234/v1/models 与按钮终态：**UNKNOWN，需后续获批的单次 UAT**。
- 用户安装版与候审源码是否一致：**UNKNOWN**。
- prompt、AI 计划、批准、工具执行和个人文件读取：本轮未测试。

## 回退

关闭候审程序后，原掌灯不受影响。候审生成的数据仅在解压包内 candidate-data。删除整个解压目录即可移除候审程序和数据；无需卸载服务或还原 Windows 设置。此包不得直接运行到目标机，须先完成本次总控审查和单独授权。
