# DEF-11 原始责任合同与追溯

## 原始来源

- 路线图：`D:\codex\handoff\final-batch05-full-product-integration-audit01\DELIVERABLE_I_DEFECTS_IMPACT_AND_REMEDIATION_ROADMAP.md`
- 路线图 SHA-256：`dcb7bdbbb267feb8daddb105a1d160532da00a6b994e96e6a4f70fe7d187abe1`
- 原始位置：第 21 行摘要、第 55 行责任表。

## 原始 DEF-11 责任

> DEF-11 | P2（中等） | CLI 窗口参数陷阱（`--dev-window-size` 静默切回 demo） | `v2/app/main.py:59` | 仅传 `--dev-window-size` 会将 `product_mode` 判为 `False`，静默退回 `demo` 演示壳。 | 将纯窗口尺寸参数与实验模式标志解耦，并确保正式模式实机验收不误落入演示/隔离模式。

交付物 C 的既有正式模式装配探针也记录了同一现象：单独使用 `--dev-window-size 1366x768` 得到 `sessionMode=demo`；与 `--dev-isolated-db` 一起使用则进入 `isolated_workspace`。该项不是新的功能请求，也不授权新增实验能力。

## 需求与 FUNC 追溯

- 产品需求矩阵 `DELIVERABLE_A_REQUIREMENTS_TRACEABILITY_MATRIX.csv`，SHA-256：`4b27f38d1f4ff775d9fb0e58889e26e7c34ce715f766f691d2d1c75590be24e5`。DEF-11 对应 **REQ-01**：本地优先、无默认云依赖的 Windows 桌面控制中心；该矩阵将 `main.py:56-83` 列为启动配置实现位置。
- 功能完整性账本 `DELIVERABLE_B_PRODUCT_COMPLETENESS_LEDGER.csv`，SHA-256：`127edf8b712b55bfc9320123e7cb51dbfc40812ff69be925f5dc453e24847175`。逐行核查全部 44 项 FUNC 及所有引用 `main.py` 的条目后，**没有为 CLI 启动参数/产品模式选择单列的 FUNC ID**。因此本责任以 `REQ-01 + DEF-11` 追溯，不臆造 FUNC 编号、不调整任何功能评级。账本中的 `FUNC-40` 是统一关闭安全门与异步收尾（`main.py:857-969`），不是启动参数责任，不能误记为 DEF-11 的直接归属。

## 施工边界

实施仅移除 `dev_window_size` 对 `requested_development` 的影响。实际实验标志仍选择原实验路径；显式 `--demo-shell` 仍进入 demo；demo 与真实实验标志冲突仍拒绝。窗口尺寸解析和尺寸应用代码未改。
