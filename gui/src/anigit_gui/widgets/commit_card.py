"""Reusable Commit Card widget (D1) with thumbnail + text alternative."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from anigit_gui.core.art_generator import render_commit_pixmap


class CommitCardWidget(QFrame):
    """Displays a single commit row with thumbnail, alt text, time, author, and note."""

    def __init__(self, commit: dict, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.commit = commit
        self.commit_id = commit["id"]
        self.setObjectName("Card")

        root = QHBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(10)

        # Thumbnail with accessible alt text
        thumb = QLabel()
        pix = render_commit_pixmap(commit, 96, 64, badge_text=commit["id"])
        thumb.setPixmap(pix)
        thumb.setFixedSize(96, 64)
        alt = commit.get("alt_text", f"Preview of {commit['id']}")
        thumb.setToolTip(alt)
        thumb.setAccessibleName(f"Thumbnail for {commit['id']}")
        thumb.setAccessibleDescription(alt)
        root.addWidget(thumb, 0, Qt.AlignTop)

        # Text column
        text_col = QVBoxLayout()
        text_col.setSpacing(3)

        note_text = commit.get("note") or "No note"
        if commit.get("damaged"):
            note_text = f"[DAMAGED] {note_text}"

        lbl_note = QLabel(note_text)
        lbl_note.setObjectName("SubTitle")
        lbl_note.setWordWrap(True)
        text_col.addWidget(lbl_note)

        meta = f"{commit.get('id', '')} · {commit.get('author', '')} · {commit.get('timestamp', '')}"
        if commit.get("branch") and commit["branch"] != "main":
            meta += f" · [{commit['branch']}]"
        lbl_meta = QLabel(meta)
        lbl_meta.setObjectName("MutedText")
        lbl_meta.setWordWrap(True)
        text_col.addWidget(lbl_meta)

        layers = commit.get("changed_layers", [])
        if layers:
            layer_summary = ", ".join(f"{l['name']} ({l['change']})" for l in layers[:3])
            if len(layers) > 3:
                layer_summary += f" +{len(layers) - 3} more"
            lbl_layers = QLabel(f"Layers: {layer_summary}")
            lbl_layers.setObjectName("MutedText")
            lbl_layers.setWordWrap(True)
            text_col.addWidget(lbl_layers)

        lbl_alt = QLabel(f"Alt: {alt}")
        lbl_alt.setObjectName("MutedText")
        lbl_alt.setWordWrap(True)
        text_col.addWidget(lbl_alt)

        root.addLayout(text_col, 1)
