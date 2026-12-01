# FINAL-BATCH05-POCKET-RESTORE01 实施报告

## 状态

- 正式首页局部实现：完成。
- 获准的 `gui_closure04` 程序回归：21/21 PASS。
- Windows 可见截图与原生鼠标复验：待 Grok Bot 完成；本报告不将 offscreen 结果称为实机验收。
- 未修改其他页面、V1、主题 Token 或业务权限。

## 基线与范围

- 分支：`v2-final-batch05`
- 施工前 HEAD：`1fb0d76ae1951453235ad68d65a81d3df6be0702`
- 施工前 Tree：`fc9660de8b2815a90e46da5c3e1821ad475bde79`
- 施工前 Parent：`2069ab2e95db47e6fa903af1bac0855d92de4619`
- 唯一产品页面改动：[HomePage.qml](../app/qml/pages/HomePage.qml)
- 对照材料：[POCKET_RESTORE01_PREVIEW.html](../design-research/pocket-restore01/POCKET_RESTORE01_PREVIEW.html)

本次遵循已批准的局部恢复方案：中心口袋成为四次元区域视觉主体，四向入口及原页面结构保持不变。

## 实施内容

在正式首页原中心方形底板位置，将非交互中心区域扩大为96×96逻辑像素，并移除底板。以原有灯火标为中心，增加本地 Canvas 原创图形：半圆口袋轮廓及折边、两件抽象工具、轨道线、红色口袋边饰和金色光点。绘制颜色读取现有主题 Token，并在主题或密度变化时重绘。

四个按钮的 `objectName`、路由、尺寸、网格位置及无障碍处理没有改变。插画标记为忽略辅助功能且没有点击处理；没有覆盖入口、增加卡片或改动其他页面。

## 定向验证

通过 EE01 已有 `gui_closure04` 范围，未新增批准节点、执行许可或测试范围：

- Verify：21个批准节点均可收集，`VERIFIED`。
- Run：21 PASS、0 FAIL、0 ERROR、0 SKIP。
- 运行环境：Python 3.12.4、pytest 7.4.4、PySide6 6.8.3、Qt offscreen；使用进程级短 TEMP/TMP。
- `approved_nodes.json` SHA-256 保持 `3e306f1ee43da05e596c4662dd1fef5c0404dcfd3cabd34602a95072ea9f8268`。

已有批准测试节点被加强，以程序方式在900×650、1366×768、1920×1080逻辑窗口中检查中心图形尺寸、卡片居中、四向按钮等尺寸与对轴、图形不裁切且不与按钮区域相交。检查中心图形点击不导航、不写入隔离 SQLite；工作台、资料与技能、自动化、全部工具四个路由绑定均核对未变，资料、自动化、工具三个实际鼠标事件在测试窗口中各触发一次且无写入。窗口尺寸循环属于 offscreen 逻辑布局验证，不代表物理显示器或真实 DPI 验收。

同一批准范围内的蓝天/星夜、标准/紧凑按钮状态用例均通过。插画显式订阅主题及密度变化并重绘。此次未读取或修改系统主题、DPI，也未启动外部目标。

工作空间路由保持原来的 `workspace` 绑定。该测试夹具没有正式应用装配时提供的 `workspaceUserApplication` Bridge；实际点击该路由会装载工作空间页并产生夹具缺少 Bridge 的引用错误。因此，本次 offscreen 点击验证不声称覆盖该页面的实际交互，报告将其留给 Grok Bot 的正式产品原生复验；路由源码本身保持不变。

本次最终验证编号为 `20261201T040003020476Z`（verify）和 `20261201T040004858158Z`（run）。测试报告和原始收集/运行日志位于 [证据目录](evidence/pocket-restore01/)，并附 SHA256SUMS。

## EE01 清单同步

仅同步受影响的源码 pin：`HomePage.qml` 在 `gui_closure04`、`product_realuse10`、`product_realuse14` 中的 SHA-256，以及 `test_gui_closure04.py` 在 `gui_closure04` 中的 SHA-256。更新了 `test_scopes.json` 的内容摘要及 `test_runner.py` 的对应目录摘要。节点身份、范围数、批准节点数、五项 `static_only` 状态和执行权限均未变。只 verify/run 了本次相关的 `gui_closure04`。

## 验收边界

**已验证：** 插画与入口的程序布局关系、三个逻辑窗口尺寸下的中心尺寸/居中/不相交、中心无导航与写入、原有四向路由声明，以及本范围现有双主题和双密度测试。

**待验证：** 真实 Windows 正式产品窗口中的两主题、两密度实渲染与观感；Grok Bot 需提供正式截图并复验原生交互。真实 DPI 不在本次 offscreen 结果内。

## Git 交付

本报告与实现提交于独立本地 Commit。最终 Commit、Tree、Parent 及本报告 SHA-256 在交付回执中列出。本地提交后不推送、不合并、不发布，也不启动 Batch06。
