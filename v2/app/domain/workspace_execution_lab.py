"""V1 workspace-launch experiment for an isolated Windows lab.

The adapter never accepts a path from QML. Fixed-target mode remains a single
hash-pinned test executable; user-selected mode validates every registered
application and submits one ordered V1 workspace request. Plan, authorization,
launch and task/history facts remain owned by V1 services.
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


class _PinnedWorkspaceLauncher:
    """Apply each explicitly registered file identity at V1's per-item launch gate."""

    def __init__(self, adapter, delegate):
        self._adapter = adapter
        self._delegate = delegate

    def launch(self, authorization):
        target_id = int(authorization.application.target_id)
        record = self._adapter._record(target_id)
        if record is None:
            raise RuntimeError("V1 requested a target that was not explicitly registered in this session")
        if (str(authorization.application.executable_path) != str(record["path"])
                or str(authorization.application.canonical_path) != str(record["canonical"])
                or dict(authorization.application.file_identity) != dict(record["identity"])):
            raise RuntimeError("V1 launch authorization does not match the selected target identity")
        with self._adapter.pin_file_for_launch(target_id):
            if not self._adapter.validate_file_fingerprint(target_id):
                raise RuntimeError("selected executable fingerprint changed before V1 process creation")
            return self._delegate.launch(authorization)


class WorkspaceExecutionLabAdapter:
    def __init__(self, workspace_core, plan_adapter, history_bridge, *, launcher_factory=None,
                 fixture_override=None, persistent_restore=False):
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
        self._expected_target_ids: tuple[tuple[str, int], ...] = ()
        self._restored_recovery = False
        self._restored_run_ids: tuple[str, ...] = ()
        if persistent_restore and self.enabled:
            self._restore_persisted_execution_state()

    def _read_persisted_execution_state(self) -> tuple[bool, tuple[str, ...]]:
        """Return whether persisted runs across the owned store are terminal and consistent."""
        store = getattr(getattr(self.workspace_core, "tasks", None), "store", None)
        history = getattr(self.history, "adapter", None) or self.history
        if store is None or history is None:
            return False, ()
        try:
            workspaces = store.workspaces(limit=501)
            if len(workspaces) >= 501:
                return False, ("workspace_history_limit",)
            rows_by_workspace = []
            total_runs = 0
            for workspace in workspaces:
                workspace_id = str(workspace["workspace_id"])
                rows = store.workspace_runs(workspace_id, limit=1001)
                if len(rows) > 1000:
                    return False, tuple(str(row["run_id"]) for row in rows[:1000])
                total_runs += len(rows)
                if total_runs > 1000:
                    return False, ("run_history_limit",)
                rows_by_workspace.append((workspace_id, rows))
            unresolved: list[str] = []
            before_all = int(store.connection.total_changes)
            for workspace_id, rows in rows_by_workspace:
                for run_row in rows:
                    run = dict(run_row)
                    run_id, task_id = str(run.get("run_id") or ""), str(run.get("task_id") or "")
                    if (not run_id or not task_id or str(run.get("workspace_id") or "") != workspace_id
                            or str(run.get("state") or "") not in {"completed", "partial_failure", "failed", "cancelled"}):
                        unresolved.append(run_id or "unknown")
                        continue
                    task = store.get_task(task_id)
                    linked = store.workspace_run_by_task(task_id)
                    items = store.workspace_run_items(run_id)
                    events = store.task_events(task_id)
                    audits, audit_complete = history._read_task_audits(task_id)
                    if (task is None or linked is None or str(linked["run_id"]) != run_id
                            or str(task["task_id"]) != task_id or int(store.connection.total_changes) != before_all):
                        unresolved.append(run_id)
                        continue
                    detail = history._build_detail(run_row, task, items, events, audits, audit_complete)
                    if detail.consistency not in {"consistent_recorded_state", "verified_cancelled"}:
                        unresolved.append(run_id)
            if int(store.connection.total_changes) != before_all:
                return False, tuple(run_id for _workspace, rows in rows_by_workspace
                                    for row in rows for run_id in [str(row["run_id"])])
            return not unresolved, tuple(unresolved)
        except Exception:
            return False, ()

    def _restore_persisted_execution_state(self) -> None:
        resolved, run_ids = self._read_persisted_execution_state()
        if not resolved:
            self._restored_recovery = True
            self._restored_run_ids = run_ids
            self._state = "unknown"
            self._status = (
                "发现上次会话未能证明为终态的工作空间任务；没有自动启动或重放。"
                "请在任务历史中核对，未能独立证明前不会允许新计划或退出。"
            )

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
        if (not self.enabled or self._state in {"starting", "running", "unknown"}
                or not self.plan.can_generate or editor is None or editor.saved is None
                or editor.dirty or editor.stale):
            return False
        if self.fixture and self.fixture.get("user_selected"):
            return bool(editor.saved.items and all(
                (item.target_type == "application" and self.user_application_adapter is not None
                 and self.user_application_adapter._record(int(item.target_id)) is not None)
                or (item.target_type == "directory"
                    and self._expected_target_facts(int(item.target_id), "directory") is not None)
                for item in editor.saved.items
            ))
        return bool(self.fixture and self.fixture.get("target_id") and len(editor.saved.items) == 1)

    @property
    def cancellation_requested(self) -> bool:
        """Read the V1 run flag; never infer cancellation from a click alone."""
        request = self._request
        if request is None:
            return False
        try:
            row = self.workspace_core.tasks.store.workspace_run(str(request.run_id))
            return bool(row is not None and row["state"] == "running"
                        and row["cancellation_requested"])
        except Exception:
            return False

    @property
    def can_cancel_remaining(self) -> bool:
        self._assert_owner()
        request = self._request
        worker = self._worker
        if (not self.enabled or self._state != "running" or request is None
                or worker is None or not worker.is_alive() or self.cancellation_requested):
            return False
        try:
            run = self.workspace_core.tasks.store.workspace_run(str(request.run_id))
            task = self.workspace_core.tasks.store.get_task(str(request.task_id))
            return bool(run is not None and task is not None
                        and str(run["run_id"]) == str(request.run_id)
                        and str(run["workspace_id"]) == str(request.workspace_id)
                        and int(run["workspace_version"]) == int(request.workspace_version)
                        and run["state"] == "running" and task["status"] == "running"
                        and not bool(run["cancellation_requested"]))
        except Exception:
            return False

    def cancel_remaining(self) -> bool:
        """Ask V1 to stop future workspace items; never terminate started apps."""
        self._assert_owner()
        if not self.can_cancel_remaining:
            self._status = "当前没有可取消的后续目标；没有重复提交取消请求。"
            return False
        request = self._request
        try:
            self.plan.workspace_service.cancel(str(request.run_id))
            run = self.workspace_core.tasks.store.workspace_run(str(request.run_id))
            task = self.workspace_core.tasks.store.get_task(str(request.task_id))
            if (run is None or task is None or str(run["run_id"]) != str(request.run_id)
                    or str(run["workspace_id"]) != str(request.workspace_id)
                    or int(run["workspace_version"]) != int(request.workspace_version)):
                raise RuntimeError("run_identity_mismatch")
            if bool(run["cancellation_requested"]) and str(run["state"]) == "running":
                self._status = (
                    "V1 已记录取消后续目标请求；当前已提交的外部操作不会回滚或被终止，"
                    "正在等待逐项结果回读。"
                )
                return True
            if str(run["state"]) in {"cancelled", "partial_failure", "completed", "failed"}:
                self._status = "执行已在取消请求前结束；请刷新并核对逐项结果。"
                return False
            raise RuntimeError("cancellation_not_verified")
        except Exception:
            self._status = "取消请求或其数据库事实无法确认；执行仍受保护，请等待只读回读。"
            return False

    @property
    def navigation_blocked(self) -> bool:
        return bool(self.enabled and (
            self._state in {"starting", "running", "unknown"}
            or (self.plan is not None and self.plan.has_unresolved_plan)
        ))

    @property
    def process_active(self) -> bool:
        results = self._result.get("item_results", ())
        if results:
            return any(bool((facts := self._current_process_facts(
                item.get("process_id"), item.get("target_id"))) and facts.get("active") is True)
                       for item in results if item.get("process_id"))
        facts = self._current_process_facts()
        return bool(facts and facts.get("active") is True)

    @property
    def process_status_known(self) -> bool:
        results = self._result.get("item_results", ())
        if not results:
            if self._state not in {"completed", "failed", "partial_success", "cancelled"}:
                return True
            process_id = self._result.get("process_id")
            if not process_id:
                return self._result.get("process_created") is not None
            facts = self._current_process_facts()
            return facts is not None and facts.get("active") is not None
        for item in results:
            if item.get("target_type") == "directory":
                if item.get("shell_request_submitted") is None:
                    return False
                continue
            process_id = item.get("process_id")
            if not process_id:
                if item.get("process_created") is None:
                    return False
                continue
            facts = self._current_process_facts(process_id, int(item["target_id"]))
            if facts is None or facts.get("active") is None:
                return False
        return True

    @property
    def can_close(self) -> bool:
        self._assert_owner()
        if self._worker is not None and self._worker.is_alive():
            return False
        stopped_unknown = False
        if self._state == "unknown":
            # Closing does not settle or replay the plan. Require independently
            # verified durable terminal records and a bound request or restore.
            resolved, _ = self._read_persisted_execution_state()
            request = self._request
            if resolved and request is not None and self._result:
                try:
                    row = self.workspace_core.tasks.store.workspace_run(str(request.run_id))
                    stopped_unknown = bool(row and str(row["task_id"]) == str(request.task_id)
                                           and str(row["workspace_id"]) == str(request.workspace_id))
                except Exception:
                    stopped_unknown = False
            elif resolved and self._restored_recovery and self._restored_run_ids and request is None:
                stopped_unknown = True
        if self._state in {"starting", "running"} or self._state == "unknown" and not stopped_unknown:
            return False
        if self.plan.has_unresolved_plan and not (
                stopped_unknown and self.plan.lifecycle == "execution_unknown"):
            return False
        for item in self._result.get("item_results", ()):
            if item.get("target_type") == "directory":
                continue
            target_id = int(item["target_id"])
            if not self._target_is_inside_owned_root(target_id, str(item.get("target_type") or "application")):
                continue
            if item.get("process_created") is None:
                return False
            process_id = item.get("process_id")
            if process_id:
                facts = self._current_process_facts(process_id, target_id)
                if facts is None or facts.get("active") is not False:
                    return False
        if self._result and not self._result.get("item_results") and self._target_is_inside_owned_root():
            if self._result.get("process_created") is None:
                return False
            if self._result.get("process_id"):
                facts = self._current_process_facts()
                if facts is None or facts.get("active") is not False:
                    return False
        # A durably verified external application owns its own lifetime. Closing
        # V2 may release V2's database and temporary directory, but never kills
        # or waits for that external process.
        return True

    def _target_is_inside_owned_root(self, target_id: int | None = None,
                                     target_type: str = "application") -> bool:
        """Fail closed if path ownership cannot be established."""
        # Directory targets are user-selected Explorer locations. V2 does not
        # own their lifetime and must never treat them as a temporary executable.
        if target_type == "directory":
            return False
        try:
            root = Path(self.workspace_core.isolated_root).resolve(strict=True)
            record = self.user_application_adapter._record(target_id) if (
                self.fixture.get("user_selected") and self.user_application_adapter is not None and target_id
            ) else None
            target_path = record["path"] if record else self.fixture["executable_path"]
            target = Path(str(target_path)).resolve(strict=True)
            target.relative_to(root)
            return True
        except ValueError:
            return False
        except (OSError, TypeError, KeyError, RuntimeError):
            return True

    def _current_process_facts(self, process_id=None, target_id: int | None = None) -> dict[str, Any] | None:
        process_id = process_id or self._result.get("process_id")
        if not process_id:
            return {"active": False, "image_path": None}
        facts = self._process_facts(process_id)
        if facts is None or facts.get("active") is not True:
            return facts
        image_path = facts.get("image_path")
        if not image_path:
            return {"active": None, "image_path": None}
        record = self.user_application_adapter._record(target_id) if (
            self.fixture.get("user_selected") and self.user_application_adapter is not None and target_id
        ) else None
        expected_path = record["canonical"] if record else self.fixture["canonical_path"]
        expected = os.path.normcase(os.path.normpath(str(expected_path)))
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

    def _assert_exact_fixture_workspace(self) -> tuple[str, int, tuple[tuple[str, int], ...], tuple[Any, ...]]:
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
        if not fixture.get("user_selected") and editor.selected_workspace_id != fixture["workspace_id"]:
            raise ValueError("本实验仅允许使用专门的合成启动验证工作空间。")
        snapshot = editor.saved
        if (snapshot.workspace_id != editor.selected_workspace_id or not snapshot.enabled
                or snapshot.version != editor.version):
            raise ValueError("工作空间身份、启用状态或版本不一致。")
        target_ids = tuple((str(item.target_type), int(item.target_id)) for item in snapshot.items)
        from super_brain.automation import WorkspaceService
        if (not target_ids or len(target_ids) > int(WorkspaceService.MAX_ITEMS)
                or any(kind not in {"application", "directory"} for kind, _ in target_ids)
                or (not fixture.get("user_selected") and any(kind != "application" for kind, _ in target_ids))):
            raise ValueError("工作空间目标为空、超出 V1 合同或含有未开放项目；整体启动被阻断。")
        if len(set(target_ids)) != len(target_ids):
            raise ValueError("工作空间含重复目标；V1 目标身份核验拒绝继续。")
        target_signatures = []
        store = self.workspace_core.tasks.store
        for target_type, target_id in target_ids:
            if target_type == "directory":
                facts = self._expected_target_facts(target_id, "directory")
                if facts is None:
                    raise ValueError("目录身份、独立打开授权或登记状态已变化；整体启动被阻断。")
                directory = store.get_file_directory(target_id)
                grant_rows = store.connection.execute(
                    "SELECT enabled, updated_at_utc FROM file_directory_grants "
                    "WHERE directory_id=? AND skill_id='filesystem.open_directory' "
                    "AND permission='filesystem.open_directory' ORDER BY id LIMIT 2",
                    (target_id,),
                ).fetchall()
                if (directory is None or not bool(directory["enabled"])
                        or str(directory["canonical_path"]) != facts["path"]
                        or json.loads(str(directory["directory_identity_json"])) != facts["identity"]
                        or len(grant_rows) != 1 or not bool(grant_rows[0]["enabled"])):
                    raise ValueError("目录登记、身份或唯一打开授权与 V1 事实不一致；整体启动被阻断。")
                authorized_path, _ = self.workspace_core.tasks.permissions.check_file_directory(
                    "filesystem.open_directory", target_id, "filesystem.open_directory",
                )
                if str(authorized_path) != facts["path"]:
                    raise ValueError("目录授权核验结果与预览身份不一致；整体启动被阻断。")
                target_signatures.append((
                    target_type, target_id, facts["path"],
                    json.dumps(facts["identity"], sort_keys=True), facts["directory_key"],
                    str(grant_rows[0]["updated_at_utc"]),
                ))
                continue

            if fixture.get("user_selected"):
                adapter = self.user_application_adapter
                if adapter is None:
                    raise ValueError("本机应用登记适配器不可用；启动保持锁定。")
                adapter._assert_registered_target(
                    target_id=target_id, require_authorized=True, verify_content=True,
                )
                record = adapter._record(target_id)
                if record is None:
                    raise ValueError("工作空间包含未由本次会话登记的应用；整体启动被阻断。")
                expected_path = str(record["path"])
                expected_canonical = str(record["canonical"])
                expected_identity = dict(record["identity"])
                expected_hash = str(record["sha256"])
            else:
                if target_id != int(fixture["target_id"]) or len(target_ids) != 1:
                    raise ValueError("固定测试模式只允许一个固定测试目标；拒绝其他目标。")
                expected_path = str(fixture["executable_path"])
                expected_canonical = str(fixture["canonical_path"])
                expected_identity = json.loads(str(fixture["file_identity_json"]))
                expected_hash = str(fixture.get("sha256") or "")
                target_path = Path(expected_path)
                digest = self._sha256_file(target_path) if target_path.is_file() and not target_path.is_symlink() else ""
                if not expected_hash or digest != expected_hash or expected_hash != _FIXTURE_SHA256:
                    raise ValueError("固定测试目标身份或内容已变化；拒绝预览和启动。")

            target = store.get_application_target(target_id)
            if (target is None or not bool(target["enabled"])
                    or str(target["executable_path"]) != expected_path
                    or str(target["canonical_path"]) != expected_canonical
                    or json.loads(str(target["file_identity_json"])) != expected_identity):
                raise ValueError("逐项应用身份或启用状态已变化；整个工作空间启动被阻断。")
            authorized = self.workspace_core.tasks.permissions.check_application_launch("app.launch", target_id)
            if (authorized.executable_path != expected_path
                    or authorized.canonical_path != expected_canonical
                    or dict(authorized.file_identity) != expected_identity):
                raise ValueError("逐项应用权限与身份不一致；整体启动被阻断。")
            grant_row = store.connection.execute(
                "SELECT enabled, updated_at_utc FROM permission_grants "
                "WHERE target_id=? AND skill_id='app.launch' AND permission='application.launch' ORDER BY id LIMIT 2",
                (target_id,),
            ).fetchall()
            if len(grant_row) != 1 or not bool(grant_row[0]["enabled"]):
                raise ValueError("至少一个目标没有唯一有效的独立启动授权；未生成整体预览。")
            grant_facts = (
                self.user_application_adapter._read_target_facts(target_id)
                if fixture.get("user_selected") and self.user_application_adapter is not None
                else None
            )
            if fixture.get("user_selected") and (
                not grant_facts or not grant_facts["grant"]
                or not grant_facts["target"]["enabled"] or not grant_facts.get("grant_epoch")
            ):
                raise ValueError("逐项目标授权事实与最新审计不一致；整体启动被阻断。")
            target_signatures.append((
                target_type, target_id, expected_path, expected_canonical,
                json.dumps(expected_identity, sort_keys=True), expected_hash,
                str(grant_row[0]["updated_at_utc"]),
                int(grant_facts["grant_epoch"]) if grant_facts else None,
            ))
        current = self.workspace_core.editor.repository.get_workspace(snapshot.workspace_id)
        if current != snapshot:
            raise ValueError("数据库中的已保存配置与页面不一致；请重新读取。")
        signature = (
            snapshot.workspace_id, snapshot.version,
            tuple((x.target_type, x.target_id) for x in snapshot.items),
            tuple(target_signatures),
        )
        return snapshot.workspace_id, snapshot.version, target_ids, signature

    def prepare_preview(self) -> bool:
        self._assert_owner()
        self._token = None
        self._token_signature = None
        self._result = {}
        self._expected_target_ids = ()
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
                or len(preview.items) != len(self.workspace_core.editor.saved.items)
                or tuple((item.target_type, int(item.target_id)) for item in preview.items)
                   != tuple((item.target_type, int(item.target_id))
                            for item in self.workspace_core.editor.saved.items)
                or any(item.target_type not in {"application", "directory"} or item.state != "ready"
                       for item in preview.items)
                or any(
                    str(item.target_path) != str((self._expected_target_facts(
                        int(item.target_id), str(item.target_type),
                    ) or {}).get("path", ""))
                    for item in preview.items
                )):
            self._state = "failed"
            self._status = self.plan.status or "V1 预检未通过；没有授权或启动。"
            return False
        _workspace_id, _version, target_ids, signature = self._assert_exact_fixture_workspace()
        self._expected_target_ids = target_ids
        self._token_signature = signature + (preview.run_id, preview.task_id)
        self._state = "awaiting_authorization"
        self._status = (
            f"V1 已按工作空间保存顺序核对 {len(target_ids)} 个应用或目录目标及各自权限。"
            "计划已写入临时任务、逐项预检和审计记录；当前仍未执行。"
        )
        return True

    def issue_confirmation(self) -> str:
        self._assert_owner()
        if (not self.enabled or self._state != "awaiting_authorization"
                or self.plan.lifecycle != "awaiting_authorization" or self._token_signature is None):
            self._status = "没有有效的待授权启动预览。"
            return ""
        try:
            _workspace_id, _version, _target_ids, signature = self._assert_exact_fixture_workspace()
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
            _workspace_id, _version, _target_ids, current_signature = self._assert_exact_fixture_workspace()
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

    def make_workflow_launcher(self):
        """Create the same pinned V1 launcher used by user-selected workspace runs."""
        if (not self.enabled or not self.fixture or not self.fixture.get("user_selected")
                or self.user_application_adapter is None):
            raise RuntimeError("workflow workspace launch requires the persistent selected-application authorization gate")
        return _PinnedWorkspaceLauncher(self.user_application_adapter, self._make_launcher())

    def _execute_worker(self, request, launcher) -> None:
        try:
            if self.fixture and self.fixture.get("user_selected"):
                adapter = self.user_application_adapter
                if adapter is None:
                    raise RuntimeError("selected application verifier is unavailable")
                checked_launcher = _PinnedWorkspaceLauncher(adapter, launcher)
                self._worker_result = self.plan.workspace_service.execute_launch_request(request, checked_launcher)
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
                "V1 已独立回读逐项目标结果；应用进程与目录 Shell 请求分别按其真实合同解释。"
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
        if self._restored_recovery:
            resolved, remaining = self._read_persisted_execution_state()
            if not resolved:
                self._restored_run_ids = remaining
                self._status = "持久历史仍包含待授权、未终结或证据不一致记录；只读核验未解锁，也没有写入或重放。"
                return False
            self._restored_recovery = False
            self._restored_run_ids = ()
            self._state = "idle"
            self._status = "只读历史核验确认此前所有工作空间记录均为一致终态；没有重放或新建任务。"
            return True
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
            expected_ids = tuple(self._expected_target_ids)
            if not expected_ids or len(items) != len(expected_ids):
                return None
            if tuple((str(row["target_type"]), int(row["target_id"])) for row in items) != expected_ids:
                return None
            if tuple(int(row["item_index"]) for row in items) != tuple(range(len(expected_ids))):
                return None
            persisted_counts: dict[str, int] = {}
            for row in items:
                item_state = str(row["state"])
                persisted_counts[item_state] = persisted_counts.get(item_state, 0) + 1
            if self._worker_result is not None:
                if (str(self._worker_result.get("run_id")) != request.run_id
                        or str(self._worker_result.get("state")) != str(run["state"])
                        or self._worker_result.get("items") != persisted_counts):
                    return None
            else:
                # A response can be lost after V1 commits the run. In that
                # case only the independently read task result and ordered
                # item rows may recover it; never infer success from the
                # missing worker response or submit the request again.
                if not self._worker_error:
                    return None
                try:
                    persisted_task_result = json.loads(str(task["result_json"] or "{}"))
                except (TypeError, ValueError):
                    return None
                if (not isinstance(persisted_task_result, dict)
                        or persisted_task_result.get("workspace_run") != str(run["state"])
                        or persisted_task_result.get("items") != persisted_counts):
                    return None

            child_ids = {str(item["child_task_id"] or "") for item in items}
            audits = [row for row in verify_store.permission_audit(limit=5000)
                      if str(row["task_id"] or "") == request.task_id
                      or str(row["task_id"] or "") in child_ids]
            parent_approved = any(
                str(row["task_id"]) == request.task_id
                and str(row["action"]) == "workspace_user_confirmation"
                and str(row["decision"]) == "approved"
                and str(row["permission"]) == "workspace.launch"
                for row in audits
            )
            parent_finish = any(str(event["event_name"]) in {
                "workspace_run_finished", "workspace_run_cancelled", "workspace_worker_failed",
            } for event in events)
            if not (parent_approved and parent_finish):
                return None

            outcomes: list[dict[str, Any]] = []
            for row in items:
                target_type = str(row["target_type"])
                target_id = int(row["target_id"])
                expected = self._expected_target_facts(target_id, target_type)
                if expected is None or target_type not in {"application", "directory"}:
                    return None
                if str(row["target_path"]) != expected["path"]:
                    return None
                if target_type == "directory":
                    if not self._verify_directory_target_facts(verify_store, target_id, expected):
                        return None
                else:
                    live_target = verify_store.get_application_target(target_id)
                    if (live_target is None
                            or str(live_target["executable_path"]) != expected["path"]
                            or str(live_target["canonical_path"]) != expected["canonical"]
                            or json.loads(str(live_target["file_identity_json"])) != expected["identity"]):
                        return None
                    if self.fixture.get("user_selected"):
                        binding = verify_store.connection.execute(
                            "SELECT target_id, executable_path, canonical_path, file_identity_json, sha256, registration_pending "
                            "FROM v2_selected_app_targets WHERE target_id=? LIMIT 2", (target_id,),
                        ).fetchall()
                        if (len(binding) != 1 or int(binding[0]["target_id"] or -1) != target_id
                                or bool(binding[0]["registration_pending"])
                                or str(binding[0]["executable_path"]) != expected["path"]
                                or str(binding[0]["canonical_path"]) != expected["canonical"]
                                or json.loads(str(binding[0]["file_identity_json"])) != expected["identity"]
                                or not secrets.compare_digest(str(binding[0]["sha256"]), expected["sha256"])):
                            return None
                item_state = str(row["state"])
                child_id = str(row["child_task_id"] or "")
                outcome = {
                    "item_index": int(row["item_index"]), "target_type": target_type,
                    "target_id": target_id,
                    "display_name": str(row["display_name"])[:120], "state": item_state,
                    "process_created": None, "process_id": None,
                    "process_active": None, "process_image_verified": False,
                    "shell_request_submitted": None,
                    "exit_code": None,
                    "result_category": str(row["result_category"] or ""),
                }
                if item_state == "not_attempted":
                    if child_id or row["request_submitted"] is not None or row["process_confirmed_running"] is not None:
                        return None
                    if target_type == "directory":
                        outcome["shell_request_submitted"] = False
                    else:
                        outcome["process_created"] = False
                        outcome["process_active"] = False
                    outcomes.append(outcome)
                    continue
                if item_state == "unknown":
                    outcomes.append(outcome)
                    continue
                if not child_id:
                    return None
                child = verify_store.get_task(child_id)
                child_events = verify_store.task_events(child_id)
                child_event_names = {str(event["event_name"]) for event in child_events}
                child_audits = [audit for audit in audits if str(audit["task_id"]) == child_id]
                if target_type == "directory":
                    if (child is None or child["target_id"] is not None
                            or str(child["skill_id"]) != "filesystem.open_directory"
                            or os.path.normcase(str(child["target_path"] or ""))
                               != os.path.normcase(expected["path"])):
                        return None
                    confirmed = False
                    gate = False
                    for audit in child_audits:
                        try:
                            details = json.loads(str(audit["details_json"] or "{}"))
                        except (TypeError, ValueError, json.JSONDecodeError):
                            return None
                        if (str(audit["action"]) == "workspace_item_confirmation"
                                and str(audit["decision"]) == "approved"
                                and str(audit["permission"]) == "filesystem.open_directory"
                                and int(details.get("directory_id", -1)) == target_id
                                and str(details.get("workspace_run_id")) == request.run_id):
                            confirmed = True
                        if (str(audit["action"]) == "execution_gate"
                                and str(audit["decision"]) == "approved"
                                and str(audit["permission"]) == "filesystem.open_directory"
                                and int(details.get("directory_id", -1)) == target_id):
                            gate = True
                    if not (confirmed and gate and "local_operation_claimed" in child_event_names):
                        return None
                    try:
                        child_result = json.loads(str(child["result_json"] or "{}"))
                    except (TypeError, ValueError, json.JSONDecodeError):
                        return None
                    if item_state == "completed":
                        if (str(child["status"]) != "completed"
                                or "local_operation_completed" not in child_event_names
                                or not bool(row["request_submitted"])
                                or row["process_confirmed_running"] is not None
                                or child_result.get("category") != "shell_request_submitted"):
                            return None
                        outcome.update({"shell_request_submitted": True,
                                        "result_category": "shell_request_submitted"})
                    elif item_state == "failed":
                        if (str(child["status"]) != "failed"
                                or "local_operation_failed" not in child_event_names
                                or bool(row["request_submitted"])
                                or row["process_confirmed_running"] is not None
                                or child_result.get("category") != "shell_request_failed"):
                            return None
                        outcome.update({"shell_request_submitted": False,
                                        "result_category": "shell_request_failed"})
                    else:
                        return None
                    outcomes.append(outcome)
                    continue

                live_target = verify_store.get_application_target(target_id)
                if (live_target is None
                        or str(live_target["executable_path"]) != expected["path"]
                        or str(live_target["canonical_path"]) != expected["canonical"]
                        or json.loads(str(live_target["file_identity_json"])) != expected["identity"]):
                    return None
                if self.fixture.get("user_selected"):
                    binding = verify_store.connection.execute(
                        "SELECT target_id, executable_path, canonical_path, file_identity_json, sha256, registration_pending "
                        "FROM v2_selected_app_targets WHERE target_id=? LIMIT 2", (target_id,),
                    ).fetchall()
                    if (len(binding) != 1 or int(binding[0]["target_id"] or -1) != target_id
                            or bool(binding[0]["registration_pending"])
                            or str(binding[0]["executable_path"]) != expected["path"]
                            or str(binding[0]["canonical_path"]) != expected["canonical"]
                            or json.loads(str(binding[0]["file_identity_json"])) != expected["identity"]
                            or not secrets.compare_digest(str(binding[0]["sha256"]), expected["sha256"])):
                        return None

                item_state = str(row["state"])
                child_id = str(row["child_task_id"] or "")
                outcome = {
                    "item_index": int(row["item_index"]), "target_type": target_type,
                    "target_id": target_id,
                    "display_name": str(row["display_name"])[:120], "state": item_state,
                    "process_created": None, "process_id": None,
                    "process_active": None, "process_image_verified": False,
                    "exit_code": None,
                    "result_category": str(row["result_category"] or ""),
                }
                if item_state == "not_attempted":
                    if child_id or row["request_submitted"] is not None or row["process_confirmed_running"] is not None:
                        return None
                    outcome["process_created"] = False
                    outcome["process_active"] = False
                    outcomes.append(outcome)
                    continue
                if item_state == "unknown":
                    outcomes.append(outcome)
                    continue
                if not child_id:
                    return None
                child = verify_store.get_task(child_id)
                if (child is None or int(child["target_id"] or -1) != target_id
                        or str(child["skill_id"]) != "app.launch"):
                    return None
                child_events = verify_store.task_events(child_id)
                child_event_names = {str(event["event_name"]) for event in child_events}
                child_audits = [audit for audit in audits if str(audit["task_id"]) == child_id]
                child_approved = any(
                    str(audit["action"]) == "user_confirmation"
                    and str(audit["decision"]) == "approved"
                    and str(audit["permission"]) == "application.launch"
                    and int(audit["target_id"] or -1) == target_id
                    for audit in child_audits
                )
                gate_approved = any(
                    self._is_v1_execution_gate_audit(audit, child_id, target_id)
                    for audit in child_audits
                )
                if not (child_approved and gate_approved and "execution_attempt_claimed" in child_event_names):
                    return None
                try:
                    child_result = json.loads(str(child["result_json"] or "{}"))
                except (TypeError, ValueError):
                    return None
                if item_state == "completed":
                    if (str(child["status"]) != "completed"
                            or "launch_request_completed" not in child_event_names
                            or not bool(row["request_submitted"])
                            or not bool(row["process_confirmed_running"])
                            or child_result.get("launch_request") != "submitted"
                            or child_result.get("process_confirmed_running") is not True):
                        return None
                    process_id = int(child_result.get("process_id") or 0)
                    if process_id <= 0:
                        return None
                    process_facts = self._process_facts(process_id)
                    active = None
                    if process_facts is not None:
                        active = bool(process_facts.get("active"))
                        actual_image = process_facts.get("image_path")
                        if active and actual_image:
                            expected_image = os.path.normcase(os.path.normpath(expected["canonical"]))
                            image_verified = os.path.normcase(os.path.normpath(actual_image)) == expected_image
                            if not image_verified:
                                return None
                        elif active and not actual_image:
                            active = None
                    outcome.update({"process_created": True, "process_id": process_id,
                                    "process_active": active,
                                    "process_image_verified": bool(
                                        process_facts is not None and process_facts.get("image_path")
                                        and os.path.normcase(os.path.normpath(
                                            str(process_facts["image_path"])
                                        )) == os.path.normcase(os.path.normpath(expected["canonical"]))
                                    ),
                                    "exit_code": child_result.get("exit_code")})
                elif item_state == "failed":
                    if str(child["status"]) != "failed" or "launch_not_confirmed" not in child_event_names:
                        # A launcher exception can happen after process creation; keep it UNKNOWN.
                        if "launch_failed" in child_event_names or child_result.get("launch_request") == "unknown":
                            outcome["state"] = "unknown"
                            outcomes.append(outcome)
                            continue
                        return None
                    if (child_result.get("launch_request") == "not_submitted"
                            and child_result.get("process_confirmed_running") is False
                            and child_result.get("process_id") is None
                            and row["request_submitted"] == 0
                            and row["process_confirmed_running"] == 0):
                        outcome["process_created"] = False
                        outcome["process_active"] = False
                    elif (child_result.get("launch_request") == "submitted"
                          and child_result.get("process_confirmed_running") is False
                          and isinstance(child_result.get("process_id"), int)
                          and int(child_result["process_id"]) > 0
                          and row["request_submitted"] == 1
                          and row["process_confirmed_running"] == 0):
                        process_id = int(child_result["process_id"])
                        process_facts = self._process_facts(process_id)
                        active = None
                        if process_facts is not None:
                            active = bool(process_facts.get("active"))
                            actual_image = process_facts.get("image_path")
                            if active and actual_image:
                                expected_image = os.path.normcase(os.path.normpath(expected["canonical"]))
                                image_verified = os.path.normcase(os.path.normpath(actual_image)) == expected_image
                                if not image_verified:
                                    return None
                            elif active and not actual_image:
                                active = None
                        outcome.update({"process_created": True, "process_id": process_id,
                                        "process_active": active,
                                        "process_image_verified": bool(
                                            process_facts is not None and process_facts.get("image_path")
                                            and os.path.normcase(os.path.normpath(
                                                str(process_facts["image_path"])
                                            )) == os.path.normcase(os.path.normpath(expected["canonical"]))
                                        ),
                                        "exit_code": child_result.get("exit_code")})
                    else:
                        return None
                else:
                    return None
                outcomes.append(outcome)

            run_state, task_state = str(run["state"]), str(task["status"])
            states = [str(item["state"]) for item in outcomes]
            if run_state == "completed" and task_state == "completed" and all(x == "completed" for x in states):
                overall = "completed"
            elif run_state == "cancelled" and task_state == "cancelled":
                overall = "cancelled"
            elif run_state == "partial_failure" and task_state == "failed":
                if "unknown" in states:
                    overall = "unknown"
                elif "completed" in states:
                    overall = "partial_success"
                elif all(x in {"failed", "not_attempted"} for x in states):
                    overall = "failed"
                else:
                    return None
            else:
                return None
            result = {
                "state": overall, "task_state": task_state, "run_state": run_state,
                "target_count": len(outcomes), "item_results": outcomes,
                "event_count": len(events), "audit_count": len(audits),
            }
            # Keep the established single-target result contract for existing
            # callers while exposing the same facts per item for multi-target runs.
            if len(outcomes) == 1:
                result.update({
                    key: outcomes[0].get(key)
                    for key in ("process_created", "process_id", "process_active", "process_image_verified", "exit_code")
                })
            return result
        finally:
            verify_store.close()

    def _expected_target_facts(self, target_id: int,
                               target_type: str = "application") -> dict[str, Any] | None:
        if target_type == "directory":
            file_adapter = getattr(self.workspace_core, "_file_search_adapter", None)
            registry = getattr(file_adapter, "directory_registry", None)
            if registry is None:
                return None
            try:
                record = next((item for item in registry.records()
                               if int(item.get("v1_directory_id") or -1) == int(target_id)), None)
                if record is None:
                    return None
                path, identity = registry.validate_record(record)
                _search, open_grant, v1_enabled = registry.permission_states(record)
                if not open_grant or not v1_enabled:
                    return None
                directory = self.workspace_core.tasks.store.get_file_directory(int(target_id))
                if (directory is None or not bool(directory["enabled"])
                        or os.path.normcase(str(directory["canonical_path"]))
                           != os.path.normcase(str(path))
                        or json.loads(str(directory["directory_identity_json"])) != identity.as_dict()):
                    return None
                grants = self.workspace_core.tasks.store.connection.execute(
                    "SELECT enabled FROM file_directory_grants "
                    "WHERE directory_id=? AND skill_id='filesystem.open_directory' "
                    "AND permission='filesystem.open_directory' ORDER BY id LIMIT 2",
                    (int(target_id),),
                ).fetchall()
                if len(grants) != 1 or not bool(grants[0]["enabled"]):
                    return None
                authorized, _ = self.workspace_core.tasks.permissions.check_file_directory(
                    "filesystem.open_directory", int(target_id), "filesystem.open_directory",
                )
                if os.path.normcase(str(authorized)) != os.path.normcase(str(path)):
                    return None
                return {
                    "path": str(path), "canonical": str(path),
                    "identity": identity.as_dict(), "directory_key": str(record["key"]),
                }
            except (OSError, ValueError, TypeError, KeyError, RuntimeError):
                return None
        if target_type != "application":
            return None
        if self.fixture.get("user_selected"):
            adapter = self.user_application_adapter
            record = adapter._record(target_id) if adapter is not None else None
            if record is None:
                return None
            return {"path": str(record["path"]), "canonical": str(record["canonical"]),
                    "identity": dict(record["identity"]), "sha256": str(record["sha256"])}
        if target_id != int(self.fixture["target_id"]):
            return None
        return {"path": str(self.fixture["executable_path"]),
                "canonical": str(self.fixture["canonical_path"]),
                "identity": json.loads(str(self.fixture["file_identity_json"])),
                "sha256": str(self.fixture["sha256"])}

    @staticmethod
    def _verify_directory_target_facts(store, target_id: int,
                                       expected: dict[str, Any]) -> bool:
        """Independently verify V1 grants and V2 registration identity without opening the folder."""
        try:
            directory = store.get_file_directory(int(target_id))
            if (directory is None or not bool(directory["enabled"])
                    or os.path.normcase(str(directory["canonical_path"]))
                       != os.path.normcase(str(expected["path"]))):
                return False
            actual_v1_identity = json.loads(str(directory["directory_identity_json"]))
            grant_rows = store.connection.execute(
                "SELECT enabled FROM file_directory_grants "
                "WHERE directory_id=? AND skill_id='filesystem.open_directory' "
                "AND permission='filesystem.open_directory' ORDER BY id LIMIT 2",
                (int(target_id),),
            ).fetchall()
            if len(grant_rows) != 1 or not bool(grant_rows[0]["enabled"]):
                return False
            v2_rows = store.connection.execute(
                "SELECT canonical_path, identity_json, active, requires_reauthorization, v1_directory_id "
                "FROM v2_registered_file_directories WHERE v1_directory_id=? LIMIT 2",
                (int(target_id),),
            ).fetchall()
            if (len(v2_rows) != 1 or not bool(v2_rows[0]["active"])
                    or bool(v2_rows[0]["requires_reauthorization"])
                    or int(v2_rows[0]["v1_directory_id"] or -1) != int(target_id)
                    or os.path.normcase(str(v2_rows[0]["canonical_path"]))
                       != os.path.normcase(str(expected["path"]))):
                return False
            stored_v2_identity = json.loads(str(v2_rows[0]["identity_json"]))
            from super_brain.file_operations import validate_authorized_directory
            current_path, current_identity = validate_authorized_directory(str(expected["path"]))
            current = current_identity.as_dict()
            return (
                os.path.normcase(str(current_path)) == os.path.normcase(str(expected["path"]))
                and current == expected["identity"]
                and current == actual_v1_identity
                and current == stored_v2_identity
            )
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, json.JSONDecodeError):
            return False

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
            if int(code.value) != _STILL_ACTIVE:
                return {"active": False, "image_path": None}
            buffer = ctypes.create_unicode_buffer(32768)
            length = wintypes.DWORD(len(buffer))
            if not query_image(handle, 0, buffer, ctypes.byref(length)):
                # The process may have exited after the first status read.
                # Confirm that fact before treating the missing image as benign.
                final_code = wintypes.DWORD()
                if (get_exit_code(handle, ctypes.byref(final_code))
                        and int(final_code.value) != _STILL_ACTIVE):
                    return {"active": False, "image_path": None}
                return None
            return {"active": True, "image_path": buffer.value}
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
        elif self._result.get("item_results"):
            owned = [item for item in self._result["item_results"]
                     if self._target_is_inside_owned_root(
                         int(item["target_id"]), str(item.get("target_type") or "application"),
                     )]
            if any(item.get("process_created") is None for item in owned):
                self._status = "隔离目标进程事实不完整；拒绝清理其所在临时目录。"
            elif not self.process_status_known:
                self._status = "至少一个隔离目标进程状态无法核验；拒绝清理临时目录。"
            elif any((facts := self._current_process_facts(
                    item.get("process_id"), int(item["target_id"]))) and facts.get("active") is True
                     for item in owned):
                self._status = "至少一个隔离测试进程仍运行；等待自然退出后再清理临时目录。"
        elif self._target_is_inside_owned_root() and self._result:
            if self._result.get("process_created") is None:
                self._status = "启动尝试已结束，但进程创建事实不完整；拒绝清理其所在临时目录。"
            elif not self.process_status_known:
                self._status = "测试进程当前状态无法核验；拒绝清理其所在临时目录。"
            elif self.process_active:
                self._status = "测试进程仍运行；等待其自然退出后再清理临时目录。"
        return False
