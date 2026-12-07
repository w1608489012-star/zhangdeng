from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import time
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, Qt, qVersion
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

ROOT = Path(__file__).resolve().parents[4]
TOOLS_ROOT = ROOT / "v2" / "tools"
if str(TOOLS_ROOT) not in sys.path:
    sys.path.insert(0, str(TOOLS_ROOT))

from migrate_profile_gui import MigrationDialog  # noqa: E402


class FakeService:
    """UI-only fake: records calls and never opens any path or file."""

    def __init__(self):
        self.preview_calls = 0
        self.cancelled: list[str] = []
        self.confirmed: list[tuple[str, bool]] = []

    def preview(self, _path):
        self.preview_calls += 1
        raise AssertionError("probe must not invoke a real migration preview")

    def cancel(self, token: str):
        self.cancelled.append(str(token))
        return True

    def confirm(self, token: str, *, user_confirmed: bool):
        self.confirmed.append((str(token), bool(user_confirmed)))
        return {"success": False, "state": "probe_only", "message": "合成界面探针；未迁移资料。"}


def main() -> int:
    app = QApplication.instance() or QApplication(["def14-migration-ui-probe"])
    font_path = Path(r"C:\Windows\Fonts\msyh.ttc")
    font_id = QFontDatabase.addApplicationFont(str(font_path)) if font_path.is_file() else -1
    families = QFontDatabase.applicationFontFamilies(font_id) if font_id >= 0 else []
    selected_font = next((item for item in families if "YaHei" in item or "雅黑" in item),
                         families[0] if families else "")
    if selected_font:
        app.setFont(QFont(selected_font, 9))

    service = FakeService()
    dialog = MigrationDialog(service)
    dialog.source_path = "SYNTHETIC-ONLY-NOT-A-FILESYSTEM-PATH"
    dialog.source_display.setText("合成隔离来源（探针没有选择或读取文件夹）")
    dialog._sync_enabled()
    if not dialog.preview_button.isEnabled() or service.preview_calls:
        raise AssertionError("source selection state must not read by itself")

    preview1 = SimpleNamespace(
        token="SYNTHETIC-TOKEN-001", artifact_names=("workspace.sqlite3", "preferences.json"),
        total_bytes=4096, schema_version=12, notes=("仅展示合成清单。",),
    )
    dialog._finish_preview({"ok": True, "value": preview1})
    dialog.show()
    dialog.raise_()
    dialog.activateWindow()
    QTest.qWait(100)

    geometry = {}
    for name in ("migrationPreviewButton", "migrationCancelPreviewButton",
                 "migrationConfirmButton", "migrationCloseButton",
                 "migrationExplicitConsent", "migrationConfirmationInput",
                 "migrationPreviewAssets", "migrationStatus"):
        widget = dialog.findChild(QObject, name)
        if widget is None:
            raise AssertionError(f"missing expected visible control: {name}")
        inside_scroll = dialog.body.isAncestorOf(widget)
        coordinate_root = dialog.body if inside_scroll else dialog
        top_left = widget.mapTo(coordinate_root, widget.rect().topLeft())
        rect = widget.rect()
        box = {
            "visible": bool(widget.isVisible()), "enabled": bool(widget.isEnabled()),
            "x": int(top_left.x()), "y": int(top_left.y()),
            "width": int(rect.width()), "height": int(rect.height()),
            "inside_scrollable_content": inside_scroll,
        }
        if inside_scroll:
            box["within_scroll_content"] = (
                top_left.x() >= 0 and top_left.y() >= 0
                and top_left.x() + rect.width() <= dialog.body.width()
                and top_left.y() + rect.height() <= dialog.body.height()
            )
            box["fully_reachable_by_scroll"] = (
                box["within_scroll_content"] and rect.height() <= dialog.body_scroll.viewport().height()
            )
            if not box["fully_reachable_by_scroll"]:
                raise AssertionError({"control_geometry": box,
                                      "body": [dialog.body.width(), dialog.body.height()],
                                      "viewport_height": dialog.body_scroll.viewport().height()})
        else:
            box["within_dialog"] = (
                top_left.x() >= 0 and top_left.y() >= 0
                and top_left.x() + rect.width() <= dialog.width()
                and top_left.y() + rect.height() <= dialog.height()
            )
            if not box["within_dialog"]:
                raise AssertionError({"control_geometry": box, "dialog": [dialog.width(), dialog.height()]})
        geometry[name] = box
    scroll_bar = dialog.body_scroll.verticalScrollBar()
    scroll_maximum = int(scroll_bar.maximum())
    scroll_bar.setValue(scroll_maximum)
    QTest.qWait(40)
    dialog.grab().save(str(ROOT / "v2" / "verification" / "def14" / "migration-wizard-confirmation.png"))
    scroll_bar.setValue(0)
    QTest.qWait(40)
    dialog.grab().save(str(ROOT / "v2" / "verification" / "def14" / "migration-wizard-preview.png"))

    initial_confirm_disabled = not dialog.confirm_button.isEnabled()
    QTest.mouseClick(dialog.confirm_button, Qt.MouseButton.LeftButton)
    if service.confirmed:
        raise AssertionError("disabled confirmation unexpectedly called service")

    phrase = f"迁移 {preview1.token}"
    dialog.consent.setChecked(True)
    dialog.phrase_input.setText("错误短语")
    wrong_phrase_disabled = not dialog.confirm_button.isEnabled()
    dialog.phrase_input.setText(phrase)
    exact_phrase_enabled = dialog.confirm_button.isEnabled()
    if not (initial_confirm_disabled and wrong_phrase_disabled and exact_phrase_enabled):
        raise AssertionError({"initial_disabled": initial_confirm_disabled,
                              "wrong_phrase_disabled": wrong_phrase_disabled,
                              "exact_phrase_enabled": exact_phrase_enabled})

    dialog._cancel_preview()
    cancel_discarded_preview = service.cancelled == [preview1.token] and dialog.preview is None
    if not cancel_discarded_preview or dialog.confirm_button.isEnabled():
        raise AssertionError("cancel did not discard only the synthetic preview")

    preview2 = SimpleNamespace(
        token="SYNTHETIC-TOKEN-002", artifact_names=("workspace.sqlite3",),
        total_bytes=2048, schema_version=12, notes=(),
    )
    dialog._finish_preview({"ok": True, "value": preview2})
    dialog.consent.setChecked(True)
    dialog.phrase_input.setText(f"迁移 {preview2.token}")
    original_question = QMessageBox.question
    answers = iter((QMessageBox.No, QMessageBox.Yes))
    QMessageBox.question = staticmethod(lambda *args, **kwargs: next(answers))
    try:
        QTest.mouseClick(dialog.confirm_button, Qt.MouseButton.LeftButton)
        no_answer_prevented_call = not service.confirmed and not dialog.busy_operation
        QTest.mouseClick(dialog.confirm_button, Qt.MouseButton.LeftButton)
        deadline = time.monotonic() + 3.0
        while (dialog.busy_operation or len(service.confirmed) < 1) and time.monotonic() < deadline:
            QTest.qWait(20)
        if dialog.busy_operation:
            raise AssertionError("fake confirmation worker did not return")
    finally:
        QMessageBox.question = original_question

    if not no_answer_prevented_call or service.confirmed != [(preview2.token, True)]:
        raise AssertionError({"no_answer_prevented_call": no_answer_prevented_call,
                              "fake_service_confirmations": service.confirmed})
    if service.preview_calls != 0:
        raise AssertionError("real preview method must remain untouched")

    report = {
        "kind": "Qt Widgets offscreen UI state probe with a fake migration service; no files accessed",
        "qt": qVersion(),
        "pyside": __import__("PySide6").__version__,
        "platform": os.environ.get("QT_QPA_PLATFORM"),
        "font_file": str(font_path) if font_id >= 0 else None,
        "font_families": families,
        "selected_font": selected_font,
        "dialog_size": [dialog.width(), dialog.height()],
        "content_scroll_maximum_at_610px_window_height": scroll_maximum,
        "fixed_action_bar_visible_after_scrolling": all(
            dialog.findChild(QObject, name).isVisible() for name in (
                "migrationPreviewButton", "migrationCancelPreviewButton",
                "migrationConfirmButton", "migrationCloseButton",
            )
        ),
        "control_geometry": geometry,
        "source_choice_did_not_read": service.preview_calls == 0,
        "confirm_disabled_without_explicit_consent_and_phrase": initial_confirm_disabled,
        "wrong_phrase_remains_disabled": wrong_phrase_disabled,
        "exact_phrase_and_consent_enable_confirm": exact_phrase_enabled,
        "cancel_discarded_synthetic_preview": cancel_discarded_preview,
        "negative_final_confirmation_prevented_call": no_answer_prevented_call,
        "positive_final_confirmation_reached_fake_only": service.confirmed,
        "no_real_profile_or_file_access": True,
    }
    (ROOT / "v2" / "verification" / "def14" / "migration-gui-probe.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8",
    )
    dialog.close()
    app.processEvents()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
