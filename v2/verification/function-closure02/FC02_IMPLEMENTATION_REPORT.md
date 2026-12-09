# FUNCTION-CLOSURE02 实施报告

日期：2026-12-09（Asia/Taipei）
分支：`v2-final-batch05-layout-redesign-implement01`
状态：本地施工候选，等待总控初审及 Google 定向复审。FUNC-15 仍为 **PARTIAL**。

## Git 身份

| 项目 | 身份 |
|---|---|
| 获准产品基线 Commit | `3f55476b5b543bd3c2ee5ae968b27ef312ad84b6` |
| 获准产品基线 Tree | `c9db7d1e4140d19ff8e1730a016d518d16dd6bbb` |
| 获准产品基线 Parent | `a590d841861a01643270467679a68c0ce888bf76` |
| 获准产品基线 App Tree | `ec6de214ca8e55d30346c8c29378c03d00036f01` |
| 施工前 Evidence HEAD | `d1893aa1c06279613ae785538f9baab7fdee75a5` |
| 本轮产品 Commit | `8d3789d0faab5e734ea731b46889c37ef12c0be9` |
| 本轮产品 Tree | `63564f747f4f99c3e48a8f8938a73b1e226ae1f1` |
| 本轮产品 Parent | `d1893aa1c06279613ae785538f9baab7fdee75a5` |
| 本轮 App Tree | `d96a9d5e387a2ff7728c0f3807aace525fca06af` |

工作树起始洁净；产品提交仅包含下列九个已批准 V2 文件。未改 V1、正式测试、Pin、runner、安全插件、approved_nodes 或数据库 schema。 本轮产品提交直接承接施工前报告归档 Evidence HEAD `d1893aa1c06279613ae785538f9baab7fdee75a5`；产品功能基线仍为 `3f55476b5b543bd3c2ee5ae968b27ef312ad84b6`。本轮源码补丁以 Evidence HEAD 为 diff 起点，避免把既有归档文件差异计入施工差异。

## 责任结果

| 责任 | 处置 | 证据与边界 |
|---|---|---|
| FC02-A1 应用页布局 | **FIXED** | 正式产品 QML 在 1366×768 双列及 900×650 单列显示；两张卡片完整位于内容宽度内。蓝天/星夜与标准/紧凑合计24张候选截图。 |
| FC02-A2 工程原因展示 | **FIXED（源级映射；状态覆盖有限）** | 应用原因继续从实际 Bridge 行读取，并经既有 `ProductText.statusMessage()` 面向用户展示；原始 Bridge 状态及诊断数据不改。未对全部故障原因做服务故障注入，不能据此声称所有异常文案均已验收。 |
| FC02-A3 正式装配 | **FIXED** | `main.py` 的正式 `product_mode` 路径装配登记适配器并回读登记项；实验 fixture 只在隔离模式绑定。Qt6 正式模式探针观察到产品模式与服务均已启用。 |
| FC02-A4 应用路径安全 | **PARTIAL / 实机阻断** | 保留冻结 V1 路径检查，增加对用户原始路径及解析后路径的祖先重解析点检查，再检查叶节点属性。合成有效路径、无效路径、缺失路径及登记拒绝通过；Windows `mklink /J` 返回拒绝访问，祖先 Junction 复验为 **ENV-BLOCKED**。没有扩大应用启动授权。 |
| FC02-B 快捷入口 | **FIXED（程序化 Qt 交互）** | 新增 Bridge 只读导航解析：复核选中/持久化工作空间身份、快捷入口关联、启用状态、命令类型、动态目标及版本；只返回审核过的路由数据。实际 Qt 鼠标事件使 `ui.feature.home` 从工作空间导航到首页；导航仍走 App.qml 原有草稿守卫。真实键盘事件建立 dirty 草稿后尝试快捷入口，确认弹窗出现，页面与草稿保留；选择继续编辑后草稿仍在，随后用既有保存合同恢复合成档案。未产生执行 token 或目标程序启动。 |
| FC02-B 收藏/剪贴板预设数据态 | **VERIFIED（展示与装配）** | 合成工作空间经产品服务关联收藏、快捷入口及剪贴板转换预设；工作空间页截图与探针均观察到三类记录。剪贴板正文未读取。FC01-B 已有的八项安全/交互证据按令继承；本轮没有把空态截图作为有数据行为证明。 |
| FC02-C 文件整理规划卡片 | **FIXED（获准只读阶段）** | FilesPage 增加唯一获准的规划卡片；只对当前已授权搜索结果提供扩展名归类建议、目标位置、冲突/未知状态、会话纳入选择、取消及重新核对。无 JSON 偏好、无持久化规划模型、无写入执行入口。 |
| FC02-C 只读安全 | **程序化合成验证通过；真实重解析点 ENV-BLOCKED** | 正式产品隔离 profile 的8种主题/密度/视口场次均生成单项 READY 规划。规划操作新增任务0、审计0、SQLite `total_changes` 0，合成源文件快照不变。独立隔离探针覆盖多条结果、目标冲突、排除、五分钟过期、取消、撤权后失效。Junction 场景未能建立，保持环境阻断，不宣称竞态/链接安全已原生通过。 |
| 文件整理执行层 | **设计交付；未施工、未授权** | 详见 [FILE_ORGANIZATION_EXECUTION_DESIGN.md](FILE_ORGANIZATION_EXECUTION_DESIGN.md)。14项合同均作为未来执行层门禁；没有 `file.organize` 执行能力，没有文件移动、复制、建目录、删除或重命名。 |

### 本轮产品源码

- `v2/app/domain/file_search.py`
- `v2/app/domain/user_application_workspace_lab.py`
- `v2/app/domain/workspace_associations.py`
- `v2/app/file_search_bridge.py`
- `v2/app/main.py`
- `v2/app/qml/App.qml`
- `v2/app/qml/pages/AppsPage.qml`
- `v2/app/qml/pages/FilesPage.qml`
- `v2/app/qml/pages/WorkspaceCorePage.qml`

保留43项既有稳定入口及 V0.16 页面体系；没有新增导航入口或业务权限。

## 验证结果

使用官方解释器 `D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe`：Python 3.12.4、PySide6 6.8.3、Qt 6.8.3。隔离正式产品装配探针在 Windows 上加载实际 `v2/app/main.py` 与生产 QML，使用全新临时 `LOCALAPPDATA`、`APPDATA`、`TEMP`；QML 运行平台为 offscreen，不是人工原生窗口验收。

- 24张最终截图：Apps、Workspace、Files，各自覆盖1366×768与900×650、蓝天/星夜、标准/紧凑；通过 SettingsPage 的真实设置控件切换并核验状态。字体使用已安装的 Microsoft YaHei UI；截图矩阵见 [SCREENSHOT_INDEX.csv](SCREENSHOT_INDEX.csv)。
- 最终 QML 探针：**PASS**；QML warning count 0。Qt 仍记录一条信息级提示：PySide6 wheel 未附带字体目录；本探针显式注册系统中文字体。该信息不是零日志声明。
- 合成工作空间数据态：收藏、快捷入口、剪贴板预设三类记录均在工作空间关联页可见。
- 应用登记：对合成 `.exe` 形状文件使用产品 Bridge 与实际确认按钮；取消确认后目标数不变，明确确认后新增一个 disabled、未授权目标；重复登记拒绝，工作空间目标未变化，未启动目标程序。FileDialog 人工选择仍待 Grok Bot 原生验收。
- 草稿保护：通过 Qt 键盘事件形成真实 dirty 草稿，实际点击快捷入口；守卫弹窗阻断导航，继续编辑后草稿保留。该动作不是直接发送 QML 信号。
- 文件整理计划：只读取当前授权搜索结果；搜索本身按原合同产生任务/审计，单独规划操作的任务、审计及数据库变化增量均为0。无正文读取、真实文件更改或可执行任务。
- 隔离运行探针：**PARTIAL**，仅因创建 Junction 被系统拒绝（Access denied）；其余合成文件、冲突、撤权、过期及零写入检查记录在 `fc02_isolated_runtime_probe.json`。
- 变更的5个 Python 文件语法编译通过。
- PySide6 `pyside6-qmllint` 对4个受影响 QML 文件退出码0；报告有698条 warning 行，未作为“无警告”通过；完整输出为 `qmllint_final.txt`。
- `git diff --check` 通过。
- 没有运行正式 pytest、EE01、static_only；没有访问真实用户数据、真实剪贴板或真实应用程序。

失败的早期探针原样保留为 `fc02_product_qml_probe_harness_fail_*.json`，它们记录了探针夹具/焦点问题并被后续 **PASS** 候选取代，不作为产品失败或通过证据。

## Pin 影响（只读复算，未同步）

以 `test_scopes.json` 中的实际文件身份为准，并严格使用 runner 的 `canonical_runner_hash()` 规则：baseline 为25个失配批准范围、328个唯一节点、59个唯一失配源码文件、222条真实失配 Pin 引用；本候选为25个范围、328个节点、61个文件、231条引用。

本轮造成9条新失配引用、涉及2个文件、9个 scope 引用；按 `approved_nodes.json` 并集计90个节点身份，这些范围/节点本已包含在历史失配基线内，没有新增失配 scope 或节点身份。两个新增文件 Pin：

- `v2/app/domain/user_application_workspace_lab.py`：`dfee970f243d072409f000f754bfbea3d43fa69b58e141249d27d6b9323fd46f`，6条引用。
- `v2/app/file_search_bridge.py`：`e4c5e7b7a653c66ce06de3184209968c1f5a42e71572be0a351d38eb3b7030dc`，3条引用。

全部9个变更产品文件直接出现在24个批准范围、57条引用中；其中48条在施工基线时已失配。本轮没有更新任何 Pin。canonical runner SHA 保持 `17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534`；5个 static_only 范围/1002节点保持锁定且未运行。

可机器复核的差异见 [PIN_IMPACT.json](PIN_IMPACT.json)。

## 未完成及保护项

- Windows Junction/符号链接权限受限，应用祖先 Junction 和文件整理重解析点验收待合法 Windows 环境；不提权、不改 ACL。
- Windows 原生 FileDialog、鼠标键盘人工操作、DPI 和人工视觉验收待 Grok Bot。
- 不代表正式 pytest/EE01 或全量批准范围已通过。
- FUNC-15 维持 PARTIAL；执行层需要 Google 独立安全设计审查及总控书面授权。
- FILE-CORE03 继续 LOCKED；DEF-08 继续 PARTIAL；没有解除其他冻结/挂账。

## 文件目录

- `probes/`：两支可复现隔离探针。
- `fc02_product_qml_probe.json`：本轮最终 Qt6 QML 原始结果。
- `fc02_isolated_runtime_probe.json`：本轮最终隔离文件系统结果。
- `screenshots/final_qt6_8_3/`：24张最终矩阵截图。
- `SOURCE_DIFF.patch`：产品基线至产品提交的精确差异。
- `SHA256SUMS.txt`：证据目录文件校验值。
