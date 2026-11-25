"""Warm Dark Studio Theme & 100%–200% Text Scaling matching the Figma design ('FrameKeep P0 screens').

Exact Figma colour tokens (all exceeding WCAG AA 4.5:1 contrast for normal text):
- Window / NavRail bg:      #151413
- Panel bg (Top/Sidebar):   #1e1d1b
- Deep preview canvas bg:   #0d0c0b
- Card / Dialog / Sec btn:  #2a2826
- Input field bg:           #121110
- Subtle divider stroke:    #3a3733
- Control border stroke:    #7a756d
- Primary accent (Amber):   #f2b84b  (text #1a1100 -> 11.2:1 contrast)
- Primary text:             #f4f1ec  (15.8:1 on #151413, 12.7:1 on #2a2826)
- Secondary / muted text:   #bfb9b0  (9.1:1 on #151413, 7.4:1 on #2a2826)
- ChangeRow chips:
    + Added            #7fd18c
    − Removed          #ff9c8a
    ≈ Redrawn          #7db9f5
    Aa Renamed         #6fd3c8
    • Settings changed #d6cdb9
"""

from __future__ import annotations

BASE_FONT_PT = 10

# (color, symbol, label)
TAG_META = {
    "added": ("#7fd18c", "+", "Added"),
    "removed": ("#ff9c8a", "−", "Removed"),
    "redrawn": ("#7db9f5", "≈", "Redrawn"),
    "renamed": ("#6fd3c8", "Aa", "Renamed"),
    "settings changed": ("#d6cdb9", "•", "Settings changed"),
    "differs from a": ("#bfb9b0", "≠", "Differs from A"),
}


def scaled_pt(base_pt: float, scale_pct: int) -> int:
    return max(8, int(round(base_pt * (scale_pct / 100.0))))


def format_change_chip(change_type: str) -> str:
    """Format layer change chip text exactly like Figma's ChangeRow component."""
    key = change_type.strip().lower()
    if key in TAG_META:
        _, sym, lbl = TAG_META[key]
        return f"{sym}  {lbl}"
    return f"•  {change_type.capitalize()}"


def tag_badge_style(change_type: str, scale_pct: int = 100) -> str:
    key = change_type.strip().lower()
    color = TAG_META.get(key, ("#d6cdb9", "•", change_type))[0]
    small = scaled_pt(8.5, scale_pct)
    return (
        f"background-color: transparent; color: {color}; border: 1px solid {color}; "
        f"border-radius: 4px; padding: 2px 7px; font-size: {small}pt; font-weight: 600;"
    )


def build_stylesheet(scale_pct: int = 100) -> str:
    body = scaled_pt(10, scale_pct)
    small = scaled_pt(9, scale_pct)
    h1 = scaled_pt(14.5, scale_pct)
    h2 = scaled_pt(12, scale_pct)
    h3 = scaled_pt(10.5, scale_pct)
    pad_v = max(6, int(round(7 * (scale_pct / 100.0))))
    pad_h = max(10, int(round(14 * (scale_pct / 100.0))))

    return f"""
    QWidget {{
        font-family: "IBM Plex Sans", "Segoe UI", "Inter", "Noto Sans", sans-serif;
        font-size: {body}pt;
        color: #f4f1ec;
        background-color: #151413;
    }}

    QMainWindow {{
        background-color: #151413;
    }}

    QDialog {{
        background-color: #2a2826;
    }}

    QScrollArea, QScrollArea > QWidget > QWidget {{
        background-color: transparent;
        border: none;
    }}

    QFrame#PanelSurface {{
        background-color: #1e1d1b;
        border-right: 1px solid #3a3733;
    }}

    QFrame#PreviewCanvas {{
        background-color: #0d0c0b;
    }}

    QFrame#Card, QGroupBox {{
        background-color: #2a2826;
        border: 1px solid #3a3733;
        border-radius: 8px;
    }}

    QFrame#InnerWell {{
        background-color: #1e1d1b;
        border: 1px solid #3a3733;
        border-radius: 6px;
    }}

    QGroupBox {{
        margin-top: {scaled_pt(12, scale_pct)}px;
        padding: {pad_v + 4}px {pad_h}px {pad_v}px {pad_h}px;
        font-weight: 600;
    }}

    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 10px;
        padding: 0 6px;
        color: #f4f1ec;
    }}

    QLabel {{
        background-color: transparent;
        color: #f4f1ec;
    }}

    QLabel#BrandTitle {{
        font-size: {h2}pt;
        font-weight: 700;
        color: #f2b84b;
    }}

    QLabel#BranchPill {{
        background-color: transparent;
        color: #f4f1ec;
        border: 1px solid #7a756d;
        border-radius: 12px;
        padding: 3px 10px;
        font-size: {small}pt;
        font-weight: 500;
    }}

    QLabel#PageTitle {{
        font-size: {h1}pt;
        font-weight: 600;
        color: #f4f1ec;
    }}

    QLabel#SectionTitle {{
        font-size: {h2}pt;
        font-weight: 600;
        color: #f4f1ec;
    }}

    QLabel#SubTitle {{
        font-size: {h3}pt;
        font-weight: 600;
        color: #f4f1ec;
    }}

    QLabel#MutedText {{
        font-size: {small}pt;
        color: #bfb9b0;
    }}

    QLabel#ScoreMuted {{
        font-size: {small}pt;
        color: #bfb9b0;
        font-weight: 600;
    }}

    QLabel#AiBadge {{
        background-color: #f2b84b;
        color: #1a1100;
        font-size: {small}pt;
        font-weight: 700;
        padding: 3px 8px;
        border-radius: 4px;
    }}

    QLabel#WarningBox {{
        background-color: #2a2417;
        color: #f2b84b;
        border: 1px solid #f2b84b;
        border-radius: 6px;
        padding: {pad_v}px {pad_h}px;
    }}

    QLabel#InfoBox {{
        background-color: #1a222b;
        color: #7db9f5;
        border: 1px solid #7db9f5;
        border-radius: 6px;
        padding: {pad_v}px {pad_h}px;
    }}

    QLabel#SuccessBox {{
        background-color: #19261c;
        color: #7fd18c;
        border: 1px solid #7fd18c;
        border-radius: 6px;
        padding: {pad_v}px {pad_h}px;
    }}

    QLabel#DangerBox {{
        background-color: #2c1b19;
        color: #ff9c8a;
        border: 1px solid #ff9c8a;
        border-radius: 6px;
        padding: {pad_v}px {pad_h}px;
    }}

    /* Button/Secondary (Figma: #2a2826 fill, #7a756d stroke, #f4f1ec text, radius 6) */
    QPushButton {{
        background-color: #2a2826;
        color: #f4f1ec;
        border: 1px solid #7a756d;
        border-radius: 6px;
        padding: {pad_v}px {pad_h}px;
        font-weight: 500;
    }}

    QPushButton:hover {{
        background-color: #3a3733;
        border-color: #bfb9b0;
    }}

    QPushButton:focus {{
        border: 2px solid #f2b84b;
        outline: none;
    }}

    QPushButton:disabled {{
        background-color: #1e1d1b;
        color: #7a756d;
        border-color: #3a3733;
    }}

    /* Button/Primary (Figma: #f2b84b fill, #1a1100 text, radius 6) */
    QPushButton#PrimaryButton {{
        background-color: #f2b84b;
        color: #1a1100;
        border: 1px solid #f2b84b;
        font-weight: 600;
    }}

    QPushButton#PrimaryButton:hover {{
        background-color: #f7c96d;
        border-color: #f7c96d;
    }}

    QPushButton#PrimaryButton:focus {{
        border: 2px solid #f4f1ec;
    }}

    QPushButton#DangerButton {{
        background-color: #2c1b19;
        color: #ff9c8a;
        border: 1px solid #ff9c8a;
        font-weight: 600;
    }}

    QPushButton#DangerButton:hover {{
        background-color: #3d2420;
    }}

    /* NavRail item (Figma: 80x64 tile, radius 8, active = #2a2826 + #f2b84b border) */
    QToolButton#NavButton, QPushButton#NavButton {{
        text-align: center;
        background-color: transparent;
        color: #bfb9b0;
        border: 1.5px solid transparent;
        border-radius: 8px;
        padding: {pad_v}px 4px;
        font-size: {small}pt;
        font-weight: 500;
    }}

    QToolButton#NavButton:hover, QPushButton#NavButton:hover {{
        background-color: #1e1d1b;
        color: #f4f1ec;
    }}

    QToolButton#NavButton[active="true"], QPushButton#NavButton[active="true"] {{
        background-color: #2a2826;
        color: #f4f1ec;
        border: 1.5px solid #f2b84b;
        font-weight: 600;
    }}

    QToolButton#NavButton:focus, QPushButton#NavButton:focus {{
        border: 2px solid #f2b84b;
    }}

    /* Field/Single & Field/Multiline (Figma: #121110 fill, #7a756d stroke, radius 6) */
    QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox {{
        background-color: #121110;
        color: #f4f1ec;
        border: 1px solid #7a756d;
        border-radius: 6px;
        padding: {pad_v}px {pad_h - 2}px;
        selection-background-color: #f2b84b;
        selection-color: #1a1100;
    }}

    QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{
        border: 2px solid #f2b84b;
    }}

    QComboBox QAbstractItemView {{
        background-color: #2a2826;
        color: #f4f1ec;
        border: 1px solid #7a756d;
        selection-background-color: #f2b84b;
        selection-color: #1a1100;
    }}

    QMenu {{
        background-color: #2a2826;
        color: #f4f1ec;
        border: 1px solid #7a756d;
        padding: 4px;
    }}

    QMenu::item {{
        padding: 6px 16px;
        border-radius: 4px;
    }}

    QMenu::item:selected {{
        background-color: #f2b84b;
        color: #1a1100;
    }}

    QListWidget {{
        background-color: #1e1d1b;
        border: 1px solid #3a3733;
        border-radius: 6px;
    }}

    QListWidget::item {{
        padding: 4px;
        border-bottom: 1px solid #3a3733;
        color: #f4f1ec;
    }}

    QListWidget::item:selected {{
        background-color: #2a2826;
        color: #f4f1ec;
        border: 1.5px solid #f2b84b;
        border-radius: 6px;
    }}

    QProgressBar {{
        border: 1px solid #7a756d;
        border-radius: 6px;
        text-align: center;
        background-color: #121110;
        color: #f4f1ec;
        font-weight: 600;
        min-height: {scaled_pt(16, scale_pct)}px;
    }}

    QProgressBar::chunk {{
        background-color: #f2b84b;
        border-radius: 4px;
    }}

    QFrame#TopBar {{
        background-color: #1e1d1b;
        border-bottom: 1px solid #3a3733;
    }}

    QFrame#NavRail {{
        background-color: #151413;
        border-right: 1px solid #3a3733;
    }}

    QFrame#OfflineBanner {{
        background-color: #2a2417;
        border-bottom: 2px solid #f2b84b;
    }}

    QTabWidget::pane {{
        border: 1px solid #3a3733;
        background-color: #1e1d1b;
        border-radius: 6px;
    }}

    QTabBar::tab {{
        background-color: #151413;
        color: #bfb9b0;
        padding: {pad_v}px {pad_h}px;
        margin-right: 4px;
        border: 1px solid #3a3733;
        border-bottom: none;
        border-top-left-radius: 6px;
        border-top-right-radius: 6px;
        font-weight: 500;
    }}

    QTabBar::tab:selected {{
        background-color: #2a2826;
        color: #f4f1ec;
        border-color: #f2b84b;
        font-weight: 600;
    }}

    QSplitter::handle {{
        background-color: #3a3733;
    }}

    QCheckBox, QRadioButton {{
        color: #f4f1ec;
        spacing: 8px;
    }}

    QMessageBox {{
        background-color: #2a2826;
    }}
    """
