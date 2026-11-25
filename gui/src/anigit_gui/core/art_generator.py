"""Procedural placeholder artwork generator for 'Mochi Cat Walk Cycle'.

Draws plausible 2D animation frames (sky, hills, clouds, Mochi Cat character,
varied hair colour & style, walk-cycle leg pose, shading, blink state, and
optional changed-region highlights) using Qt QPainter — zero external image
dependencies required.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPainterPath, QPen, QPixmap


def render_commit_pixmap(
    commit: dict,
    width: int = 400,
    height: int = 260,
    highlight_diffs: bool = False,
    badge_text: Optional[str] = None,
) -> QPixmap:
    """Render a deterministic placeholder animation frame for a commit."""
    pix = QPixmap(width, height)
    pix.fill(QColor("#FFFFFF"))

    vis = commit.get("visual", {})
    bg_color = QColor(vis.get("bg_color", "#CFE8FF"))
    hair_color = QColor(vis.get("hair_color", "#5C3A21"))
    hair_style = vis.get("hair_style", "short")
    shading = vis.get("shading", True)
    eyes_open = vis.get("eyes_open", True)
    walk_phase = int(vis.get("walk_phase", 0))
    outline_thick = vis.get("outline_thick", False)
    frame_num = vis.get("frame", 12)
    damaged = commit.get("damaged", False)

    sx = width / 400.0
    sy = height / 260.0

    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.scale(sx, sy)

    # 1. Sky background
    p.fillRect(0, 0, 400, 260, bg_color)

    # Soft clouds
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 255, 255, 190))
    p.drawEllipse(QRectF(35, 25, 70, 28))
    p.drawEllipse(QRectF(65, 18, 55, 30))
    p.drawEllipse(QRectF(275, 32, 85, 30))
    p.drawEllipse(QRectF(305, 22, 55, 28))

    # 2. Hills & ground
    hill_col = QColor("#6BBF8A") if bg_color.name().lower() == "#b6e2d3" else QColor("#86C792")
    p.setBrush(hill_col)
    p.drawEllipse(QRectF(-40, 175, 260, 120))
    p.drawEllipse(QRectF(170, 168, 280, 130))
    p.setBrush(QColor("#D9CBB5"))
    p.drawRect(0, 218, 400, 42)

    # 3. Walk-cycle ground shadow
    p.setBrush(QColor(30, 41, 59, 55))
    p.drawEllipse(QRectF(148, 222, 104, 16))

    # 4. Character (Mochi Cat)
    stroke_w = 4.2 if outline_thick else 2.5
    ink = QPen(QColor("#1F2937"), stroke_w, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)

    # Leg stride offsets based on walk_phase (0..3)
    strides = [(-12, 12), (-4, 4), (12, -12), (4, -4)]
    lx, rx = strides[walk_phase % 4]

    # Tail
    tail_path = QPainterPath()
    tail_path.moveTo(160, 185)
    tail_path.cubicTo(118, 178, 108, 145, 126, 132)
    p.setPen(QPen(QColor("#1F2937"), stroke_w + 4, Qt.SolidLine, Qt.RoundCap))
    p.drawPath(tail_path)
    p.setPen(QPen(QColor("#FFF8EE"), stroke_w + 1, Qt.SolidLine, Qt.RoundCap))
    p.drawPath(tail_path)

    # Back hair tuft (for medium/long/spiky)
    if hair_style in ("medium", "long", "spiky"):
        p.setPen(ink)
        p.setBrush(hair_color.darker(118))
        if hair_style == "long":
            p.drawRoundedRect(QRectF(132, 72, 136, 98), 28, 28)
        elif hair_style == "medium":
            p.drawRoundedRect(QRectF(138, 72, 124, 68), 24, 24)
        else:  # spiky
            sp = QPainterPath()
            sp.moveTo(135, 95)
            sp.lineTo(112, 62)
            sp.lineTo(152, 68)
            sp.lineTo(168, 32)
            sp.lineTo(200, 56)
            sp.lineTo(234, 30)
            sp.lineTo(248, 68)
            sp.lineTo(288, 60)
            sp.lineTo(265, 98)
            sp.closeSubpath()
            p.drawPath(sp)

    # Legs
    p.setPen(ink)
    p.setBrush(QColor("#FFF8EE"))
    p.drawRoundedRect(QRectF(172 + lx, 190, 20, 36), 8, 8)
    p.drawRoundedRect(QRectF(208 + rx, 190, 20, 36), 8, 8)

    # Body
    p.setBrush(QColor("#FFF8EE"))
    p.drawRoundedRect(QRectF(158, 132, 84, 68), 28, 28)

    # Scarf accent
    p.setBrush(QColor("#E11D48"))
    p.drawRoundedRect(QRectF(164, 130, 72, 16), 7, 7)

    # Shading on body
    if shading:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(30, 41, 59, 45))
        p.drawRoundedRect(QRectF(162, 148, 76, 14), 6, 6)
        p.drawEllipse(QRectF(168, 178, 64, 18))

    # Cat ears
    p.setPen(ink)
    p.setBrush(QColor("#FFF8EE"))
    left_ear = QPainterPath()
    left_ear.moveTo(156, 76)
    left_ear.lineTo(148, 42)
    left_ear.lineTo(182, 62)
    left_ear.closeSubpath()
    p.drawPath(left_ear)

    right_ear = QPainterPath()
    right_ear.moveTo(244, 76)
    right_ear.lineTo(252, 42)
    right_ear.lineTo(218, 62)
    right_ear.closeSubpath()
    p.drawPath(right_ear)

    # Head
    p.setBrush(QColor("#FFF8EE"))
    p.drawEllipse(QRectF(146, 56, 108, 86))

    # Front Hair / Bangs
    p.setPen(ink)
    p.setBrush(hair_color)
    bangs = QPainterPath()
    bangs.moveTo(146, 88)
    bangs.cubicTo(154, 48, 246, 48, 254, 88)
    if hair_style == "spiky":
        bangs.lineTo(234, 74)
        bangs.lineTo(220, 96)
        bangs.lineTo(200, 72)
        bangs.lineTo(180, 96)
        bangs.lineTo(166, 74)
    else:
        bangs.cubicTo(232, 74, 214, 86, 200, 76)
        bangs.cubicTo(184, 86, 166, 74, 146, 88)
    bangs.closeSubpath()
    p.drawPath(bangs)

    # Hair highlight streak
    p.setPen(Qt.NoPen)
    p.setBrush(hair_color.lighter(145))
    p.drawEllipse(QRectF(170, 62, 26, 8))
    p.drawEllipse(QRectF(206, 62, 22, 8))

    # Eyes & mouth
    p.setPen(QPen(QColor("#111827"), 2.8, Qt.SolidLine, Qt.RoundCap))
    if eyes_open:
        p.setBrush(QColor("#111827"))
        p.drawEllipse(QRectF(173, 96, 10, 12))
        p.drawEllipse(QRectF(217, 96, 10, 12))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QRectF(175, 98, 4, 4))
        p.drawEllipse(QRectF(219, 98, 4, 4))
    else:
        p.drawLine(QPointF(170, 102), QPointF(186, 102))
        p.drawLine(QPointF(214, 102), QPointF(230, 102))

    # Cat mouth
    p.setPen(QPen(QColor("#111827"), 2.2, Qt.SolidLine, Qt.RoundCap))
    p.drawArc(QRectF(190, 108, 10, 8), 180 * 16, 180 * 16)
    p.drawArc(QRectF(200, 108, 10, 8), 180 * 16, 180 * 16)

    # 5. Optional highlight changed areas (E4)
    if highlight_diffs:
        p.setPen(QPen(QColor("#DC2626"), 3.0, Qt.DashLine))
        p.setBrush(QColor(220, 38, 38, 42))
        for rx1, ry1, rw, rh in vis.get("diff_regions", [[120, 45, 160, 110]]):
            p.drawRoundedRect(QRectF(rx1, ry1, rw, rh), 8, 8)

    # 6. Damaged overlay (F2 visual cue)
    if damaged:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(185, 28, 28, 150))
        p.drawRect(0, 100, 400, 56)
        p.setPen(QColor("#FFFFFF"))
        f = QFont("Segoe UI", 12, QFont.Bold)
        p.setFont(f)
        p.drawText(QRectF(0, 100, 400, 56), Qt.AlignCenter, "DAMAGED DATA — 2 LAYER TILES MISSING")

    # 7. Corner frame tag
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(17, 24, 39, 200))
    p.drawRoundedRect(QRectF(8, 8, 118, 24), 4, 4)
    p.setPen(QColor("#FFFFFF"))
    p.setFont(QFont("Segoe UI", 9, QFont.Bold))
    label = badge_text or f"{commit.get('id', '')} · Frame {frame_num}"
    p.drawText(QRectF(12, 8, 110, 24), Qt.AlignVCenter | Qt.AlignLeft, label)

    p.end()
    return pix


def ensure_placeholder_assets(commits: list[dict], output_dir: Path) -> None:
    """Save procedural placeholder PNGs into assets/placeholders/ if missing."""
    output_dir.mkdir(parents=True, exist_ok=True)
    for c in commits:
        out = output_dir / f"{c['id']}.png"
        if not out.exists():
            pix = render_commit_pixmap(c, 400, 260)
            pix.save(str(out), "PNG")
