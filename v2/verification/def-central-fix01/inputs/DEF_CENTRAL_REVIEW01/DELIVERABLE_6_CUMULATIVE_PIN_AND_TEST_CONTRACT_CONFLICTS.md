# 交付物 6：累计 Pin 独立只读复算与 DEF-09～14 测试合同冲突分类

> **合规声明**：本轮严格只读计算，未修改任何正式测试、`test_scopes.json`、`approved_nodes.json`、`test_runner.py` 或安全插件，未同步 Pin，未执行正式 pytest、`EE01` 或 `static_only`。原始机读数据见 `evidence/09_step8_cumulative_pins_and_contracts.json`。

## 一、四项治理完整性锚点独立核验（全部 MATCH）

| 锚点 | 实测 SHA-256 | 期望值 | 结论 |
|---|---|---|---|
| `v2/tools/test_scopes.json` | `fb5a49b909c8ac23bf196bde632c493f133283cd0c03f108f320149923500073` | 未被修改 | MATCH |
| `v2/tools/approved_nodes.json` | `3e306f1ee43da05e596c4662dd1fef5c0404dcfd3cabd34602a95072ea9f8268` | `3e306f1ee43da05e596c4662dd1fef5c0404dcfd3cabd34602a95072ea9f8268` | MATCH |
| `v2/tools/test_runner.py`（canonical） | `17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534` | `17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534` | MATCH |
| `v2/app/evidence/knowledge_core02_test_safety.py` | `433d47efef0cc615bd3883081acd063d6228f250e98859165ee5888684d6043d` | `433d47efef0cc615bd3883081acd063d6228f250e98859165ee5888684d6043d` | MATCH |

## 二、累计 Pin 与锁定门禁独立复算结果（与声明 100% 精确吻合）

| 指标 | 总控/索引口径 | 独立只读复算（`4ee3dee9`） | 独立只读复算（`6cffd037`） | 核验结论 |
|---|---:|---:|---:|---|
| 批准执行范围（`execution=approved`） | 29 scopes / 380 nodes | 29 / 380 | **29 / 380** | **EXACT MATCH** |
| 失配批准范围与节点 | 25 scopes / 328 nodes | 25 / 328 | **25 / 328** | **EXACT MATCH** |
| 唯一失配源码文件数 | 53（旧时点 51） | 51 | **53**（+2） | **EXACT MATCH** |
| 失配源码 Pin 引用总条数 | 211（旧时点 207） | 207 | **211**（+4） | **EXACT MATCH** |
| 锁定只读静态范围（`static_only`） | 5 scopes / 1,002 nodes | 5 / 1,002 | **5 / 1,002** | **EXACT MATCH** |
| 外部 `@v09` 未验证 Pin 引用 | 11 | 11 | **11** | **EXACT MATCH** |
| `tests/test_v03b.py` 旧 `search_directory()` 调用 | 6 处（`V03B UNRESOLVED`） | 6 处（L154/166/170/184/190/206） | **6 处** | **EXACT MATCH** |

### DEF-09～14 逐轮 Pin 影响与精确增量溯源

| 责任 | 变更文件数 | 直接引用 Pin 数 | 覆盖 Approved Scopes | 覆盖节点数 | 本轮新打破 Pin 数（从匹配变为失配） |
|---|---:|---:|---:|---:|---|
| DEF-09 | 4 | 7 | 4 | 54 | 2（`final_batch01:v2/app/domain/favorites.py`, `product_realuse10:v2/app/domain/favorites.py`） |
| DEF-10 | 2 | 9 | 8 | 128 | 0（0（均已在施工前失配）） |
| DEF-11 | 1 | 23 | 23 | 316 | 0（0（均已在施工前失配）） |
| DEF-12 | 5 | 32 | 23 | 316 | 2（`product_realuse03:v2/app/domain/workspace_associations.py`, `product_realuse10:v2/app/domain/workspace_associations.py`） |
| DEF-13 | 3 | 7 | 4 | 54 | 0（0（均已在施工前失配）） |
| DEF-14 | 10 | 12 | 10 | 163 | 0（0（均已在施工前失配）） |

**增量精确结论**：自 `REVIEW03`（`4ee3dee9`）至最终候选（`6cffd037`），**累计新增失配严格为 +2 个唯一源码文件 / +4 条 Pin 引用**：
1. `v2/app/domain/favorites.py`（DEF-09 新增只读 `statusCode` 属性）：打破 `final_batch01`、`product_realuse10` 共 2 条 Pin。
2. `v2/app/domain/workspace_associations.py`（DEF-12 过滤 `route` 收藏候选）：打破 `product_realuse03`、`product_realuse10` 共 2 条 Pin。
3. DEF-10、DEF-11、DEF-13、DEF-14 触及的所有带 Pin 文件在开工前均已处于历史失配状态，新增失配为 0；DEF-14 新增的 7 个文件（`ZDDateTimeFilterField.qml`、`qmldir`、`migrate_profile_gui.py` 及 4 个 `packaging/windows/v2/*`）目前在 `test_scopes.json` 中均无 Pin。

## 三、DEF-09～14 测试合同冲突五类精确分类

| 分类桶 | 具体冲突项（文件与行号） | 归属 DEF | 详细说明与判定依据 |
|---|---|---|---|
| **1. 合法产品行为修正引发的旧测试合同过期** | ① `v2/app/tests/test_gui_closure01.py:320,325,328,329,334,340,352,363,368`（断言旧通用文案 `页面已接入 · 操作按服务状态核验` 与已移除的 `partial` 布尔字段）<br>② `v2/app/tests/test_gui_closure04.py:454,458`（断言 `automation` 的 `plan` 占位提示 `automationPlanUnavailable` 与禁用按钮 `automationPlanDisabled`）<br>③ `v2/app/tests/test_gui_closure04.py:1670,1747`（断言 `homePocketTools` 路由至旧 `all`，而非按 V0.15 冻结原型修正后的 `device`）<br>④ `tests/test_v03b.py:154,166,170,184,190,206`（6 处旧版 `search_directory()` 签名调用，历史 `V03B UNRESOLVED`） | DEF-09 / DEF-10 / DEF-13 / DEF-08 | 上述测试断言显式绑定已被总控施工令批准淘汰的旧占位文案、旧路由或旧签名；须在总控独立授权的测试合同迁移轮次中更新断言，严禁以削弱断言强度方式绕过。 |
| **2. 实质产品缺陷（不可通过修改测试掩盖）** | ① `DCR01-DEF09-01`：`AllFeaturesPage.qml:405` 读取不存在的 `preferences.shortcutStatusCode` 致 `#43` 永久 `unknown`<br>② `DCR01-DEF09-02`：正式冷启 `deviceHistoryDataFresh=false` 致 3 项设备历史入口误报 `unknown`<br>③ `DCR01-DEF14-01`：`data_migration.py` 迁移后仍保留 V1 `file_directory_grants (enabled=1)`<br>④ `DCR01-DEF10-01`：`WorkflowCenterPage.qml` `preview` 占位未接线仍输出矛盾文案 | DEF-09 / DEF-10 / DEF-14(FUNC-41) | 均属真实产品实现或安全合同缺陷，必须先修复产品源码，严禁通过改测试放行。 |
| **3. 历史累计 Pin 失配（`4ee3dee9` 之前即存在）** | 51 个唯一源码文件 / 207 条 Pin 引用（涵盖 `main.py` 23 范围、`App.qml`、`HomePage.qml`、`FilesPage.qml`、`AutomationPage.qml`、`WorkflowCenterPage.qml`、`CoordinationPage.qml`、`SettingsPage.qml`、`AllFeaturesPage.qml`、`FeatureCatalog.js`、`file_operations.py`、`personal_knowledge.py` 等），另含 `test_skill_core02.py:22` 字面量 `PERSONAL_SKILLS_QML_SHA256` 及 `test_gui_closure01.py` 字面量哈希。 | DEF-01～08 及前期布局重塑 | 在 DEF-09 开工前即已失配；其中 25 个 approved scopes（328 节点）均被覆盖。 |
| **4. 本系列新引入 Pin 失配（`4ee3dee9..6cffd037`）** | 2 个唯一源码文件 / 4 条 Pin 引用：`v2/app/domain/favorites.py`（`final_batch01`、`product_realuse10`）与 `v2/app/domain/workspace_associations.py`（`product_realuse03`、`product_realuse10`）。 | DEF-09 / DEF-12 | 落于既有 25 失配范围内，故失配范围数（25）与节点数（328）未再增加，但文件数由 51 增至 53、Pin 条数由 207 增至 211。 |
| **5. 证据不足 / 缺 Pin / 待核验的合同项** | ① 11 条外部 `@v09` Pin 来源未验证；<br>② DEF-14 新增 7 个文件（含 `ZDDateTimeFilterField.qml`、`migrate_profile_gui.py`、4 个打包/安装脚本）尚无任何正式测试与 Pin 覆盖；<br>③ `test_product_realuse06.py:478-479` 依赖稳定对象名 `fileSearchModifiedAfterInput`/`fileSearchModifiedBeforeInput`（现已迁入 `ZDDateTimeFilterField` 内部文本框），`test_product_realuse11.py:445` 依赖 `automationScheduleWeekdays`（现已由 `ZDTextField` 改为 `Flow` 容器），在真实正式测试中若测试代码对对象类型或 `.text` 属性有隐式假设，须于授权回归时实测确认。 | DEF-14 / 治理基础 | 必须经总控批准后在集中测试治理轮次逐一实跑验证，不可凭静态推断宣称通过。 |

## 四、集中测试与 Pin 治理建议方案（供总控审批）

1. **步骤 1（先修产品再治测试）**：先派发单轮精简修复单，关闭 `DCR01-DEF09-01`、`DCR01-DEF09-02`、`DCR01-DEF10-01`、`DCR01-DEF14-01`（及顺手收口 P3 `DCR01-DEF14-02`、`DCR01-DEF13-01`），避免重复同步 Pin。
2. **步骤 2（独立测试合同迁移单）**：在产品候选冻结后，由总控专项授权更新 `test_gui_closure01.py`、`test_gui_closure04.py`、`tests/test_v03b.py` 的过期断言，并核查 `test_product_realuse06.py`、`test_product_realuse11.py` 与新控件兼容性，同时为 `ZDDateTimeFilterField.qml`、`migrate_profile_gui.py`、迁移授权清零与 `shortcutStatusCode` 补建正式测试节点。
3. **步骤 3（单次原子 Pin 同步与全量回归）**：经总控审阅测试差异后，一次性同步 25 个失配范围（53+ 文件 / 211+ Pin）并核查 11 条 `@v09` 来源，再在批准门禁下执行全量 29 个 approved scopes（380+ 节点）回归；`5 static_only / 1,002 nodes` 与 `FILE-CORE03 LOCKED` 继续维持原锁定策略，直至总控另行解冻。
