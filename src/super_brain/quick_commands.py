"""Bounded local command catalog for the reviewed quick command center.

The provider protocol is an in-process extension seam only. This build loads one
audited provider and never discovers or executes external command code.
"""

from __future__ import annotations

import unicodedata
import sys
from dataclasses import dataclass, replace
from typing import Iterable, Protocol

from .automation import QUICK_COMMAND_FAVORITES, WorkspaceService
from .storage import QUICK_COMMAND_TARGET_LIMIT
from .tasking import TaskService

MAX_COMMANDS = QUICK_COMMAND_TARGET_LIMIT
MAX_RESULTS = 30


@dataclass(frozen=True)
class QuickCommand:
    command_id: str
    name: str
    purpose: str
    module: str
    aliases: tuple[str, ...]
    action: str
    required_skill: str | None = None
    target_type: str | None = None
    target_id: str | None = None
    enabled: bool = True
    unavailable_reason: str = ""
    favorite_type: str | None = None
    favorite_target_id: str | None = None
    favorite_id: int | None = None
    favorite_enabled: bool = False
    favorite_order: int | None = None
    route_intent: str | None = None
    target_version: int | None = None

    @property
    def pinned(self) -> bool:
        return self.favorite_id is not None and self.favorite_enabled


class CommandProvider(Protocol):
    """Reviewed providers return data records; provider code is never loaded dynamically."""

    def commands(self) -> Iterable[QuickCommand]: ...


@dataclass(frozen=True)
class _Feature:
    command_id: str
    name: str
    purpose: str
    module: str
    aliases: tuple[str, ...]
    action: str
    skill_id: str | None = None


_FEATURES = (
    _Feature("skill.app.launch", "授权应用启动", "查看并启动用户登记的应用；每次启动均预览并确认。",
             "应用管理", ("启动应用", "已授权应用", "程序"), "apps", "app.launch"),
    _Feature("skill.directory.open", "打开授权目录", "打开用户单独授权的本地目录。",
             "文件与入口", ("打开文件夹", "目录入口"), "directories", "filesystem.open_directory"),
    _Feature("skill.workspace.launch", "场景工作空间", "预览已配置应用与目录的逐项启动计划。",
             "工作空间", ("工作空间", "场景", "一键恢复"), "workspaces", "workspace.launch"),
    _Feature("skill.desktop.window.switch", "运行窗口与快速切换", "按需列出窗口；选择目标后再逐次确认切换。",
             "桌面窗口", ("窗口", "切换窗口", "运行窗口"), "windows", "desktop.window.switch"),
    _Feature("skill.file.search", "本地文件搜索", "进入授权目录搜索；只有提交搜索后才扫描目录。",
             "文件管理", ("搜索文件", "查找文件", "文件名"), "files", "file.search"),
    _Feature("skill.file.rename", "安全批量重命名", "进入原有重命名预览和授权流程，不直接修改文件。",
             "文件管理", ("重命名", "批量改名", "文件整理"), "files", "file.rename"),
    _Feature("skill.automation.rules", "自动化规则管理", "查看和管理结构化本地自动化规则。",
             "自动化", ("自动化规则", "触发器", "定时规则"), "rules", "automation.rules"),
    _Feature("skill.workflow.engine", "持久化工作流", "查看工作流版本、执行进度与人工审批。",
             "工作流", ("工作流", "审批", "workflow"), "workflows", "workflow.engine"),
    _Feature("skill.clipboard.transform_text", "剪贴板文本工具", "打开用户主动启动的文本预览与转换界面。",
             "文字工具", ("剪贴板", "清理文本", "大小写转换"), "clipboard", "clipboard.transform_text"),
    _Feature("quick.personal.knowledge", "闪记与私人资料箱", "管理独立本地闪记；正文索引需逐目录单独授权并主动启动。",
             "私人资料", ("闪记", "资料箱", "私人笔记", "本地文本索引"), "personal_knowledge"),
    _Feature("quick.personal.skills", "个人技能模板", "创建并复用受审核的工作空间或工作流配置模板；调用时仍经原有预览与授权。",
             "个人技能", ("个人技能", "技能模板", "个人技能模板", "工作空间模板"), "personal_skills"),
    _Feature("quick.device.profile", "设备档案中心", "查看设备硬件档案与资料来源。",
             "设备健康", ("设备信息", "硬件档案"), "device_profile"),
    _Feature("quick.device.trends", "历史趋势分析", "查看本机已保存的监测趋势与数据缺失说明。",
             "设备健康", ("健康趋势", "CPU 趋势", "频率趋势"), "device_trends"),
    _Feature("quick.diagnostics", "本地自检与脱敏诊断", "打开现有诊断窗口；不会自动运行检查。",
             "本地工具", ("诊断", "自检", "本地自检"), "diagnostics"),
    _Feature("quick.device.records", "故障与健康记录", "查看本地异常事件、健康案例及待确认问题。",
             "设备健康", ("异常记录", "故障记录", "健康记忆"), "health_records"),
    _Feature("quick.coordination", "统一任务协调", "查看助手任务队列、资源等待和设备提醒。",
             "任务管理", ("任务队列", "任务协调", "设备提醒"), "coordination"),
    _Feature("quick.task.logs", "任务执行记录", "查看技能调用、执行状态和权限审计。",
             "任务管理", ("执行历史", "任务日志", "审计记录"), "task_logs"),
    _Feature("quick.skills", "技能中心", "查看内置技能状态、权限声明及本地任务入口。",
             "技能管理", ("技能列表", "能力中心"), "skills"),
    _Feature("quick.scenarios", "情境建议与场景卡", "按需读取本地状态，查看已配置的功能组合建议。",
             "情境建议", ("场景卡", "情境入口", "工作场景"), "scenarios"),
)

_FEATURE_BY_ID = {item.command_id: item for item in _FEATURES}
_SKILL_FEATURE_BY_ID = {item.skill_id: item for item in _FEATURES if item.skill_id}


def _normalize(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


_ROUTE_INTENTS = frozenset({
    "prepare_workspace", "view_workflow", "start_workflow",
})


def _route_command_id(intent: str, command_id: str) -> str:
    return f"intent:{intent}|{command_id}"


def _split_route_command_id(command_id: str) -> tuple[str, str] | None:
    if not command_id.startswith("intent:"):
        return None
    intent, separator, base_id = command_id[len("intent:"):].partition("|")
    if separator and intent in _ROUTE_INTENTS and base_id:
        return intent, base_id
    return None


class BuiltinCommandProvider:
    """Snapshot approved built-ins and registered local targets from SQLite."""

    def __init__(self, tasks: TaskService) -> None:
        self.tasks = tasks
        self.store = tasks.store
        self.catalog_notice = ""

    def commands(self) -> Iterable[QuickCommand]:
        favorites = self.store.favorites(limit=MAX_COMMANDS)
        pinned_target_ids = {
            target_type: [
                str(row["target_id"]) for row in favorites
                if str(row["target_type"]) == target_type
            ]
            for target_type in ("application", "directory", "workspace")
        }
        used_favorite_ids: set[int] = set()
        registered_skills = {item.manifest.skill_id: item for item in self.tasks.skills.list()}
        feature_commands: list[QuickCommand] = []
        target_groups: list[list[QuickCommand]] = [[], [], [], []]

        def joined_favorite(row) -> dict[str, object] | None:
            favorite_id = row["quick_favorite_id"]
            if favorite_id is None:
                return None
            return {
                "favorite_id": int(favorite_id),
                "enabled": bool(row["quick_favorite_enabled"]),
                "sort_order": int(row["quick_favorite_order"]),
            }

        for feature in _FEATURES:
            registered = registered_skills.get(feature.skill_id) if feature.skill_id else None
            enabled = registered is None or registered.enabled
            reason = "" if enabled else f"技能已停用：{registered.manifest.skill_id}"
            if feature.action == "windows" and sys.platform != "win32":
                enabled = False
                reason = "运行窗口切换仅在 Windows 上可用"
            favorite_type = "skill" if feature.skill_id else "command"
            favorite_target = feature.skill_id or feature.command_id
            favorite = self.store.favorite_for_target(favorite_type, str(favorite_target))
            if favorite is not None:
                used_favorite_ids.add(int(favorite["favorite_id"]))
            feature_commands.append(QuickCommand(
                command_id=feature.command_id,
                name=feature.name,
                purpose=feature.purpose,
                module=feature.module,
                aliases=feature.aliases,
                action=feature.action,
                required_skill=feature.skill_id,
                enabled=enabled,
                unavailable_reason=reason,
                favorite_type=favorite_type,
                favorite_target_id=str(favorite_target),
                favorite_id=int(favorite["favorite_id"]) if favorite else None,
                favorite_enabled=bool(favorite["enabled"]) if favorite else False,
                favorite_order=int(favorite["sort_order"]) if favorite else None,
            ))

        for row in self.store.quick_command_application_targets(
            pinned_target_ids=pinned_target_ids["application"], limit=MAX_COMMANDS,
        ):
            target_id = str(int(row["id"]))
            favorite = joined_favorite(row)
            if favorite is not None:
                used_favorite_ids.add(int(favorite["favorite_id"]))
            app_enabled = bool(row["enabled"])
            app_granted = self.store.has_permission_grant(
                "app.launch", "application.launch", int(target_id),
            )
            skill = registered_skills.get("app.launch")
            skill_enabled = bool(skill and skill.enabled)
            enabled = app_enabled and app_granted and skill_enabled and (favorite is None or bool(favorite["enabled"]))
            reason = ("应用登记已停用" if not app_enabled else
                      "该应用的启动授权已撤销" if not app_granted else
                      "启动技能已停用" if not skill_enabled else
                      "此快捷收藏已停用" if favorite is not None and not bool(favorite["enabled"])
                      else "")
            target_groups[0].append(QuickCommand(
                command_id=(f"favorite:{int(favorite['favorite_id'])}" if favorite else f"application:{target_id}"),
                name=str(row["display_name"]),
                purpose="预览并请求启动此登记应用；执行前重新校验一次性授权。",
                module="已登记应用",
                aliases=("启动", "应用", "程序"),
                action="application",
                required_skill="app.launch",
                target_type="application",
                target_id=target_id,
                enabled=enabled,
                unavailable_reason=reason,
                favorite_type="application",
                favorite_target_id=target_id,
                favorite_id=int(favorite["favorite_id"]) if favorite else None,
                favorite_enabled=bool(favorite["enabled"]) if favorite else False,
                favorite_order=int(favorite["sort_order"]) if favorite else None,
            ))

        for directory in self.store.quick_command_file_directories(
            pinned_target_ids=pinned_target_ids["directory"], limit=MAX_COMMANDS,
        ):
            target_id = str(int(directory["id"]))
            favorite = joined_favorite(directory)
            if favorite is not None:
                used_favorite_ids.add(int(favorite["favorite_id"]))
            grants = directory.get("grants", [])
            open_grant = next((grant for grant in grants
                               if grant["skill_id"] == "filesystem.open_directory"
                               and grant["permission"] == "filesystem.open_directory"), None)
            if open_grant is None and favorite is None:
                continue
            directory_enabled = bool(directory["enabled"] and open_grant and open_grant["enabled"])
            skill = registered_skills.get("filesystem.open_directory")
            skill_enabled = bool(skill and skill.enabled)
            enabled = directory_enabled and skill_enabled and (favorite is None or bool(favorite["enabled"]))
            reason = ("目录未登记打开权限或已停用" if not directory_enabled else
                      "打开目录技能已停用" if not skill_enabled else
                      "此快捷收藏已停用" if favorite is not None and not bool(favorite["enabled"])
                      else "")
            path = str(directory["display_path"])
            name = path.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1] or path
            target_groups[1].append(QuickCommand(
                command_id=(f"favorite:{int(favorite['favorite_id'])}" if favorite else f"directory:{target_id}"),
                name=name,
                purpose="按次确认后通过 Windows 打开此授权目录。",
                module="已授权目录",
                aliases=("打开", "文件夹", "目录"),
                action="directory",
                required_skill="filesystem.open_directory",
                target_type="directory",
                target_id=target_id,
                enabled=enabled,
                unavailable_reason=reason,
                favorite_type="directory",
                favorite_target_id=target_id,
                favorite_id=int(favorite["favorite_id"]) if favorite else None,
                favorite_enabled=bool(favorite["enabled"]) if favorite else False,
                favorite_order=int(favorite["sort_order"]) if favorite else None,
            ))

        for row in self.store.quick_command_workspaces(
            pinned_target_ids=pinned_target_ids["workspace"], limit=MAX_COMMANDS,
        ):
            target_id = str(row["workspace_id"])
            favorite = joined_favorite(row)
            if favorite is not None:
                used_favorite_ids.add(int(favorite["favorite_id"]))
            skill = registered_skills.get("workspace.launch")
            skill_enabled = bool(skill and skill.enabled)
            workspace_enabled = bool(row["enabled"])
            workspace_items = self.store.workspace_items(target_id)
            targets_authorized = bool(workspace_items)
            for target in workspace_items:
                if target["target_type"] == "application":
                    target_id_int = int(target["target_id"])
                    application = self.store.get_application_target(target_id_int)
                    targets_authorized = bool(
                        targets_authorized and application is not None and application["enabled"]
                        and self.store.has_permission_grant(
                            "app.launch", "application.launch", target_id_int,
                        )
                    )
                else:
                    directory_id_int = int(target["target_id"])
                    directory = self.store.get_file_directory(directory_id_int)
                    grant = self.store.file_directory_grant(
                        directory_id_int, "filesystem.open_directory", "filesystem.open_directory",
                    )
                    targets_authorized = bool(
                        targets_authorized and directory is not None and directory["enabled"]
                        and grant is not None and grant["enabled"]
                    )
            enabled = (workspace_enabled and targets_authorized and skill_enabled
                       and (favorite is None or bool(favorite["enabled"])))
            reason = ("工作空间已停用" if not workspace_enabled else
                      "工作空间没有可执行项目" if not workspace_items else
                      "工作空间中的目标授权需要检查" if not targets_authorized else
                      "工作空间技能已停用" if not skill_enabled else
                      "此快捷收藏已停用" if favorite is not None and not bool(favorite["enabled"])
                      else "")
            target_count = len(workspace_items)
            target_groups[2].append(QuickCommand(
                command_id=(f"favorite:{int(favorite['favorite_id'])}" if favorite else f"workspace:{target_id}"),
                name=str(row["name"]),
                purpose=f"打开 {target_count} 项的完整计划预览；不会跳过逐项权限检查。",
                module="工作空间",
                aliases=("启动工作空间", "场景", "启动计划"),
                action="workspace",
                required_skill="workspace.launch",
                target_type="workspace",
                target_id=target_id,
                enabled=enabled,
                unavailable_reason=reason,
                favorite_type="workspace",
                favorite_target_id=target_id,
                favorite_id=int(favorite["favorite_id"]) if favorite else None,
                favorite_enabled=bool(favorite["enabled"]) if favorite else False,
                favorite_order=int(favorite["sort_order"]) if favorite else None,
                target_version=int(row["version"]),
            ))

        workflow_rows = self.store.quick_command_workflows(limit=MAX_COMMANDS + 1)
        workflow_truncated = len(workflow_rows) > MAX_COMMANDS
        for row in workflow_rows[:MAX_COMMANDS]:
            workflow_id = str(row["workflow_id"])
            registered = registered_skills.get("workflow.engine")
            skill_enabled = bool(registered and registered.enabled)
            version_authorized = bool(
                row["enabled"] and row["authorized_version"] is not None
                and int(row["authorized_version"]) == int(row["version"])
            )
            enabled = skill_enabled and version_authorized
            reason = (
                "工作流技能已停用" if not skill_enabled else
                "工作流已停用或当前定义版本未授权" if not version_authorized else ""
            )
            target_groups[3].append(QuickCommand(
                command_id=f"workflow:{workflow_id}",
                name=str(row["name"]),
                purpose="查看工作流定义与版本；启动必须再次确认完整步骤计划。",
                module="已登记工作流",
                aliases=("工作流", "查看工作流", "启动工作流"),
                action="workflow_target",
                required_skill="workflow.engine",
                target_type="workflow",
                target_id=workflow_id,
                enabled=enabled,
                unavailable_reason=reason,
                target_version=int(row["version"]),
            ))

        stale_favorites: list[QuickCommand] = []
        for favorite in favorites:
            favorite_id = int(favorite["favorite_id"])
            if favorite_id in used_favorite_ids:
                continue
            target_type = str(favorite["target_type"])
            target_id = str(favorite["target_id"])
            if target_type == "skill" and target_id in _SKILL_FEATURE_BY_ID:
                # Known skill favorites are represented by their audited feature row.
                continue
            if target_type == "command" and target_id in _FEATURE_BY_ID:
                # Known navigation favorites are represented by their audited feature row.
                continue
            stale_favorites.append(QuickCommand(
                command_id=f"favorite:{favorite_id}",
                name=str(favorite["label"]),
                purpose="此收藏目标已不存在或不再属于当前审核的内置功能。",
                module="常用入口",
                aliases=(),
                action="stale_favorite",
                target_type=target_type,
                target_id=target_id,
                enabled=False,
                unavailable_reason="收藏目标已失效；请在常用入口管理中检查。",
                favorite_type=target_type,
                favorite_target_id=target_id,
                favorite_id=favorite_id,
                favorite_enabled=bool(favorite["enabled"]),
                favorite_order=int(favorite["sort_order"]),
            ))

        # Select favorites across all target classes in the user's global sort
        # order. SQLite supplies at most 512 favorite rows before the target
        # queries fill their remaining bounded slots, so alphabetical target
        # limits cannot hide an earlier favorite.
        favorite_commands = [
            command for command in feature_commands if command.favorite_id is not None
        ]
        favorite_commands.extend(
            command for group in target_groups for command in group
            if command.favorite_id is not None
        )
        favorite_commands.extend(stale_favorites)
        favorite_commands.sort(key=lambda command: (
            command.favorite_order if command.favorite_order is not None else 1_000_000,
            command.favorite_id if command.favorite_id is not None else 1_000_000,
            command.command_id,
        ))
        unique_favorites: list[QuickCommand] = []
        seen_favorites: set[int] = set()
        for command in favorite_commands:
            favorite_id = command.favorite_id
            if favorite_id is None or favorite_id in seen_favorites:
                continue
            seen_favorites.add(favorite_id)
            unique_favorites.append(command)

        total_favorites = self.store.favorite_count()
        omitted_favorites = max(
            0, total_favorites - min(len(unique_favorites), MAX_COMMANDS),
        )
        notices: list[str] = []
        if omitted_favorites:
            notices.append(
                f"目录容量限制：收藏共 {total_favorites} 项，本次优先显示按收藏顺序排列的前 "
                f"{MAX_COMMANDS} 项，另有 {omitted_favorites} 项未进入快照；"
                "请在常用入口中减少收藏后刷新查看。"
            )
        if workflow_truncated:
            notices.append(f"工作流目标超过 {MAX_COMMANDS} 项；当前目录只包含按名称排序的前 {MAX_COMMANDS} 项。")
        self.catalog_notice = "；".join(notices)

        result = unique_favorites[:MAX_COMMANDS]
        included_ids = {command.command_id for command in result}

        # Preserve the full static feature index when capacity remains, then
        # interleave only non-favorite dynamic targets as before.
        for command in feature_commands:
            if (len(result) >= MAX_COMMANDS):
                break
            if command.favorite_id is None and command.command_id not in included_ids:
                result.append(command)
                included_ids.add(command.command_id)

        non_favorite_groups = [
            [command for command in group if command.favorite_id is None]
            for group in target_groups
        ]
        offsets = [0] * len(non_favorite_groups)
        while len(result) < MAX_COMMANDS and any(
            offsets[index] < len(non_favorite_groups[index])
            for index in range(len(non_favorite_groups))
        ):
            for index, group in enumerate(non_favorite_groups):
                if offsets[index] < len(group) and len(result) < MAX_COMMANDS:
                    command = group[offsets[index]]
                    offsets[index] += 1
                    if command.command_id not in included_ids:
                        result.append(command)
                        included_ids.add(command.command_id)

        return tuple(result[:MAX_COMMANDS])


class QuickCommandService:
    """Deterministic search and pin management over one bounded local snapshot."""

    def __init__(self, tasks: TaskService, providers: tuple[CommandProvider, ...] | None = None) -> None:
        self.tasks = tasks
        self.store = tasks.store
        # Provider discovery is deliberately static: only reviewed built-ins are loaded.
        self.providers: tuple[CommandProvider, ...] = (
            providers if providers is not None else (BuiltinCommandProvider(tasks),)
        )
        self.workspaces = WorkspaceService(tasks)
        self._commands: tuple[QuickCommand, ...] = ()
        self.catalog_notice = ""
        self.last_search_intent: str | None = None
        self.refresh()

    def refresh(self) -> tuple[QuickCommand, ...]:
        rows: list[QuickCommand] = []
        seen: set[str] = set()
        self.catalog_notice = ""
        for provider in self.providers:
            for command in provider.commands():
                if command.command_id in seen:
                    continue
                seen.add(command.command_id)
                rows.append(command)
                if len(rows) >= MAX_COMMANDS:
                    break
            notice = getattr(provider, "catalog_notice", "")
            if notice and not self.catalog_notice:
                self.catalog_notice = str(notice)
            if len(rows) >= MAX_COMMANDS:
                break
        self._commands = tuple(rows[:MAX_COMMANDS])
        return self._commands

    def commands(self) -> tuple[QuickCommand, ...]:
        return self._commands

    def get(self, command_id: str, *, refresh: bool = False) -> QuickCommand | None:
        route = _split_route_command_id(command_id)
        if route is not None:
            intent, base_id = route
            previous = next((item for item in self._commands if item.command_id == base_id), None)
            if refresh:
                self.refresh()
            command = next((item for item in self._commands if item.command_id == base_id), None)
            expected_target = "workspace" if intent == "prepare_workspace" else "workflow"
            if (previous is None or command is None or command.target_type != expected_target
                    or previous.target_version != command.target_version
                    or previous.enabled != command.enabled
                    or previous.unavailable_reason != command.unavailable_reason):
                return None
            return replace(
                command, command_id=command_id, action=intent, route_intent=intent,
            )
        if refresh:
            self.refresh()
        return next((item for item in self._commands if item.command_id == command_id), None)

    def for_favorite(self, target_type: str, target_id: str) -> QuickCommand | None:
        self.refresh()
        expected_id = (f"skill.{target_id}" if target_type == "skill"
                       else target_id if target_type == "command" else "")
        return self.get(expected_id)

    def search(self, query: str) -> tuple[QuickCommand, ...]:
        self.last_search_intent = None
        normalized = _normalize(query)
        if not normalized:
            rows = sorted(self._commands, key=lambda item: (
                0 if item.pinned else 1,
                item.favorite_order if item.pinned and item.favorite_order is not None else 1_000_000,
                0 if item.action not in {"application", "directory", "workspace", "stale_favorite"} else 1,
                _normalize(item.name), item.command_id,
            ))
            return tuple(rows[:MAX_RESULTS])

        phrase = self._route_phrase(normalized)
        if phrase is not None:
            intent, target_query, explicit_workflow = phrase
            if intent == "open_feature":
                # Strip only this reviewed deterministic prefix, then retain
                # ordinary catalog matching and original action routing.
                normalized = target_query
                self.last_search_intent = intent
            else:
                terms = tuple(term for term in target_query.split() if term)
                candidate_action = "workspace" if intent == "prepare_workspace" else "workflow_target"
                candidates = []
                for item in self._commands:
                    if item.action != candidate_action or not item.target_id:
                        continue
                    name = _normalize(item.name)
                    if not terms or not all(term in name for term in terms):
                        continue
                    exact = 0 if name == target_query else 1
                    starts = 0 if name.startswith(target_query) else 1
                    candidates.append(((exact, starts, len(name), name, item.command_id), item))
                candidates.sort(key=lambda entry: entry[0])
                if candidates or intent == "prepare_workspace" or explicit_workflow:
                    self.last_search_intent = intent
                    return tuple(
                        replace(
                            item,
                            command_id=_route_command_id(intent, item.command_id),
                            action=intent,
                            route_intent=intent,
                            purpose=(
                                "已匹配此工作空间；选择后进入现有完整逐项计划预览，需再次确认才会执行。"
                                if intent == "prepare_workspace" else
                                "已匹配此工作流；选择后进入现有版本与步骤界面，启动仍需用户确认。"
                            ),
                        )
                        for _, item in candidates[:MAX_RESULTS]
                    )

        terms = tuple(term for term in normalized.split() if term)
        scored: list[tuple[tuple[int, int, int, int, str], QuickCommand]] = []
        for item in self._commands:
            fields = (_normalize(item.name), *(_normalize(alias) for alias in item.aliases),
                      _normalize(item.module), _normalize(item.purpose), _normalize(item.command_id))
            joined = " ".join(fields)
            if not all(term in joined for term in terms):
                continue
            name = fields[0]
            exact = 0 if normalized == name else 1 if normalized in fields[1:] else 2
            starts = 0 if name.startswith(normalized) else 1
            name_match = 0 if normalized in name else 1
            pin_order = item.favorite_order if item.pinned and item.favorite_order is not None else 1_000_000
            scored.append(((exact, starts, name_match, pin_order, item.command_id), item))
        scored.sort(key=lambda pair: pair[0])
        return tuple(item for _, item in scored[:MAX_RESULTS])

    @staticmethod
    def _route_phrase(normalized: str) -> tuple[str, str, bool] | None:
        """Parse only the small reviewed Chinese intent grammar."""
        prefixes = (
            ("准备", "prepare_workspace"),
            ("查看", "view_workflow"),
            ("启动", "start_workflow"),
            ("打开", "open_feature"),
        )
        for prefix, intent in prefixes:
            if not normalized.startswith(prefix):
                continue
            suffix = normalized[len(prefix):].strip()
            if not suffix:
                return None
            if intent == "prepare_workspace":
                return intent, suffix, False
            if intent == "open_feature":
                return intent, suffix, False
            explicit_workflow = "工作流" in suffix or "workflow" in suffix
            # Preserve existing general searches such as “查看 CPU 趋势”. A
            # phrase is treated as a workflow route only when it matches a
            # registered target or explicitly names a workflow.
            target_query = suffix
            for marker in ("工作流", "workflow"):
                if target_query.startswith(marker):
                    target_query = target_query[len(marker):].strip()
                    break
            if not target_query:
                return None
            return intent, target_query, explicit_workflow
        return None

    def toggle_pin(self, command_id: str) -> None:
        command = self.get(command_id, refresh=True)
        if command is None or not command.favorite_type or command.favorite_target_id is None:
            raise ValueError("快速入口已变化，无法收藏")
        row = self.store.connection.execute(
            "SELECT favorite_id, enabled FROM favorites WHERE target_type = ? AND target_id = ?",
            (command.favorite_type, command.favorite_target_id),
        ).fetchone()
        if row is None:
            self.workspaces.add_favorite(command.favorite_type, command.favorite_target_id)
        elif bool(row["enabled"]):
            self.workspaces.delete_favorite(int(row["favorite_id"]))
        else:
            self.workspaces.set_favorite_enabled(int(row["favorite_id"]), True)
        self.refresh()

    def move_pin(self, command_id: str, delta: int) -> None:
        command = self.get(command_id, refresh=True)
        if command is None or command.favorite_id is None or not command.favorite_enabled:
            raise ValueError("请先选择一个已启用的收藏入口")
        rows = self.store.favorites()
        ids = [int(row["favorite_id"]) for row in rows]
        current = ids.index(command.favorite_id)
        destination = current + (-1 if delta < 0 else 1)
        if not 0 <= destination < len(ids):
            return
        ids[current], ids[destination] = ids[destination], ids[current]
        self.workspaces.reorder_favorites(ids)
        self.refresh()

    def clear(self) -> None:
        """Drop the window-lifetime catalog snapshot after its surface closes."""
        self._commands = ()
        self.catalog_notice = ""
