"""A2 — Open Project Screen (P0)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from anigit_gui.fake_backend import FakeBackend
from anigit_gui.dialogs.error_dialog import show_error_dialog
from anigit_gui.core.workers import TaskRunner


class OpenProjectDialog(QDialog):
    def __init__(
        self,
        backend: FakeBackend,
        runner: TaskRunner,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.backend = backend
        self.runner = runner
        self.selected_action: str | None = None  # "new" | "clone" | "relink" | None
        self.setWindowTitle("Open project — Backtrack")
        self.setMinimumSize(500, 420)

        root = QVBoxLayout(self)
        root.setSpacing(12)
        root.setContentsMargins(20, 20, 20, 20)

        header = QHBoxLayout()
        title = QLabel("Open project")
        title.setObjectName("PageTitle")
        header.addWidget(title)
        header.addStretch(1)

        btn_choose = QPushButton("Choose folder...")
        btn_choose.clicked.connect(self._choose_folder)
        header.addWidget(btn_choose)
        root.addLayout(header)

        lbl_recent = QLabel("Recent projects")
        lbl_recent.setObjectName("SectionTitle")
        root.addWidget(lbl_recent)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        self.list_layout = QVBoxLayout(container)
        self.list_layout.setSpacing(8)
        self.list_layout.setContentsMargins(0, 0, 0, 0)

        for proj in backend.recent_projects:
            card = QFrame()
            card.setObjectName("Card")
            cl = QHBoxLayout(card)
            cl.setContentsMargins(12, 10, 12, 10)

            info = QVBoxLayout()
            lbl_name = QLabel(f"{proj['name']}  ({proj['kra_file']})")
            lbl_name.setObjectName("SubTitle")
            lbl_name.setWordWrap(True)
            info.addWidget(lbl_name)

            lbl_path = QLabel(f"{proj['folder']}  ·  {proj['last_opened']} · {proj.get('branch', 'main')}")
            lbl_path.setObjectName("MutedText")
            lbl_path.setWordWrap(True)
            info.addWidget(lbl_path)
            cl.addLayout(info, 1)

            btn_open = QPushButton("Open")
            btn_open.setObjectName("PrimaryButton")
            folder_path = proj["folder"]
            btn_open.clicked.connect(lambda _checked=False, f=folder_path: self._open_folder(f))
            cl.addWidget(btn_open)
            self.list_layout.addWidget(card)

        self.list_layout.addStretch(1)
        scroll.setWidget(container)
        root.addWidget(scroll, 1)

        self.progress = QProgressBar()
        self.progress.setVisible(False)
        root.addWidget(self.progress)

        hint = QLabel("Folder has no project yet? Create a new project or clone one from your team server.")
        hint.setObjectName("MutedText")
        hint.setWordWrap(True)
        root.addWidget(hint)

        footer = QHBoxLayout()
        btn_new = QPushButton("New project...")
        btn_new.clicked.connect(lambda: self._switch_action("new"))
        footer.addWidget(btn_new)

        btn_clone = QPushButton("Clone from server...")
        btn_clone.clicked.connect(lambda: self._switch_action("clone"))
        footer.addWidget(btn_clone)

        btn_relink = QPushButton("Relink missing .kra...")
        btn_relink.clicked.connect(lambda: self._switch_action("relink"))
        footer.addWidget(btn_relink)

        footer.addStretch(1)
        btn_close = QPushButton("Close")
        btn_close.clicked.connect(self.reject)
        footer.addWidget(btn_close)
        root.addLayout(footer)

    def _switch_action(self, action: str) -> None:
        self.selected_action = action
        self.reject()

    def _choose_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choose Backtrack project folder")
        if folder:
            self._open_folder(folder)

    def _open_folder(self, folder: str) -> None:
        self.progress.setVisible(True)
        self.progress.setValue(10)
        self.runner.run(
            self.backend.open_project,
            folder,
            label="Opening project...",
            on_progress=lambda pct, _m: self.progress.setValue(pct),
            on_success=lambda _res: self.accept(),
            on_error=lambda exc: self._on_error(exc, folder),
        )

    def _on_error(self, exc: Exception, folder: str) -> None:
        self.progress.setVisible(False)
        show_error_dialog(self, exc, on_retry=lambda: self._open_folder(folder))
