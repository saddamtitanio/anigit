"""Backtrack — Simulated Desktop GUI for Wizard of Oz Testing.

Entry point, main window, K3 navigation shell (Timeline -> Compare -> Search -> Branch -> Restore),
top bar, offline banner (I10), background progress bar (L1), text scaling (100%–200%),
narrow-window responsive layout, and hidden Facilitator / WoZ controls (F9–F12).
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QAction, QColor, QIcon, QKeySequence, QPainter, QPen, QPixmap, QResizeEvent, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from anigit_gui.core.art_generator import ensure_placeholder_assets
from anigit_gui.fake_backend import FakeBackend
from anigit_gui.dialogs.new_project import NewProjectDialog
from anigit_gui.dialogs.open_project import OpenProjectDialog
from anigit_gui.dialogs.clone_project import CloneProjectDialog
from anigit_gui.dialogs.project_settings import ProjectSettingsDialog
from anigit_gui.dialogs.ignore_rules import IgnoreRulesDialog
from anigit_gui.dialogs.relink import RelinkDialog
from anigit_gui.pages.version_preview import TimelineScreen
from anigit_gui.pages.compare import CompareScreen
from anigit_gui.pages.restore import RestoreScreen
from anigit_gui.pages.branches import BranchesScreen
from anigit_gui.pages.search import SearchScreen
from anigit_gui.pages.share import SharingDialog
from anigit_gui.pages.merge import MergeDialog
from anigit_gui.core.theme import build_stylesheet
from anigit_gui.dialogs.error_dialog import show_error_dialog
from anigit_gui.widgets.offline_banner import OfflineBanner
from anigit_gui.core.workers import TaskRunner


class FacilitatorDialog(QDialog):
    """Hidden Wizard of Oz Facilitator Control Panel (opened with F12)."""

    def __init__(self, backend: FakeBackend, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.backend = backend
        self.setWindowTitle("Wizard of Oz Facilitator Controls (F12)")
        self.setMinimumWidth(460)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(10)

        title = QLabel("Wizard of Oz Facilitator Controls")
        title.setObjectName("PageTitle")
        root.addWidget(title)

        sub = QLabel(
            "Use these controls out of the participant's view (or via hotkeys F9–F11) "
            "to drive scripted search rounds, error dialogs, offline mode, and rejected pushes."
        )
        sub.setObjectName("MutedText")
        sub.setWordWrap(True)
        root.addWidget(sub)

        # Scripted WoZ Search Round (Report §6.4 / Appendix A5)
        root.addWidget(QLabel("Scripted AI Search Round (Report §6.4 / A5):"))
        self.combo_woz = QComboBox()
        self.combo_woz.addItem("Off — Normal pre-baked query matching", None)
        for k, rd in backend.search_data.get("woz_rounds", {}).items():
            self.combo_woz.addItem(rd["label"], int(k))
        idx = self.combo_woz.findData(backend.woz_round)
        if idx >= 0:
            self.combo_woz.setCurrentIndex(idx)
        root.addWidget(self.combo_woz)

        self.chk_offline = QCheckBox("Offline mode (F10) — show offline banner && block server calls")
        self.chk_offline.setChecked(backend.offline)
        root.addWidget(self.chk_offline)

        self.chk_rejected = QCheckBox("Simulate rejected push on next Push (F11)")
        self.chk_rejected.setChecked(backend.simulate_rejected_push)
        root.addWidget(self.chk_rejected)

        self.chk_fail_next = QCheckBox("Inject failure on next backend call (F9)")
        self.chk_fail_next.setChecked(backend.fail_next_call)
        root.addWidget(self.chk_fail_next)

        self.chk_random_fail = QCheckBox("Enable random ~1-in-8 transient failures")
        self.chk_random_fail.setChecked(backend.random_failures_enabled)
        root.addWidget(self.chk_random_fail)

        act_row = QHBoxLayout()
        btn_edit = QPushButton("Simulate new Krita save")
        btn_edit.clicked.connect(self._sim_edit)
        act_row.addWidget(btn_edit)

        btn_reset = QPushButton("Reset session data")
        btn_reset.setObjectName("DangerButton")
        btn_reset.clicked.connect(self._reset)
        act_row.addWidget(btn_reset)
        root.addLayout(act_row)

        btns = QHBoxLayout()
        btns.addStretch(1)
        btn_apply = QPushButton("Apply && Close")
        btn_apply.setObjectName("PrimaryButton")
        btn_apply.clicked.connect(self._apply)
        btns.addWidget(btn_apply)
        root.addLayout(btns)

    def _sim_edit(self) -> None:
        self.backend.simulate_new_krita_edit()
        QMessageBox.information(self, "Simulated", "4 changed layers are now ready to commit.")

    def _reset(self) -> None:
        self.backend.reset_session()
        self.combo_woz.setCurrentIndex(0)
        self.chk_offline.setChecked(False)
        self.chk_rejected.setChecked(False)
        self.chk_fail_next.setChecked(False)
        QMessageBox.information(self, "Reset", "Simulated history and flags reset to initial state.")

    def _apply(self) -> None:
        self.backend.woz_round = self.combo_woz.currentData()
        self.backend.offline = self.chk_offline.isChecked()
        self.backend.simulate_rejected_push = self.chk_rejected.isChecked()
        self.backend.fail_next_call = self.chk_fail_next.isChecked()
        self.backend.random_failures_enabled = self.chk_random_fail.isChecked()
        self.accept()


def make_nav_icon(kind: str, active: bool = False, size: int = 22) -> QIcon:
    """Draw crisp 1.6px geometric vector icons for the left navigation rail."""
    from PySide6.QtGui import QPainterPath

    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing, True)
    color = QColor("#f4f1ec") if active else QColor("#a8a299")
    s = size / 24.0
    p.scale(s, s)
    pen = QPen(color, 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)

    if kind == "timeline":
        # Clean vertical commit rail with 3 nodes
        p.drawLine(QPointF(8, 5), QPointF(8, 19))
        p.setBrush(color)
        p.drawEllipse(QPointF(8, 6), 2.1, 2.1)
        p.drawEllipse(QPointF(8, 12), 2.1, 2.1)
        p.drawEllipse(QPointF(8, 18), 2.1, 2.1)
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(13, 6), QPointF(19, 6))
        p.drawLine(QPointF(13, 12), QPointF(17.5, 12))
        p.drawLine(QPointF(13, 18), QPointF(19, 18))
    elif kind == "compare":
        # Split frame with center wipe divider
        p.drawRoundedRect(QRectF(3.5, 4.5, 17, 15), 2.0, 2.0)
        p.drawLine(QPointF(12, 3), QPointF(12, 21))
    elif kind == "search":
        p.drawEllipse(QRectF(4, 4, 12, 12))
        p.drawLine(QPointF(14.5, 14.5), QPointF(19.5, 19.5))
    elif kind == "branch":
        # Classic VCS branch with smooth cubic Bezier fork
        p.drawEllipse(QPointF(7, 6), 2.2, 2.2)
        p.drawEllipse(QPointF(7, 18), 2.2, 2.2)
        p.drawEllipse(QPointF(17, 8), 2.2, 2.2)
        p.drawLine(QPointF(7, 8.2), QPointF(7, 15.8))
        path = QPainterPath()
        path.moveTo(7, 15.5)
        path.cubicTo(7, 11.5, 17, 13.5, 17, 10.2)
        p.drawPath(path)
    elif kind == "restore":
        # Smooth counter-clockwise history arrow
        p.drawArc(QRectF(4.5, 4.5, 15, 15), 40 * 16, 275 * 16)
        p.drawLine(QPointF(4.5, 5.0), QPointF(4.5, 9.5))
        p.drawLine(QPointF(4.5, 9.5), QPointF(9.0, 9.5))

    p.end()
    return QIcon(pix)


class BacktrackMainWindow(QMainWindow):
    """Main Backtrack desktop window."""

    NAV_ITEMS = [
        ("timeline", "Timeline", "Ctrl+1"),
        ("compare", "Compare", "Ctrl+2"),
        ("search", "Search", "Ctrl+3"),
        ("branch", "Branch", "Ctrl+4"),
        ("restore", "Restore", "Ctrl+5"),
    ]

    def __init__(self, backend: FakeBackend) -> None:
        super().__init__()
        self.backend = backend
        self.runner = TaskRunner(self)
        self.runner.busy_changed.connect(self._on_busy_changed)
        self._is_narrow = False

        self.setWindowTitle("Backtrack — Version Control for Krita")
        self.setMinimumSize(500, 480)
        self.resize(1120, 720)

        # Generate placeholder PNGs in a writable directory (bundled when frozen)
        import sys as _sys
        if getattr(_sys, "frozen", False):
            _ph_dir = Path.home() / ".backtrack_sim" / "placeholders"
        else:
            _ph_dir = Path(__file__).parent / "resources" / "placeholders"
        ensure_placeholder_assets(self.backend.commits, _ph_dir)

        central = QWidget()
        self.setCentralWidget(central)
        main_v = QVBoxLayout(central)
        main_v.setContentsMargins(0, 0, 0, 0)
        main_v.setSpacing(0)

        # 1. Top Header Bar
        self._build_top_bar(main_v)

        # 2. Offline Banner (I10)
        self.offline_banner = OfflineBanner()
        self.offline_banner.retry_requested.connect(self._retry_reconnect)
        self.offline_banner.view_queue_requested.connect(lambda: self._open_sharing(0))
        main_v.addWidget(self.offline_banner)

        # 3. Pre-create bottom status bar widgets BEFORE screens run background tasks
        status_bar = self._create_status_bar()

        # 4. Body: Left Nav Rail (K3) + Stacked Screens
        body_h = QHBoxLayout()
        body_h.setContentsMargins(0, 0, 0, 0)
        body_h.setSpacing(0)

        self._build_nav_rail(body_h)

        self.stack = QStackedWidget()
        self.timeline_screen = TimelineScreen(self.backend, self.runner)
        self.compare_screen = CompareScreen(self.backend, self.runner)
        self.search_screen = SearchScreen(self.backend, self.runner)
        self.branches_screen = BranchesScreen(self.backend, self.runner)
        self.restore_screen = RestoreScreen(self.backend, self.runner)

        self.stack.addWidget(self.timeline_screen)  # 0: Timeline (default)
        self.stack.addWidget(self.compare_screen)   # 1: Compare
        self.stack.addWidget(self.search_screen)    # 2: Search
        self.stack.addWidget(self.branches_screen)  # 3: Branch
        self.stack.addWidget(self.restore_screen)   # 4: Restore
        body_h.addWidget(self.stack, 1)

        main_v.addLayout(body_h, 1)

        # 5. Attach bottom Background Progress & Status Bar (L1)
        main_v.addWidget(status_bar)

        # Cross-screen signals
        self._compare_return_idx: Optional[int] = None
        self.timeline_screen.compare_requested.connect(lambda cid: self._go_compare_commit(cid, return_idx=0))
        self.timeline_screen.restore_requested.connect(self._go_restore_commit)
        self.timeline_screen.branch_from_requested.connect(self._go_new_branch_from)
        self.timeline_screen.data_changed.connect(self._refresh_all)

        self.search_screen.compare_requested.connect(lambda cid: self._go_compare_commit(cid, return_idx=2))
        self.search_screen.restore_requested.connect(self._go_restore_commit)
        self.search_screen.open_timeline_requested.connect(lambda: self._navigate(0))

        self.compare_screen.back_requested.connect(self._return_from_compare)

        self.branches_screen.branches_changed.connect(self._refresh_all)
        self.branches_screen.open_merge_requested.connect(self._open_merge_dialog)
        self.branches_screen.go_to_commit_requested.connect(lambda: self._navigate(0))

        self.restore_screen.check_project_requested.connect(self._run_check_project)

        # Keyboard shortcuts (K4 + Facilitator hotkeys)
        self._bind_shortcuts()

        # Apply persisted text scale & refresh header
        self._apply_text_scale(self.backend.text_scale)
        self._navigate(0)
        self._refresh_header()

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------
    def _build_top_bar(self, parent_layout: QVBoxLayout) -> None:
        bar = QFrame()
        bar.setObjectName("TopBar")
        hl = QHBoxLayout(bar)
        hl.setContentsMargins(12, 8, 12, 8)
        hl.setSpacing(8)

        lbl_brand = QLabel("Backtrack")
        lbl_brand.setObjectName("BrandTitle")
        hl.addWidget(lbl_brand)

        # Project menu (A1–A6, L3)
        self.btn_project = QPushButton("Project ▾")
        self.btn_project.setAccessibleName("Project menu")
        proj_menu = QMenu(self)
        act_open = QAction("Open project... (A2)", self)
        act_open.triggered.connect(self._open_project_dialog)
        proj_menu.addAction(act_open)

        act_new = QAction("New project... (A1)", self)
        act_new.triggered.connect(self._new_project_dialog)
        proj_menu.addAction(act_new)

        act_clone = QAction("Clone from server... (A3)", self)
        act_clone.triggered.connect(self._clone_project_dialog)
        proj_menu.addAction(act_clone)

        proj_menu.addSeparator()

        act_settings = QAction("Project settings... (A4)", self)
        act_settings.triggered.connect(self._open_settings_dialog)
        proj_menu.addAction(act_settings)

        act_ignore = QAction("Ignore rules... (A5)", self)
        act_ignore.triggered.connect(self._open_ignore_dialog)
        proj_menu.addAction(act_ignore)

        act_relink = QAction("Relink missing .kra... (A6)", self)
        act_relink.triggered.connect(self._open_relink_dialog)
        proj_menu.addAction(act_relink)

        proj_menu.addSeparator()

        act_check = QAction("Check project health (L3)", self)
        act_check.triggered.connect(self._run_check_project)
        proj_menu.addAction(act_check)

        self.btn_project.setMenu(proj_menu)
        hl.addWidget(self.btn_project)

        self.lbl_project_info = QLabel("")
        self.lbl_project_info.setObjectName("SubTitle")
        hl.addWidget(self.lbl_project_info)

        self.lbl_branch_pill = QLabel("main")
        self.lbl_branch_pill.setObjectName("BranchPill")
        hl.addWidget(self.lbl_branch_pill)

        hl.addStretch(1)

        # Quick text scale control (K2: 100%–200%)
        lbl_sz = QLabel("Text:")
        lbl_sz.setObjectName("MutedText")
        hl.addWidget(lbl_sz)

        self.combo_scale = QComboBox()
        self.combo_scale.setAccessibleName("Text size scale percentage")
        for pct in (100, 125, 150, 175, 200):
            self.combo_scale.addItem(f"{pct}%", pct)
        self.combo_scale.currentIndexChanged.connect(self._on_scale_combo_changed)
        hl.addWidget(self.combo_scale)

        # I7 Ahead/behind + Pull / Push / Share
        self.lbl_sync_counts = QLabel("")
        self.lbl_sync_counts.setObjectName("MutedText")
        hl.addWidget(self.lbl_sync_counts)

        btn_pull = QPushButton("Pull")
        btn_pull.clicked.connect(self._quick_pull)
        hl.addWidget(btn_pull)

        btn_push = QPushButton("Push")
        btn_push.setObjectName("PrimaryButton")
        btn_push.clicked.connect(self._quick_push)
        hl.addWidget(btn_push)

        btn_share = QPushButton("Share / Team")
        btn_share.clicked.connect(lambda: self._open_sharing(0))
        hl.addWidget(btn_share)

        btn_guide = QPushButton("? Guide")
        btn_guide.setAccessibleName("Open quick user guide")
        btn_guide.setToolTip("Open Quick User Guide (F1)")
        btn_guide.clicked.connect(self._open_user_guide)
        hl.addWidget(btn_guide)

        parent_layout.addWidget(bar)

    def _build_nav_rail(self, parent_layout: QHBoxLayout) -> None:
        self.nav_rail = QFrame()
        self.nav_rail.setObjectName("NavRail")
        self.nav_rail.setMinimumWidth(104)
        vl = QVBoxLayout(self.nav_rail)
        vl.setContentsMargins(8, 12, 8, 12)
        vl.setSpacing(8)

        self.nav_buttons: list[QToolButton] = []
        for idx, (icon_kind, label, shortcut) in enumerate(self.NAV_ITEMS):
            btn = QToolButton()
            btn.setObjectName("NavButton")
            btn.setText(label)
            btn.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            btn.setIcon(make_nav_icon(icon_kind, active=False, size=32))
            btn.setIconSize(QSize(28, 28))
            btn.setMinimumSize(86, 70)
            btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            btn.setToolTip(f"{label} ({shortcut})")
            btn.setAccessibleName(f"{label} screen ({shortcut})")
            btn.clicked.connect(lambda _c=False, i=idx: self._navigate(i))
            vl.addWidget(btn)
            self.nav_buttons.append(btn)

        vl.addStretch(1)

        btn_check = QPushButton("Check\nproject")
        btn_check.setToolTip("Run plain-language repository health check (L3)")
        btn_check.clicked.connect(self._run_check_project)
        vl.addWidget(btn_check)

        parent_layout.addWidget(self.nav_rail)

    def _create_status_bar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("TopBar")
        hl = QHBoxLayout(bar)
        hl.setContentsMargins(12, 6, 12, 6)
        hl.setSpacing(10)

        self.lbl_status = QLabel("Ready")
        self.lbl_status.setObjectName("MutedText")
        hl.addWidget(self.lbl_status, 1)

        self.global_progress = QProgressBar()
        self.global_progress.setMaximumWidth(220)
        self.global_progress.setVisible(False)
        hl.addWidget(self.global_progress)
        return bar

    def _bind_shortcuts(self) -> None:
        for idx in range(len(self.NAV_ITEMS)):
            sc = QShortcut(QKeySequence(f"Ctrl+{idx + 1}"), self)
            sc.activated.connect(lambda i=idx: self._navigate(i))

        QShortcut(QKeySequence("Ctrl++"), self).activated.connect(lambda: self._step_scale(25))
        QShortcut(QKeySequence("Ctrl+="), self).activated.connect(lambda: self._step_scale(25))
        QShortcut(QKeySequence("Ctrl+-"), self).activated.connect(lambda: self._step_scale(-25))
        QShortcut(QKeySequence("Ctrl+0"), self).activated.connect(lambda: self._apply_text_scale(100))

        QShortcut(QKeySequence("F1"), self).activated.connect(self._open_user_guide)

        # Hidden Facilitator / WoZ hotkeys
        QShortcut(QKeySequence("F9"), self).activated.connect(self._hotkey_inject_failure)
        QShortcut(QKeySequence("F10"), self).activated.connect(self._hotkey_toggle_offline)
        QShortcut(QKeySequence("F11"), self).activated.connect(self._hotkey_toggle_rejected_push)
        QShortcut(QKeySequence("F12"), self).activated.connect(self._open_facilitator_panel)

    # ------------------------------------------------------------------
    # Navigation & Responsive Layout
    # ------------------------------------------------------------------
    def _navigate(self, index: int, *, refresh: bool = True) -> None:
        self.stack.setCurrentIndex(index)
        icon_px = int(round(28 * (0.7 + 0.3 * (self.backend.text_scale / 100.0))))
        for i, btn in enumerate(self.nav_buttons):
            active = i == index
            btn.setProperty("active", "true" if active else "false")
            btn.setIcon(make_nav_icon(self.NAV_ITEMS[i][0], active=active, size=max(32, icon_px)))
            btn.setIconSize(QSize(icon_px, icon_px))
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        if not refresh:
            return
        if index == 0:
            self.timeline_screen.refresh_filters()
        elif index == 1:
            self.compare_screen.refresh_commits_list()
        elif index == 3:
            self.branches_screen.refresh_branches()
        elif index == 4:
            self.restore_screen.refresh_versions()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        narrow = event.size().width() < 860
        if narrow != self._is_narrow:
            self._is_narrow = narrow
            self.timeline_screen.set_narrow_mode(narrow)
            self.compare_screen.set_narrow_mode(narrow)

    # ------------------------------------------------------------------
    # Text Scaling (K2: 100%–200%)
    # ------------------------------------------------------------------
    def _step_scale(self, delta: int) -> None:
        new_scale = max(100, min(200, self.backend.text_scale + delta))
        self._apply_text_scale(new_scale)

    def _on_scale_combo_changed(self) -> None:
        pct = self.combo_scale.currentData()
        if pct:
            self._apply_text_scale(int(pct))

    def _apply_text_scale(self, scale_pct: int) -> None:
        scale_pct = max(100, min(200, int(scale_pct)))
        self.backend.text_scale = scale_pct
        self.backend.save_persisted_settings()

        app = QApplication.instance()
        if app:
            app.setStyleSheet(build_stylesheet(scale_pct))

        self.combo_scale.blockSignals(True)
        idx = self.combo_scale.findData(scale_pct)
        if idx >= 0:
            self.combo_scale.setCurrentIndex(idx)
        self.combo_scale.blockSignals(False)

        self.timeline_screen.refresh_after_scale()
        # Scale sidebar icons cleanly with text size
        icon_px = int(round(28 * (0.7 + 0.3 * (scale_pct / 100.0))))
        cur_idx = self.stack.currentIndex()
        for i, btn in enumerate(self.nav_buttons):
            btn.setIcon(make_nav_icon(self.NAV_ITEMS[i][0], active=(i == cur_idx), size=max(32, icon_px)))
            btn.setIconSize(QSize(icon_px, icon_px))
            btn.setMinimumHeight(int(round(70 * (0.75 + 0.25 * (scale_pct / 100.0)))))

    # ------------------------------------------------------------------
    # Cross-Screen Handlers
    # ------------------------------------------------------------------
    def _go_compare_commit(self, commit_id: str, return_idx: Optional[int] = None) -> None:
        self._compare_return_idx = return_idx
        label = "Search" if return_idx == 2 else ("Timeline" if return_idx == 0 else None)
        self.compare_screen.set_return_target(label)
        self._navigate(1, refresh=False)
        self.compare_screen.compare_with_latest(commit_id)

    def _return_from_compare(self) -> None:
        target = self._compare_return_idx if self._compare_return_idx is not None else 2
        self._compare_return_idx = None
        self.compare_screen.set_return_target(None)
        self._navigate(target, refresh=False)

    def _open_user_guide(self) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle("Quick User Guide — Backtrack")
        dlg.setMinimumWidth(520)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(18, 18, 18, 18)
        lay.setSpacing(10)

        hdr = QLabel("Welcome to Backtrack")
        hdr.setObjectName("PageTitle")
        lay.addWidget(hdr)

        intro = QLabel(
            "Backtrack keeps track of your Krita (.kra) animation versions safely without overwriting your current work."
        )
        intro.setObjectName("MutedText")
        intro.setWordWrap(True)
        lay.addWidget(intro)

        steps = [
            ("1. Timeline & Save (Ctrl+1)", "See all saved versions newest-first. After saving in Krita, add a short note in the Changes panel and click Commit version (or press Ctrl+Enter)."),
            ("2. Search by Description (Ctrl+3)", "Type what you remember in English or Indonesian. Search reads commit notes and layer names (not pixels). Use the Date filter for time ranges, click any ranked thumbnail directly to inspect it, and always check the preview before clicking Yes."),
            ("3. Compare Versions (Ctrl+2)", "Inspect subtle visual edits side by side or with the keyboard-operable Overlay slider (←/→ arrows). Use the Back button to jump straight back to Search."),
            ("4. Safe Restore (Ctrl+5)", "Restoring always writes a new .kra copy beside your active file—your current work and full history stay untouched."),
            ("5. Accessibility", "Use the Text dropdown (100%–200%) or Ctrl++ / Ctrl+- to scale text, and navigate every screen with the keyboard."),
        ]
        for heading, body in steps:
            card = QFrame()
            card.setObjectName("Card")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(12, 8, 12, 8)
            cl.setSpacing(3)
            h_lbl = QLabel(heading)
            h_lbl.setObjectName("SubTitle")
            b_lbl = QLabel(body)
            b_lbl.setWordWrap(True)
            cl.addWidget(h_lbl)
            cl.addWidget(b_lbl)
            lay.addWidget(card)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        btn_ok = QPushButton("Got it")
        btn_ok.setObjectName("PrimaryButton")
        btn_ok.clicked.connect(dlg.accept)
        btn_row.addWidget(btn_ok)
        lay.addLayout(btn_row)
        dlg.exec()

    def _go_restore_commit(self, commit_id: str) -> None:
        self._navigate(4)
        self.restore_screen.select_and_prompt(commit_id)

    def _go_new_branch_from(self, commit_id: str) -> None:
        self._navigate(3)
        self.branches_screen.open_new_branch_dialog(start_commit_id=commit_id)

    def _open_merge_dialog(self) -> None:
        dlg = MergeDialog(self.backend, self.runner, self)
        if dlg.exec() == QDialog.Accepted:
            self._refresh_all()
            self._navigate(0)
            self.lbl_status.setText("Merge committed to timeline.")

    def _refresh_all(self) -> None:
        self._refresh_header()
        self.timeline_screen.refresh_filters()
        self.timeline_screen.reload_timeline()
        self.branches_screen.refresh_branches()
        self.restore_screen.refresh_versions()

    def _refresh_header(self) -> None:
        cur_branch = self.backend.branches.get("current_branch", "main")
        self.lbl_project_info.setText(self.backend.kra_file)
        self.lbl_branch_pill.setText(cur_branch)
        st = self.backend.get_team_state()
        self.lbl_sync_counts.setText(f"{st.get('ahead', 0)} to push · {st.get('behind', 0)} to pull")
        self.offline_banner.update_state(st.get("offline", False), len(st.get("queued_pushes", [])))

    def _on_busy_changed(self, busy: bool, pct: int, msg: str) -> None:
        if not hasattr(self, "global_progress"):
            return
        self.global_progress.setVisible(busy)
        self.global_progress.setValue(pct)
        self.lbl_status.setText(msg)

    # ------------------------------------------------------------------
    # Top-bar Dialogs & Quick Actions
    # ------------------------------------------------------------------
    def _open_project_dialog(self) -> None:
        dlg = OpenProjectDialog(self.backend, self.runner, self)
        res = dlg.exec()
        if res == QDialog.Accepted:
            self._refresh_all()
        elif dlg.selected_action == "new":
            self._new_project_dialog()
        elif dlg.selected_action == "clone":
            self._clone_project_dialog()
        elif dlg.selected_action == "relink":
            self._open_relink_dialog()

    def _new_project_dialog(self) -> None:
        dlg = NewProjectDialog(self.backend, self.runner, self)
        if dlg.exec() == QDialog.Accepted:
            self._refresh_all()

    def _clone_project_dialog(self) -> None:
        dlg = CloneProjectDialog(self.backend, self.runner, self)
        if dlg.exec() == QDialog.Accepted:
            self._refresh_all()

    def _open_settings_dialog(self) -> None:
        dlg = ProjectSettingsDialog(self.backend, self.runner, self)
        dlg.settings_applied.connect(self._apply_text_scale)
        if dlg.exec() == QDialog.Accepted:
            self._refresh_header()

    def _open_ignore_dialog(self) -> None:
        IgnoreRulesDialog(self.backend, self.runner, self).exec()

    def _open_relink_dialog(self) -> None:
        dlg = RelinkDialog(self.backend, self.runner, self)
        if dlg.exec() == QDialog.Accepted:
            self._refresh_header()

    def _open_sharing(self, tab_idx: int = 0) -> None:
        dlg = SharingDialog(self.backend, self.runner, initial_tab=tab_idx, parent=self)
        dlg.state_changed.connect(self._refresh_header)
        dlg.open_merge_requested.connect(self._open_merge_dialog)
        dlg.exec()
        self._refresh_header()

    def _quick_push(self) -> None:
        self.runner.run(
            self.backend.push,
            label="Pushing to server...",
            on_success=lambda res: (
                self._refresh_header(),
                QMessageBox.information(
                    self,
                    "Push finished",
                    f"{res['pushed_count']} version(s) sent to '{res['branch']}'. Your team can pull them now.",
                ),
            ),
            on_error=lambda exc: show_error_dialog(
                self, exc, on_retry=self._quick_push, on_pull_now=self._quick_pull
            ),
        )

    def _quick_pull(self) -> None:
        self.runner.run(
            self.backend.pull,
            label="Pulling from server...",
            on_success=self._on_quick_pull_done,
            on_error=lambda exc: show_error_dialog(self, exc, on_retry=self._quick_pull),
        )

    def _on_quick_pull_done(self, res: dict) -> None:
        self._refresh_header()
        if res["merge_needed"]:
            ans = QMessageBox.question(
                self,
                "Merge needed after Pull",
                f"{res['message']}\n\nOpen the Merge screen now?",
            )
            if ans == QMessageBox.Yes:
                self._open_merge_dialog()
        else:
            QMessageBox.information(self, "Pull complete", res["message"])

    def _retry_reconnect(self) -> None:
        self.backend.offline = False
        self._refresh_header()
        self.lbl_status.setText("Reconnected to team server.")

    def _run_check_project(self) -> None:
        self.runner.run(
            self.backend.check_project_health,
            label="Checking project health...",
            on_success=self._show_health_report,
            on_error=lambda exc: show_error_dialog(self, exc, on_retry=self._run_check_project),
        )

    def _show_health_report(self, report: dict) -> None:
        body = report["summary"] + "\n\n"
        if report["issues"]:
            body += "\n".join(f"• {issue}" for issue in report["issues"])
        else:
            body += "No problems found."
        QMessageBox.information(self, "Project health check (L3)", body)

    # ------------------------------------------------------------------
    # Facilitator / WoZ Hotkeys (F9–F12)
    # ------------------------------------------------------------------
    def _hotkey_inject_failure(self) -> None:
        self.backend.fail_next_call = True
        self.lbl_status.setText("[Sim] Next backend call will fail (F9).")

    def _hotkey_toggle_offline(self) -> None:
        self.backend.offline = not self.backend.offline
        self._refresh_header()

    def _hotkey_toggle_rejected_push(self) -> None:
        self.backend.simulate_rejected_push = not self.backend.simulate_rejected_push
        state = "ON" if self.backend.simulate_rejected_push else "OFF"
        self.lbl_status.setText(f"[Sim] Rejected push simulation: {state} (F11).")

    def _open_facilitator_panel(self) -> None:
        dlg = FacilitatorDialog(self.backend, self)
        if dlg.exec() == QDialog.Accepted:
            self._refresh_all()


MainWindow = BacktrackMainWindow


def main() -> None:
    app = QApplication(sys.argv)
    app.setApplicationName("Backtrack")
    backend = FakeBackend()
    window = BacktrackMainWindow(backend)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
