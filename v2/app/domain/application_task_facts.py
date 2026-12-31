"""Bounded, snapshot-consistent verification of V1 application task facts."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Mapping

_SKILL = "app.launch"
_PERMISSION = "application.launch"
_READ_LIMIT = 33
_SIMULATION_SCENARIOS = {"success", "failure", "not_submitted", "unconfirmed", "unknown"}


def _details(value: object) -> dict[str, object] | None:
    if not isinstance(value, str) or len(value) > 8192:
        return None
    try:
        parsed = json.loads(value)
    except (TypeError, ValueError, json.JSONDecodeError):
        return None
    return parsed if isinstance(parsed, dict) else None


def _snapshot(store, task_id: str):
    path = Path(store.database_path).resolve(strict=True)
    uri = path.as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True, timeout=3.0)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA query_only = ON")
        connection.execute("PRAGMA busy_timeout = 3000")
        connection.execute("BEGIN")
        task = connection.execute("SELECT * FROM tasks WHERE task_id = ? LIMIT 1", (task_id,)).fetchone()
        if task is None:
            connection.rollback()
            return None, [], []
        events = connection.execute(
            """SELECT id, previous_status, status, event_name, occurred_at_utc, details_json
                 FROM task_events WHERE task_id = ? ORDER BY id LIMIT ?""",
            (task_id, _READ_LIMIT),
        ).fetchall()
        audits = connection.execute(
            """SELECT id, task_id, skill_id, permission, target_id, action, decision,
                      occurred_at_utc, details_json
                 FROM permission_audit WHERE task_id = ? ORDER BY id LIMIT ?""",
            (task_id, _READ_LIMIT),
        ).fetchall()
        connection.commit()
        return task, list(events), list(audits)
    finally:
        connection.close()


def verify_application_task(
    store,
    task_id: str,
    target_id: int,
    canonical_path: str,
    executable_path: str,
    *,
    allow_simulation: bool = False,
    scenario: str | None = None,
) -> dict[str, object]:
    """Verify exact V1 task, ordered event chain and ordered permission audit chain.

    Event and audit order is checked independently by each table's integer ID. No
    causal ordering is inferred by comparing IDs or wall-clock timestamps across
    the two tables.
    """
    try:
        task, events, audits = _snapshot(store, task_id)
    except (OSError, sqlite3.Error, ValueError, RuntimeError):
        return {"verified": False, "reason": "任务一致快照不可读取"}
    if task is None:
        return {"verified": False, "reason": "任务记录不可读取"}
    if len(events) >= _READ_LIMIT or len(audits) >= _READ_LIMIT:
        return {"verified": False, "reason": "任务事件或审计超出核验上限"}
    try:
        common = bool(
            str(task["task_id"]) == task_id
            and str(task["skill_id"]) == _SKILL
            and task["target_id"] is not None and int(task["target_id"]) == target_id
            and str(task["origin"]) == "user"
            and str(task["target_path"]) == executable_path
        )
    except (KeyError, TypeError, ValueError):
        common = False
    if not common:
        return {"verified": False, "reason": "任务身份或目标路径不一致"}

    event_facts: list[tuple[str | None, str, str, dict[str, object] | None]] = []
    for row in events:
        detail = _details(row["details_json"])
        event_facts.append((
            None if row["previous_status"] is None else str(row["previous_status"]),
            str(row["status"]), str(row["event_name"]), detail,
        ))
    audit_facts: list[tuple[str, str, dict[str, object] | None]] = []
    for row in audits:
        detail = _details(row["details_json"])
        try:
            valid = bool(
                str(row["task_id"]) == task_id
                and str(row["skill_id"]) == _SKILL
                and str(row["permission"]) == _PERMISSION
                and row["target_id"] is not None and int(row["target_id"]) == target_id
                and detail is not None
            )
        except (KeyError, TypeError, ValueError):
            valid = False
        if not valid:
            return {"verified": False, "reason": "权限审计身份或结构不一致"}
        audit_facts.append((str(row["action"]), str(row["decision"]), detail))

    if not event_facts or not audit_facts:
        return {"verified": False, "reason": "任务事件或权限审计缺失"}
    if any(fact[3] is None for fact in event_facts):
        return {"verified": False, "reason": "任务事件详情损坏"}

    def is_event_prefix(chain) -> bool:
        if len(chain) > len(event_facts):
            return False
        for got, expected in zip(event_facts, chain):
            prev, status, name, required_details = expected
            if (got[0], got[1], got[2]) != (prev, status, name):
                return False
            if required_details is not None and any(got[3].get(k) != v for k, v in required_details.items()):
                return False
        return True

    def is_event_chain(chain) -> bool:
        return len(chain) == len(event_facts) and is_event_prefix(chain)

    def is_audit_prefix(chain) -> bool:
        if len(chain) > len(audit_facts):
            return False
        for got, expected in zip(audit_facts, chain):
            action, decision, required_details = expected
            if (got[0], got[1]) != (action, decision):
                return False
            if required_details is not None and any(got[2].get(k) != v for k, v in required_details.items()):
                return False
            if action in {"preflight", "user_confirmation"} and got[2].get("canonical_path") != canonical_path:
                return False
        return True

    def is_audit_chain(chain) -> bool:
        return len(chain) == len(audit_facts) and is_audit_prefix(chain)

    task_status = str(task["status"])
    authorization = str(task["authorization_decision"])
    attempted = task["execution_attempted_at_utc"] is not None
    base_events = [
        (None, "pending", "task_created", {"skill_id": _SKILL, "origin": "user", "target_id": target_id}),
        ("pending", "awaiting_authorization", "preview_created", {"command_id": _SKILL}),
    ]
    preflight = [("preflight", "awaiting_user_confirmation", None)]
    base_audits = preflight

    if is_event_chain(base_events) and is_audit_chain(base_audits):
        if task_status == "awaiting_authorization" and authorization == "pending" and not attempted and task["result_json"] is None:
            return {"verified": True, "label": "等待授权；尚未确认", "status": task_status,
                    "authorization_decision": authorization, "execution_attempted": False,
                    "created_at": str(task["created_at_utc"]), "events": [x[2] for x in event_facts],
                    "result_category": ""}

    denied_events = base_events + [
        ("awaiting_authorization", "failed", "authorization_failed", None),
    ]
    denied_audits = [("execution_gate", "denied", None)]
    if (is_event_chain(denied_events) and is_audit_chain(denied_audits)
            and task_status == "failed" and authorization == "denied" and not attempted):
        return {"verified": True, "label": "预检受限；V1 已记录失败事实", "status": task_status,
                "authorization_decision": authorization, "execution_attempted": False,
                "created_at": str(task["created_at_utc"]), "events": [x[2] for x in event_facts],
                "result_category": ""}

    approved_event = ("awaiting_authorization", "pending", "execution_approved_waiting", None)
    approved_audit = ("user_confirmation", "approved", None)
    approved_events = base_events + [approved_event]
    approved_audits = base_audits + [approved_audit]
    if is_event_chain(approved_events) and is_audit_chain(approved_audits):
        if task_status == "pending" and authorization == "approved" and not attempted and task["result_json"] is None:
            return {"verified": True, "label": "等待协调准入；未尝试执行", "status": task_status,
                    "authorization_decision": authorization, "execution_attempted": False,
                    "created_at": str(task["created_at_utc"]), "events": [x[2] for x in event_facts],
                    "result_category": ""}

    cancelled_waiting_events = approved_events + [("pending", "cancelled", "task_cancelled", None)]
    cancelled_waiting_audits = approved_audits + [("user_cancel", "denied", None)]
    if (is_event_chain(cancelled_waiting_events) and is_audit_chain(cancelled_waiting_audits)
            and task_status == "cancelled" and authorization == "denied" and not attempted
            and task["result_json"] is None):
        return {"verified": True, "label": "授权演练已记录；未尝试执行，任务已取消",
                "status": task_status, "authorization_decision": authorization,
                "execution_attempted": False, "created_at": str(task["created_at_utc"]),
                "events": [x[2] for x in event_facts], "result_category": ""}

    cancelled_before_approval = base_events + [("awaiting_authorization", "cancelled", "task_cancelled", None)]
    cancelled_before_audits = base_audits + [("user_cancel", "denied", None)]
    if (is_event_chain(cancelled_before_approval) and is_audit_chain(cancelled_before_audits)
            and task_status == "cancelled" and authorization == "denied" and not attempted):
        return {"verified": True, "label": "已取消；未授权且未尝试执行", "status": task_status,
                "authorization_decision": authorization, "execution_attempted": False,
                "created_at": str(task["created_at_utc"]), "events": [x[2] for x in event_facts],
                "result_category": ""}

    user_cancelled = base_events + [("awaiting_authorization", "cancelled", "user_cancelled", None)]
    user_cancelled_audits = base_audits + [("user_confirmation", "denied", None)]
    if (is_event_chain(user_cancelled) and is_audit_chain(user_cancelled_audits)
            and task_status == "cancelled" and authorization == "denied" and not attempted):
        return {"verified": True, "label": "已取消；未授权且未尝试执行", "status": task_status,
                "authorization_decision": authorization, "execution_attempted": False,
                "created_at": str(task["created_at_utc"]), "events": [x[2] for x in event_facts],
                "result_category": ""}

    if allow_simulation:
        claimed_event = ("pending", "running", "execution_attempt_claimed", {"target_id": target_id})
        gate_ok_audit = ("execution_gate", "approved", None)
        if is_event_prefix(approved_events + [claimed_event]) and is_audit_prefix(approved_audits + [gate_ok_audit]):
            if not attempted or authorization != "approved":
                return {"verified": False, "reason": "V1 执行门事件与任务消费标记矛盾"}
            if (task_status == "running" and task["result_json"] is None
                    and is_event_chain(approved_events + [claimed_event])
                    and is_audit_chain(approved_audits + [gate_ok_audit])):
                return {"verified": True, "label": "执行门已消费；模拟结果待核验", "status": task_status,
                        "authorization_decision": authorization, "execution_attempted": True,
                        "created_at": str(task["created_at_utc"]), "events": [x[2] for x in event_facts],
                        "result_category": ""}

            terminal_event = event_facts[-1]
            event_name = terminal_event[2]
            result = _details(task["result_json"])
            if result is None:
                return {"verified": False, "reason": "终止任务缺少结构化结果"}
            if event_name == "launch_outcome_unknown" and task_status == "failed":
                result_audit = audit_facts[-1] if len(audit_facts) > len(approved_audits) + 1 else None
                audit_detail = result_audit[2] if result_audit else None
                observed_scenario = scenario
                if observed_scenario is None and isinstance(audit_detail, dict):
                    observed_scenario = audit_detail.get("scenario")
                if observed_scenario not in _SIMULATION_SCENARIOS:
                    return {"verified": False, "reason": "未知结果缺少合法的原始模拟场景"}
                unknown_audits = approved_audits + [gate_ok_audit, ("simulation_result", "unknown", {
                    "execution_mode": "fixed_test_substitute", "scenario": observed_scenario, "category": "unknown",
                })]
                if (is_event_chain(approved_events + [claimed_event, ("running", "failed", "launch_outcome_unknown", None)])
                        and is_audit_chain(unknown_audits)
                        and attempted and authorization == "approved"
                        and result.get("outcome") == "unknown_needs_review"
                        and result.get("category") == "fixed_test_substitute_unknown"):
                    return {"verified": True, "label": "执行结果未知；需要人工核查，不会重试", "status": task_status,
                            "authorization_decision": authorization, "execution_attempted": True,
                            "created_at": str(task["created_at_utc"]), "events": [x[2] for x in event_facts],
                            "result_category": "unknown", "scenario": str(observed_scenario)}

            if event_name in {"local_operation_completed", "local_operation_failed"} and task_status in {"completed", "failed"}:
                category = result.get("category")
                success = event_name == "local_operation_completed" and task_status == "completed"
                expected_event_status = "completed" if success else "failed"
                if ((success and category == "simulated_success")
                        or (not success and category in {"simulated_failure", "simulated_not_submitted", "simulated_unconfirmed"})):
                    result_audit = audit_facts[-1] if len(audit_facts) > len(approved_audits) + 1 else None
                    audit_detail = result_audit[2] if result_audit else None
                    observed_scenario = scenario
                    if observed_scenario is None and isinstance(audit_detail, dict):
                        observed_scenario = audit_detail.get("scenario")
                    scenario_category = {
                        "success": "simulated_success",
                        "failure": "simulated_failure",
                        "not_submitted": "simulated_not_submitted",
                        "unconfirmed": "simulated_unconfirmed",
                    }
                    if (observed_scenario not in scenario_category
                            or scenario_category[observed_scenario] != category):
                        return {"verified": False, "reason": "模拟场景与结果类别不一致"}
                    category_audit = ("simulation_result", str(category), {
                        "execution_mode": "fixed_test_substitute", "scenario": observed_scenario,
                        "category": category,
                    })
                    final_event = ("running", expected_event_status, event_name, {"category": category})
                    if (is_event_chain(approved_events + [claimed_event, final_event])
                            and is_audit_chain(approved_audits + [gate_ok_audit, category_audit])
                            and attempted and authorization == "approved"):
                        expected_success = category == "simulated_success"
                        if expected_success != success:
                            return {"verified": False, "reason": "模拟结果类别与任务状态矛盾"}
                        label_map = {
                            "simulated_success": "模拟成功：固定测试替身已返回；没有真实程序运行",
                            "simulated_failure": "模拟失败：固定测试替身已返回失败；没有真实程序运行",
                            "simulated_not_submitted": "模拟请求未提交；没有真实程序运行",
                            "simulated_unconfirmed": "模拟已提交但结果未确认；没有真实程序运行",
                        }
                        return {"verified": True, "label": label_map[str(category)], "status": task_status,
                                "authorization_decision": authorization, "execution_attempted": True,
                                "created_at": str(task["created_at_utc"]), "events": [x[2] for x in event_facts],
                                "result_category": str(category), "scenario": str(observed_scenario)}

        gate_denied_event = ("running", "failed", "execution_gate_rejected", None)
        gate_denied_audit = ("execution_gate", "denied", None)
        if (attempted and task_status == "failed"
                and authorization == "denied"
                and is_event_chain(approved_events + [claimed_event, gate_denied_event])
                and is_audit_chain(approved_audits + [gate_denied_audit])):
            return {"verified": True, "label": "消费后门槛拒绝；测试替身未调用", "status": task_status,
                    "authorization_decision": authorization, "execution_attempted": True,
                    "created_at": str(task["created_at_utc"]), "events": [x[2] for x in event_facts],
                    "result_category": "gate_denied"}

    return {"verified": False, "label": "未知：任务、事件、审计或结果事实存在矛盾",
            "status": task_status, "authorization_decision": authorization,
            "execution_attempted": attempted, "created_at": str(task["created_at_utc"]),
            "events": [x[2] for x in event_facts], "result_category": ""}


def verify_real_application_launch_task(
    store, task_id: str, target_id: int, canonical_path: str, executable_path: str,
) -> dict[str, object]:
    """Independently verify one real V1 app.launch task and its ordered evidence."""
    try:
        task, events, audits = _snapshot(store, task_id)
    except (OSError, sqlite3.Error, ValueError, RuntimeError):
        return {"verified": False, "reason": "任务一致快照不可读取"}
    if task is None or len(events) >= _READ_LIMIT or len(audits) >= _READ_LIMIT:
        return {"verified": False, "reason": "任务记录缺失或超过核验上限"}
    try:
        if not (
            str(task["task_id"]) == task_id
            and str(task["skill_id"]) == _SKILL
            and task["target_id"] is not None and int(task["target_id"]) == target_id
            and str(task["origin"]) == "user"
            and str(task["target_path"]) == executable_path
        ):
            return {"verified": False, "reason": "任务身份或目标路径不一致"}
        event_rows = [
            (None if row["previous_status"] is None else str(row["previous_status"]),
             str(row["status"]), str(row["event_name"]), _details(row["details_json"]))
            for row in events
        ]
        audit_rows = [
            (str(row["task_id"]), str(row["skill_id"]), str(row["permission"]),
             int(row["target_id"]) if row["target_id"] is not None else None,
             str(row["action"]), str(row["decision"]), _details(row["details_json"]))
            for row in audits
        ]
    except (KeyError, TypeError, ValueError):
        return {"verified": False, "reason": "任务事件或审计结构损坏"}
    if any(row[3] is None for row in event_rows) or any(row[6] is None for row in audit_rows):
        return {"verified": False, "reason": "任务事件或审计详情损坏"}
    common_events = [
        (None, "pending", "task_created", {"skill_id": _SKILL, "origin": "user", "target_id": target_id}),
        ("pending", "awaiting_authorization", "preview_created", {"command_id": _SKILL}),
    ]
    if len(event_rows) < 2 or any(
        (got[0], got[1], got[2]) != (expected[0], expected[1], expected[2])
        or any(got[3].get(key) != value for key, value in expected[3].items())
        for got, expected in zip(event_rows[:2], common_events)
    ):
        return {"verified": False, "reason": "V1 任务起始事件链不一致"}
    common_audits = [
        ("preflight", "awaiting_user_confirmation"),
        ("user_confirmation", "approved"),
        ("execution_gate", "approved"),
    ]
    if len(audit_rows) != 3 or any(
        row[0] != task_id or row[1] != _SKILL or row[2] != _PERMISSION
        or row[3] != target_id or (row[4], row[5]) != expected
        or row[6].get("canonical_path") != canonical_path
        for row, expected in zip(audit_rows, common_audits)
    ):
        return {"verified": False, "reason": "V1 权限审计链不一致"}
    if len(event_rows) < 3 or (
        event_rows[2][0], event_rows[2][1], event_rows[2][2]
    ) != ("awaiting_authorization", "pending", "execution_approved_waiting"):
        return {"verified": False, "reason": "V1 本次确认事件缺失"}
    if (event_rows[2][3].get("target_path") != executable_path
            or str(task["authorization_decision"]) != "approved"):
        return {"verified": False, "reason": "V1 确认目标或权限状态不一致"}
    if len(event_rows) == 3 and str(task["status"]) == "pending":
        return {"verified": True, "state": "pending", "label": "等待 V1 执行准入",
                "execution_attempted": False, "process_created": False, "process_id": None,
                "process_active": False}
    claimed = ("pending", "running", "execution_attempt_claimed")
    if len(event_rows) < 4 or event_rows[3][:3] != claimed or event_rows[3][3].get("target_id") != target_id:
        return {"verified": False, "reason": "V1 一次性执行门事实缺失"}
    if task["execution_attempted_at_utc"] is None:
        return {"verified": False, "reason": "执行门事件与 V1 消费标记不一致"}
    if len(event_rows) == 4 and str(task["status"]) == "running":
        return {"verified": True, "state": "running", "label": "V1 执行中；结果尚未落盘",
                "execution_attempted": True, "process_created": None, "process_id": None,
                "process_active": None}
    if len(event_rows) != 5:
        return {"verified": False, "reason": "V1 终止事件数量不一致"}
    terminal = event_rows[-1]
    result = _details(task["result_json"])
    if result is None:
        return {"verified": False, "reason": "V1 终止任务缺少结构化结果"}
    event_name = terminal[2]
    status = str(task["status"])
    if event_name == "launch_outcome_unknown" and status == "failed":
        if (terminal[:3] != ("running", "failed", "launch_outcome_unknown")
                or result.get("launch_request") != "unknown"
                or result.get("outcome") != "unknown_needs_review"):
            return {"verified": False, "reason": "UNKNOWN 事件与结果事实不一致"}
        return {"verified": True, "state": "unknown", "label": "UNKNOWN：需只读核查，不会重试",
                "execution_attempted": True, "process_created": None, "process_id": None,
                "process_active": None}
    if status == "completed" and event_name == "launch_request_completed":
        pid = result.get("process_id")
        if (terminal[:3] != ("running", "completed", "launch_request_completed")
                or result.get("launch_request") != "submitted"
                or result.get("process_confirmed_running") is not True
                or type(pid) is not int or pid <= 0):
            return {"verified": False, "reason": "已完成状态与进程创建结果不一致"}
        return {"verified": True, "state": "completed", "label": "已核验创建进程",
                "execution_attempted": True, "process_created": True, "process_id": pid,
                "process_active": None, "exit_code": result.get("exit_code")}
    if status == "failed" and event_name == "launch_not_confirmed":
        pid = result.get("process_id")
        if terminal[:3] != ("running", "failed", "launch_not_confirmed"):
            return {"verified": False, "reason": "启动失败事件链不一致"}
        if result.get("launch_request") == "not_submitted" and result.get("process_confirmed_running") is False:
            if pid is not None:
                return {"verified": False, "reason": "未提交启动却出现进程身份"}
            return {"verified": True, "state": "failed", "label": "V1 已核验未提交启动",
                    "execution_attempted": True, "process_created": False, "process_id": None,
                    "process_active": False}
        if (result.get("launch_request") == "submitted"
                and result.get("process_confirmed_running") is False
                and type(pid) is int and pid > 0):
            return {"verified": True, "state": "failed", "label": "进程已创建但未确认仍在运行",
                    "execution_attempted": True, "process_created": True, "process_id": pid,
                    "process_active": None, "exit_code": result.get("exit_code")}
    return {"verified": False, "reason": "V1 任务、事件、权限或执行结果事实矛盾"}
