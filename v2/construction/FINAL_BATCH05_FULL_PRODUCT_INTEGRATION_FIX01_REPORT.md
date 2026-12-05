# FINAL-BATCH05-FULL-PRODUCT-INTEGRATION-FIX01 报告

日期：2026-12-05
分支：`v2-final-batch05-layout-redesign-implement01`

## 1. 结论

本轮完成 DEF-01 持久化身份恢复，以及 DEF-02、DEF-03、DEF-04、DEF-05、DEF-07 的限定业务接入修复和隔离验证。DEF-06 的运行时设值、非法值拒绝及 UI 回读通过；但隔离环境拒绝原子替换偏好文件，重启后的持久恢复未通过，因此 DEF-06 状态为 **PARTIAL / ENV-BLOCKED**。整体不宣称完成，不构成发布就绪结论。

使用正式模式服务装配及合成隔离档案；另使用获准实验模式验证实验卡片、权限和启动预览。未访问正式用户档案、真实剪贴板正文或真实文件内容，未启动合成应用，不启动设备监测，不执行工作流。探针为程序化/隔离运行证据，不等同于可见 Windows GUI 验收或 EE01 正式范围回归。

## 2. Git 身份与工作树

开工基线：

- 基线 Commit：`0f2a6b64ae54f67f7b7f0d1760df9665583832ef`
- DEF-01 Commit：`462a91afc4561af8f94e65f9aaf3747e01e78d50`
- DEF-01 Tree：`43eeec1d32d0adb55f09ddd9ccc53ff42d61438b`
- DEF-01 Parent：`0f2a6b64ae54f67f7b7f0d1760df9665583832ef`
- 本轮 DEF-02 至 DEF-07 产品提交：`6f2a22e305f023a0893097fd4d4775dbe8db6dfc`
- 产品 Tree：`3a7c45c69762b23925eed21b6d7757c36a3f59d1`
- 产品提交 Parent：`462a91afc4561af8f94e65f9aaf3747e01e78d50`
- 产品 App Tree：`c5e89ec7533d34b5765e0431bcc9ba994ac117d3`

最初产品基线身份与正式审计指定身份一致，19 项审计归档文件的 SHA-256 清单已逐项核验。产品差异分为 DEF-01 单独提交与 DEF-02 至 DEF-07 单独提交。最终报告另行提交；其提交身份列入外部交付包 `PACKAGE_METADATA.json` 与本地回执。

## 3. 缺陷整改矩阵

| 责任 | 处置 | 根因与实施 | 实际证据 / 限制 |
|---|---|---|---|
| DEF-01 持久化重启安全 | **GREEN** | 工作空间持久标记可能指向已删除身份。修复集中在 `persistent_app_workspace.py`、`workspace_core.py`、`workspace_core_bridge.py`：选择标记与存活对象核验；删除当前/默认对象时以事务方式选择后继；只在存在独立可证明存活对象时修复悬空标记；无可证明对象时拒绝并保持数据库字节不变；至少保留一个工作空间。 | `evidence/def01/formal-red-green/` 保存正式模式 RED/GREEN 原始 JSON 与日志及事实核验。覆盖全新启动/重启、创建第二工作空间、删除非默认/初始默认/当前选中、拒绝删除最后对象、多次重启、历史悬空标记有存活对象与无存活对象。无法核验的孤立身份被拒绝，前后数据库 SHA 相同。仅合成库。 |
| DEF-02 工作空间启动预览 | **PASS（仅预览）** | QML 入口原先将预览资格绑定于固定实验工作空间 ID。改为根据实际用户应用 Bridge 可用性及已有 `canPrepare` 条件显示；保留 dirty/stale 阻断。服务继续校验目标身份与授权。 | 第二工作空间有独立 ID 和保存目标；未登记目标、无授权预览均拒绝；显式合成授权后预览进入 `awaiting_authorization`，未启动 Worker/目标进程；随后取消。修改目标内容后身份核验拒绝预览，运行记录为零。 |
| DEF-03 目录定位与私人资料权限 | **PASS（合成目录）** | 私人资料授权聚合将 `filesystem.open_directory` 的合法 grant 错误地按非 `filesystem.search` 冲突拒绝。移除该错误耦合；搜索授权仍只由 `filesystem.search` 决定。 | 合成目录上分别授权定位和搜索；撤销定位后搜索保持，撤销搜索后定位保持；重命名未授权，索引/缓存未创建，未读取文件正文。没有扩大目录范围或权限。 |
| DEF-04 剪贴板 Bridge 状态 | **PASS（未读取系统剪贴板）** | `ClipboardReadBridge` 缺少 QML `enabled` 状态。新增只反映服务依赖是否装配的只读属性，不探测或读取剪贴板。 | 正式模式 Bridge 可用；未连接 Bridge 显示不可用且后端拒绝读取；注入读取失败显示 `read_failed` 并记录任务事实。没有调用真实系统剪贴板读取。 |
| DEF-05 全部工具的应用/任务入口 | **PASS（正式与实验装配）** | 应用能力仅依赖 `appCatalog`，与实际已装配的用户应用/独立启动服务不符；正式页显示四张不可用实验卡；任务记录入口误路由到应用页。以已装配服务汇总应用可用状态、按真实服务状态显示实验卡，并将任务记录路由到协调中心 `task-history`，纳入既有允许分区。 | 正式模式验证 app/task 入口状态与导航；四张实验卡隐藏。合法 `--dev-app-lab` 模式四张卡均显示，模式身份为 `isolated_applab`。任务记录抵达 `coordination` / `task-history`，页面服务可用。 |
| DEF-06 设备采样间隔 | **PARTIAL / ENV-BLOCKED** | QML 读取与写入了错误的 Shell API；改为实际 `deviceMonitor.intervalSeconds` 与 `setSampleInterval()`。 | 隔离探针确认 30 秒被接受、4 与 3601 秒拒绝、选择器显示“每 30 秒”，监测定时器未启动。持久化文件临时文件创建成功，但 `os.replace(temp, destination)` 返回 `[WinError 5] Access denied`；目标路径长度 182，并非路径长度问题。下一次进程回读默认 10 秒，故重启恢复没有通过。此限制来自当前执行容器对隔离 AppData 原子替换的拒绝；不提权、不改 ACL、不绕过限制。须在获准的原生 Windows 隔离档案复验持久保存后才能关闭。 |
| DEF-07 设备关闭方法合同 | **PASS（隔离关闭探针）** | `DeviceMonitorBridge.prepareClose()` 未导出 Qt Slot，关闭协调器反射调用合同不完整。添加 `@Slot(result=bool)`，不绕过关闭流程。 | Qt 元对象中可见方法；正常预检通过。注入清理阻断后返回 blocked，Bridge/数据库仍保持可用且数据库未提前关闭；移除阻断后重试完成关闭，状态为 closed。未强杀进程。 |

## 4. DEF-01 持久化合同与 RED/GREEN

DEF-01 的最小合同为：工作空间集合至少包含一个可识别对象；当前选择标记必须指向集合内对象；任何删除不自动删除应用登记、权限或历史；删除当前/默认工作空间须在同一受控操作中更新后继选择；遗留悬空标记只有在数据库事实能证明存在有效后继时才可修复；无存活对象或证据不足时拒绝并保持原始数据，不清空、不重建档案。

RED 记录显示，通过旧 V1 删除路径删除初始工作空间后，持久选择标记仍指向已删除身份，正式模式重启时无法恢复一致选择。GREEN 记录覆盖已列场景；删除最后一个对象被拒绝。无幸存对象的历史孤立档案拒绝打开，数据库 SHA-256 前后相同；有可验证幸存对象时选择标记恢复到该对象并可连续重启。

## 5. DEF-02 至 DEF-07 修改范围

本次产品提交仅修改以下 9 个文件：

- `v2/app/clipboard_read_bridge.py`
- `v2/app/device_monitor_bridge.py`
- `v2/app/domain/personal_knowledge_lab.py`
- `v2/app/domain/ui_feature_commands.py`
- `v2/app/qml/pages/AllFeaturesPage.qml`
- `v2/app/qml/pages/AppsPage.qml`
- `v2/app/qml/pages/DeviceLivePanel.qml`
- `v2/app/qml/pages/FeatureCatalog.js`
- `v2/app/qml/pages/WorkspaceCorePage.qml`

DEF-01 已单独提交的三文件差异见产品提交 `462a91a`。完整差异补丁和最终文件 SHA-256 在交付包中。未修改 V1、`main.py`、安全插件、runner、测试、Pin 或 approved 节点。

## 6. 运行环境及执行事实

- Python：3.12.4；PySide6：6.8.3。
- DEF-01：正式产品装配模式，使用独立临时 `LOCALAPPDATA`、`APPDATA`、`TEMP`、隔离合成数据库。
- DEF-02 至 DEF-07：正式模式装配探针与隔离实验模式探针分别执行；最终运行目录 `evidence/def02-def07/` 的 9 个动作均返回进程退出码 0、JSON `error=null`、stderr 为空。进程退出码只代表探针成功完成，不覆盖 DEF-06 内部保存失败这一业务结果。
- 变更 Python 文件已通过 `py_compile`；`git diff --check` 通过。
- 本轮未运行正式 EE01 / 29 范围回归、未执行 static_only；未更改 Pin 和测试批准合同。程序化隔离探针不作为正式范围 PASS。
- 未进行真实可见 GUI、中文输入法或 DPI 验收。

## 7. 直接 Pin 影响与回归责任

按当前 `test_scopes.json` 精确 `source_sha256` 引用，DEF-02 至 DEF-07 的九个变更文件直接涉及下列 **12 个 approved 范围、146 个节点**：

| 范围 | 节点 |
|---|---:|
| `gui_closure04` | 21 |
| `product_realuse01` | 7 |
| `product_realuse02` | 8 |
| `product_realuse03` | 11 |
| `product_realuse04` | 9 |
| `product_realuse05` | 7 |
| `product_realuse07` | 17 |
| `product_realuse09` | 10 |
| `product_realuse10` | 13 |
| `product_realuse13` | 23 |
| `product_realuse14` | 9 |
| `final_batch01` | 11 |
| **合计** | **146** |

将 DEF-01 的三个持久化文件一并纳入本轮累计变更后，直接 Pin 消费者并集为 **22 个 approved 范围、280 个节点**。新增的10个范围为 `function_closure01`、`function_closure02`、`function_closure04`、`function_closure05`、`product_realuse02_fix01`、`product_realuse06`、`product_realuse08`、`skill_core01`、`skill_core02`、`skill_visible_fix01`。这些是精确源文件 Pin 消费范围，不表示最终影响仅限于此；QML/Bridge 的间接关联范围仍须由独立复审确认。总清单仍为 29 个 approved 范围、380 节点；5 个 static_only 保持锁定。未做任何 Pin 同步或正式回归。

## 8. DEF-08 只读重命名预览安全建议（未实施）

仅考虑在明确授权目录内展示重命名候选预览，不进行写入。预览输入须绑定授权目录身份、规范化相对路径、文件身份/版本和快照时间；递归、路径穿越、符号链接/重解析点逃逸、身份变化、撤权或过期状态均拒绝。只显示合同允许的名称/元数据，不读取正文，不将正文写入日志。预览与执行完全分离，不新增 rename 权限，不创建可执行任务；用户确认也不解锁 FILE-CORE03。此为待总控批准的安全方案，不是已交付功能。

## 9. 保留与未关闭责任

- DEF-06 持久化：**ENV-BLOCKED**，需在获准的原生隔离档案验证原子替换和重启恢复；源码本次调用路径修正已完成。
- DEF-08：安全方案待批准，未施工。
- DEF-09 至 DEF-14 与 PLAN-VAL-01 至 PLAN-VAL-05：依原审计等级和授权范围保留；禁止操作事项未执行。
- `FILE-CORE03 LOCKED`、`V03B UNRESOLVED`、`D-UAT02-02 OPEN`、`REM-005 MITIGATED`、`N-05 PARTIAL`、`LAT-02 PARTIAL`。
- 29 批准范围、380 节点、5 个 static_only 锁保持原状；不启用 workflow-manual-run。

## 10. 报告与证据身份

本文件是产品源码提交后的报告提交。最终报告 Commit/Tree/Parent/App Tree、ZIP SHA-256 和报告 SHA-256 由交付包 `PACKAGE_METADATA.json` 及 `SHA256SUMS.txt` 记录，以避免报告自引用提交哈希。证据包保留 DEF-01 RED/GREEN 原始日志、DEF-02 至 DEF-07 最新探针 JSON/stdout/stderr、探针脚本、两份差异补丁、测试影响清单及审计依据副本。
