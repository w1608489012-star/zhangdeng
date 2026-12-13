# 正式测试与Pin治理后续计划（仅建议）

## 当前锁定事实

只读复算得到：29 approved scopes / 380 nodes；5 static_only / 1,002 nodes仍锁定；25个已批准范围中有Pin差异，231条差异引用，61个唯一源码文件。`runner_sha256_canonical`仍为`17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534`。另有11个外部`@v09`源码pin来源未验证。详见`evidence/pin-ledger-readonly.json`。

本轮不修改`test_scopes.json`、`approved_nodes.json`、`test_runner.py`、安全插件、正式测试或任何pin锚点；不执行EE01或static_only。

## 申请顺序

1. Google独立审查候选测试的断言真实性、模块追溯、并发语义、恢复边界及隔离夹具；将所有反馈作为新候选，不覆盖本轮日志。
2. 由总控批准最终测试文件路径/范围名/node IDs。把候选移入正式测试目录后重新收集，逐节点审查身份，不沿用外部包的node IDs。
3. 对建议的`file_organization_contract01`（31节点）与`file_organization_test_harness01`（18节点）分别评估是否应纳入正式EE01；不应把测试工具自身的评分器覆盖混为产品行为节点。必要时仅保留第一个产品契约范围，把评分器/矩阵校验留作测试工程自检。
4. 原生Windows用例必须先冻结独立脚本及精确环境要求；SEC-04/06/07/08等未取得可验证原生证据时保持未批准/ENV-BLOCKED，不能被便携测试节点抵消。
5. 获准后，修改范围须包含严格需要的正式scope catalog、approved node inventory与runner命名白名单/锚点治理；每项差异先复算源hash，并依canonical runner合同更新catalog锚点，保证canonical hash语义和static-only锁不变。
6. 总控精确Pin准入后，按EE01正式verify再run；任何FAIL/ERROR保留原始日志并停止晋级。不得机械替换哈希、删除断言或放宽安全条件。
7. 完成新增合同后再按受影响依赖执行关联回归；29范围380节点完整回归与Windows原生验收由后续单独裁决授权。

## 预计源码依赖

新产品范围至少显式钉定六个执行层模块：`file_organization_bridge.py`、`file_organization_executor.py`、`file_organization_permissions.py`、`file_organization_plan.py`、`file_organization_store.py`、`file_organization_windows.py`。候选基础设施还包括`conftest.py`、候选测试文件及必要的测试合同/工具文件。每个文件的最终路径和SHA须在批准的正式候选上重新计算。

当前范围的六模块正式Pin消费均为0；这不表示文件行覆盖率为0%，也不应通过Pin机械同步解决。新范围只能在独立审查后添加，不覆盖历史失配账本。