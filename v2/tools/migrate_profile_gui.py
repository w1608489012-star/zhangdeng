"""Explicit desktop wizard for the existing offline V1-to-V2 migration.

The wizard never discovers a source directory automatically. It reuses the
same ProfileMigrationService and one-time confirmation contract as the CLI.
"""
from __future__ import annotations

import os
import logging
from pathlib import Path
import sys

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot, Qt
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QFileDialog, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QPlainTextEdit,
    QProgressBar, QScrollArea, QVBoxLayout, QWidget,
)

_LOG = logging.getLogger(__name__)


_MIGRATION_STATE_LABELS = {
    "migrated": "迁移已完成",
    "migrated_with_marker": "迁移已完成；有一项收尾未完成，请勿重复迁移",
    "migrated_with_warning": "新资料已保留；请刷新核对状态，不要重试迁移",
    "failed": "迁移未完成；来源资料保持不变",
    "expired": "预览已过期；没有开始迁移",
    "cancelled": "已取消；来源与目标均未改变",
    "unknown": "结果待核对；请勿重复操作",
}


def _format_user_size(size: int) -> str:
    """Format a byte count in readable decimal units without changing the value."""
    value = max(0, int(size))
    if value == 0:
        return "0 KB"
    if value < 1_000:
        return "不足 1 KB"
    if value < 1_000_000:
        return f"约 {value / 1_000:.1f} KB" if value < 10_000 else f"约 {value / 1_000:.0f} KB"
    return f"约 {value / 1_000_000:.1f} MB" if value < 10_000_000 else f"约 {value / 1_000_000:.0f} MB"


def _display_migration_note(note: str) -> str:
    """Keep migration facts while removing implementation/version jargon."""
    value = str(note or "")
    value = value.replace(
        "V1 采样间隔不在当前 V2 安全范围内；原始 config.ini 已备份，本次未应用该间隔。",
        "旧版采样间隔超出当前允许范围；原设置已保存在备份中，本次未应用该设置。",
    )
    return value


def _migration_result_label(state: object) -> str:
    return _MIGRATION_STATE_LABELS.get(str(state or "unknown"), "结果待核对；请勿重复操作")


def _migration_error_presentation(exc: Exception) -> tuple[str, str]:
    """Map only stable, explicitly classified errors to specific UI copy."""
    from domain.data_migration import MigrationError

    if isinstance(exc, MigrationError) and exc.reason_code == "target_profile_exists":
        return (
            "target_profile_exists",
            "掌灯资料区已存在。为保护现有资料，迁移已拒绝；不会覆盖或合并任何内容。"
            "请保留现有资料，不要删除或改名，并联系产品支持处理。",
        )
    return (
        "migration_blocked",
        "无法安全完成这一步；请核对所选来源后重试。",
    )


def _runtime_root() -> Path:
    """Find the source checkout root or the app's bundled runtime root."""
    candidates = [Path(sys.executable).resolve().parent]
    if getattr(sys, "frozen", False):
        extracted = getattr(sys, "_MEIPASS", None)
        if extracted:
            candidates.append(Path(extracted))
    candidates.append(Path(__file__).resolve().parents[2])
    for candidate in candidates:
        if (candidate / "src").is_dir():
            return candidate
    raise RuntimeError("迁移组件缺少受支持的本机运行文件；没有访问或修改资料。")


class _JobSignals(QObject):
    finished = Signal(object)


class _Job(QRunnable):
    def __init__(self, operation):
        super().__init__()
        self.operation = operation
        self.signals = _JobSignals()

    @Slot()
    def run(self):
        try:
            self.signals.finished.emit({"ok": True, "value": self.operation()})
        except Exception as exc:  # The UI reports a safe, bounded failure.
            _LOG.exception("资料迁移操作失败 (%s)", type(exc).__name__)
            reason_code, message = _migration_error_presentation(exc)
            self.signals.finished.emit({
                "ok": False,
                "message": message,
                "reason_code": reason_code,
                "error_type": type(exc).__name__,
            })


class MigrationDialog(QDialog):
    def __init__(self, service, parent=None):
        super().__init__(parent)
        self.service = service
        self.source_path = ""
        self.preview = None
        self.busy_operation = ""
        self.job = None
        self._pool = QThreadPool.globalInstance()

        self.setWindowTitle("掌灯 · 资料迁移")
        self.setMinimumSize(620, 520)
        self.resize(720, 610)
        self.setStyleSheet("""
            QDialog { background: #f4f7fb; color: #20324a; }
            QLabel { color: #263a53; font-size: 13px; }
            QLabel#migrationStatus { color: #34516f; padding: 4px 2px; }
            QLabel#migrationPreviewSummary { color: #1d3552; font-weight: 600; }
            QLabel#migrationConfirmationPhrase {
                background: #edf4fc; border: 1px solid #ccdaea;
                border-radius: 8px; padding: 9px 12px; color: #173f70;
            }
            QGroupBox {
                background: #ffffff; border: 1px solid #d9e2ed;
                border-radius: 10px; margin-top: 12px; padding: 12px;
                font-size: 13px; font-weight: 600; color: #253c59;
            }
            QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 5px; }
            QLineEdit, QPlainTextEdit {
                background: #ffffff; border: 1px solid #c8d5e4;
                border-radius: 7px; padding: 8px; color: #20324a;
                min-height: 20px;
                selection-background-color: #397ac0;
            }
            QLineEdit:focus, QPlainTextEdit:focus { border: 2px solid #397ac0; }
            QLineEdit:disabled { background: #f0f3f7; color: #6f7d8e; }
            QCheckBox { spacing: 8px; color: #263a53; min-height: 26px; }
            QPushButton {
                background: #ffffff; border: 1px solid #c8d5e4;
                border-radius: 7px; min-height: 34px; padding: 0 14px;
                color: #20324a; font-weight: 600;
            }
            QPushButton:hover { background: #edf4fc; border-color: #8daed1; }
            QPushButton:pressed { background: #dce9f7; }
            QPushButton:disabled { background: #edf0f4; color: #8793a1; border-color: #dfe4ea; }
            QPushButton#migrationConfirmButton {
                background: #2869ad; color: #ffffff; border-color: #2869ad;
            }
            QPushButton#migrationConfirmButton:hover { background: #205b99; }
            QPushButton#migrationConfirmButton:disabled {
                background: #dfe7f0; color: #738197; border-color: #dfe7f0;
            }
            QProgressBar {
                border: 0; border-radius: 3px; background: #e5edf6;
                min-height: 6px; max-height: 6px; text-align: center;
            }
            QProgressBar::chunk { border-radius: 3px; background: #397ac0; }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(14)

        title = QLabel("将旧版资料带入掌灯")
        title.setStyleSheet("font-size: 20px; font-weight: 650; color: #172b45;")
        layout.addWidget(title)
        intro = QLabel(
            "迁移只读取你明确选择的本机资料，并在尚不存在的掌灯资料区创建副本。"
            "不会修改旧版来源，也不会覆盖或合并已有资料。"
        )
        intro.setWordWrap(True)
        intro.setStyleSheet("font-size: 13px; color: #40536b;")
        layout.addWidget(intro)

        self.body_scroll = QScrollArea()
        self.body_scroll.setObjectName("migrationWizardScrollArea")
        self.body_scroll.setWidgetResizable(True)
        self.body_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.body = QWidget()
        body_layout = QVBoxLayout(self.body)
        body_layout.setContentsMargins(0, 2, 0, 2)
        body_layout.setSpacing(12)
        self.body_scroll.setWidget(self.body)
        layout.addWidget(self.body_scroll, 1)

        source_group = QGroupBox("选择旧版资料位置")
        source_layout = QVBoxLayout(source_group)
        source_row = QHBoxLayout()
        self.source_display = QLineEdit()
        self.source_display.setObjectName("migrationSourceDirectory")
        self.source_display.setReadOnly(True)
        self.source_display.setPlaceholderText("尚未选择资料文件夹")
        self.select_button = QPushButton("选择文件夹…")
        self.select_button.setObjectName("migrationSelectSourceButton")
        self.select_button.clicked.connect(self._select_source)
        source_row.addWidget(self.source_display, 1)
        source_row.addWidget(self.select_button)
        source_layout.addLayout(source_row)
        body_layout.addWidget(source_group)

        preview_group = QGroupBox("核对迁移内容")
        preview_layout = QVBoxLayout(preview_group)
        self.summary = QLabel("选择文件夹后，先生成只读预览。")
        self.summary.setObjectName("migrationPreviewSummary")
        self.summary.setWordWrap(True)
        preview_layout.addWidget(self.summary)
        self.assets = QPlainTextEdit()
        self.assets.setObjectName("migrationPreviewAssets")
        self.assets.setReadOnly(True)
        self.assets.setPlaceholderText("预览只列出将复制的文件名，不显示个人正文。")
        self.assets.setMinimumHeight(125)
        preview_layout.addWidget(self.assets)
        self.notes = QLabel("")
        self.notes.setWordWrap(True)
        self.notes.setStyleSheet("color: #805d12;")
        preview_layout.addWidget(self.notes)
        body_layout.addWidget(preview_group)

        confirm_group = QGroupBox("明确确认后才会开始")
        confirm_layout = QVBoxLayout(confirm_group)
        self.consent = QCheckBox(
            "我已核对来源，并理解迁移后旧授权与自动化启用状态会停用，需在掌灯中重新确认。"
        )
        self.consent.setObjectName("migrationExplicitConsent")
        self.consent.setEnabled(False)
        self.consent.toggled.connect(self._sync_enabled)
        confirm_layout.addWidget(self.consent)
        self.migrationSafetyNotice = QLabel(
            "迁移不会修改来源资料。目录授权、应用及工作空间启动许可、自动化与工作流启用状态，"
            "以及私人正文索引同意会在新资料中停用，需由你重新确认。历史任务不会自动恢复执行。"
            "新资料区会保留一份未修改的完整备份，其中可能包含历史记录和私人资料；"
            "备份不是正在使用的资料，也不会自动恢复。"
        )
        self.migrationSafetyNotice.setObjectName("migrationSafetyNotice")
        self.migrationSafetyNotice.setWordWrap(True)
        self.migrationSafetyNotice.setStyleSheet("color: #805d12;")
        confirm_layout.addWidget(self.migrationSafetyNotice)
        phrase_label = QLabel("本次一次性确认短语（需完整输入）：")
        confirm_layout.addWidget(phrase_label)
        self.phrase = QLabel("—")
        self.phrase.setObjectName("migrationConfirmationPhrase")
        self.phrase.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.phrase.setStyleSheet(
            "font-family: Consolas, monospace; font-size: 13px; color: #173f70;"
        )
        confirm_layout.addWidget(self.phrase)
        self.phrase_input = QLineEdit()
        self.phrase_input.setObjectName("migrationConfirmationInput")
        self.phrase_input.setPlaceholderText("输入上方完整短语；其他输入均取消")
        self.phrase_input.setEnabled(False)
        self.phrase_input.textChanged.connect(self._sync_enabled)
        confirm_layout.addWidget(self.phrase_input)
        body_layout.addWidget(confirm_group)
        body_layout.addStretch(1)

        self.status = QLabel("尚未读取任何用户选择的来源。")
        self.status.setObjectName("migrationStatus")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.progress = QProgressBar()
        self.progress.setObjectName("migrationProgress")
        self.progress.setRange(0, 0)
        self.progress.hide()
        layout.addWidget(self.progress)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.preview_button = QPushButton("生成只读预览")
        self.preview_button.setObjectName("migrationPreviewButton")
        self.preview_button.clicked.connect(self._start_preview)
        self.cancel_button = QPushButton("取消预览")
        self.cancel_button.setObjectName("migrationCancelPreviewButton")
        self.cancel_button.clicked.connect(self._cancel_preview)
        self.confirm_button = QPushButton("开始迁移")
        self.confirm_button.setObjectName("migrationConfirmButton")
        self.confirm_button.setEnabled(False)
        self.confirm_button.clicked.connect(self._confirm)
        self.close_button = QPushButton("关闭")
        self.close_button.setObjectName("migrationCloseButton")
        self.close_button.clicked.connect(self.close)
        buttons.addWidget(self.preview_button)
        buttons.addWidget(self.cancel_button)
        buttons.addWidget(self.confirm_button)
        buttons.addWidget(self.close_button)
        layout.addLayout(buttons)
        self._sync_enabled()

    def _set_busy(self, operation: str):
        self.busy_operation = operation
        busy = bool(operation)
        self.progress.setVisible(busy)
        for widget in (self.select_button, self.preview_button, self.cancel_button,
                       self.confirm_button, self.close_button):
            widget.setEnabled(not busy)
        if not busy:
            self._sync_enabled()

    def _sync_enabled(self, *_args):
        if self.busy_operation:
            return
        has_preview = self.preview is not None
        self.preview_button.setEnabled(bool(self.source_path) and not has_preview)
        self.cancel_button.setEnabled(has_preview)
        self.consent.setEnabled(has_preview)
        self.phrase_input.setEnabled(has_preview)
        exact = has_preview and self.phrase_input.text() == f"迁移 {self.preview.token}"
        self.confirm_button.setEnabled(bool(exact and self.consent.isChecked()))

    def _select_source(self):
        selected = QFileDialog.getExistingDirectory(
            self, "选择旧版本机资料文件夹", self.source_path,
            QFileDialog.ShowDirsOnly | QFileDialog.DontResolveSymlinks,
        )
        if not selected:
            return
        self._cancel_preview()
        self.source_path = selected
        self.source_display.setText(selected)
        self.status.setText("已选择来源；尚未读取。点击“生成预览”继续。")
        self._sync_enabled()

    def _start_preview(self):
        if not self.source_path or self.preview is not None or self.busy_operation:
            return
        self.status.setText("正在检查你选择的来源及可迁移文件…")
        self._set_busy("preview")
        self.job = _Job(lambda: self.service.preview(Path(self.source_path)))
        self.job.signals.finished.connect(self._finish_preview)
        self._pool.start(self.job)

    @Slot(object)
    def _finish_preview(self, outcome):
        self.job = None
        self._set_busy("")
        if not outcome.get("ok"):
            self.status.setText(str(outcome.get("message", "无法安全完成这一步；来源保持不变。")))
            return
        self.preview = outcome["value"]
        self.assets.setPlainText("\n".join(self.preview.artifact_names) or "没有可迁移的文件")
        self.summary.setText(
            f"已识别 {len(self.preview.artifact_names)} 项文件，合计{_format_user_size(self.preview.total_bytes)}。"
        )
        self.notes.setText("\n".join(_display_migration_note(note) for note in self.preview.notes))
        self.phrase.setText(f"迁移 {self.preview.token}")
        self.status.setText("预览已完成。尚未写入新资料，也没有修改来源。")
        self.consent.setChecked(False)
        self.phrase_input.clear()
        self._sync_enabled()

    def _cancel_preview(self):
        if self.busy_operation:
            return
        if self.preview is not None:
            self.service.cancel(self.preview.token)
        self.preview = None
        self.assets.clear()
        self.summary.setText("选择文件夹后，先生成只读预览。")
        self.notes.clear()
        self.phrase.setText("—")
        self.phrase_input.clear()
        self.consent.setChecked(False)
        self.status.setText("已取消预览；来源与新资料均未改变。")
        self._sync_enabled()

    def _confirm(self):
        if (self.preview is None or not self.consent.isChecked()
                or self.phrase_input.text() != f"迁移 {self.preview.token}"):
            return
        answer = QMessageBox.question(
            self, "最后确认迁移",
            "现在将在尚不存在的新资料位置创建经核对的副本。\n"
            "旧版来源保持不变；已有新资料不会覆盖或合并。\n\n是否继续？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        token = self.preview.token
        self.status.setText("正在创建资料副本并核对完整性，请等待结果。")
        self._set_busy("confirm")
        self.job = _Job(lambda: self.service.confirm(token, user_confirmed=True))
        self.job.signals.finished.connect(self._finish_confirm)
        self._pool.start(self.job)

    @Slot(object)
    def _finish_confirm(self, outcome):
        self.job = None
        self._set_busy("")
        if not outcome.get("ok"):
            self.preview = None
            self.status.setText("迁移未能完成或结果待核对。来源资料未修改；请勿重复操作。")
            self._sync_enabled()
            return
        result = outcome["value"]
        self.preview = None
        self.phrase_input.clear()
        self.consent.setChecked(False)
        state = str(result.get("state", "unknown"))
        self.status.setText(_migration_result_label(state))
        if result.get("success"):
            self.summary.setText(_migration_result_label(state))
            self.assets.appendPlainText("\n请勿重复迁移；原始来源保持不变。")
        else:
            self.summary.setText(_migration_result_label(state))
        self._sync_enabled()

    def closeEvent(self, event):
        if self.busy_operation == "confirm":
            QMessageBox.information(
                self, "正在核对迁移结果", "正在完成资料写入与完整性核对，请等待结果返回后再关闭。",
            )
            event.ignore()
            return
        if self.busy_operation == "preview":
            QMessageBox.information(
                self, "正在检查来源", "只读预览正在检查所选来源，请等待结果返回后再关闭。",
            )
            event.ignore()
            return
        if self.preview is not None:
            self.service.cancel(self.preview.token)
            self.preview = None
        event.accept()


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("掌灯资料迁移")
    app.setOrganizationName("掌灯")
    app.setFont(QFont("Microsoft YaHei UI", 9))
    try:
        repository_root = _runtime_root()
        app_root = repository_root / "v2" / "app"
        source_root = repository_root / "src"
        for import_root in (app_root, source_root):
            if import_root.is_dir() and str(import_root) not in sys.path:
                sys.path.insert(0, str(import_root))
        from domain.deployment_lifecycle import DeploymentRejected, acquire_product_lease

        try:
            acquire_product_lease()
        except DeploymentRejected as exc:
            _LOG.warning("迁移向导部署保护拒绝启动：%s", exc)
            QMessageBox.critical(None, "无法安全启动迁移向导", str(exc))
            return 2
        from domain.data_migration import ProfileMigrationService
        local_app_data = os.environ.get("LOCALAPPDATA", "")
        service = ProfileMigrationService(local_app_data, repository_root)
    except Exception as exc:
        QMessageBox.critical(
            None, "无法启动迁移向导",
            "迁移向导无法安全启动；没有读取或修改资料。",
        )
        _LOG.exception("资料迁移向导启动失败 (%s)", type(exc).__name__)
        return 2
    dialog = MigrationDialog(service)
    icon_path = repository_root / "src" / "super_brain" / "assets" / "zhangdeng" / "ico" / "zhangdeng_windows_adaptive_dark.ico"
    if icon_path.is_file():
        dialog.setWindowIcon(QIcon(str(icon_path)))
    dialog.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
