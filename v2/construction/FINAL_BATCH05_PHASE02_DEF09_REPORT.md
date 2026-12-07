# FINAL-BATCH05-PHASE02-DEF09 实施报告

状态：本令授权范围已形成可复核候选，等待总控裁决。**不代表 DEF-09 全责任、DEF-08、集成门禁或 Batch 05 关闭。**

## 身份与基线

| 项 | 身份 |
| --- | --- |
| 分支 | `v2-final-batch05-layout-redesign-implement01` |
| 施工前 HEAD | `4ee3dee9a9524366d18ae215c35046e531b4134a` |
| 施工前 Tree | `91541f2cbbfe578f27fc8e2b7367ff100db2a1c3` |
| 施工前 Parent | `7942a12cdb52eaadddc50503bc90ee39160c16a5` |
| 施工前 App Tree | `b41d203fe8b45640d814d640c810899d5116e994` |
| 产品提交 | `0ab61576abcff6be464f42321e61ec3a573eeb2f` |
| 产品 Tree | `4b01ba05e12b19c21c3388cdb471a18b97436874` |
| 产品 Parent | `4ee3dee9a9524366d18ae215c35046e531b4134a` |
| 产品 App Tree | `f75d383265950883c44aadef20dd68c6aa288521` |

开工前原工作树已有4个目标 V2 文件处于未提交状态，包含既有 `FeatureCatalog.js` 改动。没有重置或清理工作树；既有改动均保留并纳入本地产品提交。产品提交只修改以下四个 V2 文件。

## 完成内容

1. 将目录中43项原稳定入口由单一 `partial` 标记改为明确的基线分类：15 `full`、21 `conditional`、2 `authorization`、1 `review_pending`、2 `unverified`、2 `not_wired`。旧目录40项 `partial: true`、3项 `partial: false` 全部核对；候选不再含 `partial` 字段。
2. 建立按具体能力读取 Bridge/会话事实的状态映射。状态覆盖当前可用、部分可用、需授权、保持锁定、待原生核验、尚未接入、服务失败、状态待核验、未连接和演示模式。属性缺失或读取异常按 UNKNOWN 处理；只有服务事实明确报告未启用时才显示未连接。未知 sessionMode 不推定为可用。失败、空结果、权限和锁定不互相混淆。
3. 修正9项能力依赖映射：设备历史（3项入口）、会话（首页和导航）、私人资料索引、快捷键服务、应用登记、任务历史分别映射到各自实际能力，不再借用相邻服务状态。
4. `FavoritesBridge` 新增只读结构化 `statusCode` 属性；QML 根据状态码区分正常、部分可用、失败和 UNKNOWN，不解析显示文案。
5. 快捷命令目录保持43项唯一 `ui.feature.<id>` 命令；40项继续使用原详情说明，3项继续只做导航。解析器校验新状态枚举与命令用途，不改变导航执行范围。
6. 重命名预览继续保持安全复核锁；自动化触发计划与工作流审批预览保留实际“未接入/不可用”表达，不因路由存在或相关 Bridge 装配而标为可用。

逐项服务依赖、状态规则、原始分类及路由见 [status_mapping_43.csv](def09_evidence/status_mapping_43.csv)。身份和稳定字段由构建器与生产解析器交叉检查。

## 验证

| 验证 | 结果 | 证据边界 |
| --- | --- | --- |
| 稳定目录解析 | 43条、43个唯一稳定 ID | 生产目录解析器；不执行业务操作 |
| 快捷命令生成 | 43条、43个唯一命令 ID；40 detail / 3 navigation | 生产命令 Provider；仅校验目录合同 |
| 隔离 QML 状态探针 | 3个合成剖面，129个入口状态，38个显式状态断言全部通过，0 QML 运行时警告 | Qt offscreen + 合成 QObject；不是正式应用服务装配或 Windows 实机验收 |
| 负向状态 | 服务失败、授权拒绝、错误/未知生命周期、未决状态、属性缺失、未知 sessionMode 均按事实显示 | 仅合成 Bridge |
| `git diff --check` | PASS | 无空白错误 |
| Python bytecode compile | PASS | 不等同 pytest |
| `qmllint` | 退出码0；23条警告 | 警告原文保留于静态验证日志；不称零警告 |

三个合成剖面的43项状态分布如下。该分布是状态矩阵观察值，不是正式产品可用率：

| 状态 | 正常名义剖面 | 服务失败剖面 | 混合断连/演示剖面 |
| --- | ---: | ---: | ---: |
| 当前可用 | 8 | 12 | 7 |
| 部分可用 | 13 | 13 | 17 |
| 需先授权 | 2 | 1 | 0 |
| 安全复核中·保持锁定 | 1 | 1 | 1 |
| 尚未接入 | 2 | 2 | 2 |
| 待原生核验 | 2 | 0 | 2 |
| 服务失败 | 3 | 4 | 0 |
| 状态待核验 | 12 | 10 | 1 |
| 当前会话未连接 | 0 | 0 | 10 |
| 演示模式 | 0 | 0 | 3 |

未运行正式 pytest、EE01 或任何 static_only；没有正式模式数据库、真实用户资料、实际 Windows 原生产品窗口或真实业务数据测试。正式状态仍待独立审查与后续授权回归。

## 测试、Pin 与安全边界

- Pin 影响账本记录7条关联、4个文件；基线已有5条失配，候选共7条。本轮新增 `favorites.py` 的2条 Pin 失配，未同步 Pin。
- 未更改正式测试、批准节点、test runner、安全插件、main.py、test scopes、approved nodes、Python 后端核心、V1 或安全配置。
- `runner_sha256_canonical` 保持 `17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534`；`approved_nodes.json` SHA-256 保持 `3e306f1ee43da05e596c4662dd1fef5c0404dcfd3cabd34602a95072ea9f8268`。
- `test_gui_closure01.py` 的旧目录状态文字断言与新状态合同存在待审查冲突；详情见 [DEF09_TEST_CONTRACT_DEPENDENCIES.md](DEF09_TEST_CONTRACT_DEPENDENCIES.md)。未通过修改测试或 Pins 掩盖该差异。
- DEF-08 仍 PARTIAL，路径安全责任仍 OPEN；FILE-CORE03 保持 LOCKED。其余历史挂账、锁定及未验证事项均不变。

## 范围外责任

原始路线图还记录24个 QML/JS 文件和51个 Python 模块的工程语言与开发残留清理。本轮只做43项目录状态事实映射；其余文案、开发残留及原生验收责任保留，不作已关闭结论。合同出处与 SHA-256 见 [DEF09_CONTRACT_EXTRACT.md](DEF09_CONTRACT_EXTRACT.md)。

## 文件与证据

产品文件：`v2/app/qml/pages/FeatureCatalog.js`、`AllFeaturesPage.qml`、`v2/app/domain/ui_feature_commands.py`、`favorites.py`。

证据目录：`v2/construction/def09_evidence/`。包括43项映射、三剖面状态矩阵、运行日志、静态检查、Pin 影响账本及可复现探针脚本。`SHA256SUMS` 随交付包核验。

交付包中另附精确源码差异、独立可恢复 Git Bundle、完整 SHA256SUMS 与原始合同摘录。
