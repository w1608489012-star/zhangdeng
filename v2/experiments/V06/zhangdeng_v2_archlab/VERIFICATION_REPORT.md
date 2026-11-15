# 《掌灯》V2 三架构独立样机：技术验证记录（研究候选）

日期：2026-11-09；执行环境：Debian 13 / Linux，Python 3.13.5，Node 22.16.0，Chromium。**未连接Windows 11真实桌面。**

## 1. 验证对象与一致性

1. Qt Quick/QML + PySide6 + Python：四页面、工作空间、文件搜索模拟、取消结果、设置。
2. WinUI 3 + C#/.NET 10：与上相同的四页面和合成业务状态。
3. Tauri 2 + TypeScript/Rust：与上相同的四页面和合成业务状态。

统一数据源：`common/fixture.json`。合成工作空间“演示｜研究与资料整理”，两个演示目标；四条合成文件记录，搜索“报告”匹配“季度报告.pdf”；重命名预览 `季度报告.pdf → 归档_季度报告.pdf`；任务取消显示 `3成功 / 1未知 / 6未执行`。样机不读写V1用户数据、不访问真实文件。

**视觉边界：** 本轮采用相同的侧边栏、内容区、状态反馈区及浅深主题入口，依据第14轮“B视觉秩序”作为**技术对照**，不等于重做第14轮A/B/C产品方案；原HTML仍以 `reference/round14_four_pages_abc.html` 保留。

## 2. 真实执行结果（证据与未测分开）

| 核查项 | 结果 | 证据限制 |
|---|---|---|
| 共享合成JSON解析、工作空间草稿/保存、禁止重复确认、无匹配、取消、恢复偏好 | **8/8 PASS** | 只测Qt样机的纯Python `model.py`，不是三种运行时实测 |
| 源码结构/XML/动作事件/最小能力/四页面完整性 | **7/7 PASS** | 静态检查，并不证明C#或Rust项目可以编译 |
| TypeScript前端语法转译 | **PASS** | 没有安装真实Tauri npm依赖，没有完整`tsc --noEmit`类型检查 |
| Tauri前端浏览器合同检查 | **PASS** | 用Chromium `page.set_content`渲染前端及合成数据；**不是Tauri WebView2/Rust运行** |
| Qt Quick原生窗口加载 | **NOT RUN** | PySide6未安装，无Qt运行库/工具 |
| WinUI 3项目dotnet编译及窗口 | **NOT RUN** | Linux且无.NET SDK/Windows App SDK工具链 |
| Tauri Rust编译及WebView2原生窗口 | **NOT RUN** | 无Rust/Cargo及Windows WebView2运行测试 |
| Windows 11真机DPI、帧率、键盘/屏幕阅读器 | **NOT RUN** | 当前环境无法提供目标Windows 11测试证据 |
| 真实授权目录/文件重命名/回退/数据库迁移 | **NOT RUN / OUT OF SCOPE** | 此包完全模拟，没有真实业务引擎 |
| 冷启动时间、内存、安装包体积 | **NOT MEASURED** | 不能依据源码大小推断实际性能 |

### 首次浏览器检查遇到的环境问题

`file://`与本机`http://127.0.0.1`加载被沙箱浏览器策略拦截 (`ERR_BLOCKED_BY_ADMINISTRATOR`)。改用Playwright `page.set_content()` 装载纯前端HTML后完成合同检查。此限制属于当前测试环境，不能推断Tauri或Qt有产品缺陷。

## 3. 共同任务合同（下一次Windows真机验证沿用）

| ID | 用户任务 | 通过条件 |
|---|---|---|
| T01 | 进入首页→工作空间→文件工具→设置中心 | 四个页面均可到达、返回，键盘焦点保持合理 |
| T02 | 修改工作空间名称而不保存，打开预览 | 预览明确显示旧保存版和未保存警告；不得擅自保存或启动 |
| T03 | 保存草稿后再次预览 | 预览版本变化，名称与保存版一致，不重复授权 |
| T04 | 搜索“报告”，预览重命名 | 只显示合成记录；计划源/目标一一对应 |
| T05 | 确认并尝试重复确认 | 第一次只记录模拟确认；重复提交被拒绝 |
| T06 | 批次停止结果 | 3成功/1未知/6未执行，未知禁止自动重试 |
| T07 | 主题/密度与恢复默认 | 只改变UI偏好，不清空工作空间或任务状态 |
| T08 | 900×650与1366×768，100/125/150/200%及双屏 | 无关键控件裁切；可用键盘、鼠标和辅助技术 |

## 4. 下一道真实验证门槛（必须在Windows 11上）

A. 用同一Windows 11环境装配Qt/PySide6、.NET 10/WinUI 3、Rust/Tauri；记录工具链版本和依赖安装情况。构建成功仅记“BUILD”，不能记作“UI UAT”。

B. 原生打开三套窗口，执行T01—T07，并保存截图、视频/操作日志；T08分别测标准和紧凑窗口、缩放、双屏、深浅主题、减少动效及键盘焦点。

C. 用隔离临时目录追加真实文件任务：授权、搜索、改名预览、确认、重解析点与冲突、重复执行、取消和逐项审计。**这是下一阶段拟议扩展，不是本包已实现功能。**

D. 用schema v12数据库**副本**测试只读导入、校验、失败回退；绝不直接操作V1原数据库。

E. 使用相同样本、同一台机器、同样渲染和后台任务，记录冷/热启动各至少5次、内存/CPU、输入响应、滚动/动画呈现与P95；同时记录安装包体积、干净系统断网安装和升级回退。只有在这些结果可比较时，才进行最终技术选型。

## 5. NO-GO条件

- 对真实文件执行越权、覆盖、错误目标、绕过确认、未审核自动重试；
- 将取消请求错误展示为已回滚；未知结果被当作成功；
- 原始V1数据受到修改，迁移失败没有完整副本；
- 重要控件在目标尺寸/DPI不可达；
- 离线环境无法完成核心能力；
- 许可与依赖无法按预期合法交付。

## 6. 技术风险、许可证和参考来源

| 方案 | 明确优势 | 风险/未决 |
|---|---|---|
| Qt Quick + PySide6 | 语言协作层少、可复用现有Python业务规则；QML现代UI | Qt部署插件体积、许可证LGPL/GPL/商业审查、QML与业务边界、实际UI性能 |
| WinUI 3 + .NET | Windows原生体验、系统API适配、XAML控件 | 业务重写或Python Worker IPC、Windows运行时分发、打包升级、DataGrid选型 |
| Tauri + Rust + TS | Web前端开发自由度、Rust本地核心、能力权限体系 | WebView2运行时、命令白名单、Sidecar/多语言构建、维护与内存压力 |

官方参考：

- Microsoft Windows App SDK渠道页（2026-11-02稳定版2.6.5）：https://learn.microsoft.com/en-us/windows/apps/windows-app-sdk/experimental-channel
- Microsoft WinUI 3非打包部署：https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/unpackage-winui-app
- Qt for Python：https://doc.qt.io/qtforpython-6/
- Qt for Python部署：https://doc.qt.io/qtforpython-6/deployment/index.html
- Tauri Sidecar：https://v2.tauri.app/develop/sidecar/
- Tauri Capabilities：https://tauri.app/security/capabilities/

## 7. 结论

三套源码样机已建立，能对照相同的**合成任务合同**；部分逻辑与浏览器前端测试已执行。**尚无任何三架构原生GUI运行比较数据，不能据此宣布Qt、WinUI或Tauri获胜。** 当前成果适合作为下一阶段受控Windows 11验证的起点，不构成正式V2施工或产品发布。
