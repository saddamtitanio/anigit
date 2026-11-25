"""F1 Restore Button & Confirmation (P0), F2 Damaged-Version Message (P0), F3 Open in Krita (P2)."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from anigit_gui.core.art_generator import render_commit_pixmap
from anigit_gui.fake_backend import FakeBackend
from anigit_gui.dialogs.error_dialog import show_error_dialog
from anigit_gui.core.workers import TaskRunner


class RestoreConfirmDialog(QDialog):
    """F1 Confirmation Dialog — explains output path & that current version stays in history."""

    def __init__(
        self,
        backend: FakeBackend,
        runner: TaskRunner,
        commit: dict,
        parent: Optional[QWidget] = None,
        on_check_project: Optional[Callable[[], None]] = None,
    ) -> None:
        super().__init__(parent)
        self.backend = backend
        self.runner = runner
        self.commit = commit
        self.on_check_project = on_check_project
        self.restored_result: Optional[dict] = None

        self.setWindowTitle("Restore this version? — Backtrack")
        self.setMinimumWidth(480)

        root = QVBoxLayout(self)
        root.setSpacing(12)
        root.setContentsMargins(20, 20, 20, 20)

        title = QLabel("Restore this version?")
        title.setObjectName("PageTitle")
        root.addWidget(title)

        note = commit.get("note") or "No note"
        desc = QLabel(
            f'"{note}" ({commit["id"]}, {commit["timestamp"]} by {commit["author"]}) '
            "will be written as a new .kra file next to your current file. "
            "The file open in Krita is not touched."
        )
        desc.setWordWrap(True)
        root.addWidget(desc)

        stem = Path(backend.kra_file).stem
        out_path = str(Path(backend.project_folder) / f"{stem} (from {commit['id']}).kra")

        lbl_out_hdr = QLabel("New file to be created:")
        lbl_out_hdr.setObjectName("SubTitle")
        root.addWidget(lbl_out_hdr)

        lbl_out = QLabel(out_path)
        lbl_out.setObjectName("InfoBox")
        lbl_out.setWordWrap(True)
        root.addWidget(lbl_out)

        safe_note = QLabel("Your current version stays in history. Nothing is overwritten or deleted.")
        safe_note.setObjectName("SuccessBox")
        safe_note.setWordWrap(True)
        root.addWidget(safe_note)

        self.progress = QProgressBar()
        self.progress.setVisible(False)
        root.addWidget(self.progress)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(btn_cancel)

        self.btn_restore = QPushButton("Restore")
        self.btn_restore.setObjectName("PrimaryButton")
        self.btn_restore.clicked.connect(lambda: self._run_restore(self.commit["id"]))
        btn_row.addWidget(self.btn_restore)
        root.addLayout(btn_row)

    def _run_restore(self, commit_id: str) -> None:
        self.progress.setVisible(True)
        self.progress.setValue(10)
        self.btn_restore.setEnabled(False)

        self.runner.run(
            self.backend.restore_commit,
            commit_id,
            label=f"Restoring {commit_id}...",
            on_progress=lambda pct, _m: self.progress.setValue(pct),
            on_success=self._on_success,
            on_error=lambda exc: self._on_error(exc, commit_id),
        )

    def _on_success(self, res: dict) -> None:
        self.restored_result = res
        self.accept()

    def _on_error(self, exc: Exception, commit_id: str) -> None:
        self.progress.setVisible(False)
        self.btn_restore.setEnabled(True)
        show_error_dialog(
            self,
            exc,
            on_retry=lambda: self._run_restore(commit_id),
            on_check_project=self.on_check_project,
            on_use_nearest=lambda nid: self._run_restore(nid),
        )


class RestoreScreen(QWidget):
    """Dedicated Restore screen (5th item in K3 nav order: Timeline -> Compare -> Search -> Branch -> Restore)."""

    check_project_requested = Signal()

    def __init__(
        self,
        backend: FakeBackend,
        runner: TaskRunner,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.backend = backend
        self.runner = runner
        self._last_output_path: Optional[str] = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        root = QVBoxLayout(body)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        title = QLabel("Restore an earlier version")
        title.setObjectName("PageTitle")
        root.addWidget(title)

        sub = QLabel(
            "Restoring always writes a new .kra file next to your current file. "
            "Your current version and full commit history stay untouched."
        )
        sub.setObjectName("MutedText")
        sub.setWordWrap(True)
        root.addWidget(sub)

        pick_row = QHBoxLayout()
        pick_row.addWidget(QLabel("Choose version to restore:"))
        self.combo_ver = QComboBox()
        self.combo_ver.setAccessibleName("Choose version to restore")
        self.combo_ver.currentIndexChanged.connect(self._update_preview)
        pick_row.addWidget(self.combo_ver, 1)
        root.addLayout(pick_row)

        # Preview card
        card = QFrame()
        card.setObjectName("Card")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(14, 14, 14, 14)
        cl.setSpacing(8)

        self.lbl_ver_title = QLabel("")
        self.lbl_ver_title.setObjectName("SectionTitle")
        self.lbl_ver_title.setWordWrap(True)
        cl.addWidget(self.lbl_ver_title)

        self.lbl_ver_meta = QLabel("")
        self.lbl_ver_meta.setObjectName("MutedText")
        self.lbl_ver_meta.setWordWrap(True)
        cl.addWidget(self.lbl_ver_meta)

        self.lbl_img = QLabel()
        self.lbl_img.setAlignment(Qt.AlignCenter)
        cl.addWidget(self.lbl_img)

        self.lbl_alt = QLabel("")
        self.lbl_alt.setObjectName("MutedText")
        self.lbl_alt.setWordWrap(True)
        cl.addWidget(self.lbl_alt)

        self.lbl_damaged_warn = QLabel(
            "Note: This version (v11) is simulated as damaged so you can test the F2 Damaged-version recovery flow."
        )
        self.lbl_damaged_warn.setObjectName("WarningBox")
        self.lbl_damaged_warn.setWordWrap(True)
        self.lbl_damaged_warn.setVisible(False)
        cl.addWidget(self.lbl_damaged_warn)

        btn_row = QHBoxLayout()
        self.btn_restore = QPushButton("Restore this version...")
        self.btn_restore.setObjectName("PrimaryButton")
        self.btn_restore.clicked.connect(self._open_confirm)
        btn_row.addWidget(self.btn_restore)
        btn_row.addStretch(1)
        cl.addLayout(btn_row)
        root.addWidget(card)

        # Result banner + F3 Open in Krita
        self.result_card = QFrame()
        self.result_card.setObjectName("Card")
        self.result_card.setVisible(False)
        rc = QVBoxLayout(self.result_card)
        rc.setContentsMargins(14, 14, 14, 14)
        rc.setSpacing(8)

        self.lbl_result = QLabel("")
        self.lbl_result.setObjectName("SuccessBox")
        self.lbl_result.setWordWrap(True)
        rc.addWidget(self.lbl_result)

        f3_row = QHBoxLayout()
        self.btn_open_krita = QPushButton("Open restored file in Krita (F3)")
        self.btn_open_krita.setObjectName("PrimaryButton")
        self.btn_open_krita.clicked.connect(self._open_in_krita)
        f3_row.addWidget(self.btn_open_krita)
        f3_row.addStretch(1)
        rc.addLayout(f3_row)

        root.addWidget(self.result_card)
        root.addStretch(1)

        scroll.setWidget(body)
        outer.addWidget(scroll)

        self.refresh_versions()

    def refresh_versions(self, select_id: Optional[str] = None) -> None:
        self.combo_ver.blockSignals(True)
        self.combo_ver.clear()
        for c in self.backend.commits:
            flag = " [DAMAGED]" if c.get("damaged") else ""
            label = f"{c['id']}{flag} — {c.get('note') or 'No note'} ({c['author']}, {c['timestamp']})"
            self.combo_ver.addItem(label, c["id"])
        if select_id and self.combo_ver.findData(select_id) >= 0:
            self.combo_ver.setCurrentIndex(self.combo_ver.findData(select_id))
        self.combo_ver.blockSignals(False)
        self._update_preview()

    def select_and_prompt(self, commit_id: str) -> None:
        self.refresh_versions(select_id=commit_id)
        self._open_confirm()

    def _update_preview(self) -> None:
        cid = self.combo_ver.currentData()
        if not cid:
            return
        c = self.backend.get_commit_sync(cid)
        if not c:
            return
        self.lbl_ver_title.setText(c.get("note") or "No note")
        self.lbl_ver_meta.setText(f"{c['id']} · {c['author']} · {c['timestamp']} · branch: {c['branch']}")
        pix = render_commit_pixmap(c, 420, 270)
        self.lbl_img.setPixmap(pix)
        self.lbl_alt.setText(f"Image description: {c.get('alt_text', '')}")
        self.lbl_damaged_warn.setVisible(bool(c.get("damaged")))

    def _open_confirm(self) -> None:
        cid = self.combo_ver.currentData()
        if not cid:
            return
        c = self.backend.get_commit_sync(cid)
        if not c:
            return
        dlg = RestoreConfirmDialog(
            self.backend,
            self.runner,
            c,
            parent=self,
            on_check_project=self.check_project_requested.emit,
        )
        if dlg.exec() == QDialog.Accepted and dlg.restored_result:
            self._show_result(dlg.restored_result)

    def _show_result(self, res: dict) -> None:
        self._last_output_path = res["output_path"]
        self.lbl_result.setText(res["message"])
        self.result_card.setVisible(True)

    def _open_in_krita(self) -> None:
        QMessageBox.information(
            self,
            "Open in Krita (Simulated)",
            f"In the full app, Krita would now launch with:\n{self._last_output_path}\n\n"
            "(Not launching Krita in this Wizard of Oz simulation.)",
        )
