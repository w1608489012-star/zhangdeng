# FINAL-BATCH05-FULL-REGRESSION-CLOSURE04 复核前记录

## 当前状态

根因定位已完成。三项失败均有充分证据表明是测试合同未跟随已接受的正式 GUI 变更；未发现这三项对应的产品功能回归。本地只形成两份既有测试文件的限定修正候选，等待 Antigravity 对精确差异独立复核。

**尚未同步任何测试 Pin 或 catalog 锚点，尚未运行修正后的 EE01 范围。** 因独立复核尚未取得，本记录不宣称 PASS，不将当前候选列为质量合格基线。

## 基线身份

- 分支：`v2-final-batch05`
- 复核前 HEAD：`a752213195330320ed6ce4359f25ef08f5ebf18b`
- Tree：`08fdd552c033ceb811c7ab98ef0d62d85f73bc02`
- Parent：`595c1203593cb30b7ab98ff79afa7f998d0828db`
- App Tree：`9f7a23fef078d407dc482fdc03d780258928efc4`
- 本地测试环境：Python 3.12.4、pytest 7.4.4、PySide6 6.8.3；本轮没有运行 pytest。

## 三项失败根因

### 1. HomePage stale 检查名称过期，行为仍在

`gui_closure01::test_home_quick_entry_copy_is_derived_from_session_capabilities` 断言源码包含 `workspaceCore.stale`。该断言在 `f21a0a6` 的正式 GUI 版本中写入；随后 `30a02ef` 的已接受关闭期/空服务保护将页面统一经 `workspaceCoreState` 访问，旧名称不再出现。

当前 `HomePage.qml` 中 `workspaceCoreState` 在 Bridge 缺失时提供安全 fallback；连接时仍代理原 Bridge。`workspaceSummary()` 仍保留 `stale`、删除和 dirty 分支，版本冲突时输出“版本冲突；草稿已保留”。该 stale 业务分支从历史实现保留，`30a02ef` 只将访问名切换为 `workspaceCoreState` 并加入空服务保护。

因此，当前失败是名称断言落后于已接受的适配层变更，不是 stale 保护被删除。本候选将断言改为当前别名，并在已有 Qt 行为节点中补充 `stale=True, dirty=True` 时草稿冲突摘要仍显示、清除 stale 后未保存草稿仍显示的运行期断言。节点数不变。

### 2. HomePage 与 App.qml 的固定源哈希过期

历史测试映射由 `f21a0a6` 更新，记录了当时已审阅的 QML 字节。Git 对象复算结果：

| 文件 | `f21a0a6` 中的测试期望 | 当前实际 SHA-256 | 已接受的后续源码差异 |
|---|---|---|---|
| `HomePage.qml` | `9342d0d1bc4aa0e7c6e4f680d52f503851067bb0e0ff249b3e9de673cc1e897a` | `c3d6b5aea24087af5124f947c2af6b5ea71ec1cd079a645ea882d5281afa49ba` | `30a02ef` 加入安全 Bridge 状态代理；`1fb0d76`、`e8ea56d` 实施已批准的 V0.15 局部体验与口袋恢复。stale 冲突语义保留。 |
| `App.qml` | `093bac88565e290cf76917c6d9975be9d0d1352777bb06a2e00249376b7a791a` | `c70ac0dcdfa8667700b168e96e980e04992d543c36f413157f87124a49037a3d` | `30a02ef`、`89f7ab4`、`739e4c1`、`927848d`、`4011c45` 的既有生命周期、导航和关闭守卫整改。 |

另外三份受测 QML（`AllFeaturesPage.qml`、`FeatureCatalog.js`、`Sidebar.qml`）当前 SHA 与原测试期望一致。本候选只校准已审阅差异对应的 HomePage 和 App 两项哈希，不删除哈希检查、不接受未知漂移。

### 3. `personal-skills` 路由名称与解析器结构已合法调整

原 `skill_core01::test_skill_route_is_registered_and_not_a_workflow_route` 在 `e2ec794` 中固定检查旧的 `shell.currentPage` 文本。Batch05 生命周期收口在 `89f7ab4` 引入 `shellUiCurrentPage`，定义为：仅当窗口未进入关闭阶段且 Shell 可用时才暴露 `shell.currentPage`；QML 页面装载器使用该属性，避免关闭期继续读取已拆除的 Shell。

当前装载映射明确为：

- `personal-skills` → `skillComponent` → `PersonalSkillsPage`（页面 `objectName` 为 `personalSkillsPage`）；
- `workflow-center` → `workflowCenterComponent` → `WorkflowCenterPage`（页面 `objectName` 为 `workflowCenterPage`）。

侧栏仍将 `personal-skills` 放在“资料与技能”，AllFeatures 的技能入口及 `onOpenSkills` 仍导航到 `personal-skills`。两个页面身份、组件和路由均不同；没有把个人技能入口改成工作流路由。

候选仅把测试改为检查当前受关闭守卫保护的解析器及两个不同页面组件，并分别验证技能实验 Shell 与工作流实验 Shell 的路由身份。保留“技能不是工作流页面”的原合同。

## 限定候选差异

只修改两个原有测试文件，未新增或删除测试节点，也未改产品源码：

- `test_gui_closure01.py`：更新 HomePage/App 已审源哈希；将 stale 断言指向 `workspaceCoreState`；为已有 Qt 行为节点补上 stale 冲突与 dirty 草稿状态反例。
  - 候选 SHA-256：`4a595221e6e1b4284d7280dd85df580b6538806156efd1b99e069d4d34ccea4a`
  - 当前目录 Pin：`a6ff2b41e5bdef9641722c5c787d9bbcbf141567446b05efce68acf57fc45e22`
  - 实际节点数：12。
- `test_skill_core01.py`：将路由断言更新为当前 `shellUiCurrentPage` 映射，并核实两个不同 QML 页面组件。
  - 候选 SHA-256：`b255147604d65c142844e249c823e8d1e1d7c56c97f6760b195e77f3cd72efe3`
  - 当前目录 Pin：`f5d9ff4695b33d52349e9daa9199ebada04fea999549240f2404f6728cdfde24`
  - 实际节点数：20。

Python AST 解析和 `git diff --check` 通过。这些是静态候选检查，不等同于业务测试通过。

## Pin 与后续门禁

待 Antigravity 对以上两个文件的精确差异复核 PASS 后，按总控授权仅同步 `gui_closure01`、`skill_core01` 各自的测试文件 Pin 及 runner catalog 完整性锚点。保持 `runner_sha256_canonical=17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534`、批准节点清单 SHA `3e306f1ee43da05e596c4662dd1fef5c0404dcfd3cabd34602a95072ea9f8268` 和节点身份不变。

复核及 Pin 同步后，按原授权先运行 gui_closure01（12）和 skill_core01（20），再核验其余关联范围及 29 范围 380 节点账本。上轮质量基线仍为 375 PASS、3 FAIL、2 SKIP、0 ERROR；目标 378 PASS、2 个原合同 SKIP、0 FAIL、0 ERROR 尚未达到。

## 未完成与边界

- Antigravity 独立差异复核：待完成；当前执行环境没有可调用的 Antigravity 复核工具，本报告不代替该独立裁决。
- 精确 Pin/canonical catalog 同步：未执行。
- 修正后 EE01 verify/run 及 29 范围合格账本：未运行。
- 本轮未修改产品、`main.py`、安全插件、V1、批准节点清单或任何执行权限；未执行 `static_only` 范围。
- 不推送、不合并、不发布、不启动 Batch06。
