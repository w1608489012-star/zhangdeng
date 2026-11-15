# 《掌灯》V2 三架构独立样机：V03 安全边界与跨语言合同补强报告

**日期：** 2026-11-09  
**性质：** 技术验证原型（未冻结技术路线／未修改V1／未接正式数据库／未获Windows原生GUI验收）。  
**环境：** Linux x86_64；Python 3.13.5、Node 22.16.0、TypeScript命令行、Chromium及Playwright。**没有**PySide6、.NET SDK、Rust/Cargo和Windows桌面。

## 一、V03本轮确实完成了什么

1. 从V02正式交付ZIP重新解压得到独立副本；未改动原ZIP、GitHub仓库、主分支、PR和任何V1数据。
2. 新增`tools/sandbox_file_spike.py`及12项POSIX临时文件安全实验：每次使用`tempfile.TemporaryDirectory`创建新目录，接口只接受目录内单级文件名，**不接受用户选择的绝对路径或正式数据目录**。实验确实创建、重命名、核验、清理了合成文件。
3. 对照实验证实：一次性批准后可执行；目标存在不覆盖；预览后产生同名冲突时拒绝执行；源文件变更/替换成符号链接时拒绝；取消保留已完成项并让后续项标记未执行；在创建目标硬链接后注入故障时标记`unknown`并禁止复用执行许可。
4. 识别并修正三种业务模型（Python、TypeScript、C#）共有的一处**草稿版本语义缺陷**：名称经首尾空格规范化后若与保存版完全一致，不应该凭空将版本号+1。加入共同场景`C14_whitespace_only_save_no_new_revision`，在Python、TypeScript执行，并加入浏览器前端回归检查。**C#仅同步修改源码，未编译。**
5. 保持V02的合成数据、四页界面与测试合同，不把POSIX实验自动接入三套GUI；UI中的“模拟确认”仍只更新内存状态。

## 二、实际运行记录（这一次）

| 验证项目 | 实际结果 | 能证明什么 |
|---|---|---|
| Python unittest | **30/30 PASS**（含12个文件实验测试方法） | Python纯状态、静态源码和Linux临时目录执行行为 |
| Python共同合同 | **14/14 PASS** | Python状态模型的14个固定场景 |
| TypeScript共同合同 | **14/14 PASS** | TypeScript源码转译后由Node执行14个固定场景 |
| 两语言状态快照 | **14/14完全一致** | 相同输入和预期下两种模型产生相同JSON语义结果 |
| Tauri前端Chromium harness | **PASS**，0页面异常 | 浏览器中的工作空间、文件搜索、主题与版本回归；不是Tauri/WebView2 |
| TypeScript测试类型检查 | **PASS** | 测试桩类型可检查；不代表真实Tauri依赖全部可编译 |
| POSIX临时目录真实重命名 | **PASS**（测试涵盖真实磁盘变化） | 仅自建临时目录、Linux机制的实验可运行 |
| Qt Quick/QML实际打开 | **NOT RUN** | 当前缺PySide6及Qt图形会话 |
| WinUI 3 C# XAML编译/启动 | **NOT RUN** | 当前无Windows/.NET SDK |
| C# 14合同执行 | **NOT RUN** | C#源码与合同待.NET10环境编译验证 |
| Tauri 2 Rust编译/WebView2 | **NOT RUN** | 当前缺Rust/Cargo/Windows原生桌面 |
| Windows 11/NTFS/junction | **NOT RUN** | POSIX结果不能迁移宣称为Windows文件安全验证 |
| V1 schema v12导入/迁移 | **NOT RUN** | 本轮完全不读V1数据库 |
| 冷启动、内存、GPU/Present、离线安装 | **NOT RUN** | 不做技术栈胜负判断 |

本轮执行日志：`evidence/python_unittest_v03.log`、`evidence/python_contract_v03.log`、`evidence/typescript_contract_v03.log`、`evidence/cross_language_parity_v03.log`、`evidence/browser_frontend_v03.log`、`evidence/posix_sandbox_fs_v03.json`。

## 三、从真实临时文件测试得到的三项具体观察

**案例S1：一次执行后在项目边界取消。** 两个测试文件中第一项真实被重命名，第二项没有改动；回传`succeeded / not_attempted`，不声称取消能撤回第一项。

**案例S2：预览后目标同名文件出现。** 再确认时拒绝写入，原文件与原有目标内容均未被改动；回传`failed`，没有覆写。

**案例S3：制造“链接目标已创建、源尚未移除”中断。** 两个文件名可能同时存在，因此状态回传`unknown`并阻止后续项；再次使用同一许可遭到拒绝。不能把“存在目标文件”简单等同于成功。

三个案例由`python tools/run_sandbox_demo.py`真正执行并把最终状态写入JSON。合成临时目录随上下文退出删除；不打印用户文件路径。

## 四、明确不能把实验拿去生产的原因

- 文件执行器只支持POSIX单目录普通文件，不支持Windows NTFS、网络盘、云占位符、UAC/ACL、junction、跨目录/跨卷移动、目录重命名、生产授权体系或可靠持久化审计。
- 在Linux实验中使用`os.link`再`os.unlink`演示“目标创建不覆盖”。**这两个操作不是原子重命名**：中间崩溃可能留下两个文件名；代码专门将注入后的这种状态归为`unknown`。不能把该实现复制到Windows正式执行器。
- 它不是防恶意并发路径替换的安全沙箱。POSIX硬链接创建前仍有TOCTOU（检查-使用）竞态，真实系统需使用Windows专用句柄/身份验证、不覆盖语义和重解析点策略。
- 审计只在内存列表中，不支持进程崩溃后持续恢复；该实验**不能**满足V1的完整审计/恢复契约。
- 三套GUI依旧只读取合成JSON，不能据此声称已经连接真实文件服务。真实执行器必须另外评审、另外授权，在隔离目录先完成Windows原生试验。

## 五、Windows 11验收下一道门

用户在Windows 11解压后，可先只执行`powershell -NoProfile -File .\tools\windows_archlab_preflight.ps1`（若组织策略禁止脚本，按手册手动检查）。工具只列环境并写实验目录日志，不自动安装依赖或接触V1数据。

可选的纯模型合同命令是`powershell -NoProfile -File .\tools\windows_archlab_preflight.ps1 -RunContracts`。当.NET10、Python、Node依赖已经具备时，执行第三语言合同并与Python/TS对比。缺SDK记`NOT RUN`，不是框架FAIL。三套原生GUI启动与性能仍需按照`WINDOWS_UAT.md`人工和工具验收。

WinUI样机引用的Windows App SDK包版本为**2.6.5**。2026-11-09核对微软官方发行渠道页与2.0发行说明：2.6.5是2026-11-02稳定补丁发布；微软另有部分“what's new”页面仍停留在10月27日列2.6.4，存在页面更新滞后，不能因此断言2.6.5不存在。

**阶段裁定：继续研究GO；正式架构裁决及V2施工NO-GO。** Qt Quick、WinUI、Tauri都还没有Windows真机的同条件可比较运行结果。

## 六、重现方式

在准备好Python、Node、TypeScript CLI、Playwright与Chromium的本环境：

```bash
cd zhangdeng_v2_archlab
bash tools/run_local_validation_v03.sh
```

在不具备Chromium/Playwright的环境也可单独执行Python安全实验（POSIX仅限）：

```bash
python -m unittest discover -s tests -v
python tools/run_sandbox_demo.py
```

所有命令都是独立技术验证；**不要把`tools/sandbox_file_spike.py`用于用户文件或生产目录**。新的第三方SDK安装、Windows部署、V1数据库拷贝、正式程序更改和任何GitHub写入均不属于本轮操作。
