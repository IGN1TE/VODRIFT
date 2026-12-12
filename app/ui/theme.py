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


def build_stylesheet(theme_name: str, base_style: str = "\nQMainWindow, QWidget#root {\n    background: #090b10;\n    color: #e8edf7;\n}\nQWidget {\n    color: #e8edf7;\n    font-family: \"Segoe UI\", Arial, sans-serif;\n    font-size: 13px;\n    selection-background-color: #40335e;\n    selection-color: #ffffff;\n}\nQFrame#sidebar {\n    background: #0e1117;\n    border-right: 1px solid #242936;\n}\nQLabel#brand {\n    color: #e8edf7;\n    font-size: 24px;\n    font-weight: 900;\n    letter-spacing: 2px;\n}\nQLabel#tagline {\n    color: #7a879e;\n    font-size: 9px;\n    font-weight: 600;\n    letter-spacing: 1.8px;\n}\nQLabel#pageTitle {\n    color: #e8edf7;\n    font-size: 27px;\n    font-weight: 750;\n}\nQLabel#muted {\n    color: #7a879e;\n}\nQFrame#panel {\n    background: #131720;\n    border: 1px solid #242936;\n    border-radius: 13px;\n}\nQPushButton {\n    background: #181d26;\n    border: 1px solid #303847;\n    border-radius: 9px;\n    padding: 9px 14px;\n    color: #dce3ef;\n    font-weight: 600;\n}\nQPushButton:hover {\n    background: #222a37;\n    border-color: #9e6efa;\n}\nQPushButton:pressed {\n    background: #291f3d;\n}\nQPushButton:disabled {\n    background: #151922;\n    border-color: #242936;\n    color: #566174;\n}\nQPushButton#primary {\n    background: #8154d8;\n    border: 1px solid #9e6efa;\n    color: #ffffff;\n    font-weight: 700;\n}\nQPushButton#primary:hover {\n    background: #9367e9;\n}\nQPushButton#nav {\n    min-height: 20px;\n    text-align: left;\n    padding: 10px 13px;\n    background: transparent;\n    border: 0;\n    border-radius: 9px;\n    color: #8792a6;\n    font-weight: 600;\n}\nQPushButton#nav:hover {\n    background: #181d26;\n    color: #e8edf7;\n}\nQPushButton#nav:checked {\n    background: #291f3d;\n    color: #e8edf7;\n    border-left: 3px solid #9e6efa;\n    padding-left: 10px;\n}\nQLineEdit, QComboBox {\n    background: #0f131b;\n    border: 1px solid #303847;\n    border-radius: 8px;\n    padding: 8px 10px;\n    color: #e8edf7;\n    selection-background-color: #40335e;\n}\nQLineEdit:focus, QComboBox:focus {\n    border: 1px solid #9e6efa;\n}\nQComboBox::drop-down {\n    border: 0;\n    width: 24px;\n}\nQComboBox QAbstractItemView {\n    background: #131720;\n    border: 1px solid #303847;\n    selection-background-color: #40335e;\n    color: #e8edf7;\n}\nQCheckBox {\n    spacing: 9px;\n    color: #c5cedd;\n}\nQCheckBox::indicator {\n    width: 16px;\n    height: 16px;\n    border: 1px solid #465166;\n    border-radius: 4px;\n    background: #0f131b;\n}\nQCheckBox::indicator:checked {\n    background: #8154d8;\n    border-color: #9e6efa;\n}\nQTableWidget {\n    background: #10151d;\n    alternate-background-color: #141a24;\n    gridline-color: #242936;\n    border: 1px solid #242936;\n    border-radius: 9px;\n    color: #dce3ef;\n    selection-background-color: #29213c;\n    selection-color: #ffffff;\n}\nQTableWidget::item {\n    padding: 7px;\n    border: 0;\n}\nQHeaderView::section {\n    background: #181d26;\n    color: #9ba8bc;\n    border: 0;\n    border-bottom: 1px solid #303847;\n    padding: 9px 8px;\n    font-weight: 700;\n}\nQProgressBar {\n    background: #262d39;\n    border: 0;\n    border-radius: 4px;\n    height: 7px;\n    color: transparent;\n}\nQProgressBar::chunk {\n    background: #9e6efa;\n    border-radius: 4px;\n}\nQScrollBar:vertical {\n    background: transparent;\n    width: 10px;\n    margin: 2px;\n}\nQScrollBar::handle:vertical {\n    background: #303847;\n    border-radius: 4px;\n    min-height: 24px;\n}\nQScrollBar::handle:vertical:hover {\n    background: #59657a;\n}\nQScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {\n    height: 0;\n}\nQToolTip {\n    background: #181d26;\n    color: #e8edf7;\n    border: 1px solid #3a4353;\n    padding: 5px 7px;\n}\nQStatusBar {\n    background: #0e1117;\n    color: #8792a6;\n    border-top: 1px solid #242936;\n}\n") -> str:
    palette = _PALETTES.get(theme_name, _PALETTES["Midnight"])
    for original, replacement in palette.items():
        base_style = base_style.replace(original, replacement)
    return base_style
