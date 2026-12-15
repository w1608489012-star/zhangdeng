# 阶段 D 探针失败记录处置

本表只用于索引 `phase_d` 内的原始失败记录，不改写失败 JSON、截图或阶段前后矩阵。

| 原始记录/现象 | 分类 | 后续处置 | 是否计入 PASS |
|---|---|---|---|
| `failed_probe_attempts.json`：QML QObject wrapper 不暴露 `isVisible()`；出现 11 张不完整截图 | 探针适配失败 | 改为读取 QML `visible` 属性；原图保存在 `screenshots/failed_attempts/` | 否 |
| `qt6_matrix_before_1366x768_0f1f91ba52ef40b7b517473cf62a1a0a.json`：探针未定位 SettingsPage | 探针对象查找失败 | 修正对象查找路径后重新运行完整 before 矩阵 | 否 |
| `qt6_matrix_before_1366x768_5d4abad43b884630836db285739c736d.json`：使用不存在的 `windowSwitchPage` | 探针对象名假设错误 | 改用实际页对象 `runningWindowsPage` 并重新运行 | 否 |
| `qt6_matrix_before_1366x768_19b4312c0add4f7384f49605515370a3.json`、`..._52e32cc4fa2f4606b9184c6805b43e06.json`：工作流页签动态溢出，直接查找 `workflowTab_editor` 失败 | 探针未处理动态页签入口 | 按实际可见页签/溢出控件路径采集并重新运行完整矩阵 | 否 |
| `qt6_matrix_before_1366x768_1b72ab8f71dd44bd89c84c69303259e6.json`：把 palette 子对象误作路由页，未判断可见 | 探针状态模型错误 | 改为发送实际 Ctrl+K 事件并单独读取 palette.visible | 否 |
| `qt6_matrix_after_1366x768_a15ffbb27c2f4d39bc2a895c28360ff8.json`：Qt 报 `DevicePage.qml` 重复赋值 font 属性 | 当时实现缺陷 | 改为分别绑定 font.family、font.pixelSize、font.weight；随后两视口全部 After 场景 208/208，0 warning | 否；修复前场次不通过 |
| 一次 After 加载缺少 `FavoriteEmptyWell` 的 qmldir 登记 | 组件接线缺陷 | 登记模块后重新执行完整 After 矩阵 | 否；登记前场次不通过 |

完整 traceback、QML warning、运行场景数与图像留存在对应 JSON/目录。成功矩阵仅采用本报告列出的六份完整运行记录。
