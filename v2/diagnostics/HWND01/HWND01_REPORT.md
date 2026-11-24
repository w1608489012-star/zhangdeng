# HWND01 窗口归属诊断归档

本目录只归档已经完成的独立诊断，不新增实验，不修改产品代码，也不把 PRODUCT-REALUSE05 改成通过。

## 状态

- 普通桌面窗口身份识别：PASS（仅本次独立诊断条件）
- 原故障根因：UNRESOLVED
- 真实窗口切换验收：BLOCKED
- PRODUCT-REALUSE05：PARTIAL
- 施工优先级：暂缓，非主线阻塞

## 身份

- 仓库：`w1608489012-star/zhangdeng`
- 诊断分支：`v2-diagnostics-hwnd01`
- 基线：PRODUCT-REALUSE05 提交 `9aa5a26b1ecf994c64a8a49e9bd43aef15ea114e`，树 `c60ce216163b675a9031c42c6da8aa2e3e5b92df`
- 运行机器上的项目是另一份干净旧 V1 `main` / v0.6.0，提交 `1b2fe97f697d04ca09b9af5c2d5e71e4d1da236a`。那里没有 v2 源码，本次没有修改它。
- 测量 JSON 中的版本标记因此是 `UNVERIFIED_HEAD:1b2fe97f697d04ca09b9af5c2d5e71e4d1da236a`。它不是授权 v2 基线。

## 归档文件

| 文件 | 作用 |
|---|---|
| `realuse05_hwnd_diag_v2.py` | 修正后的独立诊断脚本 |
| `measurement.redacted.json` | 脱敏后的原始测量 |
| `HWND01_REPORT.md` | 本报告 |
| `ENVIRONMENT_DIFF.md` | 本次环境与原故障环境的差异 |
| `FOLLOWUP.md` | 后续建议与复现步骤，只作文档，未执行 |

## 脱敏

原始测量附件 SHA256：`0029dd1099c53d712b2fe35c39d273b9999943c052ec4df98f74a4a3d0c91073`。

归档文件 `measurement.redacted.json` SHA256：`0029dd1099c53d712b2fe35c39d273b9999943c052ec4df98f74a4a3d0c91073`。

两个哈希相同，因为逐字段检查后没有发现需要替换的私人值，所以没有改任何一字节。未另存未检查的原件。

已检查且未出现的内容：用户名、主机名、用户目录、解释器绝对路径、个人环境中的私人值、精确私有路径。

保留的测量值：父 PID `25248`、父 TID `17888`、子 PID `23824`、子 TID `24364`、HWND `3278982`、类名 `ZDHwndDiag_fa1f3313cac34075`、session `4`。这些值用来维持父子归属，不改变结论。

另保留且不属于私人路径的环境事实：`session_name_env=Console`，`qt_qpa_platform=null`。`Console` 是会话类型，不是用户目录。

脚本 `realuse05_hwnd_diag_v2.py` SHA256：`5cc3ba33fc61236ab0ede87999f1e493bf50ba9e89466d831125eaac3fba36eb`。源码中没有用户名、主机名或私人绝对路径。本报告和另外两份说明也不写解释器或工作副本的私人绝对路径；需要提到时只写 `<USER_PROFILE>`。

## 事实

初版独立脚本把 `GetProcessWindowStation`、`GetThreadDesktop`、`GetUserObjectInformationW` 绑到 kernel32。这三个导出属于 user32。Windows Python 3.12.4 上因此在绑定阶段退出码 1，没有 JSON，也没有创建 helper。这是诊断工具自身的错误，不是掌灯产品缺陷。

v2 改为从 user32 解析这三个导出，并在绑定失败时写 `INIT_FAILED` 且不创建 helper。修正后的一次 Windows 实跑结果是：

- 退出码 0
- `windows_execution=RUN`，`measured=true`
- Python 3.12.4，64 位
- 父、子都在 session 4、窗口站 `WinSta0`、桌面 `Default`
- `creationflags=0`，未设置 Qt 离屏平台，窗口隐藏且使用 `WS_EX_NOACTIVATE`
- 子进程自身所有者和父进程读到的所有者都是子 PID `23824`
- `FindWindowW` 与创建 HWND `3278982` 一致
- 过滤前 `EnumWindows` 的该类匹配数为 1，且属于子进程
- 已发送 QUIT，子进程退出码 0，没有强杀

这只说明上述独立条件通过。窗口故意不可见。产品枚举还会丢掉不可见窗口，真实前台切换没有执行。不能称为产品通过。

原产品日志仍是 4 PASS、3 SKIP。3 个 SKIP 停在归属门之前，真实切换没有执行。原 helper 会显示窗口，测试使用 `CREATE_NO_WINDOW`，EE01 子环境强制 Qt offscreen。这些都与本次独立诊断不同。原故障根因仍是 UNRESOLVED。

原产品测试里的 `FindWindowW`、`GetWindowThreadProcessId`、`IsWindow`、`CreateWindowExW` 本来就绑在 user32，并设置了参数和返回类型。不能把独立脚本 v1 的 DLL 绑错写成产品 bug。

## 未改变的范围

相对基线只新增 `v2/diagnostics/HWND01/`。V1、Codex、`main`、批准节点、业务代码、既有测试和五个 `static_only` 锁定范围都没有修改。1235 个既有批准节点加 REALUSE05 的 7 个节点保持原数。不合并，不发布。
