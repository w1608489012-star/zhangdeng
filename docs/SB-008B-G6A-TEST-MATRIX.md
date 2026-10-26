# SB-008B-G6A / G6B 人工验收矩阵

状态按本机 Linux 开发环境与未来 Windows 实机两列记录。G6A 的脚本/静态检查不填作 Windows PASS；G6B 的 Windows 项在本次一律 `NOT RUN`。

| 优先级 / 路径 | 准备条件 | 操作 | 预期 | G6A 当前实际 / 证据 | Windows / G6B 状态 |
|---|---|---|---|---|---|
| P0｜父版与源码 | G5 源码包和任务书 SHA 可用 | 对照父版 sidecar 并解压到独立目录 | 父 ZIP 精确匹配，无父版覆盖 | 父 SHA `d8ad7118…e222b564` 已核；见 `test-results/SB-008B-G6A-parent-integrity.txt` | NOT RUN（Windows） |
| P0｜标准用户运行 | Windows 11 标准用户、Python 3.10+、Tk | 执行 `windows_preflight.py`；再运行隔离烟测 | Tk 中文界面启动、退出释放；没有正式数据路径访问 | G6A 专项自动化 17 项通过；实际 preflight 显示 `BLOCKED_PLATFORM`。见环境日志 | NOT RUN |
| P0｜单实例与数据 | 新建 TEMP 沙箱、合成 v12/v3/v1 文件 | 打开一次，再重复运行，正常关闭 | 重复实例被拒绝；正式 `%LOCALAPPDATA%` 不变；兼容三种数据格式 | 路径沙箱、合成 schema 由 Linux 测试替身覆盖；真实 Windows 锁未验证 | NOT RUN |
| P0｜测试目录权限/链接 | 仅在 TEMP 新建普通目录和合成文件 | 验证授权、递归收窄→重扩、 junction/reparse point 拒绝 | 无越界读写；更名仅发生于单独授权测试文件且有预览/确认 | G5 自动化回归在合成目录通过；NTFS/junction 未执行 | NOT RUN |
| P0｜执行链与撤权 | 无风险样例程序、临时工作空间/工作流 | 先授权确认运行，再撤权/停用/改版并提交旧预览 | 旧预览失效；逐项审计正确；关闭 GUI 不继续未批准步骤 | G5 541 项逻辑回归通过；Windows 启动行为未验证 | NOT RUN |
| P1｜Win32 窗口与权限边界 | 两个无敏感内容的样例窗口 | 枚举 HWND/PID、身份复核、用户确认后切换 | Windows 前台限制得到尊重；不读取输入控件、不强制重排 | Linux 替身 / 旧回归；真实 HWND 未测 | NOT RUN |
| P1｜中文与缩放 | Win11 125% 缩放、简体中文 | 检查主窗、导航、Ctrl+K、开关、退出 | 文本清楚、无阻塞、没有关闭后后台窗口 | 无显示器，Tk GUI 未运行 | NOT RUN |
| P1｜断网、无模型 | 用户手动关闭外部模型服务并断开互联网 | 启动基础设备/档案/文件/简报/闪记/工作流功能，查看本地 AI 初始状态 | 原有能力可用；AI OFF，不自动 GET/POST/下载 | 代码边界与 541 项回归通过；没有真实断网环境 | NOT RUN |
| P1｜真实本地 AI | 另行授权后才执行；明确可信离线服务/模型 | 用户选择模型并确认后推理，再取消/退出检查资源 | 记录真实耗时/CPU/RAM/GPU/温度；外部卸载能力不夸大 | G6A 不授权、不准备、不执行 | NOT RUN / 未另行授权 |
| P1｜资源与生命周期 | 电源状态稳定；区分源码/onedir；至少三轮 | 冷/热启动，空闲 5–10 分钟，记录 CPU/内存/线程/响应；重复 3 次 | 使用真实原始数值和采样方法；供电仍异常则 BLOCKED | Linux G5 只测导入/线程，不能作为硬件性能数据 | NOT RUN |
| P1｜Windows 构建 | Windows 11 标准用户；明确同意构建期 PyInstaller 依赖可能联网 | 按 `build_windows.ps1` 构建 onedir，在隔离数据下启动 | 构建和 smoke 均真实通过；签名、杀软提示如实记录 | 静态复核构建脚本；当前没有 PowerShell 或 Windows | NOT RUN；未构建/未测试 |
| P1｜源代码签名 / 杀软 | 已知 G5 SHA，Windows Defender 正常开启 | 查看系统发布者/告警界面 | 记录是否签名/提示；不关闭杀软或系统策略 | 当前容器无 Windows Defender，签名未提供 | NOT RUN；候审源码未签名 |

## G6A 运行命令与证据要求

当前平台可运行的无写入自测：

```bash
PYTHONPATH=src python tools/windows_preflight.py --self-test
PYTHONPATH=src pytest -q tests/test_sb008b_g6a_prep.py
```

全量回归、G3 独立权限反例、编译结果及父版哈希日志在 `test-results/`。Windows 手工执行后，每一行均须填写日期、系统/用户权限、源码或 onedir 模式、实际输出、证据文件名和 `PASS/FAIL/BLOCKED/NOT RUN`。不要把含用户路径、私记正文、账号或完整应用路径的截图/日志放入分享包。

实际证据请用 [`SB-008B-G6A-EVIDENCE-TEMPLATE.md`](SB-008B-G6A-EVIDENCE-TEMPLATE.md) 复制填写。目标机供电适配器状态如未恢复，性能和模型适配行保持 `BLOCKED`。

测试日志只按 [`SB-008B-G6A-LOG-COLLECTION.md`](SB-008B-G6A-LOG-COLLECTION.md) 收集脱敏状态、退出码与聚合数值；不分享原始终端转录、私人正文或路径清单。
