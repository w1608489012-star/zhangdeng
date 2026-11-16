# 《掌灯》V2 三架构样机 Windows 11 验证手册（实验包）

身份：隔离样机验证，不是V2正式施工。只使用`common/fixture.json`合成数据，不接V1数据目录和正式文件。**不要用本样机处理真实个人文件。**

## 1. 预检（只读）

在从ZIP解压出的`zhangdeng_v2_archlab/`目录运行PowerShell（普通用户即可）：

```powershell
powershell -NoProfile -File .\tools\windows_archlab_preflight.ps1
```

默认只记录OS、环境和工具路径，不下载、安装、修改文件或启动GUI。若组织策略禁止运行脚本，不要全局修改策略；可手动逐条执行下列命令。

## 2. 业务模型合同验证（合成数据）

```powershell
# 需已安装Python、Node及TypeScript；此操作不会运行真实文件任务
powershell -NoProfile -File .\tools\windows_archlab_preflight.ps1 -RunContracts
```

脚本会生成时间戳目录`evidence/windows_validation_...`和`inventory.json`。其中Python与TypeScript生成14个固定场景的快照；当两者均PASS且Python可用时执行语义等价比较。C#需要.NET 10 SDK及用户明确执行过：

```powershell
dotnet restore .\winui3_net10\ContractRunner\ContractRunner.csproj
```

之后再运行`-RunContracts`，才会编译/执行纯C#模型。`dotnet restore`可能访问NuGet，**离线机器上必须预先具备包缓存**；不要把离线失败归咎于GUI框架。缺工具显示NOT RUN，不视为FAIL或PASS。

## 3. 三套GUI构建（可选，依赖已准备好时）

```powershell
powershell -NoProfile -File .\tools\windows_archlab_preflight.ps1 -RunSourceBuilds
```

该选项只在本地依赖已就绪时尝试构建，不自动安装Qt、Node依赖、Rust或.NET SDK；也不会自动打开窗口。GUI测试需人工启动。

**Qt:** 安装受控版本PySide6后，进入`qt_quick_pyside6`，`python main.py`。验证QML加载，记录错误。Qt动态库/插件与许可证另审。

**WinUI:** 需要Windows 11、.NET 10 SDK、Windows App SDK和NuGet依赖；用正式WinUI 3模板/工具链核对项目参数后在隔离目录`dotnet build`。源文件先前没有被实际编译过；若出现编译错误应记录为原型缺陷，不得宣称框架不适用。

**Tauri:** 安装受控Rust/Cargo、Node/npm和WebView2/Windows C++构建环境，`npm install`、`npm run build`、`cargo build`并运行Tauri命令。其浏览器演示并不代表WebView2运行。禁止把模拟命令扩权为真实文件执行。

## 4. 同一用户任务（人工UAT）

| ID | 验证步骤 | PASS条件 |
|---|---|---|
| T01 | 四页面间切换，Tab、Shift+Tab、Enter、Esc | 视图可达、焦点不丢失、Esc作用正确 |
| T02 | 改工作空间名称但不保存，打开预览 | 显示旧保存版本和草稿警告，不启动 |
| T03 | 保存后再预览 | 版本递增，展示新名称 |
| T04 | 搜索“报告”，预览“归档_季度报告.pdf” | 仅合成数据，源/目标一致 |
| T05 | 连续两次点击模拟确认 | 第二次拒绝重复 |
| T06 | 搜索“无匹配”，再清空搜索，切换页面返回 | 不出现旧计划，空查询保持为空 |
| T07 | 查看取消结果 | 3成功、1未知、6未执行，不自动重试 |
| T08 | 切换主题、密度，恢复默认 | 只改UI偏好，不改业务状态 |
| T09 | 900×650、1366×768；100/125/150/200%缩放与双屏 | 核心控件完整、键盘可达、没有焦点丢失 |

## 5. 实机与性能证据（目前一律 NOT RUN）

每个候选在**同一台Windows 11设备**上测：冷/热启动5次、首次可交互、内存工作集、空闲CPU、导航响应、窗口resize、键盘/屏幕阅读器、60/120/144Hz呈现（有条件采集ETW/WPR Present证据）。记录Windows构建、CPU/GPU、缩放与显示器。浏览器requestAnimationFrame、QML动画回调和XAML事件计时不能当显示器实际Present证据。

三套GUI样机**绝不访问真实文件和V1 schema v12数据库**；V03另增POSIX自建临时目录文件实验（仅Linux/POSIX），不属于三套GUI，也不能验证Windows NTFS/junction、正式授权、持久化取消或数据迁移。下一阶段增加真实安全文件任务必须使用隔离临时目录和另行批准的业务契约，不能偷偷把模拟确认接入正式文件操作。

## 6. GO/NO-GO

NO-GO：出现越权、意外覆盖、未知自动重试、V1数据访问/修改、确认与执行状态误导、离线核心不可用、许可证无法合规分发。缺SDK、尚未测试、无法运行记NOT RUN，不写PASS。任何版本未通过安全和数据门禁，不能进入正式V2迁移。

## 7. V03补充说明

本包增加14例共同业务合同（旧版V02为13例）以及专门的POSIX临时文件安全实验。Windows上运行`-RunContracts`只运行内存模型；**不会运行POSIX文件实验**，也不会对真实文件执行改名。跨语言合同的C14验证“只编辑首尾空格后保存不增加工作空间版本号”；C#是否符合仍需真实.NET编译执行。
