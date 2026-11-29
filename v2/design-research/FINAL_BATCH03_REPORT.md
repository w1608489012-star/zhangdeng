# FINAL-BATCH03｜V0.14 设计收口与原生技术验证报告

## 结论

**状态：PARTIAL（设计冻结候选）。** 离线原型和 Windows offscreen 原生 QML Spike 达到本批程序性验收目标；真实可见 Windows GUI、实机 DPI、用户最终体验裁决和正式设计冻结尚未执行。不得把程序证据称为真实 GUI 验收。

## 工程身份

- 仓库：`w1608489012-star/zhangdeng`
- 分支：`v2-final-batch03`
- 父提交：本机完整历史 `bc4428b410a4f6a18bb34f5a543b5b71e0fa6c57`
- 父 Tree：`d857a6ed504693d01edd32e6bab971ff9e81e422`
- 远端归档参照：`8f08b1071736f84e8e106b5af55e44ddc29015cf`，Tree 与本机父 Tree 一致；两者历史链不同。本批保留本机完整父历史。
- 设计父版：`v2-ui-design-archive`，V0.13 原型 Blob `b0399623419a71e4ab3047deb07c4a4b8382c549`；同时阅读 README、CURRENT_DECISION、V13 addendum 和 ZD-UI-AUDIT02。
- 最终 Commit/Tree：由提交后 `git rev-parse HEAD` 与 `git rev-parse HEAD^{tree}` 确认；见交付回执。报告无法在同一提交中自引用自身 Commit SHA。

## 完成交付

| 交付 | 位置 | 状态 |
|---|---|---|
| V0.14 完整交互原型 | `v2/design-research/prototypes/zhangdeng-v2-four-dimensional-v14.html` | 以 V0.13 方向为父版、从 FeatureCatalog 生成43项入口；交互为离线合成，不连接真实服务。 |
| 可重复构建工具 | `v2/design-research/tools/build_v014.py` | 读取9组/43 IDs，校验唯一性并可重复更新目录文案。 |
| 原型验证工具 | `v2/design-research/tools/verify_v014.py` | Edge headless 检查、41项回归、8张原型状态截图与散列。 |
| 原生 Qt Quick Spike | `v2/design-research/native-spike/Main.qml`、`run_spike.py` | Qt Quick Controls Basic、Palette、Microsoft YaHei、焦点/输入/弹窗、ListView。 |
| 43项入口/服务映射 | `v2/design-research/V014_BUSINESS_ENTRY_MAP.md` | 稳定 UI ID → 页面/标签/弹窗 → V2 Bridge/V1 服务与限制。 |
| 正式 GUI 合同候选 | `v2/design-research/GUI_DESIGN_CONTRACT_V0.14.md` | Tokens、组件、状态、键盘、响应布局和43项映射。 |
| 整改账本 | `v2/design-research/V014_REMEDIATION_LEDGER.md` | P1×4、P2×6逐项记录结果和限制。 |
| 使用说明 | `v2/design-research/README_V0.14.md` | 原型打开方式、可控主题/密度参数和可复跑验证入口。 |
| 测试与截图证据 | `v2/design-research/evidence/` | 41/41原型回归 JSON、8张浏览器原型图、11张 Qt offscreen 图及摘要 JSON。 |

## 整改结果

- P1：标题焦点可见而不画全宽框；私人资料授权与缓存清理分别展示并回读；收藏跨页来源上下文按身份管理；自动化字段错误、脏草稿离页守卫和弹窗误触保护均有离线反例。
- P2：原型浅色次级说明达标；按钮边界统一、步骤区域有界滚动；版本单一来源；Shift+数字使用物理键码；生成器/页面避免重复渲染；捕获等待稳定帧。
- 视觉方向沿用 V0.13 决策。没有以本批声明设计冻结。

## 程序证据

- 环境：Windows 11 执行宿主；Python 3.12.4、pytest 7.4.4、PySide6 6.8.3；使用已存在的 Windows `msyh.ttc` 作为进程内字体，仅读取、不安装、不修改系统。
- 离线 Prototype：Edge headless 本地文件校验 **41/41 PASS**；22项兼容检查 + 19项定向/质量反例。历史归档记录22/22，但归档没有原始22条用例源码；本批重建具名用例，不冒称复跑原脚本。
- Native Spike：**11/11 PASS**：900×650及1366×768各自覆盖蓝天/星夜与标准/紧凑8组合；另有 100/125/150% Qt `QT_SCALE_FACTOR` 模拟3组合。实际 ComboBox 键盘切换两种主题与密度、主题 Palette 即时变化、文本输入、Return/数字键盘 Enter/Space各仅触发一次预览、Esc取消、Microsoft YaHei加载、10,000行虚拟列表及 offscreen PNG 保存均有脚本断言。峰值委托数约23–27；首次绘制约1.408–1.447秒；各配置 Peak Working Set 约82.5–96.7 MiB；最终11次运行均无 QML 警告。数据含 QML、PySide、软件渲染及字体加载，仅是样板启动观测，不代表完整掌灯或生产基准。
- 原型8张 Edge headless PNG 和 QML 11张 offscreen PNG，尺寸/主题/密度/缩放标记齐全，摘要记录各图 SHA-256。它们不是 Windows 可见桌面截图。
- 真实可见 Qt 窗口、系统 DPI、用户键鼠、弹窗屏幕定位和产品程序启动：**NOT_RUN**（本批未获得 Computer Use 授权，也未用其他工具伪装）。

## 正式源码与 EE01

- 本批修改仅限 `v2/design-research/`，没有改产品源码、V1、测试清单或 EE01。
- 因正式源码哈希和批准节点未变化，没有重跑29个 approved 范围 verify/run；不是将其判为通过或重新核验。五个 static_only 仍锁定。
- 设计服务映射来自本地父 Tree 中当前 `main.py` 装配、Bridge、页面和 Batch02最终报告；详细逐项映射见单独文档。

## MMLR / 后续门槛

- Model：PASS（服务/Bridge/授权事实映射，不把原型状态当业务事实）。
- Material：PASS（沿用已认可微光/四次元主题和 Qt Quick Controls Basic；本批未授权正式页视觉大改）。
- Lighting：PARTIAL（关键状态和限制在原型中呈现；真实用户对焦点/弹窗/权限文案的可读性仍待可见验收）。
- Rendering：PARTIAL（Edge/Qt offscreen 8+11截图与程序验证 PASS；真实 Windows 窗口、真实系统 DPI 100/125/150 NOT_RUN）。

下一步正式 GUI 实施合同见 `GUI_DESIGN_CONTRACT_V0.14.md`。视觉偏好最终仍由总控和用户审核。Batch 03完成后停止；不推送、不合并、不发布，不启动 Batch 04。V1/main冻结；FILE-CORE03 LOCKED；V03B UNRESOLVED；REM-005 MITIGATED；五个 static_only 保持锁定。
