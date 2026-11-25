"""Unified Error Dialog (K5 & F2) matching Figma's 'Dialog/Error' component.

Figma layout:
- #2a2826 dialog surface with #7a756d border
- Header row with #ff9c8a alert icon + #f4f1ec title
- Plain-language "what went wrong" paragraph
- #1e1d1b inner well with #bfb9b0 "What to do next" label + #f4f1ec guidance text
- Secondary action (#2a2826) + Primary amber action (#f2b84b / #1a1100)
"""

from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from anigit_gui.fake_backend import BackendError


class UnifiedErrorDialog(QDialog):
    """Single standardized error dialog used on every screen (K5)."""

    def __init__(
        self,
        error: Exception,
        parent: Optional[QWidget] = None,
        on_retry: Optional[Callable[[], None]] = None,
        on_check_project: Optional[Callable[[], None]] = None,
        on_use_nearest: Optional[Callable[[str], None]] = None,
        on_pull_now: Optional[Callable[[], None]] = None,
    ) -> None:
        super().__init__(parent)
        self.setModal(True)
        self.setMinimumWidth(460)

        if isinstance(error, BackendError):
            title = error.title
            what_wrong = error.what_went_wrong
            what_next = error.what_to_do
            retryable = error.retryable
            code = error.code
            nearest_id = error.nearest_good_id
            nearest_label = error.extra.get("nearest_label", nearest_id or "")
        else:
            title = "Something went wrong"
            what_wrong = str(error) or "An unexpected error occurred."
            what_next = "Your Krita file and history were not modified. Try again or run Check project."
            retryable = True
            code = "UNKNOWN"
            nearest_id = None
            nearest_label = ""

        self.setWindowTitle(title)
        self.setAccessibleName(title)

        root = QVBoxLayout(self)
        root.setSpacing(14)
        root.setContentsMargins(22, 22, 22, 22)

        # Header with alert icon (#ff9c8a) + title
        head = QHBoxLayout()
        head.setSpacing(10)
        icon_lbl = QLabel("⚠")
        icon_lbl.setStyleSheet("color: #ff9c8a; font-size: 16pt; font-weight: 700; background: transparent;")
        head.addWidget(icon_lbl)

        lbl_title = QLabel(title)
        lbl_title.setObjectName("PageTitle")
        lbl_title.setWordWrap(True)
        head.addWidget(lbl_title, 1)
        root.addLayout(head)

        # What went wrong
        lbl_wrong = QLabel(what_wrong)
        lbl_wrong.setWordWrap(True)
        root.addWidget(lbl_wrong)

        # Optional nearest good version card (F2)
        if nearest_id:
            near_frame = QFrame()
            near_frame.setObjectName("InnerWell")
            nl = QVBoxLayout(near_frame)
            nl.setContentsMargins(12, 10, 12, 10)
            hdr = QLabel("Nearest good version")
            hdr.setObjectName("MutedText")
            nl.addWidget(hdr)
            val = QLabel(nearest_label)
            val.setObjectName("SubTitle")
            val.setWordWrap(True)
            nl.addWidget(val)
            root.addWidget(near_frame)

        # What to do next (#1e1d1b inner well matching Figma)
        next_well = QFrame()
        next_well.setObjectName("InnerWell")
        nw_l = QVBoxLayout(next_well)
        nw_l.setContentsMargins(12, 10, 12, 10)
        nw_l.setSpacing(4)

        lbl_next_hdr = QLabel("What to do next")
        lbl_next_hdr.setObjectName("MutedText")
        nw_l.addWidget(lbl_next_hdr)

        lbl_next = QLabel(what_next)
        lbl_next.setWordWrap(True)
        nw_l.addWidget(lbl_next)
        root.addWidget(next_well)

        # Actions
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_row.addStretch(1)

        if on_check_project and code in ("DAMAGED_VERSION", "UNKNOWN"):
            btn_check = QPushButton("Check project")
            btn_check.clicked.connect(lambda: self._run_and_close(on_check_project))
            btn_row.addWidget(btn_check)

        btn_close = QPushButton("Close")
        btn_close.clicked.connect(self.reject)
        btn_row.addWidget(btn_close)

        if code == "PUSH_REJECTED" and on_pull_now:
            btn_pull = QPushButton("Pull now")
            btn_pull.setObjectName("PrimaryButton")
            btn_pull.clicked.connect(lambda: self._run_and_close(on_pull_now))
            btn_row.addWidget(btn_pull)

        if nearest_id and on_use_nearest:
            btn_near = QPushButton(f"Use {nearest_id}")
            btn_near.setObjectName("PrimaryButton")
            btn_near.clicked.connect(lambda: self._run_and_close(lambda: on_use_nearest(nearest_id)))
            btn_row.addWidget(btn_near)

        if retryable and on_retry:
            btn_retry = QPushButton("Retry")
            btn_retry.setObjectName("PrimaryButton")
            btn_retry.clicked.connect(lambda: self._run_and_close(on_retry))
            btn_row.addWidget(btn_retry)

        root.addLayout(btn_row)

    def _run_and_close(self, cb: Callable[[], None]) -> None:
        self.accept()
        cb()


def show_error_dialog(
    parent: Optional[QWidget],
    error: Exception,
    on_retry: Optional[Callable[[], None]] = None,
    on_check_project: Optional[Callable[[], None]] = None,
    on_use_nearest: Optional[Callable[[str], None]] = None,
    on_pull_now: Optional[Callable[[], None]] = None,
) -> None:
    dlg = UnifiedErrorDialog(
        error,
        parent=parent,
        on_retry=on_retry,
        on_check_project=on_check_project,
        on_use_nearest=on_use_nearest,
        on_pull_now=on_pull_now,
    )
    dlg.exec()
