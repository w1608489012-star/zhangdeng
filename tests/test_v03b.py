from __future__ import annotations

import ctypes
import json
import os
import sqlite3
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from super_brain.file_operations import (
    FileSafetyError,
    FileSearchOptions,
    RenameRule,
    build_rename_preview,
    directory_identity,
    file_identity,
    search_directory,
    validate_file_in_directory,
    suggest_extension_organization,
    validate_authorized_directory,
    validate_windows_component,
)
from super_brain.authorization_lock import AuthorizationLockTimeout
from super_brain.permissions import PermissionDenied
from super_brain.single_instance import SingleInstanceGuard
from super_brain.storage import LocalStore
from super_brain.tasking import TaskService


def _windows_short_path(path: Path) -> str:
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    get_short_path = kernel32.GetShortPathNameW
    get_short_path.argtypes = (wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD)
    get_short_path.restype = wintypes.DWORD
    buffer = ctypes.create_unicode_buffer(32768)
    length = int(get_short_path(str(path), buffer, len(buffer)))
    if not length or length >= len(buffer):
        return str(path)
    return buffer.value


def _enable_case_sensitive_directory(path: Path) -> None:
    if os.name != "nt":
        raise unittest.SkipTest("per-directory case sensitivity is Windows-only")
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    create_file = kernel32.CreateFileW
    create_file.argtypes = (
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
    )
    create_file.restype = wintypes.HANDLE
    set_information = kernel32.SetFileInformationByHandle
    set_information.argtypes = (
        wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD,
    )
    set_information.restype = wintypes.BOOL
    get_information = kernel32.GetFileInformationByHandleEx
    get_information.argtypes = (
        wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD,
    )
    get_information.restype = wintypes.BOOL
    close_handle = kernel32.CloseHandle
    close_handle.argtypes = (wintypes.HANDLE,)
    close_handle.restype = wintypes.BOOL

    class FILE_CASE_SENSITIVE_INFO(ctypes.Structure):
        _fields_ = [("Flags", wintypes.DWORD)]

    invalid = ctypes.c_void_p(-1).value
    handle = create_file(
        str(path), 0x80 | 0x100, 0x1 | 0x2 | 0x4, None, 3,
        0x00200000 | 0x02000000, None,
    )
    if handle == invalid:
        raise unittest.SkipTest(f"无法打开隔离测试目录读取大小写属性：WinError {ctypes.get_last_error()}")
    try:
        info = FILE_CASE_SENSITIVE_INFO(Flags=0x1)
        # FileCaseSensitiveInfo is FILE_INFO_BY_HANDLE_CLASS value 23.
        if not set_information(handle, 23, ctypes.byref(info), ctypes.sizeof(info)):
            raise unittest.SkipTest(
                f"隔离卷不支持设置目录大小写属性：WinError {ctypes.get_last_error()}"
            )
        verified = FILE_CASE_SENSITIVE_INFO()
        if not get_information(handle, 23, ctypes.byref(verified), ctypes.sizeof(verified)):
            raise AssertionError(
                f"已设置但无法读取隔离目录大小写属性：WinError {ctypes.get_last_error()}"
            )
        if not verified.Flags & 0x1:
            raise AssertionError("隔离测试目录未进入大小写敏感模式")
    finally:
        close_handle(handle)


class FileSkillsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "authorized"
        self.root.mkdir()
        self.subdir = self.root / "nested"
        self.subdir.mkdir()
        self.database = Path(self.temporary.name) / "super-brain.sqlite3"
        self.store = LocalStore(self.database)
        self.addCleanup(self.store.close)
        self.service = TaskService(self.store, sample_interval_seconds=10)
        self.directory_id = self.service.register_file_directory(
            str(self.root), allow_search=True, allow_rename=True,
        )

    def _plan(self, paths: list[Path], rule: RenameRule):
        return self.service.prepare_file_rename(
            self.directory_id, [str(path) for path in paths], rule,
        )

    def _approve(self, preview):
        self.assertIsNotNone(preview.task_id)
        return self.service.approve_file_rename(str(preview.task_id), user_confirmed=True)

    def _simulate_exit_after_item_commit(self, task_id: str, item_index: int) -> None:
        # A crash after the per-item authorization commit leaves this durable
        # marker. Build that persisted state directly rather than exposing a
        # second, write-capable claim API in production code.
        with closing(sqlite3.connect(self.database)) as connection:
            with connection:
                cursor = connection.execute(
                    "UPDATE file_operation_items SET state = 'running' "
                    "WHERE task_id = ? AND item_index = ? AND state = 'pending'",
                    (task_id, item_index),
                )
                self.assertEqual(cursor.rowcount, 1)

    def test_search_filters_metadata_sorts_and_paginates_without_reading_contents(self) -> None:
        alpha = self.root / "alpha.txt"
        beta = self.subdir / "beta.log"
        gamma = self.subdir / "gamma.txt"
        alpha.write_bytes(b"private body must not be read")
        beta.write_bytes(b"1234567")
        gamma.write_bytes(b"1234567890")
        now = datetime.now(timezone.utc)
        os.utime(alpha, (now.timestamp() - 3600, now.timestamp() - 3600))
        os.utime(gamma, (now.timestamp(), now.timestamp()))

        report = search_directory(
            self.directory_id, self.root,
            FileSearchOptions(
                keyword="a", extensions=("txt",), minimum_size=5, maximum_size=20,
                modified_after_utc=now - timedelta(minutes=5),
                sort_by="size", descending=True, page=1, page_size=1,
            ),
        )
        self.assertEqual(report.total_matches, 1)
        self.assertEqual([hit.name for hit in report.hits], ["gamma.txt"])
        self.assertFalse(report.cancelled)

        all_matches = search_directory(
            self.directory_id, self.root, FileSearchOptions(keyword="a", page=1, page_size=1),
        )
        self.assertEqual(all_matches.total_matches, 3)
        next_page = search_directory(
            self.directory_id, self.root, FileSearchOptions(keyword="a", page=2, page_size=1),
        )
        self.assertEqual(len(next_page.hits), 1)
        self.assertNotEqual(all_matches.hits[0].path, next_page.hits[0].path)

    def test_search_cancellation_depth_entry_and_result_limits(self) -> None:
        for index in range(8):
            (self.root / f"item-{index}.txt").write_text("x", encoding="utf-8")
        deeper = self.subdir / "deeper"
        deeper.mkdir()
        (deeper / "leaf.txt").write_text("x", encoding="utf-8")
        cancel = threading.Event()
        cancel.set()
        cancelled = search_directory(
            self.directory_id, self.root, FileSearchOptions(), cancel_event=cancel,
        )
        self.assertTrue(cancelled.cancelled)
        self.assertEqual(cancelled.scanned_entries, 0)

        bounded = search_directory(
            self.directory_id, self.root, FileSearchOptions(),
            max_depth=0, max_entries=3, max_results=2,
        )
        self.assertLessEqual(bounded.scanned_entries, 4)
        self.assertLessEqual(len(bounded.hits), 2)
        self.assertTrue(bounded.truncated)

    def test_search_skips_symbolic_links_and_rejects_directory_escape(self) -> None:
        outside = Path(self.temporary.name) / "outside.txt"
        outside.write_text("not inspected", encoding="utf-8")
        link = self.root / "external-link.txt"
        try:
            link.symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("this platform cannot create test symlinks")
        report = search_directory(
            self.directory_id, self.root, FileSearchOptions(keyword="external"),
        )
        self.assertEqual(report.total_matches, 0)
        self.assertEqual(report.skipped_links, 1)
        with self.assertRaises(FileSafetyError):
            self.service.prepare_file_rename(
                self.directory_id, [str(outside)], RenameRule("prefix", "x-"),
            )
        with self.assertRaises(FileSafetyError):
            self.service.prepare_file_rename(
                self.directory_id, [str(link)], RenameRule("prefix", "x-"),
            )

    def test_directory_registration_refuses_files_roots_unc_and_reparse_points(self) -> None:
        with self.assertRaises(FileSafetyError):
            validate_authorized_directory(str(Path(self.temporary.name) / "missing"))
        with self.assertRaises(FileSafetyError):
            validate_authorized_directory(r"\\server\share\folder")
        with self.assertRaises(FileSafetyError):
            validate_authorized_directory(str(self.root / "nested" / ".." / ".."), for_write=True)
        link = Path(self.temporary.name) / "directory-link"
        try:
            link.symlink_to(self.root, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("this platform cannot create test symlinks")
        with self.assertRaises(FileSafetyError):
            self.service.register_file_directory(str(link), allow_search=True, allow_rename=False)

    def test_windows_invalid_reserved_and_trailing_names_are_rejected(self) -> None:
        for name in ("", "CON.txt", "NUL", "bad:name.txt", "trail. ", "bad?.txt", "COM1.log"):
            with self.subTest(name=name), self.assertRaises(FileSafetyError):
                validate_windows_component(name)
        validate_windows_component("notes-2026.txt")

    def test_rename_preview_detects_existing_casefolded_and_batch_conflicts(self) -> None:
        first = self.root / "alpha.txt"
        second = self.root / "aab.txt"
        (self.root / "target-alpha.txt").write_text("occupied", encoding="utf-8")
        first.write_text("a", encoding="utf-8")
        second.write_text("b", encoding="utf-8")
        batch_first = self.root / "ab.txt"
        batch_first.write_text("batch one", encoding="utf-8")

        exact_target = build_rename_preview(
            self.directory_id, self.root, [first], RenameRule("prefix", "target-"),
        )
        self.assertEqual(len(exact_target.items), 0)
        self.assertTrue(exact_target.conflicts)

        batch = build_rename_preview(
            self.directory_id, self.root, [batch_first, second],
            RenameRule("replace", value="a", replacement=""),
        )
        self.assertEqual(len(batch.items), 1)
        self.assertTrue(batch.conflicts)

        case_source = self.root / "Abc2.txt"
        case_source_after = self.root / "ABC22.txt"
        case_source.write_text("case one", encoding="utf-8")
        case_source_after.write_text("case two", encoding="utf-8")
        case_batch = build_rename_preview(
            self.directory_id, self.root, [case_source, case_source_after],
            RenameRule("replace", value="2", replacement=""),
        )
        if os.name == "nt":
            self.assertEqual(len(case_batch.items), 1)
            self.assertTrue(case_batch.conflicts)
        else:
            self.assertEqual(len(case_batch.items), 2)
            self.assertFalse(case_batch.conflicts)

        (self.root / "target-alpha.txt").unlink()
        case_variant = self.root / "TARGET-ALPHA.TXT"
        case_variant.write_text("case variant", encoding="utf-8")
        case_preview = build_rename_preview(
            self.directory_id, self.root, [first], RenameRule("prefix", "target-"),
        )
        if os.name == "nt":
            self.assertEqual(len(case_preview.items), 0)
            self.assertTrue(case_preview.conflicts)
        else:
            self.assertEqual(len(case_preview.items), 1)
            self.assertFalse(case_preview.conflicts)

    def test_hard_linked_source_is_rejected_for_rename(self) -> None:
        source = self.root / "hard-linked-source.txt"
        second_name = self.root / "hard-linked-alias.txt"
        source.write_text("keep both names", encoding="utf-8")
        try:
            os.link(source, second_name)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"此隔离卷无法创建硬链接：{exc}")
        with self.assertRaises(FileSafetyError):
            file_identity(source)
        with self.assertRaises(FileSafetyError):
            self.service.prepare_file_rename(
                self.directory_id, [str(source)], RenameRule("prefix", "renamed-"),
            )
        self.assertTrue(source.exists())
        self.assertTrue(second_name.exists())

    def test_case_sensitive_directory_keeps_case_distinct_rename_targets(self) -> None:
        if os.name != "nt":
            self.skipTest("Windows NTFS per-directory case sensitivity")
        case_root = Path(self.temporary.name) / "CaseSensitive"
        case_root.mkdir()
        _enable_case_sensitive_directory(case_root)
        lower = case_root / "alpha.txt"
        upper = case_root / "ALPHA.txt"
        lower.write_text("lower", encoding="utf-8")
        upper.write_text("upper", encoding="utf-8")
        (case_root / "TARGET-ALPHA.TXT").write_text("distinct target", encoding="utf-8")
        case_directory_id = self.service.register_file_directory(
            str(case_root), allow_search=True, allow_rename=True,
        )
        case_variant_preview = build_rename_preview(
            case_directory_id, case_root, [lower], RenameRule("prefix", "target-"),
        )
        self.assertEqual(len(case_variant_preview.items), 1)
        self.assertFalse(case_variant_preview.conflicts)
        (case_root / "TARGET-ALPHA.TXT").unlink()
        preview = self.service.prepare_file_rename(
            case_directory_id, [str(lower), str(upper)], RenameRule("prefix", "new-"),
        )
        self.assertEqual(len(preview.items), 2, msg=repr(preview.conflicts))
        self.assertFalse(preview.conflicts)
        request = self._approve(preview)
        result = self.service.execute_file_rename_request(request)
        self.assertEqual(result["succeeded"], 2)
        self.assertTrue((case_root / "new-alpha.txt").exists())
        self.assertTrue((case_root / "new-ALPHA.txt").exists())

    def test_case_sensitive_sibling_is_outside_authorized_root(self) -> None:
        if os.name != "nt":
            self.skipTest("Windows NTFS per-directory case sensitivity")
        parent = Path(self.temporary.name) / "ScopedParent"
        parent.mkdir()
        _enable_case_sensitive_directory(parent)
        authorized = parent / "Authorized"
        sibling = parent / "AUTHORIZED"
        authorized.mkdir()
        sibling.mkdir()
        outside = sibling / "outside.txt"
        outside.write_text("not authorized", encoding="utf-8")
        with self.assertRaises(FileSafetyError):
            validate_file_in_directory(authorized, outside)
        directory_id = self.service.register_file_directory(
            str(authorized), allow_search=True, allow_rename=True,
        )
        with self.assertRaises(FileSafetyError):
            self.service.prepare_file_rename(
                directory_id, [str(outside)], RenameRule("prefix", "blocked-"),
            )

    def test_rename_batch_has_a_hard_item_limit(self) -> None:
        paths = [self.root / f"missing-{index}.txt" for index in range(501)]
        with self.assertRaisesRegex(FileSafetyError, "最多处理 500"):
            build_rename_preview(
                self.directory_id, self.root, paths, RenameRule("prefix", "new-"),
            )

    def test_rename_rules_preserve_extensions_and_preview_matches_result(self) -> None:
        source = self.root / "meeting notes.txt"
        source.write_text("local test content", encoding="utf-8")
        preview = self._plan([source], RenameRule("prefix", "2026-"))
        self.assertEqual(Path(preview.items[0].destination_path).name, "2026-meeting notes.txt")
        request = self._approve(preview)
        result = self.service.execute_file_rename_request(request)
        destination = Path(preview.items[0].destination_path)
        self.assertTrue(destination.exists())
        self.assertFalse(source.exists())
        self.assertEqual(result["succeeded"], 1)
        self.assertEqual(self.store.get_task(preview.task_id)["status"], "completed")
        item = self.store.file_operation_items(str(preview.task_id))[0]
        self.assertEqual(item["state"], "succeeded")
        self.assertEqual(json.loads(item["result_json"])["destination_path"], str(destination))

        self.assertEqual(
            build_rename_preview(self.directory_id, self.root, [destination], RenameRule("suffix", "-final")).items[0].destination_path,
            str(self.root / "2026-meeting notes-final.txt"),
        )
        self.assertEqual(
            build_rename_preview(self.directory_id, self.root, [destination], RenameRule("replace", "meeting", "agenda")).items[0].destination_path,
            str(self.root / "2026-agenda notes.txt"),
        )
        sequence = build_rename_preview(
            self.directory_id, self.root, [destination], RenameRule("sequence", "doc-", start_number=7, width=2),
        )
        self.assertEqual(Path(sequence.items[0].destination_path).name, "doc-07.txt")

    def test_rename_conflict_created_after_preview_is_never_overwritten(self) -> None:
        source = self.root / "source.txt"
        source.write_text("source", encoding="utf-8")
        preview = self._plan([source], RenameRule("prefix", "new-"))
        request = self._approve(preview)
        destination = Path(preview.items[0].destination_path)
        destination.write_text("keep destination", encoding="utf-8")
        result = self.service.execute_file_rename_request(request)
        self.assertEqual(destination.read_text(encoding="utf-8"), "keep destination")
        self.assertTrue(source.exists())
        self.assertEqual(result["unknown"], 1)
        self.assertEqual(self.store.file_operation_items(str(preview.task_id))[0]["state"], "unknown")

    def test_changed_file_after_preview_is_not_renamed_and_requires_manual_check(self) -> None:
        source = self.root / "changing.txt"
        source.write_text("original", encoding="utf-8")
        preview = self._plan([source], RenameRule("suffix", "-new"))
        request = self._approve(preview)
        source.write_text("changed after approval", encoding="utf-8")
        result = self.service.execute_file_rename_request(request)
        self.assertEqual(result["unknown"], 1)
        self.assertTrue(source.exists())
        self.assertFalse(Path(preview.items[0].destination_path).exists())
        self.assertEqual(self.store.file_operation_plan(str(preview.task_id))["state"], "needs_manual_intervention")

    def test_permission_revocation_and_skill_disable_stop_approved_plan(self) -> None:
        for mode in ("grant", "skill"):
            with self.subTest(mode=mode):
                source = self.root / f"{mode}.txt"
                source.write_text("protected", encoding="utf-8")
                preview = self._plan([source], RenameRule("prefix", "moved-"))
                request = self._approve(preview)
                if mode == "grant":
                    self.service.set_file_directory_grant(
                        self.directory_id, "file.rename", "filesystem.rename", False,
                    )
                else:
                    self.service.set_skill_enabled("file.rename", False)
                with self.assertRaises(PermissionDenied):
                    self.service.execute_file_rename_request(request)
                self.assertTrue(source.exists())
                self.assertFalse(Path(preview.items[0].destination_path).exists())
                self.assertEqual(self.store.get_task(str(preview.task_id))["status"], "failed")
                if mode == "grant":
                    self.service.set_file_directory_grant(
                        self.directory_id, "file.rename", "filesystem.rename", True,
                    )
                else:
                    self.service.set_skill_enabled("file.rename", True)

    def test_duplicate_confirmed_request_is_rejected_and_written_once(self) -> None:
        source = self.root / "single.txt"
        source.write_text("one", encoding="utf-8")
        preview = self._plan([source], RenameRule("prefix", "renamed-"))
        request = self._approve(preview)
        first = self.service.execute_file_rename_request(request)
        self.assertEqual(first["succeeded"], 1)
        with self.assertRaises(PermissionDenied):
            self.service.execute_file_rename_request(request)
        self.assertTrue(Path(preview.items[0].destination_path).exists())
        self.assertFalse(source.exists())
        self.assertEqual(self.store.get_task(str(preview.task_id))["execution_attempted_at_utc"] is None, False)
        duplicate = [row for row in self.store.permission_audit(30) if row["action"] == "duplicate_submission"]
        self.assertEqual(len(duplicate), 1)

    def test_concurrent_repeated_request_claims_only_once(self) -> None:
        source = self.root / "race.txt"
        source.write_text("one", encoding="utf-8")
        preview = self._plan([source], RenameRule("prefix", "r-"))
        request = self._approve(preview)
        competitor = TaskService(self.store, sample_interval_seconds=10)
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(self.service.execute_file_rename_request, request)
            duplicate = pool.submit(competitor.execute_file_rename_request, request)
            outcomes = []
            for future in (first, duplicate):
                try:
                    outcomes.append(future.result(timeout=5))
                except PermissionDenied:
                    outcomes.append("denied")
        self.assertEqual(sum(outcome != "denied" for outcome in outcomes), 1)
        self.assertTrue(Path(preview.items[0].destination_path).exists())
        self.assertEqual(self.store.get_task(str(preview.task_id))["status"], "completed")

    def test_partial_failure_records_each_item_and_stops_after_permission_revoke(self) -> None:
        first = self.root / "first.txt"
        second = self.root / "second.txt"
        first.write_text("one", encoding="utf-8")
        second.write_text("two", encoding="utf-8")
        preview = self._plan([first, second], RenameRule("prefix", "done-"))
        request = self._approve(preview)
        second_store = LocalStore(self.database)
        second_service = TaskService(second_store, sample_interval_seconds=10)
        self.addCleanup(second_store.close)
        original_gate = self.service.permissions.execute_file_item

        def revoke_before_second(permit, item_index, operation):
            if item_index == 1:
                second_service.set_file_directory_grant(
                    self.directory_id, "file.rename", "filesystem.rename", False,
                )
            return original_gate(permit, item_index, operation)

        with patch.object(self.service.permissions, "execute_file_item", revoke_before_second):
            result = self.service.execute_file_rename_request(request)
        self.assertEqual(result["succeeded"], 1)
        self.assertEqual(result["not_attempted"], 1)
        self.assertEqual(self.store.file_operation_plan(str(preview.task_id))["state"], "partial_failure")
        items = self.store.file_operation_items(str(preview.task_id))
        self.assertEqual([item["state"] for item in items], ["succeeded", "not_attempted"])
        self.assertTrue((self.root / "done-first.txt").exists())
        self.assertTrue(second.exists())

    def test_recovery_requires_inspection_and_fresh_confirmation(self) -> None:
        source = self.root / "recovery.txt"
        source.write_text("recover safely", encoding="utf-8")
        preview = self._plan([source], RenameRule("prefix", "fixed-"))
        request = self._approve(preview)
        permit = self.service.permissions.claim_file_rename(request.authorization)
        self._simulate_exit_after_item_commit(str(preview.task_id), 0)
        # Simulate an exit before the per-item result is committed: file is still at source.
        guard = SingleInstanceGuard(
            "Local\\SuperBrain.Test.FileRecovery", Path(self.temporary.name) / "instance.lock",
        )
        self.assertTrue(guard.acquire())
        try:
            self.assertEqual(self.store.recover_abandoned_tasks(guard), 1)
            outcome = self.service.inspect_file_recovery(str(preview.task_id))
            self.assertEqual(outcome[0]["state"], "safe_to_retry")
            new_preview = self.service.prepare_file_recovery(str(preview.task_id))
            self.assertNotEqual(new_preview.task_id, preview.task_id)
            new_request = self._approve(new_preview)
            result = self.service.execute_file_rename_request(new_request)
            self.assertEqual(result["succeeded"], 1)
            self.assertFalse(source.exists())
            self.assertTrue(Path(new_preview.items[0].destination_path).exists())
        finally:
            guard.release()

    def test_recovery_marks_ambiguous_changes_for_manual_handling(self) -> None:
        source = self.root / "ambiguous.txt"
        source.write_text("original", encoding="utf-8")
        preview = self._plan([source], RenameRule("prefix", "dest-"))
        request = self._approve(preview)
        permit = self.service.permissions.claim_file_rename(request.authorization)
        self._simulate_exit_after_item_commit(str(preview.task_id), 0)
        source.write_text("modified after crash", encoding="utf-8")
        guard = SingleInstanceGuard(
            "Local\\SuperBrain.Test.FileRecoveryManual", Path(self.temporary.name) / "instance2.lock",
        )
        self.assertTrue(guard.acquire())
        try:
            self.store.recover_abandoned_tasks(guard)
            outcome = self.service.inspect_file_recovery(str(preview.task_id))
            self.assertEqual(outcome[0]["state"], "needs_manual")
            with self.assertRaisesRegex(FileSafetyError, "没有可安全"):
                self.service.prepare_file_recovery(str(preview.task_id))
        finally:
            guard.release()

    def test_recovery_can_recheck_after_permission_is_restored(self) -> None:
        source = self.root / "reauthorized-recovery.txt"
        source.write_text("keep", encoding="utf-8")
        preview = self._plan([source], RenameRule("prefix", "new-"))
        request = self._approve(preview)
        permit = self.service.permissions.claim_file_rename(request.authorization)
        self._simulate_exit_after_item_commit(str(preview.task_id), 0)
        self.service.set_file_directory_grant(
            self.directory_id, "file.rename", "filesystem.rename", False,
        )
        guard = SingleInstanceGuard(
            "Local\\SuperBrain.Test.FileRecoveryReauthorized",
            Path(self.temporary.name) / "instance-reauthorized.lock",
        )
        self.assertTrue(guard.acquire())
        try:
            self.store.recover_abandoned_tasks(guard)
            first = self.service.inspect_file_recovery(str(preview.task_id))
            self.assertEqual(first[0]["state"], "needs_manual")
            self.service.set_file_directory_grant(
                self.directory_id, "file.rename", "filesystem.rename", True,
            )
            second = self.service.inspect_file_recovery(str(preview.task_id))
            self.assertEqual(second[0]["state"], "safe_to_retry")
            new_plan = self.service.prepare_file_recovery(str(preview.task_id))
            self.assertTrue(new_plan.task_id)
        finally:
            guard.release()

    def test_recovery_confirms_a_completed_filesystem_rename_without_repeating_it(self) -> None:
        source = self.root / "already-moved.txt"
        source.write_text("only one rename", encoding="utf-8")
        preview = self._plan([source], RenameRule("prefix", "done-"))
        request = self._approve(preview)
        permit = self.service.permissions.claim_file_rename(request.authorization)
        self._simulate_exit_after_item_commit(str(preview.task_id), 0)
        destination = Path(preview.items[0].destination_path)
        source.rename(destination)
        guard = SingleInstanceGuard(
            "Local\\SuperBrain.Test.FileRecoveryCompleted", Path(self.temporary.name) / "instance3.lock",
        )
        self.assertTrue(guard.acquire())
        try:
            self.store.recover_abandoned_tasks(guard)
            outcomes = self.service.inspect_file_recovery(str(preview.task_id))
            self.assertEqual(outcomes[0]["state"], "completed")
            self.assertEqual(self.store.file_operation_items(str(preview.task_id))[0]["state"], "succeeded")
            with self.assertRaisesRegex(FileSafetyError, "没有可安全"):
                self.service.prepare_file_recovery(str(preview.task_id))
            self.assertTrue(destination.exists())
            self.assertFalse(source.exists())
        finally:
            guard.release()

    def test_organization_suggestions_are_preview_only_and_do_not_create_directories(self) -> None:
        source = self.root / "report.csv"
        source.write_text("a,b", encoding="utf-8")
        suggestions = suggest_extension_organization(self.root, [source])
        self.assertEqual(suggestions[0].suggested_directory, "csv")
        self.assertEqual(suggestions[0].status, "preview_only")
        self.assertFalse((self.root / "csv").exists())

    def test_search_skill_rechecks_directory_grant_after_queueing(self) -> None:
        request = self.service.prepare_file_search(self.directory_id, FileSearchOptions())
        self.service.set_file_directory_grant(
            self.directory_id, "file.search", "filesystem.search", False,
        )
        with self.assertRaises(PermissionDenied):
            self.service.execute_file_search_request(request)
        task = self.store.get_task(request.authorization.task_id)
        self.assertEqual(task["status"], "failed")

    def test_search_uses_current_recursive_grant_after_queueing(self) -> None:
        (self.root / "root.txt").write_text("root", encoding="utf-8")
        (self.subdir / "nested.txt").write_text("nested", encoding="utf-8")
        request = self.service.prepare_file_search(self.directory_id, FileSearchOptions())
        self.service.register_file_directory(
            str(self.root), allow_search=True, allow_rename=True, recursive=False,
        )
        report = self.service.execute_file_search_request(request)
        self.assertEqual({hit.name for hit in report.hits}, {"root.txt"})

    def test_rename_rechecks_current_nonrecursive_scope_per_item(self) -> None:
        source = self.subdir / "nested-scope.txt"
        source.write_text("keep", encoding="utf-8")
        preview = self._plan([source], RenameRule("prefix", "new-"))
        request = self._approve(preview)
        self.service.register_file_directory(
            str(self.root), allow_search=True, allow_rename=True, recursive=False,
        )
        result = self.service.execute_file_rename_request(request)
        self.assertEqual(result["not_attempted"], 1)
        self.assertEqual(result["succeeded"], 0)
        self.assertTrue(source.exists())
        self.assertFalse(Path(preview.items[0].destination_path).exists())
        self.assertEqual(
            self.store.file_operation_items(str(preview.task_id))[0]["state"], "not_attempted",
        )

    def test_permission_revoke_waits_until_current_file_operation_finishes(self) -> None:
        source = self.root / "lock-boundary.txt"
        source.write_text("keep", encoding="utf-8")
        preview = self._plan([source], RenameRule("prefix", "new-"))
        request = self._approve(preview)
        second_store = LocalStore(self.database)
        second_service = TaskService(second_store, sample_interval_seconds=10)
        self.addCleanup(second_store.close)
        entered = threading.Event()
        release = threading.Event()
        from super_brain.file_operations import rename_without_replacement as real_rename

        def delayed_rename(*args, **kwargs):
            entered.set()
            if not release.wait(5):
                raise TimeoutError("test did not release the simulated filesystem operation")
            return real_rename(*args, **kwargs)

        with ThreadPoolExecutor(max_workers=1) as pool, patch(
            "super_brain.file_operations.rename_without_replacement", delayed_rename,
        ):
            operation = pool.submit(self.service.execute_file_rename_request, request)
            self.assertTrue(entered.wait(5))
            timer = threading.Timer(0.1, release.set)
            timer.start()
            started = time.monotonic()
            # A different TaskService/LocalStore instance must wait for the
            # currently authorized native operation to finish.
            second_service.set_file_directory_grant(
                self.directory_id, "file.rename", "filesystem.rename", False,
            )
            elapsed = time.monotonic() - started
            timer.join(timeout=1)
            result = operation.result(timeout=5)
        self.assertGreaterEqual(elapsed, 0.05)
        self.assertEqual(result["succeeded"], 1)
        self.assertFalse(source.exists())
        self.assertTrue(Path(preview.items[0].destination_path).exists())

    def test_cross_service_revocation_committed_before_item_gate_blocks_write(self) -> None:
        source = self.root / "revoke-before-commit.txt"
        source.write_text("keep", encoding="utf-8")
        preview = self._plan([source], RenameRule("prefix", "new-"))
        request = self._approve(preview)
        second_store = LocalStore(self.database)
        second_service = TaskService(second_store, sample_interval_seconds=10)
        self.addCleanup(second_store.close)
        gate_entered = threading.Event()
        allow_gate = threading.Event()
        execute_item = self.service.permissions.execute_file_item

        def delayed_gate(permit, index, operation):
            gate_entered.set()
            if not allow_gate.wait(5):
                raise TimeoutError("test did not release the authorization gate")
            return execute_item(permit, index, operation)

        with ThreadPoolExecutor(max_workers=1) as pool, patch.object(
            self.service.permissions, "execute_file_item", delayed_gate,
        ):
            future = pool.submit(self.service.execute_file_rename_request, request)
            self.assertTrue(gate_entered.wait(5))
            second_service.set_file_directory_grant(
                self.directory_id, "file.rename", "filesystem.rename", False,
            )
            allow_gate.set()
            result = future.result(timeout=5)

        self.assertEqual(result["succeeded"], 0)
        self.assertEqual(result["not_attempted"], 1)
        self.assertTrue(source.exists())
        self.assertFalse(Path(preview.items[0].destination_path).exists())
        item = self.store.file_operation_items(str(preview.task_id))[0]
        self.assertEqual(item["state"], "not_attempted")

    def test_cross_service_skill_disable_before_item_gate_blocks_write(self) -> None:
        source = self.root / "skill-disabled-before-commit.txt"
        source.write_text("keep", encoding="utf-8")
        preview = self._plan([source], RenameRule("prefix", "new-"))
        request = self._approve(preview)
        second_store = LocalStore(self.database)
        second_service = TaskService(second_store, sample_interval_seconds=10)
        self.addCleanup(second_store.close)
        gate_entered = threading.Event()
        allow_gate = threading.Event()
        execute_item = self.service.permissions.execute_file_item

        def delayed_gate(permit, index, operation):
            gate_entered.set()
            if not allow_gate.wait(5):
                raise TimeoutError("test did not release the authorization gate")
            return execute_item(permit, index, operation)

        with ThreadPoolExecutor(max_workers=1) as pool, patch.object(
            self.service.permissions, "execute_file_item", delayed_gate,
        ):
            future = pool.submit(self.service.execute_file_rename_request, request)
            self.assertTrue(gate_entered.wait(5))
            second_service.set_skill_enabled("file.rename", False)
            allow_gate.set()
            result = future.result(timeout=5)

        self.assertEqual(result["succeeded"], 0)
        self.assertEqual(result["not_attempted"], 1)
        self.assertTrue(source.exists())
        self.assertFalse(Path(preview.items[0].destination_path).exists())

    def test_cross_service_revocation_timeout_does_not_claim_success(self) -> None:
        source = self.root / "revoke-timeout.txt"
        source.write_text("keep", encoding="utf-8")
        preview = self._plan([source], RenameRule("prefix", "new-"))
        request = self._approve(preview)
        second_store = LocalStore(self.database)
        second_service = TaskService(second_store, sample_interval_seconds=10)
        self.addCleanup(second_store.close)
        entered = threading.Event()
        release = threading.Event()
        from super_brain.file_operations import rename_without_replacement as real_rename

        def held_rename(*args, **kwargs):
            entered.set()
            if not release.wait(5):
                raise TimeoutError("test did not release the simulated filesystem operation")
            return real_rename(*args, **kwargs)

        with ThreadPoolExecutor(max_workers=1) as pool, patch(
            "super_brain.file_operations.rename_without_replacement", held_rename,
        ):
            operation = pool.submit(self.service.execute_file_rename_request, request)
            self.assertTrue(entered.wait(5))
            started = time.monotonic()
            with self.assertRaises(AuthorizationLockTimeout):
                second_service.set_file_directory_grant(
                    self.directory_id, "file.rename", "filesystem.rename", False,
                )
            elapsed = time.monotonic() - started
            self.assertLess(elapsed, 2.0)
            self.assertTrue(
                second_store.file_directory_grant(
                    self.directory_id, "file.rename", "filesystem.rename",
                )["enabled"]
            )
            release.set()
            result = operation.result(timeout=5)

        self.assertEqual(result["succeeded"], 1)
        second_service.set_file_directory_grant(
            self.directory_id, "file.rename", "filesystem.rename", False,
        )
        self.assertFalse(
            second_store.file_directory_grant(
                self.directory_id, "file.rename", "filesystem.rename",
            )["enabled"]
        )

    def test_file_worker_lock_timeout_records_no_write_attempt(self) -> None:
        source = self.root / "worker-lock-timeout.txt"
        source.write_text("keep", encoding="utf-8")
        preview = self._plan([source], RenameRule("prefix", "new-"))
        request = self._approve(preview)
        lock_held = threading.Event()
        release_lock = threading.Event()

        def hold_authorization_lock():
            with self.store.file_authorization_lock.acquire(timeout_seconds=1):
                lock_held.set()
                if not release_lock.wait(5):
                    raise TimeoutError("test did not release the held authorization lock")

        with ThreadPoolExecutor(max_workers=2) as pool:
            holder = pool.submit(hold_authorization_lock)
            self.assertTrue(lock_held.wait(2))
            started = time.monotonic()
            operation = pool.submit(self.service.execute_file_rename_request, request)
            try:
                result = operation.result(timeout=4.5)
            finally:
                release_lock.set()
            holder.result(timeout=2)

        elapsed = time.monotonic() - started
        self.assertGreaterEqual(elapsed, 2.8)
        self.assertLess(elapsed, 4.5)
        self.assertEqual(result["succeeded"], 0)
        self.assertEqual(result["not_attempted"], 1)
        self.assertTrue(source.exists())
        self.assertFalse(Path(preview.items[0].destination_path).exists())
        self.assertEqual(self.store.file_operation_items(str(preview.task_id))[0]["state"], "not_attempted")
        self.assertTrue(any(
            audit["task_id"] == preview.task_id
            and audit["action"] == "file_item_authorization_timeout"
            and audit["decision"] == "not_committed"
            for audit in self.store.permission_audit(limit=200)
        ))

    def test_open_containing_directory_honors_nonrecursive_grant(self) -> None:
        nested = self.subdir / "nested-open.txt"
        nested.write_text("content", encoding="utf-8")
        direct = self.root / "direct-open.txt"
        direct.write_text("content", encoding="utf-8")
        self.service.register_file_directory(
            str(self.root), allow_search=True, allow_rename=True, recursive=False,
        )
        with patch("super_brain.tasking.os.startfile", create=True) as open_shell:
            with self.assertRaisesRegex(PermissionDenied, "不包含子目录"):
                self.service.open_file_containing_directory(self.directory_id, str(nested))
            open_shell.assert_not_called()
            # A direct root file passes the scope check on every platform.
            if os.name == "nt":
                self.service.open_file_containing_directory(self.directory_id, str(direct))
                open_shell.assert_called_once()
            else:
                with self.assertRaisesRegex(OSError, "仅能在 Windows"):
                    self.service.open_file_containing_directory(self.directory_id, str(direct))
                open_shell.assert_not_called()

    def test_nonrecursive_root_search_and_preview_remain_available(self) -> None:
        direct = self.root / "direct-preview.txt"
        direct.write_text("content", encoding="utf-8")
        self.service.register_file_directory(
            str(self.root), allow_search=True, allow_rename=True, recursive=False,
        )
        organization = self.service.suggest_file_organization(
            self.directory_id, [str(direct)],
        )
        self.assertEqual(organization[0].source_path, str(direct))
        preview = self.service.prepare_file_rename(
            self.directory_id, [str(direct)], RenameRule("prefix", "new-"),
        )
        self.assertEqual(len(preview.items), 1)
        self.assertEqual(preview.items[0].preflight_state, "ready")

    def test_recovery_does_not_inspect_nested_item_after_scope_becomes_nonrecursive(self) -> None:
        source = self.subdir / "nested-recovery.txt"
        source.write_text("keep", encoding="utf-8")
        preview = self._plan([source], RenameRule("prefix", "new-"))
        request = self._approve(preview)
        self.service.permissions.claim_file_rename(request.authorization)
        self._simulate_exit_after_item_commit(str(preview.task_id), 0)
        guard = SingleInstanceGuard(
            "Local\\SuperBrain.Test.FileRecoveryNonrecursive",
            Path(self.temporary.name) / "instance-nonrecursive.lock",
        )
        self.assertTrue(guard.acquire())
        try:
            self.store.recover_abandoned_tasks(guard)
            self.service.register_file_directory(
                str(self.root), allow_search=True, allow_rename=True, recursive=False,
            )
            with patch("super_brain.file_operations.file_identity") as read_identity:
                outcomes = self.service.inspect_file_recovery(str(preview.task_id))
            self.assertEqual(outcomes[0]["state"], "needs_manual")
            self.assertIn("未读取文件状态", outcomes[0]["reason"])
            read_identity.assert_not_called()
            self.assertTrue(source.exists())
        finally:
            guard.release()

    def test_search_request_is_one_shot_and_cancelled_result_is_recorded(self) -> None:
        (self.root / "result.txt").write_text("content", encoding="utf-8")
        request = self.service.prepare_file_search(self.directory_id, FileSearchOptions())
        report = self.service.execute_file_search_request(request)
        self.service.finish_file_search(request.authorization.task_id, report)
        with self.assertRaises(PermissionDenied):
            self.service.execute_file_search_request(request)
        self.assertEqual(self.store.get_task(request.authorization.task_id)["status"], "completed")

        cancelled_request = self.service.prepare_file_search(self.directory_id, FileSearchOptions())
        cancelled = threading.Event()
        cancelled.set()
        cancelled_report = self.service.execute_file_search_request(cancelled_request, cancelled)
        self.service.finish_file_search(cancelled_request.authorization.task_id, cancelled_report)
        self.assertTrue(cancelled_report.cancelled)
        self.assertEqual(self.store.get_task(cancelled_request.authorization.task_id)["status"], "cancelled")

    def test_cancelled_rename_preview_never_writes(self) -> None:
        source = self.root / "cancel-me.txt"
        source.write_text("keep", encoding="utf-8")
        preview = self._plan([source], RenameRule("prefix", "new-"))
        self.service.cancel_file_plan(str(preview.task_id))
        with self.assertRaises(ValueError):
            self._approve(preview)
        self.assertTrue(source.exists())
        self.assertFalse(Path(preview.items[0].destination_path).exists())
        self.assertEqual(self.store.file_operation_plan(str(preview.task_id))["state"], "cancelled")

    def test_cancel_after_approval_preserves_cancelled_state_and_blocks_worker(self) -> None:
        source = self.root / "approved-cancelled.txt"
        source.write_text("keep", encoding="utf-8")
        preview = self._plan([source], RenameRule("prefix", "new-"))
        request = self._approve(preview)
        self.service.cancel_file_plan(str(preview.task_id))
        with self.assertRaises(PermissionDenied):
            self.service.execute_file_rename_request(request)
        self.assertEqual(self.store.get_task(str(preview.task_id))["status"], "cancelled")
        self.assertTrue(source.exists())
        self.assertFalse(Path(preview.items[0].destination_path).exists())

    def test_disabled_file_skill_state_is_persisted(self) -> None:
        self.service.set_skill_enabled("file.rename", False)
        disabled = self.store.get_skill("file.rename")
        self.assertFalse(bool(disabled["enabled"]))
        old_samples = self.store.sample_count()
        self.assertEqual(old_samples, 0)
        self.assertEqual(self.store.schema_version, 12)


    def test_windows_short_path_alias_keeps_rename_authorized_and_identity_checked(self) -> None:
        if os.name != "nt":
            self.skipTest("Windows path alias coverage")

        source = self.root / "meeting notes.txt"
        source.write_text("local alias test", encoding="utf-8")
        short_root = Path(_windows_short_path(self.root))
        short_source = Path(_windows_short_path(source))
        if (str(short_root).casefold() == str(self.root).casefold()
                and str(short_source).casefold() == str(source).casefold()):
            self.skipTest("This volume does not expose an 8.3 alias for the fixture")

        self.assertEqual(directory_identity(short_root), directory_identity(self.root))
        self.assertEqual(file_identity(short_source), file_identity(source))
        _, short_root_identity = validate_authorized_directory(str(short_root))
        _, long_root_identity = validate_authorized_directory(str(self.root))
        self.assertEqual(short_root_identity, long_root_identity)

        outside = Path(self.temporary.name) / "outside.txt"
        outside.write_text("not authorized", encoding="utf-8")
        with self.assertRaises(FileSafetyError):
            validate_file_in_directory(short_root, outside)

        preview = self._plan([short_source], RenameRule("prefix", "renamed-"))
        request = self._approve(preview)
        result = self.service.execute_file_rename_request(request)
        destination = Path(preview.items[0].destination_path)
        items = self.store.file_operation_items(str(preview.task_id))
        item_details = [{key: item[key] for key in item.keys()} for item in items]
        self.assertEqual(result["succeeded"], 1, msg=f"{result!r}; items={item_details!r}")
        self.assertTrue(destination.exists())
        self.assertFalse(source.exists())
        self.assertEqual(destination.read_text(encoding="utf-8"), "local alias test")

if __name__ == "__main__":
    unittest.main()
