"""J1 Merge Screen (P0), J2 Auto Merge Result (P0), J3 Conflict Screen (P0), J4 Merge Preview (P1), J5 Layer Notes (P2).

Gated design (Report §1.2.3):
- Merge dialog only opens when the user explicitly chooses "Merge branches...".
- Conflict step (J3) ONLY appears when two branches modified the same layer (e.g. feature/hair-rework -> main).
- Automatic merge step (J2 + J4) appears when branches changed different layers (e.g. bg-cleanup -> main).
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from anigit_gui.core.art_generator import render_commit_pixmap
from anigit_gui.fake_backend import FakeBackend
from anigit_gui.core.theme import format_change_chip, tag_badge_style
from anigit_gui.dialogs.error_dialog import show_error_dialog
from anigit_gui.core.workers import TaskRunner


class MergeDialog(QDialog):
    """Multi-step gated Merge wizard: J1 Pick branches -> (J3 Conflict if needed) -> J2/J4 Preview & Commit."""

    def __init__(
        self,
        backend: FakeBackend,
        runner: TaskRunner,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.backend = backend
        self.runner = runner
        self.analysis: Optional[dict] = None
        self.resolutions: dict[str, str] = {}
        self.merged_commit: Optional[dict] = None

        self.setWindowTitle("Merge branches — Backtrack")
        self.setMinimumSize(680, 540)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(10)

        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)

        self._build_step1_pick()
        self._build_step2_conflict()
        self._build_step3_preview()

    # ------------------------------------------------------------------
    # Step 1: J1 Pick two branches + J5 Layer notes advisory
    # ------------------------------------------------------------------
    def _build_step1_pick(self) -> None:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setSpacing(12)

        title = QLabel("Merge branches")
        title.setObjectName("PageTitle")
        lay.addWidget(title)

        sub = QLabel(
            "Choose the branch to bring in and the branch that receives it. "
            "Nothing changes until you preview and confirm."
        )
        sub.setObjectName("MutedText")
        sub.setWordWrap(True)
        lay.addWidget(sub)

        pick = QHBoxLayout()
        col_src = QVBoxLayout()
        col_src.addWidget(QLabel("Bring in (source branch):"))
        self.combo_src = QComboBox()
        col_src.addWidget(self.combo_src)
        pick.addLayout(col_src, 1)

        arrow = QLabel("→")
        arrow.setObjectName("PageTitle")
        arrow.setAlignment(Qt.AlignCenter)
        pick.addWidget(arrow)

        col_tgt = QVBoxLayout()
        col_tgt.addWidget(QLabel("Into (target branch):"))
        self.combo_tgt = QComboBox()
        col_tgt.addWidget(self.combo_tgt)
        pick.addLayout(col_tgt, 1)
        lay.addLayout(pick)

        for b in self.backend.branches.get("local", []):
            self.combo_src.addItem(b["name"])
            self.combo_tgt.addItem(b["name"])
        if self.combo_src.count() > 1:
            self.combo_src.setCurrentIndex(1)  # feature/hair-rework by default
        self.combo_tgt.setCurrentText("main")

        # J5 Non-blocking layer notes advisory
        notes = self.backend.team.get("layer_notes", [])
        if notes:
            note_lines = "\n".join(f"• {n['layer']} — {n['author']}: \"{n['note']}\"" for n in notes[:3])
            lbl_j5 = QLabel(f"Team layer notes (advisory only — layers are never locked):\n{note_lines}")
            lbl_j5.setObjectName("WarningBox")
            lbl_j5.setWordWrap(True)
            lay.addWidget(lbl_j5)

        hint = QLabel(
            "Tip: Try merging 'bg-cleanup' into 'main' for an automatic merge (different layers), "
            "or 'feature/hair-rework' into 'main' to see the conflict resolver (both edited Hair-colour)."
        )
        hint.setObjectName("InfoBox")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        lay.addStretch(1)

        btns = QHBoxLayout()
        btns.addStretch(1)
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)
        btns.addWidget(btn_cancel)

        self.btn_check = QPushButton("Check layers & Next")
        self.btn_check.setObjectName("PrimaryButton")
        self.btn_check.clicked.connect(self._analyze)
        btns.addWidget(self.btn_check)
        lay.addLayout(btns)

        self.stack.addWidget(page)

    # ------------------------------------------------------------------
    # Step 2: J3 Conflict Screen (only shown when same layer edited)
    # ------------------------------------------------------------------
    def _build_step2_conflict(self) -> None:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setSpacing(12)

        title = QLabel("One layer needs your choice")
        title.setObjectName("PageTitle")
        lay.addWidget(title)

        self.lbl_conflict_banner = QLabel("")
        self.lbl_conflict_banner.setObjectName("WarningBox")
        self.lbl_conflict_banner.setWordWrap(True)
        lay.addWidget(self.lbl_conflict_banner)

        # Side-by-side comparison of both versions
        cmp_row = QHBoxLayout()
        cmp_row.setSpacing(12)

        col_l = QVBoxLayout()
        self.lbl_left_hdr = QLabel("")
        self.lbl_left_hdr.setObjectName("SubTitle")
        self.lbl_left_hdr.setWordWrap(True)
        col_l.addWidget(self.lbl_left_hdr)
        self.img_left = QLabel()
        self.img_left.setAlignment(Qt.AlignCenter)
        self.img_left.setObjectName("Card")
        col_l.addWidget(self.img_left)
        cmp_row.addLayout(col_l, 1)

        col_r = QVBoxLayout()
        self.lbl_right_hdr = QLabel("")
        self.lbl_right_hdr.setObjectName("SubTitle")
        self.lbl_right_hdr.setWordWrap(True)
        col_r.addWidget(self.lbl_right_hdr)
        self.img_right = QLabel()
        self.img_right.setAlignment(Qt.AlignCenter)
        self.img_right.setObjectName("Card")
        col_r.addWidget(self.img_right)
        cmp_row.addLayout(col_r, 1)
        lay.addLayout(cmp_row)

        # 3 Resolution choices
        choice_card = QFrame()
        choice_card.setObjectName("Card")
        cc = QVBoxLayout(choice_card)
        cc.setContentsMargins(12, 10, 12, 10)
        cc.setSpacing(8)

        self.radio_group = QButtonGroup(self)
        self.rb_target = QRadioButton("Keep target branch version")
        self.rb_source = QRadioButton("Keep source branch version")
        self.rb_both = QRadioButton("Keep both as separate layers (safest — nothing lost)")
        self.rb_both.setChecked(True)

        self.radio_group.addButton(self.rb_target)
        self.radio_group.addButton(self.rb_source)
        self.radio_group.addButton(self.rb_both)

        cc.addWidget(self.rb_target)
        cc.addWidget(self.rb_source)
        cc.addWidget(self.rb_both)
        lay.addWidget(choice_card)

        btns = QHBoxLayout()
        btn_back = QPushButton("Back")
        btn_back.clicked.connect(lambda: self.stack.setCurrentIndex(0))
        btns.addWidget(btn_back)
        btns.addStretch(1)

        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)
        btns.addWidget(btn_cancel)

        btn_apply = QPushButton("Apply choice & Preview merge")
        btn_apply.setObjectName("PrimaryButton")
        btn_apply.clicked.connect(self._apply_conflict_choice)
        btns.addWidget(btn_apply)
        lay.addLayout(btns)

        scroll.setWidget(page)
        self.stack.addWidget(scroll)

    # ------------------------------------------------------------------
    # Step 3: J2 Automatic Merge Result + J4 Merge Preview
    # ------------------------------------------------------------------
    def _build_step3_preview(self) -> None:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setSpacing(10)

        title = QLabel("Merge preview & result")
        title.setObjectName("PageTitle")
        lay.addWidget(title)

        self.lbl_merge_status = QLabel("")
        self.lbl_merge_status.setObjectName("SuccessBox")
        self.lbl_merge_status.setWordWrap(True)
        lay.addWidget(self.lbl_merge_status)

        body = QHBoxLayout()
        body.setSpacing(12)

        # Left: combined layers list
        left = QVBoxLayout()
        lbl_comb = QLabel("Combined layers")
        lbl_comb.setObjectName("SectionTitle")
        left.addWidget(lbl_comb)
        self.preview_layers_layout = QVBoxLayout()
        self.preview_layers_layout.setSpacing(6)
        left.addLayout(self.preview_layers_layout)
        left.addStretch(1)
        body.addLayout(left, 1)

        # Right: J4 visual preview
        right = QVBoxLayout()
        lbl_pv = QLabel("Preview of merged version (J4)")
        lbl_pv.setObjectName("SectionTitle")
        right.addWidget(lbl_pv)
        self.img_merged = QLabel()
        self.img_merged.setAlignment(Qt.AlignCenter)
        self.img_merged.setObjectName("Card")
        right.addWidget(self.img_merged)
        self.lbl_merged_alt = QLabel("")
        self.lbl_merged_alt.setObjectName("MutedText")
        self.lbl_merged_alt.setWordWrap(True)
        right.addWidget(self.lbl_merged_alt)
        body.addLayout(right, 1)

        lay.addLayout(body)

        lay.addWidget(QLabel("Merge commit note"))
        self.edit_merge_note = QLineEdit()
        lay.addWidget(self.edit_merge_note)

        btns = QHBoxLayout()
        btn_back = QPushButton("Back")
        btn_back.clicked.connect(lambda: self.stack.setCurrentIndex(0))
        btns.addWidget(btn_back)
        btns.addStretch(1)

        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)
        btns.addWidget(btn_cancel)

        self.btn_commit_merge = QPushButton("Commit merge")
        self.btn_commit_merge.setObjectName("PrimaryButton")
        self.btn_commit_merge.clicked.connect(self._commit_merge)
        btns.addWidget(self.btn_commit_merge)
        lay.addLayout(btns)

        scroll.setWidget(page)
        self.stack.addWidget(scroll)

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def _analyze(self) -> None:
        src = self.combo_src.currentText()
        tgt = self.combo_tgt.currentText()
        self.btn_check.setEnabled(False)
        self.runner.run(
            self.backend.analyze_merge,
            src,
            tgt,
            label="Analyzing branch differences...",
            on_success=self._on_analyzed,
            on_error=self._on_analyze_err,
        )

    def _on_analyze_err(self, exc: Exception) -> None:
        self.btn_check.setEnabled(True)
        show_error_dialog(self, exc, on_retry=self._analyze)

    def _on_analyzed(self, data: dict) -> None:
        self.btn_check.setEnabled(True)
        self.analysis = data
        self.resolutions = {}

        if data["has_conflict"]:
            cf = data["conflicts"][0]
            self.lbl_conflict_banner.setText(
                f'Both branches changed "{cf["layer"]}". '
                "Look at both versions below and choose which to keep, or keep both as separate layers."
            )
            self.lbl_left_hdr.setText(
                f"{data['target_branch']} · {cf['target_author']} ({cf['target_time']})\n{cf['target_desc']}"
            )
            self.lbl_right_hdr.setText(
                f"{data['source_branch']} · {cf['source_author']} ({cf['source_time']})\n{cf['source_desc']}"
            )
            self.img_left.setPixmap(render_commit_pixmap(data["target_commit"], 280, 185, badge_text=data["target_branch"]))
            self.img_right.setPixmap(render_commit_pixmap(data["source_commit"], 280, 185, badge_text=data["source_branch"]))
            self.rb_target.setText(f"Keep the {data['target_branch']} version ({cf['target_author']})")
            self.rb_source.setText(f"Keep the {data['source_branch']} version ({cf['source_author']})")
            self.rb_both.setText(
                f"Keep both as separate layers — adds \"{cf['layer']} ({data['target_branch']})\" and \"{cf['layer']} ({data['source_branch']})\""
            )
            self.stack.setCurrentIndex(1)
        else:
            self._populate_preview()
            self.stack.setCurrentIndex(2)

    def _apply_conflict_choice(self) -> None:
        if not self.analysis:
            return
        layer = self.analysis["conflicts"][0]["layer"]
        if self.rb_target.isChecked():
            self.resolutions[layer] = "target"
        elif self.rb_source.isChecked():
            self.resolutions[layer] = "source"
        else:
            self.resolutions[layer] = "both"
        self._populate_preview()
        self.stack.setCurrentIndex(2)

    def _populate_preview(self) -> None:
        if not self.analysis:
            return
        src = self.analysis["source_branch"]
        tgt = self.analysis["target_branch"]
        self.edit_merge_note.setText(f"Merged {src} into {tgt}")

        if self.analysis["has_conflict"]:
            cf = self.analysis["conflicts"][0]
            choice = self.resolutions.get(cf["layer"], "both")
            choice_label = {
                "target": f"kept {tgt} version",
                "source": f"kept {src} version",
                "both": "kept both as separate layers",
            }[choice]
            self.lbl_merge_status.setText(
                f'Conflict on "{cf["layer"]}" resolved ({choice_label}). Ready to commit merge.'
            )
        else:
            self.lbl_merge_status.setText(
                f"Combined automatically — '{src}' and '{tgt}' changed different layers, so no conflicts occurred."
            )

        while self.preview_layers_layout.count():
            item = self.preview_layers_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        combined = list(self.analysis.get("auto_from_source", [])) + list(self.analysis.get("auto_from_target", []))
        for layer, choice in self.resolutions.items():
            if choice == "both":
                combined.insert(0, {"name": f"{layer} ({tgt})", "change": "added"})
                combined.insert(1, {"name": f"{layer} ({src})", "change": "added"})
            else:
                combined.insert(0, {"name": layer, "change": "redrawn"})

        for l in combined:
            row = QFrame()
            row.setObjectName("Card")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(8, 6, 8, 6)
            b = QLabel(format_change_chip(l["change"]))
            b.setStyleSheet(tag_badge_style(l["change"], self.backend.text_scale))
            rl.addWidget(b)
            rl.addWidget(QLabel(l["name"]), 1)
            self.preview_layers_layout.addWidget(row)

        pv_commit = self.analysis["source_commit"] if self.resolutions.get("Hair-colour") == "source" else self.analysis["target_commit"]
        self.img_merged.setPixmap(render_commit_pixmap(pv_commit, 300, 195, badge_text="Merged preview"))
        self.lbl_merged_alt.setText(f"Merged preview alt: combines layers from {src} and {tgt}.")

    def _commit_merge(self) -> None:
        if not self.analysis:
            return
        self.btn_commit_merge.setEnabled(False)
        self.runner.run(
            self.backend.commit_merge,
            self.analysis["source_branch"],
            self.analysis["target_branch"],
            self.edit_merge_note.text(),
            self.resolutions,
            label="Committing merge...",
            on_success=self._on_merged,
            on_error=self._on_merge_err,
        )

    def _on_merged(self, commit: dict) -> None:
        self.merged_commit = commit
        self.accept()

    def _on_merge_err(self, exc: Exception) -> None:
        self.btn_commit_merge.setEnabled(True)
        show_error_dialog(self, exc, on_retry=self._commit_merge)
