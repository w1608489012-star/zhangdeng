# FINAL-BATCH00-FIX02 修复与交付报告

## 范围与基线

- 施工基线：`17adea815b7b00f732701b91abbebf2ecff3b5f1`。
- 基线 Tree：`930325f51472c34e22c8777d744b6e2c8a078603`。
- 本次只处理四项 FIX02：skill 收集合同、GUI-04 情境验证、Windows 汇总器 BOM、真实 GUI 启动器路径隔离。
- 保留 FIX01 与 Track X 集成；未修改业务源码、V1/main、FILE-CORE03 或 Track X 安全门禁。

## 修复记录

### FIX-A：skill_core01 / skill_core02 收集合同

`test_test_runner.py` 中分别保留并补足两个批准节点。两个测试均从锁定清单加载实际合同，核对各自执行状态、批准节点数量及自身节点身份；core02 额外验证批准范围集合仍与 runner allowlist 完全相等、static_only 仍不可运行、未知范围仍被拒绝。没有重命名、删除或空置测试。

### FIX-B：gui_closure04 情境证据与草稿

历史节点使用的 `validateScenarioDraft`、`saveScenarioDisabled` 与 `triggerScenarioDisabled` 不存在于当前页面源码。当前合同由 `saveScenarioCard` 承担保存，页面允许编辑草稿，但连接服务未启用时禁用保存；因此该失败属于过期测试节点合同，不是页面保存入口退化。

测试改为核对当前实际 QML 控件，并继续验证不可用证据说明与本地草稿职责分离。保存失败、脏状态保留路径使用项目的 `create_persistent_app_workspace_bridge`、`ScenarioInsightLabAdapter` 和 `ScenarioInsightBridge` 实际装配；数据库位于 pytest 临时隔离目录。测试监听 QML 警告并拒绝 `TypeError`。共享源码 pin 已按实际文件内容更新。

### FIX-C：Windows UTF-8 JSON BOM

汇总器使用 `utf-8-sig` 读取合法 UTF-8 JSON，因此兼容有 BOM 和无 BOM 的 PowerShell 输出。根节点非对象、非法 JSON、无效 UTF-8 与文件读取错误均计为 `ERROR`，退出码为 2。自检覆盖 PASS、FAIL、BLOCKED、ERROR、SKIP 汇总与退出优先级、BOM/无 BOM 对照、非法 JSON ERROR，以及 PASS 只计一次且不触发重跑。

### FIX-D：真实 Windows GUI 启动器

启动器现要求显式提供独立的证据目录和新建、空的隔离 LocalAppData 目录，并限制窗口尺寸为已批准的两种尺寸。预检会解析启动器和实际 `v2/app/main.py` 语法、校验应用入口与目录边界、拒绝符号链接路径、父目录穿越、实际用户 LocalAppData 重叠及证据/源码/隔离数据路径重叠。预检在创建运行证据或导入 Qt 前完成。

Windows 上仍通过项目真实 `main.py` 装配依赖和 `ScenarioInsightLabAdapter`。启动器不修改 ACL；项目现有持久化数据身份和 ACL 检查仍由正式应用路径执行。运行手册已改为传入显式路径，并指向现有 PID 进程树取图流程。

## 合同核验

- 清单总量：1,334 个库存节点。
- 批准范围：28 个，合计 332 个节点。
- static_only 范围：5 个。
- 稳定 UI ID：43 个；本次未改动 QML UI ID。
- Track X：已验收成果及门禁保持原样。
- V1/main：冻结；FILE-CORE03：锁定。
- `test_scopes.json` 中四个受影响测试源 pin 及 runner/catalog 互相校验通过；28 个 approved 范围的全部 332 个节点均能映射到实际 Python 测试函数。

## 已执行检查

- `py_compile`：本次修改的 Python 文件通过。
- `test_runner.py list`：加载并验证 33 个范围清单通过。
- 全部 28 个 approved 范围源码 pin：通过。
- approved 节点 AST 在场性：332/332 通过。
- `windows_acceptance_summary.py --self-test`：通过，覆盖状态退出逻辑、BOM、非法 JSON 和不重跑。
- 启动器 `--help` 与路径预检：参数合同通过；在 WSL 上使用分离临时目录启动时按设计返回 BLOCKED（退出码 3），未创建运行证据、未启动 Qt。
- `git diff --check`：按清单原有 CRLF 行尾使用 `core.whitespace=cr-at-eol` 检查通过。

## 未执行的运行验收

当前解释器未安装 pytest，指定 GUI-04 及 runner 单测未能启动；本次没有把静态检查或 offscreen 结果冒充运行验收。Windows 原生 GUI 和 28 个批准范围的 Windows 回归交由 Grok Bot 执行，须记录实际进程退出码、真实 windows Qt 平台、可见窗口、截图、操作记录及结构化日志后再判定最终验收。

## 交付身份

本报告随 FIX02 原生 Git 提交交付。最终 Commit、Tree、Parent、统一 Bundle 路径、Bundle SHA-256、独立恢复和 `git fsck` 结果见同目录外的最终交付回执及提交后的交付摘要。
