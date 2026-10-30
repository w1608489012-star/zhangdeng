# AI-REAL-LOOP01-WIN-CANDIDATE01｜Windows 模型清单候审包

状态：候审构建，不是安装包；未签名、未合并、未正式发布。基准 PR #12 的实际 head 在施工开始时为 973d7cb81824ddf6decf16f788ca303ce3a17b59。本次仅增加 Windows 构建/打包与隔离启动材料，不修改 AI Core、G5、授权或生产数据路径。

## 数据隔离审计

**PASS（源码路径）**：Windows 启动入口在 src/super_brain/app.py:3675-3694 获取 default_data_dir() 后，将它传给配置、主 SQLite 数据库和应用实例。Windows 默认目录由 src/super_brain/config.py:65-75 从进程 LOCALAPPDATA 派生。候审启动器只对子进程覆盖 LOCALAPPDATA、APPDATA、TEMP、TMP；启动后恢复启动器自身环境，不写用户/系统环境变量、注册表或设置。

**PASS（已审查的辅助数据路径）**：

- 主库：super-brain.sqlite3；授权锁及 worker 锁放在该库附近。
- 配置：config.ini；界面偏好：ui-preferences.json。
- 个人知识：personal-knowledge.sqlite3；个人技能模板：personal-skill-templates.json。
- 主动协作偏好：proactive-coordination.json；AI 协作偏好：ai-collaboration-preferences.json。
- 这些路径均从应用传入的同一 data_dir 派生；模型清单按钮不读取私人资料内容，也不发送 prompt。

**PASS（单实例）**：src/super_brain/app.py 使用固定 Windows 命名互斥量 Local\SuperBrain.V01.SingleInstance。候审包不更改锁名、不绕过锁。目标机测试必须先正常关闭原实例；若已有实例，程序沿用原冲突提示。

**PASS（启动器门禁）**：候审数据目录位于解压包中的 candidate-data，并检查它与原 %LOCALAPPDATA%\SuperBrain 不重叠；路径出现目录联接/符号链接时拒绝启动。自动化 smoke 启动必须在隔离子目录创建配置和数据库，同时确认 Runner 默认 SuperBrain 目录仍不存在；检查后只清理本次 Runner 临时包中的隔离数据。

## Windows 构建与自动化证据

使用既有 build_windows_ci.ps1、Windows Server 2022 Runner、Python 3.13.17、PyInstaller 6.22.3。工作流仅限 PR 分支 ai-real-loop01 的 push 或手动运行；依赖只安装在临时 GitHub Runner，ZIP 保留 7 天。包内包含源提交 SHA、Runner、Python、PyInstaller、UTC 构建时间、用途标记，以及逐文件 SHA-256；工作流摘要另列 ZIP 和 EXE 哈希。

CI 检查范围：

1. 现有 test_sb008a_local_ai.py 和 test_sb010a_aic01.py 模型清单/AI Core 状态回归。
2. AI Core Tk 入口可导入。
3. 候审 onedir 程序进入 Tk 主循环，并只在包内候审数据目录创建配置和数据库。
4. 真实 LM Studio 请求不在 Runner 执行，不把固定 HTTP fixture 当作真机成功。

## PASS / UNKNOWN 门禁

- 数据路径隔离设计及源码派生关系：**PASS**。
- 不访问已有安装版、不修改用户/系统环境：**PASS（启动器实现）**。
- Windows Runner 构建、打包启动和隔离写入：**待对应 GitHub Actions run 证明；失败则不上传 ZIP**。
- 目标电脑真实 127.0.0.1:1234/v1/models、实际模型清单终态：**UNKNOWN，必须由后续获批的单次 UAT 验证**。
- 用户安装版与候审源码是否相同：**UNKNOWN；不参与候审包身份判断**。
- prompt、AI 计划、批准、工具执行、个人文件读取：**未测试，明确不在本轮范围**。

## 回退

关闭候审程序后，原掌灯不受影响。候审生成的数据仅在包内 candidate-data。删除整个解压目录即可移除候审程序和数据；无需卸载服务或还原 Windows 设置。关闭原应用的操作必须使用正常退出，不结束旧进程、不绕过互斥锁。
