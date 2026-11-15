# 《掌灯》V2｜V05 Windows验证入口与NTFS临时文件探针报告

**日期：2026-11-09**  
**性质：独立技术样机补强（实验性）；尚未在Windows11真机运行；未作架构最终裁决。**

## 1. V05比V04实际增加了什么

1. `tools/windows_v05_validate.ps1`：Windows PowerShell 5.1+/PowerShell 7 预检入口。默认只记录工具清单；三个显式开关分别运行纯内存合同、**仅合成临时文件**NTFS探针、以及已有本地依赖的源码构建。没有自动安装依赖、没有GUI启动、没有网络下载、没有真实V1访问。
2. `tools/windows_ntfs_probe_v05.py`：Windows专用、不可接收路径参数的合成NTFS探针。脚本创建随机临时目录，在其中生成普通文件，对Windows重命名的“不覆盖既有目标”、目标后出现冲突、源文件身份变化、Unicode文件名、取消边界、SQLite重新打开后未知状态、符号链接拒绝进行小范围实验。运行后自动清理临时目录；不允许输入真实用户目录；**不是生产级文件操作引擎**。
3. `tests/test_windows_v05_static.py`：4项跨平台检查，验证Windows安全文件名白名单、禁止任意CLI目录、Linux误执行必须明确返回NOT_RUN。
4. `WINDOWS_V05_RUNBOOK.md`：Windows11手动检查流程与日志解释，明确区别PASS/FAIL/NOT_RUN/PASS_WITH_GAP。原`WINDOWS_UAT.md`继续用于同条件GUI人工验收。
5. `tools/run_local_validation_v05.sh`：复现Linux可执行部分的检查，并把Windows NTFS探针的本机不可运行状态作为独立证据保存。
6. **判定修复**：PowerShell 5.1输出JSON采用不带BOM的UTF-8，以免Python快照比较读JSON失败；NTFS可选符号链接检查无法运行时报告PASS_WITH_GAP而不是全部PASS；只读环境缺失与实际测试失败分别记录；C#纯合同恢复限定为空的本地NuGet源，不主动连接网络。

## 2. 当前执行环境与测试结果

- 环境：Linux x86_64、Python 3.13、Node22、TypeScript CLI、Playwright/Chromium；缺少Windows、PowerShell、.NET SDK、Rust/Cargo、PySide6。
- `bash tools/run_local_validation_v05.sh`：自动化**51/51通过**（V04为47项）；Python与TypeScript **14/14合成业务合同快照相同**；浏览器前端回归通过；TypeScript在可用环境下类型检查通过。
- POSIX SQLite持久化日志/独立子进程硬退出恢复实验按V04报告复现；此结果不等于Windows验证。
- `python tools/windows_ntfs_probe_v05.py`在当前Linux环境正确返回 **NOT_RUN**（退出码3），没有实际运行NTFS操作。
- **尚未执行**：`windows_v05_validate.ps1`真实PowerShell解析和运行、Windows NTFS探针真实文件行为、C#合同构建、WinUI 3原生GUI构建/启动、Qt Quick原生GUI运行、Tauri/Rust原生程序运行、Windows 11多DPI/性能、V1 schema v12真实副本兼容测试。

| 证据 | 路径 | 解释 |
|---|---|---|
| Python回归 | `evidence/python_unittest_v05.log` | Linux 51项；不含Windows实测 |
| 业务合同对照 | `evidence/cross_language_parity_v05.log` | 14份Python/TypeScript合成快照一致 |
| 浏览器回归 | `evidence/browser_frontend_v05.log` | HTML前端流程检查，不是原生Tauri窗口 |
| POSIX硬退出/恢复 | `evidence/posix_durable_journal_v05.json` | Linux临时文件+SQLite；不能外推Windows |
| Windows不可运行证据 | `evidence/windows_ntfs_probe_linux_notrun_v05.json` | JSON状态NOT_RUN，没有造假PASS |
| Windows实验操作说明 | `WINDOWS_V05_RUNBOOK.md` | 需在Windows11上执行，脚本自身尚待实测 |

## 3. Windows实验探针的边界

- 不支持真实文件的授权服务、跨目录移动、撤销、生产级锁/竞态消除、ACL攻击防御、junction跨越防御或跨卷操作。
- “预览后源文件变化被拒绝”这里只是验证在实验代码中比较身份并拒绝执行；**不能证明生产环境恶意并发竞争下不出现检查与使用之间的竞态**。
- SQLite重新打开时`started`转为`unknown`仅为日志语义样例；没有与Windows文件操作构成原子事务。
- 名称允许的集合并非Windows生产级路径规范化器；不应移植到V1正式文件操作入口。
- 默认运行入口只做清单；只有显式传入`-RunNTFSProbe`才会在随机Windows临时目录产生合成文件写入。
- 因符号链接权限限制而跳过的用例必须报`NOT_RUN`，整组状态为`PASS_WITH_GAP`，不是`PASS`。

## 4. Windows 11实际下一道门槛

按`WINDOWS_V05_RUNBOOK.md`：先默认只读预检；具备Python/Node/.NET时再运行纯业务合同；明确同意后运行NTFS临时文件探针；依赖已准备好时才运行本地源码构建；最后执行`WINDOWS_UAT.md`的三个独立GUI人工测试。必须得到具体日志与截图，才能分辨技术栈构建障碍、程序缺陷与真实UX差异。Windows缺环境时记录NOT_RUN，而非补写PASS。

## 5. 官方资料核验

- Windows App SDK **2.6.5**于2026-11-03正式发布；NuGet和微软GitHub发布页有相应版本。微软下载页可能存在更新延迟，不能据此断言NuGet包不存在。
- Tauri在Windows开发需要Microsoft C++ Build Tools和WebView2；离线/SDK依赖需预先准备。相关版本文档见：
  - https://github.com/microsoft/WindowsAppSDK/releases/tag/v2.6.5
  - https://www.nuget.org/packages/Microsoft.WindowsAppSDK/2.6.5
  - https://v2.tauri.app/start/prerequisites/

## 6. 交付范围与停止线

V05只改变独立`zhangdeng_v2_archlab`实验室副本。**没有修改《掌灯》V1/GitHub仓库，没有创建或合并PR，没有接触V1数据库，没有构建或发布正式产品。** 此轮Linux验证PASS；Windows/NTFS/原生GUI核心门槛仍为NOT_RUN；架构最终裁决和V2正式施工继续NO-GO。
