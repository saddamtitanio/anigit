"""C1 Changes View (P0), C2 Commit Box (P0), and C3 Unsaved-work Warning (P2)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from anigit_gui.fake_backend import FakeBackend
from anigit_gui.core.theme import format_change_chip, tag_badge_style
from anigit_gui.dialogs.error_dialog import show_error_dialog
from anigit_gui.core.workers import TaskRunner


class CommitPanel(QWidget):
    """Right-hand (or stacked when narrow) Changes & Commit panel."""

    commit_created = Signal(dict)

    def __init__(
        self,
        backend: FakeBackend,
        runner: TaskRunner,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.backend = backend
        self.runner = runner

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        # Header
        hdr = QHBoxLayout()
        lbl = QLabel("Changes")
        lbl.setObjectName("SectionTitle")
        hdr.addWidget(lbl)
        hdr.addStretch(1)
        self.lbl_count = QLabel("0 layers")
        self.lbl_count.setObjectName("MutedText")
        hdr.addWidget(self.lbl_count)
        layout.addLayout(hdr)

        # C3 Unsaved-work notice (single compact strip, no nested boxes)
        self.unsaved_frame = QFrame()
        self.unsaved_frame.setObjectName("InlineNotice")
        uf_l = QVBoxLayout(self.unsaved_frame)
        uf_l.setContentsMargins(6, 8, 6, 8)
        uf_l.setSpacing(6)
        self.lbl_unsaved = QLabel("Save in Krita (Ctrl+S) before committing.")
        self.lbl_unsaved.setStyleSheet("color: #e5b24c;")
        self.lbl_unsaved.setWordWrap(True)
        uf_l.addWidget(self.lbl_unsaved)

        uf_btns = QHBoxLayout()
        uf_btns.setSpacing(6)
        btn_refresh = QPushButton("Recheck .kra")
        btn_refresh.setObjectName("SubtleButton")
        btn_refresh.clicked.connect(self.refresh_changes)
        uf_btns.addWidget(btn_refresh)
        btn_dismiss = QPushButton("Dismiss")
        btn_dismiss.setObjectName("SubtleButton")
        btn_dismiss.clicked.connect(self._dismiss_unsaved)
        uf_btns.addWidget(btn_dismiss)
        uf_btns.addStretch(1)
        uf_l.addLayout(uf_btns)
        layout.addWidget(self.unsaved_frame)

        # C1 Changed layers list (flat hairline rows, layer name first)
        self.layers_container = QVBoxLayout()
        self.layers_container.setSpacing(0)
        layout.addLayout(self.layers_container)

        # Default layer-name hint (quiet muted caption, no callout box)
        self.lbl_default_tip = QLabel("")
        self.lbl_default_tip.setObjectName("MutedText")
        self.lbl_default_tip.setWordWrap(True)
        self.lbl_default_tip.setVisible(False)
        layout.addWidget(self.lbl_default_tip)

        # C2 Commit box (optional note)
        lbl_note = QLabel("Note (optional)")
        lbl_note.setObjectName("SubTitle")
        lbl_note.setWordWrap(True)
        layout.addWidget(lbl_note)

        self.edit_note = QPlainTextEdit()
        self.edit_note.setPlaceholderText("What did you change? (e.g. Adjusted hair colour, cleaned shading...)")
        self.edit_note.setAccessibleName("Commit note, optional")
        self.edit_note.setMinimumHeight(76)
        self.edit_note.setMaximumHeight(120)
        layout.addWidget(self.edit_note)

        # Commit button + shortcut (Ctrl+Enter)
        self.btn_commit = QPushButton("Commit version (Ctrl+Enter)")
        self.btn_commit.setObjectName("PrimaryButton")
        self.btn_commit.clicked.connect(self._do_commit)
        layout.addWidget(self.btn_commit)

        self.btn_sim_edit = QPushButton("Check Krita file for changes")
        self.btn_sim_edit.setToolTip("Re-read the saved .kra file to check for new layer changes")
        self.btn_sim_edit.clicked.connect(self._simulate_edit)
        self.btn_sim_edit.setVisible(False)
        layout.addWidget(self.btn_sim_edit)

        self.lbl_feedback = QLabel("")
        self.lbl_feedback.setWordWrap(True)
        self.lbl_feedback.setVisible(False)
        layout.addWidget(self.lbl_feedback)

        layout.addStretch(1)
        scroll.setWidget(body)
        outer.addWidget(scroll)

        # Keyboard shortcut Ctrl+Return / Ctrl+Enter to commit (K4, C2)
        self._sc_commit = QShortcut(QKeySequence("Ctrl+Return"), self)
        self._sc_commit.activated.connect(self._do_commit)
        self._sc_commit2 = QShortcut(QKeySequence("Ctrl+Enter"), self)
        self._sc_commit2.activated.connect(self._do_commit)

        self.render_changes(self.backend.pending_changes)

    def _dismiss_unsaved(self) -> None:
        self.backend.unsaved_krita_warning = False
        self.unsaved_frame.setVisible(False)

    def refresh_changes(self) -> None:
        self.runner.run(
            self.backend.get_pending_changes,
            label="Checking Krita file for changes...",
            on_success=self.render_changes,
            on_error=lambda exc: show_error_dialog(self, exc, on_retry=self.refresh_changes),
        )

    def render_changes(self, changes: list[dict]) -> None:
        self.unsaved_frame.setVisible(self.backend.unsaved_krita_warning)

        while self.layers_container.count():
            item = self.layers_container.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        self.lbl_count.setText(f"{len(changes)} layer(s) since last commit")

        if not changes:
            empty = QLabel("No uncommitted layer changes detected since the last commit.")
            empty.setObjectName("MutedText")
            empty.setWordWrap(True)
            self.layers_container.addWidget(empty)
            self.lbl_default_tip.setVisible(False)
            self.btn_sim_edit.setVisible(True)
            return

        self.btn_sim_edit.setVisible(False)
        default_names = []
        for ch in changes:
            row_card = QFrame()
            row_card.setObjectName("LayerRow")
            rl = QHBoxLayout(row_card)
            rl.setContentsMargins(4, 7, 4, 7)
            rl.setSpacing(10)

            name_lbl = QLabel(ch["name"])
            name_lbl.setWordWrap(True)
            rl.addWidget(name_lbl, 1)

            badge = QLabel(format_change_chip(ch["change"]))
            badge.setStyleSheet(tag_badge_style(ch["change"], self.backend.text_scale))
            badge.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            rl.addWidget(badge, 0, Qt.AlignRight | Qt.AlignVCenter)
            self.layers_container.addWidget(row_card)

            if ch["name"].startswith("Layer "):
                default_names.append(ch["name"])

        if default_names:
            self.lbl_default_tip.setText(
                f"{', '.join(default_names)} use default names — renaming layers in Krita helps search."
            )
            self.lbl_default_tip.setVisible(True)
        else:
            self.lbl_default_tip.setVisible(False)

    def _simulate_edit(self) -> None:
        changes = self.backend.simulate_new_krita_edit()
        self.render_changes(changes)
        self.lbl_feedback.setObjectName("InfoBox")
        self.lbl_feedback.setText("Detected 4 newly saved layer changes from Krita.")
        self.lbl_feedback.style().unpolish(self.lbl_feedback)
        self.lbl_feedback.style().polish(self.lbl_feedback)
        self.lbl_feedback.setVisible(True)

    def _do_commit(self) -> None:
        note = self.edit_note.toPlainText().strip()
        self.btn_commit.setEnabled(False)
        self.lbl_feedback.setVisible(False)

        self.runner.run(
            self.backend.create_commit,
            note,
            label="Committing version...",
            on_success=self._on_commit_success,
            on_error=self._on_commit_error,
        )

    def _on_commit_success(self, commit: dict) -> None:
        self.btn_commit.setEnabled(True)
        self.edit_note.clear()
        self.render_changes(self.backend.pending_changes)
        note_desc = f'"{commit["note"]}"' if commit["note"] else "(empty note)"
        self.lbl_feedback.setObjectName("SuccessBox")
        self.lbl_feedback.setText(f"Saved as {commit['id']} on {commit['branch']} — {note_desc}.")
        self.lbl_feedback.style().unpolish(self.lbl_feedback)
        self.lbl_feedback.style().polish(self.lbl_feedback)
        self.lbl_feedback.setVisible(True)
        self.commit_created.emit(commit)

    def _on_commit_error(self, exc: Exception) -> None:
        self.btn_commit.setEnabled(True)
        show_error_dialog(self, exc, on_retry=self._do_commit)
