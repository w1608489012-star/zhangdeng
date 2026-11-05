# ZD-UI-UNIFY02｜设备监测页面统一验收记录

## 版本与范围

- PR：[#35（Draft）](https://github.com/w1608489012-star/zhangdeng/pull/35)，分支 `zd-ux-fix01`，base `zd-ui-copy01`。
- 修改前产品基线：`880ce3c500bdf11b1c55002da44e2430c2eec457`。
- 本轮产品源码：`029b11a06de757bf4e7c68e4dde7ca5b99703526`。
- 产品代码只改 `src/super_brain/app.py`，并新增 `tests/test_zd_ui_unify02_device_family.py`。
- 限定三个既有窗口：设备档案中心、历史趋势分析、故障与健康记录。没有新增页面或业务功能。

## 结果概览

三页现在沿用 S1 页面标题、说明文字、卡片表面、间距和浅深主题令牌；原生 Tk `Text` / `Listbox` 也使用 S1 字体、文字、选中和焦点颜色。档案页和记录详情可滚动，列表提供双向滚动，窄窗口下不会要求用户缩小字体。空数据仍显示真实空态，示例数据在截图内标为合成内容。

没有修改采样、统计、存储、权限、数据库结构、人工记录或确认回调。窗口仍复用既有 `_open_simple_window` / `_close_simple_window` 生命周期。

## 页面差异

| 页面 | 基线中的问题 | 本轮调整 | 业务与数据边界 |
|---|---|---|---|
| 设备档案中心 | 档案和历史共用大型无分区文本框；补录表单四列拥挤，底部内容在常用尺寸下难以到达。 | 以 S1 卡片分组“设备信息与历史”、人工补录、第三方诊断；档案/诊断文本提供滚动条；补录字段改为两列；页面增加纵向滚动，滚轮在非文本编辑控件上滚动页面。 | 原自动采集/人工来源、记录时间、刷新与保存回调保持不变；没有合成真实设备读数。 |
| 历史趋势分析 | 状态与摘要缺少一致分组，长中文说明及空数据阅读不够明确。 | 分为“数据状态”和“历史趋势摘要”两个 S1 卡片；文本自动换行并可滚动；刷新使用原有趋势摘要服务和主按钮样式。 | 0 个样本仍显示“暂无有效采样”，不以 0 代替缺失数据；统计口径未改。 |
| 故障与健康记录 | 左侧记录列表和右侧详情缺少视觉分区与滚动能力，长来源/说明不便阅读。 | 左右区域改用 S1 卡片；列表增加水平、垂直滚动，详情增加垂直滚动；新建人工记录为主按钮，其他操作保留；刷新保留所选记录及两个视区。 | 创建、添加处理记录、确认问题、解决记录仍走原回调和确认流程；测试使用拒绝执行写操作的合成服务。 |

## 真实 Tk 截图

截图由 Windows Tk 程序实际创建的目标 `Toplevel` HWND 捕获（`GetWindowDC/BitBlt/GetDIBits`），没有读取整桌面。所有数据来自内存合成夹具；没有打开真实数据库、调用硬件采样或执行写操作。每张 PNG 的 SHA-256、源码 SHA 和窗口元数据见 `screenshot-manifest-before.json` 与 `screenshot-manifest-after.json`。

| 页面 / 主题 / 状态 | 修改前（产品 SHA `880ce3c…`） | 修改后（产品 SHA `029b11a…`） |
|---|---|---|
| 档案 · 浅色 · 空数据 | [截图](screenshots/before/profile-light-empty.png) | [截图](screenshots/after/profile-light-empty.png) |
| 档案 · 浅色 · 合成长内容 | [截图](screenshots/before/profile-light-dense.png) | [截图](screenshots/after/profile-light-dense.png) |
| 档案 · 深色 · 空数据 | [截图](screenshots/before/profile-dark-empty.png) | [截图](screenshots/after/profile-dark-empty.png) |
| 档案 · 深色 · 合成长内容 | [截图](screenshots/before/profile-dark-dense.png) | [截图](screenshots/after/profile-dark-dense.png) |
| 趋势 · 浅色 · 空数据 | [截图](screenshots/before/trends-light-empty.png) | [截图](screenshots/after/trends-light-empty.png) |
| 趋势 · 浅色 · 合成摘要 | [截图](screenshots/before/trends-light-dense.png) | [截图](screenshots/after/trends-light-dense.png) |
| 趋势 · 深色 · 空数据 | [截图](screenshots/before/trends-dark-empty.png) | [截图](screenshots/after/trends-dark-empty.png) |
| 趋势 · 深色 · 合成摘要 | [截图](screenshots/before/trends-dark-dense.png) | [截图](screenshots/after/trends-dark-dense.png) |
| 健康记录 · 浅色 · 空数据 | [截图](screenshots/before/health-light-empty.png) | [截图](screenshots/after/health-light-empty.png) |
| 健康记录 · 浅色 · 多记录 | [截图](screenshots/before/health-light-dense.png) | [截图](screenshots/after/health-light-dense.png) |
| 健康记录 · 深色 · 空数据 | [截图](screenshots/before/health-dark-empty.png) | [截图](screenshots/after/health-dark-empty.png) |
| 健康记录 · 深色 · 多记录 | [截图](screenshots/before/health-dark-dense.png) | [紧凑版 820×590](screenshots/after/health-dark-dense-compact.png) |

捕获环境为 Windows 11 build `10.0.26300`、Python `3.12.4`、Tk `8.6`、Microsoft YaHei UI、桌面坐标 `1536×864`。标准窗口约 `900×650–700`；另有 `820×590` 紧凑健康记录窗口。Tk scaling 为 `1.3346469`，`GetDpiForWindow` 返回 `96`；这两项不能可靠推导 Windows 显示缩放百分比，故 100%/125%/150% 物理 DPI 验收为 **UNKNOWN**。

## 字体与对比

页面正文和原生文本控件使用 `Microsoft YaHei UI` / 11 pt 令牌；辅助说明、分区标题、页面标题继续复用现有 S1 令牌。`contrast_audit` 的浅色、深色两套令牌各 21 项均通过：4.5:1 文本类检查的最低对比度分别为 **5.09:1** 与 **7.03:1**；3:1 边界/焦点类检查最低分别为 **3.01:1** 与 **4.16:1**。这证明 S1 令牌配色达标，不替代目标机器上的字体栅格、真实显示缩放或视力可读性验收。

## 回归证据

- 定向命令：`$env:PYTHONPATH='src'; python -m pytest -q -rs tests/test_zd_ui_unify02_device_family.py tests/test_zd_ui_s1_theme.py`
- 结果：**27 passed / 1 skipped / 0 failed**。跳过项是既有主题测试在本机重复初始化 Tk 时，Anaconda Tcl/Tk 找不到 `init.tcl` 的环境限制；本轮新增的 4 个真实 Tk 定向测试全部通过。
- 独立新增测试：`python -m pytest -q -rs tests/test_zd_ui_unify02_device_family.py` → **4 passed / 0 failed**。
- 编译：`python -m compileall -q src tests` → **PASS**。
- 覆盖窗口复用、关闭后焦点回到应用根窗口（或窗口管理器未返回 Tk 焦点）、重新打开、原生控件浅深主题、记录选择和滚动位置保留、档案空态/长内容及滚动、趋势空态和真实样本计数显示。写操作桩若被调用会立即失败。
- **没有对本轮新 SHA 运行 Windows 全量 CI**；PR 描述中已有的 Windows 全量结果对应旧 SHA，不作为本轮通过证据。

## 剩余风险与回退

- Windows 11 标准账户 Zhangdeng-UAT、Windows 100%/125%/150% 实际显示缩放、目标机键盘/鼠标交互及设备真实记录均未验收（**UNKNOWN**）。
- 深色和浅色的 Tk 实际渲染已捕获，但产品负责人最终视觉裁定尚未完成；截图是合成数据，不代表硬件状态。
- 回退只需在 PR 分支撤销本轮对 `app.py` 与新增测试的提交；证据文件为独立文档/图片，不参与运行路径。本轮没有构建 EXE、合并或发布。

**交审结论：代码与合成 Tk 定向验证通过；视觉方向等待产品负责人审核；目标 Windows 标准账户和 DPI 验收仍未完成。**
