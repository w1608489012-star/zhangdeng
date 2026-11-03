# G6B-WIN01-FIX02 变更清单

基线：`G6B-WIN01-FIX01-rev1`，提交 `276cc42`。本轮分支：`g6b-win01-fix02`。

- `src/super_brain/app.py`：采样成功后先更新最新样本及主界面；协调、自动化和各界面刷新步骤分别捕获异常，避免单项后处理故障跳过后续服务或采样定时器。
- `src/super_brain/app.py`：下一次采样安排放入 `finally` 路径；定时器安排失败时暂停监测、恢复“开始监测”按钮并报告原因。
- `src/super_brain/app.py`：采样器 / 样本持久化失败时复用明确暂停与错误提示；应用关闭过程中不再安排新的采样回调。
- `tests/test_g6b_win01_fix02_monitor_poll.py`：新增协调、自动化异常、采样失败及定时器失败的回归测试。
- 保留 FIX01 的底栏布局、PyInstaller 6.22.3 固定版本、PowerShell UTF-8 BOM 编码和 BOM 检查。

未修改监测规则、权限与 AI 核心逻辑、SQLite schema 或用户数据；没有构建、覆盖或修改 EXE。
