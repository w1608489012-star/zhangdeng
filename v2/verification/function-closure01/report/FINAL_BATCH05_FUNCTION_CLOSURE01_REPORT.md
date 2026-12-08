# FINAL-BATCH05-FUNCTION-CLOSURE01 施工与证据报告

日期：2026-12-08
分支：`v2-final-batch05-layout-redesign-implement01`
报告状态：`PARTIAL / NOT CLOSED`（仅提交施工候选；不调整正式业务评级）

## 1. 基线与最终产品身份

本轮继承产品基线 `a1e73ba1510680027ec3ce405a72f8b10fd9513f`（Tree `ec6d09b93be6873a39e8ee894176931c389d5690`，App Tree `281c92c5dd5da1aa6ef1ae7b7c2760a20b781d2b`）及证据 HEAD `3bcd3d27855ca5ff62b2d9d3f9aed725bc5d33ce`。

最终产品候选：

- Commit：`3f55476b5b543bd3c2ee5ae968b27ef312ad84b6`
- Tree：`c9db7d1e4140d19ff8e1730a016d518d16dd6bbb`
- Parent：`a590d841861a01643270467679a68c0ce888bf76`
- App Tree：`ec6de214ca8e55d30346c8c29378c03d00036f01`

按责任保存的产品提交：

| 责任 | Commit | Parent | 变更 |
|---|---|---|---|
| FC01-E | `c021051d3666446a4e8c5e32376debcce1988b87` | `3bcd3d27855ca5ff62b2d9d3f9aed725bc5d33ce` | 删除一份已跟踪的探针 `.pyc` |
| FC01-D | `b32021c41cc24960545210b4eee71e26c85ad0af` | `c021051d3666446a4e8c5e32376debcce1988b87` | 目标私密库清理前启用并核验 `secure_delete` |
| FC01-A | `a590d841861a01643270467679a68c0ce888bf76` | `b32021c41cc24960545210b4eee71e26c85ad0af` | AppsPage 直接登记入口及确认界面 |
| FC01-B | `3f55476b5b543bd3c2ee5ae968b27ef312ad84b6` | `a590d841861a01643270467679a68c0ce888bf76` | 工作空间收藏与剪贴板预设快捷操作 |

产品候选的源码路径差异仅涉及：

- `v2/app/domain/data_migration.py`
- `v2/app/domain/workspace_associations.py`
- `v2/app/qml/App.qml`
- `v2/app/qml/pages/AppsPage.qml`
- `v2/app/qml/pages/ClipboardPage.qml`
- `v2/app/qml/pages/WorkspaceCorePage.qml`
- `v2/verification/def-central-fix02/probes/__pycache__/migration_closure_probe.cpython-312.pyc`（删除）

冻结 V1、正式测试、Pin、runner、安全插件、数据库 schema 均未修改。

## 2. 三项功能与仓库维护责任

### FC01-A：应用管理页直接登记 — PARTIAL

AppsPage 新增逐个选择 `.exe`、显示已选目标、打开明确确认框并调用现有 `UserApplicationWorkspaceBridge` 的入口。登记仍由既有 `UserSelectedApplicationAdapter` / V1 `TaskService` 处理；登记不授权、不启动程序。

官方 Qt6 隔离 App.qml 运行中已实测：无服务时登记调用被拒绝；非 `.exe` 路径被拒绝且登记表不变；确认弹窗“返回”不登记；合成应用确认登记后登记行数从 0 到 1、授权仍为 false；重复登记被拒绝且不增行。目标程序未启动。

**未闭环责任：**运行装配仅在 `--dev-workspace-user-app-lab` 下创建该 adapter；普通产品会话没有此服务，页面回退态会禁用选择/登记。当前探针只证明生产 QML 页面在隔离实验装配下与既有服务配合，不证明普通产品会话可直接登记。系统文件选择器的真实 Windows 选择/取消流程也未在 offscreen 场次操作。需要后续确认产品会话是否应接入该服务及其持久化合同，再安排原生选择器复验；不得把本项标为完整正式产品 PASS。

### FC01-B：工作空间关联快捷操作 — 隔离运行验证通过

收藏行通过 `WorkspaceCorePage` 信号进入 `App.qml` 既有收藏选择与导航守卫；测试以真实 Qt 鼠标事件触发。工作空间草稿脏时切换被拒绝、草稿保留且一次性 token 清除。

剪贴板预设会复核工作空间身份、关联存在性、服务状态和操作项，然后只把转换选项带到剪贴板页面。用户仍需主动读取、预览并确认。实测没有调用 clipboard backend、没有生成快照/转换预览、没有读取或写入系统剪贴板、没有任务或权限变化。草稿保护拒绝跳转并在“继续编辑”后清除一次性预设；移除的预设不能再次使用。

该证据来自隔离 LocalStore 和合成服务，不代表真实系统剪贴板原生验收，也不将预填选项描述为已执行转换。

### FC01-C：文件整理 — BLOCKED，未施工

原始 MISS-01 / FUNC-15 账本称功能包含文件智能整理、分类归档及跨目录移动；当前实现只有文件搜索、定位与只读重命名预览。原始 REQ-21/FILE-CORE03 决议继续锁定真实批量重命名及跨目录移动。本轮没有解除锁，也没有以只读预览、隐藏入口或其他等价写操作冒充文件整理。

要安全完成该业务，须先明确并批准：源/目标目录各自授权与撤权、稳定目录及文件身份、同卷/跨卷语义、冲突和覆盖合同、重解析点防护、部分完成及 UNKNOWN 表达、取消行为、实际副作用审计与失败恢复边界。当前只读枚举原语不能授权移动/复制/创建/删除。总控需另行给出与 FILE-CORE03 一致的安全方案与范围裁决；本轮不需要或申请解锁。

### FC01-D：私密索引清理安全删除 — 合成 RED/GREEN 通过

`data_migration.py` 在私密索引清理事务开始前对目标连接执行 `PRAGMA secure_delete=ON` 并回读确认有效值为 1；不能确认即失败闭锁。探针使用 SQLite 3.45.3、可丢弃数据库和正文哨兵：旧代码在 secure_delete 被强制关闭时清理后，活动数据库主文件仍含哨兵；新代码启用后哨兵不再出现在活动主文件，私人闪记正文与数量保留、同意及索引表清空、schema 版本不变、`quick_check` 为 `ok`。

这只证明 SQLite 普通表删除在本探针活动数据库文件中的行为，不证明 WAL/回滚日志、FTS 虚拟表影子表、快照/备份或底层存储已安全擦除。SQLite 文档说明 `secure_delete=ON` 会将被删除内容覆写为零，同时明确虚拟表的 shadow tables 可能仍留下取证痕迹。[SQLite PRAGMA 文档](https://www.sqlite.org/pragma.html#pragma_secure_delete)

迁移四类故障边界及旧 schema 兼容性证据来自既有隔离探针；该探针早于本轮四行 secure-delete 变更。该小改动不改迁移事务/发布逻辑；历史四类故障记录完整保留。没有宣称其为本轮源码身份上的完整迁移重演。

### FC01-E：跟踪字节码清理 — 完成

以正常 Git 删除提交移除 `migration_closure_probe.cpython-312.pyc`，未清理其他历史残留、未改写历史。

- 原文件 blob：`4994dd6d44bb5fef81a5bbef11259f008a7477e9`
- 原文件大小：49,619 bytes
- 原 SHA-256：`54FFADB92374957284F1F6BB46424A48048D07719862EB34FC8662A40A6DCBC5`
- 删除提交：`c021051d3666446a4e8c5e32376debcce1988b87`

## 3. Qt6 环境及截图证据

本轮使用官方解释器：`D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe`。实测 PySide6 `6.8.3`、Qt `6.8.3`。先前将 Qt6 标记为不可用是 PATH 命中了 Anaconda 默认解释器造成的错误，本报告纠正该结论；Qt6 运行场次不标记 ENV-BLOCKED。

程序化场景使用 `QT_QPA_PLATFORM=offscreen`、隔离合成服务及临时 `LOCALAPPDATA` / `APPDATA` / `TEMP`。为使截图中的中文可读，在 Qt 进程内注册本机字体 `C:\Windows\Fonts\msyh.ttc`（Microsoft YaHei / Microsoft YaHei UI）；这是本次证据渲染设置，不是应用随包字体验证。真实 Windows 可见交互、系统原生 FileDialog、IME 及人工键鼠仍未验收。

真实 SettingsPage 控件切换主题及密度、读取已生效偏好，再截图 AppsPage、工作空间关联页及 ClipboardPage：1366×768 和 900×650，各覆盖浅/深主题、标准/紧凑密度，共24张有效矩阵图。所有图均是 Qt offscreen 渲染，不是 Windows 原生交互证据。

早期方框字形截图保留在 `results/` 并在文件名含 `font-fallback-invalid`；它们明确无效，不纳入有效矩阵。一次首轮矩阵探针因探针把 QML 自定义属性当作 Python 属性读取而失败，修正为 `QObject.property()` 后两尺寸矩阵均通过；该失败是探针适配错误，不是产品 FAIL，原始记录保留在 `results/1366-768/`。

## 4. 定向验证结果与限制

| 验证 | 结果 | 范围及证据边界 |
|---|---|---|
| 官方 Qt/PySide6 版本读取 | PASS | 指定 venv，PySide6 6.8.3 / Qt 6.8.3 |
| PySide6 App.qml 合成隔离装配 | PASS | 正式 QML 页面 + 隔离数据库/服务；非普通产品会话 |
| FC01-A 路径/确认/重复安全检查 | PARTIAL | 合成 `.exe` 服务路径；未操作真实系统 FileDialog；普通产品会话未接入 adapter |
| FC01-B 收藏导航、脏草稿守卫、预设填充 | PASS（隔离） | 真实 Qt 鼠标/键盘事件；未访问系统剪贴板 |
| FC01-D secure_delete | PASS（范围有限） | 合成 SQLite 活动主文件哨兵、正常资料保留 |
| 受影响页面主题/密度渲染 | PASS（程序化） | Qt6 offscreen；1366×768、900×650；24 张有字体 PNG |
| Python 编译与 `git diff --check` | PASS | `workspace_associations.py` 与独立探针；不等于正式测试 |
| 正式 pytest / EE01 / static_only | NOT RUN | 依照施工令，不修改/同步 Pin，不解除锁 |
| 原生可见 Windows UI、FileDialog、真实键鼠 | NOT RUN | 留待 Grok Bot；不能以 offscreen 截图替代 |

未访问真实个人资料、真实系统剪贴板或真实目标程序；未执行工作流/自动化；未推送、合并或发布。

## 5. 测试 Pin 影响（只读）

按 `v2/tools/test_scopes.json` 比对本轮六个 V2 产品源码文件，覆盖14个 approved scope、合计183个节点。六个文件在继承的 `a1e73ba` 基线上已全部与相应旧 SHA pin 不匹配；本轮没有增加“基线匹配、施工后失配”的新 scope。此结论是源码身份差集统计，不代表这些节点已运行或通过。没有修改 test scopes、Pin、runner、批准节点；原有29范围/380节点、25失配范围/328节点及5个 static_only 冻结照旧。

## 6. 责任结论

- FC01-A：实现与服务在隔离 lab 场景运行通过，但普通产品 session 未接入服务，列 `PARTIAL / REVIEW PENDING`。
- FC01-B：隔离场景交互与安全守卫通过，列 `IMPLEMENTED / REVIEW PENDING`；真实剪贴板仍未访问。
- FC01-C：`BLOCKED / NOT IMPLEMENTED`，等待总控关于 FILE-CORE03 相关安全合同与授权范围的后续裁决。
- FC01-D：合成 SQLite `secure_delete` 责任通过，仍需复审其有限证据范围。
- FC01-E：本地 Git 删除提交完成。

总项仍为 `PARTIAL / NOT CLOSED`。此报告未提高44项成熟度评级，未关闭任何历史责任，也不代表 Stage 1 或 Batch 05 验收通过。

## 7. 交付归档补充

交付目录保留本轮原始施工令副本 `source/ORIGINAL_FUNCTION_CLOSURE01_ORDER.txt`、全体 PNG 的 `report/evidence-index.csv`、证据说明 `README.md` 及 `SHA256SUMS.txt`。索引包含44张 PNG：24张为 Qt 6.8.3、1366×768/900×650、蓝天/星夜、标准/紧凑密度的有效离屏矩阵截图；4张旧字体回退图明确标记无效；其余16张作为未声明主题/密度的补充或诊断截图保留，不计入矩阵通过数。Qt 6.8.3 环境可用且本轮矩阵已执行；可见 Windows 原生窗口、UIA、系统文件选择器及人工键鼠仍未执行，这些是尚未进行的验收项，不是 Qt 环境阻断。
