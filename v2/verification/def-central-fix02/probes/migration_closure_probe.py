from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import uuid
import shutil

ROOT = Path(__file__).resolve().parents[4]
APP = ROOT / "v2" / "app"
sys.path.insert(0, str(APP))
sys.path.insert(0, str(ROOT / "src"))

HELPER_PATH = ROOT / "v2/verification/def-central-fix01/probes/migration_authorization_probe.py"
spec = importlib.util.spec_from_file_location("fix01_migration_helpers", HELPER_PATH)
helpers = importlib.util.module_from_spec(spec)
assert spec and spec.loader
sys.modules[spec.name] = helpers
spec.loader.exec_module(helpers)

from domain.data_migration import MigrationError, ProfileMigrationService
from super_brain.storage import LocalStore
from super_brain.personal_knowledge import PersonalKnowledgeError, PersonalKnowledgeService


RED_COMMIT = "645514e15f578be6ca5c7c156158759467f010cd"


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def tree_digests(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): digest(path)
        for path in sorted(root.rglob("*")) if path.is_file()
    }


def selected_table_counts(path: Path, tables: tuple[str, ...]) -> dict[str, int]:
    connection = sqlite3.connect(path)
    try:
        return {
            table: int(connection.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0])
            for table in tables
        }
    finally:
        connection.close()


def logical_rows_digest(connection: sqlite3.Connection, table: str) -> str:
    rows = connection.execute(f'SELECT * FROM "{table}" ORDER BY 1').fetchall()
    normalized = json.dumps([tuple(row) for row in rows], ensure_ascii=False,
                            separators=(",", ":"), default=str)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def load_service(commit: str, directory: Path):
    import subprocess
    source = subprocess.run(
        ["git", "show", f"{commit}:v2/app/domain/data_migration.py"],
        cwd=ROOT, check=True, capture_output=True,
    ).stdout
    module_path = directory / f"migration_{commit[:8]}.py"
    module_path.write_bytes(source)
    module_spec = importlib.util.spec_from_file_location(f"migration_{commit[:8]}", module_path)
    module = importlib.util.module_from_spec(module_spec)
    assert module_spec and module_spec.loader
    sys.modules[module_spec.name] = module
    module_spec.loader.exec_module(module)
    return module.ProfileMigrationService


def _insert_workflow_run(connection: sqlite3.Connection, run_id: str, workflow_id: str,
                         state: str, *, active_step_state: str | None = None,
                         approval: tuple[str, str, str | None] | None = None) -> None:
    now = "2026-12-08T03:00:00+00:00"
    definition = {"on_failure": "stop", "steps": [
        {"id": "step-a", "type": "workspace_check"},
        {"id": "step-b", "type": "workspace_check"},
    ]}
    connection.execute(
        """INSERT INTO workflow_runs
           (run_id,workflow_id,workflow_name,workflow_version,definition_json,source_kind,source_id,
            state,owner_worker_id,created_at_utc,started_at_utc)
           VALUES (?,?,?,1,?,'manual',?,?,?, ?,?)""",
        (run_id, workflow_id, f"合成运行-{run_id}", json.dumps(definition), run_id,
         state, "c" * 32 if state == "running" else None, now,
         now if state == "running" else None),
    )
    first_state = active_step_state or ("pending" if state == "queued" else
                                        "awaiting_approval" if state == "awaiting_approval" else
                                        "running" if state == "running" else "completed")
    connection.execute(
        """INSERT INTO workflow_run_steps
           (run_id,step_id,step_order,workflow_version,step_type,step_json,state,started_at_utc)
           VALUES (?, 'step-a', 0, 1, 'workspace_check', '{}', ?, ?)""",
        (run_id, first_state, now if first_state == "running" else None),
    )
    connection.execute(
        """INSERT INTO workflow_run_steps
           (run_id,step_id,step_order,workflow_version,step_type,step_json,state)
           VALUES (?, 'step-b', 1, 1, 'workspace_check', '{}', 'pending')""", (run_id,),
    )
    connection.execute(
        """INSERT INTO workflow_events
           (run_id,step_id,previous_state,state,event_name,occurred_at_utc,details_json)
           VALUES (?,'step-a',NULL,?,'synthetic_fixture',?,'{}')""", (run_id, state, now),
    )
    if approval is not None:
        approval_id, status, consumed = approval
        connection.execute(
            """INSERT INTO workflow_approvals
               (approval_id,run_id,step_id,workflow_version,plan_version,target_json,
                required_permissions_json,status,requested_at_utc,expires_at_utc,
                decided_at_utc,decided_by,consumed_at_utc)
               VALUES (?,?,'step-a',1,'synthetic-plan','{}','[]',?,?,?, ?,?,?)""",
            (approval_id, run_id, status, now, "2027-01-01T00:00:00+00:00",
             now if status == "approved" else None,
             "synthetic-user" if status == "approved" else None, consumed),
        )


def add_runtime_fixtures(main_db: Path) -> dict[str, object]:
    store = LocalStore(main_db)
    try:
        connection = store.connection
        connection.execute("UPDATE automation_settings SET enabled=1 WHERE singleton_id=1")
        exe = main_db.parent / "synthetic-never-run.exe"
        exe.write_bytes(b"synthetic fixture; never executed")
        stat = exe.stat()
        app_identity = {"device": int(stat.st_dev), "file_index": int(stat.st_ino),
                        "size": int(stat.st_size), "modified_ns": int(stat.st_mtime_ns)}
        app_target_id = store.register_application(
            "仅用于迁移隔离校验（不启动）", str(exe), str(exe).casefold(), app_identity,
        )
        file_row = connection.execute(
            "SELECT id,canonical_path FROM file_directories WHERE id=(SELECT MIN(id) FROM file_directories)"
        ).fetchone()
        file_target = str(file_row["canonical_path"])
        workspace_row = connection.execute("SELECT workspace_id FROM workspaces LIMIT 1").fetchone()
        workspace_id = str(workspace_row["workspace_id"])
        task_time = "2026-12-08T03:00:00+00:00"
        task_fixtures = [
            ("task-search-awaiting", "file.search", None, "awaiting_authorization", "pending", file_target, None),
            ("task-app-approved", "app.launch", app_target_id, "pending", "approved", str(exe), None),
            ("task-deferred", "file.search", None, "deferred", "pending", file_target, None),
            ("task-app-running", "app.launch", app_target_id, "running", "approved", str(exe), task_time),
            ("task-completed", "file.search", None, "completed", "approved", file_target, None),
            ("task-workspace-approved", "workspace.launch", None, "pending", "approved", workspace_id, None),
            ("task-rename-awaiting", "file.rename", None, "awaiting_authorization", "pending", file_target, None),
            ("task-file-partial", "file.rename", None, "pending", "approved", file_target, None),
            ("task-workspace-partial", "workspace.launch", None, "pending", "approved", workspace_id, None),
            ("task-pending-started-time", "file.search", None, "pending", "approved", file_target, None),
        ]
        for task_id, skill_id, target_id, status, decision, target_path, attempted in task_fixtures:
            connection.execute(
                """INSERT INTO tasks(task_id,skill_id,target_id,origin,status,authorization_decision,
                       target_path,created_at_utc,started_at_utc,result_json,execution_attempted_at_utc)
                     VALUES(?,?,?,'user',?,?,?,?,?,?,?)""",
                (task_id, skill_id, target_id, status, decision, target_path, task_time,
                 task_time if status == "running" else None,
                 '{"legacy":"completed"}' if status == "completed" else None, attempted),
            )
            connection.execute(
                """INSERT INTO task_events(task_id,previous_status,status,event_name,occurred_at_utc,details_json)
                     VALUES(?,NULL,?,'synthetic_fixture',?,'{}')""", (task_id, status, task_time),
            )
        connection.execute(
            "UPDATE tasks SET started_at_utc=? WHERE task_id='task-pending-started-time'", (task_time,)
        )
        connection.execute(
            """INSERT INTO workspace_runs(run_id,task_id,workspace_id,workspace_name,workspace_version,
                   state,created_at_utc,summary_json)
                 VALUES('legacy-workspace-run','task-workspace-approved',?,?,1,'pending',?,'{}')""",
            (workspace_id, "合成旧审批工作空间", task_time),
        )
        connection.execute(
            """INSERT INTO workspace_run_items(run_id,item_index,target_type,target_id,display_name,
                   target_path,state)
                 VALUES('legacy-workspace-run',0,'application',?,'仅记录，不执行',?,'ready')""",
            (app_target_id, str(exe)),
        )
        connection.execute(
            """INSERT INTO file_operation_plans(plan_id,task_id,directory_id,operation,plan_version,state,created_at_utc)
                 VALUES('legacy-rename-plan','task-rename-awaiting',?,'rename',1,'awaiting_authorization',?)""",
            (int(file_row["id"]), task_time),
        )
        connection.execute(
            """INSERT INTO file_operation_items(task_id,item_index,source_path,destination_path,
                   source_identity_json,parent_identity_json,preflight_state,state,result_json)
                 VALUES('task-rename-awaiting',0,'C:/synthetic/a.txt','C:/synthetic/b.txt',
                        '{}','{}','ready','pending','{}')"""
        )
        connection.execute(
            """INSERT INTO file_operation_plans(plan_id,task_id,directory_id,operation,plan_version,state,
                   created_at_utc,started_at_utc)
                 VALUES('legacy-partial-rename-plan','task-file-partial',?,'rename',1,'partial_failure',?,?)""",
            (int(file_row["id"]), task_time, task_time),
        )
        connection.executemany(
            """INSERT INTO file_operation_items(task_id,item_index,source_path,destination_path,
                   source_identity_json,parent_identity_json,preflight_state,state,result_json)
                 VALUES('task-file-partial',?, ?, ?, '{}','{}','ready',?,'{}')""",
            [(0, "C:/synthetic/renamed.txt", "C:/synthetic/renamed.txt", "succeeded"),
             (1, "C:/synthetic/not-started.txt", "C:/synthetic/new-name.txt", "not_attempted")],
        )
        connection.execute(
            """INSERT INTO workspace_runs(run_id,task_id,workspace_id,workspace_name,workspace_version,
                   state,created_at_utc,started_at_utc,summary_json)
                 VALUES('legacy-partial-workspace-run','task-workspace-partial',?,?,1,'partial_failure',?,?, '{}')""",
            (workspace_id, "合成部分完成工作空间", task_time, task_time),
        )
        connection.execute(
            """INSERT INTO workspace_run_items(run_id,item_index,target_type,target_id,display_name,
                   target_path,state,result_category,result_detail)
                 VALUES('legacy-partial-workspace-run',0,'directory',1,'已完成的历史项目',
                        'C:/synthetic/known-target','completed','completed','合成历史记录')"""
        )
        rule_id = "synthetic-rule-active"
        now = "2026-12-08T03:00:00+00:00"
        automation_cases = [
            ("auto-queued", "queued", "notification", None),
            ("auto-claimed", "claimed", "notification", None),
            ("auto-running", "running", "notification", now),
            ("auto-awaiting", "awaiting_confirmation", "workspace_confirmation", None),
            ("auto-awaiting-contradictory", "awaiting_confirmation", "workspace_confirmation", now),
            ("auto-unknown-history", "unknown", "notification", now),
            ("auto-completed-history", "completed", "notification", now),
        ]
        for run_id, state, action, started in automation_cases:
            connection.execute(
                """INSERT INTO automation_runs
                   (run_id,rule_id,rule_name,rule_version,trigger_kind,dedupe_key,triggered_at_utc,
                    action_type,state,action_started_at_utc,action_type_v8,result_json)
                   VALUES (?,?,?,1,'manual',?,?,?, ?,?,?,?)""",
                (run_id, rule_id, "合成规则", run_id, now, action, state, started, action,
                 '{"state":"unknown"}' if state == "unknown" else None),
            )
            connection.execute(
                """INSERT INTO automation_run_events
                   (run_id,previous_state,state,event_name,occurred_at_utc,details_json)
                   VALUES (?,NULL,?,'synthetic_fixture',?,'{}')""", (run_id, state, now),
            )
        for run_id in ("auto-awaiting", "auto-awaiting-contradictory"):
            connection.execute(
                """INSERT INTO automation_activities
                   (run_id,activity_type,title,content,payload_json,created_at_utc,acknowledged_at_utc)
                   VALUES (?,'workspace_confirmation','合成确认','不得执行','{}',?,NULL)""", (run_id, now),
            )
        workflow_id = "synthetic-workflow-active"
        _insert_workflow_run(connection, "wf-queued", workflow_id, "queued")
        _insert_workflow_run(connection, "wf-awaiting", workflow_id, "awaiting_approval",
                             active_step_state="awaiting_approval",
                             approval=("approval-pending", "pending", None))
        _insert_workflow_run(connection, "wf-awaiting-anomalous-active", workflow_id, "awaiting_approval",
                             active_step_state="running")
        _insert_workflow_run(connection, "wf-running", workflow_id, "running",
                             active_step_state="running")
        _insert_workflow_run(connection, "wf-completed-history", workflow_id, "completed",
                             approval=("approval-old-unconsumed", "approved", None))
        _insert_workflow_run(connection, "wf-completed-consumed", workflow_id, "completed",
                             approval=("approval-consumed", "approved", now))
        _insert_workflow_run(connection, "wf-unknown-history", workflow_id, "unknown")
        connection.commit()
        return {
            "automation_fixture_ids": [case[0] for case in automation_cases],
            "workflow_fixture_ids": ["wf-queued", "wf-awaiting", "wf-running",
                                      "wf-awaiting-anomalous-active",
                                      "wf-completed-history", "wf-completed-consumed", "wf-unknown-history"],
            "approval_fixture_ids": ["approval-pending", "approval-old-unconsumed", "approval-consumed"],
            "automation_preexisting_activity_acknowledged": int(connection.execute(
                "SELECT COUNT(*) FROM automation_activities WHERE run_id IN ('auto-awaiting','auto-awaiting-contradictory') AND acknowledged_at_utc IS NOT NULL"
            ).fetchone()[0]),
            "task_fixture_ids": [task[0] for task in task_fixtures],
            "synthetic_application_target_id": app_target_id,
            "synthetic_executable_path": str(exe),
        }
    finally:
        store.close()


def prepare_source(source_root: Path, *, legacy_private: bool = False,
                   private_delete_fault: bool = False, main_reset_fault: bool = False) -> dict[str, object]:
    info = helpers.make_source(source_root, abort_permission_reset=main_reset_fault)
    main_db = Path(info["db"])
    store = LocalStore(main_db)
    root = source_root / "正文同意合成目录"
    root.mkdir()
    body_file = root / "Alpha Beta 巡检.txt"
    body_file.write_text("合成正文 Alpha Beta；仅用于隔离迁移权限验证。", encoding="utf-8")
    stat = root.stat()
    directory_id = store.register_file_directory(
        str(root), str(root.resolve()), {"device": int(stat.st_dev), "inode": int(stat.st_ino)},
        ["filesystem.search"], recursive=False,
    )
    store.close()
    personal = PersonalKnowledgeService(main_db, source_root / "app-data" / "knowledge")
    note_id = personal.save_note("迁移合成闪记", "保留的私人闪记正文。", ["synthetic"], note_id="synthetic-note")
    personal.enable_indexing(directory_id, user_confirmed=True)
    built = personal.build_index(directory_id, user_requested=True)
    if built.state != "complete" or built.file_count != 1:
        raise AssertionError(f"synthetic layer-2 index setup failed: {built!r}")
    private_db = personal.database_path
    # Existing v1 schemas are separately exercised through the same normalizer.
    if legacy_private:
        connection = sqlite3.connect(private_db)
        try:
            old_schema = """CREATE TABLE flash_notes(
                note_id TEXT PRIMARY KEY,title TEXT NOT NULL,tags_json TEXT NOT NULL,
                source_note TEXT NOT NULL,body TEXT NOT NULL,created_at_utc TEXT NOT NULL,
                updated_at_utc TEXT NOT NULL)"""
            note = connection.execute("SELECT * FROM flash_notes WHERE note_id=?", (note_id,)).fetchone()
            consents = connection.execute("SELECT directory_id,canonical_path,directory_identity_json,state,indexed_at_utc,file_count,text_bytes,reason FROM directory_index_consents").fetchall()
            files = connection.execute("SELECT directory_id,relative_path,file_name,body,identity_json,file_size,modified_ns,indexed_at_utc FROM indexed_text_files").fetchall()
            connection.execute("PRAGMA foreign_keys=OFF")
            connection.execute("DROP TABLE indexed_text_files")
            connection.execute("DROP TABLE directory_index_consents")
            connection.execute("DROP TABLE flash_notes")
            connection.execute(old_schema)
            connection.executemany("INSERT INTO flash_notes VALUES (?,?,?,?,?,?,?)", [note])
            connection.execute("""CREATE TABLE directory_index_consents(
                directory_id INTEGER PRIMARY KEY,canonical_path TEXT NOT NULL,
                directory_identity_json TEXT NOT NULL,state TEXT NOT NULL,indexed_at_utc TEXT,
                file_count INTEGER NOT NULL DEFAULT 0,text_bytes INTEGER NOT NULL DEFAULT 0,
                reason TEXT NOT NULL DEFAULT '')""")
            connection.execute("""CREATE TABLE indexed_text_files(
                directory_id INTEGER NOT NULL,relative_path TEXT NOT NULL,file_name TEXT NOT NULL,
                body TEXT NOT NULL,identity_json TEXT NOT NULL,file_size INTEGER NOT NULL,
                modified_ns INTEGER NOT NULL,indexed_at_utc TEXT NOT NULL,
                PRIMARY KEY(directory_id,relative_path))""")
            connection.executemany("INSERT INTO directory_index_consents VALUES (?,?,?,?,?,?,?,?)", consents)
            connection.executemany("INSERT INTO indexed_text_files VALUES (?,?,?,?,?,?,?,?)", files)
            connection.execute("PRAGMA user_version=1")
            connection.commit()
        finally:
            connection.close()
    if private_delete_fault:
        connection = sqlite3.connect(private_db)
        try:
            connection.execute("""CREATE TRIGGER synthetic_abort_private_cleanup
                BEFORE DELETE ON indexed_text_files BEGIN SELECT RAISE(ABORT,'synthetic private cleanup fault'); END""")
            connection.commit()
        finally:
            connection.close()
    runtime = add_runtime_fixtures(main_db)
    return {**info, "db": main_db, "private_db": private_db,
            "private_dir_id": directory_id, "synthetic_file": body_file,
            "runtime": runtime, "personal_note_id": note_id}


def first_layer_regrant_and_attempt(main_db: Path, private_dir: Path, directory_id: int) -> dict[str, object]:
    store = LocalStore(main_db)
    try:
        store.set_file_directory_enabled(directory_id, True)
        store.set_file_directory_grant(directory_id, "file.search", "filesystem.search", True)
    finally:
        store.close()
    service = PersonalKnowledgeService(main_db, private_dir)
    search = service.search_index(directory_id, "合成正文")
    reads: list[str] = []
    import super_brain.personal_knowledge as personal_module
    actual_read = personal_module._read_file_no_reparse

    def counted_read(*args, **kwargs):
        reads.append(str(args[1]))
        return actual_read(*args, **kwargs)

    personal_module._read_file_no_reparse = counted_read
    try:
        try:
            result = service.build_index(directory_id, user_requested=True)
            outcome = {"accepted": True, "state": result.state, "file_count": result.file_count}
        except PersonalKnowledgeError as exc:
            outcome = {"accepted": False, "category": exc.category, "message": str(exc)}
    finally:
        personal_module._read_file_no_reparse = actual_read
    connection = sqlite3.connect(service.database_path)
    try:
        state = connection.execute(
            "SELECT state FROM directory_index_consents WHERE directory_id=?", (directory_id,),
        ).fetchone()
        cache_rows = int(connection.execute(
            "SELECT COUNT(*) FROM indexed_text_files WHERE directory_id=?", (directory_id,),
        ).fetchone()[0])
    finally:
        connection.close()
    return {"search_state_after_first_layer_only": search.state,
            "search_hits_after_first_layer_only": len(search.hits),
            "outcome": outcome, "body_read_calls": len(reads), "read_paths": reads,
            "consent_state": state[0] if state else None, "cached_file_rows": cache_rows}


def make_old_private_v1(path: Path) -> None:
    connection = sqlite3.connect(path)
    try:
        connection.executescript("""
        CREATE TABLE flash_notes(note_id TEXT PRIMARY KEY,title TEXT NOT NULL,tags_json TEXT NOT NULL,
          source_note TEXT NOT NULL,body TEXT NOT NULL,created_at_utc TEXT NOT NULL,updated_at_utc TEXT NOT NULL);
        CREATE TABLE directory_index_consents(directory_id INTEGER PRIMARY KEY,canonical_path TEXT NOT NULL,
          directory_identity_json TEXT NOT NULL,state TEXT NOT NULL,indexed_at_utc TEXT,
          file_count INTEGER NOT NULL DEFAULT 0,text_bytes INTEGER NOT NULL DEFAULT 0,reason TEXT NOT NULL DEFAULT '');
        CREATE TABLE indexed_text_files(directory_id INTEGER NOT NULL,relative_path TEXT NOT NULL,
          file_name TEXT NOT NULL,body TEXT NOT NULL,identity_json TEXT NOT NULL,file_size INTEGER NOT NULL,
          modified_ns INTEGER NOT NULL,indexed_at_utc TEXT NOT NULL,PRIMARY KEY(directory_id,relative_path));
        INSERT INTO flash_notes VALUES('v1-note','旧版闪记','[]','','保留','2026-01-01','2026-01-01');
        INSERT INTO directory_index_consents VALUES(1,'C:/synthetic','{}','complete','2026-01-01',1,7,'');
        INSERT INTO indexed_text_files VALUES(1,'a.txt','a.txt','秘密正文','{}',7,1,'2026-01-01');
        PRAGMA user_version=1;
        """)
        connection.commit()
    finally:
        connection.close()


def run_migration(service_type, source_root: Path, local_root: Path) -> tuple[object, object]:
    service = service_type(local_root, ROOT)
    preview = service.preview(source_root)
    result = service.confirm(preview.token, user_confirmed=True)
    return service, result


def main() -> None:
    evidence_dir = Path(__file__).resolve().parents[1] / "raw"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    output: dict[str, object] = {"scope": "disposable synthetic profiles only",
                                "formal_pytest_ee01_static_only": "NOT_RUN",
                                "qt6": "unavailable; formal startup/close UAT ENV-BLOCKED"}
    base = (Path(r"C:\Users\16084\.codex\visualizations\2026\11\16\01a1e1ee-0bea-70d1-84dc-55df0638f3b0")
            / f".zv2-def-central-fix02-{uuid.uuid4().hex[:8]}")
    base.mkdir(parents=True, exist_ok=False)
    try:
        main_impl(base, evidence_dir)
    finally:
        shutil.rmtree(base, ignore_errors=True)


def main_impl(base: Path, evidence_dir: Path) -> None:
        output: dict[str, object] = {"scope": "disposable synthetic profiles only",
                                    "formal_pytest_ee01_static_only": "NOT_RUN",
                                    "qt6": "unavailable; formal startup/close UAT ENV-BLOCKED"}
        BaselineService = load_service(RED_COMMIT, base)
        source_info = prepare_source(base / "source")
        source_main = Path(source_info["db"])
        source_private = Path(source_info["private_db"])
        source_hashes = {"main": digest(source_main), "private": digest(source_private)}
        source_tree_hashes = tree_digests(source_main.parent)
        preserved_tables = (
            "workspaces", "workspace_items", "file_directories", "file_directory_grants",
            "application_targets", "permission_grants", "permission_audit", "workflows",
            "workflow_versions", "workflow_config_events", "workflow_runs",
            "workflow_run_steps", "workflow_events", "workflow_approvals",
            "automation_settings", "automation_rules", "automation_rule_audit",
            "automation_runs", "automation_run_events", "automation_activities",
            "tasks", "task_events", "file_operation_plans", "file_operation_items",
            "workspace_runs", "workspace_run_items",
        )
        source_main_counts = selected_table_counts(source_main, preserved_tables)
        with sqlite3.connect(source_private) as private_source_conn:
            source_note_digest = logical_rows_digest(private_source_conn, "flash_notes")
        output["synthetic_source"] = {"main_sha256": source_hashes["main"],
                                      "private_sha256": source_hashes["private"],
                                      "source_tree_sha256_by_relative_path": source_tree_hashes,
                                      "main_history_and_business_row_counts": source_main_counts,
                                      "private_flash_notes_logical_sha256": source_note_digest,
                                      "private_file_rows": 1,
                                      "private_consent_recursive": 0,
                                      "flash_note_count": 1,
                                      "runtime_fixtures": source_info["runtime"]}

        red_service, red_result = run_migration(BaselineService, source_main.parent, base / "red-local")
        if not red_result.get("success"):
            raise AssertionError(f"baseline migration failed unexpectedly: {red_result}")
        red_main = red_service.destination_root / "workspace.sqlite3"
        red_private = red_service.destination_root / "app-data/knowledge/personal-knowledge.sqlite3"
        red_read = first_layer_regrant_and_attempt(red_main, red_private.parent, int(source_info["private_dir_id"]))
        output["red"] = {"red_commit": RED_COMMIT, "migration": red_result,
                         "first_layer_regrant_then_build": red_read,
                         "reproduces_body_read_without_second_layer_reconsent": bool(
                             red_read["outcome"]["accepted"] and red_read["body_read_calls"] > 0)}

        green_service, green_result = run_migration(ProfileMigrationService, source_main.parent, base / "green-local")
        if not green_result.get("success"):
            raise AssertionError(f"candidate migration failed unexpectedly: {green_result}")
        green_main = green_service.destination_root / "workspace.sqlite3"
        green_private = green_service.destination_root / "app-data/knowledge/personal-knowledge.sqlite3"
        target_main_counts_before_reconsent = selected_table_counts(green_main, preserved_tables)
        with sqlite3.connect(green_private) as private_target_conn:
            private_target_facts_before_reconsent = {
                "flash_note_count": int(private_target_conn.execute(
                    "SELECT COUNT(*) FROM flash_notes").fetchone()[0]),
                "flash_notes_logical_sha256": logical_rows_digest(private_target_conn, "flash_notes"),
                "consent_rows": int(private_target_conn.execute(
                    "SELECT COUNT(*) FROM directory_index_consents").fetchone()[0]),
                "indexed_text_file_rows": int(private_target_conn.execute(
                    "SELECT COUNT(*) FROM indexed_text_files").fetchone()[0]),
            }
        private_archive = green_service.destination_root / "migration-backups/source-personal-knowledge.sqlite3"
        main_archive = green_service.destination_root / "migration-backups/source-workspace.sqlite3"
        with sqlite3.connect(private_archive) as archive_conn:
            private_rollback_archive_facts = {
                "present": True,
                "flash_note_count": int(archive_conn.execute("SELECT COUNT(*) FROM flash_notes").fetchone()[0]),
                "consent_rows": int(archive_conn.execute(
                    "SELECT COUNT(*) FROM directory_index_consents").fetchone()[0]),
                "indexed_text_file_rows": int(archive_conn.execute(
                    "SELECT COUNT(*) FROM indexed_text_files").fetchone()[0]),
                "purpose": "logical source rollback snapshot; not the active V2 private DB path",
            }
        with sqlite3.connect(main_archive) as archive_conn:
            archive_connection_counts = {
                "file_directories_enabled": int(archive_conn.execute(
                    "SELECT COUNT(*) FROM file_directories WHERE enabled<>0").fetchone()[0]),
                "file_directory_grants_enabled": int(archive_conn.execute(
                    "SELECT COUNT(*) FROM file_directory_grants WHERE enabled<>0").fetchone()[0]),
                "permission_grants_enabled": int(archive_conn.execute(
                    "SELECT COUNT(*) FROM permission_grants WHERE enabled<>0").fetchone()[0]),
                "automation_enabled": int(archive_conn.execute(
                    "SELECT enabled FROM automation_settings WHERE singleton_id=1").fetchone()[0]),
                "workflow_enabled": int(archive_conn.execute(
                    "SELECT COUNT(*) FROM workflows WHERE enabled<>0 OR authorized_version IS NOT NULL").fetchone()[0]),
            }
        main_archive_facts = {
            "present": True,
            "purpose": "logical source rollback snapshot; not the active V2 main DB path",
            "pre_migration_authority_facts": archive_connection_counts,
        }
        target_tree_before_duplicate = tree_digests(green_service.destination_root)
        duplicate_service = ProfileMigrationService(base / "green-local", ROOT)
        try:
            duplicate_preview = duplicate_service.preview(source_main.parent)
            duplicate_result = duplicate_service.confirm(
                duplicate_preview.token, user_confirmed=True,
            )
        except MigrationError as exc:
            duplicate_result = {"success": False, "state": "rejected_before_confirmation",
                                "reason": str(exc)}
        target_tree_after_duplicate = tree_digests(green_service.destination_root)
        duplicate_migration_rejected_without_overwrite = (
            duplicate_result.get("success") is False
            and target_tree_before_duplicate == target_tree_after_duplicate
        )
        main = sqlite3.connect(green_main)
        main.row_factory = sqlite3.Row
        try:
            audit = [dict(row) for row in main.execute(
                "SELECT action,decision,reason,details_json FROM permission_audit "
                "WHERE action LIKE 'profile_migration_private_index_%' ORDER BY id"
            )]
            migration_authority_audit = [dict(row) for row in main.execute(
                "SELECT action,decision,reason,details_json FROM permission_audit "
                "WHERE json_extract(details_json,'$.origin')='profile_migration' ORDER BY id"
            )]
            automation = {str(row["run_id"]): str(row["state"]) for row in main.execute(
                "SELECT run_id,state FROM automation_runs ORDER BY run_id")}
            activity_ack = {str(row["run_id"]): row["acknowledged_at_utc"] for row in main.execute(
                "SELECT run_id,acknowledged_at_utc FROM automation_activities ORDER BY run_id")}
            workflows = {str(row["run_id"]): str(row["state"]) for row in main.execute(
                "SELECT run_id,state FROM workflow_runs ORDER BY run_id")}
            tasks = {str(row["task_id"]): {
                "status": str(row["status"]), "authorization_decision": str(row["authorization_decision"]),
                "execution_attempted": row["execution_attempted_at_utc"] is not None,
                "result_json": row["result_json"],
            } for row in main.execute(
                "SELECT task_id,status,authorization_decision,execution_attempted_at_utc,result_json FROM tasks ORDER BY task_id")}
            file_plan_state = str(main.execute(
                "SELECT state FROM file_operation_plans WHERE task_id='task-rename-awaiting'"
            ).fetchone()[0])
            file_item_state = str(main.execute(
                "SELECT state FROM file_operation_items WHERE task_id='task-rename-awaiting' AND item_index=0"
            ).fetchone()[0])
            workspace_run_state = str(main.execute(
                "SELECT state FROM workspace_runs WHERE task_id='task-workspace-approved'"
            ).fetchone()[0])
            workspace_item_state = str(main.execute(
                "SELECT state FROM workspace_run_items WHERE run_id='legacy-workspace-run' AND item_index=0"
            ).fetchone()[0])
            partial_file_plan_state = str(main.execute(
                "SELECT state FROM file_operation_plans WHERE task_id='task-file-partial'"
            ).fetchone()[0])
            partial_file_succeeded_item_state = str(main.execute(
                "SELECT state FROM file_operation_items WHERE task_id='task-file-partial' AND item_index=0"
            ).fetchone()[0])
            partial_workspace_run_state = str(main.execute(
                "SELECT state FROM workspace_runs WHERE task_id='task-workspace-partial'"
            ).fetchone()[0])
            partial_workspace_completed_item_state = str(main.execute(
                "SELECT state FROM workspace_run_items WHERE run_id='legacy-partial-workspace-run' AND item_index=0"
            ).fetchone()[0])
            approvals = {str(row["approval_id"]): (str(row["status"]), row["consumed_at_utc"])
                         for row in main.execute("SELECT approval_id,status,consumed_at_utc FROM workflow_approvals ORDER BY approval_id")}
            settings = int(main.execute("SELECT enabled FROM automation_settings WHERE singleton_id=1").fetchone()[0])
            rules_enabled = int(main.execute("SELECT COUNT(*) FROM automation_rules WHERE enabled<>0 OR authorized_version IS NOT NULL OR authorization_scope_json IS NOT NULL OR enabled_at_utc IS NOT NULL").fetchone()[0])
            workflow_auth = int(main.execute("SELECT COUNT(*) FROM workflows WHERE enabled<>0 OR authorized_version IS NOT NULL").fetchone()[0])
            active_authority_counts = {
                "file_directories": int(main.execute(
                    "SELECT COUNT(*) FROM file_directories WHERE enabled<>0").fetchone()[0]),
                "file_directory_grants": int(main.execute(
                    "SELECT COUNT(*) FROM file_directory_grants WHERE enabled<>0").fetchone()[0]),
                "permission_grants": int(main.execute(
                    "SELECT COUNT(*) FROM permission_grants WHERE enabled<>0").fetchone()[0]),
                "application_targets": int(main.execute(
                    "SELECT COUNT(*) FROM application_targets WHERE enabled<>0").fetchone()[0]),
                "automation_rules": rules_enabled,
                "workflows": workflow_auth,
            }
            private_read = sqlite3.connect(green_private)
            try:
                note_count = int(private_read.execute("SELECT COUNT(*) FROM flash_notes").fetchone()[0])
            finally:
                private_read.close()
            pending_steps = {str(row["run_id"]): int(row["amount"]) for row in main.execute(
                "SELECT run_id,COUNT(*) AS amount FROM workflow_run_steps WHERE state='pending' GROUP BY run_id")}
            approval_events = int(main.execute("SELECT COUNT(*) FROM workflow_events WHERE event_name='profile_migration_approval_invalidated'").fetchone()[0])
        finally:
            main.close()
        green_read = first_layer_regrant_and_attempt(
            green_main, green_private.parent, int(source_info["private_dir_id"]),
        )
        green_private_service = PersonalKnowledgeService(green_main, green_private.parent)
        green_private_service.enable_indexing(int(source_info["private_dir_id"]), user_confirmed=True)
        explicit_result = green_private_service.build_index(int(source_info["private_dir_id"]), user_requested=True)
        store = LocalStore(green_main)
        from super_brain.workflow import WorkflowService, WorkflowAuthorizationError
        from super_brain.tasking import TaskService
        from super_brain.automation_rules import AutomationRuleService
        from super_brain.permissions import PermissionService, PermissionDenied
        from super_brain.skills import SkillRegistry
        from super_brain.applications import ApplicationRegistry
        try:
            workflow_service = WorkflowService(store, TaskService(store, 10))
            automation_service = AutomationRuleService(store, TaskService(store, 10))
            try:
                workflow_service.decide_approval("approval-pending", approved=True)
                pending_approval_rejected = False
            except WorkflowAuthorizationError:
                pending_approval_rejected = True
            permission_service = PermissionService(store, SkillRegistry(store), ApplicationRegistry(store))
            try:
                permission_service.issue_file_search(
                    "task-search-awaiting", int(source_info["directory_active_id"]),
                )
                stale_file_task_rejected = False
            except PermissionDenied:
                stale_file_task_rejected = True
            begin = automation_service.begin_action("auto-queued")
            runtime_needed = automation_service.runtime_needed()
            active_workflow_count = int(store.connection.execute(
                "SELECT COUNT(*) FROM workflow_runs WHERE state IN ('queued','running','awaiting_approval')"
            ).fetchone()[0])
        finally:
            store.close()
        reauthorization_copy = base / "reauthorization-only-copy.sqlite3"
        shutil.copy2(green_main, reauthorization_copy)
        reauth_store = LocalStore(reauthorization_copy)
        try:
            reauth_store.set_application_enabled(int(source_info["runtime"]["synthetic_application_target_id"]), True)
            reauth_permissions = PermissionService(
                reauth_store, SkillRegistry(reauth_store), ApplicationRegistry(reauth_store),
            )
            old_approval = reauth_permissions.issue_application_launch(
                "task-app-approved", "app.launch",
                int(source_info["runtime"]["synthetic_application_target_id"]), user_confirmed=True,
            )
            try:
                reauth_permissions.claim_application_launch(old_approval)
                stale_app_task_claim_rejected = False
            except PermissionDenied:
                stale_app_task_claim_rejected = True
            reauth_task = reauth_store.get_task("task-app-approved")
            reauth_execution_attempted = reauth_task["execution_attempted_at_utc"] is not None
        finally:
            reauth_store.close()
        output["green"] = {
            "migration": green_result, "first_layer_regrant_then_build": green_read,
            "explicit_second_layer_reconsent_result": {"state": explicit_result.state,
                "file_count": explicit_result.file_count, "text_bytes": explicit_result.text_bytes},
            "private_migration_audit": audit, "migration_authority_audit": migration_authority_audit,
            "active_authority_counts": active_authority_counts,
            "automation_settings_enabled": settings,
            "enabled_or_authorized_rule_count": rules_enabled,
            "enabled_or_authorized_workflow_count": workflow_auth,
            "automation_run_states": automation, "automation_activity_acknowledgements": activity_ack,
            "workflow_run_states": workflows, "workflow_approval_states": approvals,
            "legacy_task_states": tasks, "legacy_file_rename_plan_state": file_plan_state,
            "legacy_file_rename_item_state": file_item_state,
            "legacy_workspace_run_state": workspace_run_state,
            "legacy_workspace_item_state": workspace_item_state,
            "partial_file_plan_state": partial_file_plan_state,
            "partial_file_succeeded_item_state": partial_file_succeeded_item_state,
            "partial_workspace_run_state": partial_workspace_run_state,
            "partial_workspace_completed_item_state": partial_workspace_completed_item_state,
            "workflow_pending_step_counts": pending_steps, "approval_invalidation_events": approval_events,
            "active_workflow_count": active_workflow_count,
            "old_approval_rejected_by_service": pending_approval_rejected,
            "old_file_task_rejected_by_service": stale_file_task_rejected,
            "old_app_approval_rejected_after_new_permissions": stale_app_task_claim_rejected,
            "execution_attempted_after_reauthorization_check": reauth_execution_attempted,
            "automation_runtime_needed": runtime_needed, "old_automation_begin_action": begin,
            "flash_note_count_preserved": note_count,
            "source_main_history_and_business_row_counts": source_main_counts,
            "target_main_history_and_business_row_counts_before_reconsent": target_main_counts_before_reconsent,
            "main_rows_not_lost": all(target_main_counts_before_reconsent.get(table, -1) >= count
                                       for table, count in source_main_counts.items()),
            "private_facts_before_reconsent": private_target_facts_before_reconsent,
            "rollback_archive_private": private_rollback_archive_facts,
            "rollback_archive_main": main_archive_facts,
            "private_flash_notes_preserved_before_reconsent": (
                private_target_facts_before_reconsent["flash_notes_logical_sha256"] == source_note_digest
                and private_target_facts_before_reconsent["flash_note_count"] > 0
            ),
            "duplicate_migration": duplicate_result,
            "duplicate_migration_rejected_without_overwrite": duplicate_migration_rejected_without_overwrite,
            "target_tree_unchanged_by_duplicate_migration": (
                target_tree_before_duplicate == target_tree_after_duplicate
            ),
            "source_main_sha256_before_after": [source_hashes["main"], digest(source_main)],
            "source_private_sha256_before_after": [source_hashes["private"], digest(source_private)],
            "source_tree_sha256_before_after": [source_tree_hashes, tree_digests(source_main.parent)],
            "source_hashes_unchanged": (
                source_hashes == {"main": digest(source_main), "private": digest(source_private)}
                and source_tree_hashes == tree_digests(source_main.parent)
            ),
        }

        # Pre-publish failures at each normalized stage must leave only source data.
        rollback_cases = []
        private_fail_info = prepare_source(base / "private-fault-source", private_delete_fault=True)
        private_db = Path(private_fail_info["db"])
        private_db2 = Path(private_fail_info["private_db"])
        hashes = {"main": digest(private_db), "private": digest(private_db2)}
        fail_service = ProfileMigrationService(base / "private-fault-local", ROOT)
        preview = fail_service.preview(private_db.parent)
        fail_result = fail_service.confirm(preview.token, user_confirmed=True)
        rollback_cases.append({"failure_point": "private_cache_cleanup", "result": fail_result,
            "target_absent": not fail_service.destination_root.exists(),
            "source_hashes_unchanged": hashes == {"main": digest(private_db), "private": digest(private_db2)},
            "stages_remaining": [p.name for p in fail_service.destination_root.parent.glob(".p-*") if p.is_dir()],
            "lock_absent": not (fail_service.destination_root.parent / ".profile-migration.lock").exists()})

        main_fail_info = prepare_source(base / "main-fault-source", main_reset_fault=True)
        main_db = Path(main_fail_info["db"])
        main_private = Path(main_fail_info["private_db"])
        hashes2 = {"main": digest(main_db), "private": digest(main_private)}
        main_fail_service = ProfileMigrationService(base / "main-fault-local", ROOT)
        main_preview = main_fail_service.preview(main_db.parent)
        main_fail_result = main_fail_service.confirm(main_preview.token, user_confirmed=True)
        rollback_cases.append({"failure_point": "main_authority_normalization", "result": main_fail_result,
            "target_absent": not main_fail_service.destination_root.exists(),
            "source_hashes_unchanged": hashes2 == {"main": digest(main_db), "private": digest(main_private)},
            "stages_remaining": [p.name for p in main_fail_service.destination_root.parent.glob(".p-*") if p.is_dir()],
            "lock_absent": not (main_fail_service.destination_root.parent / ".profile-migration.lock").exists()})

        audit_fail_info = prepare_source(base / "audit-fault-source")
        audit_db = Path(audit_fail_info["db"])
        audit_private = Path(audit_fail_info["private_db"])
        audit_connection = sqlite3.connect(audit_db)
        try:
            audit_connection.execute("""CREATE TRIGGER synthetic_abort_migration_audit
                BEFORE INSERT ON permission_audit
                WHEN NEW.action LIKE 'profile_migration_private_index_%'
                BEGIN SELECT RAISE(ABORT,'synthetic migration audit fault'); END""")
            audit_connection.commit()
        finally:
            audit_connection.close()
        hashes_audit = {"main": digest(audit_db), "private": digest(audit_private)}
        audit_fail_service = ProfileMigrationService(base / "audit-fault-local", ROOT)
        audit_preview = audit_fail_service.preview(audit_db.parent)
        audit_fail_result = audit_fail_service.confirm(audit_preview.token, user_confirmed=True)
        rollback_cases.append({"failure_point": "private_authorization_audit", "result": audit_fail_result,
            "target_absent": not audit_fail_service.destination_root.exists(),
            "source_hashes_unchanged": hashes_audit == {"main": digest(audit_db), "private": digest(audit_private)},
            "stages_remaining": [p.name for p in audit_fail_service.destination_root.parent.glob(".p-*") if p.is_dir()],
            "lock_absent": not (audit_fail_service.destination_root.parent / ".profile-migration.lock").exists()})

        prepublish_info = prepare_source(base / "prepublish-source")
        prepublish_db = Path(prepublish_info["db"])
        prepublish_private = Path(prepublish_info["private_db"])
        hashes3 = {"main": digest(prepublish_db), "private": digest(prepublish_private)}
        prepublish_service = ProfileMigrationService(base / "prepublish-local", ROOT)
        prepublish_preview = prepublish_service.preview(prepublish_db.parent)
        prepublish_service._validate_copied_assets = lambda _stage: (_ for _ in ()).throw(RuntimeError("synthetic publish gate fault"))
        prepublish_result = prepublish_service.confirm(prepublish_preview.token, user_confirmed=True)
        rollback_cases.append({"failure_point": "before_publish_asset_validation", "result": prepublish_result,
            "target_absent": not prepublish_service.destination_root.exists(),
            "source_hashes_unchanged": hashes3 == {"main": digest(prepublish_db), "private": digest(prepublish_private)},
            "stages_remaining": [p.name for p in prepublish_service.destination_root.parent.glob(".p-*") if p.is_dir()],
            "lock_absent": not (prepublish_service.destination_root.parent / ".profile-migration.lock").exists()})
        output["atomic_failure_cases"] = rollback_cases

        # An old private schema is accepted but only its body authority/cache is removed.
        legacy = base / "legacy-private-v1.sqlite3"
        make_old_private_v1(legacy)
        legacy_facts = ProfileMigrationService._normalize_private_authorizations(legacy)
        legacy_conn = sqlite3.connect(legacy)
        try:
            legacy_schema = int(legacy_conn.execute("PRAGMA user_version").fetchone()[0])
            legacy_note_count = int(legacy_conn.execute("SELECT COUNT(*) FROM flash_notes").fetchone()[0])
            legacy_consent_count = int(legacy_conn.execute("SELECT COUNT(*) FROM directory_index_consents").fetchone()[0])
            legacy_cache_count = int(legacy_conn.execute("SELECT COUNT(*) FROM indexed_text_files").fetchone()[0])
        finally:
            legacy_conn.close()
        output["old_private_schema_compatibility"] = {"user_version": legacy_schema,
            "flash_notes_preserved": legacy_note_count == 1,
            "consents_remaining": legacy_consent_count, "body_cache_remaining": legacy_cache_count,
            "normalization": legacy_facts}

        legacy_source = prepare_source(base / "legacy-v1-source")
        legacy_source_private = Path(legacy_source["private_db"])
        legacy_source_private.unlink()
        make_old_private_v1(legacy_source_private)
        legacy_source_hashes = {"main": digest(Path(legacy_source["db"])),
                                "private": digest(legacy_source_private)}
        legacy_migration_service, legacy_migration_result = run_migration(
            ProfileMigrationService, Path(legacy_source["db"]).parent, base / "legacy-v1-local",
        )
        migrated_legacy_private = legacy_migration_service.destination_root / "app-data/knowledge/personal-knowledge.sqlite3"
        migrated_legacy = sqlite3.connect(migrated_legacy_private)
        try:
            legacy_migrated_facts = {
                "user_version": int(migrated_legacy.execute("PRAGMA user_version").fetchone()[0]),
                "notes": int(migrated_legacy.execute("SELECT COUNT(*) FROM flash_notes").fetchone()[0]),
                "consents": int(migrated_legacy.execute("SELECT COUNT(*) FROM directory_index_consents").fetchone()[0]),
                "cache": int(migrated_legacy.execute("SELECT COUNT(*) FROM indexed_text_files").fetchone()[0]),
            }
        finally:
            migrated_legacy.close()
        output["legacy_private_full_migration"] = {
            "result": legacy_migration_result, "target_facts": legacy_migrated_facts,
            "source_hashes_unchanged": legacy_source_hashes == {
                "main": digest(Path(legacy_source["db"])), "private": digest(legacy_source_private)},
        }

        passed = bool(
            output["red"]["reproduces_body_read_without_second_layer_reconsent"]
            and output["red"]["first_layer_regrant_then_build"]["search_hits_after_first_layer_only"] == 1
            and not green_read["outcome"]["accepted"] and green_read["body_read_calls"] == 0
            and green_read["search_hits_after_first_layer_only"] == 0
            and explicit_result.state == "complete" and explicit_result.file_count == 1
            and output["green"]["source_hashes_unchanged"] and note_count == 1
            and output["green"]["main_rows_not_lost"]
            and output["green"]["private_flash_notes_preserved_before_reconsent"]
            and output["green"]["duplicate_migration_rejected_without_overwrite"]
            and active_authority_counts == {"file_directories": 0, "file_directory_grants": 0,
                                            "permission_grants": 0, "application_targets": 0,
                                            "automation_rules": 0, "workflows": 0}
            and bool(migration_authority_audit)
            and all(json.loads(str(row["details_json"])).get("origin") == "profile_migration"
                    for row in migration_authority_audit)
            and settings == 0 and rules_enabled == 0 and workflow_auth == 0
            and automation["auto-queued"] == "skipped" and automation["auto-claimed"] == "skipped"
            and automation["auto-running"] == "unknown"
            and automation["auto-awaiting"] == "cancelled"
            and automation["auto-awaiting-contradictory"] == "unknown"
            and automation["auto-unknown-history"] == "unknown"
            and automation["auto-completed-history"] == "completed"
            and activity_ack.get("auto-awaiting") is None
            and workflows["wf-queued"] == "skipped" and workflows["wf-awaiting"] == "skipped"
            and workflows["wf-running"] == "needs_review"
            and workflows["wf-completed-history"] == "completed"
            and workflows["wf-unknown-history"] == "unknown"
            and tasks["task-search-awaiting"]["status"] == "cancelled"
            and tasks["task-search-awaiting"]["authorization_decision"] == "denied"
            and tasks["task-app-approved"]["status"] == "cancelled"
            and tasks["task-app-approved"]["authorization_decision"] == "denied"
            and tasks["task-deferred"]["status"] == "cancelled"
            and tasks["task-app-running"]["status"] == "failed"
            and json.loads(str(tasks["task-app-running"]["result_json"]))["outcome"] == "unknown_needs_review"
            and tasks["task-app-running"]["execution_attempted"]
            and tasks["task-completed"]["status"] == "completed"
            and tasks["task-workspace-approved"]["status"] == "cancelled"
            and tasks["task-rename-awaiting"]["status"] == "cancelled"
            and tasks["task-file-partial"]["status"] == "failed"
            and json.loads(str(tasks["task-file-partial"]["result_json"]))["outcome"] == "unknown_needs_review"
            and tasks["task-workspace-partial"]["status"] == "failed"
            and json.loads(str(tasks["task-workspace-partial"]["result_json"]))["outcome"] == "unknown_needs_review"
            and tasks["task-pending-started-time"]["status"] == "failed"
            and json.loads(str(tasks["task-pending-started-time"]["result_json"]))["outcome"] == "unknown_needs_review"
            and file_plan_state == "cancelled" and file_item_state == "not_attempted"
            and workspace_run_state == "cancelled" and workspace_item_state == "not_attempted"
            and partial_file_plan_state == "partial_failure"
            and partial_file_succeeded_item_state == "succeeded"
            and partial_workspace_run_state == "partial_failure"
            and partial_workspace_completed_item_state == "completed"
            and workflows["wf-awaiting-anomalous-active"] == "needs_review"
            and approvals["approval-pending"][0] == "cancelled"
            and approvals["approval-old-unconsumed"][0] == "cancelled"
            and approvals["approval-consumed"] == ("approved", "2026-12-08T03:00:00+00:00")
            and pending_approval_rejected and stale_file_task_rejected
            and stale_app_task_claim_rejected and not reauth_execution_attempted
            and begin is None and runtime_needed is False and active_workflow_count == 0
            and all(case["result"]["success"] is False and case["target_absent"]
                    and case["source_hashes_unchanged"] and not case["stages_remaining"] and case["lock_absent"]
                    for case in rollback_cases)
            and legacy_schema == 1 and legacy_note_count == 1 and legacy_consent_count == 0 and legacy_cache_count == 0
            and legacy_migration_result["success"] is True
            and legacy_migrated_facts == {"user_version": 1, "notes": 1, "consents": 0, "cache": 0}
            and output["legacy_private_full_migration"]["source_hashes_unchanged"] is True
        )
        output["overall"] = "PASS" if passed else "FAIL"
        result_path = evidence_dir / "migration_closure_probe.json"
        result_path.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(output, ensure_ascii=False, indent=2))
        if not passed:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
