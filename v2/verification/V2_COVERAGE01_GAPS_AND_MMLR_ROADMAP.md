# V2-COVERAGE01｜缺口、重复建设与建议施工路线
APP-CORE04 更新：在独立 `v2-app-core04` 分支接入运行窗口隔离实验页、固定替身、V1 一次性授权任务链和历史审计回读；不是实际 Windows 窗口扫描/切换。离屏程序回归通过，真实可见窗口和桌面接口未获授权，Rendering `NOT_RUN`。43 个稳定 UI ID 仍保持；自动化不抵扣 GUI 验收。

原始盘点基线：v2-file-history01-fix02 @ 2ba056cf0fb28acd9453232a53b20ef39d1e5487；DEVICE-CORE01 施工基线：v2-device-core01 @ c41344a1b1b07a9156c205ff720867fea93f96c3
依据：43 项矩阵、跨模块总台账、V1 UI/功能基线、round14 原型及 round15 候选评审、V2 MMLR standard。本文是盘点建议，不授权本轮后的施工。

## 未覆盖清单

| 缺口组 | 当前覆盖 | 未覆盖/不应推断 | 证据与状态 |
|---|---|---|---|
| 设备档案、状态监测、历史趋势、健康观察、问题确认与报告 | DEVICE-CORE01—04：V1 sampler/monitor/device_profile/LocalStore/TrendAnalyzer/DiagnosticsService 已适配；新增隔离人工健康记录、问题确认/单独解决、只读自检、诊断包及健康报告 | 实时监测/档案为部分实现；趋势、记录、确认、自检及报告程序性已接入待验；本轮未获真实桌面操作授权，设备页、报告/诊断标签、900×650/1366×768、完整键盘、关闭/DPI与渲染资源测量 BLOCKED/NOT_RUN。确认不表示故障确诊/设备已修复；候选状态不冒充事实 | MMLR Model PASS（隔离程序范围），Material/Lighting PARTIAL，Rendering BLOCKED；矩阵 7 部分、8/9/13/14 已实现待验 |
| 应用登记、应用授权、应用启动、运行窗口与快速切换 | APP-CORE01 接入隔离合成应用登记/身份/目标 grant/启停；APP-CORE02/03 仅有预览及固定应用替身；APP-CORE04 新增固定窗口替身、工作空间运行视图和 V1 一次性窗口任务链 | 真实应用扫描/启动及真实窗口枚举、恢复、激活仍未开放；运行窗口页在默认模式禁用。技能目录/通用任务权限中心也未施工 | APP 登记/目标授权和窗口隔离模拟均“已实现待验”；真实执行/真实窗口 `NOT_RUN`；43 矩阵 26/27/32/33 |
| 自动化规则、规则活动/运行、规则工作空间计划 | V1 automation_rules_gui.py 有对应目标 UI | V2 CORE03 是用户触发的工作空间计划，不是自动化规则系统 | 未施工；43 矩阵 1–5 |
| 工作流编辑、审批、运行 | V1 workflow_gui.py 有目标 UI | V2 无 workflow engine/editor/approval preview | 未施工；43 矩阵 36–38 |
| 剪贴板、常用入口/快速控制 | V1 automation_gui.py、quick_control_gui.py 有入口；V2 首页/侧栏/Ctrl+K 有一部分快捷入口 | V2 无 clipboard service、收藏持久化、快速控制；这些入口间职责还需裁决 | 未施工/候选待裁决；43 矩阵 25、39–42 |
| 个人资料闪记、索引与个人技能 | V1 有 `PersonalKnowledgeService` 和 `PersonalSkillTemplateService`；`v2-knowledge-core02` 固定合成索引；`v2-skill-core01` 工作空间型技能卡；`v2-skill-core02` 新增两种固定工作流型技能卡 | #18 闪记/合成索引仍为部分实现；#20 编辑器支持工作空间型与两种固定流程模板，#21 调用预览仅生成隔离配置，#22 仅覆盖受限技能卡子集。真实私人资料、正式模板、实际流程执行未施工；#34 通用技能管理、#36 工作流中心、#37 通用审批预览及 #38 通用工作流编辑器仍未施工 | Core01：20节点 19 PASS/1 Windows symlink SKIP；Core02：EE01 21节点 21 PASS，含 QML offscreen 操作及隔离 SQLite 独立回读；实际窗口仍 NOT_RUN。运行环境 Python 3.12.4/pytest 7.4.4/PySide6 6.8.3；精确基线导出目录无 `.git`，原生 Git 检查 BLOCKED | 仅 `--dev-isolated-db --dev-skill-lab` 的合成目标、临时 SQLite 和同一临时根 JSON；不读真实模板、不打开目录/启动目标/运行任何工作流步骤。V03B `UNRESOLVED`，FILE-CORE03 `LOCKED` |
| 情境建议、洞察、主动协调 | V1 SB-006A/B 有 allowlist、只读建议约束 | V2 无状态源、策略或 UI；不能引入自动执行 | 未施工；43 矩阵 16、23、28–29 |
| V2 自检的正式配置范围与报告策略 | DEVICE-CORE04 只在设备隔离模式接入 V1 DiagnosticsService；配置路径指向当前临时实验根，本地报告也只使用当前临时数据库 | 正式用户配置、完整 V1 报告、可选目的地、用户文件保留期及生产模式尚未批准/接入 | 部分实现/待裁决；43 矩阵 9/14。当前只验证隔离程序路径 |
| 通用任务/权限中心 | V2 workspace/file 两类历史有独立只读实现 | 仍缺统一任务身份、全局过滤范围、审计保留/脱敏规则 | 部分实现；43 矩阵 32、35 |
| 246 个原生对话框调用点 | V1 旧矩阵静态计数：messagebox 236、simpledialog 6、filedialog 4 | 旧矩阵明确未逐一触发/截图。V2 无逐个 parent mapping、无逐项可见验收 | UNKNOWN / NOT_RUN；总控应保留逐项映射工作 |
| 安装、更新、备份、升级/回退 | V1 有相关打包/安装资产；round15 有决策建议 | V2 无可交付安装器；更新/数据回退未批准，后台驻留暂缓 | 暂缓；不进近期 MMLR 施工 |
| V2 全面 Windows 真实窗口验收 | 四页和 file/plan/settings 子集有可见运行证据 | 900×650/1366×768全面检查、全键盘/焦点、设置截图、多个历史详情更新等未完成 | NOT_RUN/BLOCKED，见 UAT02 与 settings PREF01 报告 |

## 重复建设与语义冲突风险

| 重叠点 | 现有对象/入口 | 风险 | 收敛建议（不构成视觉路线决定） |
|---|---|---|---|
| 首页常用入口、侧栏、Ctrl+K、Quick Control、收藏 | 首页 cards/links；Shell routes；命令目录导航；V1 六个快速控制/收藏 | 同一功能出现多个入口、状态颜色不一致、偏好/权限被误认为能力 | 所有入口解析到同一个稳定功能/对象 ID；先保留高频侧栏与 Ctrl+K，不先做收藏编辑或新 quick-control。 |
| 工作空间列表与运行窗口内 workspace tab | WorkspaceCorePage 配置列表；V1 window_gui.py 运行窗口列表 | “配置了目标”与“窗口正在运行”可能混淆 | 先分别定义配置对象与运行窗口对象及关联，不合并两种列表。 |
| 三种“计划/预览” | CORE03 workspace launch plan；V1 automation-workspace-plan；V1 workflow approval preview | 同名预览误导用户以为可批准/执行 | 每个预览明示对象类型、来源、状态、是否写入任务记录；不互相复用名义来充覆盖。 |
| WorkspaceHistory、FileTaskHistory、通用 Task/Permission center | V2 两个局部 history；V1 skills-apps-tasks-task tab | 局部事件可能被误称为全局记录；filters/identity 不同 | 保持域内适配器为事实源，后续统一视图只组合，不复制/重写核验逻辑。 |
| Settings 的状态说明与 Home/Sidebar 模式说明 | Product integration 首页和侧栏；Settings UI 的模式状态；UAT02 文案修复支线 | mode 各页若从不同 bridge 计算会互相矛盾 | 以同一只读 SessionMode DTO 作为唯一来源，检查基线和 settings 独立支线之间差异后再整合。 |
| File preview 与实际 rename；Workspace preview 与启动 | V1 真实 prepare/cancel service 与 V2 页面按钮 | 容易把“预览通过/取消已核验”误表述为“已执行/撤销实际影响” | 永远分离预览、授权、执行、结果核验；V03B unresolved 之前不开放真实文件写。 |
| 搜索结果命令 vs 授权执行 | QuickCommandService 目录与工作空间选择 | enabled/匹配/收藏可能被误认为有权限 | 继续由 V1 服务按 stable ID 和版本复核；非 workspace 只展示或明确限制。 |
| Settings UI vs settings preferences | UI 页于 v2-settings-ui01，持久化于 v2-settings-pref01；两者不在 FIX02 基线 | 分支独立，集成时可能遗漏错误状态、跨模式路径和原子保存 | 先在台账记录独立实现；总控决定未来是否整合，不复制源码进本基线。 |
| V1 43 UI 行 vs V2 四页面样机 | V1 21 页面/面板/中心、9 tabs、9 dialogs、4 editors；V2 四页壳 | 页面数量看似收敛但丢失对话框/编辑器/标签责任 | 保持行 ID 对应，任何后续合并/拆分需显式映射旧 ID；不以页数推算完成率。 |

## 推荐的前三条完整用户任务链

以下为排序建议，不是功能批准/开发授权；所有实验操作应限定隔离 SQLite、合成对象，实际执行仍受现有禁令控制。每条都要在真实 Windows 可见窗口实际走通，做同一任务的 Model→Material→Lighting→Rendering 闭环。

### 1. 配置并安全核对一个工作空间

用户链：从首页继续工作 → Ctrl+K 输入名称并区分同名 ID → 打开正确空间 → 修改草稿 → 不保存时预览仍指向旧保存版本并保护草稿 → 保存且回读版本 → 生成启动前逐项计划 → 明确取消并核验 → 工作空间历史详情能对应同一个完整 ID，返回后查询/焦点恢复。

为什么优先：CORE01—CORE04、CORE02 FIX01 与集成安全守卫都已存在，差距主要在全链 GUI 证据与剩余焦点/历史检查；此链最接近完成，不需要开新后台模块。
当前状态：业务和隔离测试完整度高；UAT02 的工作空间编辑/保存/计划/取消有真实窗口子集 PASS；Ctrl+K 完整焦点、历史详情跨对象复核仍 NOT_RUN。
下一批建议准入条件：不得实际启动程序或批准；先补一轮可见任务验收和范围明确的缺陷修复授权。

MMLR 顺序：
1. Model：冻结本链临时任务、草稿版本、计划 owner、取消 audit 和历史关联合同；测试同 ID 升版/冲突/未知。
2. Material：提交 A/B/C/R 参照对照，沿用现有语义令牌，不重新设计；确认单屏主动作、草稿与预览文案。
3. Lighting：实际鼠标、Tab/Shift+Tab、Enter/Esc、Ctrl+K 回退焦点；特别观察未保存草稿/等待授权守卫。
4. Rendering：Windows 真实可见窗口，在 900×650、1366×768 各走完整合成链；清晰截图、退出码及临时 SQLite/资源清理证据；运行 V2 全量与 V1/V09 回归。

### 2. 在合成目录中查找并审查文件任务

用户链：进入 FILE-LAB → 确认目录及授权范围 → 设置名称/扩展条件 → 搜索/选择合成文件 → 生成重命名预览 → 检查冲突/拒绝/未纳入计数 → 取消并核验未尝试状态 → 在历史中分别查看搜索和取消详情 → 修改搜索条件/切页/收起后确保旧详情不残留 → 独立核验所有合成文件内容/hash/name/mtime不变，并观察历史浏览前后 DB 事实不变。

为什么优先：V2 搜索/预览/历史域真实复用 V1，且安全的只读/取消流程已有可见证据；仍需补历史重置、指定尺寸、焦点链。文件真实执行绝不由此链通过而自动开放。
当前状态：可见搜索、预览、取消和部分历史查看 PASS；UAT02 补验中的文件事实与只读观察有限 PASS；历史筛选变化后的残留、全部窗口尺寸/键盘检查仍 NOT_RUN。
准入门槛：V03B 八项 Windows 原生执行失败保持 UNRESOLVED；任何真实重命名需要另立任务、确认根因、产品/安全批准。

MMLR 顺序：
1. Model：复核授权目录 ID、权限/target binding、文件身份、搜索代次、预览条目与事件白名单；只测试合成临时目录。
2. Material：保留授权区/搜索区/预览区；逐项名称、计数与状态可读，不用短 ID 判身份，不隐藏 UNKNOWN。
3. Lighting：鼠标和键盘测试取消、未知、全拒绝、条件变化和历史收起状态；所有危险入口保持禁用。
4. Rendering：两尺寸真实窗口操作，截图记录；搜索/预览/取消前后独立算 hash/name/mtime，并以独立只读连接做 DB 快照；关窗后验证临时目录清理；测试回归。

### 3. 查看设备状态并理解健康趋势
用户链：打开设备档案 → 查看来源、新鲜度与最后采样时间 → 浏览 CPU/内存/有效频率/供电趋势、缺失和空档 → 查看健康记录来源及候选事件 → 持续追加人工观察、处理动作、结果或待确认问题 → 对指定问题明确确认并重读状态 → 在独立确认后标记记录已解决，保留其他未确认问题 → 返回并确认旧详情不会覆盖新选择。动作只记入历史，不执行系统操作；确认不代表设备修复。
当前状态：DEVICE-CORE02/03 的趋势、隔离健康记录及问题确认代码和自动化已接入；DEVICE-CORE04 增加自检/脱敏包/健康报告隔离链。本轮 V2、相关 V1 与 V09 实际结果见 `DEVICE_CORE04_REPORT.md`。真实窗口任务链未获桌面控制授权，设备/自检/报告页面、两种窗口尺寸、键盘与关闭仍 BLOCKED/NOT_RUN。先前 12,000 条合成 SQLite 趋势烟测约 256.51 ms/29.59 MB 仍为程序性观察，不代表窗口渲染或本轮产品性能。
后续建议：先由总控审查本报告和 43 UI 台账，再单独决定可见验收是否继续；本路线不授权 DEVICE-CORE03。

> 本轮恢复校准：长期施工顺序、第三条任务链细节、其他高价值链和固定参考提交来自完整路线版本 `v2/verification/V2_COVERAGE01_GAPS_AND_MMLR_ROADMAP.md` @ `96f71aa989354966cec2b131104d7df230a82235`（blob `23577474656c3d88689741d4a8034bc5bdcef25d`）。以上仅恢复未完成责任并更新设备进展，不构成下一批授权。

## APP-CORE01 更新（2026-11-19）

- 已在独立 `v2-app-core01` @ `d16c28f9b5a47c2b6fe8c1bfa71a83f78ec8d490` 接入 V1 应用登记和目标授权接口，但仅限临时隔离 SQLite 与固定、不可运行的合成 `.exe`。目标登记依 V1 契约同时授予目标 `application.launch`；界面先预览，再单独确认。取消/浏览无业务写入；停用和重新启用复用 V1 TaskService 并核验真实审计。
- 安全维度彼此独立：目标登记状态、目标 grant、全局 `app.launch` 技能状态、文件身份与 V1 只读权限检查、实际执行锁。授权状态矛盾时登记/启停均阻断；应用启动、系统扫描、外部程序和窗口切换仍未施工。
- MMLR：Model 隔离业务链程序验证 `PASS`（无链接夹具两项受 Windows 策略限制而 `SKIP`）；Material 页面和窄 Bridge 已实现，程序检查 `PASS`；Lighting 的确认/取消/错误/冲突反馈测试 `PASS`，真实人工交互 `NOT_RUN`；Rendering 离屏 App 装配与 900×650、1366×768 的 QML 逻辑尺寸属性仅程序验证，真实 Windows 可见窗口 `NOT_RUN`，不得视为渲染验收。
- 本批不销账设备及 AUDIT-01/02 长期治理；UAT03/04 遗留分别保留。V03B 继续 `UNRESOLVED`，FILE-CORE03 继续 `LOCKED`。本更新只交叉标明新增覆盖，不授权下一功能批次。

## APP-CORE02 更新（2026-11-19）

施工分支 `v2-app-core02` 从产品基线 `ede225d510abb208f1d7978d776e40d8c6727da9` 开始；任务书提交 `86d85115f38455bff47fb25b00a0a1c50981409d`。UI 现代化方向文档 `v2/construction/V2_UI_REDESIGN_DIRECTION_20261119.md` @ `42a34eed1e79fe9edd1a0f346a9833753c6304df` 仅作为后期专项依据；本批保持既有微光组件，不裁决视觉路线。

- 完成一条限定的应用任务链：已登记固定合成目标 → 显式启动前预览 → 复核身份、目标 grant、全局技能和资源状态 → 取消，或在确认 token 仍对应当前预览且没有执行消费者时作隔离授权演练 → 读回精确任务、事件和授权审计 → 立即取消并确认未尝试执行 → 查看脱敏、按目标限制的任务历史。
- APP-CORE01 路径身份读取边界加强：先读取数据库事实与完整 target ID，再将登记路径绑定固定合成目标与当前文件身份；目标路径漂移/不匹配 fail-closed，禁止 V1 检查越界读取。确认 token 从 domain 经 Bridge 到 QML；旧弹窗 token 不能确认、取消或关闭新预览。后提交异常通过精确任务/审计回读决定恢复；未知时不重试、不报成功。
- **Model｜程序性 PASS：** 使用真实 V1 TaskService/PermissionService/LocalStore 与隔离 SQLite；无独立业务表；正向演练测试证明没有 claim/execute/launcher/进程消费者被调用，生成的任务在 execution_attempted 为空时取消。合成越界哨兵、变更文件身份、错 token、资源状态改变、批准后异常等均有回归。
- **Material｜程序性 PASS：** 保留现有 AppsPage/微光令牌和业务/界面分层，没有全站重画；预览、资源警告、确认和有限历史接入实际 Bridge。
- **Lighting｜程序性 PASS，真实交互 NOT_RUN：** 旧/过期确认、权限漂移、未核验任务、UNKNOWN 及恢复取消状态明确；原始路径、完整 ID、审计 JSON和原始 provider 诊断文本不进入 QML。
- **Rendering｜NOT_RUN：** 本批未获可见桌面操作授权，未启动应用窗口或截图。offscreen QML 测试只验证组件装配、token 交接和数据库副作用，不等同鼠标键盘或真实 Windows 渲染验收。
- 测试：V2 全量 334 PASS / 6 SKIP；APP01/02 定向 42 PASS / 2 SKIP；指定 V1 13 模块 245 PASS / 5 SKIP；V09 50 PASS / 30 SKIP。额外 red/green 和执行日志位于本批 `v2/verification/evidence/APP_CORE02_*.log`。
- 未施工范围：真实应用扫描/启动、窗口切换、执行许可消费、通用任务/权限中心、真实用户数据。V03B 八项失败仍 `UNRESOLVED`，FILE-CORE03 仍 `LOCKED`；AUDIT-01/02、UAT03/04 与设备长期治理责任保留。此更新不授权 APP-CORE03。

交付报告：`v2/construction/APP_CORE02_REPORT.md`；分支最终完整 SHA 以最后一次 GitHub ref/blob 回读及交付消息为准。

其他高价值链：应用登记→启动前预览→授权/启动→运行窗口切换→任务审计，以及个人技能模板→调用预览→批准/执行/结果。由于它们会调用本机启动或个人模板，依赖明确授权与安全服务合同，暂列第二阶段之后，不将仅有入口作为覆盖。

## 建议的分批施工顺序

| 批次 | 用户可见目标 | MMLR 交付闭环 | 不满足时状态 |
|---|---|---|---|
| 0｜范围决策与来源映射（非功能施工） | 产品负责人确认允许继承的功能范围、候选/暂缓清单、路线裁决和每批边界 | Model：逐项需求/数据权限与 43 UI parent 映射；Material：记录设计候选不批准；Lighting：标记状态与风险；Rendering：只使用已存在真实窗口证据，不造图 | 未裁决内容仍候选/UNKNOWN，不作为已批准 backlog |
| 1｜完成 workspace 可见任务验收 | 上述任务链 1；不执行程序 | Model→Material→Lighting→真实 Win11 Rendering；补精确窗口尺寸和焦点 | 未完成项保留 NOT_RUN，不扩到 app launch |
| 2｜完成 FILE-LAB 可见历史闭环 | 上述任务链 2；只搜索/预览/取消 | Model→Material→Lighting→真实 Win11 Rendering；加文件和 SQLite 独立前后事实 | V03B 仍 unresolved 时禁止真实重命名 |
| 3｜设备监测、趋势与健康记录闭环 | 已实现代码范围先做授权后真实窗口闭环；保持只读采样，人工健康记录仅隔离数据库 | Model：真实来源/状态合同→Material：设备/记录层级→Lighting：候选、未知、人工与确认区分→Rendering：获明确授权后实机两尺寸验收 | 桌面控制授权未到之前 Rendering 保持 BLOCKED/NOT_RUN；不宣称全链通过 |
| 4｜应用登记/运行窗口关系 | 隔离登记→预览/权限→固定替身模拟→任务/审计；真实启动和真实窗口切换另作明确授权的独立验收 | APP-CORE01—04 程序性路径已有隔离证据；真实操作前仍需分别定义授权/身份/失败恢复，并在获得明确桌面操作许可后做可见验收 | 本批窗口只使用固定替身；不自动启动、不扫描、不激活真实窗口、不扩大真实数据范围 |
| 5｜个人资料/技能与调用预览 | 索引/模板编辑/调用前预览/审计 | 明确本地私密存储、版本、脱敏和调用授权；一个完整模板链 | 真实个人内容未授权时继续用合成 fixtures |
| 6｜规则/工作流/协调 | 创建草稿→预览→审批→逐项任务状态/停止/历史 | 先状态机与幂等→统一组件→清晰阶段/未知→真实窗口纵向验证 | 审批和执行未批准前不构造可执行的虚假控件 |
| 7｜情境/洞察/快速入口/剪贴板 | 事件来源说明、只读建议、按需快捷入口 | 先 allowlist/privacy→复用统一入口→焦点/主次→渲染与隐私测试 | 自动执行、未授权 clipboard 读取和已退役云/AI路线不纳入 |
| 8｜生命周期与部署 | 安装/更新/升级/备份/回退 | 单独决定后才做，完整权限与数据恢复证据后再 Windows 安装验收 | 后台驻留与更新回退仍暂缓，不猜测产品批准 |

## 参考文件与固定提交

- V1 43 项覆盖矩阵：docs/evidence/zd-ui-unify03-all-pages/COVERAGE-MATRIX.md，blob 7a6e9764d5b827d3d029e264d8379f910b034196。
- 第15轮候选评审：v2/docs/掌灯V2_第15轮最终产品方向评审稿_20261108.docx，blob fb420b0b457431253ce04c8f4a488eb300ec5c67。
- 第14轮四页原型：v2/design/round14/02_四页面原型/掌灯V2_第14轮四页面三路线对照_20261106.html，blob 8b0acd8f620f6030ef385c4d94f9ad4575f0395b。
- MMLR标准：v2/construction/V2_MMLR_CONSTRUCTION_STANDARD.md，blob e4367b216ea7667cfedf1a53b1fe693333b93967。
- 文件历史最终核验：v2/construction/FILE_HISTORY01_FIX02_REPORT.md，blob 1f7be8aaee2f43e5ada923e0c45a822221c53856。
- UAT02可见操作矩阵：v2/verification/V2_WIN11_VISIBLE_UAT02_REPORT.md，blob 7772b3bba12f94aa4b9744f3168b0d5ccc9bd9b9。
- 设置持久化独立支线：v2/construction/SETTINGS_PREF01_REPORT.md，blob 9125c7f7c56c03d4062c4141798f4f928ad49cdd。
- V03B诊断：v2/construction/V03B_DIAGNOSTIC01_REPORT.md，blob 5b4dff10bff2dbd664ef8afbe1e6931ce4fd9da0。

本路线供总控审议，不是新施工任务，不冻结技术架构、视觉方向或产品范围。

## DEVICE-CORE-CLOSURE01 收口结果与后续边界（2026-11-19）

本批源于 `v2-device-core-closure01` @ `828f8f3aacb71221d0ab59bbf916dc866f942dec`（产品基线 `v2-device-core04` @ `9e765025119fcabcd1437372d8d1f968ba4d0060`）。只修复已有设备安全与交互问题，不授权启动下一模块。

- 已用隔离程序证据收口：导出文件所有权和竞态清理、确认时健康报告快照新鲜度、健康记录事务/异常反馈、离页异步状态与弹窗失效、趋势截断提示绑定、CD-07 参数错误与 objectName。
- 仍未完成：硬/符号链接测试夹具受当前 Windows 策略限制（SKIP）；真实可见设备窗口、尺寸、DPI、焦点、实际截图及进程资源观察 `BLOCKED / NOT_RUN`；原生 Git clone/fetch `BLOCKED`。
- 长期责任原样保留：PR-01 长历史查询、PR-02 重复趋势扫描、PR-03 实验模式隔离/多连接、PR-04 GUI 同步采样、DG-01 ShellBridge 与实验资产/发行包治理；未实测前不宣称性能缺陷已证实或已修复。
- CD-05 文件信号/重复导航守卫仍属集成治理。CD-06 历史描述勘误已在 CORE04 报告注明且保留原文。V03B `UNRESOLVED`、FILE-CORE03 `LOCKED`。
- MMLR：Model `PASS`（隔离程序范围），Material `PARTIAL`，Lighting 程序性 `PASS`、人工体验 `PARTIAL`，Rendering `BLOCKED / NOT_RUN`。
- 本批 V2 292 PASS / 4 SKIP；指定 V1 相关 168 PASS / 1 SKIP；V09 50 PASS / 30 SKIP。完整矩阵、报告和原有来源索引均保留；未立 APP-CORE01。

总控与 Antigravity 复审前停止，不以本批结果解除其他 UAT 或执行锁定。


## APP-CORE03 后续责任（2026-11-19）

- 本批完成受控固定替身模拟执行和三项前置安全修复；只证明隔离 SQLite、合成应用目标及程序性 QML 路径。真实程序启动、窗口激活、可见 GUI、焦点、尺寸、人工确认节奏均 NOT_RUN。
- 先由总控独立审查本批身份/事件/审计安全证据；不因单批代码通过而立项 APP-CORE04。
- APP03 的跨 SQLite 连接触发器测试不能代表任意外部进程或正式库竞争安全。未解决状态、部分提交和退出生命周期继续保留观察责任。
- 保留 43 UI 稳定 ID 与所有历史责任；V03B 仍 UNRESOLVED，FILE-CORE03 仍 LOCKED；V1 冻结。无分支合并、发布或视觉路线冻结。
- 本批实测：APP01/02/03 定向 59 PASS / 2 SKIP；V2 351 PASS / 6 SKIP；指定 V1 246 PASS / 4 SKIP；V09 50 PASS / 30 SKIP。根级宽口径临时副本测试的 22 项失败另列为非门禁未归因证据，不混入上述结果。

## APP-CORE04 更新（2026-11-19）

- 已实现范围只限 `--dev-isolated-db --dev-window-lab`：临时 SQLite、合成应用/工作空间、有限固定窗口列表、搜索/筛选、完整身份选择、切换预览/确认、V1 一次性授权消费、固定替身结果和任务/审计只读回读。工作空间页仍是配置编辑器；新增运行窗口内工作空间匹配视图，不自动启动应用。
- 自动化：APP-CORE04 定向/QML 36 PASS；APP01—03 定向 59 PASS / 2 SKIP（APP03 17 PASS / 0 SKIP）；V2 全量 380 PASS / 6 SKIP；指定 V1 相关 245 PASS / 5 SKIP（新增 skip 是当前受限运行时无法创建 Tk 窗口，无失败），另有 workspace/navigation 子集 3 PASS；正确 V09 目录 50 PASS / 30 SKIP。另有一次错误目录根级诊断 22 FAIL / 767 PASS / 15 SKIP，作为非门禁记录保留，不能当作 V09 结果或归因本批。
- MMLR：Model 隔离程序路径 PASS；Material / Lighting 只有程序性 PARTIAL；Rendering NOT_RUN。未运行真实可见窗口、真实窗口扫描、前台激活或尺寸/DPI/性能检查。V03B 仍 `UNRESOLVED`，FILE-CORE03 仍 `LOCKED`；V1 冻结，未合并或发布。
- 下一步推荐仍交总控确定；本报告不授权真实桌面或另一个施工批次，也不冻结视觉路线。
- APP04 最终定向与全量日志均加入源码来源核验；APP01—03 pytest 输出标有早先工作目录的测试模块，经 SHA-256 证明与当前 APP01—03 测试文件字节一致。额外 900×650 / 1366×768 检查只通过离屏 Qt 逻辑尺寸属性断言，不能销账可见 GUI、焦点、遮挡或实际操作。


## APP-CORE-CLOSURE01 更新（2026-11-20）

- APP-CORE01—04 的隔离应用目录/预览/替身执行/固定窗口任务链进行了有限收口。BUG-01/02/03a/03b/05、BUG-04/06/07、UI-01 与 HYG-01 的逐项状态及证据见 `v2/construction/APP_CORE_CLOSURE01_REPORT.md`。不增加功能模块或改变视觉路线。
- V2 全量 401 PASS/6 SKIP；APP01—04+收口定向 107 PASS/2 SKIP；V1 指定回归 244 PASS/6 SKIP；V09 50 PASS/30 SKIP。可见 GUI、真实程序启动、真实窗口扫描/切换均 NOT_RUN。
- 指定 V1 回归本次为 244 PASS/6 SKIP；6 项分别为 2 项 Tk 导航测试因环境找不到可用 tk.tcl、2 项时区适用性测试和 2 项延期 Windows 原生行为测试；不安装或修补系统依赖。APP04 定向报告计数 37 应校正为 36。
- APP03/04 非门禁 804 项历史结果（22 FAIL/767 PASS/15 SKIP）仍为未归因责任；不纳入本次 V2 回归计数。V03B 保持 UNRESOLVED，FILE-CORE03 保持 LOCKED；PERF-01、RISK-01 继续延期。


## KNOWLEDGE-CORE01 更新（2026-11-20）

- 已实现的纵向子链限于临时私人库中的闪记浏览、搜索、草稿保护、预览确认、保存/回读、删除与清空；不是完整个人资料库。
- 依赖 V1 PersonalKnowledgeService；未修改 V1。用单 owner 串行读写、完整基线快照和一次性确认 token 检出已观察到的漂移。V1 API 没有跨进程 expected-version/CAS；外部并发隔离仍是限制。
- 可见窗口没有获授权，本批 `Rendering NOT_RUN`。后续必须单独完成真实 Windows 可见操作、异常退出清理和隐私审查，再考虑扩大范围。
- 不启动索引、个人技能、AI、剪贴板或正式资料接入施工；V03B 和 FILE-CORE03 锁定保持原状。

## KNOWLEDGE-CORE02 更新（2026-11-20）

- 本批仅完成 #19 的固定合成资料索引纵向子链，并完成 PK01-01/02 的未知写入恢复锁与 close 生命周期整改；不扩展到真实资料、剪贴板、个人技能或 AI。
- 第一层目录搜索 grant 与第二层正文索引 consent 使用 V1 服务并分离撤回；撤回会实际清理缓存，索引/搜索均需显式发起。关闭期间保留未决事实并排空单 worker。仅隔离程序测试证实，不证明任意多进程或真实个人目录竞态安全。
- PK01-03 实测：500 条/32,768,000 字节，清空预览约 131 ms 会占用 owner 线程并产生同量级 heartbeat 延迟；提交步骤约 19 ms，worker 清理和验证约 440 ms。当前方案将实际删除放到 worker，但预览快照的同步成本仍是已知响应风险，后续性能治理留待总控安排。
- 白名单证据：V2 33 模块 437 PASS/7 SKIP；V1 指定白名单 272 PASS/5 SKIP；V09 50 PASS/30 SKIP。TK-INCIDENT-01 的四个 Tk 测试函数/七个参数实例明确排除；offscreen Qt 不用于声称可见 GUI 通过。
- V1 应用回归 107 与 102 项对照：107 基线比 102 基线多五项 `test_window_switch_qml.py`，完整列表见 `v2/app/evidence/KNOWLEDGE_CORE02_APP_SCOPE_RECONCILIATION.md`；本批采用闭合的 33 模块 V2 与明确安全 V1 白名单，既有 APP 历史结果不冲销。
- MMLR：Model=隔离 SQLite、V1 服务及授权/身份/恢复状态程序验证 PASS（限此范围）；Material=索引标签和状态/确认接线有 QML 自动测试，人工观感 PARTIAL；Lighting=授权缺失、拒绝/撤回、取消、部分、陈旧、未知状态有程序证据；Rendering=真实可见窗口/鼠标键盘/DPI/截图 `NOT_RUN`。
- V03B 继续 `UNRESOLVED`，FILE-CORE03 继续 `LOCKED`；其余长期产品责任和个人技能阶段均未开始。

## KNOWLEDGE-CORE02-FIX01 更新（2026-11-20）

- 仅收口现有私人闪记/固定合成目录索引：修复授权字段与 V1 搜索权限事实的对应、共享私库首次身份登记和安全读取；搜索结果在发布前重新核对授权、正文同意、目录身份与操作代次；索引/授权/撤权/清缓存走针对当前对象的一次性确认；未决操作锚点不能通过切换目录解除，并阻止不安全关闭及提前清资源。
- 四项 PK02 疑点均先在固定合成目录/隔离 SQLite、真实 V1 `PersonalKnowledgeService` 链路中加入回归复现；15 项失败、2 项既有安全行为通过。最终知识模块 57 PASS/1 SKIP；完整 V2 显式清单 472 项（465 PASS/7 SKIP）。变更和 RED/GREEN 见 `v2/construction/KNOWLEDGE_CORE02_FIX01_REPORT.md` 与本批脱敏证据。
- 测试安全清单复核纠正：旧标题误报 33 模块，文件实际逐项列出 34；FIX01 另加入 QML 合约与子进程 guard 测试，最终显式清单 36 个模块。TK-INCIDENT-01 的 4 个 Tk 测试函数/7 个参数用例继续排除；V1 白名单逐模块测试并只运行 18 个非 Tk 导航节点。
- 回归：应用安全 102 PASS/2 SKIP；V1 272 PASS/5 SKIP；V09 50 PASS/30 SKIP；`compileall` PASS。跳过限 Windows 对合成硬链接/符号链接夹具的策略拒绝和 V09 已有 Windows 原生探针契约，逐项日志在报告中引用。
- MMLR：Model 在受控隔离 DB、真实 V1 服务与任务令牌/未知恢复状态上有自动证据；Material/Lighting 有 QML 合约和程序反馈证据，人工观感仍未验；Rendering 与真实窗口、鼠标键盘、截图/DPI 均 `NOT_RUN`。稳定 43 个 UI ID 完整且唯一，未新增责任。
- 遗留：不声称任意外部进程/多进程 CAS、正式私人数据、真实 GUI、异常强杀后持久恢复或正式产品长期运行已验证。V1 冻结；V03B 仍 `UNRESOLVED`，FILE-CORE03 仍 `LOCKED`；不进入 FIX02/下一模块。

## KNOWLEDGE-CORE02-FIX01-CLOSURE01 更新（2026-11-20）

- 本次只处理 C01–C03：使用真实 V1 目录登记、正文同意和搜索接口与临时隔离 SQLite 修复授权收窄后合法保留的同意状态；短命只读 `data_version` 观察连接拒绝跨撤权/重授权周期发布旧搜索命中或消费旧确认；迟到的 A 确认/取消回调不再触及新确认 B。
- 验证：7 项 C01–C03 域及 QML 程序交互 RED→GREEN；未知状态保护专项 3 PASS；知识域 61 PASS/1 SKIP；V2 472 PASS/7 SKIP；应用安全 102 PASS/2 SKIP；明确 V1 白名单 272 PASS/5 SKIP；V09 50 PASS/30 SKIP。完整运行及失败中间证据见 `v2/app/evidence/KNOWLEDGE_CORE02_FIX01_CLOSURE01_*`。初次无意包含的 7 个 Tk 节点均由安全 guard 阻止，未创建窗口；随后按四项排除规则重跑 277 个已批准节点。
- MMLR：Model 在固定合成目录、真实 V1 服务与隔离 SQLite 上 PASS；Material 保持原设置与页面路线，QML 对话框/bridge 程序操作 PARTIAL；Lighting 的有效范围、旧授权周期、迟到令牌与未知锁反馈通过定向测试 PASS；Rendering/真实可见 GUI `NOT_RUN`。
- 43 UI 稳定 ID 保持完整；仅更新 #18/#19 的测试计数与收尾证据。仍不覆盖任意多进程 CAS、正式私人资料、真实 GUI或强杀进程后的持久恢复。V1 冻结；V03B `UNRESOLVED`，FILE-CORE03 `LOCKED`。本收尾结束后停止，不启动 FIX02 或其他模块。

## SKILL-CORE01/02 范围与证据更新（2026-11-21）

- 本批只落地工作空间型卡片；按用户任务链先形成卡片→目标绑定与启停→确认预览→配置生成/回读。工作流模板、自动化模板及统一技能管理不属于本批。
- MMLR 当前证据：Core01 和 Core02 的已批准测试范围均由 EE01 在核验过的 Python 3.12.4/pytest 7.4.4/PySide6 6.8.3 环境执行。Core01 20节点 19 PASS/1 条件性 SKIP；Core02 21节点 21 PASS。两批均为 offscreen 程序证据，不是可见窗口验收。
- 新增入口限 `--dev-isolated-db --dev-skill-lab`，与其他实验模式互斥；默认模式不加载 V1 个人技能模板服务。V1 保持冻结，V03B `UNRESOLVED`，FILE-CORE03 `LOCKED`。
- Core02 只在原个人技能页提供“设备信息整理”和“工作空间审批”固定模板；步骤按 V1 示例定义，不可任意编辑/执行。工作空间型技能卡原有能力不降级。确认仅由 V1 创建停用、未授权的工作流配置，并以独立 SQLite 回读；workflow_runs、workspace_runs 与 tasks 均未增加。
- MMLR：Model=V1模板/工作空间身份与权限复核及隔离数据库事实 PASS；Material=沿用既有微光页面与确认组件，未做视觉路线冻结；Lighting=目标选择、取消、旧令牌、未知状态和未执行语义有程序证据；Rendering=offscreen QML程序交互 PASS，可见 Windows GUI、DPI、鼠标键盘仍 NOT_RUN。
- 三项覆盖台账已同步更新 #20–22 的 Core01/Core02 分支证据；43个稳定UI ID的责任集合保留。#34 通用技能管理与 #36–38 工作流中心/审批预览/编辑器不因本批配置生成而销账。
