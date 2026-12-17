from __future__ import annotations

import json
import shutil
import sqlite3
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from super_brain.config import write_default_config
from super_brain.automation import WorkspaceService
from super_brain.app import SuperBrainApp
from super_brain.models import AnomalyEvent, Sample
from super_brain.scenarios import MAX_RECOMMENDATIONS, ScenarioService
from super_brain.scenarios_gui import ScenarioCenterWindow
from super_brain.skills import SkillRegistry
from super_brain.storage import LocalStore, MAX_SCENARIO_CARDS, MAX_SCENARIO_ITEMS, SCHEMA_VERSION
from super_brain.tasking import TaskService

ROOT = Path(__file__).resolve().parents[1]
V10_FIXTURE = ROOT / "tests" / "fixtures" / "sb005e-schema-v10.sqlite3"
V11_FIXTURE = ROOT / "tests" / "fixtures" / "sb006a-schema-v11.sqlite3"


def _scenario_env(root: Path, *, now: datetime | None = None):
    database = root / "super-brain.sqlite3"
    store = LocalStore(database)
    TaskService(store, 10)
    write_default_config(root / "config.ini")
    fixed_now = now or datetime.now(timezone.utc)
    service = ScenarioService(store, root, now=lambda: fixed_now)
    return store, service, fixed_now


def _sample(store: LocalStore, at: datetime, *, cpu: float = 15, ghz: float = 2.6,
            power: str = "plugged_in") -> None:
    store.record_sample(Sample(
        collected_at=at, monotonic_seconds=1.0, cpu_name="Test CPU",
        cpu_percent=cpu, cpu_frequency_ghz=ghz, memory_total_bytes=16 * 1024**3,
        memory_percent=40, power_state=power,
    ))


def test_v10_real_baseline_migrates_and_preserves_historical_records(tmp_path: Path):
    database = tmp_path / "real-v10.sqlite3"
    shutil.copy2(V10_FIXTURE, database)
    raw = sqlite3.connect(database)
    try:
        assert raw.execute("PRAGMA user_version").fetchone()[0] == 10
        assert raw.execute("SELECT COUNT(*) FROM samples").fetchone()[0] == 1
        assert raw.execute("SELECT COUNT(*) FROM health_cases").fetchone()[0] == 1
    finally:
        raw.close()

    store = LocalStore(database)
    try:
        assert store.schema_version == SCHEMA_VERSION == 12
        assert store.connection.execute("SELECT cpu_name FROM samples").fetchone()[0] == "Fixture CPU"
        assert store.connection.execute("SELECT details FROM health_cases").fetchone()[0] == "keep this historical record"
        assert store.connection.execute("SELECT content FROM health_notes").fetchone()[0] == "historical note"
        assert store.connection.execute("SELECT workspace_id FROM workspaces").fetchone()[0] == "fixture-workspace"
        assert store.connection.execute("SELECT target_id FROM favorites").fetchone()[0] == "quick.device.profile"
        assert store.connection.execute("SELECT COUNT(*) FROM scenario_cards").fetchone()[0] == 0
        assert store.connection.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        store.close()

    reopened = LocalStore(database)
    try:
        assert reopened.schema_version == 12
        assert reopened.connection.execute("SELECT COUNT(*) FROM samples").fetchone()[0] == 1
        assert reopened.connection.execute("SELECT COUNT(*) FROM health_notes").fetchone()[0] == 1
    finally:
        reopened.close()


def test_v10_migration_failure_rolls_back_schema_and_old_data(tmp_path: Path):
    database = tmp_path / "rollback-v10.sqlite3"
    shutil.copy2(V10_FIXTURE, database)

    class FailingStore(LocalStore):
        def _create_v11_schema(self) -> None:
            super()._create_v11_schema()
            raise RuntimeError("controlled migration failure")

    with pytest.raises(RuntimeError, match="controlled migration failure"):
        FailingStore(database)
    connection = sqlite3.connect(database)
    try:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 10
        assert connection.execute("SELECT COUNT(*) FROM samples").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM health_cases").fetchone()[0] == 1
        names = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert not {"scenario_cards", "scenario_card_items", "scenario_card_audit"} & names
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        connection.close()


def test_incomplete_preexisting_scenario_schema_stops_without_overwrite(tmp_path: Path):
    database = tmp_path / "partial-v10.sqlite3"
    shutil.copy2(V10_FIXTURE, database)
    connection = sqlite3.connect(database)
    try:
        connection.execute("CREATE TABLE scenario_cards (foreign_data TEXT)")
        connection.commit()
    finally:
        connection.close()

    with pytest.raises(RuntimeError, match="不完整的场景卡 schema"):
        LocalStore(database)
    connection = sqlite3.connect(database)
    try:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 10
        assert connection.execute("SELECT COUNT(*) FROM samples").fetchone()[0] == 1
        assert [row[1] for row in connection.execute("PRAGMA table_info(scenario_cards)")] == ["foreign_data"]
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        connection.close()


def test_card_crud_versions_confirmation_and_non_sensitive_audit(tmp_path: Path):
    store, service, _now = _scenario_env(tmp_path)
    try:
        scenario_id = service.create_card(
            "PRIVATE_CARD_NAME_29E7", "PRIVATE_DESCRIPTION_410C",
            [("feature", "coordination.center")], {"power_state": "plugged_in"},
        )
        card = store.scenario_card(scenario_id)
        assert card["version"] == 1 and card["enabled"] == 1
        assert service.update_card(
            scenario_id, 1, "Daily", "Routine", [("feature", "device.trends")], {},
        ) == 2
        assert service.set_enabled(scenario_id, 2, False) == 3
        with pytest.raises(ValueError, match="明确确认"):
            service.delete_card(scenario_id, 3, user_confirmed=False)
        audit = store.scenario_card_audit(scenario_id)
        assert [row["action"] for row in audit] == ["disabled", "updated", "created"]
        audit_text = " ".join(row["details_json"] for row in audit)
        assert "PRIVATE_CARD_NAME_29E7" not in audit_text
        assert "PRIVATE_DESCRIPTION_410C" not in audit_text
        assert "plugged_in" not in audit_text
        service.delete_card(scenario_id, 3, user_confirmed=True)
        assert store.scenario_card(scenario_id) is None
        assert store.scenario_card_audit(scenario_id)[0]["action"] == "deleted"
    finally:
        store.close()


def test_card_and_reference_limits_and_structured_input_validation(tmp_path: Path):
    store, service, _now = _scenario_env(tmp_path)
    try:
        for index in range(MAX_SCENARIO_CARDS):
            service.create_card(f"card-{index}", "", [("feature", "coordination.center")])
        with pytest.raises(ValueError, match="上限"):
            service.create_card("overflow", "", [("feature", "coordination.center")])
        assert len(service.list_cards()) == MAX_SCENARIO_CARDS
        with pytest.raises(ValueError, match="内置功能清单"):
            service.create_card("bad", "", [("feature", "../../run" )])
        with pytest.raises(ValueError, match="未知条件字段"):
            service.create_card("bad", "", [("feature", "coordination.center")], {"eval": "1+1"})
        with pytest.raises(ValueError, match="固定字段"):
            service.create_card("bad", "", [("feature", "coordination.center")], [])
        with pytest.raises(ValueError, match="必须为布尔值"):
            service.create_card("bad", "", [("feature", "coordination.center")], {"queue_congested": 1})
        with pytest.raises(ValueError, match="1 至"):
            service.create_card(
                "bad", "", [("feature", "device.home")] * (MAX_SCENARIO_ITEMS + 1),
            )
        with pytest.raises(ValueError, match="重复"):
            service.create_card("bad", "", [("feature", "device.home"), ("feature", "device.home")])
    finally:
        store.close()


def test_create_card_rejects_unregistered_workspace_and_workflow_ids(tmp_path: Path):
    store, service, _now = _scenario_env(tmp_path)
    try:
        with pytest.raises(ValueError, match="工作空间 ID"):
            service.create_card("invalid", "", [("workspace", "private-path")])
        with pytest.raises(ValueError, match="现存的工作流"):
            service.create_card("invalid", "", [("workflow", "unknown-workflow")])
        store.create_workspace("workspace-1", "Known", "", [])
        scenario_id = service.create_card("known", "", [("workspace", "workspace-1")])
        assert store.scenario_card(scenario_id) is not None
    finally:
        store.close()


def test_deleted_or_corrupt_workspace_reference_is_explained_not_crashed(tmp_path: Path):
    store, service, now = _scenario_env(tmp_path)
    try:
        store.create_workspace("deleted-workspace", "Old", "", [])
        store.create_workspace("corrupt-workspace", "Corrupt", "", [])
        service.create_card("Deleted target", "", [("workspace", "deleted-workspace")])
        service.create_card("Corrupt target", "", [("workspace", "corrupt-workspace")])
        with store.connection:
            store.connection.execute("DELETE FROM workspaces WHERE workspace_id = 'deleted-workspace'")
            store.connection.execute("PRAGMA ignore_check_constraints = ON")
            store.connection.execute(
                """INSERT INTO workspace_items(workspace_id,item_index,target_type,target_id)
                   VALUES('corrupt-workspace',0,'application','not-an-id')"""
            )
            store.connection.execute("PRAGMA ignore_check_constraints = OFF")
        _sample(store, now)
        results = {item.name: item for item in service.recommendations()}
        assert results["Deleted target"].items[0].state == "unavailable"
        assert results["Corrupt target"].items[0].state == "unknown"
        assert "未知" in results["Corrupt target"].items[0].reason
    finally:
        store.close()


def test_manual_refresh_produces_explained_recommendation_and_navigation_only(tmp_path: Path):
    store, service, now = _scenario_env(tmp_path)
    try:
        scenario_id = service.create_card(
            "Status read", "Read existing queue state", [("feature", "coordination.center")],
            {"power_state": "plugged_in"},
        )
        _sample(store, now)
        before = store.connection.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        recommendation = next(item for item in service.recommendations() if item.scenario_id == scenario_id)
        assert recommendation.state == "recommended"
        assert recommendation.evidence.power_state == "plugged_in"
        assert any("读取于" in reason for reason in recommendation.reasons)
        assert recommendation.items[0].state == "ready"
        check = service.revalidate_route(recommendation, 0)
        assert check.allowed and check.target_type == "feature" and check.target_id == "coordination.center"
        assert store.connection.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == before
        assert store.connection.execute("SELECT COUNT(*) FROM workflow_approvals").fetchone()[0] == 0
        assert store.connection.execute("SELECT COUNT(*) FROM workspace_runs").fetchone()[0] == 0
    finally:
        store.close()


def test_missing_and_stale_evidence_remain_unknown(tmp_path: Path):
    store, service, now = _scenario_env(tmp_path)
    try:
        service.create_card(
            "Fresh power", "", [("feature", "coordination.center")],
            {"power_state": "plugged_in"},
        )
        first = service.recommendations()[0]
        assert first.state == "unknown"
        assert first.evidence.power_state == "unknown"
        assert any("未知不按正常处理" in reason for reason in first.reasons)
        _sample(store, now - timedelta(seconds=90))
        stale = service.recommendations()[0]
        assert stale.state == "unknown"
        assert stale.evidence.power_state == "unknown"
        assert "未知" in stale.reasons[-1] or any("未知" in item for item in stale.reasons)
        _sample(store, now)
        with store.connection:
            store.connection.execute(
                "UPDATE samples SET collected_at_utc = ?",
                (now.replace(tzinfo=None).isoformat(timespec="seconds"),),
            )
        invalid_time = service.recommendations()[0]
        assert invalid_time.evidence.device_state == "unknown"
        assert invalid_time.evidence.power_state == "unknown"
    finally:
        store.close()


def test_conflicting_condition_is_reported_without_claiming_match(tmp_path: Path):
    store, service, now = _scenario_env(tmp_path)
    try:
        service.create_card(
            "Unplugged only", "", [("feature", "coordination.center")],
            {"power_state": "unplugged"},
        )
        _sample(store, now, power="plugged_in")
        result = service.recommendations()[0]
        assert result.state == "not_matched"
        assert any("已接电" in item for item in result.reasons)
        assert not any("正常" in item and "设备" in item for item in result.reasons)
    finally:
        store.close()


def test_stale_card_or_changed_conditions_invalidate_old_route(tmp_path: Path):
    store, service, now = _scenario_env(tmp_path)
    try:
        scenario_id = service.create_card("Stable", "", [("feature", "coordination.center")])
        _sample(store, now)
        old = service.recommendations()[0]
        service.update_card(scenario_id, old.version, "Changed", "", [("feature", "coordination.center")])
        assert not service.revalidate_route(old, 0).allowed
        new = service.recommendations()[0]
        _sample(store, now + timedelta(seconds=1), power="unplugged")
        assert not service.revalidate_route(new, 0).allowed
    finally:
        store.close()


def test_disabled_skill_is_explained_and_a_concurrent_route_cannot_duplicate(tmp_path: Path):
    store, service, now = _scenario_env(tmp_path)
    try:
        service.create_card("Files", "", [("feature", "files.center")])
        _sample(store, now)
        recommendation = service.recommendations()[0]
        SkillRegistry(store).set_enabled("file.search", False)
        updated = service.recommendations()[0]
        assert updated.state == "caution"
        assert any("技能" in reason or "权限" in reason for reason in updated.reasons)
        check = service.revalidate_route(recommendation, 0)
        assert not check.allowed
        assert "变化" in check.reason or "未知" in check.reason
        # A service-level route check remains read-only under competing callers.
        # Any caller that presents a stale pre-change snapshot is rejected.
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _n: service.revalidate_route(recommendation, 0), range(2)))
        assert all(not item.allowed for item in results)
        assert store.connection.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 0
    finally:
        store.close()


def test_workspace_authorization_revocation_invalidates_scenario_navigation(tmp_path: Path):
    store, service, now = _scenario_env(tmp_path)
    try:
        executable = tmp_path / "Authorized app.exe"
        executable.write_bytes(b"isolated scenario fixture")
        tasks = TaskService(store, 10)
        application_id = tasks.register_application(str(executable))
        workspace_id = WorkspaceService(tasks).create_workspace(
            "Authorized workspace", "", [("application", application_id)],
        )
        service.create_card("Launch later", "", [("workspace", workspace_id)])
        _sample(store, now)
        old = service.recommendations()[0]
        assert old.items[0].state == "ready"
        store.set_application_enabled(application_id, False)
        check = service.revalidate_route(old, 0)
        assert not check.allowed
        assert "变化" in check.reason
        assert store.connection.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 0
        assert store.connection.execute("SELECT COUNT(*) FROM workspace_runs").fetchone()[0] == 0
    finally:
        store.close()


def test_workflow_version_change_invalidates_existing_recommendation(tmp_path: Path):
    store, service, now = _scenario_env(tmp_path)
    try:
        timestamp = now.isoformat(timespec="seconds")
        with store.connection:
            store.connection.execute(
                """INSERT INTO workflows(workflow_id,name,description,version,enabled,authorized_version,
                       created_at_utc,updated_at_utc,deleted_at_utc)
                   VALUES('wf-safe','Safe workflow','',1,1,1,?,?,NULL)""", (timestamp, timestamp),
            )
        service.create_card("Workflow", "", [("workflow", "wf-safe")])
        _sample(store, now)
        old = service.recommendations()[0]
        assert old.items[0].state == "ready"
        with store.connection:
            store.connection.execute(
                "UPDATE workflows SET version = 2, authorized_version = 2 WHERE workflow_id = 'wf-safe'"
            )
        check = service.revalidate_route(old, 0)
        assert not check.allowed
        assert "变化" in check.reason
    finally:
        store.close()


def test_severe_device_evidence_turns_workspace_workflow_recommendation_to_caution(tmp_path: Path):
    store, service, now = _scenario_env(tmp_path)
    try:
        with store.connection:
            timestamp = now.isoformat(timespec="seconds")
            store.connection.execute(
                """INSERT INTO workflows(workflow_id,name,description,version,enabled,authorized_version,
                       created_at_utc,updated_at_utc,deleted_at_utc)
                   VALUES('wf-severe','Resource heavy plan','',1,1,1,?,?,NULL)""",
                (timestamp, timestamp),
            )
        service.create_card("Later", "", [("workflow", "wf-severe")])
        _sample(store, now, cpu=25, ghz=0.4, power="plugged_in")
        evidence = {
            "rule": "suspected_cpu_throttling", "average_cpu_percent": 20,
            "average_cpu_threshold_percent": 10, "minimum_frequency_ghz": 0.4,
            "frequency_threshold_ghz": 0.6,
        }
        store.begin_event(AnomalyEvent(now - timedelta(seconds=60), now, evidence))
        result = service.recommendations()[0]
        assert result.evidence.device_state == "severe"
        assert result.state == "caution"
        assert any("稍后" in reason or "诊断" in reason for reason in result.reasons)
        # The recommendation is navigation only; it did not create an execution run.
        assert store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0] == 0
    finally:
        store.close()


def test_condition_json_is_revalidated_and_database_corruption_does_not_execute(tmp_path: Path):
    store, service, now = _scenario_env(tmp_path)
    try:
        scenario_id = service.create_card("Safe", "", [("feature", "coordination.center")])
        with store.connection:
            store.connection.execute(
                "UPDATE scenario_cards SET conditions_json = ? WHERE scenario_id = ?",
                (json.dumps({"unlisted": "noop"}), scenario_id),
            )
        item = service.recommendations()[0]
        assert item.state == "unknown"
        assert any("损坏" in reason for reason in item.reasons)
        assert store.connection.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 0
    finally:
        store.close()


def test_fix01_condition_damage_invalidates_old_and_current_route_then_recovers(tmp_path: Path):
    store, service, now = _scenario_env(tmp_path)
    try:
        _sample(store, now)
        scenario_id = service.create_card(
            "Power state", "", [("feature", "coordination.center")],
            {"power_state": "plugged_in"},
        )
        approved_snapshot = service.recommendations()[0]
        assert approved_snapshot.state == "recommended"
        assert service.revalidate_route(approved_snapshot, 0).allowed

        with store.connection:
            store.connection.execute(
                "UPDATE scenario_cards SET conditions_json = 'not-valid-json' WHERE scenario_id = ?",
                (scenario_id,),
            )
        corrupted_snapshot = service.recommendations()[0]
        assert corrupted_snapshot.state == "unknown"
        assert not service.revalidate_route(approved_snapshot, 0).allowed
        assert not service.revalidate_route(corrupted_snapshot, 0).allowed

        with store.connection:
            store.connection.execute(
                "UPDATE scenario_cards SET conditions_json = ? WHERE scenario_id = ?",
                (json.dumps({"power_state": "unplugged"}), scenario_id),
            )
        changed_evaluation = service.recommendations()[0]
        assert changed_evaluation.state == "not_matched"
        assert not service.revalidate_route(approved_snapshot, 0).allowed

        with store.connection:
            store.connection.execute(
                "UPDATE scenario_cards SET conditions_json = ? WHERE scenario_id = ?",
                (json.dumps({"power_state": "plugged_in"}), scenario_id),
            )
        recovered_snapshot = service.recommendations()[0]
        assert recovered_snapshot.state == "recommended"
        check = service.revalidate_route(recovered_snapshot, 0)
        assert check.allowed and check.target_type == "feature"
        assert store.connection.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 0
        assert store.connection.execute("SELECT COUNT(*) FROM workflow_approvals").fetchone()[0] == 0
    finally:
        store.close()


def _precreate_v11_scenario_tables(connection: sqlite3.Connection, defect: str) -> None:
    card_pk = "PRIMARY KEY " if defect != "card_primary_key" else ""
    name_check = "length(name) BETWEEN 1 AND 48" if defect != "card_check" else "1"
    item_unique = (
        ", UNIQUE(scenario_id, target_type, target_id)"
        if defect != "item_unique" else ""
    )
    connection.executescript(f"""
        CREATE TABLE scenario_cards (
            scenario_id TEXT {card_pk}CHECK (length(scenario_id) = 32),
            name TEXT NOT NULL CHECK ({name_check}),
            description TEXT NOT NULL DEFAULT '' CHECK (length(description) <= 240),
            conditions_json TEXT NOT NULL DEFAULT '{{}}' CHECK (length(conditions_json) <= 512),
            enabled INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
            version INTEGER NOT NULL DEFAULT 1 CHECK (version >= 1),
            sort_order INTEGER NOT NULL DEFAULT 0,
            created_at_utc TEXT NOT NULL,
            updated_at_utc TEXT NOT NULL
        );
        CREATE TABLE scenario_card_items (
            scenario_id TEXT NOT NULL REFERENCES scenario_cards(scenario_id) ON DELETE CASCADE,
            item_order INTEGER NOT NULL CHECK (item_order BETWEEN 0 AND 7),
            target_type TEXT NOT NULL CHECK (target_type IN ('workspace', 'feature', 'workflow')),
            target_id TEXT NOT NULL CHECK (length(target_id) BETWEEN 1 AND 64),
            PRIMARY KEY(scenario_id, item_order){item_unique}
        );
        CREATE TABLE scenario_card_audit (
            event_id INTEGER PRIMARY KEY,
            scenario_id TEXT NOT NULL,
            action TEXT NOT NULL CHECK (action IN ('created', 'updated', 'enabled', 'disabled', 'deleted')),
            version INTEGER NOT NULL CHECK (version >= 1),
            occurred_at_utc TEXT NOT NULL,
            details_json TEXT NOT NULL DEFAULT '{{}}'
        );
    """)


def test_fix01_v10_migration_rejects_missing_primary_unique_or_check_without_rewrite(tmp_path: Path):
    for defect in ("card_primary_key", "item_unique", "card_check"):
        database = tmp_path / f"malformed-{defect}.sqlite3"
        shutil.copy2(V10_FIXTURE, database)
        connection = sqlite3.connect(database)
        try:
            _precreate_v11_scenario_tables(connection, defect)
            connection.commit()
            original_sql = {
                row[0]: row[1]
                for row in connection.execute(
                    "SELECT name, sql FROM sqlite_master WHERE type='table' "
                    "AND name LIKE 'scenario_card%'"
                )
            }
        finally:
            connection.close()

        with pytest.raises(RuntimeError, match="场景卡表|迁移已停止"):
            LocalStore(database)

        connection = sqlite3.connect(database)
        try:
            assert connection.execute("PRAGMA user_version").fetchone()[0] == 10
            assert connection.execute("SELECT COUNT(*) FROM samples").fetchone()[0] == 1
            assert connection.execute("SELECT COUNT(*) FROM health_cases").fetchone()[0] == 1
            current_sql = {
                row[0]: row[1]
                for row in connection.execute(
                    "SELECT name, sql FROM sqlite_master WHERE type='table' "
                    "AND name LIKE 'scenario_card%'"
                )
            }
            assert current_sql == original_sql
            if defect == "card_primary_key":
                # Refusing the malformed parent table must preserve it as-is;
                # SQLite reports the already-present invalid FK relationship.
                with pytest.raises(sqlite3.OperationalError, match="foreign key mismatch"):
                    connection.execute("PRAGMA foreign_key_check").fetchall()
            else:
                assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        finally:
            connection.close()


def test_fix01_complete_existing_v11_schema_is_safely_reused_when_version_marker_is_lowered(tmp_path: Path):
    database = tmp_path / "complete-v11-lowered-marker.sqlite3"
    shutil.copy2(V11_FIXTURE, database)
    connection = sqlite3.connect(database)
    try:
        timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        scenario_id = "c" * 32
        connection.execute(
            """INSERT INTO scenario_cards
               (scenario_id, name, description, conditions_json, enabled, version,
                sort_order, created_at_utc, updated_at_utc)
               VALUES (?, 'preserve', '', '{}', 1, 1, 0, ?, ?)""",
            (scenario_id, timestamp, timestamp),
        )
        connection.execute(
            "INSERT INTO scenario_card_items VALUES (?, 0, 'feature', 'coordination.center')",
            (scenario_id,),
        )
        connection.execute(
            """INSERT INTO scenario_card_audit
               (scenario_id, action, version, occurred_at_utc, details_json)
               VALUES (?, 'created', 1, ?, '{}')""",
            (scenario_id, timestamp),
        )
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 11
        connection.commit()
    finally:
        connection.close()

    connection = sqlite3.connect(database)
    try:
        connection.execute("PRAGMA user_version = 10")
        connection.commit()
    finally:
        connection.close()

    reopened = LocalStore(database)
    try:
        assert reopened.schema_version == 12
        assert reopened.connection.execute("SELECT name FROM scenario_cards WHERE scenario_id = ?", (scenario_id,)).fetchone()[0] == "preserve"
        assert reopened.connection.execute("SELECT COUNT(*) FROM scenario_card_items WHERE scenario_id = ?", (scenario_id,)).fetchone()[0] == 1
        assert reopened.connection.execute("SELECT COUNT(*) FROM scenario_card_audit WHERE scenario_id = ?", (scenario_id,)).fetchone()[0] == 1
        assert reopened.connection.execute("SELECT cpu_name FROM samples").fetchone()[0] == "Fixture CPU"
        assert reopened.connection.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        reopened.close()


def test_offline_code_path_and_gui_close_are_cancellable_and_nonblocking():
    source = (ROOT / "src" / "super_brain" / "scenarios_gui.py").read_text(encoding="utf-8")
    assert "executor.submit(" in source
    assert "future.result()" in source  # consumed only after .done() in Tk polling
    assert "after_cancel" in source
    assert "self._refresh_event.set()" in source and "self._route_event.set()" in source
    assert "wait(" not in source and "urlopen" not in source and "requests." not in source
    assert "shell=True" not in source and "subprocess" not in source
    app_source = (ROOT / "src" / "super_brain" / "app.py").read_text(encoding="utf-8")
    close_body = app_source.split("    def close(self) -> None:", 1)[1].split("\n    @staticmethod", 1)[0]
    assert "self._scenario_window.close()" in close_body
    assert "self._scenario_service = None" in close_body
    assert SCHEMA_VERSION == 12 and MAX_RECOMMENDATIONS == MAX_SCENARIO_CARDS


def test_window_close_signals_running_future_and_releases_poll_without_waiting():
    class FakeWindow:
        def __init__(self) -> None:
            self.cancelled: list[str] = []
            self.destroyed = False

        def after_cancel(self, value: str) -> None:
            self.cancelled.append(value)

        def destroy(self) -> None:
            self.destroyed = True

    view = object.__new__(ScenarioCenterWindow)
    view._closed = False
    view._refresh_event = threading.Event()
    view._route_event = threading.Event()
    running_future: Future = Future()
    assert running_future.set_running_or_notify_cancel() is True
    view._refresh_future = running_future
    view._route_future = Future()
    view._poll_id = "after-token"
    view._recommendations = (object(),)
    view._by_id = {"card": object()}
    view._item_by_iid = {"item": object()}
    view.window = FakeWindow()
    released: list[str] = []
    view.on_close = lambda: released.append("released")

    view.close()

    assert view._closed is True
    assert view._refresh_event.is_set() and view._route_event.is_set()
    assert running_future.cancelled() is False  # running work is signalled, never joined
    assert view._refresh_future is None and view._route_future is None
    assert view._recommendations == () and not view._by_id and not view._item_by_iid
    assert view.window.cancelled == ["after-token"] and view.window.destroyed
    assert released == ["released"]


def test_scenario_routes_only_open_existing_module_review_pages():
    app = object.__new__(SuperBrainApp)
    calls: list[tuple[str, tuple, dict]] = []
    app._open_navigation_feature = lambda value: calls.append(("feature", (value,), {}))
    app.open_automation_center = lambda **kwargs: calls.append(("workspace", (), kwargs))
    app.open_workflow_center = lambda **kwargs: calls.append(("workflow", (), kwargs))

    app._open_scenario_target("feature", "coordination.center")
    app._open_scenario_target("workspace", "workspace-stable-id")
    app._open_scenario_target("workflow", "workflow-stable-id")

    assert calls == [
        ("feature", ("coordination.center",), {}),
        ("workspace", (), {"select_workspace_id": "workspace-stable-id"}),
        ("workflow", (), {"select_workflow_id": "workflow-stable-id"}),
    ]

