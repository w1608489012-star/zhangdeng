"""V2 adapter for isolated, disabled V1 automation-rule configuration."""

from __future__ import annotations

from copy import deepcopy
import json
import sqlite3
import uuid
from typing import Any


class AutomationRuleLabAdapter:
    """Expose only versioned rule CRUD; never construct a rule runtime/scheduler."""

    fixed_definition = {
        "trigger": {"type": "manual"},
        "action": {
            "type": "record_event",
            "title": "本地记录",
            "note": "隔离规则配置样例；本批不会自动触发或执行。",
        },
        "concurrency": {"policy": "skip", "cooldown_seconds": 0},
    }

    _SIDE_EFFECT_TABLES = (
        "automation_runs", "automation_activities", "automation_run_events",
        "workspace_runs", "workflow_runs",
    )

    def __init__(self, tasks, store) -> None:
        from super_brain.automation_rules import AutomationRuleService

        if tasks is None or store is None or tasks.store is not store:
            raise ValueError("规则实验必须绑定同一隔离 LocalStore 与 TaskService")
        self.tasks = tasks
        self.store = store
        self.service = AutomationRuleService(store, tasks)
        self._closed = False
        self._selected_id = ""
        self._selected_version = 0
        self._saved_name = ""
        self._saved_description = ""
        self._draft_name = ""
        self._draft_description = ""
        self._dirty = False
        self._generation = 0
        self._pending: dict[str, Any] | None = None
        self._unresolved: dict[str, Any] | None = None
        self._status = "隔离规则服务已接入；所有规则保持禁用，自动化总开关保持关闭。"

        # LocalStore's V1 schema defaults this gate to enabled. In this fresh
        # isolated database it must be explicitly off before the UI can write.
        if self.service.global_enabled():
            self.service.set_global_enabled(False, user_confirmed=True)
        if self.service.global_enabled():
            raise RuntimeError("隔离数据库无法确认自动化总开关已关闭")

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
    def global_enabled(self) -> bool:
        if self._closed:
            return False
        return self.service.global_enabled()

    @property
    def selected_rule_id(self) -> str:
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
    def dirty(self) -> bool:
        return self._dirty

    @property
    def pending_token(self) -> str:
        return str(self._pending["token"]) if self._pending else ""

    @property
    def selected_detail(self) -> dict[str, Any] | None:
        if not self._selected_id or self._closed:
            return None
        row = self.service.get_rule(self._selected_id)
        if row is None or int(row["version"]) != self._selected_version:
            return None
        return {
            "ruleId": self._selected_id,
            "name": str(row["name"]),
            "description": str(row["description"]),
            "version": int(row["version"]),
            "enabled": bool(row["enabled"]),
            "authorizedVersion": row["authorized_version"],
            "trigger": "手动触发（仅保存定义，不触发）",
            "action": "本地记录（仅保存定义，不执行）",
        }

    def list_items(self) -> list[dict[str, Any]]:
        if self._closed:
            return []
        result = []
        for row in self.service.list_rules():
            result.append({
                "ruleId": str(row["rule_id"]),
                "shortId": str(row["rule_id"])[:8],
                "name": str(row["name"]),
                "description": str(row["description"]),
                "version": int(row["version"]),
                "enabled": bool(row["enabled"]),
                "statusLabel": "已停用" if not bool(row["enabled"]) else "状态异常：请停止写入并复核",
            })
        return result

    def select_rule(self, rule_id: str) -> bool:
        if self._closed or self.unresolved or self._pending or self._dirty:
            self._status = "当前草稿或确认状态未结束；请先取消或完成当前操作。"
            return False
        try:
            row = self.service.get_rule(str(rule_id))
        except sqlite3.Error:
            self._status = "规则读取失败；未改变当前选择。"
            return False
        if row is None:
            self._status = "所选规则已不存在或已删除，请刷新列表。"
            return False
        if bool(row["enabled"]) or row["authorized_version"] is not None:
            self._status = "发现启用或已授权规则；为保持本实验只读安全，已阻止继续操作。"
            self._unresolved = {"operation": "unexpected_enabled_rule", "rule_id": str(rule_id)}
            return False
        self._generation += 1
        self._selected_id = str(rule_id)
        self._selected_version = int(row["version"])
        self._saved_name = str(row["name"])
        self._saved_description = str(row["description"])
        self._draft_name = self._saved_name
        self._draft_description = self._saved_description
        self._dirty = False
        self._status = f"已读取规则版本 v{self._selected_version}；规则保持禁用。"
        return True

    def begin_new(self) -> bool:
        if self._closed or self.unresolved or self._pending or self._dirty:
            self._status = "当前草稿或未决操作未结束；未创建新草稿。"
            return False
        self._generation += 1
        self._selected_id = ""
        self._selected_version = 0
        self._saved_name = ""
        self._saved_description = ""
        self._draft_name = ""
        self._draft_description = ""
        self._dirty = False
        self._status = "新规则草稿：固定为手动触发和本地记录，确认前不会写入。"
        return True

    def set_draft_name(self, value: str) -> None:
        if self._closed or self.unresolved:
            return
        self._draft_name = value if isinstance(value, str) else ""
        self._update_dirty()

    def set_draft_description(self, value: str) -> None:
        if self._closed or self.unresolved:
            return
        self._draft_description = value if isinstance(value, str) else ""
        self._update_dirty()

    def cancel_draft(self) -> bool:
        if self._closed or self.unresolved:
            return False
        self._pending = None
        self._generation += 1
        if self._selected_id:
            row = self.service.get_rule(self._selected_id)
            if row is None or int(row["version"]) != self._selected_version:
                self._selected_id = ""
                self._selected_version = 0
                self._saved_name = self._saved_description = ""
        self._draft_name = self._saved_name
        self._draft_description = self._saved_description
        self._dirty = False
        self._status = "草稿已取消；没有写入规则、审计或运行记录。"
        return True

    def prepare_save(self) -> str:
        if not self._can_prepare():
            return ""
        name = self._validate_text(self._draft_name, 100, required=True)
        description = self._validate_text(self._draft_description, 500, required=False)
        if name is None or description is None:
            self._status = "规则名称或说明无效；请检查长度与空字符。"
            return ""
        if self._selected_id and not self._dirty:
            self._status = "规则内容没有变化；未创建新版本或写入记录。"
            return ""
        if self.service.global_enabled():
            self._status = "自动化总开关不是关闭状态，已阻止规则写入。"
            return ""
        from super_brain.automation_rules import validate_definition

        try:
            definition = validate_definition(deepcopy(self.fixed_definition), self.store)
            before = self._capture_facts()
        except Exception:
            self._status = "规则预检失败；未创建确认，也未写入。"
            return ""
        token = str(uuid.uuid4())
        operation = "update" if self._selected_id else "create"
        self._pending = {
            "token": token, "operation": operation, "rule_id": self._selected_id,
            "expected_version": self._selected_version, "generation": self._generation,
            "name": name, "description": description, "definition": definition,
            "before": before,
        }
        self._status = (
            "请确认：仅在本次隔离数据库保存禁用规则配置；不启用、不调度、不执行。"
        )
        return token

    def prepare_delete(self) -> str:
        if not self._can_prepare() or not self._selected_id:
            self._status = "请先选择一条已保存的规则；未删除任何内容。"
            return ""
        try:
            row = self.service.get_rule(self._selected_id)
            before = self._capture_facts()
        except sqlite3.Error:
            self._status = "规则读取失败；没有创建删除确认。"
            return ""
        if row is None or int(row["version"]) != self._selected_version:
            self._status = "规则版本已变化；请刷新后重新确认删除。"
            return ""
        token = str(uuid.uuid4())
        self._pending = {
            "token": token, "operation": "delete", "rule_id": self._selected_id,
            "expected_version": self._selected_version, "generation": self._generation,
            "before": before,
        }
        self._status = "请确认软删除此规则；V1 会保留删除与审计历史。"
        return token

    def cancel_intent(self, token: str) -> bool:
        if not self._pending or str(token) != self._pending["token"]:
            return False
        self._pending = None
        self._status = "已取消确认；没有写入规则或审计记录。"
        return True

    def confirm_intent(self, token: str) -> bool:
        pending = self._pending
        if pending is None or str(token) != pending["token"]:
            # A stale callback must not clear or modify a newer confirmation.
            return False
        self._pending = None
        if self._closed or self.unresolved:
            self._status = "存在未决状态；已阻止确认。"
            return False
        if pending["generation"] != self._generation:
            self._status = "确认已过期；当前规则选择或草稿已变化。"
            return False
        try:
            if self.service.global_enabled():
                self._status = "自动化总开关已变化；确认失效且没有写入。"
                return False
            if self._capture_facts() != pending["before"]:
                self._status = "规则或运行数据已在外部变化；旧确认失效，请重新读取。"
                return False
        except sqlite3.Error:
            self._mark_unresolved(pending, None, None, phase="pre_write_read")
            self._status = "确认前数据库读取失败；写入尚未开始，操作已锁定等待只读核验。"
            return False

        result_id = None
        result_version = None
        try:
            if pending["operation"] == "create":
                result_id = self.service.create_rule(
                    pending["name"], pending["description"], pending["definition"],
                )
                result_version = 1
            elif pending["operation"] == "update":
                result_id = pending["rule_id"]
                result_version = self.service.update_rule(
                    result_id, pending["expected_version"], pending["name"],
                    pending["description"], pending["definition"],
                )
            elif pending["operation"] == "delete":
                result_id = pending["rule_id"]
                self.service.delete_rule(
                    result_id, pending["expected_version"], user_confirmed=True,
                )
                result_version = pending["expected_version"] + 1
            else:
                self._status = "不支持的规则操作；没有写入。"
                return False
            self._verify_operation(pending, result_id, result_version)
        except Exception as exc:
            if self._write_was_unchanged(pending["before"]):
                self._status = self._safe_failure(exc)
                return False
            self._mark_unresolved(pending, result_id, result_version)
            self._status = "规则写入后的事实无法完成核验；禁止重试，仅允许只读复核。"
            return False

        self._after_verified_write(pending, str(result_id), int(result_version or 0))
        if pending["operation"] == "delete":
            self._status = "规则已软删除并回读核验；删除历史保留，未触发或执行。"
        else:
            self._status = "规则配置已保存并回读；本地规则保持禁用，未触发或执行。"
        return True

    def review_unresolved(self) -> bool:
        unresolved = self._unresolved
        if unresolved is None or self._closed:
            return False
        pending = unresolved["intent"]
        if unresolved.get("phase") == "pre_write_read":
            try:
                current_facts = self._capture_facts()
            except Exception:
                self._status = "写入前读取失败后的只读核验仍不可用；操作继续锁定。"
                return False
            if current_facts != pending["before"]:
                self._status = "写入前读取失败后的只读核验与原状态不一致；无法证明操作未发生，写入锁继续保留。"
                return False
            self._unresolved = None
            self._status = "写入前读取失败；只读核验确认规则、审计与运行事实均未变化，没有发生本次操作。草稿保留，可重新预览。"
            return True
        result_id = unresolved.get("result_id")
        result_version = unresolved.get("result_version")
        try:
            if result_id is None and pending["operation"] == "create":
                before_ids = set(unresolved["before_ids"])
                candidates = [
                    row for row in self.service.list_rules(include_deleted=True)
                    if row["rule_id"] not in before_ids
                    and row["name"] == pending["name"]
                    and row["description"] == pending["description"]
                    and row["definition"] == pending["definition"]
                    and not bool(row["enabled"]) and row["authorized_version"] is None
                ]
                if len(candidates) != 1:
                    self._status = "只读复核未能唯一识别原操作结果；写入锁继续保留。"
                    return False
                result_id = str(candidates[0]["rule_id"])
                result_version = int(candidates[0]["version"])
            self._verify_operation(pending, result_id, result_version)
        except Exception:
            self._status = "只读复核仍无法证明原操作结果；写入锁继续保留。"
            return False
        self._unresolved = None
        self._after_verified_write(pending, str(result_id), int(result_version or 0))
        self._status = "原操作已通过独立只读事实核验；没有重试或新增写入。"
        return True

    def refresh(self) -> bool:
        if self._closed:
            return False
        try:
            rows = self.service.list_rules()
            if self._selected_id:
                row = self.service.get_rule(self._selected_id)
                if row is None:
                    self._selected_id = ""
                    self._selected_version = 0
                    self._saved_name = self._saved_description = ""
                    self._draft_name = self._draft_description = ""
                    self._dirty = False
                elif int(row["version"]) != self._selected_version:
                    if self._dirty:
                        self._status = "数据库版本已变化；保留当前草稿并阻止写入。"
                        return False
                    self.select_rule(self._selected_id)
            if any(bool(row["enabled"]) or row["authorized_version"] is not None for row in rows):
                self._unresolved = {"operation": "unexpected_enabled_rule"}
                self._status = "检测到非禁用规则；本实验写入已锁定。"
                return False
        except sqlite3.Error:
            self._status = "规则刷新失败；未改变数据库。"
            return False
        self._status = "规则列表已从隔离数据库重新读取。"
        return True

    def close(self) -> bool:
        if self._closed:
            return True
        if self.unresolved:
            self._status = "规则操作仍未解决；隔离数据库不得关闭。"
            return False
        self._pending = None
        self.service.release_worker_after_shutdown()
        self._closed = True
        return True

    def _can_prepare(self) -> bool:
        if self._closed or self.unresolved:
            self._status = "当前存在未决状态；已阻止新写入。"
            return False
        # A newly prepared preview replaces the previous one. Old tokens stay
        # invalid and cannot clear or consume the replacement confirmation.
        return True

    def _update_dirty(self) -> None:
        self._dirty = (
            self._draft_name != self._saved_name
            or self._draft_description != self._saved_description
        )

    @staticmethod
    def _validate_text(value: str, maximum: int, *, required: bool) -> str | None:
        if not isinstance(value, str):
            return None
        result = value.strip()
        if len(result) > maximum or "\x00" in result or (required and not result):
            return None
        return result

    def _capture_facts(self) -> dict[str, Any]:
        rows = self.service.list_rules(include_deleted=True)
        normalized = [
            (str(row["rule_id"]), str(row["name"]), str(row["description"]),
             int(row["version"]), bool(row["enabled"]), row["authorized_version"],
             row["deleted_at_utc"], json.dumps(row["definition"], ensure_ascii=False, sort_keys=True))
            for row in rows
        ]
        side_counts = self._side_effect_counts()
        audit_count = int(self.store.connection.execute(
            "SELECT COUNT(*) FROM automation_rule_audit"
        ).fetchone()[0])
        return {
            "rows": normalized,
            "side_counts": side_counts,
            "audit_count": audit_count,
            "global_enabled": self.service.global_enabled(),
        }

    def _side_effect_counts(self) -> dict[str, int]:
        return {
            table: int(self.store.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
            for table in self._SIDE_EFFECT_TABLES
        }

    def _write_was_unchanged(self, before: dict[str, Any]) -> bool:
        try:
            return self._capture_facts() == before
        except Exception:
            return False

    def _verify_operation(self, intent: dict[str, Any], result_id: str | None,
                          result_version: int | None) -> None:
        if not result_id or self.service.global_enabled():
            raise RuntimeError("global gate or operation identity mismatch")
        operation = intent["operation"]
        if operation in {"create", "update"}:
            row = self.service.get_rule(result_id)
            expected_version = 1 if operation == "create" else int(intent["expected_version"]) + 1
            if (row is None or row["name"] != intent["name"]
                    or row["description"] != intent["description"]
                    or int(row["version"]) != expected_version
                    or result_version != expected_version
                    or bool(row["enabled"]) or row["authorized_version"] is not None
                    or row["definition"] != intent["definition"]):
                raise RuntimeError("saved rule facts did not match the confirmed definition")
            expected_event = "rule_created" if operation == "create" else "rule_updated_approval_invalidated"
        elif operation == "delete":
            if self.service.get_rule(result_id) is not None:
                raise RuntimeError("soft-deleted rule is still active")
            row = next((item for item in self.service.list_rules(include_deleted=True)
                        if item["rule_id"] == result_id), None)
            expected_version = int(intent["expected_version"]) + 1
            if (row is None or not row["deleted_at_utc"] or bool(row["enabled"])
                    or row["authorized_version"] is not None or int(row["version"]) != expected_version
                    or result_version != expected_version):
                raise RuntimeError("soft-delete facts did not match the confirmed rule")
            expected_event = "rule_deleted_history_retained"
        else:
            raise RuntimeError("unknown rule operation")

        audit = self.store.connection.execute(
            "SELECT rule_version, action_type FROM automation_rule_audit "
            "WHERE rule_id=? AND event_name=? ORDER BY audit_id DESC LIMIT 1",
            (result_id, expected_event),
        ).fetchone()
        if (audit is None or int(audit["rule_version"]) != int(result_version or 0)
                or audit["action_type"] != "record_event"):
            raise RuntimeError("V1 audit event was not read back")
        if self._side_effect_counts() != intent["before"]["side_counts"]:
            raise RuntimeError("a rule write unexpectedly changed run/task facts")

    def _mark_unresolved(self, intent: dict[str, Any], result_id: str | None,
                         result_version: int | None, *,
                         phase: str = "post_write_unknown") -> None:
        self._unresolved = {
            "intent": deepcopy(intent), "result_id": result_id,
            "result_version": result_version,
            "phase": phase,
            "before_ids": [record[0] for record in intent["before"]["rows"]],
        }

    def _after_verified_write(self, intent: dict[str, Any], rule_id: str, version: int) -> None:
        self._generation += 1
        if intent["operation"] == "delete":
            self._selected_id = ""
            self._selected_version = 0
            self._saved_name = self._saved_description = ""
            self._draft_name = self._draft_description = ""
        else:
            self._selected_id = rule_id
            self._selected_version = version
            self._saved_name = intent["name"]
            self._saved_description = intent["description"]
            self._draft_name = self._saved_name
            self._draft_description = self._saved_description
        self._dirty = False

    @staticmethod
    def _safe_failure(exc: Exception) -> str:
        from super_brain.automation_rules import RuleAuthorizationError, RuleValidationError

        if isinstance(exc, RuleValidationError):
            return f"规则定义不符合 V1 规范；未保存。{exc}"
        if isinstance(exc, RuleAuthorizationError):
            return f"规则版本或权限校验拒绝了保存；未保存。{exc}"
        if isinstance(exc, sqlite3.Error):
            return "隔离数据库保存失败，已回读确认本次没有提交。"
        return "规则保存失败，已回读确认本次没有提交。"
