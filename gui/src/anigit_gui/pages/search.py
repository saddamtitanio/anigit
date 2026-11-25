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

        self.lbl_offline_ai = QLabel("Local AI ready (runs on this computer)")
        self.lbl_offline_ai.setObjectName("SuccessBox")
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
            "Search is read-only and never changes your files."
        )
        lbl_disc1.setObjectName("InfoBox")
        lbl_disc1.setWordWrap(True)
        root.addWidget(lbl_disc1)

        lbl_disc2 = QLabel(
            "Time words like 'yesterday' are not understood yet. Use the date filter."
        )
        lbl_disc2.setObjectName("MutedText")
        lbl_disc2.setWordWrap(True)
        root.addWidget(lbl_disc2)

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

        # Also show the ranked overview list so David Bowie can see all scores & reasons
        self.lbl_all_hdr.setVisible(True)
        total = len(self._results)
        for idx, item in enumerate(self._results):
            c = item["commit"]
            card = QFrame()
            card.setObjectName("Card")
            row = QHBoxLayout(card)
            row.setContentsMargins(10, 8, 10, 8)
            row.setSpacing(10)

            thumb = QLabel()
            thumb.setPixmap(render_commit_pixmap(c, 96, 62, badge_text=c["id"]))
            thumb.setFixedSize(96, 62)
            thumb.setToolTip(c.get("alt_text", ""))
            row.addWidget(thumb)

            col = QVBoxLayout()
            col.setSpacing(2)
            top = QHBoxLayout()
            badge = QLabel("AI suggestion")
            badge.setObjectName("AiBadge")
            top.addWidget(badge)
            pos = QLabel(f"Result {idx + 1} of {total}")
            pos.setObjectName("SubTitle")
            top.addWidget(pos)
            score_lbl = QLabel(f"{item['strength']} ({item['score']:.2f})")
            score_lbl.setObjectName("ScoreMuted")
            top.addWidget(score_lbl)
            if c["id"] in self._rejected_ids:
                rej = QLabel("Marked: No")
                rej.setObjectName("MutedText")
                top.addWidget(rej)
            top.addStretch(1)
            col.addLayout(top)

            note_lbl = QLabel(f"{c.get('note') or 'No note'}  ·  {c['author']} · {c['timestamp']}")
            note_lbl.setWordWrap(True)
            col.addWidget(note_lbl)

            why_lbl = QLabel(f"Why it matched: {item['why_matched']}")
            why_lbl.setObjectName("MutedText")
            why_lbl.setWordWrap(True)
            col.addWidget(why_lbl)

            row.addLayout(col, 1)

            btn_inspect = QPushButton("Check this one")
            btn_inspect.clicked.connect(lambda _ch=False, i=idx: self._jump_to_result(i))
            row.addWidget(btn_inspect)

            self.results_container.addWidget(card)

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
        cl.setContentsMargins(16, 14, 16, 14)
        cl.setSpacing(10)

        # Top row: AI suggestion badge + Result X of N + score
        top = QHBoxLayout()
        badge = QLabel("AI suggestion")
        badge.setObjectName("AiBadge")
        top.addWidget(badge)

        lbl_pos = QLabel(f"Result {idx + 1} of {total}")
        lbl_pos.setObjectName("SectionTitle")
        top.addWidget(lbl_pos)
        top.addStretch(1)

        lbl_score = QLabel(f"Match: {item['strength']}  (score: {item['score']:.2f})")
        lbl_score.setObjectName("ScoreMuted")
        top.addWidget(lbl_score)
        cl.addLayout(top)

        # Large preview image + alt text (Report §3.3 Limit 1, §4.2)
        img = QLabel()
        img.setAlignment(Qt.AlignCenter)
        img.setPixmap(render_commit_pixmap(c, 440, 280))
        img.setToolTip(c.get("alt_text", ""))
        img.setAccessibleDescription(c.get("alt_text", ""))
        cl.addWidget(img)

        lbl_alt = QLabel(f"Image description: {c.get('alt_text', '')}")
        lbl_alt.setObjectName("MutedText")
        lbl_alt.setWordWrap(True)
        cl.addWidget(lbl_alt)

        # Commit metadata & note
        note = c.get("note") or "No note"
        lbl_note = QLabel(f"Commit note: {note}")
        lbl_note.setObjectName("SubTitle")
        lbl_note.setWordWrap(True)
        cl.addWidget(lbl_note)

        lbl_meta = QLabel(f"Version {c['id']} · Author: {c['author']} · Time: {c['timestamp']} · Branch: {c['branch']}")
        lbl_meta.setObjectName("MutedText")
        lbl_meta.setWordWrap(True)
        cl.addWidget(lbl_meta)

        # Changed layers with badges
        lay_row = QHBoxLayout()
        lay_row.addWidget(QLabel("Changed layers:"))
        for l in c.get("changed_layers", []):
            b = QLabel(f"{format_change_chip(l['change'])} · {l['name']}")
            b.setStyleSheet(tag_badge_style(l["change"], self.backend.text_scale))
            lay_row.addWidget(b)
        lay_row.addStretch(1)
        cl.addLayout(lay_row)

        # "Why it matched" explanation (Report §3.3 Limits 3 & 4)
        lbl_why = QLabel(f"Why it matched: {item['why_matched']}")
        lbl_why.setObjectName("InfoBox")
        lbl_why.setWordWrap(True)
        cl.addWidget(lbl_why)

        # Mandatory Human-in-the-Loop Question (Report §4.1, §4.2) — NO Restore button here!
        hitl = QFrame()
        hitl.setObjectName("Card")
        hl = QHBoxLayout(hitl)
        hl.setContentsMargins(12, 10, 12, 10)
        hl.setSpacing(10)

        lbl_q = QLabel("Is this the one? Nothing changes until you confirm.")
        lbl_q.setObjectName("SubTitle")
        lbl_q.setWordWrap(True)
        hl.addWidget(lbl_q, 1)

        btn_cmp = QPushButton("Compare")
        btn_cmp.clicked.connect(lambda: self.compare_requested.emit(c["id"]))
        hl.addWidget(btn_cmp)

        btn_no = QPushButton("No — show next")
        btn_no.clicked.connect(lambda: self._answer_no(c["id"]))
        hl.addWidget(btn_no)

        btn_yes = QPushButton("Yes — this is the one")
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
