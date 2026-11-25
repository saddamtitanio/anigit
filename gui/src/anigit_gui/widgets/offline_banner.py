"""Offline Banner (I10) styled with the Figma warm-dark amber warning palette."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QWidget


class OfflineBanner(QFrame):
    retry_requested = Signal()
    view_queue_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("OfflineBanner")
        self.setVisible(False)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 8, 14, 8)
        layout.setSpacing(10)

        self.lbl_msg = QLabel(
            "You are offline. Your work is saved on this computer and will be sent when you reconnect."
        )
        self.lbl_msg.setWordWrap(True)
        self.lbl_msg.setStyleSheet("color: #f2b84b; font-weight: 600; background: transparent;")
        layout.addWidget(self.lbl_msg, 1)

        self.btn_queue = QPushButton("Waiting to push (0)")
        self.btn_queue.clicked.connect(self.view_queue_requested.emit)
        layout.addWidget(self.btn_queue)

        self.btn_retry = QPushButton("Try again")
        self.btn_retry.setObjectName("PrimaryButton")
        self.btn_retry.clicked.connect(self.retry_requested.emit)
        layout.addWidget(self.btn_retry)

    def update_state(self, offline: bool, pending_count: int) -> None:
        self.setVisible(offline)
        self.btn_queue.setText(f"Waiting to push ({pending_count})")
        self.lbl_msg.setText(
            f"● You are offline ({pending_count} version(s) waiting to push). "
            "Timeline, Compare, Search, Restore, and Branches still work locally."
        )
