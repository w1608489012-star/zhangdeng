# SKILL-CORE01-VALIDATION01 运行验收补证报告

## 结论

**BLOCKED：** 受检分支仍指向 `b85de69ded1ff9fee8b66f2ae705a236cc32090f`（Tree `29fa0a6e75ac2b225ac37229a61658f33c96dfd8`）。EE01 历史成功运行确实使用 Python 3.12.4、pytest 7.4.4、PySide6 6.8.3；但其运行摘要把解释器路径记为 `<ISOLATED_PYTHON>`，没有留下可定位的虚拟环境目录。当前可发现环境缺 PySide6，因此第一道门未通过，本批没有启动任何测试命令。

## 环境证据

- 历史 EE01 报告：`v2/construction/ENGINEERING_EFFICIENCY01_REPORT.md`，GitHub blob `8593fcecafee702f41224e6f421d498ae827746e`。
- 历史成功运行摘要：`v2/tools/evidence/ee01-20261121T004743464215Z-summary.json`，blob `3ff1d7587e6bdc54a47d2ea5994b171bb874fc4d`。记录 `efficiency_smoke` 为 15 passed、0 failed、0 skipped，退出码 0；运行环境为 Python 3.12.4、pytest 7.4.4、PySide6 6.8.3，Qt offscreen。
- 对应原始 pytest 日志：`v2/tools/evidence/ee01-20261121T004743464215Z-run.log`，blob `042f0d0be59666ca1053e32e8385f82c8b200266`，内容为 15 passed。该次只验证了当时的 `efficiency_smoke`，不能替代本次新增 `skill_core01` 测试。
- 当前发现的 `python` 为 `C:\Users\16084\anaconda3\python.exe`：`python --version` 为 3.12.4，`python -m pytest --version` 为 7.4.4；`python -m pip show PySide6` 返回“Package(s) not found”，退出码 1。
- 当前工作目录及上轮技能隔离工作目录的有限目录检查未发现 `.venv`、`.venv-win11-uat`、`venv` 或 `env`；`C:\Users\16084\anaconda3\envs` 无环境条目。`python` 命令只解析到 Anaconda 解释器和 WindowsApps 启动别名；未找到可复用的原 EE01 环境路径。
- 没有安装依赖、修改 Anaconda/base 环境、修改 EE01 版本门槛或使用伪造模块。

## 本批验收状态

| 项目 | 状态 | 说明 |
|---|---|---|
| 历史成功环境版本核对 | PASS | 以 EE01 原始 JSON 摘要和运行日志为证。 |
| 找回原解释器/虚拟环境 | BLOCKED | 历史记录没有保留真实解释器路径；当前已发现环境缺少 PySide6。 |
| `verify skill_core01` | NOT_RUN | 第一门阻断后按要求未运行。 |
| `run skill_core01` | NOT_RUN | 未收集、未执行任何节点。 |
| `run efficiency_smoke` | NOT_RUN | 未收集、未执行任何节点。 |
| RED / GREEN 与 QML offscreen | NOT_RUN | 不以缺依赖制造失败或跳过门槛。 |
| 原生 Git 检查 | BLOCKED（沿用） | 工作目录是无 `.git` 元数据的源码导出；本批未改判。 |
| Windows 可见 GUI | NOT_RUN（沿用） | 本批不启动可见窗口，未改判。 |

## 一次性隔离恢复方案

若总控批准继续恢复环境，可在专用临时工作目录下创建不继承系统包的 `.venv-skill-core01-validation01`，以现有 Python 3.12.4 为解释器，只在该虚拟环境安装固定版本 `pytest==7.4.4` 与 `PySide6==6.8.3`（及 PySide6 固定版本依赖），使用经批准的软件包源；不写入 Anaconda/base、系统 Python 或正式项目依赖。完成后先核验解释器和三个包版本，再仅通过 EE01 命名入口依次执行任务书列出的三条命令，原始日志与 JSON 摘要留在该隔离工作区。该方案需要可访问的可信 wheel 来源；本批未获准下载或安装依赖，故未实施。

## 变更范围与交付

本补证提交只新增本报告，不修改 SKILL-CORE01 源码、EE01 清单、依赖版本门槛或 V1。当前远端分支及最终提交/tree SHA 在完成报告提交后的交付消息中列出。V03B 仍为 `UNRESOLVED`，FILE-CORE03 仍为 `LOCKED`；未启动 SKILL-CORE02、未合并或发布。
