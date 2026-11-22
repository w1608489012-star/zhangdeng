# FUNCTION-CLOSURE01-FIX01 报告

## 施工身份与范围

- 仓库：`w1608489012-star/zhangdeng`
- 分支：`v2-function-closure01-fix01`
- 父 Commit：`b967545246bcc60d5a800c7c71b3daa7daad658a`
- 父 Tree：`a195d18fb6f941ab88cf31a9a2cfd64e373627ca`
- 本批仅处理 FC01-01；不改 V1、不启用规则或调度器、不改 GUI。
- 分支开工时与父提交相同（远端比较：`ahead_by=0`、`behind_by=0`）。

## 修复内容

`AutomationRuleLabAdapter.confirm_intent()` 中确认前的数据库复核失败发生在调用 V1 写入服务之前。原实现把它与写入后结果未知合并处理，随后按写入后规则核验；创建、修改和软删除因此都无法在恢复后确认“没有发生本次操作”，并持续占用隔离 SQLite。

现在未决记录明确区分 `pre_write_read` 和 `post_write_unknown`：

- 确认前读取失败后仍锁定操作；数据库恢复时只读重取完整基线事实。仅在规则、审计、运行计数及总开关事实与确认前完全一致时，才解除该未决状态。读取仍失败或事实不一致时继续阻断。
- 安全解除不调用 V1 写入、不清除用户草稿、不执行成功写入后的状态更新。旧确认已消费，之后必须重新预览。
- 写入后未知状态继续执行原有严格只读结果核验与写入锁。没有证据时不得重试或关闭资源。

故障注入测试覆盖创建、修改、软删除。测试确认恢复期间 SQLite `total_changes` 不变；创建无规则记录且审计数量与操作前基线一致；修改保留旧名称及 v1 版本并保留用户草稿；软删除对象仍为有效 v1 记录。每个可恢复操作完成后可安全关闭适配器。既有写入后未知状态测试另确认 `post_write_unknown` 阶段仍阻止新写入，只有独立只读核验成功后才能解除。

## RED → GREEN 与回归

隔离环境：Python 3.12.4、pytest 7.4.4、PySide6 6.8.3；Qt 测试平台为 offscreen。测试仅通过 EE01 命名入口执行。

| 阶段 | 范围 | 结果 |
|---|---|---|
| RED，`20261122T104016202444Z` | `function_closure01`，12 节点 | 11 PASS、1 FAIL；新测试复现预写失败无法只读恢复。夹具关闭时另出现 WinError 32，原因是未决状态阻止安全关闭。 |
| 中间校准，`20261122T104333283810Z` | `function_closure01`，12 节点 | 11 PASS、1 FAIL；失败是测试错误假设初始化审计表为零。隔离适配器初始化会写入关闭全局开关的审计事实，已改为比较操作前后审计计数。 |
| GREEN 核验，`20261122T104637636084Z` | `verify function_closure01` | VERIFIED，准确收集 12 个节点。 |
| GREEN，`20261122T104639047949Z` | `run function_closure01` | 12 PASS、0 FAIL、0 ERROR、0 SKIP，退出码 0；无新增 WinError 32 清理异常。 |

完整日志与摘要保存在 `v2/tools/evidence/`，包含各阶段的收集日志、执行日志（如适用）和 JSON 摘要。RED 与中间校准失败证据保留，未覆盖或删除。

本次改动仅更新 `function_closure01` 精确清单，保留原 11 个节点并追加 1 个故障注入节点；总范围为 12 个节点。五个 `static_only` 范围 `v2_full`、`knowledge`、`app_security`、`v1_safe`、`v09_safe` 未开放、未执行。批准节点清单、测试范围哈希及 runner 清单锚点相互校验通过。

## 检查与限制

- `compileall`：通过，针对适配器和定向测试文件。
- UTF-8 与改动文件尾随空白检查：通过。
- 原生 `git diff --check`、Git 原生工作树核验：BLOCKED；当前源码导出目录没有 `.git` 元数据。EE01 摘要也如实记录该限制。本批通过远端 API 的父提交保护方式提交，未将导出目录声称为 Git clone。
- Windows 可见 GUI：NOT_RUN；本批不涉及视觉修改。
- V1 `src/` 与原有测试：未修改。规则保持禁用，全局自动化开关保持关闭；没有创建运行记录、调度、通知或执行副作用。

## 回退与提交身份

可回退锚点为父 Commit `b967545246bcc60d5a800c7c71b3daa7daad658a` / Tree `a195d18fb6f941ab88cf31a9a2cfd64e373627ca`。修复分支为该父提交的独立后继，不合并、不发布。最终远端 Commit 与 Tree SHA 在交付记录中给出。
