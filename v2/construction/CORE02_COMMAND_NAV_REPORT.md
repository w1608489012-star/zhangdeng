# 掌灯 V2｜CORE02 命令搜索与工作空间导航施工报告

- 日期：2026-11-16
- 分支：`v2-core02-command-nav`
- 任务书基线：`3d76b2a3ca8b400c8d556ada7a5b9ed686a5cb9f`
- CORE01 基线：`f5816ecf6b2529367888de64b94e49672754e3c8`
- 状态：隔离施工候选；未接入真实用户数据库，未冻结 V2 架构。

## 本批实现

1. 新增 `v2/app/domain/command_navigation.py`，复用 V1 `QuickCommandService` 的目录、中文别名、搜索排序与 30 项上限；搜索期间不复制这些算法，也不逐键刷新数据库。命令面板打开时刷新一次已审核的本地目录，之后查询使用 V1 服务的内存快照。
2. 新增 `v2/app/command_nav_bridge.py` 与 QML 命令面板。顶部搜索按钮和 Ctrl+K 均可打开面板；支持空查询/无结果提示、结果数量/上限提示、上下键选择、Enter 确认、Esc 关闭并恢复来源焦点。没有自动选中第一条。
3. 搜索结果展示名称、模块、用途、目录状态、工作空间 ID 短码和 V1 目录版本。路径样式的显示文本会被清理；QML 结果 DTO 不含 `target_path` 或普通命令的原始 `target_id`。查询字符串不写入日志或数据库。
4. 工作空间选择使用真实稳定 `workspace_id`。确认时调用 `QuickCommandService.get(..., refresh=True)` 和 CORE01 `WorkspaceRepository.get_workspace(id)` 复核当前目录、目标 ID 与版本，再由同一 `WorkspaceEditor` 选择准确记录。发现删除或版本变化时拒绝旧结果，并保留搜索上下文；目标在二次读取期间变更时，CORE01 编辑器读取最新版本，其保存仍受 CORE01 版本保护。
5. **查看配置与授权执行分离。** `QuickCommand.enabled` 不用来决定是否可查看；CORE01 `WorkspaceEditor` 可查看当前存在但已停用的工作空间，并按自身状态限制编辑/保存。空目标工作空间即使在 V1 命令目录中显示“无可执行项目”，仍可按版本复核后进入配置。目录原因和“本批不执行”状态会分别展示。
6. V1 的 `prepare_workspace` 意图只作为配置定位提示。非工作空间命令仅显示名称、模块、用途和受限/未接入状态；鼠标点击或 Enter 不会调用启动、文件、窗口、剪贴板或其它 V1 激活动作。
7. 从搜索进入工作空间后，CORE01 页面可返回原搜索来源。当前会话的查询、选中命令/工作空间 ID 与来源页保留；已有未保存草稿阻止切换工作空间，并由 CORE01 提示，草稿不丢失。
8. 在 `--dev-isolated-db` 模式中，`QuickCommandService.tasks`、`WorkspaceService.tasks` 与 `WorkspaceRepository.store` 必须共享同一个 `TaskService`/`LocalStore` 实例；适配层构造时会检查对象身份。默认 SHELL01 模式不构造 V1 服务或连接 V1 数据库，Ctrl+K 只显示“需隔离模式”的解释面板。

## 安全与未覆盖项

- 搜索只匹配 V1 已加载的审核目录，不扫描目录/窗口、不读剪贴板、不启动目标。自动测试核对逐键搜索没有调用目录 `refresh()`，SQLite `total_changes` 未增加；选择工作空间的目录刷新与 CORE01 回读也没有数据库写入。
- 同名工作空间以不同稳定 ID 和版本显示；当前停用、已删除、版本更新和已有脏草稿均有独立处理。自动测试明确阻断 `prepare_launch`、`approve_launch`、`execute_launch_request`。
- 持久化仅由 CORE01 在临时 SQLite 测试库负责，命令搜索本身不写库。没有读取/迁移 V1 用户数据库或个人文件；没有修改 `src/`、V1 main、PR #35，也没有调用 V1 GUI 激活方法。
- **人工可见窗口、实体鼠标操作、桌面截图与完整人工 GUI 验收：NOT_RUN。** 离屏 `QQuickWindow` 中的合成键盘/鼠标事件检查不是人工可见窗口验收。
- 本批没有对真实用户数据、真实目标路径、实际授权流程或任何启动/文件接口进行验证。后续人工 GUI 验收和生产数据接入仍需各自独立执行与审查。

## 自动化结果

运行环境记录见 [`core02_test_environment.txt`](../app/evidence/core02_test_environment.txt)：Windows 11（10.0.26300）、Python 3.12.4、PySide6 6.8.3、Qt 6.8.3、SQLite 3.45.3。测试进程未设置 `PYTHONUTF8`；`PYTHONIOENCODING=utf-8` 仅用于保存可读测试输出。QML 程序性测试使用 `QT_QPA_PLATFORM=offscreen`。

| 检查 | 实际结果 | 证据 |
|---|---:|---|
| V2 全量自动化（SHELL01 + CORE01 + CORE02） | **55/55 PASS，0 FAIL，0 SKIP** | [`core02_v2_tests_final.log`](../app/evidence/core02_v2_tests_final.log) |
| SHELL01 独立回归（含本轮默认模式 Ctrl+K 检查） | **17/17 PASS，0 FAIL** | [`core02_shell01_regression.log`](../app/evidence/core02_shell01_regression.log) |
| WORKSPACE-CORE01 独立回归 | **19/19 PASS，0 FAIL** | [`core02_workspace_core01_regression.log`](../app/evidence/core02_workspace_core01_regression.log) |
| V1 `test_sb005b_quick_commands.py` | **19/19 PASS，0 FAIL** | [`core02_v1_quick_commands_regression.log`](../app/evidence/core02_v1_quick_commands_regression.log) |
| V09 原回归套件 | **80 项：50 PASS、30 SKIP、0 FAIL** | [`core02_v09_regression.log`](../app/evidence/core02_v09_regression.log) |
| Python `py_compile` 与 `git diff --check` | **PASS** | 提交前实际退出码均为 0 |
| 默认模式导入隔离探针 | **PASS：导入 `main` 后加载的 `super_brain` 模块数为 0** | [`core02_default_import_probe.txt`](../app/evidence/core02_default_import_probe.txt) |

CORE02 新增 16 项域/服务测试和 3 项离屏 QML 测试，覆盖：空查询、无结果、中文别名、30 项上限、同名 ID、空目标只读导航、删除/停用/版本变化、脏草稿保护、准备意图、其它命令不可执行、目录路径脱敏、查询无 SQLite 写入、线程边界、Ctrl+K/Esc 焦点、方向键/Enter、合成鼠标点击与返回来源页/查询/选择上下文。V09 的 30 项 skip 是原测试按操作系统平台条件跳过，不计作 PASS。

### 实际执行命令

以下命令均使用同一 Windows venv，执行前删除 `PYTHONUTF8`；日志输出另外设置 `PYTHONIOENCODING=utf-8`。V2/SHELL01/CORE01 的 Qt 测试设置 `QT_QPA_PLATFORM=offscreen`。

```powershell
$py = 'D:\codex\zhangdeng-v2-win11-uat01\.venv-win11-uat\Scripts\python.exe'
Remove-Item Env:PYTHONUTF8 -ErrorAction SilentlyContinue
$env:PYTHONIOENCODING = 'utf-8'
$env:QT_QPA_PLATFORM = 'offscreen'
& $py -m unittest discover -s tests -v
& $py -m unittest tests.test_qml_smoke tests.test_workspace_state -v
& $py -m unittest tests.test_workspace_core tests.test_workspace_core_qml -v
```

V1 回归在仓库根目录执行，V09 回归在 `v2/experiments/V09/zhangdeng_v2_archlab/` 执行：

```powershell
$py = 'D:\codex\zhangdeng-v2-win11-uat01\.venv-win11-uat\Scripts\python.exe'
Remove-Item Env:PYTHONUTF8 -ErrorAction SilentlyContinue
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONPATH = (Join-Path (Get-Location) 'src')
& $py -m unittest discover -s tests -p test_sb005b_quick_commands.py -v

# From v2/experiments/V09/zhangdeng_v2_archlab/
Remove-Item Env:PYTHONUTF8 -ErrorAction SilentlyContinue
$env:PYTHONIOENCODING = 'utf-8'
& $py -m unittest discover -s tests -v
```

语法与差异检查在仓库根目录执行：

```powershell
& $py -m py_compile v2/app/main.py v2/app/workspace_core_bridge.py v2/app/command_nav_bridge.py v2/app/domain/workspace_core.py v2/app/domain/command_navigation.py v2/app/tests/test_command_navigation.py v2/app/tests/test_command_navigation_qml.py v2/app/tests/test_qml_smoke.py
git diff --check
```

默认模式导入隔离探针在 `v2/app/` 目录执行，未创建 `QGuiApplication`、未启动窗口：

```powershell
$env:PYTHONPATH = (Get-Location).Path
& $py -c 'import main, sys; loaded = [name for name in sys.modules if name == "super_brain" or name.startswith("super_brain.")]; print("default_main_import_ok=True"); print("loaded_v1_modules=" + str(len(loaded))); assert not loaded'
```
