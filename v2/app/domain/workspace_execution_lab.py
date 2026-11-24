"""Single-target V1 workspace-launch experiment for an isolated Windows lab.

The adapter never accepts a path from QML. Its sole launch target is the
hash-pinned, checked-in smoke executable copied into this session's temporary
directory by the isolated resource owner. Plan, authorization, launch and
task/history facts remain owned by V1 WorkspaceService/TaskService.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import secrets
import threading
from typing import Any


_FIXTURE_SHA256 = "db374c2e6db8c372bd6393be5fad02c7dede91be960f17f4c61d1b5488540907"
_STILL_ACTIVE = 259


class WorkspaceExecutionLabAdapter:
    def __init__(self, workspace_core, plan_adapter, history_bridge, *, launcher_factory=None,
                 fixture_override=None):
        self.workspace_core = workspace_core
        self.plan = plan_adapter
        self.history = history_bridge
        self.fixture = (fixture_override if fixture_override is not None
                        else getattr(workspace_core, "_execution_fixture", None))
        self.user_application_adapter = getattr(workspace_core, "_user_application_adapter", None)
        self.enabled = self.fixture is not None and plan_adapter is not None
        self._launcher_factory = launcher_factory
        self._owner_thread = threading.get_ident()
        self._state = "idle" if self.enabled else "disabled"
        self._status = (
            "仅允许在隔离会话中启动一个已登记、已授权且经 V1 复核的目标。"
            if self.fixture and self.fixture.get("user_selected") else
            "仅允许通过保存配置、核对计划和明确授权启动一个固定测试目标。"
            if self.enabled else "工作空间真实启动仅在独立固定目标实验模式开放。"
        )
        self._token: str | None = None
        self._token_signature: tuple[Any, ...] | None = None
        self._request = None
        self._worker: threading.Thread | None = None
        self._worker_result: dict[str, Any] | None = None
        self._worker_error = False
        self._result: dict[str, Any] = {}
        self._close_blocked = False

    def _assert_owner(self):
        if threading.get_ident() != self._owner_thread:
            raise RuntimeError("工作空间执行状态只能由界面线程读取或修改。")

    @property
    def state(self) -> str:
        return self._state

    @property
    def status(self) -> str:
        return self._status

    @property
    def result(self) -> dict[str, Any]:
        return dict(self._result)

    @property
    def has_confirmation(self) -> bool:
        return bool(self._token)

    @property
    def can_prepare(self) -> bool:
        editor = self.workspace_core.editor
        return bool(
            self.enabled and bool(self.fixture and self.fixture.get("target_id"))
            and self._state not in {"starting", "running", "unknown"}
            and self.plan.can_generate and editor is not None
            and editor.saved is not None and not editor.dirty and not editor.stale
        )

    @property
    def navigation_blocked(self) -> bool:
        return self.enabled and self._state in {"starting", "running", "unknown"}

    @property
    def process_active(self) -> bool:
        facts = self._current_process_facts()
        return bool(facts and facts["active"] is True)

    @property
    def process_status_known(self) -> bool:
        process_id = self._result.get("process_id")
        if not process_id:
            return True
        facts = self._current_process_facts()
        return facts is not None and facts.get("active") is not None

    @property
    def can_close(self) -> bool:
        self._assert_owner()
        if self._worker is not None and self._worker.is_alive():
            return False
        if self._state in {"starting", "running", "unknown"}:
            return False
        if self.plan.has_unresolved_plan:
            return False
        if self._result and self._target_is_inside_owned_root():
            facts = self._current_process_facts()
            # The isolated owner must not delete a test executable while it is
            # running, or when the current PID/image cannot be distinguished.
            if self._result.get("process_created") is None:
                return False
            if self._result.get("process_id") and (facts is None or facts.get("active") is not False):
                return False
        # A durably verified external application owns its own lifetime. Closing
        # V2 may release V2's database and temporary directory, but never kills
        # or waits for that external process.
        return True

    def _target_is_inside_owned_root(self) -> bool:
        """Fail closed if path ownership cannot be established."""
        try:
            root = Path(self.workspace_core.isolated_root).resolve(strict=True)
            target = Path(str(self.fixture["executable_path"])).resolve(strict=True)
            target.relative_to(root)
            return True
        except ValueError:
            return False
        except (OSError, TypeError, KeyError, RuntimeError):
            return True

    def _current_process_facts(self) -> dict[str, Any] | None:
        process_id = self._result.get("process_id")
        if not process_id:
            return {"active": False, "image_path": None}
        facts = self._process_facts(process_id)
        if facts is None or facts.get("active") is not True:
            return facts
        image_path = facts.get("image_path")
        if not image_path:
            return {"active": None, "image_path": None}
        expected = os.path.normcase(os.path.normpath(str(self.fixture["canonical_path"])))
        actual = os.path.normcase(os.path.normpath(str(image_path)))
        if actual != expected:
            # A reused PID is not evidence that the launched target is still
            # alive. Keep the current state unknown for owned-resource cleanup.
            return {"active": None, "image_path": image_path}
        return facts

    @staticmethod
    def _sha256_file(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        return digest.hexdigest()

    def _assert_exact_fixture_workspace(self) -> tuple[str, int, int, tuple[Any, ...]]:
        if not self.enabled:
            raise ValueError("此会话没有固定启动目标；没有生成计划。")
        editor = self.workspace_core.editor
        fixture = self.fixture
        if editor is None or editor.saved is None or editor.selected_workspace_id is None:
            raise ValueError("请先选择已保存的隔离工作空间。")
        if editor.dirty:
            raise ValueError("存在未保存草稿；保存后才能生成启动预览。")
        if editor.stale:
            raise ValueError("工作空间版本需要重新核对；未生成启动预览。")
        if editor.selected_workspace_id != fixture["workspace_id"]:
            raise ValueError("本实验仅允许使用专门的合成启动验证工作空间。")
        snapshot = editor.saved
        if (snapshot.workspace_id != fixture["workspace_id"] or not snapshot.enabled
                or snapshot.version != editor.version):
            raise ValueError("工作空间身份、启用状态或版本不一致。")
        if len(snapshot.items) != 1:
            raise ValueError("本实验只允许一个应用目标；拒绝其他目标。")
        item = snapshot.items[0]
        if item.target_type != "application" or item.target_id != fixture["target_id"]:
            target_kind = "所选应用" if fixture.get("user_selected") else "固定测试目标"
            raise ValueError(f"工作空间目标不是本批{target_kind}。")

        target = self.workspace_core.tasks.store.get_application_target(fixture["target_id"])
        target_path = Path(str(fixture["executable_path"]))
        expected_hash = str(fixture.get("sha256") or "")
        digest = self._sha256_file(target_path) if target_path.is_file() and not target_path.is_symlink() else ""
        if (target is None or not bool(target["enabled"])
                or str(target["executable_path"]) != fixture["executable_path"]
                or str(target["canonical_path"]) != fixture["canonical_path"]
                or str(target["file_identity_json"]) != fixture["file_identity_json"]
                or not expected_hash or digest != expected_hash
                or (not fixture.get("user_selected") and expected_hash != _FIXTURE_SHA256)):
            raise ValueError("所选应用身份或内容已变化；拒绝预览和启动。")
        if fixture.get("user_selected"):
            if self.user_application_adapter is None:
                raise ValueError("本机应用登记适配器不可用；启动保持锁定。")
            self.user_application_adapter._assert_registered_target(require_authorized=True, verify_content=False)
        authorized = self.workspace_core.tasks.permissions.check_application_launch(
            "app.launch", int(fixture["target_id"]),
        )
        if (authorized.executable_path != fixture["executable_path"]
                or authorized.canonical_path != fixture["canonical_path"]
                or dict(authorized.file_identity) != json.loads(fixture["file_identity_json"])):
            raise ValueError("应用身份或逐项目标权限已变化；拒绝预览和启动。")
        current = self.workspace_core.editor.repository.get_workspace(snapshot.workspace_id)
        if current != snapshot:
            raise ValueError("数据库中的已保存配置与页面不一致；请重新读取。")
        grant_row = self.workspace_core.tasks.store.connection.execute(
            "SELECT enabled, updated_at_utc FROM permission_grants "
            "WHERE target_id=? AND skill_id='app.launch' AND permission='application.launch' ORDER BY id LIMIT 2",
            (int(fixture["target_id"]),),
        ).fetchall()
        if len(grant_row) != 1 or not bool(grant_row[0]["enabled"]):
            raise ValueError("当前没有唯一且有效的应用启动授权。")
        grant_facts = (
            self.user_application_adapter._read_target_facts(int(fixture["target_id"]))
            if fixture.get("user_selected") and self.user_application_adapter is not None
            else None
        )
        if fixture.get("user_selected") and (
            not grant_facts or not grant_facts["grant"]
            or int(grant_facts["target"]["enabled"]) != 1
            or not grant_facts.get("grant_epoch")
        ):
            raise ValueError("逐项目标授权事实与最新 V1 审计不一致；拒绝旧预览。")
        signature = (
            snapshot.workspace_id, snapshot.version,
            tuple((x.target_type, x.target_id) for x in snapshot.items),
            str(target["canonical_path"]), str(target["file_identity_json"]),
            expected_hash, str(grant_row[0]["updated_at_utc"]),
            int(grant_facts["grant_epoch"]) if grant_facts else None,
        )
        return snapshot.workspace_id, snapshot.version, int(fixture["target_id"]), signature

    def prepare_preview(self) -> bool:
        self._assert_owner()
        self._token = None
        self._token_signature = None
        if not self.can_prepare:
            self._status = "当前状态不允许生成启动预览；先解决草稿、冲突或未决操作。"
            return False
        try:
            self._assert_exact_fixture_workspace()
        except Exception as exc:
            self._status = str(exc)[:220]
            self._state = "failed"
            return False
        view = self.plan.generate()
        preview = self.plan._preview
        if (view is None or preview is None or view.lifecycle != "awaiting_authorization"
                or len(preview.items) != 1
                or preview.items[0].target_type != "application"
                or preview.items[0].target_id != self.fixture["target_id"]
                or preview.items[0].state != "ready"
                or preview.items[0].target_path != self.fixture["executable_path"]):
            self._state = "failed"
            self._status = self.plan.status or "V1 预检未通过；没有授权或启动。"
            return False
        _workspace_id, _version, _target_id, signature = self._assert_exact_fixture_workspace()
        self._token_signature = signature + (preview.run_id, preview.task_id)
        self._state = "awaiting_authorization"
        self._status = (
            (
                "V1 已核对一个明确选择的本机应用。"
                if self.fixture.get("user_selected")
                else "V1 已核对一个固定合成目标。"
            )
            + "计划写入了临时任务、逐项预检和审计记录；"
            "当前仍未授权、未启动。"
        )
        return True

    def issue_confirmation(self) -> str:
        self._assert_owner()
        if (not self.enabled or self._state != "awaiting_authorization"
                or self.plan.lifecycle != "awaiting_authorization" or self._token_signature is None):
            self._status = "没有有效的待授权启动预览。"
            return ""
        try:
            _workspace_id, _version, _target_id, signature = self._assert_exact_fixture_workspace()
        except Exception as exc:
            self._state = "stale"
            self._status = str(exc)[:220]
            self.plan.recheck()
            return ""
        preview = self.plan._preview
        if self._token_signature != signature + (preview.run_id, preview.task_id):
            self._state = "stale"
            self._status = "计划或目标身份已变化；旧确认不可使用。"
            return ""
        self._token = secrets.token_urlsafe(32)
        return self._token

    def cancel_confirmation(self, token: str) -> bool:
        self._assert_owner()
        if not self._token or not secrets.compare_digest(self._token, str(token or "")):
            self._status = "确认令牌已过期；未执行操作。"
            return False
        self._token = None
        self._token_signature = None
        self._status = "已取消授权确认窗口；计划仍待处理，未授权、未启动。请另行取消计划或返回预览。"
        return True

    def sync_plan_state(self) -> bool:
        """Expire execution consent when its exact V1 plan leaves confirmation."""
        self._assert_owner()
        if self._state not in {"awaiting_authorization", "stale"}:
            return False
        lifecycle = self.plan.lifecycle
        if lifecycle == "awaiting_authorization" or (
            self._state == "stale" and lifecycle == "stale"
        ):
            return False
        self._token = None
        self._token_signature = None
        mapping = {
            "cancelled": ("cancelled", "V1 已核验预览取消；没有授权或启动。"),
            "partial_cancelled": ("cancelled", "V1 已核验预览取消；没有授权或启动。"),
            "stale": ("stale", "工作空间或目标状态已变化；旧预览和授权已失效。"),
            "unknown": ("unknown", "预览状态未知；启动授权已失效，等待只读核验。"),
            "failed": ("failed", "V1 未能生成可确认的启动计划；没有授权或启动。"),
        }
        self._state, self._status = mapping.get(
            lifecycle, ("stale", "计划已不再处于待确认状态；旧授权已失效。"),
        )
        return True

    def confirm_and_start(self, token: str) -> bool:
        self._assert_owner()
        supplied = str(token or "")
        if not self._token or not secrets.compare_digest(self._token, supplied):
            self._status = "确认已过期或已使用；没有重复提交。"
            return False
        self._token = None
        signature = self._token_signature
        self._token_signature = None
        if self._state != "awaiting_authorization" or self.plan.lifecycle != "awaiting_authorization":
            self._status = "计划已变化或结束；没有授权或启动。"
            return False
        try:
            _workspace_id, _version, _target_id, current_signature = self._assert_exact_fixture_workspace()
        except Exception as exc:
            self.plan.recheck()
            self._state = "stale"
            self._status = str(exc)[:220]
            return False
        preview = self.plan._preview
        if signature != current_signature + (preview.run_id, preview.task_id):
            self._state = "stale"
            self._status = "工作空间版本、目标身份或预览发生变化；旧确认已拒绝。"
            return False
        # Recheck the V1 plan and authorization immediately before consuming the
        # workspace permission token. This also invalidates changed app grants.
        if not self.plan.recheck():
            self._state = "stale" if self.plan.lifecycle == "stale" else "unknown"
            self._status = self.plan.status
            return False
        try:
            request = self.plan.workspace_service.approve_launch(preview, user_confirmed=True)
            if request is None:
                self.plan.set_execution_lifecycle(
                    "execution_cancelled", "V1 没有签发启动授权；计划未进入执行。",
                )
                self._state = "cancelled"
                self._status = self.plan.status
                return False
            self._request = request
            launch_target = "所选应用" if self.fixture.get("user_selected") else "固定测试目标"
            self.plan.set_execution_lifecycle(
                "execution_running", f"用户已确认授权；V1 正在复核一次性授权并启动{launch_target}。",
            )
            self._state = "starting"
            launcher = self._make_launcher()
            self._worker = threading.Thread(
                target=self._execute_worker, args=(request, launcher),
                name="zhangdeng-v2-workspace-launch-lab", daemon=False,
            )
            self._worker.start()
            self._state = "running"
            self._status = (
                "V1 已取得一次性授权；所选应用正在由工作线程启动。"
                if self.fixture.get("user_selected") else
                "V1 已取得一次性授权；固定测试目标正在由工作线程启动。"
            )
            return True
        except Exception:
            self._state = "unknown"
            self._status = "授权或启动响应未能确认；状态保持 UNKNOWN，不会自动重试。"
            try:
                self.plan.set_execution_lifecycle("execution_unknown", self._status)
            except Exception:
                pass
            return False

    def _make_launcher(self):
        if self._launcher_factory is not None:
            return self._launcher_factory()
        from super_brain.launcher import WindowsApplicationLauncher
        return WindowsApplicationLauncher(observation_milliseconds=250)

    def _execute_worker(self, request, launcher) -> None:
        try:
            if self.fixture and self.fixture.get("user_selected"):
                adapter = self.user_application_adapter
                if adapter is None:
                    raise RuntimeError("selected application verifier is unavailable")
                with adapter.pin_file_for_launch():
                    if not adapter.validate_file_fingerprint():
                        raise RuntimeError("selected executable fingerprint changed before V1 claim")
                    self._worker_result = self.plan.workspace_service.execute_launch_request(request, launcher)
            else:
                self._worker_result = self.plan.workspace_service.execute_launch_request(request, launcher)
        except Exception:
            self._worker_error = True

    def poll(self) -> bool:
        self._assert_owner()
        worker = self._worker
        if worker is not None and worker.is_alive():
            return False
        if self._state not in {"running", "starting"} or worker is None:
            return False
        worker.join(0)
        if self._worker_error:
            self._state = "unknown"
            self._status = "启动工作线程返回异常；结果保持 UNKNOWN。请使用只读核验，不会自动重试。"
            self.plan.set_execution_lifecycle("execution_unknown", self._status)
            return True
        try:
            verified = self._verify_execution_facts()
        except Exception:
            verified = None
        if verified is None:
            self._state = "unknown"
            self._status = "独立数据库回读或任务/审计/进程事实不完整；UNKNOWN，禁止重试。"
            self.plan.set_execution_lifecycle("execution_unknown", self._status)
            return True

        self._result = verified
        self._worker_error = False
        self._state = str(verified["state"])
        state_map = {
            "completed": (
                "execution_completed",
                "V1 已确认所选应用进程曾创建；任务、运行、事件和审计已独立回读。"
                "当前是否仍在运行请以进程状态为准；进程创建不表示应用已完全加载。"
                if self.fixture.get("user_selected") else
                "V1 已确认固定测试进程曾创建；任务、运行、事件和审计已独立回读。",
            ),
            "partial_success": ("execution_partial_success", "任务存在部分结果；已独立回读，不会自动重试。"),
            "failed": (
                "execution_failed",
                "V1 记录启动尝试失败；" + (
                    "已证明曾创建进程，但首次观察未确认其持续运行；" + (
                        f"当前已退出，退出码 {verified.get('exit_code')}。"
                        if verified.get("process_active") is False else
                        "当前仍运行。" if verified.get("process_active") is True else
                        "当前运行状态无法核验。"
                    )
                    if verified.get("process_created") is True else
                    "V1 明确记录启动请求未提交，未创建进程。"
                    if verified.get("process_created") is False else
                    "V1 没有提供可独立确认的进程创建事实；不会显示为成功。"
                ),
            ),
            "cancelled": ("execution_cancelled", "V1 记录本次启动已取消；没有显示为成功。"),
        }
        plan_state, self._status = state_map.get(
            self._state, ("execution_unknown", "执行状态未知；需要只读核查，不会自动重试。"),
        )
        self.plan.set_execution_lifecycle(plan_state, self._status)
        if self.history is not None:
            self.history.refreshForWorkspace(self._request.workspace_id)
        return True

    def recheck(self) -> bool:
        self._assert_owner()
        if self._state != "unknown" or self._worker is not None and self._worker.is_alive():
            self._status = "当前没有可独立复核的已结束 UNKNOWN 启动。"
            return False
        try:
            verified = self._verify_execution_facts()
        except Exception:
            verified = None
        if verified is None:
            self._status = "只读核验仍无法证明完整结果；UNKNOWN 锁保持有效。"
            return False
        self._result = verified
        self._worker_error = False
        self._state = str(verified["state"])
        plan_state = {
            "completed": "execution_completed", "partial_success": "execution_partial_success",
            "failed": "execution_failed", "cancelled": "execution_cancelled",
        }.get(self._state)
        if plan_state is None:
            self._state = "unknown"
            self._status = "只读事实无法归入安全终态；UNKNOWN 锁保持有效。"
            return False
        self._status = "独立只读核验确认 V1 任务与启动结果；没有重放或重新启动。"
        self.plan.set_execution_lifecycle(plan_state, self._status)
        if self.history is not None:
            self.history.refreshForWorkspace(self._request.workspace_id)
        return True

    def _verify_execution_facts(self) -> dict[str, Any] | None:
        request = self._request
        if request is None or self._worker is None:
            return None
        from super_brain.storage import LocalStore
        path = self.workspace_core.isolated_database_path
        if path is None:
            return None
        verify_store = LocalStore(path)
        try:
            task = verify_store.get_task(request.task_id)
            run = verify_store.workspace_run(request.run_id)
            items = verify_store.workspace_run_items(request.run_id)
            events = verify_store.task_events(request.task_id)
            if (task is None or run is None or str(run["task_id"]) != request.task_id
                    or str(run["workspace_id"]) != request.workspace_id
                    or int(run["workspace_version"]) != request.workspace_version
                    or str(task["skill_id"]) != "workspace.launch"):
                return None
            if len(items) != 1 or str(items[0]["target_type"]) != "application" \
                    or int(items[0]["target_id"]) != int(self.fixture["target_id"]) \
                    or str(items[0]["target_path"]) != str(self.fixture["executable_path"]):
                return None
            item = items[0]
            child_id = str(item["child_task_id"] or "")
            child = verify_store.get_task(child_id) if child_id else None
            if child is None or int(child["target_id"] or -1) != int(self.fixture["target_id"]):
                return None
            child_events = verify_store.task_events(child_id)
            child_event_names = {str(event["event_name"]) for event in child_events}
            audits = [row for row in verify_store.permission_audit(limit=500)
                      if str(row["task_id"] or "") in {request.task_id, child_id}]
            parent_approved = any(
                str(row["task_id"]) == request.task_id
                and str(row["action"]) == "workspace_user_confirmation"
                and str(row["decision"]) == "approved"
                and str(row["permission"]) == "workspace.launch"
                for row in audits
            )
            child_approved = any(
                str(row["task_id"]) == child_id
                and str(row["action"]) == "user_confirmation"
                and str(row["decision"]) == "approved"
                and str(row["permission"]) == "application.launch"
                for row in audits
            )
            gate_approved = any(
                self._is_v1_execution_gate_audit(row, child_id, int(self.fixture["target_id"]))
                for row in audits
            )
            parent_finish = any(str(event["event_name"]) in {
                "workspace_run_finished", "workspace_run_cancelled", "workspace_worker_failed",
            } for event in events)
            if not (parent_approved and child_approved and gate_approved and parent_finish
                    and "execution_attempt_claimed" in child_event_names):
                return None

            result = {}
            try:
                result = json.loads(str(child["result_json"] or "{}"))
            except (TypeError, ValueError):
                return None
            expected_identity = json.loads(self.fixture["file_identity_json"])
            live_target = verify_store.get_application_target(int(self.fixture["target_id"]))
            if (live_target is None or not bool(live_target["enabled"])
                    or str(live_target["canonical_path"]) != self.fixture["canonical_path"]
                    or json.loads(str(live_target["file_identity_json"])) != expected_identity):
                return None

            run_state, task_state, item_state = (
                str(run["state"]), str(task["status"]), str(item["state"]),
            )
            if (run_state == "completed" and task_state == "completed" and item_state == "completed"
                    and bool(item["request_submitted"]) and bool(item["process_confirmed_running"])
                    and result.get("launch_request") == "submitted"
                    and result.get("process_confirmed_running") is True):
                process_id = int(result.get("process_id") or 0)
                if process_id <= 0:
                    return None
                process_facts = self._process_facts(process_id)
                image_verified = False
                process_active = None
                if process_facts is not None:
                    process_active = bool(process_facts.get("active"))
                    actual_image = process_facts.get("image_path")
                    if process_active and actual_image:
                        expected_image = os.path.normcase(os.path.normpath(self.fixture["canonical_path"]))
                        normalized_image = os.path.normcase(os.path.normpath(actual_image))
                        # An active reused PID cannot be attributed to this
                        # launch; retain UNKNOWN instead of claiming it is alive.
                        if normalized_image != expected_image:
                            return None
                        image_verified = True
                    elif process_active:
                        process_active = None
                return {
                    "state": "completed", "task_state": task_state,
                    "run_state": run_state, "item_state": item_state,
                    "process_id": process_id, "process_created": True,
                    "process_active": process_active,
                    "process_image_verified": image_verified,
                    "event_count": len(events), "audit_count": len(audits),
                    "target_count": 1,
                }
            if (run_state in {"partial_failure", "failed"} and task_state == "failed"
                    and item_state == "failed" and child["status"] == "failed"
                    and bool(item["request_submitted"])
                    and not bool(item["process_confirmed_running"])
                    and result.get("launch_request") == "submitted"
                    and result.get("process_confirmed_running") is False
                    and isinstance(result.get("process_id"), int)
                    and int(result["process_id"]) > 0
                    and isinstance(result.get("exit_code"), int)
                    and "launch_not_confirmed" in child_event_names):
                process_id = int(result["process_id"])
                process_facts = self._process_facts(process_id)
                process_active = None
                image_verified = False
                if process_facts is not None:
                    if process_facts.get("active") is False:
                        process_active = False
                    elif process_facts.get("active") is True:
                        actual_image = process_facts.get("image_path")
                        expected_image = os.path.normcase(os.path.normpath(self.fixture["canonical_path"]))
                        if actual_image:
                            normalized_image = os.path.normcase(os.path.normpath(actual_image))
                            if normalized_image == expected_image:
                                process_active = True
                                image_verified = True
                        # An active PID with a different image may have been
                        # reused; do not attribute it to this launch.
                return {
                    "state": "failed", "task_state": task_state,
                    "run_state": run_state, "item_state": item_state,
                    "process_id": process_id, "process_created": True,
                    "process_active": process_active,
                    "process_image_verified": image_verified,
                    "exit_code": int(result["exit_code"]),
                    "event_count": len(events), "audit_count": len(audits),
                    "target_count": 1,
                }
            if (run_state in {"partial_failure", "failed"} and task_state == "failed"
                    and item_state == "failed" and child["status"] == "failed"
                    and item["request_submitted"] == 0
                    and item["process_confirmed_running"] == 0
                    and result.get("launch_request") == "not_submitted"
                    and result.get("process_confirmed_running") is False
                    and result.get("process_id") is None
                    and "launch_not_confirmed" in child_event_names):
                return {"state": "failed", "task_state": task_state,
                        "run_state": run_state, "item_state": item_state,
                        "process_id": None, "process_created": False,
                        "process_active": False, "exit_code": result.get("exit_code"),
                        "event_count": len(events), "audit_count": len(audits),
                        "target_count": 1}
            if run_state in {"partial_failure", "failed"} and task_state == "failed" \
                    and item_state == "failed" and "launch_failed" in child_event_names \
                    and child["status"] == "failed":
                return {"state": "failed", "task_state": task_state,
                        "run_state": run_state, "item_state": item_state,
                        # The V1 failure event does not persist a CreateProcess
                        # outcome. A terminal task failure is known, but absence
                        # of a PID is not proof that no process was created.
                        "process_id": None, "process_created": None,
                        "process_active": None, "exit_code": None,
                        "event_count": len(events), "audit_count": len(audits),
                        "target_count": 1}
            if run_state == "cancelled" and task_state == "cancelled":
                return {"state": "cancelled", "task_state": task_state,
                        "run_state": run_state, "item_state": item_state,
                        "process_id": None, "process_created": False,
                        "process_active": False, "exit_code": None,
                        "event_count": len(events), "audit_count": len(audits),
                        "target_count": 1}
            return None
        finally:
            verify_store.close()

    @staticmethod
    def _is_v1_execution_gate_audit(row: Any, child_id: str, target_id: int) -> bool:
        """Match PermissionService.claim_application_launch's persisted audit contract."""
        return (
            str(row["task_id"]) == child_id
            and str(row["action"]) == "execution_gate"
            # PermissionService.claim_application_launch persists "approved";
            # it consumes the one-time token but does not use a "claimed" decision.
            and str(row["decision"]) == "approved"
            and str(row["permission"]) == "application.launch"
            and int(row["target_id"] or -1) == target_id
        )

    @staticmethod
    def _process_facts(process_id: object) -> dict[str, Any] | None:
        if not process_id or os.name != "nt":
            return None if process_id else {"active": False, "image_path": None}
        import ctypes
        from ctypes import wintypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        open_process = kernel32.OpenProcess
        open_process.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        open_process.restype = wintypes.HANDLE
        get_exit_code = kernel32.GetExitCodeProcess
        get_exit_code.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        get_exit_code.restype = wintypes.BOOL
        close_handle = kernel32.CloseHandle
        close_handle.argtypes = [wintypes.HANDLE]
        close_handle.restype = wintypes.BOOL
        query_image = kernel32.QueryFullProcessImageNameW
        query_image.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                ctypes.POINTER(wintypes.DWORD)]
        query_image.restype = wintypes.BOOL
        handle = open_process(0x1000, False, int(process_id))
        if not handle:
            # ERROR_INVALID_PARAMETER means the OS no longer has this PID.
            # Access denied and all other errors remain unknown/fail-closed.
            return ({"active": False, "image_path": None}
                    if ctypes.get_last_error() == 87 else None)
        try:
            code = wintypes.DWORD()
            if not get_exit_code(handle, ctypes.byref(code)):
                return None
            buffer = ctypes.create_unicode_buffer(32768)
            length = wintypes.DWORD(len(buffer))
            if not query_image(handle, 0, buffer, ctypes.byref(length)):
                return None
            return {"active": int(code.value) == _STILL_ACTIVE,
                    "image_path": buffer.value}
        finally:
            close_handle(handle)

    @staticmethod
    def _process_active(process_id: object) -> bool | None:
        facts = WorkspaceExecutionLabAdapter._process_facts(process_id)
        return facts["active"] if facts is not None else None

    def prepare_close(self) -> bool:
        self._assert_owner()
        if self.can_close:
            return True
        if self._state == "unknown":
            self._status = "UNKNOWN 尚未通过独立只读核验；拒绝关闭并保留隔离数据库。"
        elif self._worker is not None and self._worker.is_alive():
            launch_target = "所选应用" if self.fixture.get("user_selected") else "固定目标"
            self._status = f"{launch_target}仍在启动任务中；等待 V1 任务回读后再关闭。"
        elif self.plan.has_unresolved_plan:
            self._status = "启动计划仍待处理；请先明确取消并核验，临时数据库不会关闭。"
        elif self._target_is_inside_owned_root() and self._result:
            if self._result.get("process_created") is None:
                self._status = "启动尝试已结束，但进程创建事实不完整；拒绝清理其所在临时目录。"
            elif not self.process_status_known:
                self._status = "测试进程当前状态无法核验；拒绝清理其所在临时目录。"
            elif self.process_active:
                self._status = "测试进程仍运行；等待其自然退出后再清理临时目录。"
        return False
