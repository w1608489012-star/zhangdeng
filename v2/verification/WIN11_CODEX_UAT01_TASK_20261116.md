# 掌灯 V2｜Windows 11 桌面 Codex 真机验收任务（UAT01）
日期：2026-11-16

## 目标与身份
在**用户自己的 Windows 11 图形桌面**上，直接使用本地 Codex + 终端 + GUI，验证 V09 的真实窗口交互，补上 GitHub Windows Server 2025 **离屏** CI 无法覆盖的环节。此次仅为独立实验验证，不是宣布 V2 架构冻结，也不是发布正式安装包。

- GitHub 私有仓库：`w1608489012-star/zhangdeng`
- 唯一代码基线：`v2-upload-20261116`
- 研究源码根目录：`v2/experiments/V09/zhangdeng_v2_archlab`
- 历史成果：`v2/design/round14/`、`v2/experiments/V06`—`V09`
- 此任务书：`v2/verification/WIN11_CODEX_UAT01_TASK_20261116.md`

## 不可违反的边界
1. **绝不切到/修改/提交/合并 V1 `main`、PR #35 或其他正式分支**；不读写 V1 用户数据、安装目录、真实个人文件与数据库。
2. 如果本地仓库有未提交修改，停止覆盖操作；优先新克隆或新建隔离 `git worktree`。从 `origin/v2-upload-20261116` 创建独立工作分支 `v2-win11-codex-uat01`，不要 force push。
3. 三套候选 GUI 均使用 `common/fixture.json` 合成数据；“重命名确认”仍是内存模拟。不要把任何模拟确认接入真实文件系统。
4. 允许在隔离项目内建立 Python venv、npm 本地依赖和编译输出。**任何管理员权限、系统范围安装、降低安全策略、修改 PowerShell 全局执行策略、修改系统 DPI 或访问不属于项目的路径，先请求用户明确批准。** 不随便安装系统服务或驱动。
5. 不把真实用户名、主机名、私人路径、令牌、密钥或用户桌面内容提交 GitHub；截图只截实验应用窗口、核对后脱敏。
6. 结果只用 PASS/FAIL/NOT_RUN 记录；失败原样保留原因。严禁把 Windows Server CI、浏览器模拟或离屏 QML 测试写成 Windows 11 真机通过。

## 执行 SOP
### A. 建立隔离实验与预检
- 验证实际系统是不是 Windows 11，记录版本/Build、CPU 架构、Python/.NET/Node/Rust 工具可用性（不要记录用户名、机器名或隐私路径）。
- 检查 `git status` 与基线来源 SHA；不得破坏现有工作区。
- 如可行，在独立工作区执行原有 `python -m unittest discover -s tests -q`，保留本机真实结果；Linux 80/80、Windows Server Qt 12/12 只是此前证据，不得直接抄为本机测试结果。
- 阅读 `V09_QUICK_START.md`、`WINDOWS_UAT.md`、`WINDOWS_V05_RUNBOOK.md` 与最新 V09 测试报告。

### B. Qt Quick 可见窗口（最高优先）
- 仅在独立虚拟环境中安装或检查 PySide6（项目此前使用 `6.8.3`，若改变版本要记录）。
- 在 **真实 Windows GUI 会话** 中启动 `qt_quick_pyside6/main.py`；**不要设 `QT_QPA_PLATFORM=offscreen` 或 `QT_QUICK_BACKEND=software` 来充当可见界面测试**。离屏 `gui_smoke_v09.py` 只作为独立的程序性对照测试。
- 验证程序窗口真实可见、四页面可操作、能正常关闭、鼠标/键盘输入、焦点、原生滚动条行为、窗口缩放和页面内容可见性。记录合成工作空间编辑→保存→预览、文件搜索“报告”→模拟重命名预览→重复确认拒绝、取消状态反馈、主题及密度恢复。
- 使用与原 `WINDOWS_UAT.md` T01–T09 同一任务清单记录。至少测试 900×650 和 1366×768 两种窗口尺寸；在当前 DPI 下实际测试。其他 DPI（100/125/150/200%）仅当用户允许调整、设备可用时测试，否则 NOT_RUN。
- 记录关键步骤截图、启动/关闭是否正常、错误栈（严格脱敏）；注意“UI 里出现某个文本”不等于真正操作验证。

### C. WinUI 3 可编译 / 可见窗口
- 检查现有 `winui3_net10/` 工程、`.csproj`、Windows App SDK 与 .NET SDK 依赖，先尝试真实构建，再尝试原生 GUI 启动。
- 缺依赖的项目要记录缺口和需要的安装操作。允许修复**实验工程**明确的编译错误；不得因此改动 V1 代码或系统全局设置。
- 同样执行可操作的 T01–T09 或逐项 NOT_RUN。C# 合同执行不等于 WinUI 可见界面通过。

### D. Tauri 2 / Rust + WebView2 可编译 / 可见窗口
- 检查 `tauri_rust_ts/` 的项目依赖，先 `npm run build` 验证前端，再尝试 Tauri Rust 原生应用构建与真实 Windows WebView2 窗口启动；有缺失的系统构建依赖须先申请用户批准。
- Browser/Vite 页面显示不等于 Tauri 原生窗口。至少记录能否构建、真实窗口能否打开、T01–T09 实际通过了哪些。

### E. 测量与证据
- 三路线统一合成测试数据，记录工具版本、commit SHA、运行命令、退出码、实际截图、QML/XAML/Tauri 日志。
- 启动耗时/内存如可可靠测量则每候选重复至少 5 次，提供测试方法与中位数；拿不到可靠时记 NOT_RUN，不能编数字。
- 安全/文件项只用合成数据及明确自建的临时目录；用户真实文件安全和正式安装/升级/回滚一律另列关口。
- 形成逐项目结果矩阵，区分：编译成功、QML 离屏引擎、真实可见窗口、键鼠操作、DPI、安装、文件安全、长时间稳定性。

### F. 交付到 GitHub
- 把实际验证报告保存为 `v2/verification/WIN11_CODEX_UAT01_REPORT.md`，经脱敏的必要日志/图片保存为 `v2/verification/WIN11_CODEX_UAT01_EVIDENCE/`（不要提交大量构建缓存和私人截图）。
- 有源码修复则写清修复内容和测试证据，提交到隔离分支 `v2-win11-codex-uat01` 并推送 GitHub；不要创建针对 `main` 的自动合并操作。
- 最终在 Codex 里报告：本机 Windows 系统版本、三路线 PASS/FAIL/NOT_RUN、已运行的命令、失败原因、待用户授权事项、GitHub 分支/提交 URL、下轮工程建议。
- **不允许因为某个框架先跑起来就立即冻结 V2 技术架构。**

## 推荐从 Qt 开始的最小命令（在已经进入实验工程根目录后）
```powershell
python --version
python -m venv .venv-win11-uat
.\.venv-win11-uat\Scripts\python.exe -m pip install "PySide6==6.8.3"
.\.venv-win11-uat\Scripts\python.exe -m unittest discover -s tests -q
Remove-Item Env:QT_QPA_PLATFORM -ErrorAction SilentlyContinue
Remove-Item Env:QT_QUICK_BACKEND -ErrorAction SilentlyContinue
.\.venv-win11-uat\Scripts\python.exe .\qt_quick_pyside6\main.py
```
注意：PowerShell 以普通用户身份运行；如果 Windows 配置使用 `py` 命令或 Python 未安装，先确认现有环境，不要强行修改系统。
