# V03 最短查看指南

1. 想看这轮真正做了什么：打开`VERIFICATION_REPORT_V03.md`。
2. 想核对真实临时文件的三个安全边界例子：打开`evidence/posix_sandbox_fs_v03.json`，或在Linux/POSIX上运行`python tools/run_sandbox_demo.py`。该演示只创建/清理自己的系统临时目录，不接受外部路径。
3. 想查看跨语言一致性：读`common/contract_cases.json`（14例）、`evidence/cross_language_parity_v03.log`、以及两份`...snapshots.json`。
4. 想继续Windows 11上机：先读`WINDOWS_UAT.md`，只跑PowerShell预检，不启动任何真实文件任务。
5. **禁止将实验性硬链接-删除逻辑用到用户数据。** Windows原生NTFS、WinUI、Qt GUI、Tauri Rust和C#运行合同仍未验收。

本包继承V02的全部样机源码与历史记录，新增12个POSIX真实文件测试、1个新共同合同场景C14，以及这份V03报告。
