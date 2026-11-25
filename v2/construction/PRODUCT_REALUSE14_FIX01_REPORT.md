# PRODUCT-REALUSE14-FIX01｜联动回归与源码一致性修复报告

## 结论

**程序回归：PASS。** 指定的 REALUSE13、REALUSE14、REALUSE11/12、FUNCTION-CLOSURE01—05 及效率烟测均先经 EE01 `verify`，再经命名入口运行；合计 **139 passed，0 failed，0 error，0 skipped**。`compileall` 退出码为 0。测试执行的是已核对父 Tree 的隔离源码快照；提交后还需以最终远端 Tree 回读源码和清单，回读结果见交付记录。

**原生 Git 检查：BLOCKED。** 本工作目录无 `.git` 元数据；没有把 GitHub API 提交称作本地 Git commit/push。由 GitHub API 从精确父提交创建独立分支和提交，使用非强制、期望父 SHA 保护更新分支指针。

本批没有界面改造、真实 GUI、正式数据或 V1 代码修改。V03B 仍为 **UNRESOLVED**；FILE-CORE03 仍为 **LOCKED**。

## 父版身份与源码调查

| 项目 | 核验结果 |
|---|---|
| 父 Commit / Tree | `d2235ab37ae18892818e9f1ffa66655ecfb1aa48` / `0ea852620a32ba0759f95be104e3e778f865fe29`，GitHub 元数据与任务指定一致 |
| 目标分支 | `v2-product-realuse14-fix01` 开工前查询无同名远端分支 |
| 父源码快照 | 从该 Commit 的 GitHub Tree/API 获取；304 个审查路径中，297 个本地 Git Blob 与父 Tree 完全相同；其余 7 个是本批有意改动的文件 |
| 审批节点 | `approved_nodes.json` 保持父版原字节，SHA-256 `654b6680e058cbcd992aee8cccb8dd726f590db7ec89fada30a7347913d0b7c8`，33 个范围、1,334 个节点 |
| 桌面验收 | 未执行；本批为程序回归和源码一致性修复，不宣称 GUI 验收通过 |

父 Commit 的远端 `test_scopes.json` 给出的哈希归属与任务描述不同：`f4ccef2ba5d2a649110de401d66dd090913fceb0af28f9af2c2a7eed66c6f861` 属于 `product_realuse11` 的 `automation_manual_execution.py` pin；`product_realuse13` 的 pin 是 `16fa1a7d72304c611f789024ce4f711fd813e015fcf43f2beaac85599872a11c`。父版 REALUSE13 远端源码 Blob 为 `03bde9310c8eab1c1c087bcf451ea76a6c837ff2`，其在 REALUSE13 与 REALUSE14 快照中未变。由此，现有远端证据不能支持“REALUSE13 期望 f4ccef”或“存在另一份未提交且已通过测试的 REALUSE13 源码”这两个判断；也不能仅凭没有 `.git` 的导出目录彻底排除历史上曾存在未提交副本。报告不对不可访问的历史工作目录作推断。

可复现的真实缺陷是父版 `automation_persistent_schedule.py` 将 `workflow_link_enabled` 传给不接受该参数的 `ManualAutomationRuleService.__init__()`；执行路径还需在本次显式许可下允许经过核验的 `start_workflow` 动作。原始 REALUSE13 回归曾为 1 PASS、1 FAIL、6 ERROR；修复后同一 8 个批准节点通过。

## 修复与安全合同

1. `ManualAutomationRuleService` 增加显式布尔参数 `workflow_link_enabled=False`，拒绝非布尔值。默认许可仍关闭。
2. 默认动作集合不变，仍仅含 `record_event`、`diagnostic_summary`；只有显式工作流联动许可打开时，才把 `start_workflow` 加入可派发集合。
3. 派发装配及执行前复核工作流身份、精确版本、启用状态、授权版本和定义有效性；规则许可、工作流许可、人工审批及 V1 调度/锁/队列合同仍各自生效。未批准动作集合未扩大。
4. 定时适配器将相同显式许可传递到父类，并在装配、领取路径复核工作流绑定；没有该许可时保持拒绝。
5. UNKNOWN 路径仅补充安全的失败阶段/类别/位置诊断，继续保留未决事实和关闭保护；不自动重试、不清除锁、不输出本机路径或异常正文。
6. REALUSE12/13 测试夹具使用短临时前缀并核对 WorkerFileLock 路径长度；REALUSE13 仅增加隔离测试所需的确定性合成协调事实。没有删除或放宽安全断言，批准节点身份未改变。

### RED → GREEN

| 阶段 | 证据 | 结果 |
|---|---|---|
| RED：父版 REALUSE13 联动回归 | `ee01-20261125T121654851475Z-{collect.log,run.log,summary.json}` | 1 PASS、1 FAIL、6 ERROR；运行期构造参数不匹配及审批联动失败可复现 |
| RED：聚焦构造/联动复现 | `ee01-20261125T121945577019Z-{collect.log,run.log,summary.json}` | 0 PASS、2 FAIL、6 ERROR；退出码 1 |
| GREEN：最终 REALUSE13 | verify `125701714084Z`；run `125703400607Z` | 8/8 PASS，0 skip/error，退出码 0 |
| GREEN：最终 REALUSE14 | verify `125720403877Z`；run `125722104155Z` | 6/6 PASS，0 skip/error，退出码 0 |

RED 与 GREEN 的完整原始日志及 JSON 摘要均随分支保存。中间曾出现的 Windows 深临时路径锁文件清理错误，以及本地 API 导出缺少两份父版合成测试辅助文件，已通过短的进程级 TEMP/TMP 和按父 Blob SHA 核对恢复本地测试夹具解决；未更改系统环境、未把辅助文件作为本批变更，也未放宽断言。效率烟测 14/15 的中间失败同样由缺失辅助文件引起；恢复精确父版文件后最终 15/15 通过。

## EE01 最终运行记录

所有命令经 `v2/tools/test_runner.py verify <scope>` 与 `run <scope>` 执行，运行时 Python 3.12.4、pytest 7.4.4、PySide6 6.8.3、Qt offscreen。每行 run summary 中 `collection_exit_code=0`、scope/source hash 与收集节点数相符。

| 范围 | 批准节点 | verify | run | 结果 / 耗时 |
|---|---:|---|---|---|
| `product_realuse11` | 17 | `125630496602Z` | `125631933492Z` | 17/17，5.094s |
| `product_realuse12` | 11 | `125638394306Z` | `125640071646Z` | 11/11，20.015s |
| `product_realuse13` | 8 | `125701714084Z` | `125703400607Z` | 8/8，15.250s |
| `product_realuse14` | 6 | `125720403877Z` | `125722104155Z` | 6/6，2.890s |
| `function_closure01` | 12 | `125726666457Z` | `125727995719Z` | 12/12，3.172s |
| `function_closure02` | 17 | `125732458688Z` | `125734081054Z` | 17/17，15.453s |
| `function_closure03` | 20 | `125751384492Z` | `125753097078Z` | 20/20，10.421s |
| `function_closure04` | 18 | `125805182723Z` | `125806631676Z` | 18/18，5.172s |
| `function_closure05` | 15 | `125813216344Z` | `125814664824Z` | 15/15，6.938s |
| `efficiency_smoke` | 15 | `125823024029Z` | `125824521109Z` | 15/15，1.046s |

五个 `static_only` 范围 `v2_full`、`knowledge`、`app_security`、`v1_safe`、`v09_safe` 均未运行。`approved_nodes.json` 节点数组、范围和 SHA 未变。`test_scopes.json` 仅更新过期/受本批源码影响的 SHA-256 来源 pin 和其校验值；所有原批准节点数组、`execution` 许可、static_only 锁定状态均未变化。`test_runner.py` 只同步其内嵌的 `test_scopes.json` SHA-256；EE01 canonical runner pin 仍为 `24d494819f158b2cf1c6a063b08028109f04c8c44e21d4a5a02535efd976ea62`。

## 最终源码身份（提交前本地字节）

| 文件 | SHA-256 |
|---|---|
| `v2/app/domain/automation_manual_execution.py` | `bc52994f8b69416fb0a799a4c46e071bd62f2faf8ad86eac2b403080e04294b5` |
| `v2/app/domain/automation_persistent_schedule.py` | `e7af6fba0c8893253efc6ea02ae922099cbb627ea640ca5e8ecf06e5cad9d0d4` |
| `v2/app/domain/automation_rule_lab.py` | `662b189479f3811b3a14ef0248eaef867d2279ad343c6ac84c82d1a347b7e41f` |
| `v2/app/tests/test_product_realuse12.py` | `b34e5751bb397689e05efb768561968f5e330e57869b89fa4698b60444cab82f` |
| `v2/app/tests/test_product_realuse13.py` | `77887d22f6d3fed4eae32ef37e20ed8ac05bc8e3db78053c3b59c7d6ab1da422` |
| `v2/tools/test_runner.py` | `5413dd96c8079f91368b8d1a9d3a96908cf32ff3cda821f9c8ed5ff0649450d2` |
| `v2/tools/test_scopes.json` | `b83f1366fa6aa760db42e59658bfed669a6ae40ce595e961123af3267813fdfc` |
| `v2/tools/approved_nodes.json`（未修改） | `654b6680e058cbcd992aee8cccb8dd726f590db7ec89fada30a7347913d0b7c8` |

## 修改文件和证据

本批源码、测试与门禁文件为上述七个已变更文件；新增本报告以及 `v2/tools/evidence/product-realuse14-fix01-source-manifest.json`。最终十个范围各保留 verify/run 的收集日志、执行日志（run）和 JSON 摘要；另保留上述两组 REALUSE13 RED、`realuse14-fix01-compileall.log`。来源 manifest 记录 304 个所审查路径及其父版 Blob SHA。

`compileall -q v2/app`：PASS，退出码 0。相关文本文件尾随空格扫描：未发现。原生 `git diff --check` 因无 `.git`：BLOCKED，不能冒称该 Git 检查通过。

## 未完成与边界

- REALUSE13/14 的程序回归已通过，但没有执行 Windows 可见 GUI、DPI、鼠标/键盘验收。
- 远端回读：实施提交 `d05988c83845974390fc4b5ac4d9311265afd673` 的 Tree `787071638456eda103f4c51ca38e9e4dae175c7f` 已从 GitHub 按提交 SHA 回读。改动的 7 个源码/测试/清单文件、报告、来源清单及最终 REALUSE13/14 原始摘要与运行日志均与上传 Blob SHA 一致；未修改的 `approved_nodes.json` 远端 Blob 为父版 `24de3a29a93ee6c26e09c3d4fb437450a6020817`。因此最终源码回读：PASS。
- 其他自动化/工作流长期验收债务仍按既有台账保留；本批没有扩展或销账功能。
- V1 `src/`、`main` 与旧 V1 测试未修改；未访问正式用户数据、未做真实外部执行。

## 提交身份

父 Commit/Tree：`d2235ab37ae18892818e9f1ffa66655ecfb1aa48` / `0ea852620a32ba0759f95be104e3e778f865fe29`。

最终独立分支：`v2-product-realuse14-fix01`。实施提交：`d05988c83845974390fc4b5ac4d9311265afd673`，Tree：`787071638456eda103f4c51ca38e9e4dae175c7f`；远端源码与证据文件回读均匹配。为将回读结果写入本报告，分支随后会有一个仅更新报告的非强制提交；最终分支 HEAD 与 Tree SHA 在交付消息给出。本目录缺少 `.git`，提交和 ref 更新由 GitHub API 完成，不是原生 Git commit/push。