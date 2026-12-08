# 交付物 1：全产品工程语言专项排查总报告

## 一、排查基线与只读边界确认

- **受审仓库**：`D:/codex/zhangdeng-final-batch05-layout-redesign-implement01`
- **Branch**：`v2-final-batch05-layout-redesign-implement01`
- **Product Commit**：`9d6f9efadc4e5e02592fdd4b50505859f713f877`（Product Tree `93db55106f6ba692559bb86539a89f0a1d5e1c0b`，App Tree `17f51e248a34fc5b26f5dee6d63010f41efd964a`）
- **Evidence HEAD**：`c500b0dda19ba40af832a15f09e25606546c5c76`（App Tree 零变更，工作树洁净，`git diff --check` 零告警）
- **上一阶段归档核验**：`REVIEW03` 归档 `15/15` 文件 SHA-256 全部匹配，`SHA256SUMS.txt` 自身 SHA-256 为 `1e6f42d368a31a51b218a3326605fcb57284d3c1721589bc01e71d50d2f99cb3`（PASS）。
- **边界遵守**：全程只读审查，未修改任何源码、正式测试、Pin、runner、安全插件或数据库 schema；未运行正式 pytest、`EE01` 或 `static_only`；未接触真实个人资料；维持 `FILE-CORE03 LOCKED`、`DEF-08 PARTIAL` 与 44 项业务评级原状。

---

## 二、排查方法与双维度全产品覆盖统计

本轮严格遵循令书第五节要求，采用 **静态 AST / 字符串数据流追踪 + 真实 PySide6 6.8.3 / Qt 6.8.3 正式装配离屏渲染抓取** 双轨交叉验证，绝不依赖单一关键词搜索：

| 资产层 | 扫描总文件数 | 含工程/开发残留文件数 | 静态命中条数 | 典型传递链与验证方式 |
|---|---|---|---|---|
| QML / JS 界面层（`v2/app/qml/**`） | `57` | `23` | `238` | 静态逐行字面量解析 + Qt 6.8.3 24 路由/子面板 & 42 弹窗对象实测渲染 |
| V2 Python 产品层（`v2/app/**/*.py`，不含测试） | `71` | `52` | `1082` | Python AST（自动剔除 docstring/SQL/debug 日志）+ Qt 6.8.3 23 个 Bridge 实测属性抓取 |
| V1 后端服务层（`src/super_brain/**/*.py`） | `63` | `30` | `114` | Python AST 追踪 `raise ...Error` 与返回消息穿透至前端状态条路径 |
| 独立迁移向导 GUI（`v2/tools/migrate_profile_gui.py`） | `1` | `1` | 全文件逐行审查 | 真实 Qt 6.8.3 `MigrationDialog` 实例化，实测空态/预览/确认三态文本 |
| Windows 安装/卸载/打包文档（`packaging/windows/v2/*`） | `4` | `3` | 全文件逐行审查 | 逐行审查 `Install-V2.ps1`、`Uninstall-V2.ps1`、`build_v2_package.ps1`、`README.md` |

### 四大问题类别静态分布（允许单条同时涉及多类）

- **A 类（工程信息直接暴露）**：QML/JS `124` 处、V2 Python `675` 处、V1 Python `60` 处（含 `FILE-CORE03`、`REALUSE04`、`DEF-14 候选`、`本批`、`V1/V2`、`SQLite`、`QML`、`TaskService`、`SkillRegistry`、`HWND`、`PID`、`application.launch`、`record_event`、`unknown`、`not_started`、`migrated`）。
- **B 类（开发残留）**：QML/JS `99` 处、V2 Python `296` 处、V1 Python `5` 处（含正式模式大面积“隔离实验 / 持久化实验 / 临时隔离数据库 / 合成窗口 / 固定测试替身”、剪贴板“请勿在验收时读取真实私人内容”、正式冷启动“准备就绪：仅合成数据与内存状态”、设置页过时“仅合成目录可生成预览”）。
- **C 类（语言与术语一致性）**：QML/JS `35` 处、V2 Python `135` 处、V1 Python `21` 处（含全英文安装/卸载脚本与英文大小写确认短语、原始 `JSON.stringify`、`64 KiB UTF-8`、`1,000,000 字节`、`0 至 6` 数字星期、未本地化 `UTC`、高频工程操作词与多套数据称谓混用）。
- **D 类（安全与业务语义）**：QML/JS `20` 处、V2 Python `125` 处、V1 Python `29` 处（重点为：正式模式关窗误报“退出时清理本次隔离数据库”、迁移向导未明示“旧授权自动停用”及“`migration-backups` 含原始历史与私人资料快照”、设置页与目录描述滞后于 DEF-08 真实能力）。

---

## 三、归并去重与核心判断

为防止虚增问题数量，本报告将全仓 1,400+ 条静态命中与实时 UI 抓取按**根因与业务模块**归并去重为 **`22` 项工程语言整改责任（`PLA-001`～`PLA-022`）**（13 项 P1、8 项 P2、1 项 P3），同时将 **6 项不能仅靠改字掩盖的逻辑/分流/状态映射缺口**独立剥离至 **`PLS-001`～`PLS-006`**。

### 关键判断：界面残留 vs 纯内部工程信息
- **真实用户可见界面残留**（须纳入整改）：正式模式页面文案、状态栏、按钮、空态、弹窗、工具提示、Ctrl+K 搜索项、`MigrationWizard.exe` 图形界面、`Install-V2.ps1` / `Uninstall-V2.ps1` / 随包 `README.md`、以及直接透传到界面状态条的异常消息。
- **纯内部工程信息**（应保持原样、禁止盲目替换）：源码注释/docstring、内部 `objectName` / 路由 ID / 43 项稳定功能 ID、结构化状态码枚举本身（如 `statusCode="read_failed"`、`state="needs_review"`，仅需在展示层映射中文）、数据库表名与审计 `origin="profile_migration"`、正式测试文件、Pin 清单、`--demo-shell` / `--dev-*` 显式实验标识（原 `ENG-023`）。

---

## 四、已验证范围、未验证范围与环境阻断（诚实边界）

- **本轮已实测验证**：全部 196 个源码与打包文件静态/AST 审查；真实 PySide6 6.8.3 / Qt 6.8.3 正式 `product` 模式与 `--demo-shell` 下 17 顶层路由 + 子面板 + 42 弹窗对象 + 蓝天/星夜双主题 + `MigrationDialog` 预览/确认态；结合 `REVIEW03` 场景 B 实测的 `UNKNOWN` 关窗守卫态。
- **本轮明确标记为 `UNVERIFIED`（不虚报覆盖）**：
  1. Windows 原生图形桌面视觉排版（DPI 缩放 125%/150%、超长替换文案折行截断、系统级原生文件选择框样式）；
  2. Windows Defender / SmartScreen 未签名安装包弹窗及真实用户终端执行 `Install-V2.ps1` / `Uninstall-V2.ps1` 端到端交互；
  3. 需真实管理员/开发者模式或外部故障触发的极端异常提示（如真实 Windows 符号链接拦截、非 NTFS 卷、磁盘满写失败、进程半启动 `UNKNOWN` 实机交互）；
  4. 真实跨模块工作流待人工审批弹窗在可视化窗口中的人工点击流程（留待 Grok Bot 原生综合验收）。
