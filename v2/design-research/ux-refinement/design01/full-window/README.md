# 四页独立完整窗口预览

本目录提供工作台、工作空间、自动化、工作流中心四个独立 HTML 预览。每页上方的尺寸选择直接设置下面 `.app-window` 的 CSS 逻辑宽高：900×650、1366×768 或 1920×1080 CSS px。上方控制条属于预览器，不计入应用视口。CSS px 是网页布局单位，不等同于 Qt DIP、原生窗口尺寸、Windows DPI 或 QML 验收。

## 打开方式

可直接用浏览器打开 `home.html`、`workspace.html`、`automation.html` 或 `workflow.html`。每页都能独立切换蓝天/星夜、标准/紧凑、三种逻辑视口，并可跳转到其他预览页；这些交互只改变本地样板显示，不调用业务服务、不持久化用户资料、不执行操作。

也可用 URL 查询参数预选状态，例如：

`workspace.html?size=1920x1080&density=compact&theme=sky`

## 品牌与图标来源

火焰 Logo 和六项主导航线性 SVG 沿用归档 V0.15 原型 `v2/design-research/prototypes/zhangdeng-v2-four-dimensional-v15.html` 中的原有 SVG 路径。本样板不代表品牌资产替换或正式 Logo 变更。四次元口袋保留十字形四向结构，中心使用同一火焰标志。

页面内容均为合成视觉示例，按钮不执行真实业务。正式产品、原生 QML、真实 DPI、键鼠可访问性和业务状态均未在此目录验证。
