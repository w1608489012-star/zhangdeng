# 掌灯 Windows 模型清单候审包

这是 AI-REAL-LOOP01-WIN-CANDIDATE01-FIX02 的独立测试候选包。它是未签名测试版，未合并、未正式发布，不会升级或替换已安装的掌灯。此前生成的候审包已作废，不要运行；只使用本次 Artifact。

## 运行门槛

只有工程总控审核并且用户明确授权目标机测试后，才在目标电脑运行本包。请先将 ZIP 完整解压到单独的普通本地文件夹；不要解压到原有 SuperBrain 数据目录、OneDrive 同步目录或目录联接中。

不能直接双击 SuperBrain\SuperBrain.exe。候审 EXE 内置启动隔离门；缺少候审启动器设置的进程环境、数据目录不是包内目录、目录与原 SuperBrain 数据重叠，或路径存在目录联接/符号链接时，程序会在导入掌灯应用和打开配置/数据库之前拒绝启动。

正常关闭原有掌灯实例后，在本目录用 PowerShell 启动：

powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Run-Candidate.ps1

启动器脚本以 UTF-8 BOM 编码，兼容 Windows PowerShell 5.1。它只对子进程设置 LOCALAPPDATA、APPDATA、TEMP、TMP 和候审标记；退出后恢复启动器进程环境，不写用户/系统环境变量、注册表或系统设置。数据保存在本目录的 candidate-data 子目录。程序仍使用原有单实例互斥量，不会绕过仍运行的实例。

## 唯一目标机测试

1. 保持 LM Studio 本机服务正常。
2. 打开本包后进入“AI 任务计划（实验）”。
3. 点击一次“读取本机模型清单”。
4. 记录是否显示模型，或是否持续显示明确的失败终态；随后退出。

本轮不要发送 prompt、生成计划、批准工具或操作个人文件。模型清单测试的人工结果只代表该台电脑当时的服务状态。

候审包自身没有模型、用户数据库或个人文件。Windows CI 中的模拟 HTTP 测试不会被当作 LM Studio 真机结果。

Windows CI 会对最终 ZIP 内的启动器字节检查 UTF-8 BOM，并用 Windows PowerShell 5.1 解析、运行一次隔离 SmokeTest；这不代表目标机 UAT 或真实 LM Studio 请求已通过。
