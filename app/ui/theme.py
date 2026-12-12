"""VODRIFT dark creator-studio visual system.

Palette and component states follow the VODRIFT desktop dashboard design.
Keep this stylesheet centralized so every page stays visually consistent.
"""
APP_STYLE = """
QMainWindow, QWidget#root {
    background: #090b10;
    color: #e8edf7;
}
QWidget {
    color: #e8edf7;
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 13px;
    selection-background-color: #40335e;
    selection-color: #ffffff;
}
QFrame#sidebar {
    background: #0e1117;
    border-right: 1px solid #242936;
}
QLabel#brand {
    color: #e8edf7;
    font-size: 24px;
    font-weight: 900;
    letter-spacing: 2px;
}
QLabel#tagline {
    color: #7a879e;
    font-size: 9px;
    font-weight: 600;
    letter-spacing: 1.8px;
}
QLabel#pageTitle {
    color: #e8edf7;
    font-size: 27px;
    font-weight: 750;
}
QLabel#muted {
    color: #7a879e;
}
QFrame#panel {
    background: #131720;
    border: 1px solid #242936;
    border-radius: 13px;
}
QPushButton {
    background: #181d26;
    border: 1px solid #303847;
    border-radius: 9px;
    padding: 9px 14px;
    color: #dce3ef;
    font-weight: 600;
}
QPushButton:hover {
    background: #222a37;
    border-color: #9e6efa;
}
QPushButton:pressed {
    background: #291f3d;
}
QPushButton:disabled {
    background: #151922;
    border-color: #242936;
    color: #566174;
}
QPushButton#primary {
    background: #8154d8;
    border: 1px solid #9e6efa;
    color: #ffffff;
    font-weight: 700;
}
QPushButton#primary:hover {
    background: #9367e9;
}
QPushButton#nav {
    min-height: 20px;
    text-align: left;
    padding: 10px 13px;
    background: transparent;
    border: 0;
    border-radius: 9px;
    color: #8792a6;
    font-weight: 600;
}
QPushButton#nav:hover {
    background: #181d26;
    color: #e8edf7;
}
QPushButton#nav:checked {
    background: #291f3d;
    color: #e8edf7;
    border-left: 3px solid #9e6efa;
    padding-left: 10px;
}
QLineEdit, QComboBox {
    background: #0f131b;
    border: 1px solid #303847;
    border-radius: 8px;
    padding: 8px 10px;
    color: #e8edf7;
    selection-background-color: #40335e;
}
QLineEdit:focus, QComboBox:focus {
    border: 1px solid #9e6efa;
}
QComboBox::drop-down {
    border: 0;
    width: 24px;
}
QComboBox QAbstractItemView {
    background: #131720;
    border: 1px solid #303847;
    selection-background-color: #40335e;
    color: #e8edf7;
}
QCheckBox {
    spacing: 9px;
    color: #c5cedd;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border: 1px solid #465166;
    border-radius: 4px;
    background: #0f131b;
}
QCheckBox::indicator:checked {
    background: #8154d8;
    border-color: #9e6efa;
}
QTableWidget {
    background: #10151d;
    alternate-background-color: #141a24;
    gridline-color: #242936;
    border: 1px solid #242936;
    border-radius: 9px;
    color: #dce3ef;
    selection-background-color: #29213c;
    selection-color: #ffffff;
}
QTableWidget::item {
    padding: 7px;
    border: 0;
}
QHeaderView::section {
    background: #181d26;
    color: #9ba8bc;
    border: 0;
    border-bottom: 1px solid #303847;
    padding: 9px 8px;
    font-weight: 700;
}
QProgressBar {
    background: #262d39;
    border: 0;
    border-radius: 4px;
    height: 7px;
    color: transparent;
}
QProgressBar::chunk {
    background: #9e6efa;
    border-radius: 4px;
}
QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: #303847;
    border-radius: 4px;
    min-height: 24px;
}
QScrollBar::handle:vertical:hover {
    background: #59657a;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
QToolTip {
    background: #181d26;
    color: #e8edf7;
    border: 1px solid #3a4353;
    padding: 5px 7px;
}
QStatusBar {
    background: #0e1117;
    color: #8792a6;
    border-top: 1px solid #242936;
}
"""
