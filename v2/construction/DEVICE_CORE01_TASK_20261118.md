# 掌灯 V2｜DEVICE-CORE01 设备监测与档案首个纵向切片

日期：2026-11-18
状态：待 Codex 执行；本文件不代表功能已实现或已验收。
唯一施工分支：`v2-device-core01`
唯一产品基线：`v2-file-lab-mmlr-uat04` @ `d52fa5b0758174f4b343fe1fa7cd9a82b98c43d2`。任务书提交后的远端 SHA 由总控提供。开工前核对 ref、commit、tree、父提交及运行源码与基线关系；有漂移先报告，不覆盖、不强推。

## 0. 目标：从样机收口进入原设计书落地

“灵活的胖子”不是四页样机：已批准的 V1 功能范围继续继承，功能丰富、按需呈现、响应轻巧、状态可信。每批交付一个真实可操作的功能纵向切片；模型、材质、灯光、渲染联动，不做空页面。

依据：
- 当前分支 `v2/verification/V2_COVERAGE01_43_UI_MATRIX.md` 第7项 device-profile、15项 home、8项 device-trends、14项 health-records，以及功能总台账的设备/健康链；本批完成设备档案与基础监测的明确子集，趋势/健康记录/健康确认逐批落实，不能提前标为完成。另参照 V1 `docs/evidence/zd-ui-unify03-all-pages/COVERAGE-MATRIX.md`、`src/super_brain/app.py` 中 `_show_monitor_home`、`toggle_monitoring`、`_render_sample`、`open_device_profile`、`open_trends`、`open_health_records` 的已有职责。
- 只读参考 `v2-construction-mmlr-standard01` 的 `v2/construction/V2_MMLR_CONSTRUCTION_STANDARD.md`；不要合并该分支。
- 第12、13轮研究原稿已由总控在资料库找到，但尚未完整归档到当前 GitHub 树；二者不是冻结需求。优先使用已批准 V1 继承范围及已知设计依据，不因候选缺失发明需求；第15轮 A/B/C/R 仍待产品负责人裁决。不得声称全部设计书已经落地。

## 1. 本批用户可见成果

从首页进入设备与档案入口 → 看到明确的数据来源与设备事实 → 用户启动监测 → 查看 CPU 使用率、频率、内存使用、物理内存总量及供电状态（只展示 V1 确能读取的字段） → 看到采样时间、等待首个/下一次样本、不可用原因 → 暂停监测并确认不再新增样本 → 返回首页看一致的监测状态 → 关闭并释放资源。

必须是可运行的 V2 Qt Quick/PySide6 页面与真实业务接线，不是贴静态卡片、造模拟百分比或只交后端测试。真实来源与合成测试来源严格分开，UI 清楚标示。首个样本 CPU 使用率可能不可用；不得以 0% 代替未知；不可用的频率、内存、供电及系统身份不得靠品牌规格或字符串猜测。设备档案支持查看/显式刷新自动采集事实与来源，不能用历史用户确认机型当本机检测结果。

## 2. Model：复用 V1 真实能力，控制生命周期

优先复用固定基线 V1 模块（只读引用，不修改）：
- `src/super_brain/sampler.py`：`create_system_sampler()`、`WindowsSystemSampler.sample()/device_facts()`、不可用 sampler；既有 CPU/memory/power 本地只读 API，保留 `Sample` 范围校验和 unavailable_reasons。
- `src/super_brain/models.py`：`Sample` 的时区、monotonic_seconds、有效范围。
- `src/super_brain/monitor.py`：`MonitorController.start/tick/pause`、采样/异常事件持久化；`config.py` 的 `MonitorConfig` 默认10秒采样、60秒观察窗。必须注意采样不等于诊断结论，异常规则只作既有本地实验数据，不在本批开诊断执行/修复。
- `src/super_brain/device_profile.py`：优先 `DeviceProfileService.refresh_automatic_facts()`。**initialize_profile() 会写一项历史硬编码的“惠普光影精灵6 Pro”人工目标机型说明，不能在通用 V2 实验初始化时无条件调用、复制或展示为当前机器事实。** 必须保留自动/人工/推断/未知来源的区别。
- `src/super_brain/storage.py`：沿用现有 V1 schema `samples`、`device_facts` 及相应查询，不开新数据库结构。

重要：V1 MonitorController.tick 为同步采样并写库；close() 会关闭其持有的 store。V2 需明确 store 唯一所有权、线程归属、关闭顺序；若复用共享隔离 store，不得由 monitor 和 workspace 重复关闭，不在其他线程访问线程绑定的 SQLite 连接。使用一个受控定时器/单一采样通道，有重入保护与有界队列，必要时采取有依据的线程隔离，避免长 API 调用阻塞 UI；不得每个页面创建新 timer 或切页自动叠加采样。采样暂停、切页策略、继续/停止及退出语义明确且可测。本批默认采用前台、用户显式开始、无隐藏常驻、关闭应用即停止的实验行为；如允许切页后同一会话继续，须可见状态同步、可停止且不新增后台服务。

本批新增显式隔离设备实验模式（建议 `--dev-isolated-db --dev-device-lab`，按现有 mode 契约接入；与 FILE-LAB/PLAN-LAB 互斥，默认演示不自动采样）。自动化和合成 GUI 用可注入确定性 sampler，经真实 V1 controller/store 路径；实际 Windows 只读采样只在隔离设备实验模式、操作者显式开始/刷新后使用原 V1 允许的最小本机指标；禁止读取文件目录、进程命令行、用户名、设备序列号、网络信息或个人资料，禁止联网、提权、安装工具、系统修改。采样记录只进临时隔离库；日志/截图公开证据使用合成设备显示或脱敏的受准字段，不提交可识别机器信息。没有权限或 API 失败就标 unavailable/BLOCKED，保留真实结果，不能使用合成值伪装实测。

## 3. Material / Lighting：产品呈现

沿用当前微光语义令牌、现有公共组件和侧栏稳定路由；首页导航/设备摘要和设备档案应共享同一事实源及模式状态。只新增必要的设备入口与实际内容，其他未接入功能仍诚实标识；不为未施工的健康/趋势批量造空壳。不擅自选 A/B/C/R、重画全站或合并 SETTINGS-PREF01。
- 常用信息：CPU、内存、供电、最后采样时间、开始/暂停；详细档案及来源/不可用原因按需展开，界面不能满屏工程术语。
- 未监测、等待样本、采样中、已暂停、不可用/过期、采样失败要有明确文字状态，不能只靠颜色。旧值保留时标明采集时间/陈旧状态，不暗示仍在实时更新。
- 清晰可见焦点、按钮可达/禁用理由、Tab/Shift+Tab/Enter/Space/Esc 按现有控件语义，900×650 下滚动可达；1366×768 下合理信息密度。真实观察点击、切页、返回及暂停反馈，不仅检查对象存在。

## 4. Rendering 与“灵活”证据

在真实 Windows 可见 Qt 窗口运行两种指定 Qt 逻辑尺寸 900×650、1366×768，记录 Win32 客户区、DPI、截图画布，单位不可混用。按同一条任务链实际操作；至少一次在获准开发/测试环境用现有 sampler 真实只读观测（若环境无法采样，标明 BLOCKED 并用明确合成模式继续验证，不伪造）。验证两次及以上采样、暂停无新增样本、继续不会叠 timer、切页状态一致、退出后无回调/进程/临时库残留、首次样本缺失与系统 API 错误行为。实际观察运行期间界面响应，记录环境、采样间隔、各次采样耗时、启动/页面/按钮响应及进程 CPU/内存等可取得数据，区分测量方法与限制；不捏造性能目标或保证，不拿无负载一次测量宣称高性能。若观察到卡顿，记录可复现步骤并进行本批最小修复，不以高频轮询强求“实时”。

新增定向测试覆盖模式默认不可采样、隔离库、采样/暂停/恢复/退出、缺失与异常、档案来源/刷新、timer 去重、共享 store 生命周期、UI 状态/数据绑定与非设备模式回归。必要的真实缺陷保留 RED→GREEN；V2 全量基线 UAT04 213 项（212 PASS/1 SKIP），本批重跑实际数量与结果；指定 V1 快捷命令/V03C/V04C、相关设备采样/监测测试与 V09 执行并记录，compileall 和授权改动 diff --check。真实图像无法保存标 BLOCKED，未运行项 NOT_RUN。截图清单绑定准确源码 SHA；offscreen 不能抵扣真机渲染。

## 5. 变更边界与后续未覆盖责任

允许 V2 device domain/bridge/QML、必要的 main/shell mode 与导航/首页接线、对应定向测试及施工证据、局部更新 COVERAGE01 对应状态；精确列出改动。不得修改 V1 main/src/tests、正式用户库、现有文件与工作空间核心逻辑；不做真实程序启动、重命名、系统诊断/修复、后台常驻、自动化、安装发布，不扩大权限。不合并独立设置分支，不冻结技术栈/视觉。

UAT03/UAT04 的 PARTIAL 始终保留：同名 workspace 高亮/Enter 身份一致、焦点恢复、历史详情组合；FILE-LAB 只读历史并发观测缺口、空详情修复后可见复验、Enter 导航一致性、窄窗可达；两批的 Windows 11 系统身份、DNS 原生干净检出缺口。V03B 八项执行失败 UNRESOLVED，FILE-CORE03 LOCKED。禁止借本批测试销账。

## 6. 交付停止条件

提交 `v2/verification/DEVICE_CORE01_REPORT.md`、真实窗口证据与 manifest、合成/真实来源核验、采样/资源实测、相关测试和静态检查、43 UI/功能台账对应条目状态。一项一证据：MMLR 分层 PASS/PARTIAL/FAIL/BLOCKED/NOT_RUN；不隐瞒初始失败、环境限制、未施工的趋势/健康全部能力。最终读回远端 ref、commit/tree/blob，列完整路径及源码/证据 SHA；原生 fetch/clone 如仍 DNS BLOCKED 单独记载。

完成后停止交总控审查；不得自启 DEVICE-CORE02 或其他批次。下一批按实际成果接入历史趋势、健康记录与相关确认流程，随后按原有完整产品台账推进应用/窗口、个人效率、规则与工作流等。
