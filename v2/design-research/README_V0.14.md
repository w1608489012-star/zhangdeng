# V0.14 交付使用说明

## 原型

打开 `prototypes/zhangdeng-v2-four-dimensional-v14.html`。这是完全离线的交互样机，所示数据是合成内容，不连接掌灯服务、数据库、Windows 剪贴板或真实文件。

可以在本地文件 URL 上选择首次显示状态：

- `?theme=sky&density=standard`
- `?theme=night&density=compact`

页面内也可用右上角选择器切换主题和密度。侧栏/功能目录包含正式 FeatureCatalog 中的43个稳定 UI ID。自动化、撤权、缓存、工作空间和收藏交互仅展示确认/状态合同，不会改变业务数据。

## 可重复验证

在仓库根目录并使用已核验的 Python 3.12.4 环境运行：

```powershell
python v2/design-research/tools/build_v014.py
python v2/design-research/tools/verify_v014.py
python v2/design-research/native-spike/run_spike.py
```

第一条从 `v2/app/qml/pages/FeatureCatalog.js` 重建原型目录，校验9组、43个唯一稳定 ID。第二条运行 Edge headless 的离线检查并更新 `evidence/v014-prototype-regression.json` 与8张原型截图。第三条运行 PySide6/Qt Quick Controls Basic offscreen 样板，更新 `evidence/native-spike/qml-spike-summary.json` 与11张 QML offscreen 截图。

本地 offscreen 截图不是 Windows 可见窗口证据；`QT_SCALE_FACTOR=1.0/1.25/1.5` 是渲染比例模拟，不代表显示器实际 DPI。不要将这些图片用于宣称真实桌面、显示缩放或产品页面已验收。
