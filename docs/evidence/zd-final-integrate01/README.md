# ZD-FINAL-INTEGRATE01｜集中整改与内部验收

## 版本与结论

- 产品代码提交：[`c5f1d41d60b110c3a2f350b399b91e76c68c03bd`](https://github.com/w1608489012-star/zhangdeng/commit/c5f1d41d60b110c3a2f350b399b91e76c68c03bd)
- PR：[#35（Draft）](https://github.com/w1608489012-star/zhangdeng/pull/35)，base `zd-ui-copy01@05757caca69c8e86ced627250c488fac116b4138`
- Windows 全量 CI：[`Run 41627824066`](https://github.com/w1608489012-star/zhangdeng/actions/runs/41627824066)，实际校验 `PRODUCT_SHA=c5f1d41d60b110c3a2f350b399b91e76c68c03bd`
- CI 结果：编译 PASS；文件操作专项 38 passed；全量 744 passed / 6 skipped / 0 failed。

**建议：可以进入隔离候审包和产品负责人 Windows 11 验收准备；不建议直接发布。** 目标账户原生重命名、真实 DPI 行为、真实硬件与外部应用操作仍须在独立标准用户环境验证。

## 本轮改动

- 工作空间将选择、编辑保存、预览确认分为清楚步骤；未选择已有工作空间时，复制、启停、删除、预览和收藏等后续操作显示为不可用，新建入口仍可用。业务与授权回调未更改。
- 文件工具将尺寸和修改时间筛选收纳在默认折叠的“更多筛选条件”中；授权目录、名称/扩展名筛选、搜索与重命名预览仍可见。折叠后保留输入值。
- 工作流中心按“配置并保存 → 预览 → 审批 → 执行记录”排列，待确认区前置；只调整页面与控件样式。
- 设置卡片增加留白并弱化说明文字。
- 设备趋势在没有样本时显示明确空态，不再以 0 代替缺失数据。
- 修改范围：5 个 Tk 界面模块和 3 个定向测试文件。未修改权限服务、文件执行安全、SQLite schema、用户数据路径或外部执行授权；未恢复 AI。

## 自动化证据

- Windows 11 Codex 隔离环境、合成数据：相关回归模块 **289 passed / 4 skipped / 0 failed**。跳过原因：两个额外 Tk 初始化遇到本机 Anaconda Tcl 文件缺失；POSIX 专属 FIFO 测试；当前环境无法创建符号链接。断言未删除或放宽。
- Windows Server 2022 / Python 3.13.17、精确产品 SHA：`tests/test_v03b.py` **38 passed**；全量 **744 passed / 6 skipped / 0 failed**；编译步骤通过。六个跳过均为 Linux/POSIX 专属、当前平台时区限制或另行保留的 Windows 11 真机专项。
- 真实操作系统窗口、外部程序、硬件采样和真实用户数据均未用于本轮自动化。

## 真实 Tk 截图

- [界面覆盖矩阵](ui-coverage-matrix.md)
- [非 AI 功能矩阵](non-ai-functional-matrix.md)
- [截图来源与校验清单](capture-manifest.json)；PNG 校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)
- 本次由真实 Tk/ttk 程序捕获 31 个页面/主题窗口、5 个 900×650 窗口状态及 1 个取消确认框；全部 37 张均有精确源码 SHA 和像素尺寸记录。
- 当前显示器缩放 API 只读报告 125%，但截图窗口的 `GetDpiForWindow` 报告 96 DPI，Tk scaling 为 1.3346469622。这个差异意味着本次截图**不能证明 125% 高 DPI 渲染正确**；100%、150% 和 1920×1080 未测试。
- 截图只包含本进程拥有的 Tk 窗口客户区；使用独立临时 `LocalStore`、配置与偏好。截图过程中停用了硬件采样、操作系统窗口枚举及外部程序启动。

## 剩余项

- `Zhangdeng-UAT` 普通标准用户：Windows 11 原生安全重命名、原七项回归、短路径别名及真实撤权行为仍为 **NOT VERIFIED**。沿用 [现有 SOP](../zd-final-uat-prep01/windows11-rename-sop.md)，不从 AppContainer 或 Windows Server 结果推断通过。
- 100%/150% 系统 DPI、真正目标 EXE 的 DPI awareness 和 1920×1080：**NOT VERIFIED**。
- 真实设备监测启停与硬件样本、窗口切换、外部应用启动、真实文件授权/撤销：本轮只做合成/服务级验证，目标账户流程为 **PARTIAL / NOT VERIFIED**。
- 次要页仍保留已有表格/分栏布局；截图显示这些页面使用同一组字体、配色与控件令牌，但页面级密度和交互反馈未全部实机逐项验证。小型 UX 维护项不阻塞候审，不在本轮扩大重构。

