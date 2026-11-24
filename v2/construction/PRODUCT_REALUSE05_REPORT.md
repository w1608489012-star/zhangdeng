# PRODUCT-REALUSE05｜真实运行窗口管理报告

## 结论

**总体：PARTIAL；真实窗口操作验收为 BLOCKED。** 本批已接入显式授权模式、已登记应用身份过滤、V1 窗口切换服务和工作空间运行状态展示。自动化回归证明了隔离会话、两个合成目标的持久化重开及进程生命周期，但测试主进程不能可靠确认子进程 HWND 的所有权。因此没有把窗口枚举、最小化恢复或前台切换记为通过。

## 基线与安全边界

- 仓库：`w1608489012-star/zhangdeng`
- 任务分支：`v2-product-realuse05`
- 父提交 / Tree：`1ccce3cc270d7801b2468eaa2fe8f9d4ca37c4f7` / `ebc0089e7d0efa44bd9f033f75d5eda9cdb76e9c`
- 开工时 GitHub 分支与指定父提交一致，未发现漂移。
- 本地源码是无 `.git` 元数据的导出目录。EE01 的 `native_git_checkout` 结果为 **BLOCKED**；最终通过 GitHub API 建立远端提交与更新分支引用，不能称为原生 Git push 或干净 Git 检出。
- 测试仅注册隔离数据库中的 Python / pythonw 合成目标，并启动仓库固定窗口样例。未访问正式用户数据或操作用户应用。
- 五个 `static_only` 范围未运行，授权未改变。V03B 仍为 `UNRESOLVED`；FILE-CORE03 仍为 `LOCKED`。

## 已实现

1. 新增 `--dev-window-management` 能力开关；必须同时启用 `--dev-isolated-db --dev-workspace-user-app-lab --dev-app-workspace-persistent`。复用 REALUSE04 的持久化会话，不另建数据库或窗口服务；缺少前置条件或混用其他实验模式时拒绝启动。
2. 新增 `RegisteredApplicationWindowBackend`，继承 V1 `WindowsWindowBackend`。只在用户显式刷新时枚举；先以已登记应用路径及当前文件身份筛选进程，之后才读取匹配窗口标题。刷新数量有界，完整窗口身份包括 HWND、PID、线程、进程创建时间、映像路径及窗口类。
3. 实际切换仍走 V1 `WindowSwitchService`：切换前复核应用文件指纹、登记身份和完整窗口身份；必要时请求恢复最小化窗口；使用 Windows 前台切换及回读。系统拒绝前台激活时如实返回失败，不使用输入注入、焦点绕过或伪造成功。
4. 扩展窗口页和工作空间页：加入真实模式说明、手动刷新、按应用和允许读取的标题筛选、逐次预览确认、任务历史及工作空间目标的运行状态摘要。离页后旧选择和预览失效；无后台轮询。
5. V2 新增测试范围恰为7个精确节点。本地批准节点清单从基线的1,235项扩展到1,242项；对照远端父提交逐范围比较，原23个范围全部一致，仅新增 `product_realuse05` 的7个节点。五个静态范围的定义、文件和来源哈希均与父提交相同。核对结果见 `v2/tools/evidence/product-realuse05-inventory-check.json`。

## 验收结果

| 项目 | 结果 | 证据与说明 |
|---|---|---|
| 显式模式约束、互斥及无启动时枚举 | PASS | `product_realuse05` 对应节点；枚举只由明确刷新触发。 |
| 两个合成目标注册及持久会话关闭/重开 | PASS | 两个 helper 进程在关闭、重建 REALUSE04 服务后仍存活；保存的工作空间顺序及目标身份回读一致，没有窗口切换任务被创建。 |
| 工作空间运行状态身份关联 | PASS（范围有限） | 两个登记目标及运行进程的状态摘要关联到保存的工作空间；由于 HWND 所有权无法复核，未宣称窗口可切换。 |
| 应用/标题搜索、窗口选择、预览取消及真实 V1 切换 | BLOCKED | 真实窗口交互节点因 HWND 所有权无法核验而跳过；没有执行窗口切换。 |
| 最小化恢复、关闭窗口后的旧预览拒绝、真实切换 UNKNOWN | BLOCKED | 依赖测试主进程可精确操作并核验样例 HWND；未对未确认的句柄执行操作。 |
| Qt 可见窗口、鼠标键盘、截图、DPI 与用户桌面前台结果 | NOT_RUN | 本批没有启动掌灯可见窗口，也未进行桌面控制；offscreen 测试不替代该验收。 |
| 五个 `static_only` 范围 | NOT_RUN / 保持锁定 | 未运行，执行许可不变。 |

### HWND 阻断证据

固定 helper 在自身进程中报告已创建窗口、`FindWindow` 返回相同 HWND；控制测试一侧对该数值调用 `IsWindow` 可见，但 `GetWindowThreadProcessId` 回报的所有者不是 helper 的 PID，按类名/标题寻找 helper 所有的窗口也返回空。由于父进程无法把句柄唯一归属到受控目标，不能安全最小化、切换或关闭该窗口。证据只能说明当前测试环境里的跨进程 HWND 所有权不可核验；根因（会话/桌面边界或句柄映射等）**尚未确定**，不作猜测。

## 测试与性能观察

环境：Python 3.12.4、pytest 7.4.4、PySide6 6.8.3。所有测试经 EE01 命名入口并经过精确节点收集。

| 范围 / UTC 运行 ID | 实际结果 | 耗时 |
|---|---:|---:|
| `product_realuse05` RED：`20261124T070948476684Z` | 7 收集；2 PASS、5 FAIL、0 ERROR | 122.422 秒 |
| `product_realuse05` 最终：`20261124T072409218719Z` | 7 收集；4 PASS、0 FAIL、3 SKIP；3 项均因上述 HWND 归属阻断跳过 | 5.859 秒 |
| `product_realuse04`：`20261124T072150034888Z` | 9 PASS、0 FAIL、0 ERROR、0 SKIP | 54.391 秒 |
| `efficiency_smoke`：`20261124T072638283111Z` | 15 PASS、0 FAIL、0 ERROR、0 SKIP | 0.922 秒 |
| EE01 `verify product_realuse05`：`20261124T072407663245Z` | 精确收集7节点，VERIFIED；执行 NOT_RUN | 1.125 秒收集 |
| EE01 `verify product_realuse04`：`20261124T072626268166Z` | 精确收集9节点，VERIFIED；执行 NOT_RUN | 1.079 秒收集 |
| 变更 Python 文件 `compileall` | PASS | 完成 |

RED 到最终结果不是把窗口失败改成成功：失败日志显示测试主进程无法核验受控 HWND，最终将对应3项准确保留为 SKIP/BLOCKED；其余4项通过。实际窗口切换未验证。历史失败与本次运行日志均保留在 `v2/tools/evidence/`，例如：

- `ee01-20261124T070948476684Z-run.log`（RED）
- `ee01-20261124T072409218719Z-run.log` 与 `-summary.json`（最终专项）
- `ee01-20261124T072150034888Z-run.log` 与 `-summary.json`（REALUSE04 回归）
- `ee01-20261124T072638283111Z-run.log` 与 `-summary.json`（效率烟测）
- `ee01-20261124T072407663245Z-summary.json`、`ee01-20261124T072626268166Z-summary.json`（最终源码下的两项精确节点收集核验）
- `product-realuse05-compileall.log`（本批 Python 文件语法编译检查）

目前可比的性能数据只有安全测试范围总耗时，不代表单次窗口枚举或切换响应时间。CPU、内存及真实桌面响应未测量。

关闭与临时资源：每个新建的样例子进程在测试结束后均退出；结束时未发现残留的 Python/pythonw 样例进程。此前四个同名前缀的测试临时目录经只读 SQLite 状态检查确认没有任务记录、没有重解析点且没有相关运行进程后，已从隔离证据目录清理；没有清理其他目录。

## 改动范围

- `v2/app/main.py`
- `v2/app/window_switch_bridge.py`
- `v2/app/domain/window_switch_lab.py`
- `v2/app/domain/registered_application_windows.py`（新增）
- `v2/app/domain/user_application_workspace_lab.py`
- `v2/app/qml/pages/WindowSwitchPage.qml`
- `v2/app/qml/pages/WorkspaceCorePage.qml`
- `v2/app/tests/test_product_realuse05.py`（新增）
- `v2/app/evidence/knowledge_core02_children/product_realuse05_window.py`（新增固定样例）
- `v2/app/evidence/knowledge_core02_test_safety.py`
- `v2/tools/approved_nodes.json`
- `v2/tools/test_scopes.json`
- `v2/tools/test_runner.py`
- `v2/tools/evidence/product-realuse05-inventory-check.json`
- `v2/construction/PRODUCT_REALUSE05_REPORT.md`

V1 的 `main`、`src/` 和原有 V1 测试均未修改；`workspace_core_bridge.py` 与工作空间服务主体未修改。

## 遗留与回退

- 关键真实窗口操作的验收需在测试主进程与受控窗口共享且可核验的 Windows 桌面会话中补做；当前为 BLOCKED。
- 窗口关闭/句柄复用后的身份拒绝、最小化恢复、前台切换成功/拒绝与真实 `UNKNOWN` 状态仍没有本批实际操作证据。
- GUI 可见操作、截图、DPI、资源释放的人机验收保持 NOT_RUN。
- 原生 Git fetch/checkout/push 保持 BLOCKED；本批代码、测试与证据提交已由 GitHub 远端回读确认：Commit `9bc2ca434af654f50c1ab5ba170cad85b4d11faf`，Tree `782a714d50c4abe2efef268468175f8ea798c160`。提交通过 GitHub API 基于指定父提交创建并以父 SHA 保护更新独立分支；未发生合并或发布。最终报告归档提交的分支 HEAD 另见交付记录。
- 回退锚点：父提交 `1ccce3cc270d7801b2468eaa2fe8f9d4ca37c4f7`。

总体不满足“能识别、切换并核验真实运行窗口”的完整验收条件，本批交付仅为可审查的代码接线和部分程序证据，不宣称产品验收通过。
