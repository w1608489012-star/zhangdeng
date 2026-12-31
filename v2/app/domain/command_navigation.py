"""Safe V1 command-catalog adapter for V2 workspace-configuration navigation."""

from __future__ import annotations

from dataclasses import dataclass
import threading
from super_brain.quick_commands import MAX_RESULTS, QuickCommand, QuickCommandService

from domain.workspace_core import WorkspaceEditor, WorkspaceRepository


@dataclass(frozen=True)
class CommandSearchResult:
    command_id: str
    name: str
    module: str
    purpose: str
    action: str
    target_type: str | None
    target_id: str | None
    workspace_id: str | None
    workspace_id_short: str
    version: int | None
    catalog_enabled: bool
    unavailable_reason: str
    route_intent: str | None
    pinned: bool
    feature_route: str | None = None
    feature_section: str | None = None

    @property
    def is_workspace(self) -> bool:
        return self.target_type == "workspace" and self.workspace_id is not None

    def to_dict(self) -> dict[str, object]:
        if self.is_workspace:
            if self.catalog_enabled:
                availability = "目录当前可用；这里只查看配置，不会执行。"
            else:
                reason = _safe_text(self.unavailable_reason) or "当前目录不允许启动"
                availability = f"不可启动：{reason}；仍可复核后只读查看配置。"
            if self.route_intent == "prepare_workspace":
                availability += " “准备”只用于定位配置，不代表授权执行。"
        elif self.catalog_enabled:
            if self.target_type == "ui_feature":
                detail = _safe_text(self.purpose)
                availability = (
                    "已登记页面入口；这里只执行导航，具体功能状态、权限和确认要求以目标页面为准。"
                    + (f" {detail}" if detail else "")
                )
            elif self.target_type in {"application", "directory", "workflow"}:
                availability = "对象身份将在页面内再次核验；这里只导航和定位，不执行。"
            else:
                availability = "当前未接入此功能，不会执行。"
        else:
            reason = _safe_text(self.unavailable_reason) or "目录状态受限"
            if self.target_type in {"application", "directory", "workflow"}:
                availability = f"当前受限：{reason}；仍可打开详情复核，不执行。"
            else:
                availability = f"当前受限：{reason}；不会执行。"
        return {
            "command_id": self.command_id,
            "name": self.name,
            "module": self.module,
            "purpose": self.purpose,
            "action": self.action,
            "target_type": self.target_type or "",
            "target_id": self.target_id or "",
            "workspace_id_short": self.workspace_id_short,
            "version": self.version or 0,
            "catalog_enabled": self.catalog_enabled,
            "unavailable_reason": _safe_text(self.unavailable_reason),
            "route_intent": self.route_intent or "",
            "pinned": self.pinned,
            "is_workspace": self.is_workspace,
            "availability": availability,
            "selection_label": (
                "查看配置" if self.is_workspace else
                "打开分类" if self.target_type == "ui_feature" and self.feature_section else
                "定位页面" if self.target_type == "ui_feature" else
                "当前不可用"
            ),
            "feature_route": self.feature_route or "",
            "feature_section": self.feature_section or "",
        }


@dataclass(frozen=True)
class NavigationDecision:
    navigated: bool
    workspace_id: str = ""
    message: str = ""


_DYNAMIC_TARGET_ROUTES = {
    "application": "workspace",
    "directory": "files",
    "workflow": "workflow-center",
}

_DYNAMIC_TARGET_LABELS = {
    "application": "工作空间",
    "directory": "文件工具",
    "workflow": "工作流中心",
}


def _safe_text(value: object) -> str:
    """Drop path-like prefixes from catalog display fields before QML exposure."""
    text = str(value or "").strip()
    if "/" in text or "\\" in text:
        text = text.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
    return text


class CommandNavigation:
    """Search V1's in-memory catalog and route only freshly checked workspaces."""

    def __init__(
        self,
        commands: QuickCommandService,
        repository: WorkspaceRepository,
        editor: WorkspaceEditor,
        workspace_coordinator=None,
    ):
        if commands.store is not repository.store:
            raise ValueError("QuickCommandService and WorkspaceRepository must share LocalStore")
        if getattr(repository.workspace_service, "tasks", None) is not commands.tasks:
            raise ValueError("QuickCommandService and WorkspaceService must share TaskService")
        if editor.repository is not repository:
            raise ValueError("WorkspaceEditor must use the same WorkspaceRepository")
        if workspace_coordinator is not None and workspace_coordinator.editor is not editor:
            raise ValueError("CommandNavigation and WorkspaceCoordinator must share WorkspaceEditor")
        self.commands = commands
        self.repository = repository
        self.editor = editor
        self.workspace_coordinator = workspace_coordinator
        self._owner_thread = threading.get_ident()
        self.query = ""
        self.results: tuple[CommandSearchResult, ...] = ()
        self.selected_command_id: str | None = None
        self.selected_index = -1
        self.selected_workspace_id: str | None = None
        self.source_route = "home"
        self.status = "输入关键词，在已审核的本地命令目录中查找。"
        self.catalog_notice = ""

    def _assert_owner_thread(self) -> None:
        if threading.get_ident() != self._owner_thread:
            raise RuntimeError("本地命令目录和工作空间 SQLite 仅能由创建它的界面线程访问。")

    @staticmethod
    def _map_command(command: QuickCommand) -> CommandSearchResult:
        feature_route = None
        feature_section = None
        if command.action == "ui_feature" and command.target_id is not None:
            from domain.ui_feature_commands import ui_feature_by_id
            feature = ui_feature_by_id(str(command.target_id))
            if feature is None:
                raise ValueError("功能目录入口已失效")
            feature_route = str(feature["route"])
            feature_section = str(feature.get("section") or feature.get("settingsCategory") or "")
        workspace_id = (
            str(command.target_id)
            if command.target_type == "workspace" and command.target_id is not None
            else None
        )
        short_id = workspace_id[:8] if workspace_id else ""
        route_intent = command.route_intent
        if workspace_id is not None:
            purpose = (
                "此入口只定位配置；不会启动计划或执行。"
                if route_intent == "prepare_workspace"
                else "打开配置查看名称、说明和登记状态；不会授权或启动。"
            )
        else:
            purpose = _safe_text(command.purpose)
        return CommandSearchResult(
            command_id=str(command.command_id),
            name=_safe_text(command.name) or "未命名入口",
            module=_safe_text(command.module) or "本地目录",
            purpose=purpose,
            action=str(command.action),
            target_type=command.target_type,
            target_id=_safe_text(command.target_id) if command.target_id is not None else None,
            workspace_id=workspace_id,
            workspace_id_short=short_id,
            version=int(command.target_version) if command.target_version is not None else None,
            catalog_enabled=bool(command.enabled),
            unavailable_reason=_safe_text(command.unavailable_reason),
            route_intent=route_intent,
            pinned=bool(command.pinned),
            feature_route=feature_route,
            feature_section=feature_section,
        )

    @property
    def result_count(self) -> int:
        return len(self.results)

    @property
    def selected_result(self) -> CommandSearchResult | None:
        if 0 <= self.selected_index < len(self.results):
            return self.results[self.selected_index]
        return None

    def _set_selection(self, command_id: str | None, *, preserve_missing: bool = False) -> None:
        self.selected_command_id = command_id
        self.selected_index = next(
            (index for index, item in enumerate(self.results) if item.command_id == command_id),
            -1,
        )
        selected = self.selected_result
        if selected is not None:
            self.selected_workspace_id = selected.workspace_id
        elif not preserve_missing:
            self.selected_command_id = None
            self.selected_workspace_id = None

    def open_palette(self, source_route: str) -> None:
        self._assert_owner_thread()
        if source_route != "workspace" or not self.selected_workspace_id:
            self.source_route = source_route
        try:
            # Refresh the bounded catalog on palette open. Per-keystroke search
            # below is against QuickCommandService's in-memory snapshot only.
            self.commands.refresh()
            self.catalog_notice = str(self.commands.catalog_notice or "")
            self.search(self.query, preserve_missing=True)
            if self.query.strip():
                self.status = "本地审核目录已刷新。 " + self.status
        except Exception:
            self.results = ()
            self.selected_index = -1
            self.status = "本地命令目录暂时不可读取；未访问文件或执行任何命令。"

    def search(self, query: str, *, preserve_missing: bool = False) -> tuple[CommandSearchResult, ...]:
        self._assert_owner_thread()
        previous_id = self.selected_command_id
        self.query = query
        if not query.strip():
            self.results = ()
            self._set_selection(previous_id if preserve_missing else None,
                                preserve_missing=preserve_missing)
            self.status = "输入关键词查找；空查询不会列出或扫描文件。"
            return self.results
        try:
            # QuickCommandService.search performs in-memory matching against
            # its already bounded, reviewed snapshot; it owns aliases/ranking.
            self.results = tuple(
                self._map_command(command) for command in self.commands.search(query)
            )
            self.catalog_notice = str(self.commands.catalog_notice or "")
        except Exception:
            self.results = ()
            self._set_selection(previous_id if preserve_missing else None,
                                preserve_missing=preserve_missing)
            self.status = "搜索失败；本地草稿与工作空间状态未修改。"
            return self.results

        identifiers = {item.command_id for item in self.results}
        if previous_id in identifiers:
            self._set_selection(previous_id)
        elif preserve_missing:
            self._set_selection(previous_id, preserve_missing=True)
        else:
            self._set_selection(None)

        if not self.results:
            self.status = "没有匹配的已审核命令或工作空间。"
        elif self.catalog_notice:
            self.status = f"找到 {len(self.results)} 项。{self.catalog_notice}"
        elif len(self.results) >= MAX_RESULTS:
            self.status = f"显示 {MAX_RESULTS} 项（单次搜索最多显示这些结果）；可能还有更多匹配项。"
        else:
            self.status = f"找到 {len(self.results)} 项；尚未选择，Enter 不会自动选择第一项。"
        return self.results

    def select_index(self, index: int) -> bool:
        self._assert_owner_thread()
        if not 0 <= index < len(self.results):
            return False
        result = self.results[index]
        self._set_selection(result.command_id)
        self.status = (
            f"已选择：{result.name}。按 Enter 确认；本次只定位，不执行命令。"
        )
        return True

    def move_selection(self, offset: int) -> bool:
        self._assert_owner_thread()
        if not self.results:
            self.status = "当前没有结果可选择。"
            return False
        if self.selected_index < 0:
            index = 0 if offset >= 0 else len(self.results) - 1
        else:
            index = max(0, min(len(self.results) - 1, self.selected_index + offset))
        return self.select_index(index)

    def confirm_selection(self) -> NavigationDecision:
        self._assert_owner_thread()
        selected = self.selected_result
        if selected is None:
            self.status = "请先用方向键或鼠标明确选择一项；不会自动选择或执行。"
            return NavigationDecision(False, message=self.status)
        if not selected.is_workspace:
            target_type = str(selected.target_type or "")
            route_label = _DYNAMIC_TARGET_LABELS.get(target_type)
            if route_label is not None:
                latest, reason = self.validate_dynamic_target(selected)
                if latest is None:
                    self.status = reason
                    return NavigationDecision(False, message=self.status)
                message = (
                    f"已核验目录对象身份，可定位到{route_label}页面；"
                    "页面将再次检查目标状态。本次只导航，不执行、不授权。"
                )
                self.status = message
                return NavigationDecision(True, str(latest.target_id or ""), message)
            self.status = "该目录入口暂未开放；没有执行、启动或打开任何内容。"
            return NavigationDecision(False, message=self.status)

        workspace_id = selected.workspace_id or ""
        try:
            latest = self.commands.get(selected.command_id, refresh=True)
            current = self.repository.get_workspace(workspace_id)
        except Exception:
            self.status = "复核工作空间失败；保持当前页面与草稿，没有执行命令。"
            return NavigationDecision(False, message=self.status)

        if current is None:
            message = "该工作空间已删除或不再登记；没有导航到旧结果。"
            self._refresh_results_preserving_selection()
            self.status = message
            return NavigationDecision(False, message=message)

        selected_version = selected.version
        if selected_version is None or current.version != selected_version or (
            latest is not None and latest.target_version != selected_version
        ):
            message = (
                f"工作空间版本已更新（原记录版本 {selected_version or '未知'}，当前为 {current.version}）；"
                "未使用旧结果。请从刷新后的结果重新选择。"
            )
            self._refresh_results_preserving_selection()
            self.status = message
            return NavigationDecision(False, message=message)

        if latest is None or latest.target_type != "workspace" or str(latest.target_id) != workspace_id:
            message = "目录入口已变化或失效；没有导航到旧结果。请重新搜索。"
            self._refresh_results_preserving_selection()
            self.status = message
            return NavigationDecision(False, message=message)

        navigation_succeeded = (
            self.workspace_coordinator.select_workspace(workspace_id)
            if self.workspace_coordinator is not None
            else self.editor.select_workspace(workspace_id)
        )
        if not navigation_succeeded:
            self.status = self.editor.status
            return NavigationDecision(False, message=self.status)

        # The editor reads again during selection. Refuse success if that read
        # no longer matches the snapshot confirmed above, including same-ID
        # selections that were already loaded in the editor.
        if (
            self.editor.selected_workspace_id != workspace_id
            or self.editor.version != current.version
        ):
            message = (
                f"导航确认版本为 v{current.version}，编辑器读取为 "
                f"v{self.editor.version}；版本不一致，未报告导航成功。请重新确认。"
            )
            self._refresh_results_preserving_selection()
            self.status = message
            return NavigationDecision(False, message=message)

        if not current.enabled:
            intent_note = (
                "“准备”意图只定位配置，不申请授权或执行。"
                if selected.route_intent == "prepare_workspace" else ""
            )
            self.status = (
                f"已定位到 v{current.version}；工作空间已停用，只读查看，不能保存或启动。"
                f"{intent_note}"
            )
        elif selected.route_intent == "prepare_workspace":
            reason = _safe_text(latest.unavailable_reason)
            restriction = f"不能启动：{reason}。" if reason else ""
            self.status = (
                f"“准备”意图只定位到 v{current.version} 配置。{restriction}"
                "当前不会生成启动计划、申请许可或执行。"
            )
        elif latest.unavailable_reason:
            reason = _safe_text(latest.unavailable_reason)
            self.status = (
                f"已定位到 v{current.version} 配置。不能启动：{reason}；"
                "当前仅查看配置，不申请许可或执行。"
            )
        else:
            self.status = (
                f"已定位到 v{current.version} 配置；当前仅查看，不会按许可启动。"
            )
        self.editor.status = self.status
        return NavigationDecision(True, workspace_id, self.status)

    def validate_dynamic_target(self, selected: CommandSearchResult):
        """Refresh one exact dynamic identity before handing navigation to QML."""
        self._assert_owner_thread()
        if selected.target_type not in _DYNAMIC_TARGET_ROUTES or not selected.target_id:
            return None, "目标类型不属于已审核的详情定位合同；没有导航或执行。"
        try:
            latest = self.commands.get(selected.command_id, refresh=True)
        except Exception:
            return None, "目标目录暂不可读取；保留当前页面，没有导航或执行。"
        if latest is None:
            return None, "目标已删除、收藏已解除或命令目录已过期；请刷新后重试。"
        if (latest.target_type != selected.target_type
                or str(latest.target_id or "") != str(selected.target_id)
                or latest.action != selected.action
                or (latest.target_version is not None
                    and selected.version != int(latest.target_version))
                or (latest.target_version is None and selected.version is not None)):
            self._refresh_results_preserving_selection()
            return None, "目标身份或版本已变化；已刷新目录，没有使用旧选择。"
        if latest.action == "stale_favorite":
            return None, "收藏目标已失效；请在常用入口中移除或重新添加。"
        if not str(latest.target_id or "").strip():
            return None, "目标身份为空；没有导航或执行。"
        return latest, ""

    def _refresh_results_preserving_selection(self) -> None:
        selected_id = self.selected_command_id
        try:
            self.commands.refresh()
            self.catalog_notice = str(self.commands.catalog_notice or "")
            self.search(self.query, preserve_missing=True)
            self._set_selection(selected_id, preserve_missing=True)
        except Exception:
            self.results = ()
            self.selected_index = -1
            self.selected_command_id = selected_id
