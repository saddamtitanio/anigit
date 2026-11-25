"""Timeline List Widget (D1) — displays commits newest first with accessible cards."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from anigit_gui.widgets.commit_card import CommitCardWidget


class TimelineListWidget(QWidget):
    commit_selected = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.list_widget = QListWidget()
        self.list_widget.setAccessibleName("Commit timeline list, newest first")
        self.list_widget.setSpacing(4)
        self.list_widget.currentItemChanged.connect(self._on_current_changed)
        layout.addWidget(self.list_widget)

    def set_commits(self, commits: list[dict], select_id: str | None = None) -> None:
        self.list_widget.blockSignals(True)
        self.list_widget.clear()
        select_row = 0
        for idx, commit in enumerate(commits):
            item = QListWidgetItem(self.list_widget)
            item.setData(Qt.UserRole, commit["id"])
            card = CommitCardWidget(commit)
            item.setSizeHint(card.sizeHint())
            self.list_widget.addItem(item)
            self.list_widget.setItemWidget(item, card)
            if select_id and commit["id"] == select_id:
                select_row = idx
        self.list_widget.blockSignals(False)
        if commits:
            self.list_widget.setCurrentRow(select_row)
            self.commit_selected.emit(commits[select_row]["id"])

    def refresh_sizes(self) -> None:
        """Recalculate item heights when text scales (100%–200%)."""
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            widget = self.list_widget.itemWidget(item)
            if widget:
                widget.adjustSize()
                item.setSizeHint(widget.sizeHint())

    def _on_current_changed(self, current: QListWidgetItem | None, _prev) -> None:
        if current is not None:
            cid = current.data(Qt.UserRole)
            if cid:
                self.commit_selected.emit(cid)
