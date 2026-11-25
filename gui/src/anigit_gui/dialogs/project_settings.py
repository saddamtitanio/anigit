"""A4 — Project Settings Screen (P1), linking to A5 Ignore Rules, A6 Relink, and H4 Offline AI."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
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
from anigit_gui.dialogs.ignore_rules import IgnoreRulesDialog
from anigit_gui.dialogs.relink import RelinkDialog
from anigit_gui.dialogs.error_dialog import show_error_dialog
from anigit_gui.core.workers import TaskRunner


class ProjectSettingsDialog(QDialog):
    settings_applied = Signal(int)  # emits new text_scale

    def __init__(
        self,
        backend: FakeBackend,
        runner: TaskRunner,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.backend = backend
        self.runner = runner
        self.setWindowTitle("Project settings — Backtrack")
        self.setMinimumWidth(500)

        cfg = backend.get_project_settings()
        root = QVBoxLayout(self)
        root.setSpacing(10)
        root.setContentsMargins(20, 20, 20, 20)

        title = QLabel("Project settings")
        title.setObjectName("PageTitle")
        root.addWidget(title)

        # Folder path
        root.addWidget(QLabel("Project folder"))
        f_row = QHBoxLayout()
        self.edit_folder = QLineEdit(cfg["folder"])
        f_row.addWidget(self.edit_folder, 1)
        btn_folder = QPushButton("Browse...")
        btn_folder.clicked.connect(self._browse_folder)
        f_row.addWidget(btn_folder)
        root.addLayout(f_row)

        # Author name
        root.addWidget(QLabel("Author name"))
        self.edit_author = QLineEdit(cfg["author_name"])
        root.addWidget(self.edit_author)

        # Server address
        root.addWidget(QLabel("Team server address"))
        self.edit_server = QLineEdit(cfg["server_url"])
        root.addWidget(self.edit_server)

        # Signed-in account
        root.addWidget(QLabel("Signed-in account"))
        acct_row = QHBoxLayout()
        acct_text = (
            f"Connected as {cfg['username']}"
            if cfg["signed_in"]
            else "Not signed in (local history still works)"
        )
        self.lbl_acct = QLabel(acct_text)
        self.lbl_acct.setObjectName("SuccessBox" if cfg["signed_in"] else "MutedText")
        acct_row.addWidget(self.lbl_acct, 1)
        if cfg["signed_in"]:
            btn_out = QPushButton("Sign out")
            btn_out.clicked.connect(self._sign_out)
            acct_row.addWidget(btn_out)
        root.addLayout(acct_row)

        # Text size (K2: scales to 200%)
        root.addWidget(QLabel("Text size (Accessibility — scales up to 200%)"))
        self.combo_scale = QComboBox()
        for pct in (100, 125, 150, 175, 200):
            self.combo_scale.addItem(f"{pct}%", pct)
        idx = self.combo_scale.findData(cfg["text_scale"])
        if idx >= 0:
            self.combo_scale.setCurrentIndex(idx)
        root.addWidget(self.combo_scale)

        # H4 Offline AI model setting
        root.addWidget(QLabel("Local AI search model (runs on this computer — H4)"))
        ai_row = QHBoxLayout()
        self.combo_ai = QComboBox()
        self.combo_ai.addItems([
            "all-MiniLM-L6-v2 (Local, 85 MB)",
            "paraphrase-multilingual-MiniLM (Local EN/ID, 120 MB)",
        ])
        self.combo_ai.setCurrentText(cfg["local_ai_model"])
        ai_row.addWidget(self.combo_ai, 1)
        lbl_ready = QLabel("Ready (offline)")
        lbl_ready.setObjectName("SuccessBox")
        ai_row.addWidget(lbl_ready)
        root.addLayout(ai_row)

        # Links to A5 Ignore rules & A6 Relink
        tools_row = QHBoxLayout()
        btn_ignore = QPushButton(f"Edit ignore rules ({len(cfg['ignore_rules'])})...")
        btn_ignore.clicked.connect(self._open_ignore_rules)
        tools_row.addWidget(btn_ignore)

        btn_relink = QPushButton("Relink missing .kra...")
        btn_relink.clicked.connect(self._open_relink)
        tools_row.addWidget(btn_relink)
        tools_row.addStretch(1)
        root.addLayout(tools_row)

        # Save / Cancel
        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(btn_cancel)

        self.btn_save = QPushButton("Save settings")
        self.btn_save.setObjectName("PrimaryButton")
        self.btn_save.clicked.connect(self._save)
        btn_row.addWidget(self.btn_save)
        root.addLayout(btn_row)

    def _browse_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choose project folder")
        if folder:
            self.edit_folder.setText(folder)

    def _sign_out(self) -> None:
        self.backend.sign_out()
        self.lbl_acct.setText("Not signed in (local history still works)")
        self.lbl_acct.setObjectName("MutedText")

    def _open_ignore_rules(self) -> None:
        dlg = IgnoreRulesDialog(self.backend, self.runner, self)
        dlg.exec()

    def _open_relink(self) -> None:
        dlg = RelinkDialog(self.backend, self.runner, self)
        dlg.exec()

    def _save(self) -> None:
        scale = int(self.combo_scale.currentData() or 100)
        self.backend.local_ai_model = self.combo_ai.currentText()
        self.btn_save.setEnabled(False)
        self.runner.run(
            self.backend.update_project_settings,
            self.edit_folder.text(),
            self.edit_author.text(),
            self.edit_server.text(),
            scale,
            label="Saving settings...",
            on_success=lambda _res: self._done(scale),
            on_error=self._on_error,
        )

    def _done(self, scale: int) -> None:
        self.settings_applied.emit(scale)
        self.accept()

    def _on_error(self, exc: Exception) -> None:
        self.btn_save.setEnabled(True)
        show_error_dialog(self, exc, on_retry=self._save)
