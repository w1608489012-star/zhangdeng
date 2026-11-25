.pragma library

// Stable IDs mirror V2_COVERAGE01_43_UI_MATRIX.md. Groups organize entry points;
// they do not imply that every listed responsibility has been implemented.
var groups = [
    {
        key: "workbench", title: "工作台", subtitle: "常用入口与当前会话导航。",
        items: [
            { id: "home", label: "本机工作台", kind: "页面", route: "home", capability: "", partial: false, detail: "查看当前会话状态与继续工作入口。" },
            { id: "navigation", label: "导航与功能目录", kind: "页面", route: "all", capability: "", partial: false, detail: "按稳定功能编号查看归属和当前接入状态。" },
            { id: "quick-commands", label: "快捷命令", kind: "面板", route: "commands", capability: "", partial: false, detail: "打开现有 Ctrl+K 本地命令面板。" },
            { id: "quick-control", label: "快捷控制", kind: "页面", route: "quick-control", capability: "", partial: true, detail: "复用现有页面导航与 Ctrl+K 命令面板；不增加命令解析器或执行权限。" }
        ]
    },
    {
        key: "workspace", title: "工作空间", subtitle: "配置编辑与启动前计划属于不同的显式操作。",
        items: [
            { id: "workspace-clipboard", label: "工作空间与剪贴板", kind: "页面 / 中心", route: "workspace", capability: "workspace", partial: true, detail: "工作空间配置页面已接入；剪贴板功能未接入。" },
            { id: "workspace-clipboard-text", label: "剪贴板文本", kind: "页面", route: "clipboard", capability: "", partial: true, detail: "仅按用户操作读取受限纯文本；支持快照校验复制及二次确认清空，不监听或保存正文。" },
            { id: "workspace-favorite-add", label: "添加常用入口", kind: "对话框", route: "favorites", section: "add", capability: "", partial: true, detail: "可收藏功能入口、已接入工作空间和个人技能对象；保存到独立 V2 收藏文件，不改变权限。" },
            { id: "workspace-favorites", label: "常用入口", kind: "页面", route: "favorites", section: "list", capability: "", partial: true, detail: "支持重启恢复、重命名、排序、移除、失效提示和守卫内导航；收藏不授予执行权限。" },
            { id: "workspace-launch-preview", label: "工作空间启动前计划", kind: "对话框 / 预览", route: "workspace", capability: "plan", partial: true, detail: "只在显式计划实验中生成隔离预览；不会启动目标。" }
        ]
    },
    {
        key: "files", title: "文件", subtitle: "仅在文件隔离实验中使用合成目录；没有真实重命名执行入口。",
        items: [
            { id: "file-rename-preview", label: "重命名预览", kind: "对话框 / 预览", route: "files", capability: "files", partial: true, detail: "仅合成文件预览与安全取消，真实重命名未开放。" },
            { id: "file-task-details", label: "文件任务详情", kind: "对话框", route: "files", capability: "files", partial: true, detail: "只读展示当前隔离文件会话中已核验的任务事实。" },
            { id: "files", label: "文件工具", kind: "页面", route: "files", capability: "files", partial: true, detail: "只读搜索、合成文件预览与历史；不操作个人目录。" }
        ]
    },
    {
        key: "devices", title: "设备", subtitle: "真实设备只读信息需在明确的设备实验中显式采集。",
        items: [
            { id: "device-profile", label: "设备档案", kind: "页面", route: "device", capability: "device", partial: true, detail: "设备档案与监测能力按隔离实验状态开放。" },
            { id: "device-trends", label: "设备历史趋势", kind: "标签", route: "device", capability: "device", partial: true, detail: "历史趋势来自本地已记录的采样；缺测与空档单独显示。" },
            { id: "diagnostics", label: "本地自检与报告", kind: "页面 / 标签", route: "device", capability: "device-report", partial: true, detail: "只读自检与报告限设备隔离实验，不进行修复或外部启动。" },
            { id: "health-question-confirmation", label: "健康问题确认", kind: "对话框", route: "device", capability: "device", partial: true, detail: "确认问题不等于诊断或修复设备。" },
            { id: "health-records", label: "健康记录", kind: "标签", route: "device", capability: "device", partial: true, detail: "人工观察与候选事件分开记录。" }
        ]
    },
    {
        key: "apps_windows", title: "应用与窗口", subtitle: "隔离应用登记、固定替身与窗口实验；不启动程序或操作真实桌面。",
        items: [
            { id: "running-windows", label: "运行窗口", kind: "页面", route: "running-windows", capability: "windows", partial: true, detail: "仅固定窗口�