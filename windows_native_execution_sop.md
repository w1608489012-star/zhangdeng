# Windows 原生测试候选执行 SOP

**状态：方案和测试候选，不是执行许可。** 本文件只描述未来如何在满足准入后验证；本轮原生测试正文没有运行。

## 本轮实测环境结果

- 解释器：`D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe`，Python 3.12.4 / pytest 7.4.4 / PySide6 6.8.3 / Qt 6.8.3。
- Windows `10.0.26300`，进程非提升，但 Token 显示 `is_app_container=true`。
- 主卷为本地固定 NTFS。当前进程因 AppContainer 未通过原生门；启用开关后的记录为 `ENV-BLOCKED`，`file_operations_started=false`，未建原生测试根。
- 16个原生 node IDs 已 `--collect-only` 固定，但所有节点为 `COLLECTED_NOT_RUN`。

## 未来环境门

需要独立批准的标准 Windows 10/11 用户进程：非提升、非 AppContainer，且文件系统 API 和对象身份能力已确认。不得绕过当前隔离、提权、改 ACL/系统策略、关闭安全工具或启用开发者模式。

跨卷场景需要环境所有者预先提供第二个本地固定 NTFS 卷上的普通测试父目录；测试只创建带唯一名称和 owner marker 的子目录。不能使用网络盘、映射盘、VHD 临时挂载或同卷模拟跨卷语义。无第二卷则对应节点保持 `ENV-BLOCKED`。

执行前记录 Windows build、架构、解释器与包版本、提升/AppContainer Token、卷文件系统和卷序列号、精确产品 HEAD/Tree/Parent/App Tree、产品工作树状态、原生测试源码与 helper SHA-256、节点清单及环境门日志。

## 命令（待另外批准）

从候选仓根目录运行，使用精确解释器：

```powershell
& 'D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe' .\run_native_candidate.py --collect-only
```

收集只列出节点，不运行正文。通过独立环境审核和明确执行准入后，才可以运行：

```powershell
& 'D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe' .\run_native_candidate.py --enable-native
```

跨卷场景只有在环境所有者已经提供且单独核验第二本地 NTFS 测试卷后，才附加该卷的既有隔离父目录：

```powershell
& 'D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe' .\run_native_candidate.py --enable-native --cross-volume-parent '<经另行批准的第二本地 NTFS 合成测试父目录>'
```

不得将本候选命令用于正式用户数据或产品档案。`--enable-native` 是候选脚本的本地闸门，不替代总控、独审或测试范围批准。

## 运行约束与证据

1. 收集后必须确认 node IDs 与 `candidate/contracts/native_candidate_nodes.json` 完全一致，并核对测试文件、`native_support.py`、固定子进程 helper 的精确 SHA-256及产品身份。
2. 每轮新建独立 run 目录、marker、源/目标/临时对象与 sidecar；先记录身份和全树快照。任何场景失败时保留现场，不自动清理。
3. Junction/重解析点只在当前 run 的合成根下创建；创建失败是环境限制，不能算产品通过。不得采用任意路径或通用 shell 命令。
4. 同卷操作核验源/目标对象身份、哈希、冲突与不覆盖。跨卷核验 2,800,000 字节分块复制、目标 flush/hash、来源仍在及临时对象归属。
5. 六个崩溃断点必须由固定 helper 在真实操作边界用子进程 `os._exit` 命中；记录 hook hit、退出码、实际文件事实与 sidecar 状态。合成异常注入不能称真实崩溃证据。
6. 授权撤销并发使用事件/屏障记录真实先后，不用 sleep。撤权提交后不得开始下一个项目。
7. 文件副作用与账本不确定时保留 `UNKNOWN`；不自动重试、续跑、回滚或清理。只读观察也不得改变文件或数据库事实。
8. 最终保存 stdout/stderr、pytest逐节点 phase、实际 node IDs、运行前后文件快照/哈希、句柄身份、API状态、进程退出码、sidecar事实、失败状态及 SHA256SUMS。

## 结果定义

- **PASS**：所有合同断言实际执行，证据完整且一致；测试工具未异常。
- **FAIL**：产品候选行为违反合同，或故障窗口被确认命中但观察不符。
- **ERROR**：测试夹具/运行器/断言 harness 本身不可信或执行异常。
- **ENV-BLOCKED**：环境缺少合法准入或原生能力；不得改标产品 PASS。
- **NOT-RUN**：只完成收集或未执行相应节点。

当前证据只支持 `COLLECTED_NOT_RUN` / `ENV-BLOCKED`。此 SOP 不授权正式 pytest、EE01、static_only 或正式产品能力开放。
