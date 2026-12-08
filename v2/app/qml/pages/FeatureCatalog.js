.pragma library

// Stable IDs mirror V2_COVERAGE01_43_UI_MATRIX.md. Runtime capability details
// remain owned by the current session bridges and their underlying services.
var groups = [
    {
        key: "workbench", title: "工作台", subtitle: "继续工作、常用入口与本机会话状态。",
        items: [
            { id: "home", label: "本机工作台", kind: "页面", route: "home", capability: "session", availability: "full", commandPurpose: "navigation", detail: "查看当前会话状态与继续工作入口。" },
            { id: "navigation", label: "导航与功能目录", kind: "页面", route: "all", capability: "session", availability: "full", commandPurpose: "navigation", detail: "按稳定功能编号查看归属和当前接入状态。" },
            { id: "quick-commands", label: "快捷命令", kind: "面板", route: "commands", capability: "commands", availability: "full", commandPurpose: "navigation", detail: "按名称和类别定位功能及已登记对象；搜索与定位不执行任务。" },
            { id: "quick-control", label: "快捷控制", kind: "页面", route: "quick-control", capability: "coordination", availability: "conditional", commandPurpose: "detail", detail: "控制应用内协调建议和免打扰偏好，不暂停底层业务任务。" }
        ]
    },
    {
        key: "workspace", title: "工作空间", subtitle: "配置、关联、计划、授权与运行结果分别呈现。",
        items: [
            { id: "workspace-clipboard", label: "工作空间与剪贴板", kind: "页面 / 中心", route: "workspace", capability: "workspace", availability: "conditional", commandPurpose: "detail", detail: "保存工作空间及收藏、转换预设和快捷入口关联；关联不会复制权限。" },
            { id: "workspace-clipboard-text", label: "剪贴板文本", kind: "页面", route: "clipboard", capability: "clipboard", availability: "full", commandPurpose: "detail", detail: "由用户主动读取文本；预览、复制和清空按快照及确认合同处理，不监听或保存正文。" },
            { id: "workspace-favorite-add", label: "添加常用入口", kind: "对话框", route: "favorites", section: "add", capability: "favorites", availability: "full", commandPurpose: "detail", detail: "收藏功能入口或已登记对象；收藏不复制权限，也不会启动目标。" },
            { id: "workspace-favorites", label: "常用入口", kind: "页面", route: "favorites", section: "list", capability: "favorites", availability: "full", commandPurpose: "detail", detail: "读取持久收藏、顺序及对象可用状态；失效对象需重新核验或清理。" },
            { id: "workspace-launch-preview", label: "工作空间启动前计划", kind: "对话框 / 预览", route: "workspace", capability: "plan", availability: "conditional", commandPurpose: "detail", detail: "生成工作空间启动前预览；查看预览不会授权或启动目标。" }
        ]
    },
    {
        key: "files", title: "文件", subtitle: "仅访问用户授权目录；搜索和定位不修改来源文件。",
        items: [
            { id: "file-rename-preview", label: "重命名预览", kind: "对话框 / 预览", route: "files", capability: "file-rename-preview", availability: "review_pending", commandPurpose: "detail", detail: "已授权目录可生成只读预览；实际修改文件暂未开放，目录安全核查仍未完成。" },
            { id: "file-task-details", label: "文件任务详情", kind: "对话框", route: "files", capability: "file-history", availability: "full", commandPurpose: "detail", detail: "只读展示真实文件任务；读取失败和无记录分别呈现。" },
            { id: "files", label: "文件工具", kind: "页面", route: "files", capability: "file-search", availability: "authorization", commandPurpose: "detail", detail: "支持只读文件名与元数据搜索；持久化会话逐项核验用户选择的目录与授权。不会读取正文或执行重命名。" }
        ]
    },
    {
        key: "devices", title: "设备", subtitle: "采样、档案、自检和健康记录显示真实来源与时间。",
        items: [
            { id: "device-profile", label: "设备档案", kind: "页面", route: "device", capability: "device", availability: "conditional", commandPurpose: "detail", detail: "设备档案与监测状态来自设备服务，并显示采集来源和时间；采样由用户在设备页面启停。" },
            { id: "device-trends", label: "设备历史趋势", kind: "标签", route: "device", capability: "device-history", availability: "conditional", commandPurpose: "detail", detail: "历史趋势来自本地已记录的采样；缺测与空档单独显示。" },
            { id: "diagnostics", label: "本地自检与报告", kind: "页面 / 标签", route: "device", capability: "device-report", availability: "conditional", commandPurpose: "detail", detail: "执行有界的本地只读检查并由用户选择报告保存位置；不修复系统或上传。报告类型和状态以设备服务的实际结果为准。" },
            { id: "health-question-confirmation", label: "健康问题确认", kind: "对话框", route: "device", capability: "device-history", availability: "conditional", commandPurpose: "detail", detail: "确认问题不等于诊断或修复设备。" },
            { id: "health-records", label: "健康记录", kind: "标签", route: "device", capability: "device-history", availability: "full", commandPurpose: "detail", detail: "人工观察与候选事件分开记录。" }
        ]
    },
    {
        key: "apps_windows", title: "应用与窗口", subtitle: "登记、授权、启动和窗口切换各自显示身份及结果。",
        items: [
            { id: "running-windows", label: "运行窗口", kind: "页面", route: "running-windows", capability: "windows", availability: "unverified", commandPurpose: "detail", detail: "只在明确授权的窗口服务下枚举并核验已登记应用窗口；标题不单独作为身份依据。" },
            { id: "running-windows-workspaces", label: "工作空间运行视图", kind: "标签", route: "running-windows", capability: "windows", availability: "unverified", commandPurpose: "detail", detail: "将窗口状态与空间目标身份匹配；查看状态不启动、关闭或切换窗口。" },
            { id: "skills-apps-tasks", label: "技能、应用与任务中心", kind: "页面 / 中心", route: "apps", capability: "apps", availability: "conditional", commandPurpose: "detail", detail: "显示应用登记、技能资格和真实任务事实；执行须通过各自授权入口。" },
            { id: "skills-apps-tasks-apps", label: "应用登记", kind: "标签", route: "apps", capability: "app-registration", availability: "full", commandPurpose: "detail", detail: "登记与启动许可分离；本次启动仍须身份复核和明确确认。" },
            { id: "skills-apps-tasks-skills", label: "通用技能目录", kind: "标签", route: "skills-catalog", capability: "skills-catalog", availability: "conditional", commandPurpose: "detail", detail: "显示技能来源、启停和执行资格；没有安全运行合同的技能保持不可调用。" },
            { id: "skills-apps-tasks-tasks", label: "任务与权限记录中心", kind: "标签", route: "coordination", section: "task-history", capability: "task-history", availability: "full", commandPurpose: "detail", detail: "查看本地任务与授权事实；未知状态不提供自动重试。" }
        ]
    },
    {
        key: "knowledge_skills", title: "资料与技能", subtitle: "私人资料、技能模板和调用资格沿用各自授权边界。",
        items: [
            { id: "personal-knowledge", label: "私人闪记与资料库", kind: "页面", route: "personal-knowledge", capability: "knowledge", availability: "full", commandPurpose: "detail", detail: "本地保存闪记并按目录授权管理资料；私人库保持独立数据边界。" },
            { id: "personal-knowledge-index", label: "本地文本索引", kind: "标签", route: "personal-knowledge", capability: "knowledge-index", availability: "authorization", commandPurpose: "detail", detail: "目录访问和正文索引分别授权；撤权后按服务结果清理缓存并失效旧结果。" },
            { id: "personal-skill-editor", label: "个人技能卡编辑器", kind: "编辑器", route: "personal-skills", capability: "skills", availability: "conditional", commandPurpose: "detail", detail: "编辑受控工作空间或工作流模板；启用不代表已获得执行授权。" },
            { id: "personal-skill-invocation-preview", label: "个人技能调用预览", kind: "对话框 / 预览", route: "personal-skills", capability: "skills", availability: "conditional", commandPurpose: "detail", detail: "预览绑定对象及版本；依赖目标仍走独立业务授权和确认。" },
            { id: "personal-skills", label: "个人技能卡", kind: "页面", route: "personal-skills", capability: "skills", availability: "conditional", commandPurpose: "detail", detail: "从真实模板服务读取持久技能卡；工作流模板默认停用且未授权。" }
        ]
    },
    {
        key: "automation_workflows", title: "自动化与工作流", subtitle: "规则授权、触发、工作流审批和实际结果分别记录。",
        items: [
            { id: "automation-rule-editor", label: "自动化规则编辑器", kind: "编辑器", route: "automation", section: "editor", capability: "automation", availability: "conditional", commandPurpose: "detail", detail: "规则默认停用；触发器、动作、总开关和规则授权分开核验。" },
            { id: "automation-rules", label: "自动化规则中心", kind: "页面", route: "automation", section: "rules", capability: "automation", availability: "conditional", commandPurpose: "detail", detail: "从自动化服务读取规则；读取失败与空列表分别呈现。" },
            { id: "automation-rules-activity", label: "自动化活动记录", kind: "标签", route: "automation", section: "activity", capability: "automation", availability: "full", commandPurpose: "detail", detail: "活动记录来自本地服务事实；通知为应用内活动，不是 Windows 系统通知。" },
            { id: "automation-rules-runs", label: "自动化运行记录", kind: "标签", route: "automation", section: "runs", capability: "automation", availability: "full", commandPurpose: "detail", detail: "等待、执行、失败、跳过、取消和待核对状态按实际记录分别展示。" },
            { id: "automation-workspace-plan", label: "规则触发的工作空间计划", kind: "记录 / 详情", route: "automation", section: "runs", capability: "automation", availability: "conditional", commandPurpose: "detail", detail: "进入自动化运行记录查看工作空间确认请求的真实状态；查看不会授权或启动工作空间。拒绝和后续处理仍受原有关口约束。" },
            { id: "workflow", label: "工作流中心", kind: "页面", route: "workflow-center", section: "workflows", capability: "workflow", availability: "conditional", commandPurpose: "detail", detail: "保存、启用、审批与运行由版本和授权分别约束；未知结果须刷新核对。" },
            { id: "workflow-approval-preview", label: "工作流审批预览", kind: "记录 / 详情", route: "workflow-center", section: "workflows", capability: "workflow", availability: "conditional", commandPurpose: "detail", detail: "进入工作流中心查看已核验的待审批状态；审批仍受现有版本、权限与确认关口约束，不会因打开此入口而批准或运行。" },
            { id: "workflow-editor", label: "工作流编辑器", kind: "编辑器", route: "workflow-center", section: "editor", capability: "workflow", availability: "conditional", commandPurpose: "detail", detail: "使用受支持的步骤定义并核对版本；不开放任意脚本或未经授权写入。" }
        ]
    },
    {
        key: "coordination_suggestions", title: "协调与建议", subtitle: "证据、推断、建议和处理状态分开显示。",
        items: [
            { id: "coordination", label: "任务协调", kind: "页面", route: "coordination", section: "tasks", capability: "coordination", availability: "conditional", commandPurpose: "detail", detail: "聚合来源订阅范围内的协调事项；没有服务数据时不会声称没有待办。" },
            { id: "insights", label: "只读洞察", kind: "页面", route: "coordination", section: "insights", capability: "coordination", availability: "conditional", commandPurpose: "detail", detail: "摘要追溯至本地事实；来源缺失、过期或未知时明确标示。" },
            { id: "proactive-coordination", label: "主动协调", kind: "页面", route: "coordination", section: "proactive", capability: "coordination", availability: "conditional", commandPurpose: "detail", detail: "事件回调按订阅与节流合同处理；忽略提醒不等于解决事项。" },
            { id: "scenario-editor", label: "情境规则编辑器", kind: "编辑器", route: "coordination", section: "scenario-editor", capability: "coordination", availability: "conditional", commandPurpose: "detail", detail: "多条件情境草稿受离页与关闭守卫保护；建议只导航，不授予执行权限。" },
            { id: "scenarios", label: "情境建议目录", kind: "页面", route: "coordination", section: "scenarios", capability: "coordination", availability: "conditional", commandPurpose: "detail", detail: "匹配依据来自新鲜本地证据；未知条件不推定为正常。" }
        ]
    },
    {
        key: "settings_management", title: "设置与管理", subtitle: "界面偏好与模块状态按真实服务回读。",
        items: [
            { id: "settings", label: "设置与状态", kind: "页面", route: "settings", capability: "preferences", availability: "full", commandPurpose: "detail", detail: "主题、密度及应用内快捷键保存在界面偏好设置中；不修改系统热键或其他应用设置。" },
            { id: "settings-shortcut-editor", label: "快捷键编辑", kind: "分类", route: "settings", settingsCategory: "shortcuts", capability: "shortcuts", availability: "full", commandPurpose: "detail", detail: "快捷键保存后作用于掌灯应用；冲突校验不注册系统全局热键。" }
        ]
    }
];

