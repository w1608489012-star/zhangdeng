# DEF-09 测试合同依赖账本

状态：只读盘点；未修改正式测试、Pin、批准节点或 runner；未执行正式测试。

## 已定位的旧状态文案断言

`v2/app/tests/test_gui_closure01.py` 的 `test_isolated_capability_status_tracks_the_active_session` 及 `test_unconnected_entries_show_status_without_claiming_a_route` 仍断言旧目录标签：

| 行 | 旧期待 | 候选状态合同差异 |
| --- | --- | --- |
| 320 | `当前会话未连接` | 需按当时具体 Bridge 的 enabled、授权及生命周期事实判定 |
| 325、334 | `页面已接入 · 操作按服务状态核验` | 该旧通用标签已被真实状态取代；文件搜索应按授权、运行失败、UNKNOWN 或当前可用表达 |
| 328 | `当前会话未连接`（重命名预览） | DEF-08 仍保持安全锁定，目录状态为 `安全复核中 · 保持锁定` |
| 329 | `当前会话未连接`（任务历史） | 启用后的精确业务状态文本映射为当前读取、空结果、搜索中或 UNKNOWN |
| 340 | `当前会话未连接`（工作流） | 应按工作流 Bridge enabled、未决状态和隔离条件判定 |

这组断言与新合同有潜在测试合同迁移冲突；本轮未运行它们，因此不把潜在冲突写成实际 FAIL，也不宣称正式回归 PASS。必须由后续独立测试审查决定如何更新断言，不得通过降低断言强度或改写产品状态规避。

## 保留的结构合同

`v2/app/tests/test_gui_closure04.py:307` 依赖稳定能力标识 `capability: "file-rename-preview"`。候选保留该能力标识及安全锁定，不将此测试字符串删改为适配实现。

## Pin 影响

完整逐条对照见 `v2/construction/def09_evidence/pin_impact.csv`：7条 Pin 引用、4个文件。候选前基线已有5条失配；候选共7条失配。本轮仅新增 `v2/app/domain/favorites.py` 的2条失配（`product_realuse10`、`final_batch01`）。其余5条不是本轮引入。未同步任何 Pin；完整范围回归须等待后续总控授权。

`test_scopes.json`、`approved_nodes.json`、`test_runner.py`、安全插件、`main.py`、测试源码及冻结 V1 均未修改。
