> **最新增量：V06（2026-11-16）**。三候选模型增加重命名预览安全拦截；Linux 59/59 tests PASS、Python/TypeScript 19/19 合同一致；Windows/C#原生未运行。详见 `VERIFICATION_REPORT_V06.md` 与 `V06_QUICK_START.md`。

# V05｜Windows 11 目标机验证入口（2026-11-09）

**请从 `V05_QUICK_START.md` 与 `VERIFICATION_REPORT_V05.md` 开始。** 本包包含Qt、WinUI、Tauri三个独立UI样机的合成源码，但尚无Windows 11真机原生启动结果。本轮新增`tools/windows_v05_validate.ps1`及仅操作自身创建的NTFS临时目录的`tools/windows_ntfs_probe_v05.py`。

当前Linux实际执行：**51项Python自动测试通过，14项Python/TypeScript合成业务合同一致，浏览器前端回归通过。** Windows NTFS、C#/.NET编译、Qt原生GUI、Tauri原生运行和PowerShell脚本本身全部**NOT_RUN**。真正的Windows验收不可由Linux运行结果替代。

---

# V03 增量说明（2026-11-09）

**请优先阅读`V03_QUICK_START.md`和`VERIFICATION_REPORT_V03.md`。** V03新增自建POSIX临时目录的真实文件安全实验；仅在这个实验中实际写入自建临时文件。三套GUI仍然是纯内存模拟，Windows原生构建未运行。当前V03单元测试30项、Python/TypeScript共同合同14场景一致。

---

# 《掌灯》V2 · 三架构独立验证补强包 V02（2026-11-09）

> **身份：独立源码样机／非正式V2／非Windows真机验收。** 此包未访问、修改《掌灯》V1源码仓库、用户数据库、私人文件，也不执行文件重命名或应用启动。用相同合成数据和同一批操作，对比**三种技术实现形式**，而不是通过运行速度排名。

## V02本轮实际完成的改进

- **统一业务合同：** `common/contract_cases.json`新增13个合成场景，覆盖草稿/保存、文件搜索/预览/重复确认、取消后未知状态、设置恢复等；`tools/run_python_contract.py`和`tools/run_typescript_contract.cjs`独立执行并生成状态快照，`tools/compare_snapshots.py`按JSON语义比较。
- **实测结果：** Python 13/13、经TypeScript源码转译后Node执行13/13，**13份状态快照完全一致**。这只验证两套纯内存业务模型，不能外推到Qt/QML、Tauri/Rust或C#的原生运行。
- **Tauri前端缺陷修复：** 修正搜索框在切页/重绘时丢失关键词、清空输入被默认值覆盖等问题；Playwright浏览器专用合同检查通过（不是Tauri原生GUI）。
- **C#待执行合同入口：** `winui3_net10/ContractRunner/`引用同一模型和场景，可在.NET 10 Windows环境执行；**本轮未编译/运行C#**。
- **Windows预检与UAT：** `tools/windows_archlab_preflight.ps1`默认只读列出工具链；`-RunContracts`只运行合成状态合同；`-RunSourceBuilds`只在已有依赖就绪时尝试构建。**不自动下载依赖，不自动访问V1/个人文件，不自动运行GUI。** 详见`WINDOWS_UAT.md`。

最短的本机只读验证（若已有依赖）：

```bash
python -m unittest discover -s tests -v
python tools/run_python_contract.py > evidence/python_contract_snapshots.json
node tools/run_typescript_contract.cjs > evidence/typescript_contract_snapshots.json
python tools/compare_snapshots.py evidence/python_contract_snapshots.json evidence/typescript_contract_snapshots.json
```

本包的V02结果与旧版V01原始报告分开归档：`VERIFICATION_REPORT_V02.md`为新证据；`VERIFICATION_REPORT.md`保留原始阶段记录，不把旧结论改写为已通过的原生GUI测试。

## 三个独立项目

| 项目 | 运行前置条件 | 当前会话检查结果 |
|---|---|---|
| `qt_quick_pyside6/` | Python 3.12+、PySide6、图形桌面 | Python业务模拟8项测试通过；**Qt GUI未运行**，本环境无PySide6 |
| `winui3_net10/` | Windows 11、.NET 10 SDK、Windows App SDK 2.6.5、WinUI开发组件 | XAML XML及事件名静态检查通过；**未编译/未运行**，本环境无dotnet且为Linux |
| `tauri_rust_ts/` | Rust/Cargo、Node/npm、WebView2/Tauri构建环境 | TypeScript转译检查通过；浏览器前端流程演示通过；**Tauri Rust程序未编译/未运行**，本环境无Cargo |

**所有三者只有“内存模拟”**：文件搜索检索的是 `common/fixture.json`；重命名预览生成两列文字；确认只修改内存标记；停止演示使用固定3成功、1未知、6未执行状态。没有持久化审计、真实文件权限检查、执行引擎、系统启动，也没有验证V1数据库导入。

## 目录

- `common/fixture.json`：唯一合成数据。
- `qt_quick_pyside6/`：QML界面 + Python纯状态模型和PySide6桥接。
- `winui3_net10/`：WinUI 3 XAML界面 + C#纯状态模型。
- `tauri_rust_ts/`：Tauri 2容器 + Rust内置合成数据命令 + TypeScript前端。
- `reference/round14_four_pages_abc.html`：之前已认可的四页面A/B/C研究原型（浏览器），供视觉对照。
- `reference/tauri_frontend_browser_harness.html`：Tauri **前端**浏览器合同检查页，**不是Tauri原生程序**。
- `tests/`：Python逻辑、静态源码及浏览器前端测试脚本；V02加入共同合同回归。
- `evidence/`：已执行的测试日志和前端截图（不能当原生GUI截图）。
- `VERIFICATION_REPORT.md`：V01证据；`VERIFICATION_REPORT_V02.md`：V02新证据、限制与下一阶段验收。

## 最短验证命令

```bash
# 不需要安装Qt / .NET / Rust，检查纯逻辑与三份源码结构
python -m unittest discover -s tests -v

# 另：此环境已有Node的typescript，转译检查前端；具体路径见tools_make_browser_harness.js
# 实际原生GUI运行请分别查看三个项目的README。
```

## 产品与工程边界

当前建议保持“模块化单体优先、按需多语言/独立Worker”。此包没有决定哪一种技术优胜，也没有授权V1重写、仓库提交或真实数据访问。真实方案裁决必须依据Windows 11同机、同数据、同任务原型测试结果。

## 重要：实测状态分级

PASS（当前执行）仅指纯Python单元测试、TypeScript模型在Node下的合同执行、浏览器前端模拟和静态校验；NOT RUN包括Windows 11 GUI、WinUI XAML编译、Qt QML加载、Rust/Tauri原生编译、真实文件写入、V1数据库迁移、启动/内存/帧率。任何报告不得把静态代码存在写成原生功能已交付。
