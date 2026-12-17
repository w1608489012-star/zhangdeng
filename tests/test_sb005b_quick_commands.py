from __future__ import annotations

import shutil
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from super_brain.app import SuperBrainApp
from super_brain.automation import WorkspaceService
from super_brain.quick_commands import (
    MAX_COMMANDS,
    MAX_RESULTS,
    QuickCommand,
    QuickCommandService,
)
from super_brain.storage import LocalStore, SCHEMA_VERSION
from super_brain.tasking import TaskService

ROOT = Path(__file__).resolve().parents[1]
V9_FIXTURE = ROOT / "tests" / "fixtures" / "sb005a-schema-v9.sqlite3"


class StaticProvider:
    def __init__(self, rows: tuple[QuickCommand, ...]) -> None:
        self.rows = rows

    def commands(self):
        return self.rows


class FailingV10Store(LocalStore):
    def _create_v10_schema(self) -> None:
        super()._create_v10_schema()
        raise sqlite3.OperationalError("injected v10 migration failure")


class QuickCommandServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.store = LocalStore(self.root / "quick-commands.sqlite3")
        self.tasks = TaskService(self.store, sample_interval_seconds=10)
        self.service = QuickCommandService(self.tasks)

    def tearDown(self) -> None:
        self.store.close()
        self.temporary.cleanup()

    def test_chinese_keywords_and_aliases_search_registered_capabilities(self) -> None:
        self.assertIn("skill.file.search", {row.command_id for row in self.service.search("搜索文件")})
        self.assertIn("skill.workspace.launch", {
            row.command_id for row in self.service.search("场景")
        })
        self.assertIn("quick.device.trends", {
            row.command_id for row in self.service.search("CPU 趋势")
        })
        diagnostic_matches = {row.command_id for row in self.service.search("诊断")}
        self.assertIn("quick.diagnostics", diagnostic_matches)
        self.assertNotIn("quick.device.trends", diagnostic_matches)
        self.assertEqual(self.service.search("完全不存在的能力"), ())

    def test_registered_apps_directories_and_workspaces_are_searchable(self) -> None:
        executable = self.root / "Study Editor.exe"
        executable.write_bytes(b"test application marker")
        app_id = self.tasks.register_application(str(executable))
        directory = self.root / "课程资料"
        directory.mkdir()
        directory_id = self.tasks.register_file_directory(
            str(directory), allow_search=True, allow_rename=False,
            allow_open_directory=True,
        )
        workspaces = WorkspaceService(self.tasks)
        workspace_id = workspaces.create_workspace(
            "Python 学习空间", "快捷命令测试", [("application", app_id)],
        )

        commands = {item.command_id: item for item in self.service.refresh()}
        self.assertIn(f"application:{app_id}", commands)
        self.assertIn(f"directory:{directory_id}", commands)
        self.assertIn(f"workspace:{workspace_id}", commands)
        self.assertEqual(self.service.search("学习空间")[0].target_id, workspace_id)
        self.assertEqual(self.service.search("课程资料")[0].target_id, str(directory_id))
        self.assertEqual(self.service.search("Study Editor")[0].target_id, str(app_id))

    def test_disabled_skills_remain_visible_with_reason_and_cannot_route(self) -> None:
        self.tasks.set_skill_enabled("file.search", False)
        row = self.service.get("skill.file.search", refresh=True)
        self.assertIsNotNone(row)
        self.assertFalse(row.enabled)
        self.assertIn("已停用", row.unavailable_reason)

        app = object.__new__(SuperBrainApp)
        app._quick_command_service = self.service
        app.task_service = self.tasks
        app.root = None
        app.open_skills_center = Mock()
        with patch("super_brain.app.messagebox.showwarning"), patch(
            "super_brain.app.messagebox.askyesno", return_value=False,
        ):
            self.assertFalse(app.activate_quick_command("skill.file.search"))
        app.open_skills_center.assert_not_called()

    def test_application_route_delegates_to_existing_per_launch_preview(self) -> None:
        executable = self.root / "Approved Editor.exe"
        executable.write_bytes(b"registered executable fixture")
        app_id = self.tasks.register_application(str(executable))
        app = object.__new__(SuperBrainApp)
        app._quick_command_service = self.service
        app.task_service = self.tasks
        app.root = None
        app.open_skills_center = Mock()

        self.assertTrue(app.activate_quick_command(f"application:{app_id}"))
        app.open_skills_center.assert_called_once_with(
            application_id=app_id, preview_application=True,
        )
        self.assertEqual(self.store.list_tasks(20), [])

        app.open_skills_center.reset_mock()
        self.tasks.set_application_enabled(app_id, False)
        with patch("super_brain.app.messagebox.showwarning"), patch(
            "super_brain.app.messagebox.askyesno", return_value=False,
        ):
            self.assertFalse(app.activate_quick_command(f"application:{app_id}"))
        app.open_skills_center.assert_not_called()

    def test_directory_workspace_and_file_entries_open_existing_flows(self) -> None:
        executable = self.root / "Flow App.exe"
        executable.write_bytes(b"registered executable fixture")
        app_id = self.tasks.register_application(str(executable))
        folder = self.root / "Flow Folder"
        folder.mkdir()
        directory_id = self.tasks.register_file_directory(
            str(folder), allow_search=True, allow_rename=False,
            allow_open_directory=True,
        )
        workspace_id = WorkspaceService(self.tasks).create_workspace(
            "Flow Workspace", "", [("application", app_id)],
        )
        app = object.__new__(SuperBrainApp)
        app._quick_command_service = self.service
        app.task_service = self.tasks
        app.root = None
        app.open_automation_center = Mock()
        app.open_file_workspace = Mock()

        self.assertTrue(app.activate_quick_command(f"directory:{directory_id}"))
        app.open_automation_center.assert_called_once_with(directory_id=directory_id)
        app.open_automation_center.reset_mock()
        self.assertTrue(app.activate_quick_command(f"workspace:{workspace_id}"))
        app.open_automation_center.assert_called_once_with(workspace_id=workspace_id)
        self.assertTrue(app.activate_quick_command("skill.file.search"))
        app.open_file_workspace.assert_called_once_with()
        self.assertEqual(self.store.list_tasks(100), [])

    def test_static_navigation_commands_route_to_existing_modules(self) -> None:
        app = object.__new__(SuperBrainApp)
        app._quick_command_service = self.service
        app.task_service = self.tasks
        app.root = None
        for name in (
            "open_device_profile", "open_trends", "open_health_records",
            "open_coordination_center", "open_automation_rules", "open_workflow_center",
            "open_window_center", "open_skills_center", "open_diagnostic_center",
        ):
            setattr(app, name, Mock())

        routes = {
            "quick.device.profile": "open_device_profile",
            "quick.device.trends": "open_trends",
            "quick.diagnostics": "open_diagnostic_center",
            "quick.device.records": "open_health_records",
            "quick.coordination": "open_coordination_center",
            "skill.automation.rules": "open_automation_rules",
            "skill.workflow.engine": "open_workflow_center",
            "quick.skills": "open_skills_center",
        }
        for command_id, method in routes.items():
            self.assertTrue(app.activate_quick_command(command_id), command_id)
            getattr(app, method).assert_called()

        if sys.platform == "win32":
            self.assertTrue(app.activate_quick_command("skill.desktop.window.switch"))
            app.open_window_center.assert_called_once()
        else:
            # The Windows-only feature is unavailable on non-Windows hosts.
            with patch("super_brain.app.messagebox.showwarning"):
                self.assertFalse(app.activate_quick_command("skill.desktop.window.switch"))
            app.open_window_center.assert_not_called()

    def test_gui_keyboard_controls_and_runtime_boundaries_are_explicit(self) -> None:
        gui_source = (ROOT / "src" / "super_brain" / "quick_commands_gui.py").read_text(encoding="utf-8")
        app_source = (ROOT / "src" / "super_brain" / "app.py").read_text(encoding="utf-8")
        quick_source = (ROOT / "src" / "super_brain" / "quick_commands.py").read_text(encoding="utf-8")
        for expected in (
            'self.tree.bind("<Up>"', 'self.tree.bind("<Down>"',
            'self.tree.bind("<Return>"', 'self.window.bind("<Escape>"',
            'self.query_entry.bind("<KeyRelease>"', 'self.window.destroy()',
            "self.service.clear()",
        ):
            self.assertIn(expected, gui_source)
        self.assertIn('("⌕  搜索功能、文件、设备…    Ctrl+K", self.open_quick_command_center)', app_source)
        self.assertIn('"<Control-k>"', app_source)
        for source in (gui_source, quick_source):
            lowered = source.casefold()
            for forbidden in ("import socket", "import requests", "import subprocess", "shell=True", "urlopen("):
                self.assertNotIn(forbidden, lowered)
        self.assertNotIn("import windowing", quick_source)
        self.assertNotIn("search_directory(", quick_source)

    def test_directory_and_workspace_entries_recheck_current_authorization(self) -> None:
        executable = self.root / "Workspace App.exe"
        executable.write_bytes(b"registered executable fixture")
        app_id = self.tasks.register_application(str(executable))
        folder = self.root / "Authorized Folder"
        folder.mkdir()
        directory_id = self.tasks.register_file_directory(
            str(folder), allow_search=False, allow_rename=False,
            allow_open_directory=True,
        )
        workspaces = WorkspaceService(self.tasks)
        workspace_id = workspaces.create_workspace(
            "Authorized Workspace", "", [("application", app_id)],
        )

        commands = {item.command_id: item for item in self.service.refresh()}
        self.assertTrue(commands[f"directory:{directory_id}"].enabled)
        self.assertTrue(commands[f"workspace:{workspace_id}"].enabled)

        self.tasks.set_file_directory_grant(
            directory_id, "filesystem.open_directory", "filesystem.open_directory", False,
        )
        workspaces.set_workspace_enabled(workspace_id, False)
        commands = {item.command_id: item for item in self.service.refresh()}
        self.assertFalse(commands[f"directory:{directory_id}"].enabled)
        self.assertIn("权限", commands[f"directory:{directory_id}"].unavailable_reason)
        self.assertFalse(commands[f"workspace:{workspace_id}"].enabled)
        self.assertIn("停用", commands[f"workspace:{workspace_id}"].unavailable_reason)

    def test_result_ranking_deduplication_and_fixed_result_cap(self) -> None:
        first = QuickCommand(
            "z.first", "中文工具", "用途", "测试模块", ("快速工具",), "test",
        )
        duplicate = replace(first, name="不应覆盖的重复项")
        rows = tuple(
            QuickCommand(
                f"entry.{index:03}", f"入口 {index:03}", "用途", "测试模块",
                ("匹配词",), "test",
            )
            for index in range(MAX_RESULTS + 10)
        )
        service = QuickCommandService(
            self.tasks, providers=(StaticProvider((first, *rows)), StaticProvider((duplicate,))),
        )
        self.assertEqual(len(service.commands()), MAX_RESULTS + 11)
        self.assertEqual(len(service.search("匹配词")), MAX_RESULTS)
        self.assertEqual(
            [row.command_id for row in service.search("匹配词")],
            sorted(row.command_id for row in service.search("匹配词")),
        )
        chosen = service.get("z.first")
        self.assertEqual(chosen.name, "中文工具")
        self.assertLessEqual(len(service.search("")), MAX_RESULTS)

        capped = QuickCommandService(
            self.tasks,
            providers=(StaticProvider(tuple(
                QuickCommand(f"bounded.{i}", f"能力 {i}", "用途", "模块", (), "test")
                for i in range(MAX_COMMANDS + 20)
            )),),
        )
        self.assertEqual(len(capped.commands()), MAX_COMMANDS)

    def test_pins_reuse_existing_favorites_and_keep_order_after_reopen(self) -> None:
        profile_id = "quick.device.profile"
        trends_id = "quick.device.trends"
        skill_entry_id = "skill.file.search"
        self.service.toggle_pin(profile_id)
        self.service.toggle_pin(trends_id)
        self.service.toggle_pin(skill_entry_id)
        pinned = {row.command_id: row for row in self.service.refresh()}
        self.assertTrue(pinned[profile_id].pinned)
        self.assertTrue(pinned[trends_id].pinned)
        self.assertTrue(pinned[skill_entry_id].pinned)
        self.assertTrue(self.tasks.skills.get("file.search").enabled)
        self.service.move_pin(trends_id, -1)
        ordered = [str(row["target_id"]) for row in self.store.favorites()]
        self.assertLess(ordered.index(trends_id), ordered.index(profile_id))

        # Pin mutations use the existing WorkspaceService and survive database reopen.
        database = self.store.database_path
        self.store.close()
        self.store = LocalStore(database)
        self.tasks = TaskService(self.store, sample_interval_seconds=10)
        self.service = QuickCommandService(self.tasks)
        reopened = {row.command_id: row for row in self.service.commands()}
        self.assertTrue(reopened[profile_id].pinned)
        self.assertTrue(reopened[trends_id].pinned)
        self.assertTrue(reopened[skill_entry_id].pinned)
        self.assertLess(reopened[trends_id].favorite_order, reopened[profile_id].favorite_order)

    def test_query_typing_is_memory_only_and_does_not_start_file_or_window_scan(self) -> None:
        before = {
            "tasks": len(self.store.list_tasks(500)),
            "audit": len(self.store.permission_audit(500)),
            "file_plans": int(self.store.connection.execute(
                "SELECT COUNT(*) FROM file_operation_plans",
            ).fetchone()[0]),
        }
        for query in ("f", "fi", "file", "搜索", "文件", "CPU", "unknown"):
            self.service.search(query)
        after = {
            "tasks": len(self.store.list_tasks(500)),
            "audit": len(self.store.permission_audit(500)),
            "file_plans": int(self.store.connection.execute(
                "SELECT COUNT(*) FROM file_operation_plans",
            ).fetchone()[0]),
        }
        self.assertEqual(before, after)
        gui_source = (ROOT / "src" / "super_brain" / "quick_commands_gui.py").read_text(encoding="utf-8")
        self.assertIn('"<KeyRelease>"', gui_source)
        self.assertIn("self.service.search(self.query.get())", gui_source)
        self.assertNotIn("search_directory(", gui_source)
        self.assertNotIn("enumerate_windows(", gui_source)

    def test_command_favorites_are_allowlisted_and_do_not_grant_skill_permissions(self) -> None:
        workspaces = WorkspaceService(self.tasks)
        grants_before = int(self.store.connection.execute(
            "SELECT COUNT(*) FROM permission_grants",
        ).fetchone()[0])
        with self.assertRaisesRegex(ValueError, "未审核"):
            workspaces.add_favorite("command", "os.system")
        favorite_id = workspaces.add_favorite("command", "quick.skills")
        favorite = next(row for row in workspaces.list_favorites() if row["favorite_id"] == favorite_id)
        self.assertTrue(favorite["currently_authorized"])
        self.assertEqual(int(self.store.connection.execute(
            "SELECT COUNT(*) FROM permission_grants",
        ).fetchone()[0]), grants_before)
        self.assertTrue(any(
            row["permission"] == "favorite.configuration" and row["action"] == "favorite_added"
            for row in self.store.permission_audit(20)
        ))

    def test_app_route_does_not_execute_free_form_text(self) -> None:
        app = object.__new__(SuperBrainApp)
        app._quick_command_service = self.service
        app.task_service = self.tasks
        app.root = None
        app.open_skills_center = Mock()
        with patch("super_brain.app.messagebox.showwarning"):
            self.assertFalse(app.activate_quick_command("echo arbitrary command"))
        app.open_skills_center.assert_not_called()

    def test_late_favorites_across_categories_survive_database_caps(self) -> None:
        pinned_executable = self.root / "ZZZZ_Pinned_Important.exe"
        pinned_executable.write_bytes(b"fixture executable marker")
        app_id = self.tasks.register_application(str(pinned_executable))

        pinned_directory = self.root / "ZZZ_Pinned_Directory"
        pinned_directory.mkdir()
        directory_id = self.tasks.register_file_directory(
            str(pinned_directory), allow_search=False, allow_rename=False,
            allow_open_directory=True,
        )
        workspace_id = WorkspaceService(self.tasks).create_workspace(
            "ZZZ Pinned Workspace", "favorite after sorted targets", [("application", app_id)],
        )
        favorites = WorkspaceService(self.tasks)
        favorites.add_favorite("application", app_id)
        favorites.add_favorite("directory", directory_id)
        favorites.add_favorite("workspace", workspace_id)

        # Populate each underlying table with more than one catalog page of
        # alphabetically earlier rows. The favorite is last by display order.
        app_base = dict(self.store.get_application_target(app_id))
        app_base.pop("id")
        app_columns = ",".join(app_base)
        app_placeholders = ",".join("?" for _ in app_base)
        directory_base = dict(self.store.get_file_directory(directory_id))
        directory_base.pop("id")
        directory_columns = ",".join(directory_base)
        directory_placeholders = ",".join("?" for _ in directory_base)
        timestamp = "2026-10-23T00:00:00+00:00"
        with self.store.connection:
            for index in range(MAX_COMMANDS + 8):
                app = dict(app_base)
                app["display_name"] = f"AAA_Registered_{index:04}"
                app["canonical_path"] = str(self.root / f"AAA_{index:04}.exe")
                app["executable_path"] = app["canonical_path"]
                self.store.connection.execute(
                    f"INSERT INTO application_targets ({app_columns}) VALUES ({app_placeholders})",
                    tuple(app.values()),
                )

                directory = dict(directory_base)
                directory["display_path"] = str(self.root / f"AAA_Directory_{index:04}")
                directory["canonical_path"] = directory["display_path"]
                self.store.connection.execute(
                    f"INSERT INTO file_directories ({directory_columns}) VALUES ({directory_placeholders})",
                    tuple(directory.values()),
                )
                workspace_number = f"{index:04}"
                self.store.connection.execute(
                    """INSERT INTO workspaces
                       (workspace_id, name, description, enabled, version, created_at_utc, updated_at_utc)
                       VALUES (?, ?, '', 1, 1, ?, ?)""",
                    (f"aaa-workspace-{workspace_number}", f"AAA Workspace {workspace_number}",
                     timestamp, timestamp),
                )

        service = QuickCommandService(self.tasks)
        self.assertLessEqual(len(service.commands()), MAX_COMMANDS)
        by_target = {
            (item.favorite_type, item.favorite_target_id): item
            for item in service.commands()
        }
        self.assertIn(("application", str(app_id)), by_target)
        self.assertIn(("directory", str(directory_id)), by_target)
        self.assertIn(("workspace", workspace_id), by_target)
        self.assertEqual(
            [(item.favorite_type, item.favorite_target_id) for item in service.commands()[:3]],
            [("application", str(app_id)), ("directory", str(directory_id)),
             ("workspace", workspace_id)],
        )
        self.assertEqual(service.search("ZZZZ_Pinned_Important")[0].target_id, str(app_id))
        self.assertEqual(service.search("ZZZ_Pinned_Directory")[0].target_id, str(directory_id))
        self.assertEqual(service.search("ZZZ Pinned Workspace")[0].target_id, workspace_id)
        self.assertEqual(service.catalog_notice, "")

    def test_revoked_favorite_remains_visible_as_unavailable(self) -> None:
        executable = self.root / "Pinned but revoked.exe"
        executable.write_bytes(b"fixture executable marker")
        app_id = self.tasks.register_application(str(executable))
        directory = self.root / "Pinned Directory with revoked permission"
        directory.mkdir()
        directory_id = self.tasks.register_file_directory(
            str(directory), allow_search=False, allow_rename=False,
            allow_open_directory=True,
        )
        favorites = WorkspaceService(self.tasks)
        favorites.add_favorite("application", app_id)
        favorites.add_favorite("directory", directory_id)
        self.service.toggle_pin("skill.file.search")
        self.tasks.set_application_enabled(app_id, False)
        self.tasks.set_file_directory_grant(
            directory_id, "filesystem.open_directory", "filesystem.open_directory", False,
        )
        self.tasks.set_skill_enabled("file.search", False)

        service = QuickCommandService(self.tasks)
        commands = {
            (row.favorite_type, row.favorite_target_id): row for row in service.commands()
        }
        pinned_app = commands[("application", str(app_id))]
        self.assertFalse(pinned_app.enabled)
        self.assertTrue(pinned_app.favorite_enabled)
        self.assertIn("停用", pinned_app.unavailable_reason)
        pinned_directory = commands[("directory", str(directory_id))]
        self.assertFalse(pinned_directory.enabled)
        self.assertIn("权限", pinned_directory.unavailable_reason)
        pinned_skill = next(
            row for row in service.commands()
            if row.favorite_type == "skill" and row.favorite_target_id == "file.search"
        )
        self.assertFalse(pinned_skill.enabled)
        self.assertTrue(pinned_skill.favorite_enabled)
        self.assertIn("已停用", pinned_skill.unavailable_reason)

    def test_retired_ai_favorite_is_preserved_but_unavailable(self) -> None:
        timestamp = "2026-10-29T00:00:00+00:00"
        self.service.toggle_pin("quick.device.profile")
        current_favorite = self.store.favorite_for_target("command", "quick.device.profile")
        self.assertIsNotNone(current_favorite)
        with self.store.connection:
            cursor = self.store.connection.execute(
                """INSERT INTO favorites
                   (target_type, target_id, label, enabled, sort_order, created_at_utc, updated_at_utc)
                   VALUES ('command', 'quick.local.ai', '旧本机模型入口', 1, 0, ?, ?)""",
                (timestamp, timestamp),
            )
        retired_favorite_id = int(cursor.lastrowid)

        commands = {row.command_id: row for row in self.service.refresh()}
        retired = commands[f"favorite:{retired_favorite_id}"]
        self.assertEqual(retired.action, "stale_favorite")
        self.assertFalse(retired.enabled)
        self.assertIn("已失效", retired.unavailable_reason)
        self.assertIn("quick.local.ai", retired.target_id)
        self.assertIsNotNone(self.store.favorite_for_target("command", "quick.local.ai"))
        self.assertEqual(commands["quick.device.profile"].favorite_id, int(current_favorite["favorite_id"]))
        self.assertNotIn("quick.local.ai", commands)

    def test_over_capacity_favorites_are_bounded_and_reported(self) -> None:
        timestamp = "2026-10-23T00:00:00+00:00"
        with self.store.connection:
            self.store.connection.executemany(
                """INSERT INTO favorites
                   (target_type, target_id, label, enabled, sort_order, created_at_utc, updated_at_utc)
                   VALUES ('command', ?, ?, 1, ?, ?, ?)""",
                [(f"retired-command-{index}", f"已失效入口 {index}", index, timestamp, timestamp)
                 for index in range(MAX_COMMANDS + 8)],
            )

        service = QuickCommandService(self.tasks)
        self.assertEqual(len(service.commands()), MAX_COMMANDS)
        self.assertIn("收藏共 520 项", service.catalog_notice)
        self.assertIn("另有 8 项未进入快照", service.catalog_notice)
        from super_brain.quick_commands_gui import QuickCommandCenter

        class _Var:
            def __init__(self, value="") -> None:
                self.value = value

            def get(self):
                return self.value

            def set(self, value):
                self.value = value

        class _NoticeLabel:
            manager = ""

            def winfo_manager(self):
                return self.manager

            def pack(self, **_kwargs):
                self.manager = "pack"

            def pack_forget(self):
                self.manager = ""

        class _Tree:
            def __init__(self):
                self.rows = []
                self.selected = ()

            def get_children(self):
                return tuple(iid for iid, _values in self.rows)

            def delete(self, *_iids):
                self.rows.clear()
                self.selected = ()

            def insert(self, _parent, _index, *, iid, values):
                self.rows.append((iid, values))

            def selection(self):
                return self.selected

            def selection_set(self, iid):
                self.selected = (iid,)

            def selection_remove(self, *_iids):
                self.selected = ()

            def focus(self, _iid):
                pass

        view = object.__new__(QuickCommandCenter)
        view._closed = False
        view.service = service
        view.catalog_notice_var = _Var()
        view.catalog_notice_label = _NoticeLabel()
        view.search_row = object()
        view.query = _Var("")
        view.tree = _Tree()
        view.detail_var = _Var()
        view.count_var = _Var()
        view.render_results()
        self.assertEqual(view.catalog_notice_var.get(), service.catalog_notice)
        self.assertIn("收藏共 520 项", view.catalog_notice_var.get())
        self.assertEqual(view.catalog_notice_label.winfo_manager(), "pack")


class QuickCommandMigrationTests(unittest.TestCase):
    def test_real_v9_database_migrates_and_preserves_favorites_and_history(self) -> None:
        self.assertTrue(V9_FIXTURE.is_file())
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "copied-v9.sqlite3"
            shutil.copy2(V9_FIXTURE, database)
            with closing(sqlite3.connect(database)) as original:
                self.assertEqual(original.execute("PRAGMA user_version").fetchone()[0], 9)
                sample_count = original.execute("SELECT COUNT(*) FROM samples").fetchone()[0]
                event_count = original.execute("SELECT COUNT(*) FROM anomaly_events").fetchone()[0]
                old_favorites = [tuple(row) for row in original.execute(
                    "SELECT favorite_id,target_type,target_id,label,enabled,sort_order "
                    "FROM favorites ORDER BY sort_order,favorite_id"
                )]

            store = LocalStore(database)
            try:
                self.assertEqual(store.schema_version, 12)
                self.assertEqual(SCHEMA_VERSION, 12)
                self.assertEqual(store.sample_count(), sample_count)
                self.assertEqual(len(store.recent_events(100)), event_count)
                migrated_favorites = [tuple(row) for row in store.connection.execute(
                    "SELECT favorite_id,target_type,target_id,label,enabled,sort_order "
                    "FROM favorites ORDER BY sort_order,favorite_id"
                )]
                self.assertEqual(migrated_favorites, old_favorites)
                table_sql = str(store.connection.execute(
                    "SELECT sql FROM sqlite_master WHERE type='table' AND name='favorites'",
                ).fetchone()[0])
                self.assertIn("'skill'", table_sql)
                self.assertIn("'command'", table_sql)
                self.assertIsNotNone(store.connection.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='trigger' "
                    "AND name='delete_workspace_favorite'",
                ).fetchone())
                self.assertEqual(store.connection.execute("PRAGMA foreign_key_check").fetchall(), [])

                tasks = TaskService(store, sample_interval_seconds=10)
                favorites = WorkspaceService(tasks)
                favorites.add_favorite("skill", "file.search")
                favorites.add_favorite("command", "quick.device.profile")
                with self.assertRaisesRegex(ValueError, "未审核"):
                    favorites.add_favorite("command", "arbitrary.external.provider")
            finally:
                store.close()

            reopened = LocalStore(database)
            try:
                self.assertEqual(reopened.schema_version, 12)
                self.assertEqual(reopened.sample_count(), sample_count)
                self.assertEqual(len(reopened.favorites()), len(old_favorites) + 2)
            finally:
                reopened.close()

    def test_v10_migration_failure_rolls_back_original_v9_schema_and_rows(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "v9-rollback.sqlite3"
            shutil.copy2(V9_FIXTURE, database)
            with closing(sqlite3.connect(database)) as before:
                old_version = before.execute("PRAGMA user_version").fetchone()[0]
                old_rows = [tuple(row) for row in before.execute(
                    "SELECT favorite_id,target_type,target_id,label,enabled,sort_order "
                    "FROM favorites ORDER BY favorite_id"
                )]
                old_sql = str(before.execute(
                    "SELECT sql FROM sqlite_master WHERE type='table' AND name='favorites'",
                ).fetchone()[0])

            with self.assertRaisesRegex(sqlite3.OperationalError, "injected v10 migration failure"):
                FailingV10Store(database)
            with closing(sqlite3.connect(database)) as after:
                self.assertEqual(after.execute("PRAGMA user_version").fetchone()[0], old_version)
                self.assertEqual([tuple(row) for row in after.execute(
                    "SELECT favorite_id,target_type,target_id,label,enabled,sort_order "
                    "FROM favorites ORDER BY favorite_id"
                )], old_rows)
                self.assertEqual(after.execute(
                    "SELECT sql FROM sqlite_master WHERE type='table' AND name='favorites'",
                ).fetchone()[0], old_sql)
                self.assertIsNone(after.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='favorites_before_v10'",
                ).fetchone())
                self.assertIsNotNone(after.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='trigger' AND name='delete_workspace_favorite'",
                ).fetchone())


if __name__ == "__main__":
    unittest.main()
