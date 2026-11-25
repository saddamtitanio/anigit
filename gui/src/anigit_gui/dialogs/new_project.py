"""A1 — New Project Screen (P0)."""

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


class NewProjectDialog(QDialog):
    def __init__(
        self,
        backend: FakeBackend,
        runner: TaskRunner,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.backend = backend
        self.runner = runner
        self.setWindowTitle("New project — Backtrack")
        self.setMinimumWidth(460)

        root = QVBoxLayout(self)
        root.setSpacing(12)
        root.setContentsMargins(20, 20, 20, 20)

        title = QLabel("New project")
        title.setObjectName("PageTitle")
        root.addWidget(title)

        sub = QLabel("Choose the Krita (.kra) file you are animating. Backtrack will create a .backtrack folder next to it.")
        sub.setObjectName("MutedText")
        sub.setWordWrap(True)
        root.addWidget(sub)

        # Krita file picker
        lbl_kra = QLabel("Krita file (.kra)")
        lbl_kra.setObjectName("SubTitle")
        root.addWidget(lbl_kra)

        file_row = QHBoxLayout()
        self.edit_kra = QLineEdit()
        self.edit_kra.setPlaceholderText("e.g. D:/Animations/scene02.kra")
        self.edit_kra.setAccessibleName("Krita file path")
        self.edit_kra.textChanged.connect(self._check_existing)
        file_row.addWidget(self.edit_kra, 1)

        btn_browse = QPushButton("Browse...")
        btn_browse.clicked.connect(self._browse_file)
        file_row.addWidget(btn_browse)
        root.addLayout(file_row)

        # Author name
        lbl_author = QLabel("Your author name")
        lbl_author.setObjectName("SubTitle")
        root.addWidget(lbl_author)

        self.edit_author = QLineEdit(backend.author_name)
        self.edit_author.setPlaceholderText("Your name (e.g. Bob Ross)")
        self.edit_author.setAccessibleName("Author name")
        root.addWidget(self.edit_author)

        # Existing project status / warning
        self.lbl_status = QLabel("No project here yet. A .backtrack folder will be created next to your .kra file.")
        self.lbl_status.setObjectName("InfoBox")
        self.lbl_status.setWordWrap(True)
        root.addWidget(self.lbl_status)

        # Progress bar
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        root.addWidget(self.progress)

        # Buttons
        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(btn_cancel)

        self.btn_create = QPushButton("Create project")
        self.btn_create.setObjectName("PrimaryButton")
        self.btn_create.clicked.connect(self._create_project)
        btn_row.addWidget(self.btn_create)
        root.addLayout(btn_row)

    def _browse_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Krita animation file", "", "Krita files (*.kra);;All files (*.*)"
        )
        if path:
            self.edit_kra.setText(path)

    def _check_existing(self, text: str) -> None:
        if not text.strip():
            self.lbl_status.setObjectName("InfoBox")
            self.lbl_status.setText("No project here yet. A .backtrack folder will be created next to your .kra file.")
        elif self.backend.check_folder_has_project(text):
            self.lbl_status.setObjectName("WarningBox")
            self.lbl_status.setText(
                "Warning: This folder already has a Backtrack project. "
                "Use Open project instead, or choose a different folder so you do not start a second history."
            )
        else:
            self.lbl_status.setObjectName("SuccessBox")
            self.lbl_status.setText("Ready: No existing Backtrack project found in this folder.")
        self.lbl_status.style().unpolish(self.lbl_status)
        self.lbl_status.style().polish(self.lbl_status)

    def _create_project(self) -> None:
        kra = self.edit_kra.text().strip() or "mochi-cat-scene02.kra"
        author = self.edit_author.text().strip() or self.backend.author_name
        self.progress.setVisible(True)
        self.progress.setValue(10)
        self.btn_create.setEnabled(False)

        self.runner.run(
            self.backend.create_project,
            kra,
            author,
            label="Creating project...",
            on_progress=lambda pct, _msg: self.progress.setValue(pct),
            on_success=lambda _res: self.accept(),
            on_error=self._on_error,
        )

    def _on_error(self, exc: Exception) -> None:
        self.progress.setVisible(False)
        self.btn_create.setEnabled(True)
        show_error_dialog(self, exc, on_retry=self._create_project)
