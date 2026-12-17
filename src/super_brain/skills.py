"""Reviewed in-process skill registry and deterministic command routing."""

from __future__ import annotations

from dataclasses import dataclass

from .storage import LocalStore


@dataclass(frozen=True)
class SkillManifest:
    skill_id: str
    name: str
    version: str
    purpose: str
    permissions: tuple[str, ...]
    requires_network: bool = False
    essential: bool = True
    high_resource: bool = False


@dataclass(frozen=True)
class RegisteredSkill:
    manifest: SkillManifest
    enabled: bool


APP_LAUNCH_SKILL = SkillManifest(
    skill_id="app.launch",
    name="授权应用启动",
    version="0.3.0",
    purpose="启动用户登记并授权的单个 Windows 可执行文件。",
    permissions=("application.launch",),
    requires_network=False,
    essential=True,
    high_resource=False,
)

FILE_SEARCH_SKILL = SkillManifest(
    skill_id="file.search",
    name="本地文件搜索",
    version="0.3.1",
    purpose="按需搜索用户明确授权的本地目录，不读取文件正文或创建常驻索引。",
    permissions=("filesystem.search",),
    requires_network=False,
    essential=True,
    high_resource=False,
)

FILE_RENAME_SKILL = SkillManifest(
    skill_id="file.rename",
    name="安全批量重命名",
    version="0.3.1",
    purpose="预览并逐项重命名用户授权目录内选定的普通文件。",
    permissions=("filesystem.rename",),
    requires_network=False,
    essential=True,
    high_resource=False,
)

WORKSPACE_LAUNCH_SKILL = SkillManifest(
    skill_id="workspace.launch",
    name="场景工作空间",
    version="0.3.2",
    purpose="按用户预览并确认的顺序，逐项调用已有应用和目录权限启动本地工作空间。",
    permissions=("workspace.launch",),
    requires_network=False,
    essential=True,
    high_resource=False,
)

DIRECTORY_OPEN_SKILL = SkillManifest(
    skill_id="filesystem.open_directory",
    name="打开授权目录",
    version="0.3.2",
    purpose="通过 Windows Shell 打开用户单独授权的本地目录。",
    permissions=("filesystem.open_directory",),
    requires_network=False,
    essential=True,
    high_resource=False,
)

CLIPBOARD_TRANSFORM_SKILL = SkillManifest(
    skill_id="clipboard.transform_text",
    name="剪贴板文本工具",
    version="0.3.2",
    purpose="由用户主动读取纯文本、预览内存转换并确认写回当前剪贴板。",
    permissions=("clipboard.transform_text",),
    requires_network=False,
    essential=True,
    high_resource=False,
)

AUTOMATION_RULE_SKILL = SkillManifest(
    skill_id="automation.rules",
    name="本地自动化规则",
    version="0.4.0",
    purpose="按用户明确授权的结构化本地规则生成提醒、诊断摘要或待确认执行请求。",
    permissions=("automation.rules",),
    requires_network=False,
    essential=True,
    high_resource=False,
)

WORKFLOW_ENGINE_SKILL = SkillManifest(
    skill_id="workflow.engine",
    name="本地持久化工作流",
    version="0.4.1",
    purpose="按版本化的结构化计划调用已审核的本地技能，并暂停于人工审批检查点。",
    permissions=("workflow.execute",),
    requires_network=False,
    essential=True,
    high_resource=False,
)

DESKTOP_WINDOW_SKILL = SkillManifest(
    skill_id="desktop.window.switch",
    name="桌面窗口快速切换",
    version="0.5.0",
    purpose="按需枚举可交互的顶层窗口，并在用户逐次确认后切换到选定窗口。",
    permissions=("desktop.window.activate",),
    requires_network=False,
    essential=True,
    high_resource=False,
)

BUILTIN_SKILLS = (
    APP_LAUNCH_SKILL, FILE_SEARCH_SKILL, FILE_RENAME_SKILL,
    WORKSPACE_LAUNCH_SKILL, DIRECTORY_OPEN_SKILL, CLIPBOARD_TRANSFORM_SKILL,
    AUTOMATION_RULE_SKILL, WORKFLOW_ENGINE_SKILL,
    DESKTOP_WINDOW_SKILL,
)


class SkillRegistry:
    """Registers only code shipped with this reviewed application build."""

    def __init__(self, store: LocalStore) -> None:
        self.store = store
        self._manifests = {item.skill_id: item for item in BUILTIN_SKILLS}
        for manifest in BUILTIN_SKILLS:
            if manifest.requires_network or any(
                permission == "network" or permission.startswith("network.")
                for permission in manifest.permissions
            ):
                raise ValueError(f"当前版本禁止联网技能：{manifest.skill_id}")
            self.store.upsert_builtin_skill(
                skill_id=manifest.skill_id,
                name=manifest.name,
                version=manifest.version,
                purpose=manifest.purpose,
                permissions=list(manifest.permissions),
                requires_network=manifest.requires_network,
                essential=manifest.essential,
                high_resource=manifest.high_resource,
            )

    def list(self) -> list[RegisteredSkill]:
        registered: list[RegisteredSkill] = []
        for manifest in BUILTIN_SKILLS:
            row = self.store.get_skill(manifest.skill_id)
            if row is not None:
                registered.append(RegisteredSkill(manifest, bool(row["enabled"])))
        return registered

    def get(self, skill_id: str) -> RegisteredSkill:
        manifest = self._manifests.get(skill_id)
        if manifest is None:
            raise ValueError(f"未注册内置技能：{skill_id}")
        row = self.store.get_skill(skill_id)
        if row is None:
            raise ValueError(f"技能配置缺失：{skill_id}")
        return RegisteredSkill(manifest, bool(row["enabled"]))

    def set_enabled(self, skill_id: str, enabled: bool) -> None:
        if skill_id not in self._manifests:
            raise ValueError(f"不能启用未审核技能：{skill_id}")
        self.store.set_skill_enabled(skill_id, enabled)


class CommandRouter:
    """Maps exact command IDs to known skill IDs; it does not parse free-form text."""

    COMMANDS = {
        "app.launch": "app.launch",
        "启动应用": "app.launch",
        "file.search": "file.search",
        "搜索文件": "file.search",
        "file.rename": "file.rename",
        "重命名文件": "file.rename",
        "workspace.launch": "workspace.launch",
        "启动工作空间": "workspace.launch",
        "filesystem.open_directory": "filesystem.open_directory",
        "打开授权目录": "filesystem.open_directory",
        "clipboard.transform_text": "clipboard.transform_text",
        "剪贴板文本": "clipboard.transform_text",
        "automation.rules": "automation.rules",
        "自动化规则": "automation.rules",
        "workflow.run": "workflow.engine",
        "运行工作流": "workflow.engine",
        "desktop.window.switch": "desktop.window.switch",
        "切换运行窗口": "desktop.window.switch",
    }

    def __init__(self, registry: SkillRegistry) -> None:
        self.registry = registry

    def resolve(self, command: str) -> RegisteredSkill:
        skill = self.match(command)
        if not skill.enabled:
            raise ValueError(f"技能已停用，不能调用：{skill.manifest.name}")
        return skill

    def match(self, command: str) -> RegisteredSkill:
        normalized = command.strip().casefold()
        skill_id = next(
            (candidate for key, candidate in self.COMMANDS.items() if key.casefold() == normalized),
            None,
        )
        if skill_id is None:
            raise ValueError(f"无法识别命令：{command.strip() or '（空命令）'}")
        return self.registry.get(skill_id)
