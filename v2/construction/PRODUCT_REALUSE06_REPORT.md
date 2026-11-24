# PRODUCT-REALUSE06｜真实文件搜索与定位报告

日期：2026-11-24
分支：`v2-product-realuse06`
指定父提交：`9aa5a26b1ecf994c64a8a49e9bd43aef15ea114e`
指定父 Tree：`c60ce216163b675a9031c42c6da8aa2e3e5b92df`

## 交付结论

- **隔离业务实现：PASS。** 真实目录登记、分开的搜索/定位授权、V1 搜索、分页、取消、身份失效保护和只读历史已接入现有 V2 持久化工作空间会话。
- **真实用户目录与资源管理器验收：NOT_RUN。** 自动测试只用临时合成目录/文件；资源管理器调用被替身拦截。没有访问个人目录，也没有打开资源管理器。
- **跨进程 GUI 重启、可见窗口、DPI 和鼠标键盘：NOT_RUN。** 自动化验证重建了服务/会话对象并回读同一临时数据库，但没有启动两个独立应用进程。
- **原生 Git 检出/提交：BLOCKED。** 当前来源是无 `.git` 元数据的导出目录。以下提交通过 GitHub API 创建对象并以预期父 SHA 更新既有独立分支；这不是原生 Git push。

## 实现范围

1. 新增 `PersistentFileDirectoryRegistry`，在 REALUSE04 专属 LocalStore 内新增 V2 目录登记元数据表。该表只记用户明确选定目录的身份、显示名、启停及 V1 目录绑定；V1 `TaskService`、权限服务和数据库仍是搜索/定位授权及任务事实的唯一权威。没有建立第二个业务数据库。
2. 仅通过页面目录选择器登记目录。限制最多 20 个本机目录；拒绝网络盘、路径穿越/不可信重解析身份，以及与 V2 持久化数据根相交的范围。登记本身不授权搜索或定位。
3. 搜索授权与 `filesystem.open_directory` 定位授权分别显示并分别确认。授权令牌绑定目录完整身份、选中项及操作代次；撤权或目录身份变化使旧结果失效。目录变化重新登记后不会自动恢复授权。
4. 沿用 V1 文件搜索任务与权限门，保留名称关键词、扩展名筛选、分页、取消和资源上限。工作在线程池执行；发布结果前复核授权、目录身份及查询代次。搜索只读取文件元数据，不做正文索引，不修改来源文件。
5. 用户点击结果的“打开所在文件夹”后，再复核文件与目录身份及独立定位权限，再调用 V1 `open_file_containing_directory`。UI 反馈是“定位请求已提交”；本批没有把请求发送等同于资源管理器已显示。
6. 持久模式历史只读读取已登记、当前身份有效目录的搜索任务，并校验任务/审计事实；不展示完整路径、完整 ID 或审计正文。历史查看不写入数据库。持久模式隐藏重命名控件，未开启任何重命名、删除或移动能力。
7. 文件搜索接入既有 `--dev-isolated-db --dev-workspace-user-app-lab --dev-app-workspace-persistent` 会话，与 REALUSE04 工作空间及应用登记共用同一 LocalStore；不新增互斥实验模块。默认演示模式不会初始化该持久搜索功能。

## 数据与文件安全证据

`test_product_realuse06.py` 使用临时 SQLite、临时合成目录和测试文件。测试检查搜索、筛选、分页、取消及历史前后文件名、大小、SHA-256、修改时间；文件事实保持不变。历史只读测试比较 SQLite `total_changes` 和任务数，浏览历史前后均无新增写入。服务重建测试回读同一隔离数据库中的目录登记及既有工作空间事实。

`open_file_containing_directory` 的路径、权限和身份复核由适配器调用链验证，但自动化把操作系统 `startfile` 调用替换为受控替身。因此真实资源管理器没有启动。实际用户选择本机目录、授权并打开目录的 Windows 可见操作，需后续有明确授权时验收。

没有扫描硬盘、用户目录或正式数据库；没有修改 V1；V03B 仍为 **UNRESOLVED**，FILE-CORE03 仍为 **LOCKED**。

## 测试及证据

所有测试均通过 EE01 命名入口与既有守卫执行，Python 3.12.4、pytest 7.4.4、PySide6 6.8.3，Qt offscreen。offscreen 结果只表示程序性交互，不代表真实 GUI 验收。

| 范围 | 节点 | 结果 | 用时 | 说明 |
|---|---:|---|---:|---|
| `product_realuse06` 最终 | 8 | 7 PASS、1 SKIP、0 FAIL/ERROR | 4.687 秒 | Windows 系统策略阻止创建符号链接；未修改策略。 |
| `product_realuse04` | 9 | 9 PASS | 47.125 秒 | 持久应用/工作空间关键回归。 |
| `product_realuse05` | 7 | 4 PASS、3 SKIP | 6.282 秒 | 三项受控窗口用例因隔离窗口句柄无法由宿主归属而跳过；REALUSE05 可见窗口能力仍 BLOCKED，未排障。 |
| `efficiency_smoke` | 15 | 15 PASS | 0.969 秒 | EE01 入口回归。 |
| `gui_closure02` 相关回归 | 15 | 14 PASS、1 FAIL | 14.828 秒 | 失败是父基线已有断言不匹配：远端 QML 一直绑定 `selectedWorkspaceToken`，既有测试却断言 `selectedToken`。本地远端父文件核对确认；没有改旧测试或相关业务页面。 |

REALUSE06 新测试 RED/GREEN 原始运行依次为：

- `091257045114Z`：0 PASS、2 FAIL、6 ERROR。隔离测试数据根未按 REALUSE04 契约预先创建。
- `091341865967Z`：7 FAIL、1 SKIP。暴露授权操作状态初始化缺失及 QML smoke 测试定位根对象方式错误。
- `091439155704Z`：1 PASS、6 FAIL、1 SKIP。暴露授权令牌有效期路径缺少 `time` 导入。
- `091517496323Z`：4 PASS、3 FAIL、1 SKIP。剩余为新测试对任务/历史状态的断言时机不准确，按实际 V1 回执调整测试取证点；没有降低安全断言。
- `091626706754Z`：最终 7 PASS、1 SKIP、0 FAIL/ERROR。

本批 REALUSE06 四次 RED 和最终 GREEN 的 EE01 collect/run/summary 原始文件保存在 `v2/tools/evidence/ee01-20261124T...`。REALUSE04、效率烟测和 GUI-02 回归也保留本批 EE01 原始结果。REALUSE05 的收集及核验摘要保留；运行原件中包含短时子进程和窗口编号，因此交付经过脱敏的 `product-realuse05-regression-redacted.json`，保留节点数、结果和阻断原因。清单继承情况见 `product-realuse06-approved-node-inheritance.json`：GitHub 父版本 1,242 个节点逐 scope 对比全部原样保留，新增 8 个精确节点，总计 1,250；五个 `static_only` 范围未开放。

EE01 runner JSON 的 `baseline_sha=50e7e2c...` 是该测试工具的历史锚点，不是本批远端代码父提交；本批代码父提交以本报告首部及 GitHub 分支回读为准。

搜索和取消在 8 节点测试运行中的总时长是唯一取得的时间数据；没有对大目录或高文件数做基准测试，不能据此宣称生产性能达标。页面使用有界分页和工作线程，**大规模性能验收：NOT_RUN**。

## 变更文件

- `v2/app/domain/persistent_file_directories.py`（新增）
- `v2/app/domain/file_search.py`
- `v2/app/domain/file_task_history.py`
- `v2/app/main.py`
- `v2/app/file_search_bridge.py`
- `v2/app/qml/pages/FilesPage.qml`
- `v2/app/tests/test_product_realuse06.py`（新增）
- `v2/tools/test_runner.py`
- `v2/tools/test_scopes.json`
- `v2/tools/approved_nodes.json`
- `v2/tools/evidence/`（本批定向 RED/GREEN、相关回归日志/摘要及清单继承记录）
- `v2/construction/PRODUCT_REALUSE06_REPORT.md`（本报告）

没有修改 `src/`、V1 原有测试、其他功能业务模块或视觉系统。

主要源码 SHA-256（提交前本地 UTF-8 文件字节）：

| 文件 | SHA-256 |
|---|---|
| `v2/app/domain/persistent_file_directories.py` | `133e56d0efc408dec1196309a788d85c29fcb90a5a77de72c1b516be482e71f1` |
| `v2/app/domain/file_search.py` | `618affde3fff532e50ff9393f784e433e5d75642eef7826aa58c9ef31babdc5b` |
| `v2/app/domain/file_task_history.py` | `74fa7f29549972f972c82e946b08a3807fd14328d84c3b824206ee1a7cd5b8ec` |
| `v2/app/main.py` | `8fc6c8cb75b72fa80e000a4bdb1eec039683a5a721d8ee464401557f4cc2d78d` |
| `v2/app/file_search_bridge.py` | `7ee10fa2919629a934fba392c7bed13f43a1775de3715400db150463d1fccc92` |
| `v2/app/qml/pages/FilesPage.qml` | `4245410f44a444b765bfed6ef9ea88af6ed87b67417ab39ee31ecaaa1fe7d1db` |
| `v2/app/tests/test_product_realuse06.py` | `1e42f3995d324f62c50333a5ed4bfd6dd5226ab54c3773d9bbe53140ba7460a4` |
| `v2/tools/test_runner.py`（EE01 canonical hash） | `d32d83dda65eb0280af801ce7783c84b60ef3ceffb1cf697347ad57d52afb1d0` |
| `v2/tools/test_scopes.json` | `5780b3b1d24c93ccd75799e4fec1c84a5feedf41ce0ade0df1d7e8cd2c4c38a0` |
| `v2/tools/approved_nodes.json` | `460bdcd596485bae2970a341d381892630e068661d86b240bba6059d22e3dc32` |

## GitHub 交付与回退

- 目标分支：`v2-product-realuse06`。
- 预期父提交/回退锚点：`9aa5a26b1ecf994c64a8a49e9bd43aef15ea114e`（Tree `c60ce216163b675a9031c42c6da8aa2e3e5b92df`）。
- 实现、测试与证据提交：`b9ea7a97cc9c769ddf0ec88cc30c54b059759fbe`。
- 实现提交 Tree：`cccd7b640836ba116d61e237aa7294c21dfdd9ee`。
- 更新分支前远端 HEAD 与指定父 SHA 一致；分支以预期父 SHA 保护、非强制快进更新，没有强推、合并或发布。
- 本报告最终归档提交是实现提交的直接后继。由于本地导出目录没有 `.git`，原生 Git 检查仍为 BLOCKED；最终分支 HEAD/Tree 以最终 GitHub 远端回读为准，并在交付消息列出。

