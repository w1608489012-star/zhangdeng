# V06 快速开始（独立实验版）

最重要的两个入口：

- `VERIFICATION_REPORT_V06.md`：本轮新增能力、真实测试结果与限制。
- `tools/run_local_validation_v06.sh`：Linux/Node 可复现的自动化检查，不联网，不接触 V1。

在解压根目录执行：

```bash
cd zhangdeng_v2_archlab
bash tools/run_local_validation_v06.sh
```

该命令写入的仅是实验目录内的 `evidence/` 日志；旧 V05 证据文件保留为历史基线，不代表本轮测试。

需要 Windows 原生窗口对照时，先读 `WINDOWS_V05_RUNBOOK.md` 和 `WINDOWS_UAT.md`。当前包没有 Windows 真机验收结果，不附 EXE，也没有正式 V2 安装程序。
