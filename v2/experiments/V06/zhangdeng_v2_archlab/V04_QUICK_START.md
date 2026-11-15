# V04 最短阅读指南

本轮只推进一件事：把V03的内存审计升级为可以在**真实子进程异常退出后**被新进程读取的SQLite审计实验。它**不是正式文件引擎**，且只操作Linux/POSIX自动创建的临时合成文件。

- 首先看 `VERIFICATION_REPORT_V04.md`：结论、证据和未验证内容。
- 直接看三场景输出：`evidence/posix_durable_journal_v04.json`。
- 核查原始测试结果：`evidence/python_unittest_v04.log`（47项）与 `evidence/cross_language_parity_v04.log`（14项）。
- 查看实现：`tools/durable_journal_spike.py`；安全边界在代码模块顶部。
- Linux复跑：`bash tools/run_local_validation_v04.sh`。
- Windows：先看 `WINDOWS_UAT.md`，运行现有只读环境检查。不得把这个POSIX执行器拷贝到Windows生产使用。

**目前没有可比较的三套原生桌面程序实测。需要Windows 11环境才能做最终架构裁决。**
