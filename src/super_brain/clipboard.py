"""Manual-only, text-only clipboard operations with no persistence."""

from __future__ import annotations

import ctypes
import hashlib
import json
import os
import re
import time
from dataclasses import dataclass, field
from typing import Protocol


MAX_CLIPBOARD_BYTES = 1_000_000
MAX_JSON_DEPTH = 100
MAX_JSON_SEPARATORS = 100_000
MAX_TEXT_LINES = 100_000

TRANSFORM_OPERATION_LABELS = {
    "normalize_newlines": "统一换行为 LF",
    "trim": "清理首尾空白",
    "trim_line_trailing": "清理每行行尾空白",
    "tabs_to_spaces_2": "每个制表符替换为 2 个空格",
    "tabs_to_spaces_4": "每个制表符替换为 4 个空格",
    "tabs_to_spaces_8": "每个制表符替换为 8 个空格",
    "collapse_blank_lines": "连续空行合并为一行",
    "dedupe_lines": "按首次出现顺序删除重复行",
    "uppercase": "英文字母转大写",
    "lowercase": "英文字母转小写",
    "format_json": "严格解析并美化 JSON",
}

_TAB_OPERATIONS = {"tabs_to_spaces_2": 2, "tabs_to_spaces_4": 4, "tabs_to_spaces_8": 8}


class ClipboardOperationError(RuntimeError):
    def __init__(self, category: str, message: str) -> None:
        super().__init__(message)
        self.category = category


@dataclass(frozen=True)
class ClipboardSnapshot:
    text: str = field(repr=False)
    digest: str
    byte_count: int


@dataclass(frozen=True)
class ClipboardTransformResult:
    operations: tuple[str, ...]
    input_digest: str = field(repr=False)
    text: str = field(repr=False)


class ClipboardBackend(Protocol):
    def read_snapshot(self) -> ClipboardSnapshot: ...
    def write_if_unchanged(self, expected_digest: str, replacement: str) -> None: ...


def make_snapshot(text: str, maximum_bytes: int = MAX_CLIPBOARD_BYTES) -> ClipboardSnapshot:
    if not isinstance(text, str):
        raise ClipboardOperationError("unsupported_format", "剪贴板当前不是受支持的纯文本格式。")
    encoded = text.encode("utf-8", errors="strict")
    if len(encoded) > maximum_bytes:
        raise ClipboardOperationError("too_large", "剪贴板文本超过本工具的大小限制。")
    return ClipboardSnapshot(text, hashlib.sha256(encoded).hexdigest(), len(encoded))


def validate_transform_operations(operations: tuple[str, ...] | list[str]) -> tuple[str, ...]:
    """Validate the reviewed, ordered operation list without reading clipboard data."""
    if not isinstance(operations, (tuple, list)):
        raise ValueError("转换操作必须是有序的固定操作列表")
    selected = tuple(operations)
    if any(not isinstance(item, str) or item not in TRANSFORM_OPERATION_LABELS for item in selected):
        raise ValueError("包含不支持的剪贴板转换操作")
    if len(set(selected)) != len(selected):
        raise ValueError("同一剪贴板转换操作不能重复选择")
    if "uppercase" in selected and "lowercase" in selected:
        raise ValueError("英文字母大写与小写转换不能同时选择")
    tabs_selected = [item for item in selected if item in _TAB_OPERATIONS]
    if len(tabs_selected) > 1:
        raise ValueError("制表符空格宽度只能选择一种")
    line_operations = {"trim_line_trailing", "collapse_blank_lines", "dedupe_lines"}
    selected_line_operations = line_operations.intersection(selected)
    if selected_line_operations:
        if "normalize_newlines" not in selected:
            raise ValueError("行级整理操作需要先选择“统一换行为 LF”")
        first_line_operation = min(selected.index(item) for item in selected_line_operations)
        if selected.index("normalize_newlines") > first_line_operation:
            raise ValueError("统一换行必须排在行级整理操作之前")
    if "format_json" in selected and len(selected) != 1:
        raise ValueError("严格 JSON 美化需单独执行，不能与其他文本转换组合")
    return selected


def _utf8_size(text: str) -> int:
    try:
        return len(text.encode("utf-8", errors="strict"))
    except UnicodeEncodeError as exc:
        raise ClipboardOperationError(
            "unsupported_format", "文本包含无法安全编码的字符；没有生成预览。",
        ) from exc


def _check_text_size(text: str, maximum_bytes: int) -> int:
    size = _utf8_size(text)
    if size > maximum_bytes:
        raise ClipboardOperationError("too_large", "转换文本超过 1 MB 限制；没有生成预览。")
    return size


def _collapse_blank_lines(text: str) -> str:
    if text.count("\n") + 1 > MAX_TEXT_LINES:
        raise ClipboardOperationError("too_large", "行数超过整理限制；没有生成预览。")
    output: list[str] = []
    previous_blank = False
    for line in text.split("\n"):
        blank = not line.strip()
        if blank and previous_blank:
            continue
        output.append("" if blank else line)
        previous_blank = blank
    return "\n".join(output)


def _remove_duplicate_lines(text: str) -> str:
    if text.count("\n") + 1 > MAX_TEXT_LINES:
        raise ClipboardOperationError("too_large", "行数超过整理限制；没有生成预览。")
    seen: set[str] = set()
    output: list[str] = []
    for line in text.split("\n"):
        if line not in seen:
            seen.add(line)
            output.append(line)
    return "\n".join(output)


def _preflight_json(text: str) -> None:
    depth = 0
    separators = 0
    in_string = False
    escaped = False
    for char in text:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char in "[{":
            depth += 1
            if depth > MAX_JSON_DEPTH:
                raise ClipboardOperationError("invalid_json", "JSON 嵌套层级超过安全限制。")
        elif char in "]}":
            depth -= 1
        elif char in ",:":
            separators += 1
            if separators > MAX_JSON_SEPARATORS:
                raise ClipboardOperationError("too_large", "JSON 结构过于复杂；没有生成预览。")


def _format_json(text: str, maximum_bytes: int) -> str:
    _preflight_json(text)

    def reject_constant(_value: str):
        raise ValueError("非标准 JSON 常量")

    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("对象中存在重复键")
            result[key] = value
        return result

    try:
        data = json.loads(text, parse_constant=reject_constant, object_pairs_hook=unique_object)
    except (json.JSONDecodeError, ValueError, RecursionError) as exc:
        if isinstance(exc, json.JSONDecodeError):
            message = f"JSON 文本解析失败（第 {exc.lineno} 行，第 {exc.colno} 列）；没有自动修复。"
        else:
            message = "JSON 文本不符合严格解析要求；没有自动修复。"
        raise ClipboardOperationError("invalid_json", message) from exc

    encoder = json.JSONEncoder(ensure_ascii=False, indent=2, allow_nan=False)
    parts: list[str] = []
    size = 0
    try:
        for part in encoder.iterencode(data):
            size += _utf8_size(part)
            if size > maximum_bytes:
                raise ClipboardOperationError("too_large", "JSON 美化结果超过 1 MB 限制。")
            parts.append(part)
    except (TypeError, ValueError, RecursionError) as exc:
        if isinstance(exc, ClipboardOperationError):
            raise
        raise ClipboardOperationError("invalid_json", "JSON 无法安全美化；没有生成预览。") from exc
    return "".join(parts)


def transform_text(
    text: str, operations: tuple[str, ...] | list[str],
    maximum_bytes: int = MAX_CLIPBOARD_BYTES,
) -> str:
    """Apply ordered, deterministic, bounded operations from the reviewed allowlist."""
    if maximum_bytes <= 0:
        raise ValueError("maximum_bytes must be positive")
    selected = validate_transform_operations(operations)
    if not isinstance(text, str):
        raise ClipboardOperationError("unsupported_format", "仅支持纯文本剪贴板内容。")
    _check_text_size(text, maximum_bytes)
    value = text
    for operation in selected:
        if operation == "format_json":
            value = _format_json(value, maximum_bytes)
        elif operation == "normalize_newlines":
            value = value.replace("\r\n", "\n").replace("\r", "\n")
        elif operation == "trim":
            value = value.strip()
        elif operation == "trim_line_trailing":
            if value.count("\n") + 1 > MAX_TEXT_LINES:
                raise ClipboardOperationError("too_large", "行数超过整理限制；没有生成预览。")
            value = re.sub(r"[^\S\n]+(?=\n|$)", "", value)
        elif operation in _TAB_OPERATIONS:
            width = _TAB_OPERATIONS[operation]
            tab_count = value.count("\t")
            estimated = _utf8_size(value) + tab_count * (width - 1)
            if estimated > maximum_bytes:
                raise ClipboardOperationError("too_large", "制表符转换结果超过 1 MB 限制。")
            value = value.replace("\t", " " * width)
        elif operation == "collapse_blank_lines":
            value = _collapse_blank_lines(value)
        elif operation == "dedupe_lines":
            value = _remove_duplicate_lines(value)
        elif operation == "uppercase":
            value = value.translate(str.maketrans("abcdefghijklmnopqrstuvwxyz", "ABCDEFGHIJKLMNOPQRSTUVWXYZ"))
        elif operation == "lowercase":
            value = value.translate(str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz"))
        _check_text_size(value, maximum_bytes)
    return value


def transform_snapshot(
    snapshot: ClipboardSnapshot, operations: tuple[str, ...] | list[str],
) -> ClipboardTransformResult:
    """Transform a verified snapshot and bind the result to its ordered plan."""
    verified = make_snapshot(snapshot.text)
    if verified.digest != snapshot.digest or verified.byte_count != snapshot.byte_count:
        raise ClipboardOperationError("read_failed", "剪贴板读取结果无法验证。")
    selected = validate_transform_operations(operations)
    return ClipboardTransformResult(
        selected, snapshot.digest, transform_text(snapshot.text, selected),
    )


def text_metrics(text: str) -> tuple[int, int, int]:
    """Return Unicode code points, UTF-8 bytes, and physical lines (empty text is zero)."""
    line_breaks = text.count("\n") + text.count("\r") - text.count("\r\n")
    return len(text), _utf8_size(text), (line_breaks + 1 if text else 0)


class WindowsClipboard:
    """Win32 CF_UNICODETEXT adapter; each call is bounded and user initiated."""

    CF_UNICODETEXT = 13
    GMEM_MOVEABLE = 0x0002
    GMEM_ZEROINIT = 0x0040

    def __init__(
        self, maximum_bytes: int = MAX_CLIPBOARD_BYTES, attempts: int = 5,
        owner_handle: int | None = None,
    ) -> None:
        if maximum_bytes <= 0 or attempts < 1:
            raise ValueError("invalid clipboard limits")
        self.maximum_bytes = maximum_bytes
        self.attempts = attempts
        self.owner_handle = owner_handle

    def read_snapshot(self) -> ClipboardSnapshot:
        user32, kernel32 = self._apis()
        self._open(user32)
        try:
            return make_snapshot(self._read_open(user32, kernel32), self.maximum_bytes)
        finally:
            user32.CloseClipboard()

    def write_if_unchanged(self, expected_digest: str, replacement: str) -> None:
        replacement_snapshot = make_snapshot(replacement, self.maximum_bytes)
        _ = replacement_snapshot.byte_count
        user32, kernel32 = self._apis()
        self._require_write_owner(user32)
        self._open(user32)
        try:
            current = make_snapshot(self._read_open(user32, kernel32), self.maximum_bytes)
            if current.digest != expected_digest:
                raise ClipboardOperationError(
                    "changed", "剪贴板内容已被其他程序更改；没有覆盖，请重新读取并预览。",
                )
            replacement_handle = self._allocate_text(kernel32, replacement)
            # HWNDs can be destroyed between OpenClipboard and the mutation.
            # Revalidate at the destructive boundary and free the prepared
            # block without emptying the clipboard if the owner is no longer
            # a live window.
            try:
                self._require_write_owner(user32)
            except ClipboardOperationError:
                kernel32.GlobalFree(replacement_handle)
                raise
            if not user32.EmptyClipboard():
                kernel32.GlobalFree(replacement_handle)
                raise ClipboardOperationError("write_failed", "无法更新系统剪贴板。")
            if user32.SetClipboardData(self.CF_UNICODETEXT, replacement_handle):
                # Windows owns the HGLOBAL after a successful SetClipboardData.
                return

            # Best effort restore of the previous text if Windows rejects the
            # replacement after EmptyClipboard. The original body stays only in
            # this call's memory and is never included in an error or audit.
            kernel32.GlobalFree(replacement_handle)
            restore_handle = self._allocate_text(kernel32, current.text)
            if user32.SetClipboardData(self.CF_UNICODETEXT, restore_handle):
                raise ClipboardOperationError("write_failed", "剪贴板写入失败；原文本已尽力恢复。")
            kernel32.GlobalFree(restore_handle)
            raise ClipboardOperationError(
                "write_state_uncertain", "剪贴板写入及原文本恢复均失败，当前状态需要人工检查。",
            )
        finally:
            user32.CloseClipboard()

    @staticmethod
    def _apis():
        if os.name != "nt":
            raise ClipboardOperationError(
                "windows_only", "真实系统剪贴板仅在 Windows 上可用；本次没有读取或写入。",
            )
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        user32.OpenClipboard.argtypes = (ctypes.c_void_p,)
        user32.OpenClipboard.restype = ctypes.c_int
        user32.CloseClipboard.argtypes = ()
        user32.CloseClipboard.restype = ctypes.c_int
        user32.IsClipboardFormatAvailable.argtypes = (ctypes.c_uint,)
        user32.IsClipboardFormatAvailable.restype = ctypes.c_int
        user32.GetClipboardData.argtypes = (ctypes.c_uint,)
        user32.GetClipboardData.restype = ctypes.c_void_p
        user32.IsWindow.argtypes = (ctypes.c_void_p,)
        user32.IsWindow.restype = ctypes.c_int
        user32.EmptyClipboard.argtypes = ()
        user32.EmptyClipboard.restype = ctypes.c_int
        user32.SetClipboardData.argtypes = (ctypes.c_uint, ctypes.c_void_p)
        user32.SetClipboardData.restype = ctypes.c_void_p
        kernel32.GlobalSize.argtypes = (ctypes.c_void_p,)
        kernel32.GlobalSize.restype = ctypes.c_size_t
        kernel32.GlobalLock.argtypes = (ctypes.c_void_p,)
        kernel32.GlobalLock.restype = ctypes.c_void_p
        kernel32.GlobalUnlock.argtypes = (ctypes.c_void_p,)
        kernel32.GlobalUnlock.restype = ctypes.c_int
        kernel32.GlobalAlloc.argtypes = (ctypes.c_uint, ctypes.c_size_t)
        kernel32.GlobalAlloc.restype = ctypes.c_void_p
        kernel32.GlobalFree.argtypes = (ctypes.c_void_p,)
        kernel32.GlobalFree.restype = ctypes.c_void_p
        return user32, kernel32

    def _require_write_owner(self, user32) -> None:
        handle = self.owner_handle
        maximum_handle = (1 << (ctypes.sizeof(ctypes.c_void_p) * 8)) - 1
        if (not isinstance(handle, int) or isinstance(handle, bool)
                or handle <= 0 or handle > maximum_handle):
            valid = False
        else:
            try:
                valid = bool(user32.IsWindow(handle))
            except (OSError, OverflowError, TypeError, ValueError):
                valid = False
        if not valid:
            raise ClipboardOperationError(
                "invalid_owner", "没有有效的窗口句柄；为避免丢失剪贴板内容，已拒绝写入。",
            )

    def _open(self, user32) -> None:
        for attempt in range(self.attempts):
            if user32.OpenClipboard(self.owner_handle):
                return
            if attempt + 1 < self.attempts:
                time.sleep(0.025)
        raise ClipboardOperationError("busy", "系统剪贴板正被占用；请稍后重试。")

    def _read_open(self, user32, kernel32) -> str:
        if not user32.IsClipboardFormatAvailable(self.CF_UNICODETEXT):
            raise ClipboardOperationError("unsupported_format", "剪贴板不包含受支持的纯文本格式。")
        handle = user32.GetClipboardData(self.CF_UNICODETEXT)
        if not handle:
            raise ClipboardOperationError("read_failed", "无法读取系统剪贴板文本。")
        size = int(kernel32.GlobalSize(handle))
        if size <= 0:
            raise ClipboardOperationError("read_failed", "剪贴板文本长度无效。")
        if size > self.maximum_bytes * 2 + 2:
            raise ClipboardOperationError("too_large", "剪贴板文本超过本工具的大小限制。")
        pointer = kernel32.GlobalLock(handle)
        if not pointer:
            raise ClipboardOperationError("read_failed", "无法锁定系统剪贴板文本。")
        try:
            raw = ctypes.string_at(pointer, size)
            text = raw.decode("utf-16-le", errors="strict")
            return text.split("\x00", 1)[0]
        except (UnicodeDecodeError, ValueError):
            raise ClipboardOperationError("read_failed", "剪贴板文本编码无效。") from None
        finally:
            kernel32.GlobalUnlock(handle)

    def _allocate_text(self, kernel32, text: str):
        try:
            raw = (text + "\x00").encode("utf-16-le", errors="strict")
        except UnicodeEncodeError:
            raise ClipboardOperationError("write_failed", "文本无法转换为 Windows 剪贴板格式。") from None
        if len(raw) > self.maximum_bytes * 2 + 2:
            raise ClipboardOperationError("too_large", "剪贴板文本超过本工具的大小限制。")
        handle = kernel32.GlobalAlloc(self.GMEM_MOVEABLE | self.GMEM_ZEROINIT, len(raw))
        if not handle:
            raise ClipboardOperationError("write_failed", "无法准备系统剪贴板数据。")
        pointer = kernel32.GlobalLock(handle)
        if not pointer:
            kernel32.GlobalFree(handle)
            raise ClipboardOperationError("write_failed", "无法准备系统剪贴板数据。")
        try:
            ctypes.memmove(pointer, raw, len(raw))
        finally:
            kernel32.GlobalUnlock(handle)
        return handle
