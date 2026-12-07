# FINAL-BATCH05-PHASE02-DEF14 施工报告

## 结论与状态

DEF-14 已形成独立产品候选，状态：**IMPLEMENTED / REVIEW PENDING**。本报告不关闭 DEF-14、DEF-08 或 Batch 05，不调整 44 项业务成熟度，也不代表已可正式分发。

## Git 身份与基线

| 项目 | 身份 |
|---|---|
| 分支 | `v2-final-batch05-layout-redesign-implement01` |
| 施工前报告 HEAD | `6778dcd634cb0114dc94d28d0f7316cb44daa54f` |
| 施工前 Tree / Parent / App Tree | `4e05a6a6e7e9941eeeec70f35397e441c7578985` / `ec49dc3f3a214e765ec7ad4e696781e9422eb332` / `183f21a44eb147e5e3fb7b12462dc2a3cacdee4a` |
| 产品提交 | `6cffd037a26361293babe69db6530e4969c3015f` |
| 产品 Tree / Parent / App Tree | `03ccd5460937884f7d8c2a8ec3674ac10dd1604d` / `6778dcd634cb0114dc94d28d0f7316cb44daa54f` / `a327906ca06ff0e899db0aeeddd1e961ce31820e` |

最终 Tree、App Tree、证据归档 HEAD、Bundle、ZIP 及其校验值见随交付的 `GIT_RECEIPT.md`。产品提交仅有 10 个产品/打包文件，不包括正式测试、Pin 或探针证据。

## 原始合同、映射及依赖

原始 DEF-14 路线图摘录、来源哈希、FUNC-10/29/31/41/42 映射、FUNC-31 旧应用专属条件与 DEF-14 明确目录支持授权的边界说明，见 [`DEF14_SOURCE_CONTRACT.md`](../verification/def14/DEF14_SOURCE_CONTRACT.md)。

DEF-08 的文件路径/重命名安全能力没有被修改或绕过；目录工作空间使用现有身份核验与 `filesystem.open_directory` 独立授权路径。本轮未运行工作流、未启动目标程序、未创建工作流审批/执行事实。迁移 GUI 调用现有 `ProfileMigrationService`，没有改数据库结构或授权迁移合同。

## 实施结果

| 责任 | 结果 | 主要实现与保留合同 |
|---|---|---|
| 文件修改时间输入 | IMPLEMENTED | 新 `ZDDateTimeFilterField.qml` 提供日期日历、24 小时本地时间输入与清除。合法条件转为带时区的 ISO 时间值；无效/夏令时不存在的本地时间不提交。`FilesPage.qml` 的搜索、键盘提交和按钮都经过有效性检查，原有稳定输入对象名保持。 |
| 每周日期选择 | IMPLEMENTED | `AutomationPage.qml` 使用周一至周日七项控件，保持桥接层逗号分隔的星期 `0…6` 数值合同；至少保留一个所选日，摘要显示可读星期名称。未改调度器权限或运行机制。 |
| 工作流目录空间 | IMPLEMENTED | `workflow_center_lab.py` 在应用目标与目录目标之间保留类型和对象身份；目录快照核对启用状态、目录身份与独立 `filesystem.open_directory` 授权，撤权后拒绝，重新授权后重新核验。只读草稿路径明确不声称身份/权限已核验。没有开启 manual-run 或实际执行。 |
| GUI 迁移向导 | IMPLEMENTED | 新 `migrate_profile_gui.py` 复用既有迁移服务。用户选择来源后才可生成只读预览；显示资产名称/数量/大小，不显示个人正文；需要勾选、一次性精确短语和最后确认。取消调用服务撤销预览，不自动发现来源。 |
| V2 Windows 安装包 | BUILD CANDIDATE | 新标准用户构建、安装、卸载脚本及 README。安装目的地固定为当前用户程序目录；拒绝覆盖现有目标；创建开始菜单及桌面快捷方式。卸载检查产品标记并要求精确确认，删除程序目录及指向本产品的快捷方式，保留 V2 profile。未签名。 |

## 定向验证证据

以下均不是正式 pytest/EE01，也不是可见 Windows 桌面验收。

| 证据 | 结果 | 证据边界 |
|---|---|---|
| `qml-input-probe.json` + `date-filter-component.png` | 日期日历由 Qt 鼠标事件打开并选择；时间通过 Qt 键击提交；非法时间不提交；清除发出空条件；390/420/470/900 宽度几何均未越界。星期控件通过 Qt 鼠标事件由 `[0,2,4]` 变为 `[0,2,3,4]`，底层值及最后一项保护正确。 | PySide6/Qt 6.8.3、offscreen；加载真实 QML、合成桥。不是 Windows 桌面输入法或原生 GUI。 |
| `files-page-date-integration-probe.json` + 900/1366 截图 | 实例化正式 `FilesPage.qml`；两个视口下时间过滤器均在页面边界内。日历鼠标选择更新合成 FileSearch Bridge。两种视口有效过滤点击均恰好搜索一次；非法时间禁用搜索且不增加搜索调用；恢复有效输入后可搜索。 | 无文件服务、数据库或真实文件系统访问；截图为逻辑视口。900 下筛选器需滚动到可视区域；底部操作栏可见。 |
| `workflow-directory-probe.json` | 隔离合成服务下已授权目录可进入工作流空间快照；撤销权限后阻断；重新授权后重新通过。读路径不写库、不建 task/run、不产生执行待决状态。 | 合成目录及服务事实，只验证列表/身份/授权，不执行工作流；未覆盖真实 NTFS 重解析点竞态。 |
| `migration-gui-probe.json` + 两张迁移向导截图 | Qt Widgets 界面验证来源选择/预览/取消/显式同意/一次性短语/最终确认门槛、滚动区与固定按钮区域。Fake service 证明 UI 调用时机与取消/确认分支。 | 不读写来源文件；截图为 offscreen、720×610。 |
| `migration-service-synthetic-probe.json` | 真实 `ProfileMigrationService` 使用临时合成 V1 SQLite：预览取消后来源不变且目标不存在；二次预览确认后目标数据库 quick_check 为 `ok`、迁移账本 1 行、权限 grant 0 行/目录授权 0 行，来源哈希保持不变。临时根由夹具自动清理。 | 全部在 disposable temp 内；未访问真实用户目录。不是安装包内 GUI 的端到端点击验收。 |
| 安装包静态核验 | PyInstaller 6.22.3 / PySide6 6.8.3 构建成功；ZIP 有 4106 条目，含两个 EXE、V1 `src`、Frozen QML、安装/卸载脚本；`payload/src` 无 `__pycache__`/`.pyc`。完整 ZIP CRC 检查通过，摘要与包内 SHA 文件匹配。 | 包未安装、未启动、未签名。构建使用 Python 3.12.4（Codex 隔离 venv 位于 Conda 基础解释器上）；PyInstaller 有平台条件模块警告。真实安装、快捷方式、Defender/SmartScreen 仍待原生验收。 |
| 工程静态检查 | `git diff --check` 通过；三个 PowerShell 脚本解析通过。 | 不替代正式测试。 |

可见截图的原始 PNG 保存在 `v2/verification/def14/`。脚本与 JSON 在 `probes/` 和根目录，逐项路径及证据限制见 `v2/verification/def14/DEF14_EVIDENCE_INDEX.md`；全部证据文件摘要见该目录 `SHA256SUMS.txt`。

构建产物 SHA-256：`20701e3f5531ed069ab1204b1c70e145c974a26199109fabcde10b3575e4e8fa`；大小 200,755,874 字节。包内必需入口均存在，ZIP CRC 检查未发现损坏条目。逐项检查结果见 `v2/verification/def14/evidence/DEF14_PACKAGE_VERIFICATION.json`；包本身随最终 DEF14 交付 ZIP 提供，不提交进产品源码仓库。该摘要也与 `D:\codex\zhangdeng-def14-package-output05\SHA256SUMS.txt` 相同。

## 源码与 Pin 影响

产品差异限于：`workflow_center_lab.py`、`AutomationPage.qml`、`FilesPage.qml`、新增日期控件及 `qmldir` 注册、新迁移 GUI、4 个 Windows 打包/安装文档脚本。

重算 `test_scopes.json` 的现有源 Pin：10 个变更文件中，3 个旧文件被已批准清单直接引用；12 条直接 Pin 引用覆盖 10 个去重范围/163 个节点。12 条在本轮施工前已全部不匹配，候选仍不匹配；DEF-14 新增 stale 引用为 0。其余 7 个变更文件没有既有源 Pin。详情见 `evidence/DEF14_PIN_IMPACT.csv` 和摘要 JSON。本轮不改 `test_scopes.json`、`approved_nodes.json`、正式测试、runner、安全插件，不执行 pytest/EE01/static-only。

这 10 个范围/163 个节点是按当前批准清单得到的本轮直接影响范围，不表示测试已运行或通过；历史累计 Pin 账本没有在本轮重算为“已解决”。

另对全部 29 个 `execution=approved` 范围及 380 个批准节点进行只读 Pin 哈希复算（不执行测试）。在 DEF-14 开工基线 `6778dcd` 与产品候选之间，累计结果均为 **25 个范围、328 个节点、53 个唯一源码文件、211 条失配 Pin 引用**；本轮新增失配 0、修复失配 0。当前清单另含 5 个 `static_only` 范围/1002 个节点，本次复算明确排除且未运行。机读逐引用账本和汇总见 `evidence/DEF14_CUMULATIVE_PIN_LEDGER.csv`、`DEF14_CUMULATIVE_PIN_SUMMARY.json`；基线旧报告所记 51 文件/207 引用是较早时点的历史数字，不能替代本次精确复算。

原始 A/B/C/I 路线图材料已逐字节复制，源与副本 SHA-256 一致；核对表为 `evidence/DEF14_SOURCE_INTEGRITY.csv`。产品差异和安装包静态检查分别见 `evidence/DEF14_SOURCE_DIFF.patch` 与 `evidence/DEF14_PACKAGE_VERIFICATION.json`。

## DEF 系列责任继承

- DEF-01～07：按总控已有裁决保持 CLOSED，证据入口见 [`DEF_SERIES_CENTRAL_REVIEW_INDEX.md`](DEF_SERIES_CENTRAL_REVIEW_INDEX.md)。
- DEF-08：PARTIAL；路径竞态/搜索竞态、句柄关闭、私人资料正文读取竞态及 PRECHECK stat 观察、符号链接/旧版 Windows 实机责任仍挂账；FILE-CORE03 LOCKED。
- DEF-09～13：均保持 IMPLEMENTED / REVIEW PENDING，不因本报告改为 CLOSED。
- DEF-14：当前仅是候选施工成果，等待总控与集中独审。

## 保留事项与停止点

1. 不运行真实自动化、工作流或目标程序；不访问真实私人资料。
2. 安装包 Windows 原生安装/启动/卸载、快捷方式、当前实际 DPI、IME、签名与 Defender/SmartScreen 未验证。
3. GUI 迁移真实数据继续必须由用户明确选择来源并完成多重确认；本轮只对合成档案复验服务。
4. DEF-08 及所有历史安全锁、业务状态、待审项均保持原状。
5. 不推送、不合并、不发布、不启动 Batch 06。

完成本地源提交与证据归档后停工，交总控裁决；不自行宣布 DEF-14 或 Batch 05 通过。
