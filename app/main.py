"""VODRIFT desktop entry point — Phase 1 foundation."""
from __future__ import annotations

import sys
from PySide6.QtWidgets import QApplication, QLabel, QMainWindow, QVBoxLayout, QWidget

from app.hardware import detect_hardware, recommended_profile


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("VODRIFT Studio")
        self.resize(1100, 720)
        hardware = detect_hardware()
        profile = recommended_profile(hardware)

        root = QWidget()
        layout = QVBoxLayout(root)
        title = QLabel("VODRIFT STUDIO")
        title.setObjectName("brandTitle")
        subtitle = QLabel("Your stream. In motion.")
        subtitle.setObjectName("subtitle")
        status = QLabel("Phase 1 foundation is running. VOD library and import workflow are next.")
        details = QLabel(
            f"Detected: {hardware['cpu']} | {hardware['ram_gb']} GB RAM | "
            f"GPU: {hardware['gpu'] or 'Not detected'} | Suggested profile: {profile}"
        )
        details.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(24)
        layout.addWidget(status)
        layout.addWidget(details)
        layout.addStretch(1)
        self.setCentralWidget(root)
        self.setStyleSheet(
            "QMainWindow { background: #101018; } "
            "QWidget { color: #eeeaf8; font-size: 14px; } "
            "#brandTitle { color: #b66cff; font-size: 30px; font-weight: 800; } "
            "#subtitle { color: #aaa2bd; font-size: 17px; }"
        )


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("VODRIFT Studio")
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
