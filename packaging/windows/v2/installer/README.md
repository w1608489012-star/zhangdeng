# 掌灯 V2 离线图形安装器

这是工程诊断候选。正式发行版本号须由产品负责人批准。当前 Windows 文件版本使用 0.0.0.0 占位，界面和卸载登记均标注工程诊断。

## 构建

使用 Inno Setup 6.7.4 官方签名编译器、Python 3.12 和已经核验的 FIX02 诊断 ZIP。build_installer.ps1 接受 CompilerDir、SourceZip、OutputDir 和 Python 参数。OutputDir 必须不存在。脚本核验编译器身份及签名，prepare_payload.py 核验源 ZIP 的固定 SHA-256 和逐文件 SBOM，生成同一份载荷供 Inno 和备用 ZIP 使用。verify_payload.py 可在离线解包 EXE 后逐文件比较两者。

Inno Setup 下载页 https://jrsoftware.org/inno-setup/downloads
签名核验说明 https://jrsoftware.org/inno-setup/downloads/verify
工具版本 6.7.4，官方安装包 SHA-256 a549929319f9120716677c685535ca4671e4b937b5fdc87e2585f32d8eb30e8c，签名 Pyrsys B.V.。
ISCC.exe SHA-256 f02fa0e5f237b47d7ed1edae9b991866ec94fe02af61eb6a73e94f92fe8e0604。
ISCmplr.dll SHA-256 236555054ca65194c69544b4ef1d49ea345259745f5c4a2005aca7b5674e7cff。
中文翻译来自 https://jrsoftware.org/inno-setup/translations 指向的官方仓库主分支，固定文件 SHA-256 e0b0b350e2245f3c5e65586dfe43d574f6e7f06f2261149aba284954b3fc9a8d。许可证正文随载荷提供。

## 安装边界

以当前用户权限安装。图形版使用稳定 AppId 和独立版本目录。升级只写入新的版本目录，已存在的同一载荷被拒绝，保留旧版本。卸载仅处理 Inno 登记的文件，并要求输入确认短语。个人资料、授权、工作空间和迁移来源不在安装器的删除范围内。

旧 PowerShell 安装的卸载脚本可能递归删除整个旧目录，因此图形版默认使用独立目录，检测到旧脚本目录时拒绝原位安装。旧安装保留。迁移资料需用户在迁移向导中另行确认。

安装和卸载前通过 WMI 确认产品与迁移向导已退出。无法核实时拒绝继续。不会结束用户进程或删除锁文件。安装目录拒绝重解析点、未知非空目录及过长路径。安装使用 Inno 的文件回滚机制与独立版本目录。实际异常、断电及升级恢复能力仍需 Windows 实机验证。

IsolatedProbe 编译开关仅用于独立测试构建。该构建不登记卸载项、不创建快捷方式、不启动产品，并绑定固定合成目录及标记。正式构建不启用该开关。测试构建仍执行进程状态和路径安全检查。

图形 EXE 未签名。Windows 可能显示未知发布者或 SmartScreen 提示。安装器不关闭安全防护，不修改执行策略，不安装服务或自动更新组件。