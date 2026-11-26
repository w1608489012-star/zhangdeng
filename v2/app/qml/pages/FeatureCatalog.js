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
            { id: "workspace-clipboard", label: "工作空间与剪贴板", kind: "页面 / 中心", route: "workspace", capability: "workspace", partial: true, detail: "工作空间配置与受限剪贴板文本页面均已接入；两者各自核验当前会话能力。" },
            { id: "workspace-clipboard-text", label: "剪贴板文本", kind: "页面", route: "clipboard", capability: "", partial: true, detail: "仅按用户操作读取受限纯文本；支持快照校验复制及二次确认清空，不监听或保存正文。" },
            { id: "workspace-favorite-add", label: "添加常用入口", kind: "对话框", route: "favorites", section: "add", capability: "", partial: true, detail: "可收藏功能入口、已接入工作空间和个人技能对象；保存到独立 V2 收藏文件，不改变权限。" },
            { id: "workspace-favorites", label: "常用入口", kind: "页面", route: "favorites", section: "list", capability: "", partial: true, detail: "支持重启恢复、重命名、排序、移除、失效提示和守卫内导航；收藏不授予执行权限。" },
            { id: "workspace-launch-preview", label: "工作空间启动前计划", kind: "对话框 / 预览", route: "workspace", capability: "plan", partial: true, detail: "只在显式计划实验中生成隔离预览；不会启动目标。" }
        ]
    },
    {
        key: "files", title: "文件", subtitle: "仅在文件隔离实验中使用合成目录；没有真实重命名执行入口。",
        items: [
            { id: "file-rename-preview", label: "重命名预览", kind: "对话框 / 预览", route: "files", capability: "file-rename-preview", partial: true, detail: "仅明确启用的合成目录可生成预览；真实重命名执行保持锁定。" },
            { id: "file-task-details", label: "文件任务详情", kind: "对话框", route: "files", capability: "file-history", partial: true, detail: "只读展示当前会话中已核验的文件任务事实；未接入或读取失败不代表没有记录。" },
            { id: "files", label: "文件工具", kind: "页面", route: "files", capability: "file-search", partial: true, detail: "支持只读文件名与元数据搜索；持久化会话逐项核验用户选择的目录与授权。不会读取正文或执行重命名。" }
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
            { id: "running-windows", label: "运行窗口", kind: "页面", route: "running-windows", capability: "windows", partial: true, detail: "仅固定窗口替身与隔离运行视图，不枚举真实桌面。" },
            { id: "running-windows-workspaces", label: "工作空间运行视图", kind: "标签", route: "running-windows", capability: "windows", partial: true, detail: "显示固定替身运行状态，不启动未运行应用。" },
            { id: "skills-apps-tasks", label: "技能、应用与任务中心", kind: "页面 / 中心", route: "apps", capability: "apps", partial: true, detail: "目前只有受限的隔离应用登记与相关记录子集。" },
            { id: "skills-apps-tasks-apps", label: "应用登记", kind: "标签", route: "apps", capability: "apps", partial: true, detail: "仅使用不可运行的合成应用文件与隔离数据库。" },
            { id: "skills-apps-tasks-skills", label: "通用技能目录", kind: "标签", route: "skills-catalog", capability: "", partial: true, detail: "只读展示随应用审核的内置技能声明；启用状态未知、执行资格未核验，不能从目录启动技能。" },
            { id: "skills-apps-tasks-tasks", label: "任务与权限记录中心", kind: "标签", route: "apps", capability: "apps", partial: true, detail: "只覆盖部分隔离应用/窗口事实；不是全局任务或权限中心。" }
        ]
    },
    {
        key: "knowledge_skills", title: "资料与技能", subtitle: "私人资料库与技能卡仅在各自明确隔离实验中连接。",
        items: [
            { id: "personal-knowledge", label: "私人闪记与资料库", kind: "页面", route: "personal-knowledge", capability: "knowledge", partial: true, detail: "仅使用本次隔离私人资料库，不读取真实个人资料。" },
            { id: "personal-knowledge-index", label: "本地文本索引", kind: "标签", route: "personal-knowledge", capability: "knowledge", partial: true, detail: "目录与正文读取须分别授权，并限定合成来源。" },
            { id: "personal-skill-editor", label: "个人技能卡编辑器", kind: "编辑器", route: "personal-skills", capability: "skills", partial: true, detail: "个人技能卡使用固定受控模板；不运行工作流。" },
            { id: "personal-skill-invocation-preview", label: "个人技能调用预览", kind: "对话框 / 预览", route: "personal-skills", capability: "skills", partial: true, detail: "只生成隔离配置；不启动工作空间或应用。" },
            { id: "personal-skills", label: "个人技能卡", kind: "页面", route: "personal-skills", capability: "skills", partial: true, detail: "仅在技能卡隔离实验中加载合成技能卡。" }
        ]
    },
    {
        key: "automation_workflows", title: "自动化与工作流", subtitle: "本批只登记已有状态，不把启动前计划或技能卡配置生成当成自动化完成。",
        items: [
            { id: "automation-rule-editor", label: "自动化规则编辑器", kind: "编辑器", route: "automation", section: "editor", capability: "", partial: true, detail: "支持受限隔离会话中的规则草稿与校验；保存、手动运行或一次性调度仅在各自明确启用的实验中开放。" },
            { id: "automation-rules", label: "自动化规则中心", kind: "页面", route: "automation", section: "rules", capability: "", partial: true, detail: "已连接的隔离服务可显示本地规则配置；未连接或读取状态未知时，不以空列表声称没有规则。" },
            { id: "automation-rules-activity", label: "自动化活动记录", kind: "标签", route: "automation", section: "activity", capability: "", partial: true, detail: "只显示已连接自动化服务回读的本地活动；未接入或读取失败不代表没有活动。" },
            { id: "automation-rules-runs", label: "自动化运行记录", kind: "标签", route: "automation", section: "runs", capability: "", partial: true, detail: "仅呈现当前会话已回读的运行事实；运行能力受独立实验开关、授权与手动确认约束。" },
            { id: "automation-workspace-plan", label: "规则触发的工作空间计划", kind: "对话框 / 预览", route: "automation", section: "plan", capability: "", partial: true, detail: "自动化规则触发工作空间计划当前未接入；这与用户显式生成的启动前计划相互独立。" },
            { id: "workflow", label: "工作流中心", kind: "页面", route: "workflow-center", section: "workflows", capability: "", partial: true, detail: "明确启用的隔离会话可配置或手动运行受限工作流；保存、审批与运行各有独立版本和授权核验。" },
            { id: "workflow-approval-preview", label: "工作流审批预览", kind: "对话框 / 预览", route: "workflow-center", section: "preview", capability: "", partial: true, detail: "仅预览当前本地草稿步骤；不是批准、授权或运行。" },
            { id: "workflow-editor", label: "工作流编辑器", kind: "编辑器", route: "workflow-center", section: "editor", capability: "", partial: true, detail: "支持固定步骤草稿编辑与排序；仅明确启用的隔离工作流会话可保存配置，手动运行仍需独立授权与确认。" }
        ]
    },
    {
        key: "coordination_suggestions", title: "协调与建议", subtitle: "本地建议和只读洞察不会授予权限或自动执行。",
        items: [
            { id: "coordination", label: "任务协调", kind: "页面", route: "coordination", section: "tasks", capability: "", partial: true, detail: "显示已订阅的工作流或自动化候选事项；不是完整任务列表，空列表不代表无待办。" },
            { id: "insights", label: "只读洞察", kind: "页面", route: "coordination", section: "insights", capability: "", partial: true, detail: "显式持久化会话中读取 V1 本地设备说明与今日摘要；证据未知时不会显示为正常。" },
            { id: "proactive-coordination", label: "主动协调", kind: "页面", route: "coordination", section: "proactive", capability: "", partial: true, detail: "持久化会话接入 V1 主动协调与本地提醒状态；来源需用户订阅，忽略不等于解决。" },
            { id: "scenario-editor", label: "情境规则编辑器", kind: "编辑器", route: "coordination", section: "scenario-editor", capability: "", partial: true, detail: "持久化会话中使用 V1 情境卡版本、固定条件校验与目标身份核验；建议只导航，不授权或执行。" },
            { id: "scenarios", label: "情境建议目录", kind: "页面", route: "coordination", section: "scenarios", capability: "", partial: true, detail: "持久化会话读取 V1 情境卡与基于本地新鲜证据的建议；默认模式不读取业务数据。" }
        ]
    },
    {
        key: "settings_management", title: "设置与管理", subtitle: "界面偏好与掌灯应用内快捷键可在 V2 专属文件保存；未接入项不会显示为可操作开关。",
        items: [
            { id: "settings", label: "设置与状态", kind: "页面", route: "settings", capability: "", partial: true, detail: "主题、密度和快捷键草稿可编辑；显式保存后两项掌灯窗口快捷键会持久化并生效；不注册系统热键或写入 V1 设置。" },
            { id: "settings-shortcut-editor", label: "快捷键编辑", kind: "分类", route: "settings", settingsCategory: "shortcuts", capability: "", partial: true, detail: "打开快捷键分类；仅作用于掌灯窗口，保存时校验冲突；不注册系统全局热键。" }
        ]
    }
];

