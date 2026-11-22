# GUI-CLOSURE04 施工报告

## 结论

**程序施工：PARTIAL PASS。真实 Windows GUI 验收：NOT_RUN。**

本批为18项稳定 UI 责任补齐了导航入口、可操作的本地草稿/会话交互和准确的服务状态提示。没有把未接入的自动化、工作流、协调或通用技能执行能力表述成已实现。测试通过不等于这些底层业务服务已接通。

## 基线与身份

- 仓库：`w1608489012-star/zhangdeng`
- 分支：`v2-gui-closure04`
- 开工及回退锚点 Commit：`495a91c5aacdf956ad2f1626b53d3c5c401e6e49`
- 回退锚点 Tree：`8d93e0c8e41295644557c2d5e3f5eda81962db6b`
- 提交前再次从 GitHub 确认分支仍指向上述 Commit/Tree。远端对象以该 Tree 为基准创建，没有覆盖其他分支。
- 本地任务源是无 `.git` 元数据的导出目录。程序测试的 EE01 证据也记录 `native_git_checkout=BLOCKED`。因此本报告不声称本地完成了原生 Git clone、`git status` 或 `git diff --check`。
- 代码、测试与证据提交：`e2ec7949d9d527c80cd9c76c6fb8469139054de1`；该提交 Tree：`76b3beb79d712679e04e449f69f86c6f8fe11732`。本报告作为后续文档提交附加，最终分支 HEAD 以本次交付回执为准。

## 18项稳定 UI 责任映射

| UI ID / 稳定标识 | 页面入口与实际交互 | 服务事实与明确限制 | 状态 |
|---|---|---|---|
| #1 `automation-rules` | 自动化中心“规则中心”标签；可转入编辑草稿 | 未连接规则存储，不能推断规则为空 | 部分实现 |
| #2 `automation-rule-editor` | 规则名称/条件草稿、字段校验、取消 | 保存、授权、启停、触发均禁用；校验不写入 | 部分实现 |
| #3 `automation-rules-activity` | 活动标签及不可读取提示 | 活动来源未接入，不伪造空列表或历史 | 部分实现 |
| #4 `automation-rules-runs` | 运行记录标签及不可读取提示 | 无运行服务，不生成模拟记录 | 部分实现 |
| #5 `automation-workspace-plan` | 独立的规则触发计划标签 | 规则触发链未接入；不借用用户主动工作空间计划 | 部分实现 |
| #36 `workflow` | 工作流中心/草稿列表入口 | 通用持久化与执行服务未接入 | 部分实现 |
| #37 `workflow-approval-preview` | 本地草稿步骤预览弹窗、取消 | 不是审批、授权或已保存版本差异；没有写入 | 部分实现 |
| #38 `workflow-editor` | 受限步骤草稿的添加、移除、排序、校验、取消 | 不是通用工作流编辑器；保存、审批与运行禁用 | 部分实现 |
| #6 `coordination` | 任务协调标签与来源状态 | 协调服务未接入；未将不可读描述成无任务 | 部分实现 |
| #16 `insights` | 只读洞察标签 | 无可核验洞察来源，不生成诊断或推测事实 | 部分实现 |
| #23 `proactive-coordination` | 主动协调标签 | 建议/事件服务未接入；无自动触发 | 部分实现 |
| #28 `scenarios` | 情境建议目录标签 | 情境目录服务未接入，不伪造目录数据 | 部分实现 |
| #29 `scenario-editor` | 情境名称、条件、建议草稿；校验和取消 | 只在页面内存；无正式保存或触发 | 部分实现 |
| #25 `quick-control` | 工作空间、文件、设备、应用等快速入口；打开现有 Ctrl+K | 复用既有 Shell 导航及安全守卫，不建立第二套命令系统，不改权限 | 部分实现 |
| #34 `skills-apps-tasks-skills` | 通用技能目录只读列表 | 读取 V1 `BUILTIN_SKILLS` 声明；启用状态未知、执行资格未核验，不能启动。与个人技能卡分开 | 部分实现 |
| #40 `workspace-clipboard-text` | 剪贴板页显示文本；只有“读取一次”按钮会请求读取；可清除此页显示 | 不监听、不自动读取、不写回、不记正文。测试用探针验证未点击零读取、点击一次只调用一次；未读取真实剪贴板 | 部分实现 |
| #41 `workspace-favorite-add` | 添加常用入口对话框 | 会话内新增；重复项给出反馈，不改变目标权限 | 部分实现 |
| #42 `workspace-favorites` | 列表打开、排序、移除 | 本次页面会话状态；无持久化服务，关闭后不保留 | 部分实现 |

入口统一收敛到现有 `App.qml` 路由和 `requestNavigate`。快捷键分类走 `requestSettingsCategory`，已在设置页时只选择分类；离页时仍经过既有导航守卫。#34 的功能目录入口此前只有空路由，本批 RED 测试复现后将其接到 `skills-catalog`。不会触发重复页面切换或目录执行。

## V1 UI 合同与设置状态继承

- `src/super_brain/automation_rules_gui.py` 的规则列表、活动/运行记录及规则触发工作空间请求预览/用户决定，在 V2 映射为分区结构；没有继承其真实规则写入或触发服务。
- `src/super_brain/workflow_gui.py` 的工作流列表、编辑、预览/审批、运行和取消提供结构参考。V2 当前只提供受限本地草稿和预览，不接 V1 工作流运行接口。
- `coordination_gui.py`、`proactive_coordination_gui.py`、`scenarios_gui.py` 的任务/候选/历史区分和明确用户选择作为状态展示参考；V2 没有这些真实协调/情境服务，因此显示不可读取或未接入。
- `quick_control_gui.py`、`quick_commands_gui.py` 的快速入口和命令查找行为由现有 Shell 与 Ctrl+K 承接，不新增全局热键、监听器或命令执行器。
- `FeatureCatalog.js` 与 GUI-03 `SettingsPage.qml` 的设置说明已对齐实际能力：主题/密度使用 V2 专属偏好；快捷键仅作草稿格式与冲突校验，不保存系统热键；未接入能力不显示为可用开关。功能目录的快捷键分类入口只发出一次设置分类导航请求。
- 剪贴板遵循显式、单次、纯文本读取合同；本批测试通过替身验证调用时机，真实用户剪贴板内容没有被读取。

## RED → GREEN 与测试证据

GUI-04 的 RED 记录保留于 `v2/tools/evidence/`：

- `ee01-20261122T070142999722Z`：8 PASS / 5 FAIL，暴露首轮 QML 状态和程序交互契约不一致。
- `ee01-20261122T070256354101Z`：9 PASS / 4 FAIL，记录中间修正后的剩余不一致。
- `ee01-20261122T072833445259Z`：12 PASS / 1 FAIL，精确复现 #34 功能目录条目仍为 `route: ""`、无法导航到已建成的通用技能目录。
- `ee01-20261122T073220846933Z`：同一13节点清单 13 PASS / 0 FAIL；#34 的稳定 ID 指向 `skills-catalog`，状态仍为只读且不可执行。
- `ee01-20261122T070833046728Z` 保留 GUI-01 对旧目录预期失效的 RED；随后 GUI-01 回归通过，确认新路由与稳定目录责任同步。

## EE01 门禁与最终程序回归

EE01 在 Python 3.12.4、pytest 7.4.4、PySide6 6.8.3 环境中运行；Qt 为 `offscreen`，插件自动加载关闭。所有可执行测试均由 `v2/tools/test_runner.py verify/run <命名范围>` 执行，未直接调用任意 pytest 范围。

| 命名范围 | 精确节点 | 结果 | 最终 Run ID |
|---|---:|---|---|
| `gui_closure01` | 12 | 12 PASS | `20261122T073157374497Z` |
| `gui_closure02` | 15 | 15 PASS | `20261122T073201246571Z` |
| `gui_closure03` | 10 | 10 PASS | `20261122T073217450966Z` |
| `gui_closure04` | 13 | 13 PASS | `20261122T073220846933Z` |
| `skill_core01` | 20 | 19 PASS，原有 Windows symlink 测试 1 SKIP | `20261122T073225016268Z` |
| `skill_core02` | 21 | 21 PASS | `20261122T073238548790Z` |
| `skill_visible_fix01` | 6 | 6 PASS | `20261122T073250234084Z` |
| `efficiency_smoke` | 15 | 15 PASS | `20261122T073257391275Z` |

合计 **112节点：111 PASS、1项既有环境 SKIP、0 FAIL、0 ERROR**。跳过原因为当前 Windows 测试环境不能创建测试 symlink；对应拒绝及路径安全断言仍执行。每个最终范围的 collection、run 原始日志与 JSON 摘要均随交付保留。

新增 `gui_closure04` 前后对照：GitHub 父提交 `approved_nodes.json` blob `6378419c0cd4d48f3822d5e4713acab7872f88ff` 含 1,101 个精确节点；提交清单为1,114个。按 scope 和完整节点字符串进行多重集合比较，父节点删除或改写为0，仅增加 `gui_closure04` 13节点。五个 `static_only` 的执行权限未变。

以下五范围只做 EE01 静态清单核验，均 `STATIC_VERIFIED` 且 `execution_status=NOT_RUN`，未启动其测试：

| 范围 | 清单节点 | 状态 |
|---|---:|---|
| `v2_full` | 479 | STATIC_VERIFIED / NOT_RUN |
| `knowledge` | 62 | STATIC_VERIFIED / NOT_RUN |
| `app_security` | 104 | STATIC_VERIFIED / NOT_RUN |
| `v1_safe` | 277 | STATIC_VERIFIED / NOT_RUN |
| `v09_safe` | 80 | STATIC_VERIFIED / NOT_RUN |

附加检查：`compileall` PASS（退出码0）；对24个改动代码/测试/清单文件的尾随空白检查0项；`git diff --check` 因导出目录缺少 `.git` 返回129，标记 BLOCKED，没有将等效空白检查冒充 Git 检查。源码和选定证据的脱敏扫描检查56项、命中0项。相关日志为 `GUI_CLOSURE04_COMPILEALL.log`、`GUI_CLOSURE04_GIT_DIFF_CHECK.log`、`GUI_CLOSURE04_NODE_INVENTORY.log`、`GUI_CLOSURE04_EVIDENCE_SCAN.log`。

## 四组施工结果

1. **自动化与工作流：PARTIAL。** 规则草稿字段、校验与取消；活动/运行/触发计划区的未接入状态；受限工作流步骤增删排序、草稿预览及取消。保存、授权、自动触发、审批与执行均未接入或禁用。
2. **协调、洞察与情境：PARTIAL。** 任务、洞察、主动协调、情境目录分区清晰，缺少数据源时显示不可读取；情境规则支持本地编辑、校验、取消。没有合成“真实任务”、诊断或建议事件。
3. **快捷控制与通用技能目录：PARTIAL。** 快捷控制复用导航与 Ctrl+K；目录使用 V1 内置技能声明且只读，启用/执行资格保持未知。
4. **剪贴板与常用入口：PARTIAL。** 剪贴板明确点击一次才读取，页面内清除不改系统剪贴板；常用入口支持会话内添加、排序、移除和导航，不持久化。

## MMLR 与验收边界

- **Model：PARTIAL。** 只把有实际服务依据的内置技能声明和用户触发的剪贴板读取接入桥接；未接入模块保留不可用/未知契约，业务层不创建规则、运行或自动化事实。
- **Material：PARTIAL。** 新页面复用现有微光调色令牌、`SectionCard`、`StatusNotice`、公共导航、滚动结构；未批准 A/B/C/R 视觉路线，不做全站重画。
- **Lighting：PARTIAL。** 草稿、未接入、不可读取、取消、无持久化、未知执行资格均有明确文案，危险/未授权操作禁用。真实 Windows 对比度和键盘体验尚未验收。
- **Rendering：程序测试 PASS / Windows 可见验收 NOT_RUN。** 13项 offscreen QML 程序测试包含 900×650 与1366×768逻辑尺寸页面加载/纵向滚动检查。没有真实显示器、DPI、鼠标键盘、窗口关闭或截图证据；不能据此称真实界面验收通过。

## 变更与剩余缺口

本批没有修改 `src/`、V1 `main` 或 V1 原有测试。源代码提交路径包含：Shell/Bridge 路由、设置与功能目录同步、7个新 QML 页面、2个窄 Bridge、工作空间会话路由白名单、13节点定向测试和 EE01 白名单/清单扩展；精确路径与 blob SHA 可在下述提交树中查验。

尚未提供的底层能力包括：规则持久化/授权/定时与触发、规则活动与真实运行记录、规则触发工作空间计划、通用工作流持久化/审批/幂等执行/恢复、任务协调与洞察来源、主动协调与情境服务、通用技能启停和执行资格服务、常用入口跨重启偏好。上述不是本批已完成项。

V1 的五个禁止 Tk 节点仍未执行；`v2_full` 和其他 `static_only` 范围仍未执行。无真实 Windows GUI、DPI、截图和退出清理证据；这些责任留给后续授权的 GUI 可见验收批次。

持续边界：V1 冻结；不接触正式用户数据，不启动真实应用、技能或工作流，不写真实文件，不注册全局热键，不监听剪贴板；V03B 继续 UNRESOLVED，FILE-CORE03 继续 LOCKED。未合并、未发布。

## 回退

回退锚点为 `v2-gui-closure04` 施工父 Commit `495a91c5aacdf956ad2f1626b53d3c5c401e6e49` / Tree `8d93e0c8e41295644557c2d5e3f5eda81962db6b`。本批仅在独立分支增加提交；需要回退时由总控审阅后将该分支指针恢复到该锚点，不触碰 `main`。
