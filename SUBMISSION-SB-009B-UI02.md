# SB-009B-UI02 候审提交说明

**状态：** 已完成本批实现和开发环境自检，提交总控独立复验；不代表总控 PASS。  
**基线：** SB-009A-UI01，SHA-256 `dd89f27c1b1a1831cbed3cc07155de72ecdce543d4096f0eca268f0aba2587d9`。  
**本批工程：** `/workspace/super-brain-ui02`，从 UI-01 候审源码另行建立，未改动 UI-01 目录。

## 交付内容

- 完整源码：`SuperBrain_SB009B_UI02_Candidate.zip`。
- SHA-256：见同名 `.sha256` 文件。
- 技术说明：[`docs/SB-009B-UI02.md`](docs/SB-009B-UI02.md)。
- 测试报告：[`TEST-RESULTS-SB-009B-UI02.md`](TEST-RESULTS-SB-009B-UI02.md)。
- UI 偏好格式：版本 1，严格 JSON 字段白名单，4096 字节上限，安全同目录原子写入；不升级 SQLite。
- Windows 构建脚本：`build_windows.ps1` 已配置 ICO 和本地品牌素材打包参数。本批未执行 Windows 构建。

## 变更摘要

- 增加真实的按需快速控制面板、AI/暂停/勿扰/待确认/设备采样状态、六个静态快捷入口、刷新和应用内快捷键。
- 将暂停与勿扰接到既有 `ScenarioAdviceService.set_global()`，保存后从 SQLite 回读核验；主界面、设置页和情境窗口使用既有状态数据同步。
- 在九类设置中提供暂停、勿扰、手动 AI 窗口、主题、密度、快捷入口编辑和只影响 UI 偏好的恢复默认操作；未接入 API 的设置仍显示未接入。
- 增加独立 `ui_preferences.py`、`quick_control_gui.py`、`brand_assets.py` 和掌灯静态素材。AI 仍默认关闭，面板入口不启用、不选模型、不发送。
- 将显示品牌更新为“掌灯”，保留 `super_brain` 包名、`SuperBrain` 用户数据目录、SQLite schema v12 和单实例互斥机制。
- 主界面停止监测或样本过期时，将最近 CPU、频率、内存和供电标记为“最近样本（非实时）”。
- 未改动 `storage.py` 或数据库迁移；没有新增第三方运行依赖、网络、后台线程、监控器、托盘服务或全局快捷键。

## 基线差异

修改 `README.md`、`build_windows.ps1`、`pyproject.toml` 和 UI / 状态投影相关源码。新增三个 UI 模块、8 个品牌素材、UI-02 测试、技术说明和导入测量脚本。

UI-01 的设置目录测试有一条占位断言从“主题尚未接入”更新为“受限主题控件已接入”；原测试仍保留。schema、存储、迁移、技能权限、任务执行和单实例模块未改。

## 验证状态

- 完整测试：587 passed。
- 源码 ZIP 解包后完整测试：587 passed；解包后 G3 独立权限回归：1 passed。
- G3 独立权限回归：1 passed。
- compileall：通过。
- 导入和本地偏好解析有界测量：见测试报告。
- GUI：当前 Linux 环境没有 `$DISPLAY` / Xvfb，未运行 Tk 窗口或截图。
- Windows 11、真实 GUI、断网、PyInstaller 和目标设备性能：未验证，留待统一实机验收。

本批交付后停止施工，不启动 UI-03、AI-CORE 或 G6B。
