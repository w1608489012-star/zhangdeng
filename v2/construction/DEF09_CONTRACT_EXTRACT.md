# DEF-09 合同核验摘录

核验分支：`v2-final-batch05-layout-redesign-implement01`

核验基线：`4ee3dee9a9524366d18ae215c35046e531b4134a`

## 本轮有效执行范围

本轮 DEF-09 执行令的具体目标是：对全部43个稳定 UI ID 建立真实服务状态映射，消除40项 `partial: true` 硬编码造成的状态失真；不扩大为全产品工程语言清理。保留原43个 ID、路由、分区、标签和导航行为；不得把页面可打开、对象存在或 Bridge 装配视为功能全部可用。未授权、锁定、失败、UNKNOWN、未接入、隔离/演示状态须按真实合同表达。DEF-08、FILE-CORE03、V03B 等既有安全锁不变。

原 DEF-09 执行限制继续有效：不改冻结 V1、正式测试、Pin、runner、安全插件或批准节点；不运行正式 pytest、EE01、static_only；不访问真实私人资料；不推送、合并、发布或启动 Batch 06。

## 原始责任来源

1. `D:\codex\handoff\final-batch05-full-product-integration-audit01\DELIVERABLE_I_DEFECTS_IMPACT_AND_REMEDIATION_ROADMAP.md`，第53行，DEF-09 原始 P1 项。SHA-256：`DCB7BDBBB267FEB8DADDB105A1D160532DA00A6B994E96E6A4F70FE7D187ABE1`。
2. `D:\codex\handoff\final-batch05-full-product-integration-audit01\DELIVERABLE_H_ENGINEERING_LANGUAGE_REMNANTS_LEDGER.md`，第13–14行，ENG-001/ENG-002 与全部工具目录状态的具体合同。SHA-256：`808DC4E4758727B432936DD4837D102BFD9690A5C6265F94AE91CA1E87DCE0C6`。

## 范围区分

原始路线图 DEF-09 还记录了24个 QML/JS 文件271处、51个 Python 模块1090处工程及开发残留；ENG-001/ENG-002 则要求先修真实接入误判，再按服务事实分层，且保留真实实验/演示模式标识。当前执行令明确把本次施工限定为43项功能目录状态问题。上述其他文案清理不在本轮批准范围内，不能因为本轮状态映射完成而标记为已清理或将整个 DEF-09、Batch 05 判为关闭。
