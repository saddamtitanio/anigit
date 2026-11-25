"""A6 — Relink Missing .kra Screen (P2)."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from anigit_gui.fake_backend import FakeBackend
from anigit_gui.dialogs.error_dialog import show_error_dialog
from anigit_gui.core.workers import TaskRunner


class RelinkDialog(QDialog):
    def __init__(
        self,
        backend: FakeBackend,
        runner: TaskRunner,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.backend = backend
        self.runner = runner
        self.setWindowTitle("Relink missing Krita file — Backtrack")
        self.setMinimumWidth(460)

        root = QVBoxLayout(self)
        root.setSpacing(12)
        root.setContentsMargins(20, 20, 20, 20)

        title = QLabel("Can't find your Krita file")
        title.setObjectName("PageTitle")
        root.addWidget(title)

        msg = QLabel(
            f"Backtrack expected '{backend.kra_file}' in {backend.project_folder}, "
            "but it may have been moved or renamed. Locate the .kra file below so your history stays connected."
        )
        msg.setObjectName("WarningBox")
        msg.setWordWrap(True)
        root.addWidget(msg)

        row = QHBoxLayout()
        self.edit_path = QLineEdit(f"{backend.project_folder}/{backend.kra_file}")
        row.addWidget(self.edit_path, 1)
        btn_browse = QPushButton("Locate .kra...")
        btn_browse.clicked.connect(self._browse)
        row.addWidget(btn_browse)
        root.addLayout(row)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(btn_cancel)

        self.btn_ok = QPushButton("Relink file")
        self.btn_ok.setObjectName("PrimaryButton")
        self.btn_ok.clicked.connect(self._relink)
        btn_row.addWidget(self.btn_ok)
        root.addLayout(btn_row)

    def _browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Locate Krita file", "", "Krita files (*.kra);;All files (*.*)")
        if path:
            self.edit_path.setText(path)

    def _relink(self) -> None:
        self.btn_ok.setEnabled(False)
        self.runner.run(
            self.backend.relink_kra,
            self.edit_path.text(),
            label="Relinking .kra file...",
            on_success=lambda _r: self.accept(),
            on_error=self._on_error,
        )

    def _on_error(self, exc: Exception) -> None:
        self.btn_ok.setEnabled(True)
        show_error_dialog(self, exc, on_retry=self._relink)
