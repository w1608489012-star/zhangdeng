# 正式测试与 Pin 治理后续计划（提案）

## 只读核验基线

基于产品提交 `bd95b204bd07f3ff225e1f6ab881805b7fc9f3f8`，canonical runner SHA 依 `canonical_runner_hash()` 复算：

- 29 approved scopes / 380 nodes；
- 25个范围 / 328节点存在源码 Pin 差异；
- 61个唯一源码文件 / 231条实际失配引用；
- 5个 `static_only` / 1,002节点保持锁定；
- 11条 `@v09` 外部源码 Pin 来源未验证；
- canonical runner SHA-256 为 `17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534`。

具体差集保存在 `evidence/pin-ledger-readonly-final.json`。失配范围、失配引用、唯一文件分别计数，不能把重复引用误算成文件数。

## 建议的治理顺序

1. Google 独立审查当前76个便携节点、16个原生候选节点、14项安全合同、11项故障边界、8项恢复观察与安全边界。
2. 总控核准候选测试应进入产品仓的文件、scope、节点、依赖及测试工具命令白名单。候选搬迁后重新收集 exact node IDs；不得复用包内 node IDs。
3. 将55个产品合同/恢复节点作为 `file_organization_contract01` 候选审查；21个 scorer/traceability 工程自检节点应单独判断是否留在独立测试工程而不进入 EE01。
4. 原生16节点独立审查后再申请 `file_organization_native_windows01`。先在非提升、非 AppContainer、固定 NTFS 环境核验；跨卷必须有第二本地 NTFS 卷。
5. 只在明确 Pin 准入后更新 approved catalog、approved node inventory、必要的 runner allowlist/canonical catalog anchor 和安全插件精确源码身份；每一项均需单独验证差分，保持 static_only 不变。
6. 正式准入后依 EE01 先 verify 再 run；任何 FAIL/ERROR 原样留证并停止晋级。
7. 对受影响范围完成定向关联回归后，另行申请总控是否进入29范围380节点回归及最终 Windows 原生验收。

## 当前禁止事项

本提案不代表授权。当前不改 `test_scopes.json`、`approved_nodes.json`、`test_runner.py`、安全插件、正式测试、Pin 或产品源码；不运行正式 pytest、EE01 或 static_only，不开放正式文件执行入口。
