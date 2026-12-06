# FIX04 测试与完整性锚点影响账本

- 批准合同继承基线：29 approved 范围、380 节点；5 个 `static_only` 范围继续锁定。
- 当前源码哈希与冻结 Pin 对照：25 个范围、328 节点仍处于已有 Pin 不匹配状态，累计 145 条错配 Pin / 44 个源文件；与 FIX04 开工前复算数一致。未进行任何 Pin 同步。
- 本轮直接源码身份影响：`workspace_core_bridge.py` 被 19 个 approved 范围引用；`scenario_insight_lab.py` 被 1 个 approved 范围引用，共 20 范围、247 节点需在后续获准验收中重核。覆盖范围：`skill_core01`, `skill_core02`, `skill_visible_fix01`, `gui_closure04`, `function_closure01`, `function_closure02`, `function_closure04`, `function_closure05`, `product_realuse01`, `product_realuse02`, `product_realuse02_fix01`, `product_realuse03`, `product_realuse04`, `product_realuse05`, `product_realuse06`, `product_realuse07`, `product_realuse08`, `product_realuse10`, `product_realuse14`, `final_batch01`。
- 其他累计责任按开工账本保留：10 项固定哈希迁移、5 项设计合同迁移、12 个缺 Pin 文件、11 个外部 `@v09` Pin 来源未验证。
- 本轮未修改正式测试、`test_scopes.json`、`approved_nodes.json`、runner、安全插件；未运行 EE01 或任何 `static_only` 范围。仅运行外置合成探针与 `py_compile`、`git diff --check`。
- `approved_nodes.json` SHA-256 仍为 `3e306f1ee43da05e596c4662dd1fef5c0404dcfd3cabd34602a95072ea9f8268`；runner canonical SHA 仍为 `17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534`。
- 新源码 SHA-256：`scenario_insight_lab.py` `ae66d9289e1fa0a926c24dbbc78275701bda22aa1635c973ac8c92d22dee04d2`；`workspace_core_bridge.py` `e59dec6ac0ed58c4047775e866e0f5bc86605c33d461b6cd5968c214eeb4fdad`。
