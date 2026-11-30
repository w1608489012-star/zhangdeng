# 最终回归与发布门禁账本

不以旧 PASS 或 VERIFY/VERIFIED 替代 FINALIZE 新源码上的真实执行证据。不得绕过安全插件。本轮不跑完整 29 范围回归。FIX02、Batch04 尚未正式关闭，不启动 Batch06。

产品源码锚点：`89f7ab4bd10a17157bb8c6d763dfe83121967b17`（2026-11-30 17:24:37 +0800，`fix: close final batch05 GUI residuals`）。之后工作树只有文档/证据归档提交，`v2/app` 树与该锚点相同。

累计 GUI 矩阵：总控已将 N-01 正式 PASS，更新为 **74/76**。N-05、N-06 保持 PARTIAL。

| 范围 | 最近一次真实执行 | 是否在 FINALIZE `89f7ab4…` 之后 | 缺口 | 是否留待统一发布前回归 |
|---|---|---|---|---|
| gui_closure04 | GREEN `20261130T091258268081Z` **PASS 21/21**（FINALIZE 离屏 EE01）。随后 VERIFY `20261130T091755301616Z` 为 VERIFIED / **NOT_RUN**，不是又一次 PASS。 | 是 | 无新的执行缺口；不得把 VERIFY 写成 PASS | 发布前可按门禁决定是否再跑，但不是「缺首次 FINALIZE 后执行」 |
| function_closure02 | 上轮记录 PASS 17/17，执行发生在 FINALIZE **之前**。范围含工作流关闭/草稿路径，而 FINALIZE 改了 `App.qml` 与 `WorkflowCenterPage.qml`。 | 否 | 缺 FINALIZE 之后一次真实执行 | **是** |
| product_realuse06 | 上轮 PASS 8 + 1 既有 symlink SKIP，为 FINALIZE 之前执行 | 否 | 若范围覆盖上述 QML，缺 FINALIZE 后真实执行 | **是** |
| product_realuse10 | 上轮 PASS 13/13，为 FINALIZE 之前执行 | 否 | 同上 | **是** |
| gui_closure02 | 维持 FIX02 期 GREEN 记录，未在 FINALIZE 后重跑 | 否 | 源码已变，缺 FINALIZE 后真实执行 | **是** |
| gui_closure03 | 同上 | 否 | 同上 | **是** |
| product_realuse09 | 同上 | 否 | 同上 | **是** |
| final_batch01 | **仍为 BLOCKED**（KNOWLEDGE-CORE02-FIX01 安全插件） | 不适用（未解除） | 安全插件阻断保留至发布门禁；不得以本轮复验或旧结果解除，不得绕过安全插件 | **是（发布门禁，不可绕过）** |

五个 static_only 保持锁定，不纳入本表「待跑」执行。FILE-CORE03 保持 LOCKED。V03B 保持 UNRESOLVED。D-UAT02-02 偶发 0xC0000005 继续跟踪（本轮未复现 ≠ 已修复）。Automation / Workflow「已连接」原生空态须待 lab 批准后再补，不在未授权情况下用已批准 lab 代替。
