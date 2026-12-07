# DEF-10 原始责任合同摘录

来源：原始整改路线图的对应归档副本：
D:\codex\handoff\final-batch05-full-product-integration-audit01\DELIVERABLE_I_DEFECTS_IMPACT_AND_REMEDIATION_ROADMAP.md

来源 SHA-256：DCB7BDBBB267FEB8DADDB105A1D160532DA00A6B994E96E6A4F70FE7D187ABE1

原文（DEF-10 表格行）：

> DEF-10 | P2（中等） | 自动化 plan 页与工作流 preview 页占位未接线 | AutomationPage.qml:898-912; WorkflowCenterPage.qml:1140-1154 | 两个独立稳定入口（#33、#35）在正式模式仍硬编码「未接入/未开放」，与实际功能已可用矛盾。 | 分别绑定真实待确认工作空间计划列表与待处理工作流审批面板（或直达对应数据视图）。

阶段说明另将 DEF-10 放在“P2 跨模块与页面完整度补齐”中。该项未授权修改 DEF-08 文件安全能力，也未授权启用手动工作流运行。
