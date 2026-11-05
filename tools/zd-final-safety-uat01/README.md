# ZD-FINAL-SAFETY-UAT01｜原生文件安全验收工具

## 范围

此独立工具只包含《掌灯》产品源码 `f74aa2d29d97f8334e9f199aed30787d4922ccf6` 中的七项既有 Windows 原生文件安全测试，以及这些测试需要的产品模块。它不是《掌灯》候审程序，不包含 `SuperBrain.exe`，不启动外部应用，不扫描用户文件，也不连接网络。

运行时只在新的 `%TEMP%\Zhangdeng-Safety-UAT-<随机编号>` 目录中创建合成文件、一次性 SQLite 和日志。`TEMP`、`TMP`、`LOCALAPPDATA`、`APPDATA`、`USERPROFILE`、`HOME` 等变量只在诊断进程中临时指向该目录的子目录，退出前恢复；不读取 `%LOCALAPPDATA%\SuperBrain` 旧数据。目录和日志留存供核验，不自动删除。

## 运行前门禁

工具要求 Windows 11 或更高版本、64 位进程、当前账户名 `Zhangdeng-UAT`、非提升令牌、非 AppContainer、没有管理员组 SID（包括 UAC 筛选后的 deny-only SID）、Medium Integrity，以及当前用户拥有的本地 NTFS 临时目录且 `TEMP` 与 `TMP` 一致。任一条件不满足时，在创建测试目录前输出 `BLOCKED` 并停止。不会修改账户、UAC、ACL、执行策略、Defender、SmartScreen、系统路径、长短路径策略或端口。

## 运行方法

1. 只从交付页面下载带有正式 Actions Artifact 身份的 ZIP；先按交付报告核对 ZIP SHA-256 和独立 EXE SHA-256。
2. 解压到新目录，不移动或覆盖现有《掌灯》程序。
3. 在 `Zhangdeng-UAT` 会话中普通双击 `ZD-Final-Safety-UAT01.exe`，或在该目录打开普通命令提示符执行：

   ```text
   ZD-Final-Safety-UAT01.exe
   ```

4. 不要以管理员身份运行，也不要绕过 SmartScreen 或其他组织安全提示。如安全软件阻止启动，停止并报告原始提示。
5. 等待显示七项结果。正常结束码为 `0` 且七项全部 `PASS`；环境预检不满足是 `BLOCKED`（退出码 `3`）；测试失败是 `FAIL`（退出码 `1`）。任何跳过、未收集或证据写入失败都不能算 PASS。
6. 记录完整结果目录、`RESULT.json`、`Logs/pytest-output.txt` 与 `Logs/ntstatus.jsonl`。日志只记录原生 API 的信息类、NTSTATUS、IO_STATUS_BLOCK 状态/信息和 Win32 转换码，不记录用户文件路径或文件内容。

7 项测试：

1. 重命名规则、扩展名和预览结果一致。
2. 重复确认请求只写入一次。
3. 并发重复请求只成功认领一次。
4. 部分失败及权限撤销后停止后续项目。
5. 恢复必须检查状态并重新确认。
6. 当前文件操作完成前撤权会等待。
7. 跨服务撤权超时不能谎报成功。

额外的 8.3 短路径别名测试不包含在此工具内；不得为它更改 Windows 短文件名策略。请勿手动向测试目录放入任何个人文件。

## 证据等级

- GitHub Actions 的构建自检只确认包内清单与源码身份；它**不运行这七项测试**。
- 本机工具只有在全部预检通过并且七项逐项 `PASS` 时，才给出本机标准账户测试 PASS。
- 在其他账户、管理员/筛选管理员、低完整性、AppContainer、非 NTFS、测试被跳过或诊断日志无法写入时，结论为 `BLOCKED` 或 `NOT-TESTED`，不能替代 `Zhangdeng-UAT` 结果。
- 当前 PR #35 保持 Draft；本工具没有合并、发布或修改产品文件。

## 本地开发检查

依赖 `requirements-build.txt` 仅用于 Windows 构建 Runner。构建脚本要求产品另行检出至 `$env:PRODUCT_CHECKOUT`，并且两个 checkout 均干净；产品源码 SHA 固定。构建产物只包含本诊断工具、七项合成测试源码和所需产品模块。
