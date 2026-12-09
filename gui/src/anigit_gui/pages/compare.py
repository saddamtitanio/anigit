"""E1 Side-by-Side View (P0), E2 Overlay Slider (P0), E3 Layer Differences (P1), E4 Highlight Changed Areas (P2)."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from anigit_gui.core.art_generator import render_commit_pixmap
from anigit_gui.fake_backend import FakeBackend
from anigit_gui.core.theme import format_change_chip, tag_badge_style
from anigit_gui.widgets.overlay_slider import OverlayCompareSlider
from anigit_gui.dialogs.error_dialog import show_error_dialog
from anigit_gui.core.workers import TaskRunner


class CompareScreen(QWidget):
    """Compare any two versions side-by-side (synced zoom/pan) or via keyboard-operable overlay slider."""

    back_requested = Signal()

    def __init__(
        self,
        backend: FakeBackend,
        runner: TaskRunner,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.backend = backend
        self.runner = runner
        self._zoom = 1.0
        self._commit_a: Optional[dict] = None
        self._commit_b: Optional[dict] = None
        self._syncing_scroll = False

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        # Header + mode toggle
        hdr = QHBoxLayout()
        self.btn_back = QPushButton("← Back to Search")
        self.btn_back.setAccessibleName("Return to the previous screen")
        self.btn_back.clicked.connect(self.back_requested.emit)
        self.btn_back.setVisible(False)
        hdr.addWidget(self.btn_back)

        title = QLabel("Compare versions")
        title.setObjectName("PageTitle")
        hdr.addWidget(title)
        hdr.addStretch(1)

        self.btn_side = QPushButton("Side by side")
        self.btn_side.setCheckable(True)
        self.btn_side.setChecked(True)
        self.btn_side.clicked.connect(lambda: self._set_mode(0))
        hdr.addWidget(self.btn_side)

        self.btn_overlay = QPushButton("Overlay slider")
        self.btn_overlay.setCheckable(True)
        self.btn_overlay.clicked.connect(lambda: self._set_mode(1))
        hdr.addWidget(self.btn_overlay)

        self.chk_highlight = QCheckBox("Highlight changed areas")
        self.chk_highlight.setAccessibleName("Highlight changed areas on the artwork")
        self.chk_highlight.toggled.connect(self._render_views)
        hdr.addWidget(self.chk_highlight)

        root.addLayout(hdr)

        # Version pickers
        pick_row = QHBoxLayout()
        pick_row.setSpacing(8)
        pick_row.addWidget(QLabel("Version A:"))
        self.combo_a = QComboBox()
        self.combo_a.setAccessibleName("Select Version A to compare")
        self.combo_a.currentIndexChanged.connect(self.run_compare)
        pick_row.addWidget(self.combo_a, 1)

        pick_row.addWidget(QLabel("Version B:"))
        self.combo_b = QComboBox()
        self.combo_b.setAccessibleName("Select Version B to compare")
        self.combo_b.currentIndexChanged.connect(self.run_compare)
        pick_row.addWidget(self.combo_b, 1)
        root.addLayout(pick_row)

        # Body splitter: Left = Compare canvas | Right = E3 Layer differences
        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.setChildrenCollapsible(False)

        self.mode_stack = QStackedWidget()

        # --- Page 0: E1 Side-by-side with synced zoom & pan ---
        sbs_page = QWidget()
        sbs_l = QVBoxLayout(sbs_page)
        sbs_l.setContentsMargins(0, 0, 0, 0)
        sbs_l.setSpacing(8)

        panes = QHBoxLayout()
        panes.setSpacing(8)

        # Pane A
        col_a = QVBoxLayout()
        self.lbl_a_hdr = QLabel("Version A")
        self.lbl_a_hdr.setObjectName("SubTitle")
        self.lbl_a_hdr.setWordWrap(True)
        col_a.addWidget(self.lbl_a_hdr)
        self.scroll_a = QScrollArea()
        self.scroll_a.setWidgetResizable(False)
        self.img_a = QLabel()
        self.img_a.setAlignment(Qt.AlignCenter)
        self.scroll_a.setWidget(self.img_a)
        col_a.addWidget(self.scroll_a, 1)
        self.lbl_a_alt = QLabel("")
        self.lbl_a_alt.setObjectName("MutedText")
        self.lbl_a_alt.setWordWrap(True)
        col_a.addWidget(self.lbl_a_alt)
        panes.addLayout(col_a, 1)

        # Pane B
        col_b = QVBoxLayout()
        self.lbl_b_hdr = QLabel("Version B")
        self.lbl_b_hdr.setObjectName("SubTitle")
        self.lbl_b_hdr.setWordWrap(True)
        col_b.addWidget(self.lbl_b_hdr)
        self.scroll_b = QScrollArea()
        self.scroll_b.setWidgetResizable(False)
        self.img_b = QLabel()
        self.img_b.setAlignment(Qt.AlignCenter)
        self.scroll_b.setWidget(self.img_b)
        col_b.addWidget(self.scroll_b, 1)
        self.lbl_b_alt = QLabel("")
        self.lbl_b_alt.setObjectName("MutedText")
        self.lbl_b_alt.setWordWrap(True)
        col_b.addWidget(self.lbl_b_alt)
        panes.addLayout(col_b, 1)

        sbs_l.addLayout(panes, 1)

        # Synced scrollbars
        self.scroll_a.horizontalScrollBar().valueChanged.connect(
            lambda v: self._sync_bar(self.scroll_b.horizontalScrollBar(), v)
        )
        self.scroll_b.horizontalScrollBar().valueChanged.connect(
            lambda v: self._sync_bar(self.scroll_a.horizontalScrollBar(), v)
        )
        self.scroll_a.verticalScrollBar().valueChanged.connect(
            lambda v: self._sync_bar(self.scroll_b.verticalScrollBar(), v)
        )
        self.scroll_b.verticalScrollBar().valueChanged.connect(
            lambda v: self._sync_bar(self.scroll_a.verticalScrollBar(), v)
        )

        # Zoom controls
        zoom_row = QHBoxLayout()
        btn_zi = QPushButton("Zoom in (+)")
        btn_zi.clicked.connect(lambda: self._adjust_zoom(0.25))
        zoom_row.addWidget(btn_zi)
        btn_zo = QPushButton("Zoom out (-)")
        btn_zo.clicked.connect(lambda: self._adjust_zoom(-0.25))
        zoom_row.addWidget(btn_zo)
        btn_reset = QPushButton("Reset 100%")
        btn_reset.clicked.connect(lambda: self._set_zoom(1.0))
        zoom_row.addWidget(btn_reset)
        self.lbl_zoom = QLabel("Zoom: 100% — Zoom and pan move both pictures together.")
        self.lbl_zoom.setObjectName("MutedText")
        self.lbl_zoom.setWordWrap(True)
        zoom_row.addWidget(self.lbl_zoom, 1)
        sbs_l.addLayout(zoom_row)

        self.mode_stack.addWidget(sbs_page)

        # --- Page 1: E2 Keyboard-operable Overlay Slider ---
        ov_page = QWidget()
        ov_l = QVBoxLayout(ov_page)
        ov_l.setContentsMargins(0, 0, 0, 0)
        ov_l.setSpacing(8)

        self.overlay_slider = OverlayCompareSlider()
        self.overlay_slider.position_changed.connect(self._on_sweep_changed)
        ov_l.addWidget(self.overlay_slider, 1)

        ov_ctrl = QHBoxLayout()
        btn_a_only = QPushButton("Show A (Home)")
        btn_a_only.clicked.connect(lambda: self.overlay_slider.set_position(100))
        ov_ctrl.addWidget(btn_a_only)

        btn_half = QPushButton("50 / 50")
        btn_half.clicked.connect(lambda: self.overlay_slider.set_position(50))
        ov_ctrl.addWidget(btn_half)

        btn_b_only = QPushButton("Show B (End)")
        btn_b_only.clicked.connect(lambda: self.overlay_slider.set_position(0))
        ov_ctrl.addWidget(btn_b_only)

        self.lbl_sweep = QLabel("Sweep position: 50%")
        self.lbl_sweep.setObjectName("SubTitle")
        ov_ctrl.addWidget(self.lbl_sweep)
        ov_ctrl.addStretch(1)
        ov_l.addLayout(ov_ctrl)

        lbl_kb = QLabel(
            "Keyboard: Tab to slider, Left/Right arrows (±2%), Shift + Left/Right (±10%), Home / End."
        )
        lbl_kb.setObjectName("MutedText")
        lbl_kb.setWordWrap(True)
        ov_l.addWidget(lbl_kb)

        self.mode_stack.addWidget(ov_page)
        self.splitter.addWidget(self.mode_stack)

        # --- Right panel: E3 Layer differences list ---
        diff_scroll = QScrollArea()
        diff_scroll.setWidgetResizable(True)
        diff_body = QWidget()
        dl = QVBoxLayout(diff_body)
        dl.setContentsMargins(10, 10, 10, 10)
        dl.setSpacing(8)

        lbl_diff = QLabel("Layers that differ")
        lbl_diff.setObjectName("SectionTitle")
        dl.addWidget(lbl_diff)

        lbl_diff_sub = QLabel("Between Version A and Version B:")
        lbl_diff_sub.setObjectName("MutedText")
        dl.addWidget(lbl_diff_sub)

        self.diff_list_layout = QVBoxLayout()
        self.diff_list_layout.setSpacing(0)
        dl.addLayout(self.diff_list_layout)
        dl.addStretch(1)

        diff_scroll.setWidget(diff_body)
        self.splitter.addWidget(diff_scroll)
        self.splitter.setSizes([700, 260])

        root.addWidget(self.splitter, 1)

        self.refresh_commits_list(run=False)

    def set_narrow_mode(self, narrow: bool) -> None:
        self.splitter.setOrientation(Qt.Vertical if narrow else Qt.Horizontal)

    def _set_mode(self, idx: int) -> None:
        self.mode_stack.setCurrentIndex(idx)
        self.btn_side.setChecked(idx == 0)
        self.btn_overlay.setChecked(idx == 1)
        if idx == 1:
            self.overlay_slider.setFocus()

    def _sync_bar(self, target_bar, value: int) -> None:
        if self._syncing_scroll:
            return
        self._syncing_scroll = True
        target_bar.setValue(value)
        self._syncing_scroll = False

    def _adjust_zoom(self, delta: float) -> None:
        self._set_zoom(max(0.5, min(2.5, self._zoom + delta)))

    def _set_zoom(self, z: float) -> None:
        self._zoom = z
        self.lbl_zoom.setText(f"Zoom: {int(round(z * 100))}% — Zoom and pan move both pictures together.")
        self._render_views()

    def _on_sweep_changed(self, pct: int) -> None:
        self.lbl_sweep.setText(f"Sweep position: {pct}%")

    def refresh_commits_list(
        self,
        select_a: Optional[str] = None,
        select_b: Optional[str] = None,
        run: bool = True,
    ) -> None:
        self.combo_a.blockSignals(True)
        self.combo_b.blockSignals(True)
        self.combo_a.clear()
        self.combo_b.clear()

        for c in self.backend.commits:
            label = f"{c['id']} — {c.get('note') or 'No note'} ({c['author']})"
            self.combo_a.addItem(label, c["id"])
            self.combo_b.addItem(label, c["id"])

        if select_a and self.combo_a.findData(select_a) >= 0:
            self.combo_a.setCurrentIndex(self.combo_a.findData(select_a))
        elif self.combo_a.count() > 1:
            self.combo_a.setCurrentIndex(1)

        if select_b and self.combo_b.findData(select_b) >= 0:
            self.combo_b.setCurrentIndex(self.combo_b.findData(select_b))
        elif self.combo_b.count() > 0:
            self.combo_b.setCurrentIndex(0)

        self.combo_a.blockSignals(False)
        self.combo_b.blockSignals(False)
        if run:
            self.run_compare()

    def compare_with_latest(self, commit_id: str) -> None:
        latest_id = self.backend.commits[0]["id"] if self.backend.commits else commit_id
        self.refresh_commits_list(select_a=commit_id, select_b=latest_id)

    def run_compare(self) -> None:
        id_a = self.combo_a.currentData()
        id_b = self.combo_b.currentData()
        if not id_a or not id_b:
            return
        req_id = getattr(self, "_compare_req_id", 0) + 1
        self._compare_req_id = req_id

        def _on_done(data: dict) -> None:
            if req_id != getattr(self, "_compare_req_id", 0):
                return
            self._apply_compare(data)

        self.runner.run(
            self.backend.compare_commits,
            id_a,
            id_b,
            label="Comparing versions...",
            on_success=_on_done,
            on_error=lambda exc: show_error_dialog(self, exc, on_retry=self.run_compare),
        )

    def _apply_compare(self, data: dict) -> None:
        self._commit_a = data["commit_a"]
        self._commit_b = data["commit_b"]
        self._render_views()

        while self.diff_list_layout.count():
            item = self.diff_list_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        diffs = data.get("layer_diffs", [])
        if not diffs:
            lbl = QLabel("No layer differences detected.")
            lbl.setObjectName("MutedText")
            self.diff_list_layout.addWidget(lbl)
            return

        for d in diffs:
            row = QFrame()
            row.setObjectName("LayerRow")
            cl = QHBoxLayout(row)
            cl.setContentsMargins(4, 7, 4, 7)
            cl.setSpacing(10)
            lbl_n = QLabel(d["name"])
            lbl_n.setWordWrap(True)
            cl.addWidget(lbl_n, 1)
            badge = QLabel(format_change_chip(d["change"]))
            badge.setStyleSheet(tag_badge_style(d["change"], self.backend.text_scale))
            badge.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            cl.addWidget(badge, 0, Qt.AlignRight | Qt.AlignVCenter)
            self.diff_list_layout.addWidget(row)

    def _render_views(self) -> None:
        if not self._commit_a or not self._commit_b:
            return
        hl = self.chk_highlight.isChecked()
        w = int(round(360 * self._zoom))
        h = int(round(234 * self._zoom))

        pix_a: QPixmap = render_commit_pixmap(
            self._commit_a, w, h, highlight_diffs=hl, badge_text=f"A: {self._commit_a['id']}"
        )
        pix_b: QPixmap = render_commit_pixmap(
            self._commit_b, w, h, highlight_diffs=hl, badge_text=f"B: {self._commit_b['id']}"
        )

        self.img_a.setPixmap(pix_a)
        self.img_a.resize(pix_a.size())
        self.lbl_a_hdr.setText(f"A · {self._commit_a['id']} — {self._commit_a.get('note') or 'No note'}")
        self.lbl_a_alt.setText(f"Alt: {self._commit_a.get('alt_text', '')}")

        self.img_b.setPixmap(pix_b)
        self.img_b.resize(pix_b.size())
        self.lbl_b_hdr.setText(f"B · {self._commit_b['id']} — {self._commit_b.get('note') or 'No note'}")
        self.lbl_b_alt.setText(f"Alt: {self._commit_b.get('alt_text', '')}")

        self.overlay_slider.set_commits(self._commit_a, self._commit_b, highlight_diffs=hl)

    def set_return_target(self, label: Optional[str]) -> None:
        """Show a clear Back button when opened from Search or Timeline (P1 user-testing fix)."""
        if label:
            self.btn_back.setText(f"← Back to {label}")
            self.btn_back.setVisible(True)
        else:
            self.btn_back.setVisible(False)
