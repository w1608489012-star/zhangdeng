"""Explicit desktop wizard for the existing offline V1-to-V2 migration.

The wizard never discovers a source directory automatically. It reuses the
same ProfileMigrationService and one-time confirmation contract as the CLI.
"""
from __future__ import annotations

import os
from pathlib import Path
import sys

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot, Qt
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QFileDialog, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QPlainTextEdit,
    QProgressBar, QScrollArea, QVBoxLayout, QWidget,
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
            self.signals.finished.emit({
                "ok": False,
                "message": str(exc) if exc.__class__.__name__ == "MigrationError"
                    else "所选来源无法安全预览；没有修改资料。",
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

        self.setWindowTitle("掌灯 · 旧版资料迁移")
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

        title = QLabel("将旧版资料带入掌灯 V2")
        title.setStyleSheet("font-size: 20px; font-weight: 650; color: #172b45;")
        layout.addWidget(title)
        intro = QLabel(
            "迁移只读取你明确选择的本机资料，并在尚不存在的 V2 资料区创建副本。"
            "不会修改旧版来源，也不会覆盖或合并已有的 V2 资料。"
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
            "我确认已核对来源，并理解迁移会新建 V2 资料副本；不会修改旧版来源。"
        )
        self.consent.setObjectName("migrationExplicitConsent")
        self.consent.setEnabled(False)
        self.consent.toggled.connect(self._sync_enabled)
        confirm_layout.addWidget(self.consent)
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
        self.status.setText("来源已选择；尚未读取。点击“生成只读预览”继续。")
        self._sync_enabled()

    def _start_preview(self):
        if not self.source_path or self.preview is not None or self.busy_operation:
            return
        self.status.setText("正在检查用户选择的来源和允许迁移的文件清单…")
        self._set_busy("preview")
        self.job = _Job(lambda: self.service.preview(Path(self.source_path)))
        self.job.signals.finished.connect(self._finish_preview)
        self._pool.start(self.job)

    @Slot(object)
    def _finish_preview(self, outcome):
        self.job = None
        self._set_busy("")
        if not outcome.get("ok"):
            self.status.setText(str(outcome.get("message", "来源无法安全预览。")))
            return
        self.preview = outcome["value"]
        self.assets.setPlainText("\n".join(self.preview.artifact_names) or "没有可迁移的文件")
        self.summary.setText(
            f"V1 数据结构版本：{self.preview.schema_version}；"
            f"待复制资产：{len(self.preview.artifact_names)} 项，"
            f"合计 {self.preview.total_bytes:,} 字节。"
        )
        self.notes.setText("\n".join(self.preview.notes))
        self.phrase.setText(f"迁移 {self.preview.token}")
        self.status.setText("只读预览完成。尚未写入 V2 资料区，也没有修改来源。")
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
        self.status.setText("已取消预览；来源与 V2 资料区均未改变。")
        self._sync_enabled()

    def _confirm(self):
        if (self.preview is None or not self.consent.isChecked()
                or self.phrase_input.text() != f"迁移 {self.preview.token}"):
            return
        answer = QMessageBox.question(
            self, "最后确认迁移",
            "现在将在不存在的 V2 资料区创建经复核的副本。\n"
            "旧版来源保持不变；已有 V2 资料不会覆盖或合并。\n\n是否继续？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        token = self.preview.token
        self.status.setText("正在创建并独立核验 V2 资料副本…请等待结果。")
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
            self.status.setText(str(outcome.get("message", "迁移结果无法确认。")))
            self._sync_enabled()
            return
        result = outcome["value"]
        self.preview = None
        self.phrase_input.clear()
        self.consent.setChecked(False)
        self.status.setText(str(result.get("message", "迁移结果需要核对。")))
        if result.get("success"):
            self.summary.setText("迁移结果：" + str(result.get("state", "unknown")))
            self.assets.appendPlainText("\n迁移结果已由既有服务返回；不会自动重复迁移。")
        else:
            self.summary.setText("没有确认迁移成功；请按状态说明处理，不会自动重试。")
        self._sync_enabled()

    def closeEvent(self, event):
        if self.busy_operation == "confirm":
            QMessageBox.information(
                self, "正在核验迁移结果", "迁移服务正在完成事务和回读核验，请等待状态返回后再关闭。",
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
        from domain.data_migration import ProfileMigrationService
        local_app_data = os.environ.get("LOCALAPPDATA", "")
        service = ProfileMigrationService(local_app_data, repository_root)
    except Exception as exc:
        QMessageBox.critical(
            None, "无法启动迁移向导",
            str(exc) if exc.__class__.__name__ == "MigrationError"
                else "迁移组件无法安全启动；没有读取或修改资料。",
        )
        return 2
    dialog = MigrationDialog(service)
    icon_path = repository_root / "src" / "super_brain" / "assets" / "zhangdeng" / "ico" / "zhangdeng_windows_adaptive_dark.ico"
    if icon_path.is_file():
        dialog.setWindowIcon(QIcon(str(icon_path)))
    dialog.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
