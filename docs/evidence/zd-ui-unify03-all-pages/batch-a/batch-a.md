# ZD-UI-UNIFY03-ALL-PAGES｜批次 A：导航与快速命令

## 批次状态

- PR #35：Draft / open / unmerged
- 基线产品源码：`029b11a06de757bf4e7c68e4dde7ca5b99703526`
- 本批产品代码提交：`9809f7c18621e3ec434c110bc02edab916ee2ada`
- 本批代码提交链：
  - 快速命令布局：`0e7331a7d2647ea675cf1a39ea3ffa5b1c78e2a7`
  - 功能导航布局：`a0e103017b377825df083168db38059051ea6e1e`
  - 快速命令路由断言同步：`bcb7f2a67ac68bc485945894b47cd2f9e87934c0`
  - 新增真实 Tk 布局回归：`9809f7c18621e3ec434c110bc02edab916ee2ada`

## 本批修改

1. **快速命令中心**
   - 限制结果表初始高度并保留清楚的原生垂直滚动条。
   - 将当前选择说明和计数/操作区固定在结果表之外；最小 680×460 时主要操作与关闭仍完整可见。
   - 窗口缩窄时标题、说明、选择详情与计数自动换行。
   - “打开 / 进入预览”沿用现有回调并应用主操作样式。
   - 未触发打开、收藏、外部程序、文件或工作空间操作。

2. **功能导航**
   - 调整默认左右分栏比例，使 760×500 和 900×620 下功能与状态列可见。
   - 为较长功能名称保留横向原生滚动条；选择状态在窗口尺寸变化后保留。
   - 操作回调在测试中设置为拒绝执行，诊断执行器返回未完成 Future，没有运行诊断或打开业务功能。

3. **测试维护**
   - 同步一条历史快捷命令文字断言：产品当前真实入口是搜索命令入口并带 Ctrl+K，旧断言仍查找已替换的旧标题。
   - 新增快速命令和导航的真实 Tk 紧凑尺寸回归，未放宽安全断言。

## 截图与环境

所有截图均为实际运行的 Windows Tk 窗口，使用目标 Toplevel 的窗口 DC 捕获，不是桌面截图或概念图。截图使用合成内存数据、空状态；测试操作回调拒绝执行。

- Windows 11 build 26300；Python 3.12.4；Tk 8.6。
- 屏幕 1536×864；窗口 DPI API 返回 96；Tk scaling 为 1.3346469622。
- **Windows 物理显示缩放比例 UNKNOWN**：没有读取系统显示设置，Tk scaling 不等于物理 DPI 比例。

前测截图对应基线 SHA `029b11a...`，后测截图对应产品代码 SHA `9809f7c...`。每张图的分辨率、主题、Tk/Windows 信息、数据来源、捕获方式及 PNG SHA-256 见同目录 JSON 清单。

### 快速命令中心

- 前测：`../screenshots/batch-a/before/quick-commands-light.png`、`quick-commands-dark.png`
- 后测：`../screenshots/batch-a/after/quick-commands-light.png`、`quick-commands-dark.png`
- 紧凑 680×460 后测：`../screenshots/batch-a/after/quick-commands-light-compact.png`、`../screenshots/batch-a/after/quick-commands-dark-compact.png`

### 功能导航

- 前测：`../screenshots/batch-a/before/navigation-light.png`、`navigation-dark.png`
- 后测：`../screenshots/batch-a/after/navigation-light.png`、`navigation-dark.png`
- 紧凑 760×500 后测：`../screenshots/batch-a/after/navigation-light-compact.png`、`../screenshots/batch-a/after/navigation-dark-compact.png`

设置、快速控制、诊断与本地洞察也已采集浅/深色代表截图，作为未修改窗口的批次检查记录；这些窗口不属于本批代码改动。

## 回归证据

命令：

```powershell
$env:PYTHONPATH='D:\codex\zd-ui-unify03-all-pages-exact\src'
python -B -m pytest -q -rs --tb=short tests\test_sb005b_quick_commands.py tests\test_sb005e_navigation.py tests\test_zd_ui_unify03_all_pages.py tests\test_zd_ui_unify01_workspace_pilot.py tests\test_zd_ui_unify02_device_family.py tests\test_zd_ui_s1_theme.py
python -m compileall -q src tests
```

结果：**75 passed / 1 skipped / 0 failed；compileall PASS。**

唯一跳过来自本机 Anaconda Tk 测试夹具无法从其预期目录加载 `tk.tcl` 的平台初始化问题。它不是 PASS；本批真实 Tk 窗口截图仍已从当前可用运行时成功捕获。完整原始日志见 `targeted-tests.txt` 和 `compileall.txt`。

## 回退

回退本批生产布局只需撤销 `0e7331a` 与 `a0e1030` 两个提交；测试断言/新增测试分别由 `bcb7f2a` 与 `9809f7c` 回退。截图及报告提交可独立移除。无需数据库迁移、用户配置变更或数据回退。

## 本批覆盖边界

设置、导航、快速命令、快速控制、诊断及本地洞察已取得浅/深色真实窗口截图；导航与快速命令另有紧凑窗口截图。尚未在本批覆盖技能/应用/权限/任务页、文件工具、自动化规则、工作流、运行窗口、场景、个人资料、个人技能及其对话框；这些将在后续风险分组中继续，不能以本批报告宣称全站完成。