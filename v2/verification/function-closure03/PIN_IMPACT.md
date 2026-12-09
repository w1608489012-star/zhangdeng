# FUNCTION-CLOSURE03 Pin 影响账本

**状态：只读复算；不修改 Pin、catalog、runner 或批准节点。**

## 精确文件及引用

| 文件 | 基线提交实际 SHA-256 | 当前产品提交 SHA-256 | 当前 `test_scopes.json` 旧 Pin | 消费范围 | 结论 |
|---|---|---|---|---|---|
| `v2/app/domain/file_search.py` | `5d2ddfed3854ee3fc5bd83823b2a24e870eb2a75a47fc901fb3b65bd08fbfed0` | `795370f0c48375d0fd67701e2630f51eae3066a35a7537304adfc877314f742d` | `db301d4646d841b5457543f0632b49fced9ed84973b7c91a440c56a66ec87ad2` | `product_realuse06`（9节点）、`product_realuse07`（17节点）、`product_realuse10`（13节点） | 3条引用在本轮前已不匹配；本轮继续影响该文件身份，待后续授权统一治理 |
| `v2/app/domain/user_application_workspace_lab.py` | `dfee970f243d072409f000f754bfbea3d43fa69b58e141249d27d6b9323fd46f` | `43cf5ef63a348355c9e67539680c2930deb1781770e65a4566baa2220b7866f7` | `723735baaed38dd2dfd965b7351edd0e0df7c52401bcca953279dc74a7c10534` | `product_realuse02`（8节点）、`product_realuse02_fix01`（6节点）、`product_realuse03`（11节点）、`product_realuse04`（9节点）、`product_realuse05`（7节点）、`product_realuse08`（10节点） | 6条引用在本轮前已不匹配；本轮继续影响该文件身份，待后续授权统一治理 |

本轮影响到 **2个唯一源码文件、9条现存 Pin 引用、9个批准范围**。表中节点数按范围分别列出；不同范围可能包含重叠节点，不合并声称为唯一节点数。按表面节点数相加为90个范围内节点，不是去重后的节点总数。

## 基线差异判定

用施工基线 `8d3789d0faab5e734ea731b46889c37ef12c0be9`（工作树检查对应其后仅文档/证据的 HEAD `c573179aff5186d4f590c60277c33f531ac3415a`）的实际 Git 文件内容复算 SHA-256，两个文件当时已经分别为 `5d2ddf…`、`dfee97…`，且均与 catalog 的旧 Pin 不同。因此，**本轮没有制造新的失配引用数量；9条是既有失配责任，本轮修改后需要纳入未来统一治理的当前候选身份**。不能把这描述成 Pin 已同步或测试已获准。

## 完整性锚点核验

- `v2/tools/test_scopes.json`：未修改；SHA-256 `fb5a49b909c8ac23bf196bde632c493f133283cd0c03f108f320149923500073`。
- `v2/tools/approved_nodes.json`：未修改；SHA-256 `3e306f1ee43da05e596c4662dd1fef5c0404dcfd3cabd34602a95072ea9f8268`。
- `v2/tools/test_runner.py`：未修改。按 `canonical_runner_hash()` 的规范化合同复算：`17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534`。
- `runner_sha256_canonical` 仍为 `17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534`。
- 安全插件、approved node 身份、29范围/380节点、5个 `static_only` 锁与冻结 V1 源码均未改。
- 正式 pytest、EE01、`static_only` 均未运行。

该账本只列出两个变更文件的直接 Pin 消费范围，不替代全量累计 Pin 清单，也不授权同步任何哈希。
