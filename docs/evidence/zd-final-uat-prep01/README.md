# ZD-FINAL-UAT-PREP01｜内部验收收尾报告

- PR：[#35（Draft）](https://github.com/w1608489012-star/zhangdeng/pull/35)
- 当前产品代码 SHA：**642ce369793429629a29170f8dd5978396dc5760**
- 产品基线：5ed9ab2ea1f173cd6ce1e2db099764628d6b2edc
- 642ce369 仅修复文件工具窄窗口布局、滚动和主题底色刷新；权限、数据库结构及重命名安全策略未改。
- 本目录新增的文档/截图是审查证据，不改变产品代码 SHA。

## 结论

| 问题 | 结论 |
|---|---|
| ① 界面是否完整贯彻微光设计系统 V1.0？ | **NO / PARTIAL。** 共享字体、配色和控件令牌已覆盖，但多个二级页仍呈现密集的传统 Tk 表格/表单视觉；本轮未逐页重构。 |
| ② 全部非 AI 功能是否达到内部验收标准？ | **NO / PARTIAL。** 已完成真实 Tk 页面渲染、24 路由开关烟测和针对性自动化；业务操作未逐项实测。Codex AppContainer 中重命名相关 8 项失败，目标普通 Windows 标准账户尚未实测。 |
| ③ 还需普通 Windows 11 完成什么？ | 标准账户令牌核验、精确 SHA 的重命名七项、真实主题/导航及产品负责人指定的 DPI 操作。详见[标准账户 SOP](windows11-rename-sop.md)。 |
| ④ 是否可以进入隔离候审包与产品负责人真机验收？ | **NO-GO。** 当前产品 SHA 无 Windows 全量 CI；重命名目标账户仍未验证。不得用旧 SHA 结果或旧包替代。 |

## 真实 Tk 证据

环境：Windows build 26300.9818、Python 3.12.4 x64、Tk 8.6.14；物理屏 1536×864，系统缩放 125%，Tk scaling 1.3346469622。Codex 进程为非提升、低完整性 AppContainer，不是 Zhangdeng-UAT 普通桌面账户。

本轮 37 张当前 SHA 截图全部由真实 Tk/ttk 页面生成，使用合成数据、空服务和隔离 SQLite；另有一张 5ed9ab2 修复前历史对照图，单独标记。24/24 个现有窗口路由可打开并经原关闭回调关闭，根窗口也正常退出；此烟测不代表业务操作通过。

1366×768 与 900×650 是应用客户区几何，不是物理显示分辨率；本机物理屏为 1536×864。真实系统缩放只测了 125%；100%/150% 和 1920×1080 模式未测。完整逐页列表见[界面矩阵](ui-coverage-matrix.md)，含文件 SHA-256 的[校验清单](SHA256SUMS.txt)。

![首页浅色](screenshots/home-light-1366x768.png)
![首页深色](screenshots/home-dark-1366x768.png)
![设置深色](screenshots/settings-dark.png)
![工作空间窄窗](screenshots/workspace-900x650.png)
![文件工具窄窗](screenshots/file-tools-900x650.png)
![恢复设置确认框取消](screenshots/dialog-reset-confirmation-cancelled.png)

## 测试与构建证据

- 编译：python -m compileall -q src tests，PASS。
- 当前 SHA 文件工具 900×650 真实 Tk 回归：2 passed；导航返回/焦点定向测试：1 passed。
- 选定设备监测、文件授权、生命周期、主题和导航套件：186 passed / 6 skipped / 8 failed。8 项均在 Windows Codex AppContainer 原生安全重命名调用出现 WinError 6 / invalid handle；没有把失败误报为成功，未跳过或放宽断言。详情见[test-results.txt](test-results.txt)。
- 令牌检查：is_app_container=true、is_elevated=false、integrity RID 0x1000；本会话不适合代表普通桌面账户。
- 继承但只代表产品基线 5ed9ab2：[Windows CI Run 41609171057](https://github.com/w1608489012-star/zhangdeng/actions/runs/41609171057)：Windows Server 2022 / Python 3.13.17 x64；文件专项 38 passed，全量 740 passed / 6 skipped / 0 failed。
- 当前产品 SHA 的 Windows 全量 CI：NOT VERIFIED。没有匹配 Actions/check run；现有工作流触发条件不覆盖 PR base，其他可用候审流程受打包门禁约束；当前 GitHub 连接无 workflow dispatch。未更改工作流门禁、未打包。

## 验收判断

微光 V1.0 的共享字体、颜色令牌和控件样式已用于真实窗口，但页面统一度未完成：部分二级页仍显得密集、传统；错误态和多数确认弹窗没有逐个渲染审核。因此“每页都明显属于同一款精心设计的软件”目前**未达到**。

全部非 AI 功能整体为 **PARTIAL**。工作空间、监测、搜索/授权、工作流、应用管理、私人资料和设置仍缺完整的当前 SHA 操作链证据。重命名是明确阻断项。详见[功能矩阵](non-ai-functional-matrix.md)。

## 最短后续路径

1. 使用[标准账户 SOP](windows11-rename-sop.md)在非 AppContainer 普通 Windows 11 标准用户会话运行隔离重命名测试，记录精确 SHA、用例、NTSTATUS 和环境。
2. 取得产品 SHA 642ce369 对应的 Windows 全量 CI，不改安全门禁。
3. 产品负责人查看截图矩阵并裁定 UI 与 DPI。
4. 以上阻断清除后再审是否进入候审包/真机验收。

**PR #35 保持 Draft；未合并、发布、构建 EXE、访问用户数据或改 Windows 设置。**