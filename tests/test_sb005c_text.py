from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from super_brain.automation import ClipboardTaskService
from super_brain.automation_gui import AutomationCenterWindow
from super_brain.clipboard import (
    MAX_CLIPBOARD_BYTES,
    ClipboardOperationError,
    ClipboardTransformResult,
    make_snapshot,
    text_metrics,
    transform_snapshot,
    transform_text,
    validate_transform_operations,
)
from super_brain.storage import LocalStore
from super_brain.tasking import TaskService


class Value:
    def __init__(self, value) -> None:
        self.value = value

    def get(self):
        return self.value

    def set(self, value) -> None:
        self.value = value


class FakeFuture:
    def __init__(self) -> None:
        self.cancelled = False

    def cancel(self) -> bool:
        self.cancelled = True
        return True


class FakeTextWidget:
    def __init__(self) -> None:
        self.value = "sensitive preview"

    def configure(self, **_kwargs) -> None:
        pass

    def delete(self, *_args) -> None:
        self.value = ""


class SB005CTextTests(unittest.TestCase):
    def test_line_trailing_whitespace_with_unicode_and_mixed_newlines(self) -> None:
        source = "  中文 \t\r\n日本語\u3000\rEnglish  \n"
        actual = transform_text(
            source, ("normalize_newlines", "trim_line_trailing"),
        )
        self.assertEqual(actual, "  中文\n日本語\nEnglish\n")

    def test_collapse_consecutive_blank_lines_keeps_one_blank_line(self) -> None:
        source = "甲\r\n\r\n \t\r\n\r乙\n\n\n丙"
        actual = transform_text(
            source, ("normalize_newlines", "trim_line_trailing", "collapse_blank_lines"),
        )
        self.assertEqual(actual, "甲\n\n乙\n\n丙")

    def test_tabs_are_replaced_by_a_fixed_number_of_spaces(self) -> None:
        self.assertEqual(transform_text("a\tb\t", ("tabs_to_spaces_2",)), "a  b  ")
        self.assertEqual(transform_text("列\t項", ("tabs_to_spaces_4",)), "列    項")
        self.assertEqual(transform_text("x\t", ("tabs_to_spaces_8",)), "x        ")

    def test_duplicate_lines_keep_first_occurrence_order(self) -> None:
        source = "乙\n甲\n乙\n丙\n甲\n乙"
        actual = transform_text(source, ("normalize_newlines", "dedupe_lines"))
        self.assertEqual(actual, "乙\n甲\n丙")

    def test_strict_json_pretty_prints_nested_unicode(self) -> None:
        source = '{"名字":"小明","items":[1,{"ok":true,"标签":["日","英"]}]}'
        expected = '{\n  "名字": "小明",\n  "items": [\n    1,\n    {\n      "ok": true,\n      "标签": [\n        "日",\n        "英"\n      ]\n    }\n  ]\n}'
        self.assertEqual(transform_text(source, ("format_json",)), expected)

    def test_json_parser_rejects_invalid_trailing_nan_and_duplicate_keys(self) -> None:
        for source in ('{"a":1,}', '{"a":NaN}', '{"a":1} trailing', '{"a":1,"a":2}'):
            with self.subTest(source=source), self.assertRaises(ClipboardOperationError) as caught:
                transform_text(source, ("format_json",))
            self.assertEqual(caught.exception.category, "invalid_json")
            self.assertIn("没有自动修复", str(caught.exception))

    def test_json_preflight_limits_depth_and_output(self) -> None:
        deep = "[" * 101 + "0" + "]" * 101
        with self.assertRaises(ClipboardOperationError) as caught:
            transform_text(deep, ("format_json",))
        self.assertEqual(caught.exception.category, "invalid_json")
        large_pretty = "[" + ",".join("0" for _ in range(120_000)) + "]"
        with self.assertRaises(ClipboardOperationError) as caught:
            transform_text(large_pretty, ("format_json",))
        self.assertEqual(caught.exception.category, "too_large")

    def test_operations_run_in_submitted_order_and_conflicts_are_rejected(self) -> None:
        self.assertEqual(
            transform_text("a\n\na\n", ("normalize_newlines", "dedupe_lines")),
            "a\n",
        )
        self.assertEqual(
            transform_text("a\n\na\n", ("normalize_newlines", "collapse_blank_lines", "dedupe_lines")),
            "a\n",
        )
        invalid = (
            ("uppercase", "lowercase"),
            ("tabs_to_spaces_2", "tabs_to_spaces_4"),
            ("format_json", "trim"),
            ("dedupe_lines",),
            ("dedupe_lines", "normalize_newlines"),
            ("trim", "trim"),
        )
        for operations in invalid:
            with self.subTest(operations=operations), self.assertRaises(ValueError):
                validate_transform_operations(operations)

    def test_gui_operation_order_is_explicit_and_incompatible_selection_fails(self) -> None:
        gui = object.__new__(AutomationCenterWindow)
        gui.newline_var = Value(True)
        gui.trim_var = Value(True)
        gui.trailing_var = Value(True)
        gui.tabs_var = Value(True)
        gui.tab_width_var = Value("2")
        gui.collapse_blank_var = Value(True)
        gui.dedupe_var = Value(True)
        gui.case_var = Value("uppercase")
        gui.format_json_var = Value(False)
        self.assertEqual(
            gui._clipboard_operations(),
            (
                "normalize_newlines", "trim", "trim_line_trailing", "tabs_to_spaces_2",
                "collapse_blank_lines", "dedupe_lines", "uppercase",
            ),
        )
        gui.format_json_var = Value(True)
        with self.assertRaisesRegex(ValueError, "需单独执行"):
            gui._clipboard_operations()

    def test_transform_result_is_bound_to_snapshot_and_ordered_plan(self) -> None:
        snapshot = make_snapshot("hello")
        result = transform_snapshot(snapshot, ("uppercase",))
        self.assertEqual(result.text, "HELLO")
        with tempfile.TemporaryDirectory() as temp:
            store = LocalStore(Path(temp) / "super-brain.sqlite3")
            try:
                service = ClipboardTaskService(TaskService(store, 10))
                with self.assertRaises(ClipboardOperationError):
                    service.prepare_preview(
                        snapshot, ("lowercase",), transform_result=result,
                    )
                with self.assertRaises(ClipboardOperationError):
                    service.prepare_preview(
                        make_snapshot("changed"), ("uppercase",), transform_result=result,
                    )
            finally:
                store.close()

    def test_input_and_expanded_output_are_bounded(self) -> None:
        with self.assertRaises(ClipboardOperationError) as caught:
            transform_text("x" * 11, ("trim",), maximum_bytes=10)
        self.assertEqual(caught.exception.category, "too_large")
        with self.assertRaises(ClipboardOperationError) as caught:
            transform_text("\t" * 3, ("tabs_to_spaces_4",), maximum_bytes=10)
        self.assertEqual(caught.exception.category, "too_large")
        self.assertLessEqual(len(transform_text("\t", ("tabs_to_spaces_4",))), MAX_CLIPBOARD_BYTES)

    def test_metrics_count_unicode_characters_bytes_and_physical_lines(self) -> None:
        self.assertEqual(text_metrics("中文\r\nA\rB\n"), (8, 12, 4))
        self.assertEqual(text_metrics(""), (0, 0, 0))

    def test_preview_metrics_and_history_never_contain_text(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            database = Path(temp) / "super-brain.sqlite3"
            store = LocalStore(database)
            try:
                tasks = TaskService(store, 10)
                service = ClipboardTaskService(tasks)
                marker = "机密内容-unique-clip-marker"
                original = f"{marker}  \r\n第二行\n第二行"
                snapshot = make_snapshot(original)
                operations = ("normalize_newlines", "trim_line_trailing", "dedupe_lines")
                result = transform_snapshot(snapshot, operations)
                transformed = result.text
                preview = service.prepare_preview(
                    snapshot, operations, transform_result=result,
                )
                self.assertEqual(preview.input_chars, len(original))
                self.assertEqual(preview.output_chars, len(transformed))
                self.assertEqual(preview.input_lines, 3)
                self.assertEqual(preview.output_lines, 2)
                self.assertEqual(store.schema_version, 12)
                db_bytes = database.read_bytes()
                self.assertNotIn(marker.encode(), db_bytes)
                self.assertNotIn(transformed.encode(), db_bytes)
            finally:
                store.close()

    def test_preview_refuses_oversized_or_invalid_precomputed_result(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            database = Path(temp) / "super-brain.sqlite3"
            store = LocalStore(database)
            try:
                service = ClipboardTaskService(TaskService(store, 10))
                snapshot = make_snapshot("small")
                with self.assertRaises(ClipboardOperationError):
                    service.prepare_preview(
                        snapshot, ("uppercase",),
                        transform_result=ClipboardTransformResult(
                            ("uppercase",), snapshot.digest, "x" * 1_000_001,
                        ),
                    )
                with self.assertRaises(ValueError):
                    service.prepare_preview(snapshot, ("unsupported-operation",))
            finally:
                store.close()

    def test_preview_failure_audits_category_without_clipboard_body(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            database = Path(temp) / "super-brain.sqlite3"
            store = LocalStore(database)
            try:
                service = ClipboardTaskService(TaskService(store, 10))
                marker = "JSON-private-marker"
                with self.assertRaises(ClipboardOperationError) as caught:
                    transform_text(f"{{bad:{marker}}}", ("format_json",))
                service.record_preview_failure(caught.exception.category, ("format_json",))
                self.assertNotIn(marker.encode(), database.read_bytes())
                task = store.list_tasks(limit=10)[0]
                self.assertEqual(task["status"], "failed")
                self.assertIn("invalid_json", task["failure_reason"])
            finally:
                store.close()

    def test_gui_transforms_off_thread_and_renders_bounded_chunks(self) -> None:
        gui_path = Path(__file__).resolve().parents[1] / "src" / "super_brain" / "automation_gui.py"
        source = gui_path.read_text(encoding="utf-8")
        self.assertIn('"clipboard_transform", transform_snapshot, result, operations', source)
        self.assertIn("chunk_size = 16_384", source)
        self.assertIn('self.window.after(\n                1, self._render_clipboard_preview_chunk', source)
        self.assertIn('self._active_kind in {"clipboard_read", "clipboard_transform"}', source)

    def test_clear_cancels_pending_transform_and_stale_completion_is_ignored(self) -> None:
        gui = object.__new__(AutomationCenterWindow)
        future = FakeFuture()
        gui._clipboard_generation = 4
        gui._clipboard_preview = None
        gui._clipboard_render_after = None
        gui._active_kind = "clipboard_transform"
        gui._active_future = future
        gui._active_meta = {"body": "private"}
        gui.clipboard_text = FakeTextWidget()
        gui.write_clipboard_button = FakeTextWidget()
        gui.clipboard_info = Value("")
        gui.status_var = Value("")
        gui.window = object()
        gui.clear_clipboard_preview()
        self.assertTrue(future.cancelled)
        self.assertEqual(gui._active_kind, None)
        self.assertEqual(gui._clipboard_generation, 5)
        self.assertEqual(gui.clipboard_text.value, "")

        with patch.object(gui, "_start_future") as start_future:
            gui._finish_successful_future(
                "clipboard_read", {"generation": 4, "operations": ()}, make_snapshot("late"),
            )
        start_future.assert_not_called()


if __name__ == "__main__":
    unittest.main()
