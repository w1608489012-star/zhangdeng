# 阶段 A：共享设计底座

## 范围

本阶段按 ZD Design System V1.0 更新 Palette、Metrics、SectionCard、ZDButton、ZDComboBox、ZDIcon 和 StatusDot。保留旧颜色/状态别名及默认组件调用合同；增加 secondary/stage 卡片变体；明确空态下拉、禁用按钮、焦点和状态颜色；ZDIcon 在重新显示时触发重绘。另移除 ZDEmptyState 中 Qt Column 不支持的旧属性；子项已有水平居中锚点，显示合同不变。

阶段 A 未改 Python、业务权限、安全机制、导航路由、对象身份、数据库、正式测试、Pin、Runner 或安全插件。

## Qt6 自检

- 解释器：D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe
- Python：3.12.4
- PySide6 / Qt：6.8.3 / 6.8.3
- 会话：正式 product 组合，使用新建隔离临时档案；不访问现存用户资料
- 可见中文字体：存在；运行环境字体族数：230
- 逻辑视口：1366×768
- 截图：32 张，覆盖现有页面路由、蓝天/星夜及标准/紧凑组合；所有状态读取自运行产品组合。
- 首次启动后通过原 SettingsPage 真实控件切换主题和密度；设置状态从 preferences 与 SettingsPage 读回。
- 正常窗口关闭路径执行；隔离档案只包含临时 product 偏好、空工作空间数据库、空文件整理库及服务配置。
- QML warning：采集日志 0 条。
- 对 8 个变更 QML 文件运行指定 Qt6 qmllint：0 warning / 0 error。
- 56 个 QML 文件通过 Qt6 QQmlComponent 全量编译；0 failure。
- git diff --check：通过。
- 原 Qt6 场景 helper 复用位置见 run_capture.py。原始 JSON 与截图在本目录。

## 失败尝试记录

第一次临时隔离档案位于仓库证据目录，正式路径 ACL 核验拒绝打开。没有调整 ACL 或关闭检查；之后将新隔离档案置于当前运行环境的 TEMP 下，重新通过正式 product 装配取得上列证据。该次失败是施工运行目录的隔离 ACL 不满足档案前置条件，不计作产品缺陷；运行失败详情已记录在本轮工具调用输出。

## 后续阶段依赖

阶段 B 将把顶栏页边距接入响应式 Metrics、改造侧栏分组和紧凑图标轨提示，并保留全部导航 objectName 与现有路由守卫。
