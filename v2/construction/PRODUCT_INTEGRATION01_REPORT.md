# 掌灯 V2｜PRODUCT-INTEGRATION01 施工报告

日期：2026-11-17
分支：`v2-product-integration01`
基线：`5f8a2d9057d2d2774dde59e9be373fd84e97e760`
状态：源码与自动化回归完成；人工可见窗口验收为 **NOT_RUN**。

## 完成范围

1. 应用入口按实际 CLI 参数映射为有类型的 `demo`、`isolated_workspace`、`isolated_planlab` 会话模式，并把只读模式信息传到首页、侧栏和工作空间页。
   - 演示模式只显示内存中的合成数据，不创建 V1 Store。
   - 临时工作空间模式明确指出保存会写入临时数据库。
   - 计划实验模式把配置保存与显式生成/取消计划的写入分开说明；生成、取消会留下任务、计划和审计记录，但不授权或执行。
   - 临时数据正常退出后清理；崩溃时不保证清理，也不能作为持久审计。所有模式都说明未接入正式用户数据库、未访问个人文件、未真实授权或执行。
2. 首页读取现有 CORE01 编辑器和 CORE04 已缓存的状态，不为显示摘要再发起数据库查询。显示安全名称、短 ID、已保存版本、草稿、版本冲突、停用、删除及读取/保存错误状态；继续入口保留当前 ID、草稿及未解决计划守卫。
3. 首页任务摘要只使用当前工作空间已读历史。取消记录详情核对前显示待核对；只有所选详情与最近记录 ID 匹配且审计一致时才显示“已核验取消”。未知状态仍提示核查，不推断实际影响已撤销。
4. 工作空间页面将主要状态改为面向用户的中文，保留保存/重新读取、草稿保护、版本冲突、只读目标、安全预览、逐项预检、取消核验、历史详情和未知状态提示。修正重复状态标签；设备、文件、设置等未接入区域仍如实标示未接入。

没有修改 V1 `src/`、V1 `main`，没有新增页面，没有连接正式数据库、个人文件、授权或真实执行。临时 SQLite 预览、取消及相关 V1 回归都在合成数据/临时目录中运行。

## RED→GREEN 与自动化结果

先运行新增跨模式、首页和工作空间 QQuickWindow 测试。初始 9 项测试出现 13 个断言失败，记录在 [`product_integration01_red.log`](../app/evidence/product_integration01_red.log)。后续迭代日志还保留了 9 项目标测试中的 5 fail/2 error、4 fail、1 fail，以及一次 119 项全量中的 3 fail（[`round1`](../app/evidence/product_integration01_green_round1.log)、[`round2`](../app/evidence/product_integration01_green_round2.log)、[`round3`](../app/evidence/product_integration01_green_round3.log)、[中间全量](../app/evidence/product_integration01_v2_full.log)）；这些是未匹配最终文案/状态的中间结果，已按实际状态修正，并未从套件中删除测试。

最终回归如下：

| 范围 | 结果 | 日志 |
|---|---:|---|
| PRODUCT-INTEGRATION01 新增跨模式/跨页面 | 13 passed | [`product_integration01_target_final.log`](../app/evidence/product_integration01_target_final.log) |
| V2 全量 | 123 passed，0 failed；原 110 项保留并新增 13 项 | [`product_integration01_v2_full_final.log`](../app/evidence/product_integration01_v2_full_final.log) |
| CORE01 工作空间 | 21 passed | [`product_integration01_core01_final.log`](../app/evidence/product_integration01_core01_final.log) |
| CORE02 Ctrl+K 导航 | 22 passed | [`product_integration01_core02_final.log`](../app/evidence/product_integration01_core02_final.log) |
| CORE03 计划预览 | 21 passed | [`product_integration01_core03_final.log`](../app/evidence/product_integration01_core03_final.log) |
| CORE04 历史 | 19 passed | [`product_integration01_core04_final.log`](../app/evidence/product_integration01_core04_final.log) |
| INTEGRATION 跨模块 | 10 passed | [`product_integration01_integration_final.log`](../app/evidence/product_integration01_integration_final.log) |
| V1 快捷命令回归 | 19 passed | [`product_integration01_v1_quick_commands.log`](../app/evidence/product_integration01_v1_quick_commands.log) |
| V1 `test_v03c.py` 回归 | 32 passed | [`product_integration01_v1_v03c.log`](../app/evidence/product_integration01_v1_v03c.log) |
| V09 隔离实验回归 | 80 run：50 passed、30 skipped、0 failed | [`product_integration01_v09.log`](../app/evidence/product_integration01_v09.log) |

V09 首次从仓库根目录运行时，因未使用 V09 工程目录作为工作目录而有 5 个导入错误；原错误记录为 [`product_integration01_v09_wrong_cwd_failure.log`](../app/evidence/product_integration01_v09_wrong_cwd_failure.log)。之后从 `v2/experiments/V09/zhangdeng_v2_archlab` 运行原套件命令，取得上表最终结果。30 个 skip 是测试自身的平台条件，不计为通过。

`python -m compileall -q v2/app` 和 `git diff --check` 均退出 0，见 [`静态检查日志`](../app/evidence/product_integration01_static_checks.log)。测试环境与实际命令记录在 [`product_integration01_environment.txt`](../app/evidence/product_integration01_environment.txt)。使用 Windows Python 3.12.4、PySide6/Qt 6.8.3、SQLite 3.45.3；自动化 QQuickWindow 测试使用 `QT_QPA_PLATFORM=offscreen`，`PYTHONUTF8` 与 `QT_QUICK_BACKEND` 均未设置。

## 验收状态与遗留风险

- 离屏程序性 QQuickWindow 检查：**PASS**。覆盖三种模式、首页续接/冲突/删除/读取失败、预览与取消摘要、草稿保护，以及 900×650、1366×768 尺寸下核心页面和历史入口存在。
- 真实可见窗口人工验收：**NOT_RUN**。离屏测试不是可见窗口验收证据。
- 混合 DPI、安装包、真实用户数据与完整 43 UI 覆盖：**NOT_RUN**。
- 普通用户任务收益尚未人工测量；文件工具、设置持久化和设备采样仍未接入。
- 崩溃时临时目录不保证自动清理，因此临时数据库不适合作持久审计来源。
- 本提交不冻结 Qt、组合视觉路线 R 或配色方案，也不代表全部 V2 产品架构定稿。

## GitHub 交付

源码、测试、证据与本报告提交到独立分支 `v2-product-integration01`。本报告不包含预先填写的提交 SHA；完成推送后以 GitHub 分支 HEAD 实际回读结果为准。未合并 main，未发布或部署。
