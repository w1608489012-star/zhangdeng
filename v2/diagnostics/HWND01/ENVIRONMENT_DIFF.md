# 本次诊断环境与原故障环境

两边都不是“整台电脑永久正常”或“原根因已经知道”。下表只对比已经记录的条件。

| 项 | 原 REALUSE05 故障运行 | 本次独立诊断 |
|---|---|---|
| 证据 | `v2/tools/evidence/ee01-20261124T072409218719Z-run.log` 及对应摘要 | `measurement.redacted.json` |
| 代码 | 产品测试与 helper，基线 `9aa5a26b1ecf994c64a8a49e9bd43aef15ea114e` | 独立脚本 v2，不调用产品测试 |
| 运行所在项目 | 当时的 v2 导出目录，无 `.git` | 旧 V1 提交 `1b2fe97f697d04ca09b9af5c2d5e71e4d1da236a`，没有 v2 |
| Python | 3.12.4 | 3.12.4，64 位；父、子同一个解释器 |
| 进程创建 | `creationflags=0x08000000`（`CREATE_NO_WINDOW`） | `creationflags=0` |
| Qt | EE01 把子环境设为 `QT_QPA_PLATFORM=offscreen` | 测量值为 null，未设离屏 |
| 窗口 | helper 调用显示命令，扩展样式 0 | 隐藏，`WS_EX_NOACTIVATE`，`IsWindowVisible=false` |
| 目标进程 | 同时有 python 与 pythonw 两个 helper | 只有同一个解释器的一个 helper |
| HWND 传递 | 冒号文本；父进程再包成 `HWND` 实例 | JSON 整数，调用时传 Python int |
| 桌面记录 | 没有 session、窗口站、桌面名 | session 4，`WinSta0`，`Default`，会话类型 `Console` |
| 归属结果 | 子进程内 `FindWindow` 与创建值一致；父进程看到的所有者 PID 不是子 PID；查找结果被记成 0 | 父、子所有者都是子 PID；`FindWindowW` 与 `EnumWindows` 命中同一 HWND |
| 产品切换 | 3 项在归属门跳过，切换未执行 | 没有调用产品切换 |

原日志里的 0 同时代表“`FindWindowW` 返回空”和“找到但 PID 不符”，当时没有把二者分开，也没有桌面名。本次成功使用的是另一组启动条件，不能反过来把那次失败解释掉。

已排除的只限于本次条件：同一 64 位解释器、`creationflags=0`、继承且未设 Qt 离屏、隐藏不激活窗口、Python int 传递时，父进程可以把窗口归到子 PID。

尚未排除：`CREATE_NO_WINDOW`、EE01 离屏环境、python/pythonw 分进程、`HWND` 实例包装，以及原运行当时是否同一桌面。这些仍是差异，不是已经证实的根因。原产品 API 的 user32 绑定也不是这次要修的缺陷。
