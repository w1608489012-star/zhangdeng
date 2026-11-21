# SKILL-CORE01-VALIDATION01-ENV01 环境恢复与运行补证报告

## 结论

**PARTIAL：环境恢复成功；技能专项运行失败；安全冒烟通过。** 本批使用专用、无系统包继承的 Python 3.12.4 虚拟环境，经 EE01 命名入口执行了批准的三条命令。`skill_core01` 收集到 20 个精确节点，实际结果为 15 passed、4 failed、1 skipped，并有 2 个 teardown errors，进程退出码 1。`efficiency_smoke` 为 15 passed、0 failed、0 skipped、0 errors，退出码 0。没有进行源码修复。

施工分支 `v2-skill-core01` 开工身份为 `205b6984ca3e426e1eadc2b9278f8a787c5051b5`。执行前 GitHub 比较确认分支与该提交完全一致。上一轮功能源码 SHA `b85de69ded1ff9fee8b66f2ae705a236cc32090f` 中 21 项锁定源码哈希在测试后仍全部匹配；本次只交付运行报告和脱敏证据。提交后的完整 SHA/Tree 在本报告对应的交付消息中给出。

## 环境恢复与身份

- 使用现有 Python 3.12.4 创建专用虚拟环境；`pyvenv.cfg` 为 `include-system-site-packages=false`。运行时探针确认 `site.ENABLE_USER_SITE=false`，base/user site-packages 均不在 `sys.path`。
- 公共环境标识为 `env://SKILL_CORE01_VALIDATION01`；Python 路径标识为 `env://SKILL_CORE01_VALIDATION01/venv/Scripts/python.exe`。真实本机可执行文件位置、`sys.prefix`、`sys.base_prefix`、包实际位置及交叉定位记录保存在受控本地文件 `environment-identity.local.json`，没有把用户目录绝对路径写入仓库。
- Python 3.12.4、pip 24.0、pytest 7.4.4、PySide6/PySide6_Addons/PySide6_Essentials/shiboken6 6.8.3、iniconfig 2.1.0、packaging 25.0、pluggy 1.6.0、colorama 0.4.6。Qt 6.8.3；PySide6.QtQml、QtQuick、QtTest 导入成功；`pip check` 无损坏依赖。
- 仅从官方 PyPI 元数据 `pypi.org/pypi/<package>/<version>/json` 取得 wheel 文件和 `files.pythonhosted.org` 来源信息。pytest、PySide6、其 Addons/Essentials、shiboken6 及四项解析依赖共 9 个 wheel 均在安装前核对 wheel 文件名、Windows/Python 平台标签、大小和 SHA-256；随后仅用 venv 内 pip 通过本地 wheelhouse 离线安装，带 `--no-index`、`--only-binary=:all:`，没有源码构建或回退。
- 精确 wheel 清单及 PyPI SHA-256 对照见 `v2/app/evidence/SKILL_CORE01_VALIDATION01_WHEELS.json`。环境版本和隔离探针见同目录 `SKILL_CORE01_VALIDATION01_ENVIRONMENT.json` 与 `.log`。没有改 Anaconda/base、系统 Python、用户 site-packages 或项目依赖。

## EE01 命令与结果

每条命令前均将进程 PATH 的首项指向本次 venv，并核对 `Get-Command python` 解析到该 venv；还移除了可能污染子进程的 Python、pytest 与 Qt 环境变量。命令均由 EE01 runner 建立精确收集清单、加载现有安全插件并在 Qt offscreen 下执行，没有任意 pytest 参数透传。

| 命令 | 状态与节点 | 耗时 / 退出码 | 脱敏原始证据 |
|---|---|---|---|
| `python v2/tools/test_runner.py verify skill_core01` | VERIFIED；收集 20 项；执行状态 `NOT_RUN`；无失败/跳过 | 收集 1.703 秒；0 | `v2/tools/evidence/ee01-20261121T050702573948Z-collect.log`、`...-summary.json` |
| `python v2/tools/test_runner.py run skill_core01` | FAIL；20 项中 15 PASS、4 FAIL、1 SKIP，并有 2 个 teardown ERROR | pytest 执行 10.797 秒；1 | `v2/tools/evidence/ee01-20261121T050718108101Z-collect.log`、`...-run.log`、`...-summary.json` |
| `python v2/tools/test_runner.py run efficiency_smoke` | PASS；15 PASS、0 FAIL、0 SKIP、0 ERROR | 收集 1.031 秒，执行 0.984 秒；0 | `v2/tools/evidence/ee01-20261121T050752036247Z-collect.log`、`...-run.log`、`...-summary.json` |

## 失败、跳过与实际数据库证据

`skill_core01` 的失败节点及解释：

1. `test_skill_lab_requires_explicit_isolation_and_is_mutually_exclusive`：测试调用遗漏必需关键字参数 `plan_lab`，产生 TypeError；属于测试调用契约失败，本批未改测试。
2. `test_materialization_readback_failure_is_unknown_and_only_manual_readonly_review_resolves`：注入回读异常后，测试先验证 SQLite 工作空间行数恰增 1，且适配器进入 UNKNOWN；随后重放确认时，适配器以 `SkillLabError("unresolved")` 阻止写入，测试却期待返回 `False`。因此后续重放后的计数断言没有执行，不能把它报告为通过，也不在本批改变契约。
3. `test_oversized_template_file_is_rejected_without_rewrite`：超限配置被安全路径检查以 `SkillLabError("path_untrusted")` 拒绝；测试期待布尔 `False`，形成接口预期与实现结果差异。未调整异常或测试。
4. `SkillQmlInteractionTests::test_qml_create_select_edit_preview_cancel_confirm_and_workspace_readback`：QML 组件解析失败，定位到 `v2/app/qml/pages/PersonalSkillsPage.qml:211`，报 `Expected token ':'`。这是实际可复现的界面源码缺陷，完整交互及确认后回读未完成，留待总控裁决。

另有两个 teardown ERROR：两个包含 UNKNOWN 未决操作的测试 fixture 在关闭时收到隔离资源所有者拒绝关闭；日志还记录临时目录清理的 Windows 文件占用错误。没有强行清理未决资源，也没有重试任何配置生成。1 个符号链接用例因当前 Windows 帐户不能创建测试 symlink 而 SKIP；没有提权。

临时测试 SQLite 使用独立 `WorkspaceCoreBridge` fixture。`SKILL_CORE01_VALIDATION01_DATABASE_FACTS.log` 仅记录原始断言实际支持的事实：回读故障后第一次确认准确增加一个 workspace 行；重放被 unresolved 安全门拒绝，但其后数量断言未到达；临时数据库未作为快照归档，因此不声称做了独立事后数据库检查。其余通过节点中的 SQLite 断言限于对应已通过用例，QML 端到端不可计为通过。

## 源码、范围与安全边界

- EE01 `verify` 的 20 节点清单及来源摘要通过；实际运行仅 `skill_core01`、`efficiency_smoke` 两个获准范围。没有执行 V2 全量、V1 相关集合、V1 禁止 Tk 节点或 V09。
- 受检的 21 项 SKILL-CORE01 源码锁定哈希测试后全部一致；未修改业务源码、测试源码、EE01 清单/规则、V1 `main`、`src/` 或原有 V1 测试。
- 使用临时隔离 SQLite 与合成夹具。未访问正式用户资料；未启动应用、工作流、真实目录或文件操作；没有可见窗口。offscreen QML 集成因语法错误而失败，不能宣称 QML 验收通过。
- 公共 wheel/环境记录和 EE01 日志未包含本机绝对路径；完整本机环境定位保存在受控本地证据中。
- 原生 Git checkout/status 继续 **BLOCKED**：当前源码目录是没有 `.git` 元数据的导出目录。此次通过 GitHub 提交 API 更新指定分支并回读验证提交，不能冒称完成了原生 Git clone/fetch。
- Windows 可见 GUI 为 **NOT_RUN**（本任务禁止启动）。V03B 仍为 **UNRESOLVED**；FILE-CORE03 仍为 **LOCKED**。未启动 SKILL-CORE02、未合并、未发布。

## 交付文件

- 本报告：`v2/construction/SKILL_CORE01_VALIDATION01_ENV01_REPORT.md`
- 环境 JSON、环境日志及 wheel 锁定证据：`v2/app/evidence/SKILL_CORE01_VALIDATION01_*`
- SQLite 事实边界：`v2/app/evidence/SKILL_CORE01_VALIDATION01_DATABASE_FACTS.log`
- 三条 EE01 命令的 8 份脱敏 collect/run/summary 原始证据：`v2/tools/evidence/ee01-20261121T050702573948Z-*`、`ee01-20261121T050718108101Z-*`、`ee01-20261121T050752036247Z-*`

完成后停止本批工作。测试失败提交总控裁决，不在本批修复功能或调整测试契约。
