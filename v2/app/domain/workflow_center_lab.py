"""Isolated V1-backed workflow definition editor; never executes a workflow."""

from __future__ import annotations

import copy
import json
import secrets
import time
from pathlib import Path
from typing import Any


class WorkflowCenterError(RuntimeError):
    pass


class WorkflowCenterLabAdapter:
    ALLOWED_STEP_TYPES = {
        "device_status": "设备状态摘要",
        "diagnostic_summary": "本地诊断摘要",
        "execution_summary": "执行记录摘要",
    }
    CROSS_MODULE_STEP_TYPES = {
        "workspace_check": "核对工作空间",
        "authorized_targets_check": "核对目标授权",
        "approval": "等待人工审批",
        "workspace_launch": "按授权启动工作空间",
    }
    MIN_STEPS = 2
    MAX_STEPS = 8
    INTENT_TTL_SECONDS = 300

    def __init__(self, workspace_core, *, clock=time.monotonic, manual_run_enabled: bool = False,
                 cross_module_enabled: bool = False, automation_source_enabled: bool = False):
        if workspace_core is None or not workspace_core.isolated_database_path:
            raise WorkflowCenterError("工作流配置仅能在隔离数据库中使用")
        self.workspace_core = workspace_core
        self.store = workspace_core.tasks.store
        self.tasks = workspace_core.tasks
        self.database_path = Path(workspace_core.isolated_database_path).resolve()
        isolated_root = Path(workspace_core.isolated_root).resolve()
        if not self.database_path.is_relative_to(isolated_root):
            raise WorkflowCenterError("隔离数据库身份校验失败")

        from super_brain.skills import WORKFLOW_ENGINE_SKILL
        from super_brain.workflow import WorkflowService

        manifest = WORKFLOW_ENGINE_SKILL
        self.store.upsert_builtin_skill(
            skill_id=manifest.skill_id, name=manifest.name, version=manifest.version,
            purpose=manifest.purpose, permissions=list(manifest.permissions),
            requires_network=manifest.requires_network, essential=manifest.essential,
            high_resource=manifest.high_resource,
        )
        registered = self.store.get_skill(manifest.skill_id)
        if registered is None or not bool(registered["enabled"]):
            self.store.set_skill_enabled(manifest.skill_id, True)

        self._service = WorkflowService(self.store, self.tasks)
        self._clock = clock
        self._items: list[dict[str, Any]] = []
        self._search_query = ""
        self._category_filter = "all"
        self._selected_id = ""
        self._selected_version = 0
        self._selected: dict[str, Any] | None = None
        self._draft_name = ""
        self._draft_description = ""
        self._draft_steps: list[dict[str, str]] = []
        self._draft_baseline: tuple[Any, ...] | None = None
        self._pending: dict[str, Any] | None = None
        self._unresolved: dict[str, Any] | None = None
        self._manual_run_enabled = bool(manual_run_enabled)
        self._cross_module_enabled = bool(cross_module_enabled and manual_run_enabled)
        if type(automation_source_enabled) is not bool or (automation_source_enabled and not manual_run_enabled):
            raise WorkflowCenterError("自动化来源执行许可必须依赖明确的工作流手动执行许可")
        self._automation_source_enabled = bool(automation_source_enabled)
        self._workspace_execution_adapter = None
        self._launcher_factory = None
        self._pending_approval_snapshot = None
        self._pending_approval_status = "当前没有待处理的工作流审批。"
        self._execution_pending: dict[str, Any] | None = None
        self._execution_unresolved: dict[str, Any] | None = None
        self._runner_busy = False
        self._current_run_id = ""
        self._selected_run_id = ""
        self._selected_run: dict[str, Any] | None = None
        self._selected_run_events: list[dict[str, Any]] = []
        self._run_history: list[dict[str, Any]] = []
        self._status = "隔离工作流配置已连接；新配置默认停用且未经授权。"
        self._list_error = False
        self._closed = False
        self.refresh()

    @classmethod
    def create_isolated(cls, workspace_core, *, manual_run_enabled: bool = False,
                        cross_module_enabled: bool = False,
                        automation_source_enabled: bool = False):
        return cls(workspace_core, manual_run_enabled=manual_run_enabled,
                   cross_module_enabled=cross_module_enabled,
                   automation_source_enabled=automation_source_enabled)

    @property
    def automation_source_enabled(self) -> bool:
        return bool(self._automation_source_enabled and self.manual_run_enabled and not self._closed)

    @property
    def cross_module_enabled(self) -> bool:
        return self._cross_module_enabled and not self._closed

    @property
    def allowed_step_types(self) -> dict[str, str]:
        result = dict(self.ALLOWED_STEP_TYPES)
        if self.cross_module_enabled:
            result.update(self.CROSS_MODULE_STEP_TYPES)
        return result

    def bind_workspace_execution(self, adapter) -> None:
        if not self.cross_module_enabled:
            return
        if (adapter is None or not getattr(adapter, "fixture", None)
                or not adapter.fixture.get("user_selected")
                or getattr(adapter, "user_application_adapter", None) is None):
            self._status = "跨模块工作流未连接持久会话中的用户应用身份门；工作空间步骤保持锁定。"
            return
        self._workspace_execution_adapter = adapter
        self._launcher_factory = adapter.make_workflow_launcher
        self._status = "工作流已接入同一持久隔离会话；工作空间步骤仍需逐项授权及独立审批。"

    @property
    def step_types(self) -> list[dict[str, str]]:
        return [{"type": key, "label": value} for key, value in self.allowed_step_types.items()]

    def _workspace_target_records(self, workspace_id: str) -> tuple[dict[str, Any] | None, str]:
        if not self.cross_module_enabled or self._workspace_execution_adapter is None:
            return None, "本会话未接入受控的用户应用身份核验。"
        try:
            workspace_row = self.store.workspace(str(workspace_id))
            workspace = dict(workspace_row) if workspace_row is not None else None
            if workspace is None or not bool(workspace.get("enabled")):
                return None, "所选工作空间不存在或已停用。"
            items = [dict(item) for item in self.store.workspace_items(str(workspace_id))]
            from super_brain.automation import WorkspaceService
            if not items or len(items) > int(WorkspaceService.MAX_ITEMS):
                return None, "工作空间为空或超出 V1 目标数量限制。"
            app_adapter = self._workspace_execution_adapter.user_application_adapter
            targets = []
            for item in items:
                if str(item.get("target_type")) != "application":
                    return None, "仅允许已登记应用构成的工作空间。"
                target_id = int(item["target_id"])
                app_adapter._assert_registered_target(
                    target_id=target_id, require_authorized=True, verify_content=True,
                )
                target_row = self.store.get_application_target(target_id)
                target = dict(target_row) if target_row is not None else None
                if (target is None or not bool(target["enabled"])
                        or str(target["executable_path"]) != str(app_adapter._record(target_id)["path"])
                        or str(target["canonical_path"]) != str(app_adapter._record(target_id)["canonical"])):
                    return None, "目标登记身份与工作空间事实不一致。"
                grant = self.tasks.permissions.check_application_launch("app.launch", target_id)
                if (str(grant.executable_path) != str(target["executable_path"])
                        or str(grant.canonical_path) != str(target["canonical_path"])):
                    return None, "应用启动权限与登记身份不一致。"
                targets.append({
                    "target_id": target_id,
                    "name": str(target.get("display_name", "已登记应用")),
                    "authorized": True,
                })
            return {
                "workspace_id": str(workspace_id),
                "name": str(workspace.get("name", "未命名工作空间")),
                "version": int(workspace.get("version", 0)),
                "targets": targets,
            }, ""
        except Exception:
            return None, "工作空间身份、应用文件或启动授权无法核验；工作流步骤保持阻断。"

    @property
    def available_workspaces(self) -> list[dict[str, Any]]:
        if not self.cross_module_enabled or self._workspace_execution_adapter is None:
            return []
        try:
            rows = [dict(row) for row in self.store.workspaces(limit=101)]
            if len(rows) > 100:
                self._pending_approval_status = "工作空间数量超出安全展示上限。"
                return []
            result = []
            for row in rows:
                workspace_id = str(row["workspace_id"])
                items = [dict(item) for item in self.store.workspace_items(workspace_id)]
                target_names = []
                available = bool(row.get("enabled")) and bool(items)
                reason = ""
                for item in items:
                    target_row = (self.store.get_application_target(int(item["target_id"]))
                              if str(item.get("target_type")) == "application" else None)
                    target = dict(target_row) if target_row is not None else None
                    if target is None or not bool(target["enabled"]):
                        available = False
                        reason = "含有未启用或非应用目标"
                        break
                    try:
                        grant = self.tasks.permissions.check_application_launch(
                            "app.launch", int(item["target_id"]),
                        )
                        if (str(grant.executable_path) != str(target["executable_path"])
                                or str(grant.canonical_path) != str(target["canonical_path"])):
                            available = False
                            reason = "登记身份与启动权限不一致"
                            break
                    except Exception:
                        available = False
                        reason = "应用启动权限不可用"
                        break
                    target_names.append(str(target.get("display_name", "已登记应用")))
                if not row.get("enabled"):
                    reason = "工作空间已停用"
                result.append({
                    "workspace_id": workspace_id,
                    "label": (str(row.get("name", "未命名工作空间")) + " · v"
                              + str(row.get("version", 0)) + " · #" + workspace_id[:8]),
                    "name": str(row.get("name", "未命名工作空间")),
                    "version": int(row.get("version", 0)),
                    "enabled": bool(row.get("enabled", False)),
                    "available": available,
                    "reason": reason or ("目标与启动权限可用；加入草稿时将重新核验文件身份。" if available
                                          else "没有可用的已授权应用目标"),
                    "targets": target_names,
                })
            return result
        except Exception:
            self._pending_approval_status = "工作空间列表读取失败；没有显示为空。"
            return []

    @property
    def enabled(self) -> bool:
        return not self._closed

    @property
    def manual_run_enabled(self) -> bool:
        return self._manual_run_enabled and not self._closed

    @property
    def status(self) -> str:
        return self._status

    @property
    def unresolved(self) -> bool:
        return (self._unresolved is not None or self._execution_unresolved is not None
                or self._has_unresolved_run())

    @property
    def execution_unresolved(self) -> bool:
        return self._execution_unresolved is not None

    @property
    def execution_preview(self) -> dict[str, Any] | None:
        return copy.deepcopy(self._execution_pending["preview"]) if self._execution_pending else None

    @property
    def has_execution_pending(self) -> bool:
        return self._execution_pending is not None

    @property
    def runner_busy(self) -> bool:
        return self._runner_busy

    @property
    def current_run_id(self) -> str:
        return self._current_run_id

    @property
    def current_run(self) -> dict[str, Any] | None:
        if not self._current_run_id:
            return None
        try:
            return self._service.run(self._current_run_id)
        except Exception:
            return None

    @property
    def selected_run(self) -> dict[str, Any] | None:
        return copy.deepcopy(self._selected_run)

    @property
    def selected_run_events(self) -> list[dict[str, Any]]:
        return copy.deepcopy(self._selected_run_events)

    @property
    def run_history(self) -> list[dict[str, Any]]:
        return copy.deepcopy(self._run_history)

    @property
    def can_resume_approved_run(self) -> bool:
        if (not self.cross_module_enabled or not self._launcher_factory or self._runner_busy
                or self.unresolved or not self._current_run_id):
            return False
        try:
            run = self._service.run(self._current_run_id)
            events = self._service.events(self._current_run_id)
            return bool(run and run.get("state") == "queued" and events
                        and str(events[-1].get("event_name")) == "approval_approved")
        except Exception:
            return False

    @property
    def has_active_run(self) -> bool:
        if self._runner_busy:
            return True
        try:
            return bool(self.store.connection.execute(
                "SELECT 1 FROM workflow_runs WHERE state IN ('queued','running','awaiting_approval') LIMIT 1"
            ).fetchone())
        except Exception:
            return True

    def _has_unresolved_run(self) -> bool:
        try:
            return bool(self.store.connection.execute(
                "SELECT 1 FROM workflow_runs WHERE state IN ('unknown','needs_review') LIMIT 1"
            ).fetchone())
        except Exception:
            return True

    @property
    def display_state(self) -> str:
        return self.display_run_state(self._current_run_id) if self._current_run_id else "not_started"

    @property
    def dirty(self) -> bool:
        if self._draft_baseline is None:
            return bool(self._draft_name or self._draft_description or self._draft_steps)
        return self._draft_tuple() != self._draft_baseline

    @property
    def selected_workflow_id(self) -> str:
        return self._selected_id

    @property
    def selected_version(self) -> int:
        return self._selected_version

    @property
    def draft_name(self) -> str:
        return self._draft_name

    @property
    def draft_description(self) -> str:
        return self._draft_description

    @property
    def draft_steps(self) -> list[dict[str, str]]:
        return copy.deepcopy(self._draft_steps)

    @property
    def selected_detail(self) -> dict[str, Any] | None:
        if self._selected is None:
            return None
        return self._public_item(self._selected)

    @property
    def preview(self) -> dict[str, Any] | None:
        if self._pending is None:
            return None
        return copy.deepcopy(self._pending["preview"])

    @property
    def has_pending(self) -> bool:
        return self._pending is not None

    @property
    def close_prompt(self) -> str:
        if self.unresolved:
            return "工作流写入结果尚未核验；请先只读复核，临时数据库保持打开。"
        if self._runner_busy:
            return "工作流运行仍在进行；请等待 V1 运行器安全结束后再关闭。"
        if self.has_active_run:
            return "存在尚未终止的工作流运行；请查看状态并明确取消或等待结束。"
        if self._execution_pending is not None:
            return "存在待确认的授权或运行预览；请返回并明确取消或完成确认。"
        if self._pending is not None:
            return "存在待确认的工作流预览；请返回预览并明确取消或完成确认。"
        if self.dirty:
            return "工作流草稿尚未保存；请选择继续编辑，或明确放弃草稿。"
        return "工作流状态已核验，可以安全关闭。"

    def list_items(self) -> list[dict[str, Any]]:
        items = [self._public_item(row) for row in self._items]
        query = self._search_query.casefold()
        category = self._category_filter
        result = []
        for item in items:
            haystack = " ".join((item["name"], item["description"],
                                 item["step_summary"], item["category_label"])).casefold()
            if query and query not in haystack:
                continue
            if category != "all" and item["category"] != category:
                continue
            result.append(item)
        return result

    def set_search_query(self, value: str) -> bool:
        query = str(value or "")
        if len(query) > 120 or "\x00" in query:
            self._status = "工作流搜索条件无效；请使用不超过 120 个字符的文字。"
            return False
        self._search_query = query.strip()
        return True

    def set_category_filter(self, value: str) -> bool:
        category = str(value or "")
        if category not in {"all", "local", "workspace", "combined"}:
            self._status = "工作流分类无效；列表保持原样。"
            return False
        self._category_filter = category
        return True

    def _public_item(self, row: dict[str, Any]) -> dict[str, Any]:
        definition = row.get("definition") or {"steps": []}
        steps = definition.get("steps", []) if isinstance(definition, dict) else []
        step_types = {str(step.get("type")) for step in steps if isinstance(step, dict)}
        has_workspace = bool(step_types & set(self.CROSS_MODULE_STEP_TYPES))
        has_local = bool(step_types & set(self.ALLOWED_STEP_TYPES))
        category = "combined" if has_workspace and has_local else ("workspace" if has_workspace else "local")
        return {
            "workflow_id": str(row["workflow_id"]), "name": str(row.get("name", "")),
            "description": str(row.get("description", "")),
            "version": int(row.get("version", 0)), "enabled": bool(row.get("enabled", False)),
            "authorized": row.get("authorized_version") is not None,
            "deleted": row.get("deleted_at_utc") is not None,
            "step_summary": "、".join(self.ALLOWED_STEP_TYPES.get(step.get("type"), "不可编辑步骤")
                                     for step in steps if isinstance(step, dict)),
            "step_count": len(steps),
            "category": category,
            "category_label": {"local": "本地摘要", "workspace": "工作空间审批", "combined": "跨模块"}[category],
            "supported": all(isinstance(step, dict) and step.get("type") in self.allowed_step_types
                             and set(step) == {"id", "type"} for step in steps),
        }

    def refresh(self) -> bool:
        if self._closed:
            self._status = "工作流资源已关闭。"
            return False
        try:
            rows = self._service.list_workflows(limit=100)
            total = int(self.store.connection.execute("SELECT COUNT(*) FROM workflows WHERE deleted_at_utc IS NULL").fetchone()[0])
            if total > 100:
                self._list_error = True
                self._status = "工作流配置超过安全显示上限，列表不完整；请先缩小数据范围。"
                return False
        except Exception:
            self._list_error = True
            self._status = "工作流配置读取失败；列表状态未知，不能视为空列表。"
            return False
        self._list_error = False
        self._items = rows
        if self._selected_id:
            current = next((row for row in rows if str(row["workflow_id"]) == self._selected_id), None)
            if current is None:
                self._selected_id = ""
                self._selected_version = 0
                self._selected = None
                self._clear_draft()
            elif not self.dirty:
                self._load_selected(current)
        if self._unresolved is None:
            self._status = f"已读取 {len(rows)} 条隔离工作流配置；全部保持停用。"
        return True

    def select_workflow(self, workflow_id: str) -> bool:
        if self._closed or self.unresolved or self._pending is not None:
            self._status = "当前操作尚未完成，不能切换工作流。"
            return False
        if self.dirty:
            self._status = "草稿尚未保存；请先取消草稿或完成保存预览。"
            return False
        try:
            row = self._service.get_workflow(str(workflow_id))
        except Exception:
            self._status = "工作流详情读取失败；当前选择保持不变。"
            return False
        if row is None:
            self._status = "工作流已不存在或已删除，请刷新列表。"
            return False
        if bool(row.get("enabled")) or row.get("authorized_version") is not None:
            self._status = "所选配置意外处于启用或授权状态；为保护隔离边界，已阻止编辑。"
            return False
        self._load_selected(row)
        self._status = "已载入已保存的停用配置，可继续编辑并另存为新版本。"
        return True

    def begin_copy_selected(self) -> bool:
        if (self._closed or self.unresolved or self._pending is not None
                or self._execution_pending is not None or self.dirty or self._list_error
                or self._selected is None or not self._selected_id):
            self._status = "请先选择未修改且状态已核验的工作流，再创建副本草稿。"
            return False
        try:
            source = self._service.get_workflow(self._selected_id)
        except Exception:
            self._status = "复制前读取失败；没有创建草稿或写入。"
            return False
        if (source is None or str(source.get("workflow_id")) != self._selected_id
                or int(source.get("version", 0)) != self._selected_version
                or self._row_signature(source) != self._row_signature(self._selected)
                or bool(source.get("enabled")) or source.get("authorized_version") is not None):
            self._status = "源工作流身份、版本或授权状态已变化；没有创建副本。"
            return False
        steps = source.get("definition", {}).get("steps", [])
        if (not isinstance(steps, list) or not all(isinstance(step, dict) for step in steps)
                or any(step.get("type") not in self.allowed_step_types for step in steps)):
            self._status = "源工作流包含当前会话不支持的步骤；没有创建副本。"
            return False
        if not self.begin_new():
            return False
        suffix = "（副本）"
        original_name = str(source.get("name", ""))
        self._draft_name = original_name[:max(0, 100 - len(suffix))] + suffix
        self._draft_description = str(source.get("description", ""))
        self._draft_steps = []
        for index, step in enumerate(copy.deepcopy(steps), start=1):
            cloned = dict(step)
            cloned["id"] = f"copy_step_{index:02d}"
            self._draft_steps.append(cloned)
        self._selected = None
        self._selected_id = ""
        self._selected_version = 0
        self._draft_baseline = None
        self._status = "副本草稿已建立；源配置未更改，确认保存预览前不会写入新配置。"
        return True

    def _load_selected(self, row: dict[str, Any]) -> None:
        self._selected = copy.deepcopy(row)
        self._selected_id = str(row["workflow_id"])
        self._selected_version = int(row["version"])
        definition = row.get("definition") or {}
        self._draft_name = str(row.get("name", ""))
        self._draft_description = str(row.get("description", ""))
        self._draft_steps = copy.deepcopy(definition.get("steps", []))
        self._draft_baseline = self._draft_tuple()

    def begin_new(self) -> bool:
        if self._closed or self.unresolved or self._pending is not None or self.dirty:
            self._status = "当前草稿或未决操作需要先处理。"
            return False
        self._selected = None
        self._selected_id = ""
        self._selected_version = 0
        self._draft_name = ""
        self._draft_description = ""
        self._draft_steps = [
            {"id": "step_01", "type": "device_status"},
            {"id": "step_02", "type": "diagnostic_summary"},
        ]
        self._draft_baseline = None
        self._status = "新建草稿已建立；校验和预览不会写入数据库。"
        return True

    def set_draft_name(self, value: str) -> None:
        self._draft_name = str(value)

    def set_draft_description(self, value: str) -> None:
        self._draft_description = str(value)

    def add_draft_step(self, step_type: str) -> bool:
        if step_type not in self.allowed_step_types or len(self._draft_steps) >= self.MAX_STEPS:
            self._status = "步骤类型不受支持或已达到最多 8 步。"
            return False
        used = {step["id"] for step in self._draft_steps}
        number = 1
        while f"step_{number:02d}" in used:
            number += 1
        self._draft_steps.append({"id": f"step_{number:02d}", "type": step_type})
        return True

    def add_workspace_flow(self, workspace_id: str, prompt: str) -> bool:
        if (not self.cross_module_enabled or not self._launcher_factory
                or self._closed or self.unresolved or self._pending is not None
                or self._execution_pending is not None or self._list_error):
            self._status = "工作空间型步骤仅在持久隔离会话中可用；当前状态未通过安全核验。"
            return False
        text = str(prompt).strip()
        if not text or len(text) > 300 or "\x00" in text:
            self._status = "审批提示必须为 1 至 300 个字符。"
            return False
        snapshot, reason = self._workspace_target_records(str(workspace_id))
        if snapshot is None:
            self._status = reason
            return False
        if len(self._draft_steps) + 3 > self.MAX_STEPS:
            self._status = "添加工作空间检查、审批与启动步骤后会超过 V1 的 8 步上限。"
            return False
        if any(step.get("type") in {"approval", "workspace_launch"} for step in self._draft_steps):
            self._status = "一个工作流仅允许本批支持的一组人工审批和工作空间启动。"
            return False
        used = {str(step.get("id", "")) for step in self._draft_steps}
        next_id = 1
        ids = []
        while len(ids) < 3:
            candidate = f"workspace_{next_id:02d}"
            next_id += 1
            if candidate not in used and candidate not in ids:
                ids.append(candidate)
        added = [
            {"id": ids[0], "type": "workspace_check", "workspace_id": str(workspace_id)},
            {"id": ids[1], "type": "approval", "workspace_id": str(workspace_id), "prompt": text},
            {"id": ids[2], "type": "workspace_launch", "workspace_id": str(workspace_id)},
        ]
        candidate = copy.deepcopy(self._draft_steps) + added
        try:
            from super_brain.workflow import validate_definition
            canonical = validate_definition({"on_failure": "stop", "steps": candidate}, self.store)
        except Exception:
            self._status = "V1 未接受该工作空间步骤组合；草稿未改变。"
            return False
        if canonical["steps"] != candidate:
            self._status = "V1 规范化后的步骤与草稿不一致；草稿未改变。"
            return False
        self._draft_steps = candidate
        self._status = (
            f"已添加工作空间“{snapshot['name']}”的检查、人工审批和启动步骤。"
            "实际启动仍需工作流授权、逐项应用授权及一次性审批。"
        )
        return True

    def remove_draft_step(self, index: int) -> bool:
        if not 0 <= index < len(self._draft_steps) or len(self._draft_steps) <= self.MIN_STEPS:
            self._status = "工作流至少需要 2 个步骤。"
            return False
        self._draft_steps.pop(index)
        return True

    def move_draft_step(self, index: int, delta: int) -> bool:
        target = index + delta
        if not 0 <= index < len(self._draft_steps) or not 0 <= target < len(self._draft_steps):
            return False
        self._draft_steps[index], self._draft_steps[target] = self._draft_steps[target], self._draft_steps[index]
        return True

    def set_draft_steps(self, steps: list[dict[str, Any]]) -> bool:
        if not isinstance(steps, list) or len(steps) > self.MAX_STEPS:
            return False
        self._draft_steps = copy.deepcopy(steps)
        return True

    def cancel_draft(self) -> bool:
        if self.unresolved or self._pending is not None:
            self._status = "存在待确认或未决操作，不能取消草稿。"
            return False
        if self._selected is None:
            self._clear_draft()
        else:
            try:
                current = self._service.get_workflow(self._selected_id)
            except Exception:
                self._status = "取消草稿时无法重新读取已保存版本；草稿仍保留，请稍后重试。"
                return False
            if current is None:
                self._clear_draft()
                self._status = "所选工作流已删除；草稿已清除并回到列表。"
                return True
            self._load_selected(current)
        self._status = "草稿已取消；未写入工作流配置、版本或运行记录。"
        return True

    def validate_draft(self) -> bool:
        try:
            self._validate_draft()
        except Exception as exc:
            self._status = str(exc) if isinstance(exc, WorkflowCenterError) else "工作流定义未通过 V1 校验。"
            return False
        self._status = "草稿通过 V1 结构校验；尚未保存。"
        return True

    def _validate_draft(self) -> dict[str, Any]:
        if not self._draft_name.strip() or len(self._draft_name.strip()) > 100:
            raise WorkflowCenterError("工作流名称须为 1 至 100 个字符。")
        if len(self._draft_description.strip()) > 500:
            raise WorkflowCenterError("工作流说明不得超过 500 个字符。")
        if any(step.get("type") not in self.allowed_step_types for step in self._draft_steps):
            raise WorkflowCenterError("当前会话仅允许经核验的工作流步骤；当前定义中存在不允许的步骤。")
        if any(step.get("type") in self.CROSS_MODULE_STEP_TYPES for step in self._draft_steps):
            if not self._cross_module_enabled or not self._launcher_factory:
                raise WorkflowCenterError("工作空间步骤尚未绑定持久会话中的应用身份执行门。")
            workspace_ids = sorted({str(step.get("workspace_id", "")) for step in self._draft_steps
                                     if step.get("type") in self.CROSS_MODULE_STEP_TYPES})
            for workspace_id in workspace_ids:
                snapshot, reason = self._workspace_target_records(workspace_id)
                if snapshot is None:
                    raise WorkflowCenterError(reason)
        from super_brain.workflow import WorkflowValidationError, validate_definition

        try:
            return validate_definition({"on_failure": "stop", "steps": self._draft_steps}, self.store)
        except WorkflowValidationError as exc:
            raise WorkflowCenterError(str(exc)) from exc

    def _draft_tuple(self) -> tuple[Any, ...]:
        return (self._draft_name.strip(), self._draft_description.strip(),
                tuple(json.dumps(step, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
                      for step in self._draft_steps))

    def _snapshot(self) -> dict[str, Any]:
        # A fresh V1 service object reads the same isolated store. The commit is
        # also checked by a fresh LocalStore connection after each write.
        from super_brain.workflow import WorkflowService

        service = WorkflowService(self.store, self.tasks)
        rows = service.list_workflows(include_deleted=True, limit=100)
        if int(self.store.connection.execute("SELECT COUNT(*) FROM workflows").fetchone()[0]) > 100:
            raise WorkflowCenterError("工作流配置超过安全核验上限。")
        return {
            "rows": [self._row_signature(row) for row in rows],
            "versions": int(self.store.connection.execute("SELECT COUNT(*) FROM workflow_versions").fetchone()[0]),
            "events": int(self.store.connection.execute("SELECT COUNT(*) FROM workflow_config_events").fetchone()[0]),
            "workflow_runs": int(self.store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0]),
            "workspace_runs": int(self.store.connection.execute("SELECT COUNT(*) FROM workspace_runs").fetchone()[0]),
        }

    @staticmethod
    def _row_signature(row: dict[str, Any]) -> tuple[Any, ...]:
        definition = row.get("definition")
        return (str(row["workflow_id"]), str(row.get("name", "")), str(row.get("description", "")),
                int(row.get("version", 0)), bool(row.get("enabled", False)),
                row.get("authorized_version"), row.get("deleted_at_utc"),
                repr(definition))

    def prepare_save(self) -> str:
        if self._closed or self.unresolved or self._pending is not None or self._list_error:
            self._status = "当前工作流状态不可确认，暂不能保存。"
            return ""
        try:
            definition = self._validate_draft()
            before = self._snapshot()
        except WorkflowCenterError as exc:
            self._status = str(exc)
            return ""
        except Exception:
            self._status = "校验或只读回读失败；未创建确认预览，也未写入。"
            return ""
        operation = "create" if not self._selected_id else "update"
        selected = None
        if operation == "update":
            selected = self._service.get_workflow(self._selected_id)
            if selected is None or int(selected["version"]) != self._selected_version:
                self._status = "版本冲突：已保存版本发生变化，请刷新后重新检查。"
                return ""
            if self._draft_tuple() == self._draft_baseline:
                self._status = "内容没有变化；不会创建新版本。"
                return ""
        preview = {
            "operation": operation, "workflow_id": self._selected_id,
            "current_version": self._selected_version,
            "next_version": 1 if operation == "create" else self._selected_version + 1,
            "name": self._draft_name.strip(), "description": self._draft_description.strip(),
            "old_name": str((selected or {}).get("name", "")),
            "old_description": str((selected or {}).get("description", "")),
            "steps": copy.deepcopy(definition["steps"]),
            "old_steps": copy.deepcopy((selected or {}).get("definition", {}).get("steps", [])),
            "diff": "新建版本 1" if operation == "create" else f"版本 {self._selected_version} → {self._selected_version + 1}",
            "state": "保存后仍为停用且未经授权；不会创建运行。",
        }
        token = secrets.token_urlsafe(24)
        self._pending = {"token": token, "operation": operation, "id": self._selected_id,
                         "version": self._selected_version, "name": preview["name"],
                         "description": preview["description"], "definition": definition,
                         "before": before, "preview": preview,
                         "expires": self._clock() + self.INTENT_TTL_SECONDS}
        self._status = "预览已准备；确认前没有数据库写入。"
        return token

    def prepare_delete(self) -> str:
        if self._closed or self.unresolved or self._pending is not None or self.dirty or not self._selected_id:
            self._status = "请先选择未修改的已保存工作流；当前操作不能删除。"
            return ""
        try:
            before = self._snapshot()
            selected = self._service.get_workflow(self._selected_id)
        except Exception:
            self._status = "删除预览只读核验失败；没有写入。"
            return ""
        if selected is None or int(selected["version"]) != self._selected_version:
            self._status = "版本冲突：请刷新并重新检查删除对象。"
            return ""
        if bool(selected.get("enabled")) or selected.get("authorized_version") is not None:
            self._status = "所选配置意外处于启用或授权状态；已阻止删除。"
            return ""
        token = secrets.token_urlsafe(24)
        preview = {"operation": "delete", "workflow_id": self._selected_id,
                   "name": str(selected["name"]), "current_version": self._selected_version,
                   "diff": "软删除此配置；V1 版本及配置事件历史保留。",
                   "state": "删除后该配置仍停用、未经授权；不会创建运行。"}
        self._pending = {"token": token, "operation": "delete", "id": self._selected_id,
                         "version": self._selected_version, "before": before,
                         "preview": preview, "expires": self._clock() + self.INTENT_TTL_SECONDS}
        self._status = "软删除预览已准备；确认前没有数据库写入。"
        return token

    def cancel_intent(self, token: str) -> bool:
        if self._pending is None or not secrets.compare_digest(str(token), self._pending["token"]):
            return False
        self._pending = None
        self._status = "操作已取消；没有写入配置、版本、运行或工作空间记录。"
        return True

    def confirm_intent(self, token: str) -> bool:
        pending = self._pending
        if (pending is not None and secrets.compare_digest(str(token), pending["token"])
                and self._clock() >= pending["expires"]):
            self._pending = None
            self._status = "确认预览已过期；没有提交数据库写入。"
            return False
        if (pending is None or not secrets.compare_digest(str(token), pending["token"])
                or self.unresolved or self._closed):
            self._status = "确认已过期、重复或不匹配；没有执行本次操作。"
            return False
        self._pending = None
        try:
            current = self._snapshot()
        except Exception:
            self._unresolved = {**pending, "phase": "pre_write_read"}
            self._status = "确认前数据库读取失败；操作状态未决，业务写入已锁定。可进行只读复核。"
            return False
        if current != pending["before"]:
            self.refresh()
            self._status = "确认预览已过期：数据库事实发生变化，没有提交本次写入。"
            return False
        self._unresolved = {**pending, "phase": "write_invoked"}
        try:
            if pending["operation"] == "create":
                workflow_id = self._service.create_workflow(
                    pending["name"], pending["description"], pending["definition"])
                self._unresolved["result_id"] = workflow_id
            elif pending["operation"] == "update":
                version = self._service.update_workflow(
                    pending["id"], pending["version"], pending["name"],
                    pending["description"], pending["definition"])
                self._unresolved["result_version"] = version
            else:
                self._service.delete_workflow(
                    pending["id"], pending["version"], user_confirmed=True)
        except Exception as exc:
            from super_brain.workflow import WorkflowAuthorizationError, WorkflowValidationError
            if isinstance(exc, (WorkflowAuthorizationError, WorkflowValidationError, ValueError)):
                self._unresolved = None
                self._status = "V1 拒绝了配置变更；数据库事务已回滚，原配置保持不变。"
                return False
            self._status = "写入结果未知；禁止重试，等待只读事实核验。"
            return False
        return self._verify_and_finalize(self._unresolved, independent=True)

    def _independent_state(self) -> tuple[Any, dict[str, Any], list[dict[str, Any]], list[tuple[str, int, str]]]:
        from super_brain.storage import LocalStore
        from super_brain.workflow import WorkflowService

        store = LocalStore(self.database_path)
        try:
            service = WorkflowService(store)
            rows = service.list_workflows(include_deleted=True, limit=100)
            if int(store.connection.execute("SELECT COUNT(*) FROM workflows").fetchone()[0]) > 100:
                raise WorkflowCenterError("工作流配置超过安全核验上限。")
            snapshot = {
                "rows": [self._row_signature(row) for row in rows],
                "versions": int(store.connection.execute("SELECT COUNT(*) FROM workflow_versions").fetchone()[0]),
                "events": int(store.connection.execute("SELECT COUNT(*) FROM workflow_config_events").fetchone()[0]),
                "workflow_runs": int(store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0]),
                "workspace_runs": int(store.connection.execute("SELECT COUNT(*) FROM workspace_runs").fetchone()[0]),
            }
            target = next((row for row in rows if str(row["workflow_id"]) == self._unresolved.get("id")), None)
            if self._unresolved["operation"] == "create" and target is None:
                before_ids = {signature[0] for signature in self._unresolved["before"]["rows"]}
                candidates = [row for row in rows if str(row["workflow_id"]) not in before_ids
                              and row.get("name") == self._unresolved["name"]
                              and row.get("description") == self._unresolved["description"]
                              and row.get("definition") == self._unresolved["definition"]]
                target = candidates[0] if len(candidates) == 1 else None
                if target is not None:
                    self._unresolved["result_id"] = str(target["workflow_id"])
            if target is None:
                return None, snapshot, [], []
            history = service.definition_versions(str(target["workflow_id"]))
            events = [
                (str(event["workflow_id"]), int(event["workflow_version"]), str(event["event_name"]))
                for event in store.connection.execute(
                    "SELECT workflow_id,workflow_version,event_name FROM workflow_config_events "
                    "WHERE workflow_id=? ORDER BY event_id",
                    (str(target["workflow_id"]),),
                ).fetchall()
            ]
            return target, snapshot, history, events
        finally:
            store.close()

    def _verify_and_finalize(self, pending: dict[str, Any], *, independent: bool) -> bool:
        try:
            target, after, history, events = self._independent_state() if independent else (None, None, [], [])
        except Exception:
            self._status = "写入后独立回读失败；状态仍为 UNKNOWN，禁止重复写入。"
            return False
        before = pending["before"]
        operation = pending["operation"]
        run_counts_same = (after["workflow_runs"] == before["workflow_runs"]
                           and after["workspace_runs"] == before["workspace_runs"])
        if operation == "create":
            target_id = pending.get("result_id")
            if target is not None and target_id is None:
                target_id = str(target["workflow_id"])
            valid = bool(target and target_id == str(target["workflow_id"])
                         and int(target["version"]) == 1 and not bool(target["enabled"])
                         and target.get("authorized_version") is None
                         and target.get("deleted_at_utc") is None
                         and target.get("name") == pending["name"]
                         and target.get("description") == pending["description"]
                         and target.get("definition") == pending["definition"]
                         and len(history) == 1 and history[-1]["version"] == 1
                         and history[-1]["definition"] == pending["definition"]
                         and bool(events) and events[-1] == (str(target["workflow_id"]), 1, "created")
                         and after["versions"] == before["versions"] + 1
                         and after["events"] == before["events"] + 1 and run_counts_same)
        elif operation == "update":
            valid = bool(target and int(target["version"]) == pending["version"] + 1
                         and not bool(target["enabled"]) and target.get("authorized_version") is None
                         and target.get("name") == pending["name"]
                         and target.get("description") == pending["description"]
                         and target.get("definition") == pending["definition"]
                         and len(history) == pending["version"] + 1
                         and history[-1]["version"] == pending["version"] + 1
                         and history[-1]["definition"] == pending["definition"]
                         and bool(events) and events[-1] == (
                             str(target["workflow_id"]), pending["version"] + 1,
                             "definition_updated_approval_invalidated")
                         and after["versions"] == before["versions"] + 1
                         and after["events"] == before["events"] + 1 and run_counts_same)
        else:
            valid = bool(target and target.get("deleted_at_utc") is not None
                         and not bool(target["enabled"]) and target.get("authorized_version") is None
                         and int(target["version"]) == pending["version"]
                         and len(history) == pending["version"]
                         and bool(events) and events[-1] == (
                             str(target["workflow_id"]), pending["version"], "deleted_soft")
                         and after["versions"] == before["versions"]
                         and after["events"] == before["events"] + 1 and run_counts_same)
        if valid:
            self._unresolved = None
            self.refresh()
            if operation == "delete":
                self._selected = None
                self._selected_id = ""
                self._selected_version = 0
                self._clear_draft()
                self._status = "工作流配置已软删除；历史保留，未创建运行。"
            else:
                self._selected_id = str(target["workflow_id"])
                self._selected_version = int(target["version"])
                refreshed = next((row for row in self._items if str(row["workflow_id"]) == self._selected_id), None)
                if refreshed is not None:
                    self._load_selected(refreshed)
                self._status = f"配置已保存并独立回读为停用版本 {self._selected_version}；未创建运行。"
            return True
        if after == before:
            self._unresolved = None
            self._status = "只读事实证明没有提交配置变更；未自动重试，请重新预览。"
            return False
        self._status = "数据库事实与预期不一致；状态仍为 UNKNOWN，业务写入继续锁定。"
        return False

    def review_unresolved(self) -> bool:
        if self._unresolved is not None:
            self._verify_and_finalize(self._unresolved, independent=True)
        if self._execution_unresolved is not None:
            self.review_execution_unresolved()
        if self._has_unresolved_run():
            self._status = "V1 运行历史仍包含未知或需核查状态；只读复核未能证明可安全关闭。"
            return False
        return self._unresolved is None and self._execution_unresolved is None

    def _execution_counts(self, store=None) -> dict[str, int]:
        db = store or self.store
        names = ("workflow_runs", "workflow_run_steps", "workflow_events", "workflow_activities",
                 "workspace_runs", "workflow_config_events", "workflow_approvals", "automation_runs",
                 "tasks", "task_events", "permission_audit")
        return {name: int(db.connection.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0])
                for name in names}

    @staticmethod
    def _execution_signature(row: dict[str, Any] | None) -> tuple[Any, ...] | None:
        if row is None:
            return None
        return (str(row["workflow_id"]), str(row["name"]), str(row.get("description", "")),
                int(row["version"]), bool(row["enabled"]), row.get("authorized_version"),
                row.get("deleted_at_utc"), repr(row.get("definition")))

    def _execution_state_from_independent_store(self, store, workflow_id: str) -> dict[str, Any]:
        row = store.connection.execute(
            "SELECT * FROM workflows WHERE workflow_id = ?", (workflow_id,),
        ).fetchone()
        item = None
        if row is not None:
            item = dict(row)
            try:
                version = store.connection.execute(
                    "SELECT definition_json FROM workflow_versions WHERE workflow_id=? AND version=?",
                    (workflow_id, item["version"]),
                ).fetchone()
                item["definition"] = json.loads(str(version[0])) if version is not None else None
            except (TypeError, ValueError, IndexError, json.JSONDecodeError):
                item["definition"] = None
        event = store.connection.execute(
            "SELECT event_id,workflow_version,event_name,details_json FROM workflow_config_events "
            "WHERE workflow_id=? ORDER BY event_id DESC LIMIT 1", (workflow_id,),
        ).fetchone()
        event_details = None
        if event is not None:
            try:
                parsed = json.loads(str(event["details_json"]))
                event_details = parsed if isinstance(parsed, dict) else None
            except (TypeError, ValueError, json.JSONDecodeError):
                event_details = None
        run_ids = tuple(str(record["run_id"]) for record in store.connection.execute(
            "SELECT run_id FROM workflow_runs WHERE workflow_id=? ORDER BY run_id", (workflow_id,),
        ).fetchall())
        config_event_ids = tuple(int(record[0]) for record in store.connection.execute(
            "SELECT event_id FROM workflow_config_events WHERE workflow_id=? ORDER BY event_id", (workflow_id,),
        ).fetchall())
        return {
            "workflow": item,
            "signature": self._execution_signature(item),
            "counts": self._execution_counts(store),
            "latest_event": (int(event["workflow_version"]), str(event["event_name"])) if event else None,
            "latest_event_id": int(event["event_id"]) if event else 0,
            "latest_event_details": event_details,
            "run_ids": run_ids,
            "config_event_ids": config_event_ids,
        }

    def _read_execution_state(self, workflow_id: str) -> dict[str, Any]:
        """Read independent SQLite facts from one read-only snapshot."""
        from super_brain.storage import LocalStore
        store = LocalStore(self.database_path)
        try:
            store.connection.execute("BEGIN")
            return self._execution_state_from_independent_store(store, workflow_id)
        finally:
            if store.connection.in_transaction:
                store.connection.rollback()
            store.close()

    def _read_lost_run_snapshot(self, pending: dict[str, Any]):
        """Read candidate run, events and config boundary in one independent snapshot."""
        from super_brain.storage import LocalStore
        from super_brain.workflow import WorkflowService
        store = LocalStore(self.database_path)
        try:
            store.connection.execute("BEGIN")
            workflow_id = str(pending["id"])
            before = pending["before"]
            state = self._execution_state_from_independent_store(store, workflow_id)
            candidates = sorted(set(state["run_ids"]) - set(before["run_ids"]))
            if len(candidates) != 1:
                return state, candidates, None, None, []
            run_id = candidates[0]
            service = WorkflowService(store)
            run = service.run(run_id)
            events = service.events(run_id)
            config_events = [dict(row) for row in store.connection.execute(
                "SELECT event_id,workflow_version,event_name,details_json FROM workflow_config_events "
                "WHERE workflow_id=? AND event_id>? ORDER BY event_id",
                (workflow_id, int(before.get("latest_event_id", 0))),
            ).fetchall()]
            for event in config_events:
                try:
                    parsed = json.loads(str(event["details_json"]))
                    event["details"] = parsed if isinstance(parsed, dict) else None
                except (TypeError, ValueError, json.JSONDecodeError):
                    event["details"] = None
            return state, candidates, run, events, config_events
        finally:
            if store.connection.in_transaction:
                store.connection.rollback()
            store.close()

    def _read_run_independent(self, run_id: str) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
        from super_brain.storage import LocalStore
        from super_brain.workflow import WorkflowService
        store = LocalStore(self.database_path)
        try:
            service = WorkflowService(store)
            return service.run(run_id), service.events(run_id)
        finally:
            store.close()

    def _prepare_execution(self, operation: str, workflow_id: str, expected_version: int) -> str:
        if (not self.manual_run_enabled or self._closed or self.unresolved or self._pending is not None
                or self._execution_pending is not None or self._runner_busy or self.has_active_run
                or self.dirty or self._list_error):
            self._status = "当前模式、草稿或工作流状态不允许授权或运行。"
            return ""
        if type(expected_version) is not int or expected_version < 1:
            self._status = "工作流版本无效；请刷新后重新选择。"
            return ""
        try:
            row = self._service.get_workflow(str(workflow_id))
            state = self._read_execution_state(str(workflow_id))
        except Exception:
            self._status = "授权或运行预览的只读核验失败；没有写入。"
            return ""
        if (row is None or state["signature"] is None
                or str(row["workflow_id"]) != str(workflow_id)
                or int(row["version"]) != expected_version
                or state["signature"] != self._execution_signature(row)):
            self._status = "工作流身份或版本已变化；请刷新并重新检查。"
            return ""
        definition = row.get("definition")
        try:
            from super_brain.workflow import validate_definition
            canonical = validate_definition(definition, self.store)
        except Exception:
            canonical = None
        if (canonical is None or canonical != definition
                or any(step.get("type") not in self.allowed_step_types for step in canonical["steps"])):
            self._status = "工作流包含本实验不允许的步骤；没有写入。"
            return ""
        enabled = bool(row.get("enabled"))
        authorized = row.get("authorized_version")
        if operation == "enable" and (enabled or authorized is not None):
            self._status = "工作流当前已启用或已有授权；请先刷新状态。"
            return ""
        if operation == "disable" and (not enabled or authorized != expected_version):
            self._status = "工作流当前没有可撤销的有效授权。"
            return ""
        if operation == "run" and (not enabled or authorized != expected_version):
            self._status = "运行被阻止：当前工作流版本未获有效启用授权。"
            return ""
        try:
            if operation == "run":
                active = int(self.store.connection.execute(
                    "SELECT COUNT(*) FROM workflow_runs WHERE workflow_id=? "
                    "AND state IN ('queued','running','awaiting_approval')", (workflow_id,),
                ).fetchone()[0])
                if active:
                    self._status = "该工作流已有未结束运行；请先核对或取消。"
                    return ""
        except Exception:
            self._status = "运行状态读取失败；没有创建运行。"
            return ""
        token = secrets.token_urlsafe(24)
        workspace_plans = []
        if operation == "run" and any(step.get("type") == "workspace_launch"
                                      for step in canonical["steps"]):
            if not self._cross_module_enabled or not self._launcher_factory:
                self._status = "工作空间执行门未连接；没有生成运行确认。"
                return ""
            workspace_ids = sorted({str(step["workspace_id"]) for step in canonical["steps"]
                                     if step.get("type") == "workspace_launch"})
            for target_workspace_id in workspace_ids:
                snapshot, reason = self._workspace_target_records(target_workspace_id)
                if snapshot is None:
                    self._status = reason + "；没有生成运行确认。"
                    return ""
                workspace_plans.append({
                    "workspace_id": snapshot["workspace_id"],
                    "name": snapshot["name"],
                    "version": snapshot["version"],
                    "targets": [item["name"] for item in snapshot["targets"]],
                    "approval_required": True,
                })
        preview = {
            "operation": operation, "token": token,
            "workflow_id": str(workflow_id), "name": str(row["name"]),
            "version": expected_version, "steps": copy.deepcopy(canonical["steps"]),
            "workspace_plans": workspace_plans,
            "enabled_before": enabled, "authorized_version_before": authorized,
            "enabled_after": operation == "enable" or (enabled and operation == "run"),
            "authorized_version_after": expected_version if operation in {"enable", "run"} else None,
            "expected_local_records": (["workflow_runs", "workflow_run_steps", "workflow_events",
                                        "workflow_config_events"] if operation == "run"
                                       else ["workflow_config_events"]),
            "state": ({"enable": "确认后只启用并授权此版本；不会启动运行。",
                       "disable": "确认后停用并撤销当前版本授权。",
                       "run": ("再次明确确认后，由 V1 运行器处理已核验步骤；工作空间启动需在运行中再次人工审批。"
                        if any(step.get("type") == "workspace_launch" for step in canonical["steps"])
                        else "再次明确确认后，由 V1 运行器处理批准的本地步骤；不启动外部程序。")}[operation]),
        }
        self._execution_pending = {
            "token": token, "operation": operation, "id": str(workflow_id),
            "version": expected_version, "definition": copy.deepcopy(canonical),
            "before": state, "preview": preview, "expires": self._clock() + self.INTENT_TTL_SECONDS,
        }
        self._status = "已生成独立确认预览；尚未修改授权或创建运行。"
        return token

    def prepare_enable(self, workflow_id: str, expected_version: int) -> str:
        return self._prepare_execution("enable", workflow_id, expected_version)

    def prepare_disable(self, workflow_id: str, expected_version: int) -> str:
        return self._prepare_execution("disable", workflow_id, expected_version)

    def prepare_manual_run(self, workflow_id: str, expected_version: int) -> str:
        return self._prepare_execution("run", workflow_id, expected_version)

    def cancel_execution_intent(self, token: str) -> bool:
        pending = self._execution_pending
        if pending is None or not secrets.compare_digest(str(token), pending["token"]):
            return False
        self._execution_pending = None
        self._status = "授权或运行预览已取消；没有更改授权、创建任务或运行。"
        return True

    def _execution_matches(self, pending: dict[str, Any], state: dict[str, Any],
                           run: dict[str, Any] | None = None, events: list[dict[str, Any]] | None = None) -> bool:
        before = pending["before"]
        op = pending["operation"]
        workflow = state["workflow"]
        if workflow is None or str(workflow["workflow_id"]) != pending["id"]:
            return False
        if int(workflow["version"]) != pending["version"] or workflow.get("definition") != pending["definition"]:
            return False
        if op == "enable":
            counts_ok = all(state["counts"][key] == before["counts"][key] for key in before["counts"] if key != "workflow_config_events")
            return (bool(workflow["enabled"]) and workflow.get("authorized_version") == pending["version"]
                    and counts_ok and state["counts"]["workflow_config_events"] == before["counts"]["workflow_config_events"] + 1
                    and state["latest_event"] == (pending["version"], "enabled"))
        if op == "disable":
            counts_ok = all(state["counts"][key] == before["counts"][key] for key in before["counts"] if key != "workflow_config_events")
            return (not bool(workflow["enabled"]) and workflow.get("authorized_version") is None
                    and counts_ok and state["counts"]["workflow_config_events"] == before["counts"]["workflow_config_events"] + 1
                    and state["latest_event"] == (pending["version"], "disabled"))
        if op == "run":
            if run is None:
                return False
            run_id = str(run.get("run_id", ""))
            new_run_ids = set(state["run_ids"]) - set(before["run_ids"])
            new_config_ids = set(state["config_event_ids"]) - set(before["config_event_ids"])
            expected_deltas = {
                "workflow_runs": 1,
                "workflow_run_steps": len(pending["definition"]["steps"]),
                "workflow_events": 1,
                "workflow_config_events": 1,
            }
            if (not run_id or new_run_ids != {run_id} or len(new_config_ids) != 1
                    or state["latest_event"] != (pending["version"], "run_authorization_boundary")
                    or state["latest_event_id"] <= before["latest_event_id"]
                    or state["latest_event_details"] != {"run_id": run_id}):
                return False
            for key, old_count in before["counts"].items():
                if int(state["counts"][key]) - int(old_count) != expected_deltas.get(key, 0):
                    return False
            steps = run.get("steps") or []
            expected = pending["definition"]["steps"]
            if not (str(run.get("workflow_id")) == pending["id"]
                and int(run.get("workflow_version", 0)) == pending["version"]
                and run.get("source_kind") == "manual" and run.get("source_id") == run_id
                and run.get("definition") == pending["definition"] and run.get("state") == "queued"
                and not bool(run.get("cancel_requested")) and len(steps) == len(expected)
                and len(events or []) == 1):
                return False
            for order, (row, step) in enumerate(zip(steps, expected)):
                if (row.get("step") != step or row.get("step_id") != step["id"]
                        or row.get("step_type") != step["type"] or int(row.get("step_order", -1)) != order
                        or int(row.get("workflow_version", 0)) != pending["version"]
                        or row.get("state") != "pending"):
                    return False
                try:
                    if json.loads(str(row.get("step_json", ""))) != step:
                        return False
                except (TypeError, ValueError, json.JSONDecodeError):
                    return False
            event = (events or [None])[0]
            if (event is None or str(event.get("run_id")) != run_id
                    or event.get("state") != "queued" or event.get("event_name") != "run_created"):
                return False
            try:
                event_details = json.loads(str(event.get("details_json", "")))
            except (TypeError, ValueError, json.JSONDecodeError):
                return False
            return event_details == {
                "source_kind": "manual", "workflow_version": pending["version"],
                "step_count": len(expected),
            }
        return False

    def _execution_unchanged(self, pending: dict[str, Any], state: dict[str, Any]) -> bool:
        return (state["signature"] == pending["before"]["signature"]
                and state["counts"] == pending["before"]["counts"]
                and state["latest_event"] == pending["before"]["latest_event"]
                and state["latest_event_id"] == pending["before"]["latest_event_id"]
                and state["latest_event_details"] == pending["before"]["latest_event_details"]
                and state["run_ids"] == pending["before"]["run_ids"]
                and state["config_event_ids"] == pending["before"]["config_event_ids"])

    def confirm_execution(self, token: str) -> bool:
        pending = self._execution_pending
        if pending is not None and secrets.compare_digest(str(token), pending["token"]) and self._clock() >= pending["expires"]:
            self._execution_pending = None
            self._status = "确认已过期；没有变更授权或创建运行。"
            return False
        if (pending is None or not secrets.compare_digest(str(token), pending["token"])
                or self._closed or self.unresolved or not self.manual_run_enabled):
            self._status = "确认已过期、重复或不匹配；没有执行本次操作。"
            return False
        self._execution_pending = None
        try:
            current = self._read_execution_state(pending["id"])
        except Exception:
            self._status = "确认前只读核验失败；没有授权或创建运行，请刷新后重新预览。"
            return False
        if not self._execution_unchanged(pending, current):
            self._status = "预览后工作流或数据库事实已变化；本次确认失效，没有写入。"
            return False
        self._execution_unresolved = {**pending, "phase": "write_invoked"}
        try:
            if pending["operation"] == "enable":
                self._service.set_workflow_enabled(pending["id"], True, pending["version"], user_confirmed=True)
            elif pending["operation"] == "disable":
                self._service.set_workflow_enabled(pending["id"], False, pending["version"], user_confirmed=True)
            else:
                # A previous, already reviewed run may still be selected. Do not let its
                # ID masquerade as the result of this new one-shot start request.
                self._current_run_id = ""
                self._current_run_id = self._service.start_run(
                    pending["id"], expected_version=pending["version"], user_confirmed=True, trigger="manual",
                )
        except Exception as exc:
            from super_brain.workflow import WorkflowAuthorizationError, WorkflowValidationError
            try:
                after = self._read_execution_state(pending["id"])
                run = events = None
                if self._current_run_id:
                    run, events = self._read_run_independent(self._current_run_id)
            except Exception:
                self._status = "写入响应异常且只读回读失败；状态保持 UNKNOWN，禁止重试或关闭。"
                return False
            if self._execution_unchanged(pending, after) and isinstance(exc, (WorkflowAuthorizationError, WorkflowValidationError, ValueError)):
                self._execution_unresolved = None
                self._current_run_id = ""
                self._status = "V1 拒绝了操作；独立只读事实确认没有变更。"
                return False
            self._status = "写入结果无法确认；状态保持 UNKNOWN，仅允许独立只读复核。"
            if pending["operation"] == "run" and not self._current_run_id:
                self._execution_unresolved["phase"] = "run_start_response_lost"
            return False
        return self._verify_execution(pending, independent=True)

    def _verify_execution(self, pending: dict[str, Any], *, independent: bool) -> bool:
        try:
            state = self._read_execution_state(pending["id"]) if independent else self._execution_state_from_store(pending["id"])
            run = events = None
            if pending["operation"] == "run":
                run_id = self._current_run_id or str(pending.get("result_id", ""))
                run, events = self._read_run_independent(run_id)
        except Exception:
            self._status = "写入后独立事实回读失败；状态保持 UNKNOWN，禁止重试或关闭。"
            return False
        if self._execution_matches(pending, state, run, events):
            self._execution_unresolved = None
            if pending["operation"] == "run":
                self._current_run_id = str(run["run_id"])
                self.refresh_runs()
                self._status = "V1 已创建隔离手动运行；当前状态为等待运行，尚未执行完成。"
            elif pending["operation"] == "enable":
                self.refresh()
                self._status = "已明确授权并启用此工作流版本；尚未启动运行。"
            else:
                self.refresh()
                self._status = "工作流已停用并撤销版本授权。"
            return True
        try:
            unchanged = self._execution_unchanged(pending, state)
        except Exception:
            unchanged = False
        if unchanged:
            self._execution_unresolved = None
            self._current_run_id = ""
            self._status = "只读事实证明操作没有提交；不会自动重试，请重新预览。"
            return False
        self._status = "数据库事实与预期不一致；状态保持 UNKNOWN，业务操作继续锁定。"
        return False

    def _execution_state_from_store(self, workflow_id: str) -> dict[str, Any]:
        return self._execution_state_from_independent_store(self.store, workflow_id)

    def _review_lost_run_id(self, pending: dict[str, Any]) -> bool:
        try:
            state, candidates, run, events, config_events = self._read_lost_run_snapshot(pending)
        except Exception:
            self._status = "运行 ID 丢失后的独立只读复核失败；UNKNOWN 与关闭保护继续保留。"
            return False
        if not candidates and self._execution_unchanged(pending, state):
            self._execution_unresolved = None
            self._current_run_id = ""
            self._status = "独立只读事实证明没有创建运行；未重试，请重新预览。"
            return False
        if len(candidates) != 1 or run is None or len(config_events) != 1:
            self._status = "无法唯一识别新运行或事件边界不完整；UNKNOWN 与关闭保护继续保留。"
            return False
        run_id = candidates[0]
        config_event = config_events[0]
        if (int(config_event["event_id"]) not in set(state["config_event_ids"])
                or int(config_event["workflow_version"]) != pending["version"]
                or config_event["event_name"] != "run_authorization_boundary"
                or config_event["details"] != {"run_id": run_id}
                or not self._execution_matches(pending, state, run, events)):
            self._status = "运行记录、步骤、事件或副作用计数不一致；UNKNOWN 与关闭保护继续保留。"
            return False
        self._current_run_id = run_id
        self._execution_unresolved = None
        self.refresh_runs()
        self._status = "只读复核已唯一找回 V1 运行身份；真实状态为“" + self.display_run_state(run_id) + "”，未重新运行。"
        return True

    def review_execution_unresolved(self) -> bool:
        pending = self._execution_unresolved
        if pending is None:
            return True
        if pending.get("phase") == "approval_readback":
            if not self._review_approval_decision(pending, independent=True):
                self._status = "审批只读回读仍不能唯一证明结果；UNKNOWN 与关闭保护继续保留。"
                return False
            self._execution_unresolved = None
            self._current_run_id = str(pending["run_id"])
            self.refresh_runs()
            self._status = "V1 SQLite 已唯一核实审批结果；未再次处理审批。"
            return True
        if pending.get("phase") == "runner_readback":
            try:
                run, events = self._read_run_independent(pending["run_id"])
            except Exception:
                self._status = "运行只读复核仍失败；UNKNOWN 与关闭保护继续保留。"
                return False
            if run is None:
                self._status = "运行记录仍无法确认；UNKNOWN 与关闭保护继续保留。"
                return False
            self._current_run_id = str(run["run_id"])
            self._execution_unresolved = None
            self.refresh_runs()
            self._status = "只读复核已读取 V1 运行事实；状态为“" + self.display_run_state(self._current_run_id) + "”。"
            return True
        if pending.get("phase") == "run_start_response_lost":
            return self._review_lost_run_id(pending)
        return self._verify_execution(pending, independent=True)

    def runner_start_failed(self, run_id: str) -> None:
        self._execution_unresolved = {"phase": "runner_readback", "run_id": str(run_id),
                                      "result_state": "runner_start_failed"}
        self._status = "隔离运行线程未能启动；运行结果保持 UNKNOWN，请只读复核，不要重试。"

    def set_runner_busy(self, value: bool) -> None:
        self._runner_busy = bool(value)

    def record_runner_result(self, run_id: str, result: dict[str, Any]) -> bool:
        try:
            run, events = self._read_run_independent(run_id)
        except Exception:
            self._execution_unresolved = {"phase": "runner_readback", "run_id": run_id,
                                          "result_state": str(result.get("state", "unknown"))}
            self._status = "运行器已返回，但数据库结果无法读取；状态保持 UNKNOWN，临时数据库保持打开。"
            return False
        if run is None:
            self._execution_unresolved = {"phase": "runner_readback", "run_id": run_id,
                                          "result_state": str(result.get("state", "unknown"))}
            self._status = "运行器已返回，但 V1 运行记录不存在；状态保持 UNKNOWN。"
            return False
        if result.get("state") in {"completed", "failed", "cancelled", "needs_review", "skipped"} and run.get("state") != result.get("state"):
            self._execution_unresolved = {"phase": "runner_readback", "run_id": run_id,
                                          "result_state": str(result.get("state", "unknown"))}
            self._status = "运行器返回状态与 SQLite 事实不一致；状态保持 UNKNOWN。"
            return False
        self._current_run_id = run_id
        self.refresh_runs()
        self._status = "V1 运行器已返回；当前状态：" + self.display_run_state(run_id) + "。"
        return True

    def refresh_runs(self) -> bool:
        if not self.manual_run_enabled:
            self._run_history = []
            self._pending_approval_snapshot = None
            return False
        try:
            self._run_history = self._service.list_runs(
                workflow_id=self._selected_id or None, limit=50, summary_only=True,
            )
            self.refresh_pending_approval()
        except Exception:
            self._status = "运行历史读取失败；不能把错误显示为空历史。"
            return False
        return True

    @property
    def pending_approval(self) -> dict[str, Any] | None:
        return copy.deepcopy(self._pending_approval_snapshot)

    @property
    def pending_approval_status(self) -> str:
        return self._pending_approval_status

    def refresh_pending_approval(self) -> bool:
        if not self.cross_module_enabled:
            self._pending_approval_snapshot = None
            self._pending_approval_status = "当前会话没有跨模块审批入口。"
            return False
        try:
            rows = self._service.pending_approvals()
            if len(rows) > 1:
                self._pending_approval_snapshot = None
                self._pending_approval_status = "待审批记录超过安全处理上限；没有展示或处理审批。"
                return False
            if not rows:
                self._pending_approval_snapshot = None
                self._pending_approval_status = "当前没有待处理的工作流审批。"
                return True
            row = rows[0]
            run_id = str(row["run_id"])
            run = self._service.run(run_id)
            if (run is None or run.get("state") != "awaiting_approval"
                    or str(run.get("workflow_id", "")) == ""
                    or int(run.get("workflow_version", 0)) != int(row["workflow_version"])):
                self._pending_approval_snapshot = None
                self._pending_approval_status = "审批与运行身份、版本或状态不一致；保持阻断。"
                return False
            target = row.get("target") if isinstance(row.get("target"), dict) else {}
            workspace_id = str(target.get("workspace_id", ""))
            workspace_row = self.store.workspace(workspace_id)
            workspace = dict(workspace_row) if workspace_row is not None else None
            if (workspace is None or not bool(workspace.get("enabled"))
                    or int(workspace.get("version", 0)) != int(target.get("workspace_version", -1))):
                self._pending_approval_snapshot = None
                self._pending_approval_status = "审批所绑定的工作空间版本已变化；保持阻断。"
                return False
            workspace_items = [dict(item) for item in self.store.workspace_items(workspace_id)]
            raw_items = target.get("items", [])
            if not isinstance(raw_items, list) or len(raw_items) != len(workspace_items):
                self._pending_approval_snapshot = None
                self._pending_approval_status = "审批计划中的目标数量与当前工作空间不一致；保持阻断。"
                return False
            if any(
                int(raw.get("item_index", -1)) != index
                or int(raw.get("target_id", -1)) != int(item["target_id"])
                or str(raw.get("target_type", "")) != str(item["target_type"])
                for index, (raw, item) in enumerate(zip(raw_items, workspace_items))
            ):
                self._pending_approval_snapshot = None
                self._pending_approval_status = "审批目标身份或顺序已变化；保持阻断。"
                return False
            steps = run.get("steps", [])
            step = next((item for item in steps if str(item.get("step_id")) == str(row["step_id"])), None)
            if (step is None or step.get("step_type") != "approval"
                    or step.get("state") != "awaiting_approval"
                    or step.get("step") != row.get("step")):
                self._pending_approval_snapshot = None
                self._pending_approval_status = "待审批步骤与不可变运行快照不一致；保持阻断。"
                return False
            self._pending_approval_snapshot = {
                "approval_id": str(row["approval_id"]),
                "run_id": run_id,
                "workflow_id": str(run["workflow_id"]),
                "workflow_name": str(row.get("workflow_name", run.get("workflow_name", ""))),
                "workflow_version": int(row["workflow_version"]),
                "step_id": str(row["step_id"]),
                "plan_version": str(row["plan_version"]),
                "expires_at_utc": str(row["expires_at_utc"]),
                "prompt": str(row.get("step", {}).get("prompt", "")),
                "workspace_name": str(workspace.get("name", "工作空间")),
                "workspace_id": workspace_id,
                "workspace_version": int(workspace.get("version", 0)),
                "targets": [
                    {"name": str(target_item.get("display_name", "已登记应用")),
                     "state": str(target_item.get("state", "unknown"))}
                    for target_item in raw_items
                ],
                "required_permissions": [
                    str(value) for value in row.get("required_permissions", [])
                    if isinstance(value, str)
                ],
            }
            self._pending_approval_status = "V1 已生成一次性工作空间审批；当前尚未批准或启动。"
            return True
        except Exception:
            self._pending_approval_snapshot = None
            self._pending_approval_status = "待审批信息读取失败；状态未知，不能显示为空或继续审批。"
            return False

    def decide_approval(self, approval_id: str, run_id: str, plan_version: str,
                        approved: bool) -> bool:
        if (not self.cross_module_enabled or type(approved) is not bool
                or self.unresolved or self._runner_busy or self._execution_pending is not None):
            self._status = "当前状态不允许处理工作流审批。"
            return False
        if not self.refresh_pending_approval():
            self._status = self._pending_approval_status
            return False
        pending = self._pending_approval_snapshot
        if (pending is None or str(approval_id) != pending["approval_id"]
                or str(run_id) != pending["run_id"]
                or str(plan_version) != pending["plan_version"]):
            self._status = "审批身份或计划版本已变化；没有批准或拒绝。"
            return False
        try:
            row = self.store.connection.execute(
                "SELECT status, consumed_at_utc, run_id, workflow_version, plan_version, target_json "
                "FROM workflow_approvals WHERE approval_id=?", (pending["approval_id"],),
            ).fetchone()
            run = self._service.run(pending["run_id"])
            workflow = self._service.get_workflow(pending["workflow_id"])
            if (row is None or row["status"] != "pending" or row["consumed_at_utc"] is not None
                    or str(row["run_id"]) != pending["run_id"]
                    or int(row["workflow_version"]) != pending["workflow_version"]
                    or str(row["plan_version"]) != pending["plan_version"]
                    or run is None or run.get("state") != "awaiting_approval"
                    or workflow is None or not bool(workflow["enabled"])
                    or workflow.get("authorized_version") != pending["workflow_version"]
                    or int(workflow["version"]) != pending["workflow_version"]
                    or run.get("definition") != workflow.get("definition")):
                self._status = "审批、运行或授权事实已变化；旧确认已失效。"
                return False
            target = json.loads(str(row["target_json"]))
            if str(target.get("workspace_id", "")) != pending["workspace_id"]:
                self._status = "审批目标与当前工作空间不一致；没有写入。"
                return False
            fresh_workspace, reason = self._workspace_target_records(pending["workspace_id"])
            target_items = target.get("items")
            if (fresh_workspace is None or not isinstance(target_items, list)
                    or len(target_items) != len(fresh_workspace["targets"])
                    or any(int(target_item.get("target_id", -1)) != int(current_item["target_id"])
                           or str(target_item.get("display_name", "")) != str(current_item["name"])
                           for target_item, current_item in zip(target_items, fresh_workspace["targets"]))):
                self._status = reason or "审批所绑定的应用身份、权限或文件状态已变化；没有批准。"
                return False
        except Exception:
            self._status = "审批前独立事实核验失败；没有处理审批。"
            return False
        self._execution_unresolved = {
            "phase": "approval_readback", "approval_id": pending["approval_id"],
            "run_id": pending["run_id"], "plan_version": pending["plan_version"],
            "approved": approved, "workflow_id": pending["workflow_id"],
            "workflow_version": pending["workflow_version"],
            "workspace_run_id": str(target.get("preview_run_id", "")),
            "workspace_task_id": str(target.get("preview_task_id", "")),
        }
        try:
            returned_run = self._service.decide_approval(
                pending["approval_id"], approved=approved, decided_by="user",
            )
            if str(returned_run) != pending["run_id"]:
                raise RuntimeError("V1 returned a different workflow run identity")
        except Exception:
            self._status = "V1 审批响应不确定；只读核验前保持 UNKNOWN，不能重复决定。"
            self._pending_approval_snapshot = None
            return False
        if not approved:
            try:
                # V1 rejection ends the workflow run but does not own the
                # child workspace preview. Cancel that exact unstarted V1
                # plan so a rejected workflow cannot leave a pending launch.
                from super_brain.automation import WorkspaceService
                child_run_id = str(target.get("preview_run_id", ""))
                if not child_run_id:
                    raise RuntimeError("approval preview has no child workspace run identity")
                WorkspaceService(self.tasks).cancel(child_run_id)
            except Exception:
                self._status = "拒绝已提交，但工作空间预览取消尚未核验；保持 UNKNOWN，禁止继续或关闭。"
                self._pending_approval_snapshot = None
                return False
        if not self._review_approval_decision(self._execution_unresolved, independent=True):
            return False
        # The exact approval (and, on rejection, its child plan cancellation)
        # has now been independently reconciled. Release only this intent's
        # UNKNOWN marker; unrelated unresolved runs remain blocking.
        self._execution_unresolved = None
        self._pending_approval_snapshot = None
        self._pending_approval_status = "审批结果已由 V1 SQLite 独立核验。"
        self._current_run_id = pending["run_id"]
        self.refresh_runs()
        self._status = ("V1 已记录明确批准；运行仍须由受控工作线程继续，并再次核验目标权限。"
                        if approved else "V1 已记录明确拒绝；未启动工作空间。")
        return True

    def _review_approval_decision(self, intent: dict[str, Any], *, independent: bool) -> bool:
        try:
            if independent:
                from super_brain.storage import LocalStore
                store = LocalStore(self.database_path)
            else:
                store = self.store
            try:
                row = store.connection.execute(
                    "SELECT status, consumed_at_utc, run_id, workflow_version, plan_version "
                    "FROM workflow_approvals WHERE approval_id=?", (intent["approval_id"],),
                ).fetchone()
                run = store.connection.execute(
                    "SELECT state, workflow_id, workflow_version FROM workflow_runs WHERE run_id=?",
                    (intent["run_id"],),
                ).fetchone()
                events = store.connection.execute(
                    "SELECT event_name, details_json FROM workflow_events WHERE run_id=? ORDER BY event_id",
                    (intent["run_id"],),
                ).fetchall()
                expected_status = "approved" if intent["approved"] else "rejected"
                expected_run = "queued" if intent["approved"] else "cancelled"
                if (row is None or run is None or row["status"] != expected_status
                        or row["consumed_at_utc"] is not None or str(row["run_id"]) != intent["run_id"]
                        or int(row["workflow_version"]) != int(intent["workflow_version"])
                        or str(row["plan_version"]) != intent["plan_version"]
                        or str(run["workflow_id"]) != intent["workflow_id"]
                        or int(run["workflow_version"]) != int(intent["workflow_version"])
                        or str(run["state"]) != expected_run):
                    return False
                names = [str(item["event_name"]) for item in events]
                expected_event = "approval_approved" if intent["approved"] else "approval_rejected"
                if names.count(expected_event) != 1:
                    return False
                if not intent["approved"] and intent.get("workspace_run_id"):
                    child = store.connection.execute(
                        "SELECT state, task_id FROM workspace_runs WHERE run_id=?",
                        (intent["workspace_run_id"],),
                    ).fetchone()
                    child_task = (store.connection.execute(
                        "SELECT status FROM tasks WHERE task_id=?",
                        (intent.get("workspace_task_id", ""),),
                    ).fetchone() if intent.get("workspace_task_id") else None)
                    if (child is None or str(child["state"]) != "cancelled"
                            or str(child["task_id"]) != str(intent.get("workspace_task_id", ""))
                            or child_task is None or str(child_task["status"]) != "cancelled"):
                        return False
                return True
            finally:
                if independent:
                    store.close()
        except Exception:
            return False

    def select_run(self, run_id: str) -> bool:
        if not self.manual_run_enabled or self.unresolved or self._execution_pending is not None:
            return False
        try:
            run, events = self._read_run_independent(str(run_id))
        except Exception:
            self._status = "运行详情读取失败；没有触发运行。"
            return False
        if run is None or (self._selected_id and str(run.get("workflow_id")) != self._selected_id):
            self._status = "运行身份与当前工作流不匹配；没有触发运行。"
            return False
        self._selected_run_id = str(run_id)
        self._selected_run = run
        self._selected_run_events = events
        self._status = "已只读载入运行步骤、状态与事件；没有触发新运行。"
        return True

    def display_run_state(self, run_id: str) -> str:
        try:
            run, _events = self._read_run_independent(str(run_id))
        except Exception:
            return "unknown"
        if run is None:
            return "unknown"
        state = str(run.get("state", "unknown"))
        if state == "queued":
            try:
                row = self.store.connection.execute(
                    "SELECT latest_decision,wait_reason FROM coordination_jobs WHERE source_kind='workflow' AND source_id=?",
                    (run_id,),
                ).fetchone()
                if row is not None and row["latest_decision"] in {"wait_capacity", "wait_device", "wait_dependencies"}:
                    return "resource_blocked"
                if row is not None and row["wait_reason"]:
                    return "resource_blocked"
            except Exception:
                return "unknown"
            return "waiting"
        return {"running": "running", "completed": "completed", "failed": "failed",
                "cancelled": "cancelled", "needs_review": "needs_review",
                "unknown": "unknown", "awaiting_approval": "approval_blocked",
                "skipped": "not_started"}.get(state, "unknown")

    def cancel_run(self, run_id: str) -> bool:
        if not self.manual_run_enabled or self.unresolved:
            return False
        try:
            state = self._service.cancel(str(run_id))
        except Exception:
            self._status = "V1 未能确认取消请求；请只读核验运行历史。"
            return False
        self._current_run_id = str(run_id)
        self.refresh_runs()
        self._status = "V1 取消结果：" + ("已取消" if state == "cancelled" else "已请求在当前步骤后取消") + "。"
        return True

    def note_navigation_blocked(self) -> None:
        if self.unresolved:
            self._status = "工作流写入结果尚未核实；请先只读复核，不能离开此页。"
        elif self._pending is not None:
            self._status = "仍有待确认预览；请先确认或取消预览后再离开。"
        elif self.dirty:
            self._status = "工作流草稿尚未保存；请先完成保存预览或取消草稿后再离开。"
        elif self._execution_pending is not None:
            self._status = "授权或运行预览尚待明确处理；请先确认或取消。"

    def prepare_close(self) -> bool:
        """Preflight closure without discarding unresolved, pending, or dirty state."""
        if self._closed:
            return True
        if self.unresolved:
            self._status = "存在未解决的数据库写入结果；请先只读核验，临时数据库拒绝关闭。"
            return False
        if self._runner_busy or self.has_active_run:
            self._status = "工作流仍在运行或等待资源；取消或结束前拒绝关闭临时数据库。"
            return False
        if self._execution_pending is not None:
            self._status = "存在待确认的授权或运行预览；请明确取消或完成确认。"
            return False
        if self._pending is not None:
            self._status = "存在待确认的工作流预览；请先明确取消或完成确认。"
            return False
        if self.dirty:
            self._status = "存在未保存的工作流草稿；请明确继续编辑或放弃草稿。"
            return False
        return True

    def _clear_draft(self) -> None:
        self._selected = None
        self._selected_id = ""
        self._selected_version = 0
        self._draft_name = ""
        self._draft_description = ""
        self._draft_steps = []
        self._draft_baseline = None

    def close(self) -> bool:
        if not self.prepare_close():
            return False
        self._closed = True
        return True
