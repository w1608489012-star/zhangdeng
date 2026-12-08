# 交付物 7：汇总 Windows 原生验收 / Grok Bot 待办清单

本清单整合 DEF-08～14 及历史遗留的全部 Windows 实机/原生桌面验收待办，供总控在产品缺陷收口后统一排期签发。

| 优先级 | 待办 ID | 归属 | 验收目标与必须观测项 | 推荐环境 / 约束 |
|---|---|---|---|---|
| **P0** | **NAT-01** | DEF-14 安装包 | 在全新隔离标准用户 Windows 档案中解压 `ZhangdengV2-Setup.zip`，执行 `Install-V2.ps1`；核验目标路径 `%LOCALAPPDATA%\Programs\ZhangdengV2`、3 个快捷方式（开始菜单×2 + 桌面×1）、重复安装拒绝覆盖；点击快捷方式真实启动 `ZhangdengV2.exe`（核验冻结合同下 QML 与 `src` 加载正常）与 `MigrationWizard.exe`；记录 Defender/SmartScreen 拦截情况；执行 `Uninstall-V2.ps1` 核验确认短语、程序与快捷方式清理及 `%LOCALAPPDATA%\ZhangdengV2\profile` 完整保留。 | 干净标准用户 Windows 11 账户/VM，无管理员权限，不触碰真实生产用户数据。 |
| **P0** | **NAT-02** | DEF-14 迁移 GUI（修复 `DCR01-DEF14-01` 后） | 通过已安装的 `MigrationWizard.exe`（非源码）用含激活态目录/权限授权的合成 V1 档案完成：手动选择来源→只读预览（确认零个人正文泄漏）→取消（目标不存在）→二次预览→错误短语拒→精确短语+勾选+二次确认→迁移成功→验证 V2 库 `PRAGMA quick_check=ok` 且全表激活授权为 0、V1 源 SHA-256 不变→二次运行迁移确认拒覆盖。 | 隔离临时合成 V1 档案，严禁读取真实私人资料。 |
| **P1** | **NAT-03** | DEF-08 符号链接专项 | 在具备 `SeCreateSymbolicLinkPrivilege` 的独立隔离测试机（非当前受限宿主）完成 7/7 真实文件/目录符号链接拦截矩阵（搜索、重命名预览、私人资料正文 `OpenFileById`）。 | 独立授权测试机，禁止在当前宿主提权或改策略。 |
| **P1** | **NAT-04** | DEF-08 旧版 Windows & 文件系统矩阵 | 在合法旧版 Windows（如 Win10 1809/1903/22H2）实机/VM 核验 `NtCreateFile`、`OBJ_DONT_REPARSE`、`FILE_OPEN_REPARSE_POINT` 兼容拒绝重解析点及 `OpenFileById(ExtendedFileIdType)`；在存在真实 ReFS / FAT32 / exFAT / 可移动卷的测试机上补齐文件系统能力矩阵。 | 合法旧版 Windows VM + 专用测试盘，禁止格式化工作机。 |
| **P1** | **NAT-05** | DEF-08 纯 GUI 多选与预览（`REVIEW-FIX01` Task C） | 在真实正式模式可见 Windows 窗口中，通过纯 Windows UIA / SendInput / 物理键鼠（严禁 API 补位）完成文件搜索、多选复选框、点击生成重命名预览、查看冲突、取消预览、撤权后界面即时刷新与搜索禁用，并核验 `FILE-CORE03` 无任何执行入口。 | 可见 Windows 11 桌面，隔离 `%LOCALAPPDATA%`。 |
| **P1** | **NAT-06** | DEF-09 / DEF-13 全部工具、首页与设置原生验收（修复 `DCR01-DEF09-01/02` 后） | 真实无参启动正式模式，打开首页（点击四次元口袋确认跳转 `device`、核验冷启历史加载与双摘要分离）、打开全部工具（核验 43 项中 0 项误报 `unknown`，含 `#43` 与 3 项设备历史、动态授权/撤权即时变化）、打开设置页核验三项实时服务状态；再以 `--demo-shell` 启动核验 `#22` 与演示模式隔离。 | 可见 Windows 11 桌面，隔离 `%LOCALAPPDATA%`。 |
| **P1** | **NAT-07** | DEF-10 / DEF-14 自动化、工作流与目录工作空间原生闭环 | 在隔离正式模式中构造真实待确认工作空间计划与真实待审批跨模块工作流（含已登记授权目录），从 `#33`/`#35` 入口进入，以真实键鼠完成待审批拒绝/批准确认、目录撤权拦截与复权恢复、日期日历与星期多选交互（含 900×650 与 1366×768 布局与中文 IME 输入）。 | 隔离正式模式 + 合成无害目标，不启动真实外部程序。 |
| **P2** | **NAT-08** | DEF-11 / DEF-12 窗口尺寸启动与情境脏草稿跨页关窗 | 独立以 `--dev-window-size 1366x768` 启动正式模式确认进入 Product 档案且窗口精确缩放；在协调页编辑情境卡草稿后切至首页点击窗口关闭按钮 `X`，验证关闭拦截、保留草稿、返回清脏后正常退出且无残留进程。 | 可见 Windows 11 桌面，隔离 `%LOCALAPPDATA%`。 |
| **P2** | **NAT-09** | 历史 `PLAN-VAL-01~05` / `FUNC-23` / `FUNC-43` / `D-UAT02-02` | 真实无害 `.exe` 登记与多工作空间启动重启恢复；真实桌面窗口枚举与 `SetForegroundWindow`（`REALUSE05`）；100%/125%/150% DPI、1920×1080、原生中文 IME、Windows 讲述人（Narrator）、物理人工滚轮与 `DeviceMonitor` 关窗实机复验（`D-UAT02-02`）。 | 专用多 DPI / 无障碍 Windows 真机环境。 |
