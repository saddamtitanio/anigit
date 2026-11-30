"""D1 Timeline Sidebar (P0), D2 Version Preview (P0), D3 Filters (P2), D4 Branch Graph (P2), C4 Edit Note (P3)."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from anigit_gui.core.art_generator import render_commit_pixmap
from anigit_gui.fake_backend import FakeBackend
from anigit_gui.pages.changes import CommitPanel
from anigit_gui.core.theme import format_change_chip, tag_badge_style
from anigit_gui.dialogs.error_dialog import show_error_dialog
from anigit_gui.timeline.timeline_view import TimelineListWidget
from anigit_gui.core.workers import TaskRunner


class BranchGraphWidget(QWidget):
    """D4 — Simple visual branch split/merge graph."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.commits: list[dict] = []
        self.setMinimumHeight(260)
        self.setAccessibleName("Visual branch graph showing branch splits and merges")

    def set_commits(self, commits: list[dict]) -> None:
        self.commits = commits[:14]
        self.setMinimumHeight(max(220, len(self.commits) * 34 + 40))
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.fillRect(self.rect(), QColor("#1e1d1b"))

        branch_cols = {
            "main": (36, QColor("#f2b84b")),
            "feature/hair-rework": (92, QColor("#7db9f5")),
            "bg-cleanup": (148, QColor("#7fd18c")),
            "walk-timing": (204, QColor("#6fd3c8")),
        }

        # Vertical lane guide lines
        for bname, (x, col) in branch_cols.items():
            p.setPen(QPen(col.darker(160), 2, Qt.DashLine))
            p.drawLine(x, 16, x, self.height() - 16)

        y = 28
        for idx, c in enumerate(self.commits):
            b = c.get("branch", "main")
            x, col = branch_cols.get(b, (36, QColor("#f2b84b")))
            if idx + 1 < len(self.commits):
                nb = self.commits[idx + 1].get("branch", "main")
                nx, _ = branch_cols.get(nb, (36, QColor("#f2b84b")))
                p.setPen(QPen(col, 2.5))
                p.drawLine(x, y, nx, y + 34)

            p.setPen(QPen(QColor("#151413"), 2))
            p.setBrush(col)
            p.drawEllipse(x - 7, y - 7, 14, 14)

            p.setPen(QColor("#f4f1ec"))
            p.setFont(QFont("IBM Plex Sans", 9, QFont.Bold))
            note = c.get("note") or "No note"
            label = f"{c['id']} [{b}] — {note} ({c['author']})"
            p.drawText(230, y + 4, label)
            y += 34
        p.end()


class TimelineScreen(QWidget):
    """Default screen of Backtrack: Timeline (D1–D4) + Version Preview (D2) + Commit Panel (C1–C3)."""

    compare_requested = Signal(str)
    restore_requested = Signal(str)
    branch_from_requested = Signal(str)
    data_changed = Signal()

    def __init__(
        self,
        backend: FakeBackend,
        runner: TaskRunner,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.backend = backend
        self.runner = runner
        self.current_commit: Optional[dict] = None

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        # D3 Filter bar (compact & collapsible/wrappable)
        filter_row = QHBoxLayout()
        filter_row.setSpacing(8)

        lbl_tl = QLabel("Timeline (newest first)")
        lbl_tl.setObjectName("PageTitle")
        filter_row.addWidget(lbl_tl)
        filter_row.addStretch(1)

        self.combo_branch = QComboBox()
        self.combo_branch.setAccessibleName("Filter by branch")
        self.combo_branch.currentTextChanged.connect(self.reload_timeline)
        filter_row.addWidget(self.combo_branch)

        self.combo_author = QComboBox()
        self.combo_author.setAccessibleName("Filter by author")
        self.combo_author.currentTextChanged.connect(self.reload_timeline)
        filter_row.addWidget(self.combo_author)

        self.combo_date = QComboBox()
        self.combo_date.setAccessibleName("Filter by date range")
        self.combo_date.addItem("Any date", None)
        self.combo_date.addItem("Last 24 hours", 1)
        self.combo_date.addItem("Last 7 days", 7)
        self.combo_date.addItem("Last 30 days", 30)
        self.combo_date.currentIndexChanged.connect(self.reload_timeline)
        filter_row.addWidget(self.combo_date)

        root.addLayout(filter_row)

        # Main responsive splitter: Left = Timeline / Graph | Middle = Version Preview | Right = Changes & Commit
        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.setChildrenCollapsible(False)

        # Left pane: Tabs for D1 Timeline list & D4 Branch graph
        left_tabs = QTabWidget()
        self.timeline_list = TimelineListWidget()
        self.timeline_list.commit_selected.connect(self._on_commit_selected)
        left_tabs.addTab(self.timeline_list, "Commits")

        graph_scroll = QScrollArea()
        graph_scroll.setWidgetResizable(True)
        self.branch_graph = BranchGraphWidget()
        graph_scroll.setWidget(self.branch_graph)
        left_tabs.addTab(graph_scroll, "Branch graph")
        self.splitter.addWidget(left_tabs)

        # Middle pane: D2 Version preview
        preview_scroll = QScrollArea()
        preview_scroll.setWidgetResizable(True)
        preview_body = QWidget()
        pv = QVBoxLayout(preview_body)
        pv.setContentsMargins(10, 10, 10, 10)
        pv.setSpacing(10)

        self.lbl_pv_title = QLabel("Select a version")
        self.lbl_pv_title.setObjectName("SectionTitle")
        self.lbl_pv_title.setWordWrap(True)
        pv.addWidget(self.lbl_pv_title)

        self.lbl_pv_meta = QLabel("")
        self.lbl_pv_meta.setObjectName("MutedText")
        self.lbl_pv_meta.setWordWrap(True)
        pv.addWidget(self.lbl_pv_meta)

        self.lbl_pv_img = QLabel()
        self.lbl_pv_img.setAlignment(Qt.AlignCenter)
        self.lbl_pv_img.setMinimumHeight(200)
        self.lbl_pv_img.setObjectName("PreviewCanvas")
        pv.addWidget(self.lbl_pv_img)

        self.lbl_pv_alt = QLabel("")
        self.lbl_pv_alt.setObjectName("MutedText")
        self.lbl_pv_alt.setWordWrap(True)
        pv.addWidget(self.lbl_pv_alt)

        # Quick actions on selected commit
        act_row = QHBoxLayout()
        act_row.setSpacing(6)
        self.btn_compare = QPushButton("Compare")
        self.btn_compare.clicked.connect(self._emit_compare)
        act_row.addWidget(self.btn_compare)

        self.btn_restore = QPushButton("Restore...")
        self.btn_restore.setObjectName("PrimaryButton")
        self.btn_restore.clicked.connect(self._emit_restore)
        act_row.addWidget(self.btn_restore)

        self.btn_branch = QPushButton("New branch here")
        self.btn_branch.clicked.connect(self._emit_branch)
        act_row.addWidget(self.btn_branch)

        self.btn_edit_note = QPushButton("Edit note")
        self.btn_edit_note.clicked.connect(self._edit_note)
        act_row.addWidget(self.btn_edit_note)
        act_row.addStretch(1)
        pv.addLayout(act_row)

        lbl_cl = QLabel("Layers changed in this version")
        lbl_cl.setObjectName("SubTitle")
        pv.addWidget(lbl_cl)

        self.pv_layers_layout = QVBoxLayout()
        self.pv_layers_layout.setSpacing(0)
        pv.addLayout(self.pv_layers_layout)
        pv.addStretch(1)

        preview_scroll.setWidget(preview_body)
        self.splitter.addWidget(preview_scroll)

        # Right pane: C1/C2 Commit panel
        self.commit_panel = CommitPanel(backend, runner)
        self.commit_panel.commit_created.connect(self._on_commit_created)
        self.splitter.addWidget(self.commit_panel)

        self.splitter.setSizes([310, 390, 290])
        root.addWidget(self.splitter, 1)

        self.refresh_filters()
        self.reload_timeline()

    def set_narrow_mode(self, narrow: bool) -> None:
        self.splitter.setOrientation(Qt.Vertical if narrow else Qt.Horizontal)

    def refresh_filters(self) -> None:
        self.combo_branch.blockSignals(True)
        self.combo_author.blockSignals(True)
        cur_b = self.combo_branch.currentText()
        cur_a = self.combo_author.currentText()

        self.combo_branch.clear()
        self.combo_branch.addItem("All branches")
        for b in self.backend.branches.get("local", []):
            self.combo_branch.addItem(b["name"])
        if cur_b and self.combo_branch.findText(cur_b) >= 0:
            self.combo_branch.setCurrentText(cur_b)

        self.combo_author.clear()
        self.combo_author.addItem("All authors")
        authors = sorted({c.get("author", "") for c in self.backend.commits if c.get("author")})
        for a in authors:
            self.combo_author.addItem(a)
        if cur_a and self.combo_author.findText(cur_a) >= 0:
            self.combo_author.setCurrentText(cur_a)

        self.combo_branch.blockSignals(False)
        self.combo_author.blockSignals(False)

    def reload_timeline(self, select_id: Optional[str] = None) -> None:
        branch = self.combo_branch.currentText() or "All branches"
        author = self.combo_author.currentText() or "All authors"
        date_days = self.combo_date.currentData()

        self.runner.run(
            self.backend.list_commits,
            branch=branch,
            author=author,
            date_days=date_days,
            label="Loading timeline...",
            on_success=lambda commits: self._populate(commits, select_id),
            on_error=lambda exc: show_error_dialog(self, exc, on_retry=self.reload_timeline),
        )

    def _populate(self, commits: list[dict], select_id: Optional[str] = None) -> None:
        self.timeline_list.set_commits(commits, select_id=select_id)
        self.branch_graph.set_commits(commits)
        self.commit_panel.render_changes(self.backend.pending_changes)
        if not commits:
            self.lbl_pv_title.setText("No versions match the selected filters")
            self.lbl_pv_meta.setText("Try resetting the branch, author, or date filters above.")

    def _on_commit_selected(self, commit_id: str) -> None:
        c = self.backend.get_commit_sync(commit_id)
        if not c:
            return
        self.current_commit = c
        note = c.get("note") or "No note"
        self.lbl_pv_title.setText(note)
        self.lbl_pv_meta.setText(
            f"{c['id']} ({c['short_id']}) · {c['author']} · {c['timestamp']} · branch: {c['branch']}"
        )
        pix = render_commit_pixmap(c, 420, 270)
        self.lbl_pv_img.setPixmap(pix.scaled(400, 260, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        alt = c.get("alt_text", "")
        self.lbl_pv_img.setToolTip(alt)
        self.lbl_pv_img.setAccessibleDescription(alt)
        self.lbl_pv_alt.setText(f"Image description: {alt}")

        while self.pv_layers_layout.count():
            item = self.pv_layers_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        for l in c.get("changed_layers", []):
            row = QFrame()
            row.setObjectName("LayerRow")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(4, 7, 4, 7)
            rl.setSpacing(10)
            lbl_n = QLabel(l["name"])
            lbl_n.setWordWrap(True)
            rl.addWidget(lbl_n, 1)
            badge = QLabel(format_change_chip(l["change"]))
            badge.setStyleSheet(tag_badge_style(l["change"], self.backend.text_scale))
            badge.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            rl.addWidget(badge, 0, Qt.AlignRight | Qt.AlignVCenter)
            self.pv_layers_layout.addWidget(row)

    def _emit_compare(self) -> None:
        if self.current_commit:
            self.compare_requested.emit(self.current_commit["id"])

    def _emit_restore(self) -> None:
        if self.current_commit:
            self.restore_requested.emit(self.current_commit["id"])

    def _emit_branch(self) -> None:
        if self.current_commit:
            self.branch_from_requested.emit(self.current_commit["id"])

    def _edit_note(self) -> None:
        if not self.current_commit:
            return
        cid = self.current_commit["id"]
        text, ok = QInputDialog.getText(
            self,
            "Edit commit note",
            f"Update note for {cid} (also updates local search index):",
            text=self.current_commit.get("note", ""),
        )
        if not ok:
            return
        self.runner.run(
            self.backend.edit_commit_note,
            cid,
            text,
            label="Updating commit note...",
            on_success=lambda _c: self.reload_timeline(select_id=cid),
            on_error=lambda exc: show_error_dialog(self, exc, on_retry=self._edit_note),
        )

    def _on_commit_created(self, commit: dict) -> None:
        self.refresh_filters()
        self.reload_timeline(select_id=commit["id"])
        self.data_changed.emit()

    def refresh_after_scale(self) -> None:
        self.timeline_list.refresh_sizes()
        if self.current_commit:
            self._on_commit_selected(self.current_commit["id"])
        self.commit_panel.render_changes(self.backend.pending_changes)
