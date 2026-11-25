"""G1 New Branch (P0), G2 Switch Branch (P1), G3 Rename/Delete (P3), G4 Remote Branches (P1)."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from anigit_gui.core.art_generator import render_commit_pixmap
from anigit_gui.fake_backend import FakeBackend
from anigit_gui.dialogs.error_dialog import show_error_dialog
from anigit_gui.core.workers import TaskRunner


class NewBranchDialog(QDialog):
    """G1 — Create a new branch starting from any version."""

    def __init__(
        self,
        backend: FakeBackend,
        runner: TaskRunner,
        start_commit_id: Optional[str] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.backend = backend
        self.runner = runner
        self.created_branch: Optional[dict] = None
        self.setWindowTitle("New branch — Backtrack")
        self.setMinimumWidth(460)

        root = QVBoxLayout(self)
        root.setSpacing(12)
        root.setContentsMargins(20, 20, 20, 20)

        title = QLabel("New branch")
        title.setObjectName("PageTitle")
        root.addWidget(title)

        sub = QLabel("A branch lets you try a new idea without changing the original version.")
        sub.setObjectName("MutedText")
        sub.setWordWrap(True)
        root.addWidget(sub)

        root.addWidget(QLabel("Branch name"))
        self.edit_name = QLineEdit()
        self.edit_name.setPlaceholderText("e.g. hair-rework or sky-experiment")
        self.edit_name.setAccessibleName("New branch name")
        root.addWidget(self.edit_name)

        root.addWidget(QLabel("Start from this version"))
        self.combo_start = QComboBox()
        self.combo_start.setAccessibleName("Start branch from version")
        for c in backend.commits:
            self.combo_start.addItem(f"{c['id']} — {c.get('note') or 'No note'} ({c['author']})", c["id"])
        if start_commit_id and self.combo_start.findData(start_commit_id) >= 0:
            self.combo_start.setCurrentIndex(self.combo_start.findData(start_commit_id))
        root.addWidget(self.combo_start)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(btn_cancel)

        self.btn_create = QPushButton("Create branch")
        self.btn_create.setObjectName("PrimaryButton")
        self.btn_create.clicked.connect(self._create)
        btn_row.addWidget(self.btn_create)
        root.addLayout(btn_row)

    def _create(self) -> None:
        name = self.edit_name.text().strip()
        start_id = self.combo_start.currentData()
        self.btn_create.setEnabled(False)
        self.runner.run(
            self.backend.create_branch,
            name,
            start_id,
            label="Creating branch...",
            on_success=self._on_ok,
            on_error=self._on_err,
        )

    def _on_ok(self, branch: dict) -> None:
        self.created_branch = branch
        self.accept()

    def _on_err(self, exc: Exception) -> None:
        self.btn_create.setEnabled(True)
        show_error_dialog(self, exc, on_retry=self._create)


class BranchesScreen(QWidget):
    """Branches screen (G1–G4) with gated entry point to J1 Merge."""

    branches_changed = Signal()
    open_merge_requested = Signal()
    go_to_commit_requested = Signal()

    def __init__(
        self,
        backend: FakeBackend,
        runner: TaskRunner,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.backend = backend
        self.runner = runner

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        hdr = QHBoxLayout()
        title = QLabel("Branches")
        title.setObjectName("PageTitle")
        hdr.addWidget(title)
        hdr.addStretch(1)

        btn_new = QPushButton("New branch...")
        btn_new.setObjectName("PrimaryButton")
        btn_new.clicked.connect(lambda: self.open_new_branch_dialog())
        hdr.addWidget(btn_new)

        # Gated Merge entry point (Report §1.2.3: merge only opens when user chooses Merge)
        btn_merge = QPushButton("Merge branches...")
        btn_merge.clicked.connect(self.open_merge_requested.emit)
        hdr.addWidget(btn_merge)
        root.addLayout(hdr)

        # G2 uncommitted-changes warning banner
        self.lbl_uncommitted = QLabel("")
        self.lbl_uncommitted.setObjectName("WarningBox")
        self.lbl_uncommitted.setWordWrap(True)
        self.lbl_uncommitted.setVisible(False)
        root.addWidget(self.lbl_uncommitted)

        # Tabs: Local branches (G1–G3) & Remote branches on server (G4)
        tabs = QTabWidget()

        # Local tab
        local_scroll = QScrollArea()
        local_scroll.setWidgetResizable(True)
        local_body = QWidget()
        self.local_layout = QVBoxLayout(local_body)
        self.local_layout.setContentsMargins(10, 10, 10, 10)
        self.local_layout.setSpacing(8)
        local_scroll.setWidget(local_body)
        tabs.addTab(local_scroll, "Local branches")

        # Remote tab (G4)
        remote_scroll = QScrollArea()
        remote_scroll.setWidgetResizable(True)
        remote_body = QWidget()
        self.remote_layout = QVBoxLayout(remote_body)
        self.remote_layout.setContentsMargins(10, 10, 10, 10)
        self.remote_layout.setSpacing(8)
        remote_scroll.setWidget(remote_body)
        tabs.addTab(remote_scroll, "Branches on the server (Remote)")

        root.addWidget(tabs, 1)
        self.refresh_branches()

    def _clear(self, lay: QVBoxLayout) -> None:
        while lay.count():
            item = lay.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

    def refresh_branches(self) -> None:
        self.runner.run(
            self.backend.get_branches,
            label="Loading branches...",
            on_success=self._render_branches,
            on_error=lambda exc: show_error_dialog(self, exc, on_retry=self.refresh_branches),
        )

    def _render_branches(self, data: dict) -> None:
        self._clear(self.local_layout)
        self._clear(self.remote_layout)

        cur = data.get("current_branch", "main")
        uncommitted = len(self.backend.pending_changes)
        if uncommitted:
            self.lbl_uncommitted.setText(
                f"You have {uncommitted} uncommitted layer change(s) on '{cur}'. "
                "Commit them first before switching branches so your edits stay tidy."
            )
            self.lbl_uncommitted.setVisible(True)
        else:
            self.lbl_uncommitted.setVisible(False)

        # Local branches
        for b in data.get("local", []):
            is_cur = b["name"] == cur
            card = QFrame()
            card.setObjectName("Card")
            row = QHBoxLayout(card)
            row.setContentsMargins(12, 10, 12, 10)
            row.setSpacing(10)

            info = QVBoxLayout()
            hdr = f"{b['name']}  (Current branch)" if is_cur else b["name"]
            lbl_n = QLabel(hdr)
            lbl_n.setObjectName("SectionTitle" if is_cur else "SubTitle")
            lbl_n.setWordWrap(True)
            info.addWidget(lbl_n)

            lbl_m = QLabel(f"{b['author']} · {b['updated']} · {b.get('commit_count', 1)} version(s) · HEAD: {b['head']}")
            lbl_m.setObjectName("MutedText")
            lbl_m.setWordWrap(True)
            info.addWidget(lbl_m)

            if b.get("description"):
                lbl_d = QLabel(b["description"])
                lbl_d.setObjectName("MutedText")
                lbl_d.setWordWrap(True)
                info.addWidget(lbl_d)
            row.addLayout(info, 1)

            bname = b["name"]
            if not is_cur:
                btn_sw = QPushButton("Switch")
                btn_sw.setObjectName("PrimaryButton")
                btn_sw.clicked.connect(lambda _c=False, n=bname: self._switch_branch(n))
                row.addWidget(btn_sw)

            if bname != "main":
                btn_ren = QPushButton("Rename")
                btn_ren.clicked.connect(lambda _c=False, n=bname: self._rename_branch(n))
                row.addWidget(btn_ren)

                if not is_cur:
                    btn_del = QPushButton("Delete")
                    btn_del.setObjectName("DangerButton")
                    btn_del.clicked.connect(lambda _c=False, n=bname: self._delete_branch(n))
                    row.addWidget(btn_del)

            self.local_layout.addWidget(card)
        self.local_layout.addStretch(1)

        # Remote branches (G4)
        for rb in data.get("remote", []):
            card = QFrame()
            card.setObjectName("Card")
            row = QHBoxLayout(card)
            row.setContentsMargins(12, 10, 12, 10)
            row.setSpacing(10)

            preview_c = self.backend.get_commit_sync(rb.get("preview_commit", rb["head"]))
            if preview_c:
                thumb = QLabel()
                thumb.setPixmap(render_commit_pixmap(preview_c, 120, 78, badge_text=rb["name"]))
                thumb.setFixedSize(120, 78)
                thumb.setToolTip(preview_c.get("alt_text", ""))
                row.addWidget(thumb)

            info = QVBoxLayout()
            lbl_rn = QLabel(rb["name"])
            lbl_rn.setObjectName("SubTitle")
            info.addWidget(lbl_rn)

            not_local = rb.get("commits_not_local", 0)
            status_txt = f"{not_local} version(s) not on your computer" if not_local else "Up to date on your computer"
            lbl_rm = QLabel(f"{rb['author']} · updated {rb['updated']} · {status_txt}")
            lbl_rm.setObjectName("MutedText")
            lbl_rm.setWordWrap(True)
            info.addWidget(lbl_rm)
            if preview_c:
                lbl_alt = QLabel(f"Preview alt: {preview_c.get('alt_text', '')}")
                lbl_alt.setObjectName("MutedText")
                lbl_alt.setWordWrap(True)
                info.addWidget(lbl_alt)
            row.addLayout(info, 1)

            rname = rb["name"]
            btn_get = QPushButton("Get this branch")
            btn_get.setObjectName("PrimaryButton")
            btn_get.clicked.connect(lambda _c=False, n=rname: self._fetch_remote(n))
            row.addWidget(btn_get)

            self.remote_layout.addWidget(card)
        self.remote_layout.addStretch(1)

    def open_new_branch_dialog(self, start_commit_id: Optional[str] = None) -> None:
        dlg = NewBranchDialog(self.backend, self.runner, start_commit_id=start_commit_id, parent=self)
        if dlg.exec() == QDialog.Accepted:
            self.refresh_branches()
            self.branches_changed.emit()

    def _switch_branch(self, name: str) -> None:
        if self.backend.pending_changes:
            box = QMessageBox(self)
            box.setWindowTitle("Uncommitted changes")
            box.setText(
                f"You have {len(self.backend.pending_changes)} uncommitted layer change(s). "
                "Do you want to commit them first, or switch anyway (they will be set aside)?"
            )
            btn_commit = box.addButton("Commit first", QMessageBox.AcceptRole)
            btn_switch = box.addButton("Switch anyway", QMessageBox.DestructiveRole)
            box.addButton("Cancel", QMessageBox.RejectRole)
            box.exec()
            clicked = box.clickedButton()
            if clicked == btn_commit:
                self.go_to_commit_requested.emit()
                return
            if clicked != btn_switch:
                return

        self.runner.run(
            self.backend.switch_branch,
            name,
            label=f"Switching to {name}...",
            on_success=lambda _b: self._after_mutation(),
            on_error=lambda exc: show_error_dialog(self, exc, on_retry=lambda: self._switch_branch(name)),
        )

    def _rename_branch(self, old_name: str) -> None:
        new_name, ok = QInputDialog.getText(self, "Rename branch (G3)", f"New name for '{old_name}':", text=old_name)
        if not ok or not new_name.strip():
            return
        self.runner.run(
            self.backend.rename_branch,
            old_name,
            new_name,
            label="Renaming branch...",
            on_success=lambda _b: self._after_mutation(),
            on_error=lambda exc: show_error_dialog(self, exc),
        )

    def _delete_branch(self, name: str) -> None:
        ans = QMessageBox.question(
            self,
            "Delete branch (G3)",
            f"Delete local branch '{name}'? Versions already merged into main stay in history.",
        )
        if ans != QMessageBox.Yes:
            return
        self.runner.run(
            self.backend.delete_branch,
            name,
            label="Deleting branch...",
            on_success=lambda _n: self._after_mutation(),
            on_error=lambda exc: show_error_dialog(self, exc),
        )

    def _fetch_remote(self, remote_name: str) -> None:
        self.runner.run(
            self.backend.fetch_remote_branch,
            remote_name,
            label=f"Downloading branch '{remote_name}'...",
            on_success=lambda _r: self._after_mutation(),
            on_error=lambda exc: show_error_dialog(self, exc, on_retry=lambda: self._fetch_remote(remote_name)),
        )

    def _after_mutation(self) -> None:
        self.refresh_branches()
        self.branches_changed.emit()
