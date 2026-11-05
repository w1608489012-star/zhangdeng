# ZD-UI-UNIFY01 — 工作空间样板交审

## 结果摘要

- PR #35 仍为 Draft，未合并、未发布；施工分支 `zd-ux-fix01`。
- 工作空间产品代码与回归测试提交：`31fd1909481f766ed0714fbc1ba520a079927e45`。其父提交 `530766a6266f70a4ae628de795b1c21617434206` 包含本轮产品代码，后续提交仅补充真实 Tk 焦点回归。
- 本轮只改工作空间窗口及应用退出前的未保存草稿确认；首页、数据库、权限服务和执行服务未改。
- 定向回归与编译通过。没有对新 SHA 运行 Windows 全量 Actions；旧 SHA 的全量 CI 不作为本轮证明。

## 结构与交互改动

| 区域 | 修改 | 原有业务映射 |
|---|---|---|
| 页头 | 窗口标题统一为“掌灯 · 工作空间”；保留工作空间页标题、操作步骤和权限说明，压缩重复的顶部说明 | 原 `AutomationCenterWindow` 独立 `Toplevel`，三个 Notebook 标签不变 |
| 选择区 | 长工作空间名称可横向查看；无配置时保留简洁空态 | 选择仍由原工作空间列表和 `WorkspaceService` 提供 |
| 编辑区 | 名称、说明改为上下排列的全宽输入行；目标列表增加横向滚动 | 新建、复制、编辑、排序、保存仍连接原回调 |
| 预览与记录 | 运行结果表增加横向滚动；空状态压缩后在 820×620 内完整显示；预览正文随主题使用输入控件颜色并支持滚动 | “预览计划并启动”仍先显示原预览确认；截图没有按确认，也未执行目标 |
| 草稿保护 | 切换、新建、复制、启停、删除、关闭和应用退出前检查未保存草稿；取消确认保留草稿与原选中项；保存后更新基线快照 | 不改变原权限复核或用户确认流程；删除配置仍保留既有确认 |
| 返回 | 记录打开前焦点控件；手动关闭后用 `after_idle` 恢复该控件，失效时回退到父窗口 | 没有更换独立窗口架构或导航入口 |

“常用入口”“剪贴板文本”仍为原有两个标签页，本轮仅沿用既有共享样式，没有重写其内部业务界面。

## 真实 Tk 视觉证据

“修改前”截取自产品基线 `b4c7967c029375d70e9ae0e9ebb55c77ff1775db`；“修改后”截取自产品代码与测试提交 `31fd1909481f766ed0714fbc1ba520a079927e45`。图像为实际 Tk/ttk 控件绘制，不是概念图。测试数据为合成工作空间、合成目标与未知设备状态。

捕获程序只使用 Win32 `BitBlt` 读取指定 Tk 窗口客户区，不读取桌面或其他应用。测试用假 Store/WorkspaceService；未访问 SQLite、文件目录、剪贴板或真实应用；没有调用保存、删除、启动、预览确认、授权或剪贴板回调。

| 场景 | 修改前 | 修改后 |
|---|---|---|
| 1040×760 浅色空态 | [查看](screenshots/workspace-before-light-1040x760-empty.png) | [查看](screenshots/workspace-after-light-1040x760-empty.png) |
| 1040×760 浅色长中文数据 | [查看](screenshots/workspace-before-light-1040x760-long.png) | [查看](screenshots/workspace-after-light-1040x760-long.png) |
| 1040×760 深色长中文数据 | [查看](screenshots/workspace-before-dark-1040x760-long.png) | [查看](screenshots/workspace-after-dark-1040x760-long.png) |
| 820×620 紧凑窗口 | [查看](screenshots/workspace-before-compact-820x620-long.png) | [查看](screenshots/workspace-after-compact-820x620-long.png) |
| 820×580 预览确认（只展示，不确认） | [查看](screenshots/workspace-before-preview-820x580-preview.png) | [浅色](screenshots/workspace-after-preview-820x580-preview.png) · [深色](screenshots/workspace-after-dark-preview-820x580-preview.png) |

### 观察到的差异

- 页头从重复的长说明和流程文字，收敛为页面标题、必要说明及一条步骤提示。
- 名称/说明不再争用同一行宽度；长列表内容由横向滚动查看，不通过缩小字号处理。
- 紧凑窗口的最近执行空态改为完整短句，截图中状态栏和空态均可见。
- 深色预览正文不再使用默认白底；确认和取消按钮仍清楚可辨。
- 保留编辑页需要的左右分区和原生 Notebook；没有复制首页布局，也未增加装饰性边框。

### 截图环境

- Windows 11 build `10.0.26300`；Python `3.12.4` x64；Tk `8.6.14`。
- 实际 Tk 字体回退为 `Microsoft YaHei UI`。
- 屏幕捕获像素为 `1536×864`；工作空间客户区为 `1040×760` 或 `820×620`；预览窗口客户区 `820×580`。
- `GetDpiForWindow=96`，Tk scaling `1.33464696223317`。Windows 设置中的缩放百分比没有独立读取；因此物理 100%/125%/150% DPI 验收均为 **UNKNOWN**。
- 未在 `1366×768` 显示器桌面上实测；本机物理桌面为 `1536×864`。截图仅显示应用客户区，不含系统标题栏。
- 每张图的源码 SHA、环境、窗口尺寸、主题、数据来源和 PNG SHA-256 见 `capture-manifest-before.json` 与 `capture-manifest-after.json`。

## 测试证据

产品代码与测试提交 `31fd1909481f766ed0714fbc1ba520a079927e45` 的本地 Windows 11 结果：

```text
$env:PYTHONPATH='src'; python -m pytest tests\test_zd_ui_unify01_workspace_pilot.py -q
7 passed

$env:PYTHONPATH='src'; python -m pytest tests\test_ui_close01_regressions.py -q -k workspace
18 passed, 31 deselected

$env:PYTHONPATH='src'; python -m pytest tests\test_zd_ux_fix01_visual_hierarchy.py -q -k workspace
1 passed, 5 deselected

$env:PYTHONPATH='src'; python -m pytest tests\test_zd_ui_s1_theme.py -q -k "palette_has_complete_hex_tokens_and_required_contrast or light_theme_uses_approved_cloud_blue_direction_with_contrast_safe_interaction"
3 passed, 21 deselected

python -m compileall -q src\super_brain\automation_gui.py src\super_brain\app.py tests\test_zd_ui_unify01_workspace_pilot.py
PASS
```

新增测试包含实际 Tk 820×620 布局与空态可见性、真实 Tk 父窗口焦点返回、草稿切换/关闭取消与应用退出取消。另以合成状态验证确认切换后载入已保存数据。权限服务、数据库 schema、真实任务和真实数据未触及。

## 设计映射与回退

- **模型**：保留独立编辑窗口与三标签页；左右选择/编辑结构不变，返回焦点有定向回归。
- **材质**：复用现有 S1 共享字体及浅/深语义令牌；完整色彩对比度仍以既有 S1 定向测试为依据，不在本轮另换色。
- **灯光**：保存按钮仍为编辑区主操作，预览确认位于下一步；删除维持原确认。提示采用正常正文对比度。
- **渲染**：真实 Win11 Tk 客户区截图覆盖浅/深、空态/合成长文本、紧凑尺寸和预览确认；显示器物理缩放档位及标准账户 UAT 未验证。

回退：撤销本轮产品提交 `530766a6266f70a4ae628de795b1c21617434206` 及测试提交 `31fd1909481f766ed0714fbc1ba520a079927e45`，即可回到其父版本 `2a338f34ad8efe4e6bad099b96dc55016e83f633`。证据目录可单独保留或随审查归档；无数据迁移或恢复操作。

## 剩余限制

- Windows Server 2022 全量 Actions 尚未对新源码 SHA 运行；旧 `736 passed / 6 skipped` 只对应旧 SHA。
- Windows 真实显示缩放档位、1366×768 宿主桌面、标准用户真实操作与完整三标签页逐项验收为 **UNKNOWN**。
- 本轮交互测试与截图由 Codex 可用的 Windows 11 桌面会话执行；没有核验当前账户是否标准用户，不能替代 `Zhangdeng-UAT` 验收。
- 本次没有启动真实工作空间任务；业务执行与权限安全仅由代码复用和既有定向回归覆盖。
- 其余二级页面没有纳入本试点，也不得据此宣称全站统一完成。
