# FINAL-BATCH05-SECURITY-PIN-UPDATE01 报告

## 裁决摘要

**钉定同步：PASS。定向回归：PARTIAL/FAIL。最终29范围回归：NOT_RUN。** 安全插件仅更新获批的 `FINAL_BATCH01_MAIN_SHA256` 常量；23个获准范围中的9个已审源码哈希、插件引用哈希和 runner catalog pin 已同步。批准节点、权限、runner canonical SHA 及五个 `static_only` 锁定保持不变。

九个定向范围均先 `verify`，随后运行了各自锁定清单中的全部节点。当前 EE01 清单实际合计 **135** 节点；施工令标注的128与当前批准清单相差7。名称明确的九个完整批准范围未变，故按其当前批准清单运行并在此纠正数量。未添加、删除或替换节点。

运行结果为 **119 PASS、16 FAIL、2 ERROR、0 SKIP**。`function_closure03`、`product_realuse12`、`product_realuse13`、`product_realuse14` 未满足全绿条件，因此不启动29范围完整回归。确认 `function_closure03` 的失败包含产品保护触发器阻断 V1 已有工作流修改/删除合同；遵照施工令，不在本轮继续修改产品源码。

## Git 与审计身份

| 项目 | 值 |
|---|---|
| 分支 | `v2-final-batch05` |
| 开工 HEAD / Tree / Parent | `eeeb964540643e383e5f06972b61b29be57fdc91` / `7f6fedb1db851ba21ccd9b0657b4e1dbe911f108` / `4011c4599db6b505461bd94e1c3e26656e7d425b` |
| 独审包 | `FINAL_BATCH05_INDEPENDENT_SECURITY_REAUDIT02.zip` |
| 独审包 SHA-256 | `b3d2ce22e0f634df3fdeb76e4ac41b301de8f51ef027acd0320ae9adc720db57` |
| 钉定提交 | `b695cd9b373b48a2dc8d590a52adc94bd36c0d92` |
| 钉定提交 Tree / Parent | `9790a38f8b469b29a919f12e5649f95488c8706d` / `eeeb964540643e383e5f06972b61b29be57fdc91` |
| 钉定后 App Tree | `c41c51d49c318ef0e2a540f053c39bd859515ac0` |

独审 ZIP SHA 与总控给定值一致；包内 `SHA256SUMS.txt` 引用的报告及精确清单哈希均复核通过。受审整改 App Tree 与当前产品源码保持一致。V1 `src/`、V1 `tests/` 和 `main` 分支未修改。

## 安全插件和 EE01 精确钉定

插件变更前后完整文件 SHA-256：

- 更新前：`d8e95a0a1411ef832c365a33c601bb0ef0c283c939537f17f5bce7eafbf90f64`
- 更新后：`433d47efef0cc615bd3883081acd063d6228f250e98859165ee5888684d6043d`

字节级差异只有获准常量：

```diff
- FINAL_BATCH01_MAIN_SHA256 = "2165d6bbee701aaae4f88effc337c0df24e7549251b96fb31643a4680dcd2f1b"
+ FINAL_BATCH01_MAIN_SHA256 = "7c6fc102660cf234be34432bd055e080b0975c0afd2c427026f498b7bea14289"
```

插件其他字节完全相同；命令白名单、票据机制和拦截路径未改。

钉定结果：

- 23个获准范围内的9个已审源码文件共更新44个范围内路径钉定实例；不改变范围清单或执行权限。
- 顶层安全插件 SHA 及 `function_closure05`、`product_realuse02_fix01`、`product_realuse11`、`final_batch01` 四个范围的插件 SHA 均更新为实际插件 SHA。
- `test_scopes.json` SHA-256：`4a7fa128a952a8db8ea2b2a57d7a2d04b66c21387851bfa3a5bed570e5c8c85b`。
- `test_runner.py` 的 `EXPECTED_CATALOG_SHA256` 与之相同。
- runner canonical SHA 保持 `17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534`。
- `approved_nodes.json` 逐字节未变，SHA-256 仍为 `3e306f1ee43da05e596c4662dd1fef5c0404dcfd3cabd34602a95072ea9f8268`。
- 29个 approved 范围、380个批准节点及五个 `static_only` 范围均保持原身份和状态；未执行任何 `static_only` 范围。
- `v09_safe` 外部 pin 未改，来源未验证事项继续保留。

## 定向 verify 与 run

Python 3.12.4、pytest 7.4.4、PySide6 6.8.3，均通过 EE01 正式入口执行。九个 `verify` 全部 `VERIFIED / NOT_RUN`，九个命名范围的源码及节点身份核验通过。随后九个 `run` 均使用锁定的完整范围：

| 范围 | 当前锁定节点 | run 结果 |
|---|---:|---|
| `gui_closure04` | 21 | 21 PASS |
| `final_batch01` | 11 | 11 PASS |
| `function_closure02` | 17 | 17 PASS |
| `function_closure03` | 20 | 9 PASS、11 FAIL、1 ERROR |
| `product_realuse09` | 10 | 10 PASS |
| `product_realuse10` | 13 | 13 PASS |
| `product_realuse12` | 11 | 10 PASS、1 FAIL、1 ERROR |
| `product_realuse13` | 23 | 20 PASS、3 FAIL |
| `product_realuse14` | 9 | 8 PASS、1 FAIL |
| **合计** | **135** | **119 PASS、16 FAIL、2 ERROR、0 SKIP** |

与施工令给出的节点数相比，实际批准清单分别为：`product_realuse09` 10（令中9）、`product_realuse10` 13（令中10）、`product_realuse14` 9（令中6）；其余范围一致。该差异未通过编辑清单解决，测试运行始终使用现有批准节点数组。

运行 ID 与每个失败节点、summary、原始 collection/run log 详见 `v2/verification/FINAL_BATCH05_SECURITY_PIN_UPDATE01/EE01_RUN_LEDGER.json` 及同目录原始证据。

## 缺陷与阻断

### 发现的产品合同回归

`function_closure03` 的 `test_run_preview_fails_closed_after_workflow_version_changes` 和 `test_disabling_or_deleting_workflow_after_preview_blocks_manual_run` 在 V1 `WorkflowService.update_workflow()` / `delete_workflow()` 路径收到 `sqlite3.IntegrityError: v2_workflow_edit_protected`。共享 SQLite 连接上的 V2 TEMP trigger 不仅保护旧 V2 编辑会话，也拦截 V1 服务更新或删除启用/授权工作流。相关 V1 生命周期冲突测试无法继续验证版本变化、停用或删除后的手动运行阻断。该问题与本轮安全改动直接相关，需总控裁决后另行授权处理；本轮不改产品源码、不降低断言。

同一范围还有工作流运行保持 `queued`、QML 确认/预览不可见及资源等待状态不符等失败；一项 ERROR 报告受保护路径下的 `FileNotFoundError`，清理时另有 WinError 32 未释放文件警告。根因尚未统一判定。

### 其他失败

- `product_realuse12`：工作流确认弹窗未显示；另有清理阶段 WinError 5 `PermissionError`，未据此修改源码。
- `product_realuse13`：三项自动化来源审批场景均未达到终态，观察到 `claim_next` 的 `FileNotFoundError`（`mkdir`）及 queued 状态；清理时适配器仍处于等待授权，无法关闭。根因尚待定位。
- `product_realuse14`：情境编辑的“添加条件”控件为 disabled，测试未能添加固定条件。

`product_realuse09` 的获准性能节点按其测试合同刷新了 `v2/tools/evidence/product-realuse09-performance.json`。该文件所记录的是本次隔离执行的一次测量；其更新随本次交付保留，不据此推断长期或其他设备性能。

## 两项安全整改的实测状态

- **SEC-01：GREEN（定向程序回归）**。`gui_closure04` 21/21 PASS，覆盖工作流选中后状态改变、保存预览后状态改变、提交竞态、SQLite 事实不变及草稿保留。该范围不是 Windows 可见验收。
- **SEC-02：GREEN（定向程序回归）**。同一 21/21 范围覆盖关闭前预检、Bridge 关闭态后端拒绝以及关闭重试路径。未进行 Windows 原生集中复验。
- **final_batch01：GREEN**，11/11 PASS；本轮插件 pin 已使其正式范围通过 EE01。

## 全量回归与保留责任

九范围已有失败，故29范围完整 `verify/run` 按前置条件 **NOT_RUN**；不将其记作 BLOCKED 或 PASS。不会对五个 `static_only` 范围运行任何测试。

`OBS-SEC1-01`、`DEF-SEC2-01` 按总控要求保持 P3，不改源码。N-05 PARTIAL；D-UAT02-02 OPEN；FILE-CORE03 LOCKED；V03B UNRESOLVED；REM-005 MITIGATED；11个 `@v09` 外部 pin 来源未验证；`workflow-manual-run` 未启用。FIX02、Batch04、Batch05 均未关闭。

## 后续建议与边界

1. 先由总控裁决共享连接 TEMP trigger 与 V1 `WorkflowService` 写入合同的冲突；保留现有 RED/失败证据。
2. 另行确认是否接受现有批准清单的135节点口径，或先由清单负责人修正文档计数。当前未增加、删除或替换测试节点。
3. 处理产品缺陷并获得新的源码复审/批准后，重跑必要定向范围；只有定向范围满足合同，才安排29范围完整回归。
4. Windows 原生集中复验仍待 Grok Bot；本轮没有可见桌面验收。

本轮未修改 V1 或业务产品源文件；没有推送、合并、发布或启动 Batch06。
