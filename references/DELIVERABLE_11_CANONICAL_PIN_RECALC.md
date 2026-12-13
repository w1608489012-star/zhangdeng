# 交付物 11：规范化 Pin 影响账本只读复算

本轮未修改任何正式测试、Pin、runner、安全插件或批准节点，严格以只读方式对候选 `bd95b204bd07f3ff225e1f6ab881805b7fc9f3f8` 复算权威规范化账本：

| 指标 | 上轮基线 (`cc6a42ac`) | 本轮实测 (`bd95b204`) | 净变化 | 核验结论 |
|---|---:|---:|---:|---|
| Approved Scopes | `29` | `29` | `0` | PASS |
| Approved Nodes | `380` | `380` | `0` | PASS |
| Mismatched Scopes | `25` | `25` | `0` | PASS |
| Mismatched Nodes | `328` | `328` | `0` | PASS |
| Unique Mismatched Files | `61` | `61` | `0` | PASS |
| Mismatched References | `231` | `231` | `0` | PASS |
| `static_only` Scopes | `5` | `5` | `0` | PASS |
| `static_only` Nodes | `1,002` | `1002` | `0` | PASS |

**说明**：本轮仅修改 6 个新增文件整理执行层后端模块（尚未纳入正式批准测试 Pin 集合，见 `OBS-ORG-TEST-COVERAGE01`），因此对既有正式测试 Pin 账本产生 **0 净增量**；原始核验记录见 `evidence/cr01_identity_and_pin.json`。
