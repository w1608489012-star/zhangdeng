# SB-009A-UI01 候审提交

## 基线与范围

- 父版：`SuperBrain_SB008B_G6A_Source.zip`
- 父版 SHA-256：`fcd220f70d3348838f3e4ebd4db80ad0d88b8a6b699dbed98cf5f6aaeef0cc22`，本次施工前再次核对一致。
- 数据库：主库 schema v12、私人资料库 v3、个人技能模板 JSON v1；未变更 schema、未添加迁移。
- 本批：SB-009A-UI01 主控制台与只读设置中心。没有启动 UI-02、UI-03、AI-CORE 或 G6B。

## 交付变化

- 调整 Tk 主窗口为统一工作台：保留 Ctrl+K、功能导航和既有模块，新增常用入口、实时采样状态、诊断提醒、AI/主动建议/勿扰/待确认概况。
- 新增 `control_center.py`：纯本地静态设置目录、中文/NFKC 搜索、实时状态格式化和采样时效判断。
- 新增 `settings_gui.py`：九类可导航设置页和最多 30 项设置搜索；未接入设置明确禁用。
- 扩展 `LocalStore.read_only_ui_status()`：使用一次 query-only SQLite 连接，在 300 ms busy timeout 下聚合必要状态；只返回版本、数量、开关和技能 ID/启用状态。
- 扩展 G5 本机 AI 面板的内存草稿预填与状态回调。预填不会启用本机服务、创建预览、发送文本或保存正文。
- 新增 11 项 UI-01 单元/集成测试与可复现模块导入测量脚本。
- 逐文件差异见 `test-results/SB-009A-UI01-file-diff.txt`；模块路由与状态来源见 `docs/SB-009A-UI01-MODULE-MAP.md`。

## 自检结果

- 完整源码测试：569 passed。根据父版锁定的 G6A 基线，其中原有 558 项全部通过，本批新增 11 项全部通过。
- G3 私人资料权限独立回归：1 passed。
- `compileall`：PASS。
- 主数据库 schema：v12，兼容测试通过；没有数据库迁移。
- Python：3.12.14；执行环境：Linux；无 `$DISPLAY`。
- 新增设置搜索仅匹配静态内置目录；没有文件遍历、窗口枚举、剪贴板访问或网络请求。
- 模块导入耗时及搜索目录测量见 `test-results/SB-009A-UI01-import-measurement.txt`。这仅代表本开发环境的 Python 测量，不代表 Windows 实机性能。

## 未验证项与限制

- Windows 11 实机测试：NOT RUN。
- Tk 图形界面启动、真实 DPI、可操作截图：NOT RUN。当前容器没有图形显示器，`tk.Tk()` 报 `TclError: no display name and no $DISPLAY environment variable`。
- 目标 HP 机器上的真实硬件采集、断网运行及 CPU/内存占用：NOT RUN；按总控安排留给最终 Windows 验收。
- 主界面提供的是受控草稿入口，不具备 AI 自主判断、意图规划或自动任务执行能力。AI 服务仍为 G5 可选本机手动流程，默认关闭；确定性快速命令仍可单独打开。
- 设置骨架不写入新偏好。主题、资源预算、字号密度、自主等级、面板布局、自动恢复等尚无已实现 API 的项目保持禁用。
- 在真实 Windows 下的键盘焦点、无障碍树、高 DPI 与低分辨率布局需实机复核。

## 交付状态

源码 ZIP 与 SHA-256 sidecar 单独随本提交提供。Cloud 自检完成，现提交总控独立复验；本文件不代表总控 PASS。
