# UAT01 恢复续验操作记录（2026-11-21，Asia/Taipei）

- 受检来源：commit `1f4a938e10eebbc2c4dbe45f750608aa923ca47f` / tree `818cbbd80b5228a2c3b8e5c370369b727b90231a`。
- 启动命令：`python -B v2/app/main.py --dev-isolated-db --dev-skill-lab --dev-window-size 900x650`；另起隔离进程使用 `--dev-window-size 1366x768`。两次都出现真实可见 Qt 窗口，两个启动日志记录退出码 0。
- 窗口由 CUA 读取并截图；从首页/全部功能进入个人技能页并返回。未操作 ChatGPT、Antigravity IDE 或 Grok Bot。
- 900×650：创建、编辑、复制、启用工作空间技能卡；添加合成目录与不可运行目标并调整次序；预览取消后再次确认创建合成工作空间。建立设备信息整理固定模板与工作空间审批固定模板，分别检查、取消、重开及确认配置。
- 1366×768：重复上述隔离任务。SQLite 基线由只读 URI 快照取得：workspaces=2、workspace_items=0、workflows=0、workflow_versions=0、workflow_config_events=0、workflow_runs=0、workspace_runs=0、tasks=0、task_events=0、permission_grants=1、permission_audit=6。最终快照：workspaces=3、workspace_items=2、workflows=2、workflow_versions=2、workflow_config_events=2、workflow_runs=0、workspace_runs=0、tasks=0、task_events=0、permission_grants=1、permission_audit=7。新增审计事实是配置创建，不是授权授予。
- 1366 最终两个 workflow 均 version=1、enabled=false、authorized_version=null；设备模板 2 步，审批模板 3 步，审批模板三步绑定到新合成工作空间。samples=0。
- 模板切换到审批卡时第一次预览残留设备模板输出名称；该预览明确取消，随后手动更正输出名和选择目标才确认。
- 键盘：Tab/Shift+Tab 可见地移动焦点；焦点序列可落在“删除”。对已显示焦点框的“查看调用预览”发送 Return 没有打开预览。打开预览后按 Escape 会关闭并显示“本次预览已取消；没有生成新配置”。
- 用户返回导航后当前选择重置为默认合成卡。无操作时两尺寸的页面均可见。
- 尝试通过 CUA 的关闭按钮关闭 1366 窗口后，窗口清单立即仍列出该窗口；随后的截图 API 原样返回 `foreground window did not report a process id`。按指令停止后续桌面重试。正式启动会话日志为 `APP_EXIT_CODE=0`，1366 临时会话目录仍在但没有文件/子目录。
- 应用窗口清单报告进程路径为 `<Anaconda-base>\python.exe`（用户绝对路径已脱敏）；隔离 venv 的 sys.prefix、PATH 首选项及 `include-system-site-packages=false` 另有记录，但系统 CIM 读取受限，实际映像来源保留为 PARTIAL。
- 删除“UAT 1366 工作空间卡·已编辑（副本）”的操作时确认没有收到；未执行删除，相关验收 NOT_RUN。
- 本续验未运行测试、未改业务源码。原始 kernel assets BLOCKED 报告和日志保持不变。