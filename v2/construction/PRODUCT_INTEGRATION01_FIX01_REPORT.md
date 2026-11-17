# PRODUCT-INTEGRATION01-FIX01 修复报告

日期：2026-11-17
分支：`v2-product-integration01-fix01`
测试基线：远端分支 `925dd2f5ebb25ff39b3985a65fb2538051e41ee8`

## 修复范围

修复首页使用展示短 ID 关联任务详情和当前工作空间所造成的身份混淆。测试构造了完整 ID 不同但前 8 位相同的合成记录；这证明的是身份一致性防御问题，不表示用户数据曾发生事故。

- 任务历史适配器现在仅在 Python 内使用完整运行 ID、当前完整工作空间 ID和已成功加载的详情 ID判断“详情是否属于当前工作空间的最新记录”。刷新、切换工作空间、清除选择、选择失败、历史读取失败或详情读取异常都会使该状态为 false。
- 计划适配器现在在 Python 内比较完整计划归属 ID 与编辑器当前完整工作空间 ID；存在预览与部分计划状态时才提供匹配布尔值。计划对象自身的完整 ID 也须与内部 owner 一致。
- 两个桥接仅向 QML 提供布尔值 `detailIsLatestForCurrentWorkspace` 和 `belongsToSelectedWorkspace`。首页使用这两个值；短 ID 仍只用于展示。
- 现有协调器安全守卫保持不变。合成测试先确认该守卫拒绝切换，再通过测试专用直接状态变更模拟已经不一致的内存视图，验证首页不误归属。
- 没有修改 V1 源码、权限规则、执行逻辑或数据库业务逻辑。

## RED / GREEN 证据

使用两个不同完整运行 ID（`e11ce001-…-0002` / `e11ce001-…-0001`）及两个不同完整工作空间 ID（`d00d0002-…-0001` / `d00d0002-…-0002`），各自共享前 8 位。记录和路径均为合成数据，SQLite 由测试临时创建。

- RED：`v2/app/evidence/product_integration01_fix01_red_qml.log`。旧逻辑将运行 B 的 `verified_cancelled` 详情套给最新运行 A；也将 A 的 UNKNOWN 计划归给当前工作空间 B。测试将 A 的合成时间明确设为晚于 B，两个首页测试均失败并打印了错误摘要。
- RED：`product_integration01_fix01_red_history.log`、`product_integration01_fix01_red_plan.log`。在生产属性尚未添加时，针对新内部身份谓词的测试因属性缺失失败。
- GREEN：`product_integration01_fix01_green_collision_targeted.log`。两类服务层测试及两类首页 Qt Quick 测试共 4 项通过。
- `total_changes` 断言确认查看首页、历史详情和匹配状态不会造成额外 SQLite 写入。

## 回归测试

测试解释器为现有 `.venv-win11-uat`：Python 3.12.4、PySide6/Qt 6.8.3、SQLite 3.45.3。程序性 Qt 测试使用 `QT_QPA_PLATFORM=offscreen`；`PYTHONUTF8` 未设置，`QT_QUICK_BACKEND` 未设置。环境记录见 `product_integration01_fix01_environment.txt`。

| 范围 | 命令 | 结果 | 日志 |
|---|---|---:|---|
| V2 全量 | `python -m unittest discover -s v2/app/tests -v` | 128 项通过；退出码 0 | `product_integration01_fix01_v2_full.log` |
| V1 快捷命令回归 | `python -m unittest discover -s tests -p test_sb005b_quick_commands.py -v` | 19 项通过；退出码 0 | `product_integration01_fix01_v1_quick_commands.log` |
| V1 V03C 回归 | `python -m unittest discover -s tests -p test_v03c.py -v` | 32 项通过；退出码 0 | `product_integration01_fix01_v03c.log` |
| V09 隔离实验回归 | `python -m unittest discover -s tests -v`（在 V09 实验工程运行） | 80 项：50 通过、30 跳过；退出码 0 | `product_integration01_fix01_v09.log` |
| Python 编译检查 | `python -m compileall -q v2/app` | 退出码 0 | `product_integration01_fix01_compileall.log` |
| 差异空白检查 | `git diff --check` | 退出码 0 | `product_integration01_fix01_diff_check.log` |

V09 的 30 项跳过由测试明确标记为 POSIX 专项或 Windows 未覆盖，不计为通过。V2 全量保留原 123 项并新增 5 项；没有用 NOT_RUN 项抵扣通过数。

## 未执行项目与安全边界

- 人工 GUI、真实可见窗口、DPI 与正式数据库：`NOT_RUN`。本轮 Qt Quick 仅做 offscreen 程序性测试。
- 未安装 SDK、Rust 或系统级工具；未访问正式数据库、个人文件或真实启动器。
- 未修改或合并 V1 `main`，未发布，也未冻结 V2 架构。
