"""H1 Search Box (P1), H2 Results List (P1), H3 Mandatory Result Check (P1), H4 Offline Model Status (P2).

Hard constraints from PR-A_HCI_Group5.pdf §3.2, §3.3, §4:
- Strictly READ-ONLY: search never mutates files.
- Disclaimer under search box: "Search reads notes and layer names, not the drawing."
- Date filter next to search box + line: "Time words like 'yesterday' are not understood yet. Use the date filter."
- Every result shows:
  - "AI suggestion" label + position ("Result 1 of N")
  - Plain-language score word + numeric score (visually de-emphasised for Bob Ross, visible for David Bowie)
  - Large preview + text alt + Compare button
  - Time, author, commit note (or "No note"), changed layers
  - "Why it matched" sentence naming matched field & exact original words (EN/ID)
  - Mandatory "Is this the one? Yes / No" check — NO Restore button on the card!
- Answering "No" shows the next result and changes nothing.
- Answering "Yes" opens the normal Restore confirmation dialog (F1).
- Low-score / empty fallback: "No relevant match found" + button to open Timeline.
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from anigit_gui.core.art_generator import render_commit_pixmap
from anigit_gui.fake_backend import FakeBackend
from anigit_gui.core.theme import format_change_chip, tag_badge_style
from anigit_gui.dialogs.error_dialog import show_error_dialog
from anigit_gui.core.workers import TaskRunner


class SearchScreen(QWidget):
    compare_requested = Signal(str)
    restore_requested = Signal(str)
    open_timeline_requested = Signal()

    def __init__(
        self,
        backend: FakeBackend,
        runner: TaskRunner,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.backend = backend
        self.runner = runner
        self._results: list[dict] = []
        self._current_idx: int = 0
        self._rejected_ids: set[str] = set()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        root = QVBoxLayout(body)
        root.setContentsMargins(16, 14, 16, 16)
        root.setSpacing(10)

        # Header + H4 Offline local model badge
        hdr = QHBoxLayout()
        title = QLabel("Search your history")
        title.setObjectName("PageTitle")
        hdr.addWidget(title)
        hdr.addStretch(1)

        self.lbl_offline_ai = QLabel("Local search index ready")
        self.lbl_offline_ai.setObjectName("MutedText")
        hdr.addWidget(self.lbl_offline_ai)
        root.addLayout(hdr)

        # H1 Search bar + Date filter (Limit 5)
        bar = QHBoxLayout()
        bar.setSpacing(8)

        self.edit_query = QLineEdit()
        self.edit_query.setPlaceholderText(
            'Describe the version (English or Indonesian), e.g. "when I changed the hair" or "ganti warna rambut"'
        )
        self.edit_query.setAccessibleName("Search history by description")
        self.edit_query.returnPressed.connect(self.run_search)
        bar.addWidget(self.edit_query, 3)

        self.combo_date = QComboBox()
        self.combo_date.setAccessibleName("Date filter for search")
        self.combo_date.addItem("Any date", None)
        self.combo_date.addItem("Last 24 hours", 1)
        self.combo_date.addItem("Last 7 days", 7)
        self.combo_date.addItem("Last 30 days", 30)
        bar.addWidget(self.combo_date, 1)

        self.btn_search = QPushButton("Search")
        self.btn_search.setObjectName("PrimaryButton")
        self.btn_search.clicked.connect(self.run_search)
        bar.addWidget(self.btn_search)
        root.addLayout(bar)

        # Required Disclaimers (Report §3.3 Limits 1 & 5)
        lbl_disc1 = QLabel(
            "Search reads notes and layer names, not the drawing. "
            "Time words like 'yesterday' are not understood yet — use the date filter."
        )
        lbl_disc1.setObjectName("MutedText")
        lbl_disc1.setWordWrap(True)
        root.addWidget(lbl_disc1)

        # Time-word runtime hint (shown prominently if query contains "yesterday", "before", etc.)
        self.lbl_time_warn = QLabel(
            "Notice: Your search included a time word. The AI treats time words as ordinary text — "
            "use the date filter next to the search box to narrow by date."
        )
        self.lbl_time_warn.setObjectName("WarningBox")
        self.lbl_time_warn.setWordWrap(True)
        self.lbl_time_warn.setVisible(False)
        root.addWidget(self.lbl_time_warn)

        # H3 Focused "Is this the one?" active suggestion card
        self.active_container = QVBoxLayout()
        self.active_container.setSpacing(10)
        root.addLayout(self.active_container)

        # H2 Ranked results overview list (lets user inspect ranking without bypassing Yes/No)
        self.lbl_all_hdr = QLabel("All AI suggestions for this search")
        self.lbl_all_hdr.setObjectName("SectionTitle")
        self.lbl_all_hdr.setVisible(False)
        root.addWidget(self.lbl_all_hdr)

        self.results_container = QVBoxLayout()
        self.results_container.setSpacing(8)
        root.addLayout(self.results_container)

        root.addStretch(1)
        scroll.setWidget(body)
        outer.addWidget(scroll)

        self._show_initial_prompt()

    def _clear_layout(self, lay: QVBoxLayout) -> None:
        while lay.count():
            item = lay.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

    def _show_initial_prompt(self) -> None:
        self._clear_layout(self.active_container)
        self._clear_layout(self.results_container)
        self.lbl_all_hdr.setVisible(False)
        info = QLabel(
            "Type a description above and press Search, or browse the Timeline directly. "
            "Try queries like: \"when I changed the hair\", \"brown hair\", \"ganti warna rambut\", or \"yesterday\"."
        )
        info.setObjectName("MutedText")
        info.setWordWrap(True)
        self.active_container.addWidget(info)

    def run_search(self) -> None:
        query = self.edit_query.text().strip()
        if not query:
            self._show_initial_prompt()
            return
        date_days = self.combo_date.currentData()
        self.btn_search.setEnabled(False)

        self.runner.run(
            self.backend.search_commits,
            query,
            date_days=date_days,
            label="Searching local commit index...",
            on_success=self._on_results,
            on_error=self._on_error,
        )

    def _on_error(self, exc: Exception) -> None:
        self.btn_search.setEnabled(True)
        show_error_dialog(self, exc, on_retry=self.run_search)

    def _on_results(self, payload: dict) -> None:
        self.btn_search.setEnabled(True)
        self._results = payload.get("results", [])
        self._current_idx = 0
        self._rejected_ids.clear()
        self.lbl_time_warn.setVisible(bool(payload.get("time_word_detected")))
        self._render_results()

    def _render_results(self) -> None:
        self._clear_layout(self.active_container)
        self._clear_layout(self.results_container)

        if not self._results:
            self.lbl_all_hdr.setVisible(False)
            self._show_no_match_fallback(
                "No relevant match found",
                "None of your saved commit notes or layer names scored above the match cut-off. "
                "Remember: search only reads notes and layer names, not the drawing itself.",
            )
            return

        # If user answered No to all results
        if self._current_idx >= len(self._results):
            self._show_no_match_fallback(
                "No more AI suggestions",
                "You answered No to all suggestions for this search. Nothing was changed. "
                "Try different words, adjust the date filter, or browse the Timeline.",
            )
        else:
            self._render_active_check_card(self._current_idx)

        # Compact ranked switcher list (flat hairline rows, highlights active candidate)
        self.lbl_all_hdr.setText(f"Ranked suggestions ({len(self._results)})")
        self.lbl_all_hdr.setVisible(True)
        self.results_container.setSpacing(0)
        total = len(self._results)
        for idx, item in enumerate(self._results):
            c = item["commit"]
            is_active = idx == self._current_idx
            is_rejected = c["id"] in self._rejected_ids

            row_frame = QFrame()
            row_frame.setObjectName("LayerRow")
            if is_active:
                row_frame.setStyleSheet(
                    "QFrame#LayerRow { background-color: #242220; border: none; "
                    "border-left: 3px solid #e5a93c; border-bottom: 1px solid #35332f; }"
                )

            row = QHBoxLayout(row_frame)
            row.setContentsMargins(10, 8, 10, 8)
            row.setSpacing(12)

            # Rank number
            rank_lbl = QLabel(f"#{idx + 1}")
            rank_lbl.setStyleSheet(
                "color: #e5b24c; font-weight: 700;" if is_active else "color: #8c867e; font-weight: 600;"
            )
            rank_lbl.setFixedWidth(26)
            row.addWidget(rank_lbl)

            # Make entire row & thumbnail directly clickable (P2 user-testing fix)
            if not is_active:
                row_frame.setCursor(Qt.PointingHandCursor)
                row_frame.setToolTip("Click to inspect this suggestion")
                row_frame.mousePressEvent = lambda ev, i=idx: self._jump_to_result(i)

            # Compact thumbnail
            thumb = QLabel()
            thumb.setPixmap(render_commit_pixmap(c, 68, 44, badge_text=c["id"]))
            thumb.setFixedSize(68, 44)
            thumb.setToolTip(c.get("alt_text", ""))
            if not is_active:
                thumb.setCursor(Qt.PointingHandCursor)
            row.addWidget(thumb)

            # Title + compact meta
            col = QVBoxLayout()
            col.setSpacing(2)
            note_text = c.get("note") or "No note"
            title_lbl = QLabel(note_text)
            if not c.get("note"):
                title_lbl.setStyleSheet("font-style: italic; color: #bfb9b0;")
            elif is_active:
                title_lbl.setStyleSheet("font-weight: 600; color: #f4f1ec;")
            title_lbl.setWordWrap(True)
            col.addWidget(title_lbl)

            sub_lbl = QLabel(f"{c['id']} · {c['author']} · {c['timestamp']} · {item['why_matched']}")
            sub_lbl.setObjectName("MutedText")
            sub_lbl.setWordWrap(True)
            col.addWidget(sub_lbl)
            row.addLayout(col, 1)

            # Score column (right-aligned)
            score_col = QVBoxLayout()
            score_col.setSpacing(1)
            s_lbl = QLabel(f"{item['strength']} ({item['score']:.2f})")
            s_lbl.setObjectName("ScoreMuted")
            s_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            score_col.addWidget(s_lbl)
            if is_rejected:
                rej = QLabel("Skipped")
                rej.setStyleSheet("color: #8c867e; font-size: 8.5pt;")
                rej.setAlignment(Qt.AlignRight)
                score_col.addWidget(rej)
            row.addLayout(score_col)

            if is_active:
                active_tag = QLabel("Viewing")
                active_tag.setStyleSheet("color: #e5b24c; font-weight: 600; padding: 0 8px;")
                row.addWidget(active_tag)
            else:
                btn_inspect = QPushButton("Inspect")
                btn_inspect.setObjectName("SubtleButton")
                btn_inspect.clicked.connect(lambda _ch=False, i=idx: self._jump_to_result(i))
                row.addWidget(btn_inspect)

            self.results_container.addWidget(row_frame)

    def _jump_to_result(self, idx: int) -> None:
        self._current_idx = idx
        self._render_results()

    def _render_active_check_card(self, idx: int) -> None:
        item = self._results[idx]
        c = item["commit"]
        total = len(self._results)

        card = QFrame()
        card.setObjectName("Card")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)

        # 1. Clean Header Strip (strictly scoped to QFrame#SearchCardHeader so styles never leak to children)
        hdr_frame = QFrame()
        hdr_frame.setObjectName("SearchCardHeader")
        hdr_frame.setStyleSheet(
            "QFrame#SearchCardHeader { background-color: #1b1a18; border: none; "
            "border-bottom: 1px solid #35332f; border-top-left-radius: 4px; border-top-right-radius: 4px; }"
        )
        hdr = QHBoxLayout(hdr_frame)
        hdr.setContentsMargins(16, 12, 16, 12)
        hdr.setSpacing(10)

        note = c.get("note") or "No note"
        lbl_title = QLabel(note)
        lbl_title.setObjectName("PageTitle")
        if not c.get("note"):
            lbl_title.setStyleSheet("font-style: italic; color: #bfb9b0;")
        lbl_title.setWordWrap(True)
        hdr.addWidget(lbl_title, 1)

        ver_tag = QLabel(c["id"])
        ver_tag.setObjectName("BranchPill")
        hdr.addWidget(ver_tag)

        badge = QLabel("AI suggestion")
        badge.setObjectName("AiBadge")
        hdr.addWidget(badge)

        lbl_pos = QLabel(f"Result {idx + 1} of {total} · {item['strength']} ({item['score']:.2f})")
        lbl_pos.setObjectName("ScoreMuted")
        hdr.addWidget(lbl_pos)
        cl.addWidget(hdr_frame)

        # 2. Two-Column Body: Visual Preview (Left) | Structured Facts & Layers (Right)
        body = QWidget()
        body_lay = QHBoxLayout(body)
        body_lay.setContentsMargins(16, 16, 16, 16)
        body_lay.setSpacing(18)

        # Left column: Preview canvas + quiet caption
        left_col = QVBoxLayout()
        left_col.setSpacing(6)
        img_wrap = QFrame()
        img_wrap.setObjectName("PreviewCanvas")
        img_wrap.setStyleSheet(
            "QFrame#PreviewCanvas { background-color: #0d0c0b; border: 1px solid #2f2d2a; border-radius: 4px; }"
        )
        iw_lay = QVBoxLayout(img_wrap)
        iw_lay.setContentsMargins(8, 8, 8, 8)
        img = QLabel()
        img.setAlignment(Qt.AlignCenter)
        img.setPixmap(render_commit_pixmap(c, 300, 190))
        img.setToolTip(c.get("alt_text", ""))
        img.setAccessibleDescription(c.get("alt_text", ""))
        iw_lay.addWidget(img)
        left_col.addWidget(img_wrap)

        lbl_alt = QLabel(c.get("alt_text", ""))
        lbl_alt.setObjectName("MutedText")
        lbl_alt.setStyleSheet("font-style: italic;")
        lbl_alt.setWordWrap(True)
        left_col.addWidget(lbl_alt)
        left_col.addStretch(1)
        body_lay.addLayout(left_col, 4)

        # Right column: Clean Key-Value Fact Rows (VBox of HBox so wrapped text NEVER clips)
        right_col = QVBoxLayout()
        right_col.setSpacing(10)

        facts_box = QVBoxLayout()
        facts_box.setSpacing(6)
        facts = [
            ("AUTHOR", c["author"], False),
            ("SAVED", c["timestamp"], False),
            ("BRANCH", c["branch"], False),
            ("MATCHED", item["why_matched"], True),
        ]
        for k_text, v_text, highlight in facts:
            f_row = QHBoxLayout()
            f_row.setSpacing(12)
            k_lbl = QLabel(k_text)
            k_lbl.setFixedWidth(74)
            k_lbl.setStyleSheet("color: #8c867e; font-size: 8pt; font-weight: 600; letter-spacing: 0.4px;")
            v_lbl = QLabel(v_text)
            v_lbl.setWordWrap(True)
            if highlight:
                v_lbl.setStyleSheet("color: #e5b24c; font-weight: 500;")
            f_row.addWidget(k_lbl, 0, Qt.AlignTop)
            f_row.addWidget(v_lbl, 1, Qt.AlignTop)
            facts_box.addLayout(f_row)
        right_col.addLayout(facts_box)

        # Flat changed layers section
        layers_hdr = QLabel("CHANGED LAYERS")
        layers_hdr.setStyleSheet(
            "color: #8c867e; font-size: 8pt; font-weight: 600; letter-spacing: 0.4px; padding-top: 4px;"
        )
        right_col.addWidget(layers_hdr)

        layers_box = QVBoxLayout()
        layers_box.setSpacing(0)
        for l in c.get("changed_layers", []):
            l_row = QFrame()
            l_row.setObjectName("LayerRow")
            lr = QHBoxLayout(l_row)
            lr.setContentsMargins(2, 5, 2, 5)
            lr.setSpacing(8)
            ln = QLabel(l["name"])
            ln.setWordWrap(True)
            lr.addWidget(ln, 1)
            lb = QLabel(format_change_chip(l["change"]))
            lb.setStyleSheet(tag_badge_style(l["change"], self.backend.text_scale))
            lb.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            lr.addWidget(lb, 0, Qt.AlignRight | Qt.AlignVCenter)
            layers_box.addWidget(l_row)
        right_col.addLayout(layers_box)
        right_col.addStretch(1)

        body_lay.addLayout(right_col, 6)
        cl.addWidget(body)

        # 3. Anchored Decision Footer (strictly scoped to QFrame#SearchHitlFooter so buttons keep their styles!)
        hitl = QFrame()
        hitl.setObjectName("SearchHitlFooter")
        hitl.setStyleSheet(
            "QFrame#SearchHitlFooter { background-color: #181715; border: none; "
            "border-top: 1px solid #35332f; border-bottom-left-radius: 4px; border-bottom-right-radius: 4px; }"
        )
        hl = QHBoxLayout(hitl)
        hl.setContentsMargins(16, 12, 16, 12)
        hl.setSpacing(10)

        q_col = QVBoxLayout()
        q_col.setSpacing(1)
        lbl_q = QLabel("Is this the one?")
        lbl_q.setObjectName("SubTitle")
        q_col.addWidget(lbl_q)
        lbl_sub = QLabel("Nothing changes until you confirm.")
        lbl_sub.setObjectName("MutedText")
        q_col.addWidget(lbl_sub)
        hl.addLayout(q_col, 1)

        btn_cmp = QPushButton("Compare")
        btn_cmp.clicked.connect(lambda: self.compare_requested.emit(c["id"]))
        hl.addWidget(btn_cmp)

        btn_no = QPushButton("No, show next")
        btn_no.clicked.connect(lambda: self._answer_no(c["id"]))
        hl.addWidget(btn_no)

        btn_yes = QPushButton("Yes, this is the one")
        btn_yes.setObjectName("PrimaryButton")
        btn_yes.clicked.connect(lambda: self._answer_yes(c["id"]))
        hl.addWidget(btn_yes)

        cl.addWidget(hitl)
        self.active_container.addWidget(card)

    def _answer_no(self, commit_id: str) -> None:
        """Answering No shows the next result and changes nothing."""
        self._rejected_ids.add(commit_id)
        self._current_idx += 1
        self._render_results()

    def _answer_yes(self, commit_id: str) -> None:
        """Answering Yes leads to the normal Restore confirmation (F1)."""
        self.restore_requested.emit(commit_id)

    def _show_no_match_fallback(self, heading: str, message: str) -> None:
        card = QFrame()
        card.setObjectName("Card")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(16, 16, 16, 16)
        cl.setSpacing(10)

        h = QLabel(heading)
        h.setObjectName("SectionTitle")
        cl.addWidget(h)

        m = QLabel(message)
        m.setWordWrap(True)
        cl.addWidget(m)

        btn_row = QHBoxLayout()
        btn_tl = QPushButton("Browse Timeline instead")
        btn_tl.setObjectName("PrimaryButton")
        btn_tl.clicked.connect(self.open_timeline_requested.emit)
        btn_row.addWidget(btn_tl)
        btn_row.addStretch(1)
        cl.addLayout(btn_row)

        self.active_container.addWidget(card)
