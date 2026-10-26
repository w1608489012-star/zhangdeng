# SB-002-FIX-02 修复与复验提交记录

签发日期：2026-10-22  
项目：最强大脑 Super Brain V0.2  
状态：定点修复与本地自动化自检完成，提交总控复验；Cloud 未宣布验收通过。

## 修复范围

### 健康案例与问题状态

- `resolve_health_case()` 只更新健康案例状态，不再写入其待确认问题的 `resolved_at_utc`。
- 新增 `resolve_health_note()`，只允许将一条问题记录标记为已确认；不会改变父案例状态。其他记录类型和不存在的 ID 会被拒绝，重复确认不会覆盖原确认时间。
- 故障记录窗口现在逐条显示问题 ID 和“待确认 / 已确认”状态，并提供针对单条问题的确认操作。
- HTML 报告按问题自己的 `resolved_at_utc` 显示状态，并说明关闭案例不会自动确认问题。既有问题和证据未删除。

### 设备档案当前值排序

- `latest_device_facts()` 先按 `recorded_at_utc` 取最新资料；记录时间相同则以较大的数据库 ID 稳定决胜。
- 较晚写入但记录时间较早的人工补录资料仍保留在历史中，不会覆盖当前档案值。

本次没有数据库 schema 变更、数据清理或新增运行期第三方依赖。

## 自动化测试与执行环境

执行环境：Linux x86_64 云容器，Python 3.12.14；不是 Windows 11，也不是目标惠普电脑。

执行命令：

```text
PYTHONPATH=src python -m unittest discover -s tests -v
python -m py_compile src/super_brain/*.py tests/*.py run_super_brain.py
```

结果：原有 28 项测试与本次新增 2 项回归测试，共 **30 项通过**。源码、测试和启动入口的编译检查通过。30 项用例名称与逐项结果见 [`TEST-RESULTS-FIX-02.md`](TEST-RESULTS-FIX-02.md)。

新增回归测试：

1. `test_resolving_case_does_not_confirm_questions_and_report_tracks_each_state`：关闭案例后两个问题仍待确认；只确认其中一项后，报告分别显示一项待确认和一项已确认；关闭数据库并重新打开后状态仍保留。
2. `test_latest_fact_uses_recorded_time_then_id_across_sources`：混合自动采集和人工补录，验证较早的后补历史值不覆盖新值，并验证相同时刻以 ID 稳定排序。

另更新既有健康案例测试，明确验证关闭案例不会更改问题状态。自动化数据均为合成输入，使用临时 SQLite 数据库，不读取目标硬件，也不联网。

### SQLite 测试连接审查

Python 的 `sqlite3.Connection` 上下文管理器只处理事务，不负责关闭连接。测试中直接创建的 SQLite 连接已改用 `contextlib.closing` 明确关闭；`LocalStore` 连接在测试路径中显式调用 `close()`，需要异常清理的路径使用 `finally`。新增测试也在临时目录退出前关闭数据库连接。

## Windows 与实机测试状态

- **Windows 11 实机测试未完成。** 当前执行环境没有 Windows；本轮按施工令不安排用户电脑测试。
- 没有验证目标电脑硬件采集、GUI 实际交互、断网运行、CPU / 内存占用或实际异常降频识别。
- 未执行 Windows 打包，也未生成 Windows 可执行文件。

## 已知限制

- Windows 系统 API、实际 GUI 和硬件采集仍须在 Windows 11 环境复验。
- 本轮没有自动重写历史 `resolved_at_utc`。如果早期测试版曾把案例关闭时间写入问题记录，该时间无法与用户明确确认的时间可靠区分；为保护历史记录，程序不会猜测或覆盖。新建及本次修复后的问题状态按独立确认操作处理。
- 其余 V0.2 限制沿用 [`SUBMISSION-V0.2.md`](SUBMISSION-V0.2.md)，包括候选规则未针对目标机器校准、趋势仅基于已有数据，以及历史数据不自动清理。

## 本次归档

- 完整源码 ZIP：`super-brain-v0.2-fix-02-source.zip`
- SHA-256：见归档旁的 `super-brain-v0.2-fix-02-source.zip.sha256`。
- 归档包括源码、测试、README、SB-001 / SB-002 施工记录及 Windows 构建脚本；不含数据库、用户数据、虚拟环境、构建输出或测试缓存。

本提交等待总控复验。本记录不代表封存通过，也不授权启动 V0.3。
