# PRODUCT-REALUSE14｜情境建议、主动协调与智能洞察

**交付状态：PARTIAL。** 隔离持久化会话中的程序功能与本批专项通过；真实 Windows 可见窗口未验收。本报告不表示 V2 整体完成。

## 施工身份与源码来源

- 仓库：`w1608489012-star/zhangdeng`
- 分支：`v2-product-realuse14`
- 指定父 Commit：`095d5fbca76140cbe13a615b94847471962943c2`
- 指定父 Tree：`29fb74d750baed9690cbf47e142a48f1efd7880e`
- 开工时 GitHub 分支 HEAD 与父 Commit/Tree 一致；更新前再次核对仍为该父提交。
- 当前工作目录是按 GitHub API Git Blob 建立的源码快照，没有 `.git` 元数据。快照清单中的父版文件均与指定父 Tree 的 blob 身份核对；V1 `src/` 与父版 blob 全部一致。
- 原生 Git status、`git diff --check` 和原生 Git push：**BLOCKED**。最终变更将用 GitHub Git 对象 API 以父 SHA 为期望值更新独立分支；这不冒称原生 Git 检出或 push。

## 实现内容

本批在既有持久化应用/工作空间会话中接入情境卡、协调与洞察，没有增加独立任务引擎或自动执行器。

- `ScenarioInsightLabAdapter` 仅允许在明确启用的持久化隔离会话内创建。它核对数据库与隔离根目录身份、数据目录边界及符号链接；复用现有 `WorkspaceCore` 的 LocalStore/TaskService，以及主会话传入的 V1 工作流和自动化服务。情境卡和业务事实继续留在主隔离 SQLite；协调偏好使用该会话根目录中的专属本地配置文件。没有合并私人资料库。
- 情境卡可创建、编辑、启停及在明确确认后删除，沿用 V1 校验、目标解析和版本机制。条件编辑限于页面列出的 V1 支持项，不是通用条件表达式编辑器；目标列表和卡片读取有界。
- 手动刷新调用 V1 情境建议评估与重新核验。页面分开表达推荐、条件不匹配、未知/过期证据、目标不可用和警告；设备采样时间、状态、供电和任务队列证据随建议回显。未知数据不会被解释为正常。
- 主动协调复用 V1 `ProactiveCoordinationService` 与 `ScenarioAdviceService`，提供暂停、免打扰、工作流/自动化来源订阅、忽略/稍后提醒/恢复和只读历史。来源处理状态持久化；情境建议的“已处理”不能替代原业务状态解决。页面刷新在源状态变更后回读，避免已忽略事项仍以活动项显示。
- 只读洞察复用 V1 `LocalInsightService`，包含今日摘要与设备状态解释、采样时效、事件和证据来源。首页只展示最多三条本地候选，并提供显式刷新；读取失败显示未知而不是“正常”。本批不引入轮询或后台常驻线程。
- 情境入口在导航前以现有 V1 路由/目标重新核验，再导航到已映射的页面或对象。导航不授予权限、不批准工作流、不运行自动化或执行建议。
- `FeatureCatalog.js` 更新为准确说明此功能只在持久化会话接入且仍为部分能力；普通模式不会初始化这些服务。QML 页面保留现有导航体系及未保存草稿离页/关闭保护。

相关源码路径：

- `v2/app/domain/scenario_insight_lab.py`
- `v2/app/scenario_insight_bridge.py`
- `v2/app/main.py`
- `v2/app/qml/App.qml`
- `v2/app/qml/pages/CoordinationPage.qml`
- `v2/app/qml/pages/HomePage.qml`
- `v2/app/qml/pages/FeatureCatalog.js`

## RED → GREEN 与回归证据

测试通过 EE01 命名入口，使用 Python 3.12.4、pytest 7.4.4、PySide6 6.8.3，offscreen Qt；没有执行任意 pytest 命令。新建的 `product_realuse14` 精确范围含 6 个节点，集合固定在 `v2/app/tests/test_product_realuse14.py`：

1. 持久化会话、数据库身份与实验模式门禁；
2. V1 服务驱动的情境卡 CRUD、版本与重启回读；
3. 缺失/过期证据状态、推荐与导航零写入；
4. 主动协调偏好及提醒处理状态持久化、来源状态不被误解决；
5. 洞察与独立 SQLite 事实一致、输出有界；
6. 仅持久化会话接线、QML 页面可加载及目录能力文案准确。

| 证据 | 状态 | 结果 |
|---|---|---|
| `ee01-20261125T110206132373Z` | RED | 5 passed / 1 failed。V1 提醒处置已写入，但本次快照未及时重读源状态；修正为处置后刷新并回读。 |
| `ee01-20261125T112245567638Z` | RED | 5 passed / 1 failed。QML 委托中的 `parent.modelData` 上下文不成立；改为显式委托对象身份，并通过 offscreen 页面加载复验。 |
| `ee01-20261125T112523825287Z` | RED | 5 passed / 1 failed。功能目录仍使用旧“未接入”状态；更新了与实际持久化会话一致的部分能力说明。 |
| `ee01-20261125T112920657157Z` | VERIFY | EE01 核对 6 个精确节点、源码哈希与守卫通过；未执行测试。 |
| `ee01-20261125T112623395642Z` | GREEN | 6 passed，0 failed、0 error、0 skipped，退出码 0；收集 1.016 秒，执行 2.922 秒。该执行包含真�