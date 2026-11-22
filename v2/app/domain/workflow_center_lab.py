"""Isolated V1-backed workflow definition editor; never executes a workflow."""

from __future__ import annotations

import copy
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
    MIN_STEPS = 2
    MAX_STEPS = 8
    INTENT_TTL_SECONDS = 300

    def __init__(self, workspace_core, *, clock=time.monotonic):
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
        self._selected_id = ""
        self._selected_version = 0
        self._selected: dict[str, Any] | None = None
        self._draft_name = ""
        self._draft_description = ""
        self._draft_steps: list[dict[str, str]] = []
        self._draft_baseline: tuple[Any, ...] | None = None
        self._pending: dict[str, Any] | None = None
        self._unresolved: dict[str, Any] | None = None
        self._status = "隔离工作流配置已连接；新配置默认停用且未经授权。"
        self._list_error = False
        self._closed = False
        self.refresh()

    @classmethod
    def create_isolated(cls, workspace_core):
        return cls(workspace_core)

    @property
    def enabled(self) -> bool:
        return not self._closed

    @property
    def status(self) -> str:
        return self._status

    @property
    def unresolved(self) -> bool:
        return self._unresolved is not None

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
        if self._pending is not None:
            return "存在待确认的工作流预览；请返回预览并明确取消或完成确认。"
        if self.dirty:
            return "工作流草稿尚未保存；请选择继续编辑，或明确放弃草稿。"
        return "工作流状态已核验，可以安全关闭。"

    def list_items(self) -> list[dict[str, Any]]:
        return [self._public_item(row) for row in self._items]

    def _public_item(self, row: dict[str, Any]) -> dict[str, Any]:
        definition = row.get("definition") or {"steps": []}
        steps = definition.get("steps", []) if isinstance(definition, dict) else []
        return {
            "workflow_id": str(row["workflow_id"]), "name": str(row.get("name", "")),
            "description": str(row.get("description", "")),
            "version": int(row.get("version", 0)), "enabled": bool(row.get("enabled", False)),
            "authorized": row.get("authorized_version") is not None,
            "deleted": row.get("deleted_at_utc") is not None,
            "step_summary": "、".join(self.ALLOWED_STEP_TYPES.get(step.get("type"), "不可编辑步骤")
                                     for step in steps if isinstance(step, dict)),
            "step_count": len(steps),
            "supported": all(isinstance(step, dict) and step.get("type") in self.ALLOWED_STEP_TYPES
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
        if step_type not in self.ALLOWED_STEP_TYPES or len(self._draft_steps) >= self.MAX_STEPS:
            self._status = "步骤类型不受支持或已达到最多 8 步。"
            return False
        used = {step["id"] for step in self._draft_steps}
        number = 1
        while f"step_{number:02d}" in used:
            number += 1
        self._draft_steps.append({"id": f"step_{number:02d}", "type": step_type})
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
        if any(step.get("type") not in self.ALLOWED_STEP_TYPES for step in self._draft_steps):
            raise WorkflowCenterError("仅允许设备状态、诊断摘要和执行记录摘要步骤。")
        from super_brain.workflow import WorkflowValidationError, validate_definition

        try:
            return validate_definition({"on_failure": "stop", "steps": self._draft_steps}, self.store)
        except WorkflowValidationError as exc:
            raise WorkflowCenterError(str(exc)) from exc

    def _draft_tuple(self) -> tuple[Any, ...]:
        return (self._draft_name.strip(), self._draft_description.strip(),
                tuple((step.get("id"), step.get("type")) for step in self._draft_steps))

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
        if self._unresolved is None:
            return True
        self._verify_and_finalize(self._unresolved, independent=True)
        return self._unresolved is None

    def note_navigation_blocked(self) -> None:
        if self.unresolved:
            self._status = "工作流写入结果尚未核实；请先只读复核，不能离开此页。"
        elif self._pending is not None:
            self._status = "仍有待确认预览；请先确认或取消预览后再离开。"
        elif self.dirty:
            self._status = "工作流草稿尚未保存；请先完成保存预览或取消草稿后再离开。"

    def prepare_close(self) -> bool:
        """Preflight closure without discarding unresolved, pending, or dirty state."""
        if self._closed:
            return True
        if self.unresolved:
            self._status = "存在未解决的数据库写入结果；请先只读核验，临时数据库拒绝关闭。"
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
