"""APP-CORE04 RED-first regressions for an isolated, synthetic window lab."""
from __future__ import annotations

import os
import inspect
import sys
from pathlib import Path

import pytest

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))
if str(REPOSITORY_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

from domain.window_switch_lab import WindowSwitchLabAdapter
from main import resolve_session_mode
from shell_bridge import ShellBridge
from super_brain.coordination import SchedulingWait
from super_brain.permissions import PermissionDenied
from window_switch_bridge import WindowSwitchLabBridge
from workspace_core_bridge import create_isolated_bridge


def _lab():
    core = create_isolated_bridge(REPOSITORY_ROOT, include_window_fixture=True)
    adapter = WindowSwitchLabAdapter(
        core.tasks, isolated_root=core.isolated_root, fixture=core._window_fixture,
    )
    adapter.set_page_active(True)
    return core, adapter


def test_window_lab_runtime_imports_come_from_this_v2_source_tree():
    import main as app_main
    import domain.window_switch_lab as window_lab
    import window_switch_bridge as window_bridge
    import workspace_core_bridge as workspace_bridge

    expected_root = APP_ROOT.resolve()
    for module in (app_main, window_lab, window_bridge, workspace_bridge):
        assert Path(module.__file__).resolve().is_relative_to(expected_root), module.__file__


def _guard_v1_workspace_samefile(monkeypatch, allowed_paths):
    original_samefile = os.path.samefile
    allowed = {os.path.normcase(os.path.normpath(str(path))) for path in allowed_paths}

    def guarded_samefile(*args, **kwargs):
        caller = inspect.currentframe().f_back
        if (caller and caller.f_globals.get("__name__") == "super_brain.windowing"
                and caller.f_code.co_name == "match_workspace_windows"):
            normalized = {os.path.normcase(os.path.normpath(str(path))) for path in args[:2]}
            if not normalized <= allowed:
                raise AssertionError("untrusted database paths reached V1 samefile comparison")
        return original_samefile(*args, **kwargs)

    monkeypatch.setattr(os.path, "samefile", guarded_samefile)


def test_window_lab_requires_an_isolated_database_and_excludes_other_labs():
    with pytest.raises(ValueError):
        resolve_session_mode(isolated_db=False, plan_lab=False, window_lab=True)
    with pytest.raises(ValueError):
        resolve_session_mode(isolated_db=True, plan_lab=True, window_lab=True)
    assert resolve_session_mode(isolated_db=True, plan_lab=False, window_lab=True) == "isolated_windowlab"
    assert resolve_session_mode(isolated_db=False, plan_lab=False, window_lab=False) == "demo"


def test_window_preview_cancel_is_memory_only_and_never_calls_v1_prepare():
    core, adapter = _lab()
    try:
        adapter.refresh()
        row = next(row for row in adapter.window_rows if row["operable"])
        assert adapter.select_window(row["token"])
        before = core.tasks.store.connection.total_changes
        assert adapter.prepare_preview(row["token"]), adapter.status
        assert adapter.preview_open
        assert adapter.cancel_preview(adapter.preview["token"])
        assert core.tasks.store.connection.total_changes == before
        assert core.tasks.store.connection.execute(
            "SELECT COUNT(*) FROM tasks WHERE skill_id='desktop.window.switch'"
        ).fetchone()[0] == 0
    finally:
        adapter.close()
        core.close()


def test_confirmed_switch_uses_v1_one_shot_task_and_fixed_substitute_once():
    core, adapter = _lab()
    try:
        adapter.refresh()
        row = next(row for row in adapter.window_rows if row["operable"])
        assert adapter.select_window(row["token"])
        assert adapter.prepare_preview(row["token"]), adapter.status
        preview_token = adapter.preview["token"]
        assert adapter.confirm_switch(preview_token)
        assert adapter.backend_activation_count == 1
        assert adapter.last_result["state"] == "verified_simulated_result"
        task = core.tasks.store.connection.execute(
            "SELECT status, authorization_decision, execution_attempted_at_utc, target_path "
            "FROM tasks WHERE skill_id='desktop.window.switch'"
        ).fetchone()
        assert task["status"] == "completed"
        assert task["authorization_decision"] == "approved"
        assert task["execution_attempted_at_utc"]
        assert str(task["target_path"]).startswith("window:")
        assert adapter.history_rows[0]["verification"] == "verified_simulated_result"
    finally:
        adapter.close()
        core.close()


def test_same_name_instances_keep_distinct_handles_and_workspace_paths_are_matched(monkeypatch):
    def forbidden_real_backend(*_args, **_kwargs):
        raise AssertionError("real WindowsWindowBackend must not be constructed")

    monkeypatch.setattr("super_brain.window_service.WindowsWindowBackend", forbidden_real_backend)
    core, adapter = _lab()
    try:
        _guard_v1_workspace_samefile(monkeypatch, core._window_fixture["target_paths"].values())
        assert adapter._service.backend is adapter._backend
        assert adapter.refresh()
        rows = adapter.window_rows
        operable = [row for row in rows if row["operable"]]
        assert len(operable) == 3
        assert len({row["token"] for row in operable}) == 3
        assert len({row["title"] for row in operable}) == 1
        workspaces = {row["name"]: row for row in adapter.workspace_rows}
        assert workspaces["合成研究工作空间 A"]["status"] == "present"
        assert workspaces["合成研究工作空间 B"]["status"] == "present"
        assert not workspaces["合成研究工作空间 B"]["enabled"]
        for row in [*rows, *adapter.workspace_rows]:
            assert not ({"hwnd", "process_id", "thread_id", "executable_path", "workspace_id"} & set(row))
            assert "isolated-test.sqlite3" not in repr(row)
            assert "synthetic-window-lab" not in repr(row)
    finally:
        adapter.close()
        core.close()


def test_workspace_untrusted_registered_path_is_unknown_and_never_reaches_matcher(monkeypatch):
    core, adapter = _lab()
    try:
        _guard_v1_workspace_samefile(monkeypatch, core._window_fixture["target_paths"].values())
        workspace_a, workspace_b = core._window_fixture["workspace_ids"]
        target_a = core._window_fixture["target_ids"]["editor_a"]
        core.tasks.store.connection.execute(
            "UPDATE application_targets SET executable_path=? WHERE id=?",
            (r"C:\\untrusted\\not-in-synthetic-root.exe", target_a),
        )
        adapter.set_page_active(True)
        assert adapter.refresh()
        workspaces = {row["name"]: row for row in adapter.workspace_rows}
        assert workspaces["合成研究工作空间 A"]["status"] == "unknown"
        assert workspaces["合成研究工作空间 B"]["status"] == "present"
    finally:
        adapter.close()
        core.close()


def test_search_change_invalidates_selected_window_and_preview_without_writes():
    core, adapter = _lab()
    try:
        adapter.refresh()
        row = next(row for row in adapter.window_rows if row["operable"])
        assert adapter.select_window(row["token"])
        assert adapter.prepare_preview(row["token"])
        before = core.tasks.store.connection.total_changes
        old_confirmation = adapter.preview["token"]
        adapter.set_search_query("研究")
        assert not adapter.preview_open
        assert not adapter.selected_token
        assert not adapter.cancel_preview(old_confirmation)
        assert core.tasks.store.connection.total_changes == before
    finally:
        adapter.close()
        core.close()


def test_window_task_history_refresh_is_read_only():
    core, adapter = _lab()
    try:
        adapter.refresh()
        before = core.tasks.store.connection.total_changes
        count_before = core.tasks.store.connection.execute(
            "SELECT COUNT(*) FROM tasks WHERE skill_id='desktop.window.switch'"
        ).fetchone()[0]
        adapter.refresh_history()
        assert core.tasks.store.connection.total_changes == before
        assert core.tasks.store.connection.execute(
            "SELECT COUNT(*) FROM tasks WHERE skill_id='desktop.window.switch'"
        ).fetchone()[0] == count_before == 0
    finally:
        adapter.close()
        core.close()


@pytest.mark.parametrize("scenario", ["partial_listing", "enumeration_failed"])
def test_incomplete_or_failed_enumeration_blocks_switch_without_tasks(scenario):
    core, adapter = _lab()
    try:
        adapter.set_scenario(scenario)
        assert adapter.refresh()
        assert adapter.listing_partial
        assert all(not row["operable"] for row in adapter.window_rows)
        assert core.tasks.store.connection.execute(
            "SELECT COUNT(*) FROM tasks WHERE skill_id='desktop.window.switch'"
        ).fetchone()[0] == 0
        assert adapter.backend_activation_count == 0
    finally:
        adapter.close()
        core.close()


def test_window_identity_change_after_preview_invalidates_confirmation():
    core, adapter = _lab()
    try:
        adapter.refresh()
        row = next(row for row in adapter.window_rows if row["operable"])
        assert adapter.select_window(row["token"])
        assert adapter.prepare_preview(row["token"])
        token = adapter.preview["token"]
        original = adapter._entries[row["token"]].info
        changed_identity = original.identity.__class__(
            original.identity.hwnd, original.identity.process_id + 1,
            original.identity.thread_id, original.identity.process_created + 1,
            original.identity.executable_path, original.identity.class_name,
        )
        adapter._backend._current = tuple(
            type(item)(changed_identity, item.application_name, item.title,
                       item.minimized, item.operable, item.reason)
            if item.identity.hwnd == original.identity.hwnd else item
            for item in adapter._backend._current
        )
        assert not adapter.confirm_switch(token)
        assert adapter.backend_activation_count == 0
        assert core.tasks.store.connection.execute(
            "SELECT COUNT(*) FROM tasks WHERE skill_id='desktop.window.switch'"
        ).fetchone()[0] == 0
    finally:
        adapter.close()
        core.close()


def test_v1_denial_is_not_followed_by_fixed_substitute_call(monkeypatch):
    core, adapter = _lab()
    try:
        adapter.refresh()
        row = next(row for row in adapter.window_rows if row["operable"])
        assert adapter.select_window(row["token"])
        assert adapter.prepare_preview(row["token"])

        def deny(*_args, **_kwargs):
            raise PermissionDenied("synthetic permission denial")

        monkeypatch.setattr(core.tasks.permissions, "issue_local_operation", deny)
        assert not adapter.confirm_switch(adapter.preview["token"])
        assert adapter.backend_activation_count == 0
        assert adapter.history_rows[0]["verification"] == "verified_denied"
    finally:
        adapter.close()
        core.close()


def test_unknown_result_blocks_navigation_until_explicit_abandon():
    core, adapter = _lab()
    shell = ShellBridge("isolated_windowlab")
    bridge = WindowSwitchLabBridge(adapter, shell)
    try:
        adapter.set_page_active(True)
        adapter.set_scenario("unknown_result")
        adapter.refresh()
        row = next(row for row in adapter.window_rows if row["operable"])
        adapter.select_window(row["token"])
        adapter.prepare_preview(row["token"])
        assert not adapter.confirm_switch(adapter.preview["token"])
        assert adapter.unresolved
        assert not shell.navigate("workspace")
        assert adapter.backend_activation_count == 1
        assert bridge.confirmAbandonTemporaryRecord()
        assert shell.navigate("workspace")
    finally:
        adapter.close()
        core.close()


@pytest.mark.parametrize(
    ("scenario", "title_fragment", "needs_minimized"),
    [
        ("foreground_activation_denied", "被拒绝", False),
        ("foreground_not_confirmed", "未确认", False),
        ("window_restore_failed", "恢复失败", True),
        ("stale_during_activation", "身份变化", False),
        ("window_target_binding_failed", "绑定失败", False),
        ("identity_recycled", "已确认", False),
    ],
)
def test_fixed_substitute_result_scenarios_are_precisely_reconciled(
    scenario, title_fragment, needs_minimized,
):
    core, adapter = _lab()
    try:
        adapter.set_scenario(scenario)
        assert adapter.refresh()
        row = next(row for row in adapter.window_rows
                   if row["operable"] and (not needs_minimized or row["minimized"]))
        assert adapter.select_window(row["token"])
        assert adapter.prepare_preview(row["token"])
        processed = adapter.confirm_switch(adapter.preview["token"])
        assert processed
        assert adapter.last_result["state"] == "verified_simulated_result"
        assert title_fragment in adapter.last_result["label"]
        assert adapter.backend_activation_count == 1
        assert adapter.history_rows[0]["verification"] == "verified_simulated_result"
    finally:
        adapter.close()
        core.close()


def test_unconfirmed_request_can_be_cancelled_before_one_shot_claim():
    core, adapter = _lab()
    try:
        adapter.refresh()
        row = next(row for row in adapter.window_rows if row["operable"])
        adapter.select_window(row["token"])
        adapter.prepare_preview(row["token"])

        def wait_before_claim(_request):
            raise SchedulingWait("synthetic wait; no claim occurred")

        adapter._service.execute_switch = wait_before_claim
        assert not adapter.confirm_switch(adapter.preview["token"])
        assert adapter.unresolved
        assert adapter.backend_activation_count == 0
        assert adapter.cancel_unattempted(), adapter.status
        assert not adapter.unresolved
        assert adapter.history_rows[0]["verification"] == "verified_cancelled_unattempted"
        assert adapter.backend_activation_count == 0
    finally:
        adapter.close()
        core.close()


def test_cancel_postcommit_false_is_resolved_by_exact_readback(monkeypatch):
    core, adapter = _lab()
    try:
        adapter.refresh()
        row = next(row for row in adapter.window_rows if row["operable"])
        adapter.select_window(row["token"])
        adapter.prepare_preview(row["token"])
        adapter._service.execute_switch = lambda _request: (_ for _ in ()).throw(
            SchedulingWait("synthetic wait; no claim occurred")
        )
        assert not adapter.confirm_switch(adapter.preview["token"])
        original_cancel = adapter._service.cancel_request

        def commit_then_report_false(request):
            assert original_cancel(request)
            return False

        monkeypatch.setattr(adapter._service, "cancel_request", commit_then_report_false)
        assert adapter.cancel_unattempted()
        assert adapter.last_result["state"] == "verified_cancelled_unattempted"
        assert not adapter.unresolved
        assert adapter.backend_activation_count == 0
    finally:
        adapter.close()
        core.close()


def test_close_retry_performs_read_only_reconciliation_and_keeps_unknown_locked():
    core, adapter = _lab()
    try:
        adapter.set_scenario("unknown_result")
        adapter.refresh()
        row = next(row for row in adapter.window_rows if row["operable"])
        adapter.select_window(row["token"])
        adapter.prepare_preview(row["token"])
        assert not adapter.confirm_switch(adapter.preview["token"])
        before = core.tasks.store.connection.total_changes
        assert not adapter.prepare_close()
        assert core.tasks.store.connection.total_changes == before
        assert adapter.unresolved
        assert "只读核验" in adapter.status
    finally:
        adapter.close()
        core.close()

