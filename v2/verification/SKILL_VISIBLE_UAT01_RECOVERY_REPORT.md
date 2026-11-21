# SKILL-VISIBLE-UAT01 Windows 可见界面恢复续验报告

**总体结论：PARTIAL。** 已在两个尺寸观察并操作真实可见 Qt 窗口；1366×768 会话具备独立 SQLite 只读回读。仍有未执行删除确认、键盘 Enter 缺陷、焦点/选择恢复问题、1366 截图未能导出以及关闭后的桌面通道矛盾，不能视为完整验收通过。

## 身份、来源与边界

- 仓库：`w1608489012-star/zhangdeng`
- 分支：`v2-skill-visible-uat01`
- 本次读取的分支 HEAD：`0a55c4bad40a268484089b74b798785624a9fc30`；tree：`aacbe20632d60f954ddc82d5efe522b40ab28abb`
- 受检业务源码：SKILL-CORE02 commit `1f4a938e10eebbc2c4dbe45f750608aa923ca47f`；tree `818cbbd80b5228a2c3b8e5c370369b727b90231a`
- `source_identity.json` 中四个启动/页面关键源文件的 Git blob SHA 与该 tree 核对相符；业务源码未改动。
- 原始报告 `SKILL_VISIBLE_UAT01_REPORT.md` 与 kernel 初始化错误日志保留不变。本报告只记录恢复后的续验。
- 本地副本没有 `.git` 元数据。本轮通过 GitHub API 读取及提交 Git 对象；不声称 Git 原生 clone/fetch/push 已完成。 新增的公开环境快照与路径清单使用脱敏值；原始本机路径不纳入续验提交。
- 仅使用 `--dev-isolated-db --dev-skill-lab` 和合成目标。未启动应用目标或工作流、未打开目录、未访问正式数据库或用户文件、未执行文件操作。

## 环境与启动

启动命令（每个尺寸独立会话）：

```powershell
python -B v2/app/main.py --dev-isolated-db --dev-skill-lab --dev-window-size 900x650
python -B v2/app/main.py --dev-isolated-db --dev-skill-lab --dev-window-size 1366x768
```

PowerShell 的 `python` 搜索顺序记录中，隔离环境解释器位于首位；环境为 Python 3.12.4、pytest 7.4.4、PySide6/shiboken6/Qt 6.8.3，`include-system-site-packages=false`，`sys.prefix` 指向专用虚拟环境。运行中的窗口却被桌面窗口清单识别为 `process:<Anaconda-base>\python.exe`；CIM 进程核验被系统拒绝访问。因此**窗口实际映像路径与隔离解释器身份不一致，未能独立解释，解释器身份为 PARTIAL**，不以 PATH 顺序冒充进程级证明。

桌面只读信息：屏幕 1536×864，工作区 1536×816，DPI 96（100%）。运行时/注册表报告 build 26300、26H2，但 `ProductName` 为 Windows 10 Pro 且 CIM 不可用；Windows 产品名称证据为 PARTIAL。未修改系统缩放。

- 900×650：窗口真实可见；应用框架截图为约 902×682（含非客户区）；真实导航、创建和预览操作有 CUA 观察。应用关闭日志退出码 0。五张本地真实窗口截图已随本报告提交。
- 1366×768：窗口真实可见；截图图像约 1368×798（含标题栏及边框），启动参数为 1366×768。截图在 CUA 会话中真实捕获并显示，但此运行通道没有可用的截图文件导出接口，故未能作为仓库文件保存。该限制不以离屏截图替代。
- 1366 正式运行日志记录 `APP_EXIT_CODE=0`。关闭后隔离会话目录仍存在但为空（0 个子项）。不过关闭尝试后窗口清单短暂仍列出窗口，随后截图 API 返回 `foreground window did not report a process id`；按指令停止重试。故**进程退出及临时资源清理为 PARTIAL**：退出码为 0、临时数据子项已清除，但无法通过后续桌面读取确认窗口消失；空父目录仍留存。
- 第一次 1366 参数设置尝试是未进入业务流程的设置错误，日志单独保留；正式运行以 `run-1366x768-formal.stdout-stderr.log` 为准，不将前次误设描述成应用故障。

## 真实界面任务链结果

| 检查项 | 状态 | 真实结果 |
|---|---|---|
| 第一关：窗口可见、截图、无副作用导航 | PASS | 两尺寸都显示真实窗口；首页/全部功能/个人技能页通过鼠标切换。900 截图在仓库证据目录；1366 截图仅在 CUA 观察记录中。没有操作无关窗口。 |
| UAT-01 页面导航 | PASS | 个人技能页可进入并返回，两个尺寸均完成。 |
| UAT-01 选择/页面返回状态 | FAIL | 离开后返回个人技能页，当前卡片重置成默认“合成工作空间技能卡”，未保留此前选中卡。 |
| UAT-02 工作空间型技能卡 CRUD 与顺序 | PASS（可见操作） | 两尺寸均创建、添加合成目录和不可运行合成应用、调整顺序、保存并编辑至 v2、复制及启用副本。没有启动目标。 |
| UAT-02 取消及确认生成工作空间配置 | PARTIAL | 两尺寸的预览/取消/确认操作可见；界面取消反馈为“本次预览已取消；没有生成新配置”。1366 独立回读最终只有一个新增工作空间及两项目标。因取消后未立即取独立数据库快照，取消零写入不是独立验证 PASS。 |
| UAT-02 删除技能卡后工作空间保留 | NOT_RUN | 删除前已向用户请求操作时确认；等待期间未收到确认，未触发删除，因此也未宣称工作空间在删除后仍存在。 |
| UAT-03 设备信息整理模板 | PASS（1366 UI + DB） | 固定两步预览并明确标注不运行；先取消后生成配置。SQLite 回读：版本 1、停用、`authorized_version=NULL`、2 步；设备 samples=0、workflow_runs=0、workspace_runs=0。900 完成可见流程，但没有该尺寸的独立 SQLite 快照。 |
| UAT-04 工作空间审批模板 | PASS（1366 UI + DB） | 绑定及每次调用都明确选择合成工作空间；三步和审批提示可见。生成配置 SQLite 回读：版本 1、停用、`authorized_version=NULL`、3 步，三步均绑定到对应隔离工作空间；workflow_runs/workspace_runs/tasks 均为 0。 |
| 模板切换后的输出名一致性 | FAIL（有安全取消后人工修正） | 从设备模板切换到审批模板时，第一次预览仍显示上一模板的输出名；该预览已取消，未确认错误名称。手动改为审批模板名称、重新选目标后才确认。未修改源码。 |
| 重复确认阻断 | NOT_RUN | 未主动重复确认调用；数据库没有显示重复生成，但这不足以替代重复确认测试。 |
| Tab / Shift+Tab 焦点移动 | PARTIAL | 两尺寸观察到焦点可移动；反向 Tab/Tab 序列会将焦点落到“删除”危险按钮，需谨慎。 |
| Enter 键 | FAIL | 1366 截图中“查看调用预览”具有焦点边框；发送 Return 后对话框没有打开，页面状态未变化。此前 900 在工作台焦点上的 Return 也没有激活动作。 |
| Esc 键 | PASS | 1366 打开工作空间预览后按 Escape，弹窗关闭并显示取消反馈；没有确认配置。 |
| 弹窗关闭后的焦点恢复 | PARTIAL | Escape 后截图仍显示预览按钮焦点框，但可访问性状态报告顶层标签为焦点，两个状态不一致，无法确认焦点按预期恢复。 |
| 1366 普通文案/按钮可达 | PASS | 技能列表、详情、主要操作和常规长度审批提示均可见；当前检查的弹窗未遮挡取消/确认按钮。 |
| 900 窄窗口布局 | PARTIAL | 技能页主要区可用；预览操作在未横向滚动时位于右侧不可见，需要滚动才能触达。未做极限长名称/超长提示全文的完整边界测试。 |
| 正常关闭/临时资源 | PARTIAL | 两次启动记录退出码 0；1366 会话数据目录关闭后为空。CUA 关闭后的窗口列表与后续截图错误不一致，未重试确认。900 资源目录未独立核查。 |

## 1366 隔离 SQLite 独立事实

在 GUI 会话前后均通过只读 SQLite URI 查询。计数变化：

| 表/事实 | 前 | 后 | 结果 |
|---|---:|---:|---|
| workspaces | 2 | 3 | 新建 1 个合成配置 |
| workspace_items | 0 | 2 | 新配置绑定 2 个合成目标 |
| workflows | 0 | 2 | 两个固定模板配置 |
| workflow_versions | 0 | 2 | 每个配置一个 v1 版本 |
| workflow_config_events | 0 | 2 | 两条配置创建事实 |
| workflow_runs / workspace_runs | 0 / 0 | 0 / 0 | 没有运行 |
| tasks / task_events | 0 / 0 | 0 / 0 | 没有执行任务 |
| permission_grants | 1 | 1 | 未新增授权授予 |
| permission_audit | 6 | 7 | 新增一条 `workspace_created` / `workspace.configuration` / `completed` 配置事件 |
| samples | 0 | 0 | 没有设备采集 |

两个工作流配置名称分别为“UAT 1366 设备整理配置”和“UAT 1366 工作空间审批配置”。二者均 `version=1`、`enabled=false`、`authorized_version=null`；步骤数分别为 2 和 3。审批步骤身份只对应“UAT 1366 合成工作空间”的显示名称，报告不公开完整身份 ID。查询证据：`sqlite-1366-before.txt`、`sqlite-1366-after.txt`、`sqlite-1366-workflow-facts.txt`、`sqlite-1366-permission-audit-tail.txt`。这些是运行完成后的数据库事实；它们没有单独证明各取消瞬间数据库绝对零变化。

个人技能模板 JSON 不在上述 SQLite `skills` 表中；技能卡数量以真实 UI 状态观察为证，不把 `skills` 表计数冒称模板数据。关闭后隔离会话目录为空。

## 截图清单

以下 900×650 截图由真实窗口观察保存；SHA-256 用于文件完整性核对：

- `900x650-home.jpg` — `cf8373cf165b16970933db181c6ebbaed93776a7bae5e078c08a6f670e3eaaaf`
- `900x650-features.jpg` — `0c70717579983e8daae5fd6fe00aaceee99e2a80772d622b9b3f01e0b04ad5dc`
- `900x650-personal-skills.jpg` — `4bd3bf0144cb111e3401e3583881c0a08afdab5e564349d9e931ac756bc1ab58`
- `900x650-personal-skills-return.jpg` — `c7120906edf4fc4ee83c806148f643473d1159373f1d6c8ca5c0268446f543bd`
- `900x650-target-options.jpg` — `31acfe7ab7988a2e3ebcea78d1a8708531e60a24dbbda4f63e35831dcfccb183`

1366×768 真实截图在当前 CUA 调用中捕获并供本轮观察，但截图导出/写入证据目录受工具能力限制，故交付状态为 BLOCKED；未以离屏截图或合成图片替代。 完整证据文件长度及 SHA-256 清单见 `skill-visible-uat01-evidence/recovery-artifact-sha256.txt`。

## 测试与源代码

- 本续验没有运行 pytest；自动化、V1、V09 回归均为 NOT_RUN（本轮只做可见 GUI 与隔离 SQLite 回读）。
- 只可引用历史基线结果：`skill_core01` 19 PASS / 1 SKIP、`skill_core02` 21 PASS、`efficiency_smoke` 15 PASS；不是本轮重跑，不能代表 GUI 验收通过。
- 没有修改应用源码；新增内容仅为本续验报告与证据索引/记录。

## MMLR 与保留边界

- **Model — PARTIAL：** 来源树身份及 1366 SQLite 的配置状态/绑定/零运行事实已回读；900 没有独立数据库快照，取消无写入、重复确认及卡片删除仍未完成；窗口进程映像身份存疑。
- **Material — PARTIAL：** 两尺寸真实页面可见；1366 当前常规内容可达；900 预览按钮需横向滚动，模板切换残留输出名问题未修。
- **Lighting — PARTIAL：** 取消反馈和配置禁用/未授权状态清楚；键盘 Enter 无效，焦点可能落到删除按钮，且焦点恢复状态不一致。
- **Rendering — PARTIAL：** 两尺寸均有真实窗口证据，DPI/显示区已记录；1366 截图无法作为本地文件交付，OS 产品身份及窗口关闭后的 CUA 状态存在限制。

V1 保持不变；V03B 继续 `UNRESOLVED`；FILE-CORE03 继续 `LOCKED`。未因本批结果扩展业务功能、合并或发布。

## 交付身份

本报告随续验分支提交。提交完成后的远端 HEAD 与 tree SHA 由最终交付回执提供；分支更新采用当前远端 HEAD `0a55c4bad40a268484089b74b798785624a9fc30` 作为父提交，不强推。