# 后续建议与复现步骤

本文只记录尚未执行的步骤。本轮不运行、不改产品测试、不把原 SKIP 改成 PASS。

## 停止点

HWND01 到此归档结束。普通桌面窗口身份识别只在本次独立诊断条件下为 PASS。原故障根因保持 UNRESOLVED，真实窗口切换验收保持 BLOCKED，PRODUCT-REALUSE05 保持 PARTIAL。施工优先级暂缓，不是主线阻塞。

保留本目录的脚本、脱敏测量 JSON 和三份说明。不要覆盖 `measurement.redacted.json`。不要把该 JSON 写进旧 V1 工作副本。

## 若以后另批对照

必须使用授权副本，而不是这次的旧 V1 工作副本。副本的提交必须是 `9aa5a26b1ecf994c64a8a49e9bd43aef15ea114e`，树必须是 `c60ce216163b675a9031c42c6da8aa2e3e5b92df`。对不上就停止，不要猜版本。

在同一个交互式桌面里，逐项而不是同时改变条件：

1. `creationflags` 取 0，或取原测试的 `0x08000000`。
2. `QT_QPA_PLATFORM` 不设置，或设为 `offscreen`。

每一格只记录 session、窗口站、桌面、原始 `FindWindowW` 返回值、所有者 PID 和类名。HWND 先按 Python int 传递。不显示、不激活、不切换前台，不放宽登记路径或 PID 校验。某一格出现所有者 PID 与子 PID 不符就停止，不要把原产品测试里的 SKIP 改成 PASS。

只有这些格子都不能复现原归属失败时，才另批决定要不要单测 `HWND` 实例包装。那一步现在也不执行。
