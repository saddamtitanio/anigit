"""Keyboard-operable Overlay Compare Slider widget (E2, K4).

Supports:
- Mouse click & drag anywhere on the canvas to sweep between Version A and Version B
- Keyboard focus (Tab) + Left/Right arrows (±2%), Shift+Left/Right (±10%), Home (0%), End (100%)
- Optional highlight of changed regions (E4)
- Accessible name & live sweep percentage signal
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QKeyEvent, QMouseEvent, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QSizePolicy, QWidget

from anigit_gui.core.art_generator import render_commit_pixmap


class OverlayCompareSlider(QWidget):
    position_changed = Signal(int)  # 0..100

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMinimumSize(320, 220)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setAccessibleName("Overlay compare slider")
        self.setAccessibleDescription(
            "Use Left and Right arrow keys to sweep between Version A and Version B. "
            "Hold Shift for bigger steps. Press Home for Version A and End for Version B."
        )

        self._commit_a: Optional[dict] = None
        self._commit_b: Optional[dict] = None
        self._pix_a: Optional[QPixmap] = None
        self._pix_b: Optional[QPixmap] = None
        self._highlight_diffs: bool = False
        self._position: int = 50  # percentage 0..100
        self._dragging: bool = False

    def set_commits(self, commit_a: dict, commit_b: dict, highlight_diffs: bool = False) -> None:
        self._commit_a = commit_a
        self._commit_b = commit_b
        self._highlight_diffs = highlight_diffs
        self._rebuild_pixmaps()
        self.update()

    def set_highlight_diffs(self, enabled: bool) -> None:
        self._highlight_diffs = enabled
        self._rebuild_pixmaps()
        self.update()

    def set_position(self, pct: int) -> None:
        clamped = max(0, min(100, int(pct)))
        if clamped != self._position:
            self._position = clamped
            self.position_changed.emit(self._position)
            self.update()

    def position(self) -> int:
        return self._position

    def _rebuild_pixmaps(self) -> None:
        if self._commit_a:
            self._pix_a = render_commit_pixmap(
                self._commit_a,
                600,
                390,
                highlight_diffs=self._highlight_diffs,
                badge_text=f"A: {self._commit_a['id']}",
            )
        if self._commit_b:
            self._pix_b = render_commit_pixmap(
                self._commit_b,
                600,
                390,
                highlight_diffs=self._highlight_diffs,
                badge_text=f"B: {self._commit_b['id']}",
            )

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        rect = self.rect().adjusted(3, 3, -3, -3)

        p.fillRect(rect, QColor("#0d0c0b"))

        if self._pix_a and self._pix_b:
            scaled_a = self._pix_a.scaled(rect.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            scaled_b = self._pix_b.scaled(rect.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            draw_x = rect.x() + (rect.width() - scaled_a.width()) // 2
            draw_y = rect.y() + (rect.height() - scaled_a.height()) // 2
            img_rect = QRect(draw_x, draw_y, scaled_a.width(), scaled_a.height())

            split_x = img_rect.x() + int(img_rect.width() * (self._position / 100.0))

            # Draw Version B on the full rect, then clip Version A on the left
            p.drawPixmap(img_rect, scaled_b)
            p.save()
            p.setClipRect(QRect(img_rect.x(), img_rect.y(), split_x - img_rect.x(), img_rect.height()))
            p.drawPixmap(img_rect, scaled_a)
            p.restore()

            # Divider line (Figma amber accent)
            p.setPen(QPen(QColor("#f2b84b"), 3))
            p.drawLine(split_x, img_rect.y(), split_x, img_rect.bottom())

            # Handle knob
            cy = img_rect.center().y()
            p.setPen(QPen(QColor("#f2b84b"), 2.5))
            p.setBrush(QColor("#2a2826"))
            p.drawEllipse(QPointF(split_x, cy), 16, 16)
            p.setPen(QColor("#f4f1ec"))
            p.setFont(QFont("IBM Plex Sans", 9, QFont.Bold))
            p.drawText(QRectF(split_x - 16, cy - 12, 32, 24), Qt.AlignCenter, "◀▶")
        else:
            p.setPen(QColor("#bfb9b0"))
            p.drawText(rect, Qt.AlignCenter, "Select two versions to compare")

        # High-contrast focus ring for keyboard users (K4)
        border_color = QColor("#f2b84b") if self.hasFocus() else QColor("#3a3733")
        border_w = 3 if self.hasFocus() else 1
        p.setPen(QPen(border_color, border_w))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(rect, 6, 6)
        p.end()

    def _update_from_mouse_x(self, x: float) -> None:
        w = max(1, self.width() - 6)
        pct = int(round(((x - 3) / w) * 100))
        self.set_position(pct)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton:
            self.setFocus(Qt.MouseFocusReason)
            self._dragging = True
            self._update_from_mouse_x(event.position().x())

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._dragging:
            self._update_from_mouse_x(event.position().x())

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._dragging = False

    def keyPressEvent(self, event: QKeyEvent) -> None:
        step = 10 if (event.modifiers() & Qt.ShiftModifier) else 2
        key = event.key()
        if key == Qt.Key_Left:
            self.set_position(self._position - step)
            event.accept()
        elif key == Qt.Key_Right:
            self.set_position(self._position + step)
            event.accept()
        elif key == Qt.Key_Home:
            self.set_position(0)
            event.accept()
        elif key == Qt.Key_End:
            self.set_position(100)
            event.accept()
        else:
            super().keyPressEvent(event)
