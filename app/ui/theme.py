"""VODRIFT dark-purple visual theme."""
APP_STYLE = """
QMainWindow, QWidget#root { background: #0d0d14; color: #f1eff8; }
QWidget { color: #f1eff8; font-family: Segoe UI, Arial; font-size: 13px; }
QFrame#sidebar { background: #12121d; border-right: 1px solid #29243a; }
QLabel#brand { color: #c18aff; font-size: 23px; font-weight: 900; letter-spacing: 2px; }
QLabel#tagline { color: #817b91; font-size: 10px; letter-spacing: 2px; }
QLabel#pageTitle { font-size: 25px; font-weight: 750; color: #f6f2ff; }
QLabel#muted { color: #9992aa; }
QFrame#panel { background: #171722; border: 1px solid #2b2739; border-radius: 12px; }
QPushButton { background: #242033; border: 1px solid #39314e; border-radius: 8px; padding: 9px 14px; color: #eee8fa; }
QPushButton:hover { background: #332746; border-color: #a96bff; }
QPushButton#primary { background: #873fe0; border: 1px solid #a96bff; font-weight: 700; }
QPushButton#primary:hover { background: #9a55ef; }
QPushButton#nav { text-align: left; padding: 11px 13px; background: transparent; border: 0; color: #aaa3b8; }
QPushButton#nav:checked { background: #282039; color: #d5aaff; border-left: 3px solid #ad69ff; }
QLineEdit, QComboBox { background: #11111a; border: 1px solid #343044; border-radius: 7px; padding: 8px; color: #f1eff8; }
QTableWidget { background: #14141e; alternate-background-color: #191824; gridline-color: #2a2637; border: 1px solid #2b2739; border-radius: 8px; }
QHeaderView::section { background: #201c2d; color: #bdb4cd; border: 0; padding: 8px; }
QProgressBar { background: #242033; border: 0; border-radius: 4px; height: 7px; }
QProgressBar::chunk { background: #a65bfa; border-radius: 4px; }
"""
