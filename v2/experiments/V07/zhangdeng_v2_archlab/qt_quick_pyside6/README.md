# Qt Quick + PySide6：独立技术样机

基于共享 `../common/fixture.json` 的 **内存模拟**，包含首页、工作空间、文件工具、设置中心，以及停止/部分完成结果提示。**不进行任何真实文件IO、启动程序或数据库访问。**

在安装 Python 3.12+、PySide6 的**图形桌面**中运行：

```bash
cd qt_quick_pyside6
python -m pip install PySide6
python main.py
```

`model.py` 是独立于Qt的业务模拟层；可用 `python -m unittest discover -s tests -v` 测试其状态合同。

当前会话的Debian容器没有PySide6，因此**此处没有Qt GUI运行证据**。Qt/PySide6分发必须审查LGPLv3/GPLv3/商业许可路径及QML模块、插件/运行时打包要求。
