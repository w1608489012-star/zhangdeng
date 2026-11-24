# PRODUCT-REALUSE02-FIX01 修复报告

## 交付状态

**程序性修复与定向回归：PASS。真实 Windows 可见 GUI：NOT_RUN。** 本批没有启动用户安装的第三方应用；所有启动测试只调用仓库内固定的无害合成目标，并使用隔离 SQLite。

- 分支：`v2-product-realuse02-fix01`
- 父 Commit：`31a9f8f46d2669181e2330202ec306971b77c286`
- 父 Tree / 回滚锚点：`9c382317829e7c5a06a4862fd7e80fcaaf9571d0`
- 开工核验：GitHub 远端分支 HEAD 与父 Commit、Tree 一致；最终提交身份由本报告所在分支 HEAD 确定，并在交付回复中提供完整 Commit / Tree SHA。

## 修复内容

### 关闭与资源所有权

`WorkspaceExecutionLabAdapter.can_close()` 保持对启动 worker 在途、`starting` / `running` / `unknown`、未解决计划的关闭阻断。对于任务与审计已可靠回读、外部应用进程已证明创建的已完成启动，V2 现在可以关闭自身会话、释放自己的临时 SQLite 与临时目录；不会向该应用发送终止，也不等待它退出。

若测试目标位于 V2 所有的隔离临时目录，进程尚在运行、进程身份无法确认或目标路径归属无法确认时，仍阻止清理。隔离目标自然退出后才释放对应资源。进程身份回读还核对映像路径，避免将 PID 复用误认为原目标仍在运行。

### 结果状态

- 明确的 V1 `not_submitted` 事实：显示启动失败、未创建进程；可以在资源安全时关闭。
- V1 已提交但工作线程异常/响应丢失：保持 `UNKNOWN`，阻止关闭和重放；只允许独立只读回读恢复，不重跑启动。
- 快速退出：分开表示“已证明创建进程”和“当前仍在运行”。本次固定目标的事实为进程已创建、PID 有效、退出码 `0`、当前已退出；因为没有证据证明其仍处于运行态，状态为失败/已退出，不宣称运行成功。
- `launch_failed` 但没有可独立证明的未提交结果：不推断未创建进程；对于 V2 所有的目标，保持资源关闭阻断。

`WorkspaceExecutionBridge` 的可见摘要相应区分进程创建事实与当前活动状态，不把请求提交、进程退出或未知状态汇总成“应用正在运行”。

## RED → GREEN 与回归

测试均经 EE01 命名入口，使用 Python 3.12.4、pytest 7.4.4、PySide6 6.8.3；Qt 测试为 offscreen 程序测试，不构成可见 GUI 验收。

| 范围 | 最终结果 | 证据 |
|---|---:|---|
| `product_realuse02_fix01` | 6 passed，0 failed / error / skipped；117.797 秒 | `v2/verification/product-realuse02-fix01-evidence/green-fix01-run.log` |
| `product_realuse02` | 8 passed，0 failed / error / skipped；40.672 秒 | `.../green-realuse02-final-run.log` |
| `product_realuse01` | 7 passed，0 failed / error / skipped；29.610 秒 | `.../green-realuse01-run.log` |
| 最终范围核验 | 6 节点收集一致；exit 0；未执行用例 | `.../green-fix01-final-verify-collect.log`、`.../green-fix01-final-verify-summary.json` |

定向新测试覆盖：外部长运行目标与掌灯独立关闭、隔离根目录内目标占用时保留资源、启动 worker 在途阻断、提交后响应丢失的 UNKNOWN 与只读恢复、明确启动失败、进程快速退出。最终 SQLite 断言确认外部目标的运行记录恰为一条；响应丢失恢复后也仍仅一条；未发生二次启动。

RED 证据保留在 `v2/verification/product-realuse02-fix01-evidence/`：

- `red-run-a.log` 与 `red-run-b.log`：各为 1 passed、5 failed，暴露旧关闭/结果状态问题。
- `red-fixed-temp-target-run.log`：1 passed、5 failed。该轮把长运行目标临时放在 pytest 临时路径下，观察到其退出码 `4294967295`；当前证据不足以归因，未作推测。后续测试改为对仓库固定合成目标作身份校验，隔离目录内资源占用另由独立用例覆盖。
- `regression-intermediate-fail-run.log`：`product_realuse01` 曾为 6 passed、1 failed、1 teardown error。失败夹具只有 launcher 异常，没有 V1 可持久核验的 `not_submitted` 事实；修正夹具为 V1 明确返回未提交结果，并保留独立的“异常但结果未知”阻断测试后，7 项回归通过。

早期 RED 两次运行的调度存在一次重复启动记录疏漏；两次均已结束且日志分别保留。所有相关执行均限定于合成目标和隔离数据库，不涉及用户应用或真实用户数据。

## 测试清单继承与源码范围

远端父清单为20个范围、1,211个节点。本批增加 `product_realuse02_fix01` 的6个精确节点；当前为21个范围、1,217个节点。程序化逐项比较结果：父清单全部1,211个节点身份保留，变更/遗漏为0；五个 `static_only` 范围 `v2_full`、`knowledge`、`app_security`、`v1_safe`、`v09_safe` 未改变且未运行。

可核对记录：`v2/verification/product-realuse02-fix01-evidence/approved-nodes-inheritance-final.json`。清单 SHA-256：`approved_nodes.json` `74ca8c3a76555a6edf10d721dc3f3a5a28a92b5b97228fbe3732c3ce5e1a9760`；`test_scopes.json` `b24673b2e7c99ae6742e18e941c39c7ae60a175cc9d7ad09a703f1cac40d3f03`。EE01 最终核验 `product_realuse02_fix01` 收集6项，退出码0。

本批 V1 `src/`、`main` 与原有 V1 测试未修改。定向改动限于 V2 工作空间启动适配器、Bridge、相关 V2 测试、EE01 精确范围/哈希清单、固定合成快退目标与证据/本报告。

## 附加检查与限制

- `compileall -q v2/app`：PASS。
- 改动相关文本文件的空白扫描：PASS。
- 证据 `.log` / `.json` 脱敏路径扫描：未发现本机 `D:\codex`、用户配置目录或临时目录路径。
- 原生 Git 工作区检查与 `git diff --check`：BLOCKED；本次授权工作区为无 `.git` 元数据的导出目录。使用 GitHub API 创建提交不等同于原生 Git clone/fetch/push，报告不作此类声明。
- Windows 可见 GUI、DPI、鼠标键盘和真实用户应用验收：NOT_RUN。
- 没有运行 V2 全量；只执行本批范围及 REALUSE01/02 相关定向回归。
- V03B：UNRESOLVED；FILE-CORE03：LOCKED。

## 回退

如总控拒绝本批，可将 `v2-product-realuse02-fix01` 回退到父 Commit `31a9f8f46d2669181e2330202ec306971b77c286`（Tree `9c382317829e7c5a06a4862fd7e80fcaaf9571d0`）。本分支不合并、不发布。
## 关键文件身份（SHA-256）

| 文件 | SHA-256 |
|---|---|
| `v2/app/domain/workspace_execution_lab.py` | `5f6f1b6165b94321fc59a4d801902befe748cc4eca0267042c720cbd94f3a9d1` |
| `v2/app/workspace_execution_bridge.py` | `662edea5f2fe0abe6633782dbbc593570d557da602380b5d14e5719236d32582` |
| `v2/app/tests/test_product_realuse01.py` | `f6b5082746c2a2e58a5af456bcca2fa9f8751f6e2105b8b3688d9aac12d916e7` |
| `v2/app/tests/test_product_realuse02_fix01.py` | `3495a3c9cccb9887eae35b554c193187368a2d8deaf072bbe5704da73ee62790` |
| `v2/app/evidence/test_targets/workspace_launch_quick_exit.exe` | `75bec3e7f3d9c557554731d9b189979fbee1083b8511330089b69243bf42128a` |
| `v2/tools/test_runner.py`（EE01 canonical） | `70df37e46d952c0d39146a99bc340b82b00ae96efd0e6ee651cb334fcfbf2933` |
| `v2/tools/approved_nodes.json` | `74ca8c3a76555a6edf10d721dc3f3a5a28a92b5b97228fbe3732c3ce5e1a9760` |
| `v2/tools/test_scopes.json` | `b24673b2e7c99ae6742e18e941c39c7ae60a175cc9d7ad09a703f1cac40d3f03` |