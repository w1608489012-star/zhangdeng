# FINAL-BATCH05-AUDIT-REMEDIATION-FINALIZE01 安全复审材料

## 裁决状态

这是供 Antigravity 复核的安全候选材料，不是安全批准。DEF-AUDIT-07 插件 pin 保持原值；不得据本报告开放 workflow-manual-run 或解锁任何执行范围。

## main.py 源码身份及差异

| 身份 | SHA-256 |
| --- | --- |
| 原获准 main.py 来源 Commit 44b6decdd885ad0111e5f96e9cb7d9d2b59de215 | 2165d6bbee701aaae4f88effc337c0df24e7549251b96fb31643a4680dcd2f1b |
| 当前候选 main.py | 89b2df172b3ea7e221c79ef2fbe41bbe4e17917ce40fcca3dc42413263cb76ff |
| 原版本 Git Blob | f5b2d834f109d28149ff3b69578fce0cee77ba06 |

相对原获准文件的逐字节完整 patch 保存在同目录 source-diffs.zip 的 main.py-approved-to-candidate.patch 成员内。ZIP SHA-256 为 5a163f88f5dec85147f951f9a0f51e5ab9b8bfde6c25998eca5ca324ecd353eb；ZIP 内 SHA256SUMS.txt 记录两个原始 patch 的摘要。

main.py 与本轮父候选相比，唯一增量是在 WorkflowCenterLabAdapter.create_isolated 调用处传入 persistent_configuration_enabled=persistent_workflow_session。与旧获准版本相比，完整 patch 还包含父候选已有的四类改动，均公开列出：
1. 直接应用启动导航守卫使用 navigationBlocked 属性。
2. 安装工作空间统一导航守卫。
3. 把 workspace-core 与 file-search 关闭检查纳入生命周期门。
4. 关闭失败时调用 QML 的 restoreAfterShutdownFailure。
这些变更不是本轮新加；仍应由独立审查按完整差异复核，不因历史存在而忽略。

## 启动路径和能力依赖

| 启动情形 | 结果 |
| --- | --- |
| 普通产品启动，无开发实验参数 | persistent_workflow_session 为 false；本轮新增配置能力为 false。 |
| 只有 --dev-workflow-lab --dev-isolated-db | 普通工作流配置实验；persistent workflow 配置能力为 false。 |
| 本 SOP 的隔离持久配置组合 | 仅为隔离配置会话，persistent_configuration_enabled 为 true；手动运行与跨模块执行为 false。 |
| 加上 --dev-workflow-manual-run | 超出本轮权限；本轮不得使用。 |

配置能力只由下列组合得出：--dev-isolated-db、--dev-workflow-lab、--dev-workspace-user-app-lab、--dev-app-workspace-persistent。不得添加 --dev-workflow-manual-run 或 automation workflow link / schedule 许可。

该组合使 product_mode 为 false，使用隔离实验存储，不连接正式产品数据库。原生复验时必须将 LOCALAPPDATA 只在测试进程内指向新建的空隔离目录，并用既有短路径 TEMP/TMP；不得更改系统级环境变量或接触日常用户配置目录。

## 四层能力分离及实际保护

1. **查看/编辑禁用态草稿**：工作流定义选择仍检查对象状态。已启用或已有 authorized_version 的配置不能被选来编辑；配置许可只开放禁用态配置。
2. **配置持久化**：用 V1 WorkflowService、LocalStore 和 validate_definition。明确保存才创建或更新工作流配置、配置版本及配置事件。
3. **手动运行**：manual_run_enabled 来自独立 workflow-manual-run 许可；缺省 false。
4. **任务及目标授权**：运行前的一次性确认、工作流版本授权、工作空间及每个应用的授权、人工审批仍独立。

在本 SOP 启动组合中：
- cross_module_enabled=false。
- automation_source_enabled=false。
- 不启动 WorkflowRunner，不开始 run，不接受批准/继续恢复，也不触发自动化消费者。
- workflow_enabled 控件与运行历史功能不可用；页面只允许编辑配置。
- workspace steps 只作已保存工作空间的配置引用。不会核验或授予应用身份、文件状态或启动权限。
- 写入工作流配置不创建 workflow_runs、workspace_runs、任务活动或外部进程。

后端拒绝是安全边界：direct start / resume / recovery 均因缺少手动运行权限而失败；decideApproval 还必须满足 cross_module_enabled。测试同时比较 SQLite 事实，未只凭按钮禁用作结论。

## EE01、安全插件和外部来源

| 项目 | 当前值与状态 |
| --- | --- |
| approved_nodes.json | SHA-256 3e306f1ee43da05e596c4662dd1fef5c0404dcfd3cabd34602a95072ea9f8268，与本轮父提交逐字节相同 |
| test_scopes.json | SHA-256 7fda7ba87cc7689d6865db41dc78842c02b31cb68fca3566280af8d7c6270315 |
| test_runner canonical SHA-256 | 17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534 |
| test_runner raw SHA-256 | aef61fb3974c5e84f7ce9d8cbda70ecaffe990045f53fe519c97d941312ce096 |
| runner 中期望的清单 SHA | 与当前 test_scopes.json SHA 相同 |
| 安全插件文件 SHA-256 | 实际与清单 pin 均为 d8e95a0a1411ef832c365a33c601bb0ef0c283c939537f17f5bce7eafbf90f64 |
| approved 源码 pin | 29 个 approved scope 当前源身份记录，0 个 pin mismatch |
| static_only | 五个范围保持锁定，均未执行 |
| @v09 外部源码 pin | 11 项；未取得、未读取、未验证来源；v09_safe 仍锁定 |

插件文件的整体 hash 匹配清单，并不意味着其内部 final_batch01 主源码允许列表匹配当前 main.py。插件常量 FINAL_BATCH01_MAIN_SHA256 仍是旧值 2165d6...；当前 main.py 为 89b2df...。此前 final_batch01 运行 ee01-20261201T073527125404Z 在唯一子进程探针处由 guard 拒绝，10 PASS、1 FAIL。安全插件没有被更新、绕过或禁用；final_batch01 运行门仍然阻断，等候独立安全审查与总控批准。

## 建议独立审查重点

- 审查 main.py 完整差异及新增持久配置许可只由精确实验组合导出这一条件。
- 独立读取 Bridge 的运行、恢复、审批入口，确认仅配置模式后端拒绝，不依赖 UI。
- 审查 SQLite 对照，确认明确保存只写工作流配置事实；无 run、task、workspace execution 或 external effect。
- 复核声明的隔离 LOCALAPPDATA、数据库目录与窗口实验参数。
- 在安全插件 pin 更新未被批准前，将 final_batch01 的受限子进程验证继续视为发布门禁。
- 不把 v09_safe 外部来源 pin 改写成已核验来源。

## 候选代码差异

八个 tracked files 的完整候选差异保存在 source-diffs.zip 的 candidate-code-and-ee01-pins.patch 成员内，原始 patch 摘要记录在 ZIP 内的 SHA256SUMS.txt。
