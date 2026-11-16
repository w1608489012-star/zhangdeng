# 掌灯 V2 应用外壳（SHELL01）

Windows 11 上用 Python 3.12 与 PySide6 6.8.3 运行：

```powershell
python .\main.py
```

程序仅读取 `data/shell_fixture.json` 中的合成数据；编辑、保存、预览和导航状态全部保存在进程内存中。它不启动应用、不访问用户目录、不写入文件或数据库。

自动化检查：

```powershell
python -m unittest discover -s tests -v
```

Qt 冒烟检查在设置 `QT_QPA_PLATFORM=offscreen` 后装载真实 `QQuickWindow` 并检查页面组件及响应式布局。这只是离屏程序性检查，不代表真实可见窗口的人工验收。
