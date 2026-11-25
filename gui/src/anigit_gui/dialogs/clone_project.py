"""A3 — Clone Project Screen (P1)."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from anigit_gui.fake_backend import FakeBackend
from anigit_gui.dialogs.error_dialog import show_error_dialog
from anigit_gui.core.workers import TaskRunner


class CloneProjectDialog(QDialog):
    def __init__(
        self,
        backend: FakeBackend,
        runner: TaskRunner,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.backend = backend
        self.runner = runner
        self.setWindowTitle("Clone a project — Backtrack")
        self.setMinimumWidth(480)

        root = QVBoxLayout(self)
        root.setSpacing(10)
        root.setContentsMargins(20, 20, 20, 20)

        title = QLabel("Clone a project")
        title.setObjectName("PageTitle")
        root.addWidget(title)

        sub = QLabel("Download a team project from the server to this computer.")
        sub.setObjectName("MutedText")
        sub.setWordWrap(True)
        root.addWidget(sub)

        root.addWidget(QLabel("Project server address"))
        self.edit_url = QLineEdit(backend.team.get("server_url", "https://studio-server.local/mochi-cat-walk"))
        self.edit_url.setAccessibleName("Project server address")
        root.addWidget(self.edit_url)

        creds = QHBoxLayout()
        u_col = QVBoxLayout()
        u_col.addWidget(QLabel("Username"))
        self.edit_user = QLineEdit(backend.team.get("username", "bob.ross"))
        u_col.addWidget(self.edit_user)
        creds.addLayout(u_col)

        p_col = QVBoxLayout()
        p_col.addWidget(QLabel("Password"))
        self.edit_pass = QLineEdit("••••••••")
        self.edit_pass.setEchoMode(QLineEdit.Password)
        p_col.addWidget(self.edit_pass)
        creds.addLayout(p_col)
        root.addLayout(creds)

        root.addWidget(QLabel("Save into folder"))
        folder_row = QHBoxLayout()
        self.edit_folder = QLineEdit(backend.project_folder)
        folder_row.addWidget(self.edit_folder, 1)
        btn_browse = QPushButton("Browse...")
        btn_browse.clicked.connect(self._browse)
        folder_row.addWidget(btn_browse)
        root.addLayout(folder_row)

        self.lbl_prog = QLabel("")
        self.lbl_prog.setObjectName("MutedText")
        self.lbl_prog.setVisible(False)
        root.addWidget(self.lbl_prog)

        self.progress = QProgressBar()
        self.progress.setVisible(False)
        root.addWidget(self.progress)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(btn_cancel)

        self.btn_clone = QPushButton("Clone project")
        self.btn_clone.setObjectName("PrimaryButton")
        self.btn_clone.clicked.connect(self._start_clone)
        btn_row.addWidget(self.btn_clone)
        root.addLayout(btn_row)

    def _browse(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choose folder to save cloned project")
        if folder:
            self.edit_folder.setText(folder)

    def _start_clone(self) -> None:
        self.progress.setVisible(True)
        self.lbl_prog.setVisible(True)
        self.lbl_prog.setText("Downloading versions (0 MB of 29 MB)...")
        self.progress.setValue(5)
        self.btn_clone.setEnabled(False)

        def _on_prog(pct: int, msg: str) -> None:
            self.progress.setValue(pct)
            mb = int(round(29 * pct / 100.0))
            self.lbl_prog.setText(f"{msg} ({mb} MB of 29 MB)")

        self.runner.run(
            self.backend.clone_project,
            self.edit_url.text(),
            self.edit_user.text(),
            self.edit_pass.text(),
            self.edit_folder.text(),
            label="Cloning project...",
            on_progress=_on_prog,
            on_success=lambda _res: self.accept(),
            on_error=self._on_error,
        )

    def _on_error(self, exc: Exception) -> None:
        self.progress.setVisible(False)
        self.lbl_prog.setVisible(False)
        self.btn_clone.setEnabled(True)
        show_error_dialog(self, exc, on_retry=self._start_clone)
