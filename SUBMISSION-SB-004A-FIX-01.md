# SB-004A-FIX-01 提交说明

## 基线

- 基线：SB-004A 候审版
- 基线源码 ZIP SHA-256：`40ded4c8784b3a50af22eee53aee3ae337eab7a084aa994c954c730b3c104d61`
- 本次范围：并发领取、worker 所有权和崩溃恢复；未启动 SB-004B / SB-004C / V0.4 后续施工。

## 变更清单

- 新增 `src/super_brain/worker_lock.py`：标准库实现的本地跨进程 worker 锁；支持 POSIX 文件锁与 Windows `msvcrt` 锁。
- 修改 `src/super_brain/automation_rules.py`：同规则事务内串行领取、FIFO 领取、任务 owner 记录、执行关口 owner 校验、仅按明确死亡证据恢复；用户确认工作空间请求时持有 owner 锁直到结果落库。
- 修改 `tests/test_v04a.py`：既有崩溃恢复测试改为释放 worker 锁以模拟真实异常退出，原断言保留。
- 新增 `tests/test_sb004a_fix01_independent.py`：纳入总控附件提供的两项独立回归。
- 新增 `tests/test_sb004a_fix01_worker_recovery.py`：跨进程竞争领取、活 worker 保护、进程终止后恢复、待确认队列占用、工作空间确认 owner、规则撤权及旧版无 owner 记录场景。

## 数据库与测试

- schema 维持 v7；owner ID 写入现有 `automation_run_events.details_json`，无数据库迁移。
- 全量回归：160 项通过；`ResourceWarning` 提升为错误仍全部通过。
- 编译检查通过。
- 附件的两项独立复现均通过。
- 运行细节和已知限制见 [`TEST-RESULTS-SB-004A-FIX-01.md`](TEST-RESULTS-SB-004A-FIX-01.md)。

## 验收边界

开发验证环境为 Linux / Python 3.12.14。Windows 11、真实 GUI、Windows `msvcrt` 锁行为及最终断网与性能验收未完成；本提交不宣称 Windows 实机通过。
