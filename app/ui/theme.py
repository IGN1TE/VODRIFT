"""VODRIFT theme palettes and operating-system appearance integration."""
from __future__ import annotations

from PySide6.QtCore import Qt

# Midnight is the original VODRIFT look; the other palettes remap every shared UI token.
_PALETTES = {
    "Midnight": {
        "#090b10": "#090b10",
        "#e8edf7": "#e8edf7",
        "#0e1117": "#0e1117",
        "#242936": "#242936",
        "#131720": "#131720",
        "#181d26": "#181d26",
        "#303847": "#303847",
        "#8154d8": "#8154d8",
        "#9e6efa": "#9e6efa",
        "#291f3d": "#291f3d",
        "#0f131b": "#0f131b",
        "#40335e": "#40335e",
        "#c5cedd": "#c5cedd",
        "#465166": "#465166",
        "#10151d": "#10151d",
        "#141a24": "#141a24",
        "#29213c": "#29213c",
        "#262d39": "#262d39",
        "#8792a6": "#8792a6",
        "#59657a": "#59657a",
        "#dce3ef": "#dce3ef",
        "#7a879e": "#7a879e",
        "#f5edff": "#f5edff"
    },
    "Snow": {
        "#090b10": "#f3f5fa",
        "#e8edf7": "#25283a",
        "#0e1117": "#e7eaf2",
        "#242936": "#d9deea",
        "#131720": "#ffffff",
        "#181d26": "#edf0f7",
        "#303847": "#cbd2e0",
        "#8154d8": "#7650c8",
        "#9e6efa": "#9472e8",
        "#291f3d": "#e9e1fb",
        "#0f131b": "#f7f8fc",
        "#40335e": "#ddd2f5",
        "#c5cedd": "#41485a",
        "#465166": "#b9c2d2",
        "#10151d": "#ffffff",
        "#141a24": "#f4f6fb",
        "#29213c": "#e5dcf7",
        "#262d39": "#e1e5ee",
        "#8792a6": "#687187",
        "#59657a": "#9ba5b8",
        "#dce3ef": "#30374a",
        "#7a879e": "#737d91",
        "#f5edff": "#25283a"
    },
    "Matrix": {
        "#090b10": "#07110e",
        "#e8edf7": "#e1f5e9",
        "#0e1117": "#0b1914",
        "#242936": "#1d3b2d",
        "#131720": "#102019",
        "#181d26": "#172a20",
        "#303847": "#2b4938",
        "#8154d8": "#168a55",
        "#9e6efa": "#35d68a",
        "#291f3d": "#123b2b",
        "#0f131b": "#0b1711",
        "#40335e": "#174b35",
        "#c5cedd": "#c0dfcb",
        "#465166": "#41634e",
        "#10151d": "#0d1b14",
        "#141a24": "#122319",
        "#29213c": "#17452f",
        "#262d39": "#1e3829",
        "#8792a6": "#8aab96",
        "#59657a": "#557a62",
        "#dce3ef": "#d9f0e1",
        "#7a879e": "#8aab96",
        "#f5edff": "#eafff0"
    },
    "Neon": {
        "#090b10": "#120d19",
        "#e8edf7": "#f5eaff",
        "#0e1117": "#1b1224",
        "#242936": "#3b2948",
        "#131720": "#24172f",
        "#181d26": "#30203d",
        "#303847": "#50365e",
        "#8154d8": "#a33bd1",
        "#9e6efa": "#ed55d8",
        "#291f3d": "#48204f",
        "#0f131b": "#1c1227",
        "#40335e": "#5b2867",
        "#c5cedd": "#e0c9e8",
        "#465166": "#714b7e",
        "#10151d": "#21152c",
        "#141a24": "#2a1b36",
        "#29213c": "#492452",
        "#262d39": "#382447",
        "#8792a6": "#b49abb",
        "#59657a": "#856b90",
        "#dce3ef": "#f0def5",
        "#7a879e": "#b49abb",
        "#f5edff": "#fff0ff"
    }
}

def effective_theme_name(theme_name: str, app=None) -> str:
    if theme_name != "System":
        return theme_name if theme_name in _PALETTES else "Midnight"
    try:
        scheme = app.styleHints().colorScheme() if app is not None else Qt.ColorScheme.Unknown
        if scheme == Qt.ColorScheme.Light:
            return "Snow"
        if scheme == Qt.ColorScheme.Dark:
            return "Midnight"
    except (AttributeError, RuntimeError):
        pass
    return "Midnight"


def build_stylesheet(theme_name: str, base_style: str = "") -> str:
    """Build the shared VODRIFT design system stylesheet for every page."""
    palette = _PALETTES.get(theme_name, _PALETTES["Midnight"])
    style = base_style or r"""
QMainWindow, QWidget#root {
    background: #090b10;
    color: #e8edf7;
}
QWidget {
    color: #e8edf7;
    font-family: "Segoe UI";
    font-size: 13px;
    selection-background-color: #40335e;
    selection-color: #ffffff;
}
QFrame#sidebar {
    background: #0e1117;
    border-right: 1px solid #242936;
}
QLabel#brand { color: #e8edf7; font-size: 25px; font-weight: 900; letter-spacing: 1px; }
QLabel#tagline { color: #7a879e; font-size: 9px; font-weight: 700; letter-spacing: 1.7px; }
QLabel#pageTitle { color: #e8edf7; font-size: 29px; font-weight: 800; letter-spacing: -0.5px; }
QLabel#heroTitle { color: #f5edff; font-size: 25px; font-weight: 800; letter-spacing: -0.4px; }
QLabel#sectionTitle { color: #f5edff; font-size: 16px; font-weight: 750; }
QLabel#statLabel { color: #8792a6; font-size: 11px; font-weight: 700; letter-spacing: 0.4px; }
QLabel#statValue { color: #d5aaff; font-size: 23px; font-weight: 800; }
QLabel#eyebrow { color: #9e6efa; font-size: 10px; font-weight: 800; letter-spacing: 1.5px; }
QLabel#statusReady { color: #6ed7a3; font-size: 11px; font-weight: 750; }
QLabel#statusWarning { color: #f0bd70; font-size: 11px; font-weight: 750; }
QLabel#previewMark { color: #8792a6; font-size: 14px; font-weight: 800; letter-spacing: 2px; }
QFrame#previewSurface {
    background: #0b0f16;
    border: 1px dashed #40335e;
    border-radius: 12px;
    min-height: 150px;
}
QLabel#muted { color: #8792a6; }
QFrame#panel, QFrame[designRole="card"] {
    background: #131720;
    border: 1px solid #242936;
    border-radius: 14px;
}
QFrame#panel[designRole="stat"] {
    background: #131720;
    border: 1px solid #29213c;

    border-radius: 13px;
}
QFrame#panel[designRole="hero"] {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0.35, stop:0 #131720, stop:0.65 #29213c, stop:1 #40335e);
    border: 1px solid #40335e;
    border-radius: 16px;
}
QPushButton {
    background: #181d26;
    border: 1px solid #303847;
    border-radius: 9px;
    padding: 9px 14px;
    color: #dce3ef;
    font-weight: 650;
    min-height: 18px;
}
QPushButton:hover { background: #222a37; border-color: #9e6efa; color: #ffffff; }
QPushButton:pressed { background: #291f3d; }
QPushButton:disabled { background: #151922; border-color: #242936; color: #59657a; }
QPushButton#primary {
    background: #8154d8;
    border: 1px solid #9e6efa;
    color: #ffffff;
    font-weight: 750;
}
QPushButton#primary:disabled { background: #181d26; color: #8792a6; border-color: #303847; }
QPushButton:focus { border-color: #c5a4ff; }
QPushButton#primary:hover { background: #9367e9; border-color: #c5a4ff; }
QPushButton#nav {
    min-height: 22px;
    text-align: left;
    padding: 11px 13px;
    background: transparent;
    border: 1px solid transparent;
    border-radius: 9px;
    color: #8792a6;
    font-weight: 650;
}
QPushButton#nav:hover { background: #181d26; color: #e8edf7; border-color: #242936; }
QPushButton#nav:checked {
    background: #291f3d;
    color: #ffffff;
    border: 1px solid #40335e;
    border-left: 3px solid #9e6efa;
    padding-left: 11px;
}
QPlainTextEdit, QLineEdit, QComboBox {
    background: #0f131b;
    border: 1px solid #303847;
    border-radius: 9px;
    padding: 9px 11px;
    color: #e8edf7;
    selection-background-color: #40335e;
    min-height: 19px;
}
QLineEdit:hover, QComboBox:hover { border-color: #59657a; }
QPlainTextEdit:focus, QLineEdit:focus, QComboBox:focus { border: 1px solid #9e6efa; background: #10151d; }
QComboBox::drop-down { border: 0; width: 25px; }
QComboBox QAbstractItemView {
    background: #131720; border: 1px solid #303847;
    selection-background-color: #40335e; color: #e8edf7;
    padding: 5px; outline: 0;
}
QCheckBox { spacing: 9px; color: #c5cedd; }
QCheckBox::indicator {
    width: 16px; height: 16px; border: 1px solid #465166;
    border-radius: 5px; background: #0f131b;
}
QCheckBox::indicator:checked { background: #8154d8; border-color: #9e6efa; }
QTableWidget {
    background: #10151d; alternate-background-color: #141a24;
    gridline-color: #242936; border: 1px solid #242936;
    border-radius: 10px; color: #dce3ef;
    selection-background-color: #29213c; selection-color: #ffffff;
    outline: 0;
}
QTableWidget::item { padding: 9px 8px; border: 0; }
QTableWidget::item:selected { background: #29213c; }
QHeaderView::section {
    background: #181d26; color: #9ba8bc; border: 0;
    border-bottom: 1px solid #303847; padding: 11px 9px;
    font-weight: 750;
}
QProgressBar {
    background: #262d39; border: 0; border-radius: 5px;
    height: 8px; color: transparent; text-align: center;
}
QProgressBar::chunk { background: #9e6efa; border-radius: 5px; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 3px; }
QScrollBar::handle:vertical { background: #303847; border-radius: 5px; min-height: 28px; }
QScrollBar::handle:vertical:hover { background: #59657a; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QToolTip {
    background: #181d26; color: #e8edf7;
    border: 1px solid #40335e; padding: 6px 8px;
}
QStatusBar { background: #0e1117; color: #8792a6; border-top: 1px solid #242936; }
QMenu { background: #131720; color: #e8edf7; border: 1px solid #303847; padding: 5px; }
QMenu::item { padding: 7px 24px; border-radius: 5px; }
QMenu::item:selected { background: #29213c; }
QGroupBox { border: 1px solid #242936; border-radius: 10px; margin-top: 12px; padding: 12px; font-weight: 700; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 5px; color: #c5cedd; }
"""
    for original, replacement in palette.items():
        style = style.replace(original, replacement)
    return style
