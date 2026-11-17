# 掌灯 V2｜FILE-HISTORY01 文件任务历史只读接入报告

日期：2026-11-17
仓库：`w1608489012-star/zhangdeng`
施工分支：`v2-file-history01-readonly-audit`
基线：V03B-DIAGNOSTIC01，任务书分支起始 HEAD `4cacaacf7680b74d1c9b75167cffc800c6789e32`，父基线 `e896493811ad116d59d0fa4d2e10839444d1aa35`。

## 完成范围

- 新增 `v2/app/domain/file_task_history.py`：仅在显式 `--dev-isolated-db --dev-file-lab` 会话中使用同一个 V1 `LocalStore` 和现有 FILE-LAB 合成目录。用参数化且有界的只读 SELECT 读取 `file.search`、`file.rename` 的 task、event、permission audit、plan 与 item 事实；列表最多 20 条，详情事件、审计和条目也有上限。
- 搜索事实核对状态、请求/领取/终态事件、执行门审计、合成目录 ID 与结果白名单标量；重命名事实核对完整 task/plan 关系、合成目录、预览事件、条目路径范围、逐项状态与取消审计。缺记录标为不足或需核查，已知事实冲突标为不一致；搜索和计划的核验均不宣称当前授权有效。
- 新增只读 Qt bridge；仅暴露 refresh、select、clear、shutdown 与安全 DTO getter，没有创建任务、预览、取消、审批、执行或删除历史的槽。默认模式、隔离工作空间和 plan-lab 不导入文件历史 domain adapter。
- 在现有 `FilesPage.qml` 内增加本次临时会话历史列表与详情：显示安全合成目录标签、类型、时间、任务和计划状态、匹配/预览项目数、事件与权限记录数、核验结论；不向 QML 提供完整 ID、原始路径、文件路径、异常原因或审计 JSON。搜索上下文变化及离开文件页会清空旧详情。
- 自动化夹具只使用隔离临时 SQLite 和合成文件。V1 搜索、预览、取消接口仅用于生成验收所需真实历史事实；浏览和详情重读前后 `connection.total_changes` 不变，目录文件名、内容和 mtime 不变。

## 测试与证据

Windows 11 build 26300，Python 3.12.4、PySide6 6.8.3；`PYTHONUTF8=0`、`PYTHONIOENCODING=utf-8`。QML 程序性检查使用 `QT_QPA_PLATFORM=offscreen` 与 `QT_QUICK_BACKEND=software`，不是可见窗口验收。

| 范围 | 最终结果 |
|---|---:|
| V2 全量 `python -B -m unittest discover -s v2/app/tests -v` | 191 项：190 通过、1 跳过，退出码 0 |
| FILE-HISTORY01 domain/bridge 定向测试 | 12 项通过 |
| FILE-HISTORY01 QML 交互测试 | 1 项通过；offscreen 鼠标/键盘，在 900×650 与 1366×768 布局尺寸下覆盖 |
| 既有 FILE 页面回归 | 10 项通过 |
| V1 快捷命令 | 19 项通过 |
| V1 V03C | 32 项通过 |
| V1 V04C | 31 项通过 |
| V1 文件搜索定向 | 6 项：5 通过，1 项因当前平台不能创建测试符号链接而跳过 |
| V09 隔离实验回归 | 80 项：50 通过、30 项按 Windows/POSIX 平台条件跳过，退出码 0 |
| Python compileall / `git diff --check` | 通过，退出码 0 |

起始 RED 合同测试记录：[`file_history01_red.log`](../app/evidence/file_history01_red.log)。实现阶段发现任务状态已变更而只保留相反终态事件时被误报为“信息不足”；回归 RED 见 [`file_history01_status_mismatch_red.log`](../app/evidence/file_history01_status_mismatch_red.log)，修正后定向与全量通过见 [`file_history01_adapter_green.log`](../app/evidence/file_history01_adapter_green.log) 与 [`file_history01_v2_all.log`](../app/evidence/file_history01_v2_all.log)。另一次测试断言把合成搜索的匹配数预期写成 3，实际夹具为 4；测试改为与真实搜索记录对照，证据保留于 [`file_history01_item_count_expected_3_red.log`](../app/evidence/file_history01_item_count_expected_3_red.log)，不是产品失败。

V03B 既有 8 项 Windows 原生重命名执行失败继续保持 **UNRESOLVED**。本批未运行这 8 项，未修改 V1 源码或测试断言，也未把其写成通过；根因边界按 [`V03B_DIAGNOSTIC01_REPORT.md`](V03B_DIAGNOSTIC01_REPORT.md) 保留。

## 状态边界与遗留风险

- 人工可见 Qt GUI 验收：**NOT_RUN**。上述 QML 测试为 offscreen 程序性检查，不能代替 Windows 桌面可见窗口观察。
- 未安装系统级工具，未提权，未访问正式数据库、个人文件或目录；未执行任何文件重命名。
- V1 的真实预览与取消接口在合成隔离库中会写入 task/plan/event/audit，这是为验收历史关联而生成的测试事实；本历史浏览功能本身不写库。
- 核验结论只代表本次隔离数据库中可读到的历史事实；未知、缺失或相互矛盾的记录不会被升级成成功或当前授权。
- 远端 GitHub 分支上的文件已读回并校验。远端 GitHub API 的完整树未截断（1630 项）；本批 24 个修改路径的 blob SHA 与本地提交树全部一致。为做干净目录测试，使用了 detached clean worktree，工作树干净且 tree SHA 与远端相同；但它不是通过 Git 原生 `fetch/clone` 建立的远端提交检出，原因见下文。

## 交付

## 推送与干净源码复核

- GitHub 分支 `v2-file-history01-readonly-audit` 起始 HEAD 为 `4cacaacf7680b74d1c9b75167cffc800c6789e32`。源码、测试与首份报告已推送，源码/证据提交 SHA：`faae3a0ef53106b21b0022c0e38705ecabd282d4`；该提交 tree 为 `59a805c16a5d24ef965fda01f592b73f3576f9bd`。
- 推送后通过 GitHub API 读回分支 HEAD 和完整 tree；tree 包含 1630 个条目且未截断，24 个本批路径的远端 blob SHA 均与提交内容一致。逐项及树摘要见 [`file_history01_remote_clean_summary.txt`](../app/evidence/file_history01_remote_clean_summary.txt)。
- 隔离的 detached clean worktree 位于该提交的本地镜像提交 `1061464d92eddae5ff2d5a5b24096257b049cb66`，其 tree SHA 与 GitHub 远端完全一致；测试前后工作树均干净。此目录执行了 adapter 导入、显式 FILE-LAB 初始化、V2 全量 191 项及 V1/V09 回归，详见 `file_history01_remote_clean_*.log`。其中 V2 191 项为 190 通过、1 跳过；V1 快捷命令/V03C/V04C 为 19/32/31 项全通过；V1 文件搜索 5 通过、1 项符号链接能力跳过；V09 为 50 通过、30 项平台跳过。
- Windows Git 凭据助手在执行环境无法启动，直接 `git fetch/clone` 不可用；因此本次没有把 detached worktree 冒称为 Git 原生远端 clone。远端 branch/tree/blob 均以 GitHub API 读回确认，干净目录测试的源码与远端 tree/blob 完全一致。
- 本报告随后单独追加上述真实远端 SHA 与复核结果；最终分支 HEAD 会由推送后的 GitHub ref 读回确认并在交付响应中报告。分支不合并、不发布，V2 技术路线不冻结。
