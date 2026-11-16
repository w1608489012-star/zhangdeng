# 《掌灯》V2 · V06 重命名预览安全合同补强报告

日期：2026-11-16  
性质：独立三技术路线实验样机的增量改进；**非 V2 正式发行版**。  
继承：V05 Windows 验收准备包。V05 原始 ZIP 和所有 V1/GitHub 文件保持不变。

## 1. 这轮真正新增的代码

对三条技术路线共同的文件重命名**预览**路径加入拒绝优先的守卫：

| 实现 | 修改文件 | 当前性质 |
|---|---|---|
| Qt Quick / PySide6 | `qt_quick_pyside6/model.py`、`main.py` | Python 业务逻辑已执行自动化测试；Qt GUI 未运行 |
| Tauri / TypeScript | `tauri_rust_ts/src/state.ts` | TypeScript 转译、类型检查、Node 业务合同和浏览器前端回归通过；Tauri/Rust 原生未运行 |
| WinUI 3 / C# | `winui3_net10/DemoState.cs`、`ContractRunner/Program.cs` | 已同步合同逻辑源码；本 Linux 环境缺 .NET，**未编译 / 未运行** |

拒绝条件：空或超长前缀、路径分隔符和 Windows 文件名禁用字符、控制字符、保留设备名、末尾空格/句号、过长目标名、已有目标名和同一预览批次的重复源/目标。长度按 UTF-16 代码单元计（并非完整 Windows 路径语义）。

拒绝时**先清空旧预览计划和确认标志**，不保留任何可执行候选；用户再点“模拟确认”也会被拒绝。有效中文文件名的正常预览和一次性模拟确认仍有效。

### 重要的范围限制

- 这里对**全部合成文件名**作保守冲突检查，因为样机还没有目录粒度的授权与目标绑定。即使来自不同合成目录，文件名一样也可能被提前拒绝；真实业务必须按目录和文件身份精确校验。
- 它**不是** Windows 完整命名规范、NTFS 权限校验、句柄重检、符号链接 / junction 防护或竞态安全的实现。
- 没有添加任何真实文件移动、重命名、删除、目录选择、OS 启动或自动安装逻辑。
- C# 实现只做源码级同步，不能把 Python/TypeScript 的 PASS 推给 C#。

## 2. 当前环境实际执行结果

验证命令：`bash tools/run_local_validation_v06.sh`，运行于 Linux Python 3.13 / Node 22。

| 项目 | 结果 | 证据文件 |
|---|---|---|
| Python unittest | **59/59 PASS**（V05: 51） | `evidence/python_unittest_v06.log` |
| Python 业务合同 | **19/19 PASS**（V05: 14） | `evidence/python_contract_v06.log` |
| TypeScript 业务合同 | **19/19 PASS** | `evidence/typescript_contract_v06.log` |
| Python/TS 快照一致 | **19/19 匹配** | `evidence/cross_language_parity_v06.log` |
| TypeScript 类型检查 | **PASS**（若存在 tsc） | `evidence/typescript_typecheck_stub_v06.log` |
| 浏览器专用 Tauri 前端流程 | **PASS**，非 Tauri 原生运行 | `evidence/browser_frontend_v06.log` |
| C# / .NET 合同实际编译执行 | **NOT_RUN** | 本机无 dotnet |
| Qt Quick / WinUI 3 / Tauri 原生 GUI | **NOT_RUN** | 本机无对应原生运行环境 |
| Windows 11 / NTFS / DPI / 安装包 | **NOT_RUN** | 本机为 Linux，未执行实机验证 |

V06 新增八项 Python 回归测试，覆盖非法输入、已存在目标名、重复文件、保留设备名、长度边界、旧计划失效及有效方案仍可用。

## 3. 运行与复验

Linux／具备 Node + TypeScript 的开发机器：

```sh
cd zhangdeng_v2_archlab
bash tools/run_local_validation_v06.sh
```

Windows 11 上可以先用本地 Python／Node 执行纯合同，C# 合同按已有 `winui3_net10/ContractRunner` 项目运行；Windows 原生 GUI 及 NTFS 验证仍遵循 **`WINDOWS_V05_RUNBOOK.md`**，不能把 V06 逻辑测试代替真机验收。

## 4. 与正式版本的边界

- 未读取或修改 V1 安装目录、生产数据、数据库或 GitHub 仓库。
- 未提交 PR、合并分支、触发生产构建或发布安装包。
- 没有最终冻结 Qt / WinUI / Tauri 的架构选择。
- 继续标记 `NO-GO`：真实文件写入、生产级安全、Windows 11 GUI 完整验收、正式 V2 发布。

## 5. 下一步建议

先在 Windows 11 隔离环境实测三种原生 GUI 能否编译/打开窗口，保留逐项日志；再决定是否深入集成受控持久化工作空间与审计服务。正式文件操作必须继续保持独立授权与按项核验，不能直接复用此纯内存守卫作为安全边界。
